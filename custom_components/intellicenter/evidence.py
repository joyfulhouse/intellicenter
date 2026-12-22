"""Opt-in, read-only evidence capture for issues that await device evidence.

Several open issues (#218 schedule toggles, #214 telemetry recovery, #187 cover
and freeze context, #186 advanced settings, #185 calibration, #183 heater
source attribution) need the same kind of proof: what the panel reported, when
it reported it, and what changed in between. This module records exactly that,
locally and in memory, so a user can reproduce a situation with the Pentair app
or at the equipment and then download Home Assistant diagnostics.

The recorder never sends anything to the panel. When enabled it only adds one
read-only body field (``HTSRC``) to the existing subscription, and it never
interprets the values it records. A recorded change is an observation of panel
reports; it does not establish physical equipment state.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
import time
from typing import Any

from homeassistant.util import dt as dt_util
from pyintellicenter import (
    ACT_ATTR,
    BODY_ATTR,
    BODY_TYPE,
    CHEM_TYPE,
    CIRCUIT_ATTR,
    CIRCUIT_TYPE,
    COOL_ATTR,
    DAY_ATTR,
    EXTINSTR_TYPE,
    FREEZE_ATTR,
    HEATER_ATTR,
    HEATER_TYPE,
    HTMODE_ATTR,
    LOTMP_ATTR,
    LSTTMP_ATTR,
    MODE_ATTR,
    NORMAL_ATTR,
    POSIT_ATTR,
    SALT_ATTR,
    SCHED_TYPE,
    SENSE_TYPE,
    SOURCE_ATTR,
    STATUS_ATTR,
    SYSTEM_TYPE,
    SYSTIM_TYPE,
    TEMP_ATTR,
    TIME_ATTR,
    TIMOUT_ATTR,
    VACFLO_ATTR,
    VER_ATTR,
)

from .advanced_settings import MANOVR_ATTR
from .const import (
    CALIB_ATTR,
    DNTSTP_ATTR,
    HTSRC_ATTR,
    PROBE_ATTR,
    SINGLE_ATTR,
)

# Bounded so a long capture cannot grow without limit. Each category keeps its
# own buffer, so frequent temperature changes cannot evict a schedule change.
MAX_EVENTS_PER_CATEGORY = 200
MAX_CONNECTION_EVENTS = 50
# Longer values are truncated; panel values for these fields are short tokens.
MAX_VALUE_LENGTH = 64

# Read-only fields added to the subscription only while capture is enabled.
# The app subscribes to body HTSRC (static app analysis, see #183), but no
# capture establishes its meaning, so no entity reads it.
CAPTURE_SUBSCRIPTION_EXTRAS: dict[str, frozenset[str]] = {
    BODY_TYPE: frozenset({HTSRC_ATTR}),
}


@dataclass(frozen=True, slots=True)
class EvidenceCategory:
    """One issue's watched fields, keyed by object type."""

    key: str
    issue: str
    fields: Mapping[str, frozenset[str]]
    subtypes: Mapping[str, frozenset[str]] = field(default_factory=dict)
    # Shown in the snapshot for context, but kept out of this category's
    # timeline so frequent readings cannot evict the changes it exists for.
    context: Mapping[str, frozenset[str]] = field(default_factory=dict)
    # Recorded on every object type, for fields whose owner is not established.
    any_type: frozenset[str] = frozenset()

    def _allowed(self, objtype: str, subtype: str | None) -> bool:
        allowed = self.subtypes.get(objtype)
        return allowed is None or subtype in allowed

    def watches(self, objtype: str, subtype: str | None, attribute: str) -> bool:
        """Return whether this category's timeline records the given field."""
        if attribute in self.any_type:
            return True
        attributes = self.fields.get(objtype)
        return (
            attributes is not None
            and attribute in attributes
            and self._allowed(objtype, subtype)
        )

    def snapshot_fields(self, objtype: str, subtype: str | None) -> list[str]:
        """Return the fields this category shows in the snapshot, sorted."""
        if not self._allowed(objtype, subtype):
            return []
        return sorted(
            self.fields.get(objtype, frozenset())
            | self.context.get(objtype, frozenset())
        )


