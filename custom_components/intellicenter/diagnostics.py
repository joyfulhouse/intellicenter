"""Diagnostics support for Intellicenter.

This module provides diagnostic information for troubleshooting the integration.
IP addresses, credentials and owner contact or location details are redacted.
Equipment names are kept, because reports are hard to follow without them.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from pyintellicenter import (
    MODE_ATTR,
    SNAME_ATTR,
    SYSTEM_TYPE,
    VER_ATTR,
    PoolObject,
)

from . import IntelliCenterConfigEntry, telemetry_options
from .advanced_settings import (
    CONFIGURATION_SETTINGS,
    MANOVR_ATTR,
    manual_priority_supported,
)
from .const import CONF_EVIDENCE_CAPTURE
from .coordinator import IntelliCenterCoordinator
from .evidence import EVIDENCE_CATEGORIES, sanitize_value
from .restrictions import supports_restriction_context
from .sensor_calibration import (
    CALIBRATION_SUPPORT,
    PANEL_UNITS,
    calibration_control_status,
)

# Keys to redact from diagnostics output for privacy
TO_REDACT = {
    CONF_HOST,  # IP address
    "host",
    "ip",
    "IP",
    "HOST",
    "PROPNAME",  # Pool system name (could identify the owner)
    "propName",
    # The config flow sets the entry title to PROPNAME, so an unredacted title
    # leaks the exact value the PROPNAME entries above are hiding.
    "title",
}


REDACTED = "**REDACTED**"
# Masked even when empty: whether a passcode is set is itself sensitive.
CREDENTIAL_KEYS = frozenset({"passwrd", "password", "passcode"})
# Owner contact and location fields pyintellicenter documents for the panel.
# The integration requests none of them, but the model keeps any field a panel
# sends. Compared case-insensitively.
PERSONAL_KEYS = frozenset(
    {
        "address",
        "city",
        "zip",
        "country",
        "email",
        "email2",
        "phone",
        "phone2",
        "locx",
        "locy",
    }
)
# On the system object these are the owner's name and state. A panel report can
# replace an object's type or nest data in an unexpected field, so they are masked
# by default. Nothing needs them on equipment, whose friendly name is in SNAME.
OWNER_KEYS = frozenset({"name", "state"})
# The one section that uses such a key ("state") for this integration's own
# output. It holds no raw panel fields.
OWN_OUTPUT_SECTION = "restriction_contexts"


def _fold(value: Any) -> str | None:
    """Return a string for case-insensitive comparison, or None."""
    return value.casefold() if isinstance(value, str) else None


def _redact_private(value: Any, *, mask_owner: bool = True) -> Any:
    """Mask credentials and personal fields at any depth, in any key casing.

    Evidence records name their field under ``attribute``, so their values are
    masked by that name.
    """
    if isinstance(value, (list, tuple)):
        return [_redact_private(item, mask_owner=mask_owner) for item in value]
    if not isinstance(value, Mapping):
        return value
    personal = PERSONAL_KEYS | OWNER_KEYS if mask_owner else PERSONAL_KEYS
    personal_record = any(
        _fold(key) == "attribute" and _fold(item) in personal
        for key, item in value.items()
    )

    result: dict[Any, Any] = {}
    for key, item in value.items():
        folded = _fold(key)
        if folded in CREDENTIAL_KEYS or (
            item not in (None, "")
            and (
                folded in personal
                or (personal_record and folded in {"before", "after"})
            )
        ):
            result[key] = REDACTED
        else:
            result[key] = _redact_private(item, mask_owner=mask_owner)
    return result


def _object_properties(obj: PoolObject) -> dict[str, Any]:
    """Return an object's reported fields without the installation identifier.

    The system object's ``SNAME`` is a generated value that identifies the
    installation. On every other object it is the friendly name.
    """
    properties = dict(obj.properties)
    if obj.objtype == SYSTEM_TYPE and properties.get(SNAME_ATTR):
        properties[SNAME_ATTR] = REDACTED
    return properties


def _redact(diagnostics_data: dict[str, Any]) -> dict[str, Any]:
    """Return the download with everything private masked."""
    private = {
        section: _redact_private(content, mask_owner=section != OWN_OUTPUT_SECTION)
        for section, content in diagnostics_data.items()
    }
    return dict(async_redact_data(private, TO_REDACT))


def _cached_receipts(controller: Any) -> Callable[[str, str], Any] | None:
    """Read each field receipt once per download, shared by every section."""
    reader = getattr(controller, "field_receipt", None)
    if not callable(reader):
        return None
    cache: dict[tuple[str, str], Any] = {}

    def read(objnam: str, attribute: str) -> Any:
        if (objnam, attribute) not in cache:
            cache[(objnam, attribute)] = reader(objnam, attribute)
        return cache[(objnam, attribute)]

    return read


def _evidence_capture(
    entry: IntelliCenterConfigEntry,
    coordinator: IntelliCenterCoordinator,
    receipt_reader: Callable[[str, str], Any] | None,
) -> dict[str, Any]:
    """Return the per-issue evidence snapshot and, if enabled, its timeline.

    Values are reported exactly as received (bounded in length), with each
    field's local receipt. A missing field is listed under ``missing``; it is
    not the same as a field the panel reported as empty or NULL.
    """
    snapshot: dict[str, dict[str, Any]] = {}
    for category in EVIDENCE_CATEGORIES:
        objects: dict[str, Any] = {}
        for obj in coordinator.model:
            watched = category.snapshot_fields(obj.objtype, obj.subtype)
            if not watched:
                continue
            present = obj.attribute_keys
            fields: dict[str, Any] = {}
            for attribute in watched:
                if attribute not in present:
                    continue
                fields[attribute] = {
                    "value": sanitize_value(obj[attribute]),
                    "receipt": (
                        receipt_reader(obj.objnam, attribute)
                        if receipt_reader is not None
                        else None
                    ),
                }
            objects[obj.objnam] = {
                "objtype": obj.objtype,
                "subtype": obj.subtype,
                "fields": fields,
                "missing": [key for key in watched if key not in present],
            }
        snapshot[category.key] = objects

    systems = coordinator.model.get_by_type(SYSTEM_TYPE)
    system = systems[0] if len(systems) == 1 else None
    panel_mode = system[MODE_ATTR] if system is not None else None
    calibration: dict[str, Any] = {}
    for objnam in snapshot.get("calibration", {}):
        sensor = coordinator.model[objnam]
        if sensor is None or sensor.objtype == SYSTEM_TYPE:
            continue
        status, key = calibration_control_status(coordinator, sensor)
        limits = CALIBRATION_SUPPORT.get(key) if key is not None else None
        calibration[objnam] = {
            "control": status,
            "profile_key": list(key) if key is not None else None,
            "offset_unit": PANEL_UNITS.get(panel_mode)
            if isinstance(panel_mode, str)
            else None,
            "verified_limits": (
                {
                    "minimum": limits.minimum,
                    "maximum": limits.maximum,
                    "step": limits.step,
                    "evidence": limits.evidence,
                }
                if limits is not None
                else None
            ),
        }

    advanced: dict[str, Any] = {}
    for obj in coordinator.model:
        settings = {
            setting.key: setting
            for setting in CONFIGURATION_SETTINGS
            if setting.object_type == obj.objtype
        }
        values: dict[str, Any] = {}
        if MANOVR_ATTR in obj.attribute_keys:
            raw = obj[MANOVR_ATTR]
            values[MANOVR_ATTR] = {
                "raw": sanitize_value(raw),
                "recognized": manual_priority_supported(raw),
            }
        for setting_key, setting in settings.items():
            if setting_key in obj.attribute_keys:
                raw = obj[setting_key]
                values[setting_key] = {
                    "raw": sanitize_value(raw),
                    "recognized": setting.state(raw) is not None,
                }
        if values:
            advanced[obj.objnam] = values

    enabled, interval = telemetry_options(entry)
    # Read defensively: tests and older runtime objects may lack the attribute.
    recorder = getattr(coordinator, "evidence", None)
    return {
        "enabled": recorder is not None,
        "option_set": entry.options.get(CONF_EVIDENCE_CAPTURE) is True,
        "issues": {category.key: category.issue for category in EVIDENCE_CATEGORIES},
        "panel": {
            "firmware": sanitize_value(system[VER_ATTR]) if system else None,
            "unit_mode": sanitize_value(panel_mode),
            "connected": coordinator.connected,
        },
        "telemetry_refresh": {
            "enabled": enabled,
            "interval_seconds": interval if enabled else None,
        },
        "snapshot": snapshot,
        "calibration_controls": calibration,
        "advanced_settings_readback": advanced,
        "timeline": recorder.as_dict() if recorder is not None else None,
    }


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: IntelliCenterConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry.

    Args:
        hass: The Home Assistant instance.
        entry: The config entry to get diagnostics for.

    Returns:
        Dictionary containing redacted diagnostic information.
    """
    # Start with basic entry info that's always available
    diagnostics_data: dict[str, Any] = {
        "entry": {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "data": dict(entry.data),
            "options": dict(entry.options),
        },
    }

    try:
        # ``runtime_data`` is typed as the coordinator, but Home Assistant deletes
        # it when the entry unloads (and it is unset before the entry loads), so
        # read it defensively: ``getattr`` yields ``None`` instead of raising if
        # it is absent.
        coordinator: IntelliCenterCoordinator | None = getattr(
            entry, "runtime_data", None
        )
        if coordinator is None:
            diagnostics_data["error"] = "Coordinator not found"
            return _redact(diagnostics_data)

        controller = coordinator.controller

        # Collect pool object information
        objects = [
            {
                "objnam": obj.objnam,
                "objtype": obj.objtype,
                "subtype": obj.subtype,
                "properties": _object_properties(obj),
            }
            for obj in coordinator.model
        ]

        # Include system info if available
        system_info: dict[str, Any] = {}
        if coordinator.system_info:
            system_info = {
                "sw_version": coordinator.system_info.sw_version,
                "uses_metric": coordinator.system_info.uses_metric,
            }

        # Include connection state
        connection_state: dict[str, Any] = {
            "connected": coordinator.connected,
            "last_outage": coordinator.last_outage,
        }

        # Include connection metrics for observability if available
        if hasattr(controller, "metrics") and controller.metrics:
            connection_state["metrics"] = controller.metrics.to_dict()

        # Count objects by type for summary
        object_types: dict[str, int] = {}
        for obj in coordinator.model:
            obj_type = obj.objtype
            object_types[obj_type] = object_types.get(obj_type, 0) + 1

        diagnostics_data["system_info"] = system_info
        diagnostics_data["connection_state"] = connection_state
        diagnostics_data["object_count"] = len(objects)
        diagnostics_data["object_types"] = object_types
        # What the panel listed on the latest connect, before the model filters it.
        diagnostics_data["panel_object_list"] = getattr(
            coordinator, "panel_object_list", None
        )
        diagnostics_data["objects"] = objects
        diagnostics_data[OWN_OUTPUT_SECTION] = {
            obj.objnam: coordinator.restrictions.assess(
                obj.objnam, connected=coordinator.connected
            ).as_dict()
            for obj in coordinator.model
            if supports_restriction_context(obj)
        }
        receipt_reader = _cached_receipts(controller)
        receipt_objects: dict[str, dict[str, Any]] = {}
        if receipt_reader is not None:
            for target in diagnostics_data[OWN_OUTPUT_SECTION]:
                for objnam, attributes in coordinator.restrictions.dependencies(
                    target
                ).items():
                    fields = receipt_objects.setdefault(objnam, {})
                    for attribute in sorted(attributes or ()):
                        if attribute not in fields:
                            fields[attribute] = receipt_reader(objnam, attribute)
        diagnostics_data["restriction_field_receipts"] = {
            "supported": receipt_reader is not None,
            "objects": receipt_objects,
        }
        try:
            diagnostics_data["evidence_capture"] = _evidence_capture(
                entry, coordinator, receipt_reader
            )
        except Exception:
            # Keep the rest of the download usable if one section fails.
            diagnostics_data["evidence_capture"] = {
                "error": "Error collecting evidence capture"
            }

    except Exception:
        # Exception messages may contain raw permission responses or credentials.
        diagnostics_data["error"] = "Error collecting diagnostics"

    # Redact sensitive information before returning
    return _redact(diagnostics_data)