# SNAME is deliberately excluded everywhere: names are user-chosen text.
# OBJTYP/SUBTYP live in PoolObject slots, so the snapshot reports them instead.
EVIDENCE_CATEGORIES: tuple[EvidenceCategory, ...] = (
    EvidenceCategory(
        "schedules",
        "#218",
        {
            SCHED_TYPE: frozenset(
                {
                    STATUS_ATTR,
                    ACT_ATTR,
                    CIRCUIT_ATTR,
                    DAY_ATTR,
                    TIME_ATTR,
                    TIMOUT_ATTR,
                    HEATER_ATTR,
                    LOTMP_ATTR,
                    SINGLE_ATTR,
                    DNTSTP_ATTR,
                    VACFLO_ATTR,
                }
            )
        },
    ),
    EvidenceCategory(
        "telemetry",
        "#214",
        {
            BODY_TYPE: frozenset({TEMP_ATTR, LSTTMP_ATTR}),
            SENSE_TYPE: frozenset({PROBE_ATTR, SOURCE_ATTR}),
            CHEM_TYPE: frozenset({SALT_ATTR}),
        },
        {CHEM_TYPE: frozenset({"ICHLOR"})},
    ),
    EvidenceCategory(
        "covers_and_freeze",
        "#187",
        {
            EXTINSTR_TYPE: frozenset({STATUS_ATTR, POSIT_ATTR, NORMAL_ATTR}),
            CIRCUIT_TYPE: frozenset({FREEZE_ATTR}),
        },
    ),
    EvidenceCategory(
        "advanced_settings",
        "#186",
        {
            SYSTEM_TYPE: frozenset(
                {MANOVR_ATTR, "VALVE", "HEATING", "SASHP", "SASHP2", "TIMZON"}
            ),
            SYSTIM_TYPE: frozenset({MANOVR_ATTR, SOURCE_ATTR, "CLK24A", "DLSTIM"}),
        },
        any_type=frozenset({MANOVR_ATTR}),
    ),
    EvidenceCategory(
        "calibration",
        "#185",
        {
            SENSE_TYPE: frozenset({STATUS_ATTR, CALIB_ATTR}),
            SYSTEM_TYPE: frozenset({MODE_ATTR, VER_ATTR}),
        },
        # PROBE/SOURCE changes are already in the telemetry timeline.
        context={SENSE_TYPE: frozenset({PROBE_ATTR, SOURCE_ATTR})},
    ),
    EvidenceCategory(
        "heaters",
        "#183",
        {
            BODY_TYPE: frozenset(
                {STATUS_ATTR, HTMODE_ATTR, HEATER_ATTR, MODE_ATTR, HTSRC_ATTR}
            ),
            HEATER_TYPE: frozenset({BODY_ATTR, COOL_ATTR}),
        },
    ),
)
TELEMETRY_CATEGORY = "telemetry"


def capture_attribute_map(
    base: Mapping[str, Iterable[str]], *, enabled: bool
) -> dict[str, set[str]]:
    """Return a private copy of the tracking map, with capture extras if enabled."""
    attribute_map = {objtype: set(keys) for objtype, keys in base.items()}
    if enabled:
        for objtype, extras in CAPTURE_SUBSCRIPTION_EXTRAS.items():
            if objtype in attribute_map:
                attribute_map[objtype] |= extras
    return attribute_map


def sanitize_value(value: Any) -> Any:
    """Keep JSON scalars as reported; bound strings; never expand containers."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        if len(value) > MAX_VALUE_LENGTH:
            return value[:MAX_VALUE_LENGTH] + "…"
        return value
    return f"<{type(value).__name__}>"


@dataclass(slots=True)
class _FieldStats:
    """Receipt statistics for one (object, field) on the current connection."""

    connection: int
    receipts: int = 0
    first_received: float | None = None
    last_received: float | None = None
    last_received_at: datetime | None = None
    last_changed_at: datetime | None = None
    max_gap: float | None = None


class EvidenceRecorder:
    """Record timestamped panel reports for the watched fields.

    ``observe`` is fed the raw entries the controller ingests (NotifyList,
    subscription replies and telemetry readback). "Before" is the value the
    panel last reported for that field during this capture, kept here rather
    than read from the model: the integration clears some model fields itself
    on reconnect (schedule flags, advanced settings, calibration), and those
    local invalidations are not panel reports. An identical re-report counts
    as a receipt but not a change, which is what telemetry recovery needs.
    """

    def __init__(
        self,
        *,
        monotonic: Callable[[], float] = time.monotonic,
        utcnow: Callable[[], datetime] = dt_util.utcnow,
    ) -> None:
        """Start an empty capture."""
        self._monotonic = monotonic
        self._utcnow = utcnow
        self._started = monotonic()
        self.started_at = utcnow()
        self.connection = 0
        self._connection_started: float | None = None
        self._events: dict[str, deque[dict[str, Any]]] = {
            category.key: deque(maxlen=MAX_EVENTS_PER_CATEGORY)
            for category in EVIDENCE_CATEGORIES
        }
        self._dropped: dict[str, int] = dict.fromkeys(self._events, 0)
        self._connection_events: deque[dict[str, Any]] = deque(
            maxlen=MAX_CONNECTION_EVENTS
        )
        self._telemetry: dict[tuple[str, str], _FieldStats] = {}
        # Last reported value per watched field; bounded by the model's fields.
        self._reported: dict[tuple[str, str], Any] = {}

    def _stamp(self) -> dict[str, Any]:
        now = self._monotonic()
        return {
            "at": self._utcnow().isoformat(),
            "seconds_since_capture_start": round(now - self._started, 3),
            "connection": self.connection,
        }

    def connection_started(self) -> None:
        """Begin a new connection epoch (a panel snapshot is about to be read)."""
        self.connection += 1
        self._connection_started = self._monotonic()
        self._connection_events.append({"event": "snapshot_started", **self._stamp()})

    def transport_lost(self) -> None:
        """Record the immediate transport loss, before any reconnect debounce."""
        self._connection_events.append({"event": "transport_lost", **self._stamp()})

    def connection_changed(self, connected: bool) -> None:
        """Record a connection state change reported by the handler."""
        self._connection_events.append(
            {"event": "connected" if connected else "disconnected", **self._stamp()}
        )

    def observe(
        self,
        entries: Iterable[Any],
        objects: Mapping[str, tuple[str, str | None]],
    ) -> None:
        """Record watched fields from raw entries already applied to the model.

        Args:
            entries: The raw objectList entries (malformed ones are skipped).
            objects: objnam -> (objtype, subtype) for objects in the model.
        """
        stamp: dict[str, Any] | None = None
        now = self._monotonic()
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            objnam, params = entry.get("objnam"), entry.get("params")
            if not isinstance(objnam, str) or not isinstance(params, dict):
                continue
            identity = objects.get(objnam)
            if identity is None:
                continue
            objtype, subtype = identity
            for attribute, value in params.items():
                if not isinstance(attribute, str):
                    continue
                categories = [
                    category.key
                    for category in EVIDENCE_CATEGORIES
                    if category.watches(objtype, subtype, attribute)
                ]
                if not categories:
                    continue
                field_key = (objnam, attribute)
                was_present = field_key in self._reported
                if (
                    attribute == MANOVR_ATTR
                    and not was_present
                    and value in (None, "", MANOVR_ATTR)
                ):
                    # Requested from every object; most only echo the key.
                    continue
                old = self._reported.get(field_key)
                changed = (
                    not was_present or old != value or type(old) is not type(value)
                )
                self._reported[field_key] = value
                if TELEMETRY_CATEGORY in categories:
                    self._record_receipt(objnam, attribute, now, changed=changed)
                if not changed:
                    continue
                if stamp is None:
                    stamp = self._stamp()
                event = {
                    **stamp,
                    "objnam": objnam,
                    "objtype": objtype,
                    "attribute": attribute,
                    "before": sanitize_value(old) if was_present else None,
                    "before_present": was_present,
                    "after": sanitize_value(value),
                }
                for key in categories:
                    events = self._events[key]
                    if len(events) == events.maxlen:
                        self._dropped[key] += 1
                    events.append(event)

    def _record_receipt(
        self, objnam: str, attribute: str, now: float, *, changed: bool
    ) -> None:
        stats = self._telemetry.get((objnam, attribute))
        if stats is None or stats.connection != self.connection:
            stats = _FieldStats(connection=self.connection)
            self._telemetry[(objnam, attribute)] = stats
        if stats.last_received is not None:
            gap = now - stats.last_received
            stats.max_gap = gap if stats.max_gap is None else max(stats.max_gap, gap)
        else:
            stats.first_received = now
        stats.receipts += 1
        stats.last_received = now
        stats.last_received_at = self._utcnow()
        if changed:
            stats.last_changed_at = stats.last_received_at

    def events(self, category: str) -> list[dict[str, Any]]:
        """Return a category's recorded changes, oldest first."""
        return list(self._events[category])

    def as_dict(self) -> dict[str, Any]:
        """Return the capture timeline for diagnostics."""
        now = self._monotonic()
        telemetry: dict[str, dict[str, Any]] = {}
        for (objnam, attribute), stats in sorted(self._telemetry.items()):
            current = stats.connection == self.connection
            first_after_connect = None
            if (
                current
                and stats.first_received is not None
                and self._connection_started is not None
            ):
                first_after_connect = round(
                    max(0.0, stats.first_received - self._connection_started), 3
                )
            telemetry.setdefault(objnam, {})[attribute] = {
                "current_connection": current,
                "receipts": stats.receipts,
                "first_receipt_seconds_after_snapshot_start": first_after_connect,
                "last_received_at": (
                    stats.last_received_at.isoformat()
                    if stats.last_received_at
                    else None
                ),
                "seconds_since_last_receipt": (
                    round(now - stats.last_received, 3)
                    if stats.last_received is not None
                    else None
                ),
                "last_changed_at": (
                    stats.last_changed_at.isoformat() if stats.last_changed_at else None
                ),
                "max_receipt_gap_seconds": (
                    round(stats.max_gap, 3) if stats.max_gap is not None else None
                ),
            }
        return {
            "started_at": self.started_at.isoformat(),
            "capture_seconds": round(now - self._started, 3),
            "connection": self.connection,
            "connection_events": list(self._connection_events),
            "changes": {key: list(events) for key, events in self._events.items()},
            "changes_dropped": dict(self._dropped),
            "telemetry_receipts": telemetry,
        }
