"""Opt-in evidence capture: recorder, subscription extras and diagnostics.

Synthetic panel traffic only. These tests establish what the capture records,
not what any field means on real hardware.
"""

import asyncio
from datetime import UTC, datetime, timedelta
import json
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.core import HomeAssistant
from pyintellicenter import ICConnectionError, PoolModel
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.intellicenter import sensor_calibration
from custom_components.intellicenter.const import CONF_EVIDENCE_CAPTURE, DOMAIN
from custom_components.intellicenter.coordinator import (
    DEFAULT_ATTRIBUTES_MAP,
    IntelliCenterCoordinator,
)
from custom_components.intellicenter.diagnostics import (
    async_get_config_entry_diagnostics,
)
from custom_components.intellicenter.evidence import (
    EVIDENCE_CATEGORIES,
    MAX_EVENTS_PER_CATEGORY,
    MAX_VALUE_LENGTH,
    EvidenceRecorder,
    capture_attribute_map,
    sanitize_value,
)

pytestmark = pytest.mark.asyncio

SNAPSHOT = [
    {"objnam": "SYS", "params": {"OBJTYP": "SYSTEM", "SNAME": "System"}},
    {"objnam": "SCH00", "params": {"OBJTYP": "SCHED", "SNAME": "Owner Schedule"}},
    {"objnam": "B1", "params": {"OBJTYP": "BODY", "SUBTYP": "POOL", "SNAME": "Pool"}},
    {"objnam": "H1", "params": {"OBJTYP": "HEATER", "SUBTYP": "HCOMBO"}},
    {"objnam": "S1", "params": {"OBJTYP": "SENSE", "SUBTYP": "POOL"}},
    {"objnam": "CV1", "params": {"OBJTYP": "EXTINSTR", "SUBTYP": "COVER"}},
    {"objnam": "C1", "params": {"OBJTYP": "CHEM", "SUBTYP": "ICHLOR"}},
]
FIELDS = {
    "SYS": {"VER": "3.014", "MODE": "ENGLISH", "MANOVR": "OFF", "VALVE": "SYS"},
    "SCH00": {"STATUS": "ON", "ACT": "OFF", "DAY": "MTWRFAU", "TIME": "19,00,00"},
    "B1": {
        "STATUS": "ON",
        "HTMODE": "0",
        "HEATER": "00000",
        "MODE": "5",
        "HTSRC": "H1",
        "TEMP": "80",
        "LSTTMP": "80",
    },
    "H1": {"BODY": "B1", "COOL": "OFF"},
    "S1": {"STATUS": "OK", "PROBE": "80", "SOURCE": "80", "CALIB": "0"},
    "CV1": {"STATUS": "ON", "POSIT": "OFF", "NORMAL": "ON"},
    "C1": {"SALT": "3200"},
}


def transport(fields: dict[str, dict[str, str]], requests: list[list[dict]]):
    """Answer discovery and subscriptions; record each RequestParamList."""
    connection = MagicMock(connected=False)

    async def connect():
        connection.connected = True

    async def disconnect():
        connection.connected = False

    async def send_request(command, **kwargs):
        if command == "GetParamList":
            if kwargs["condition"] == "OBJTYP=SYSTEM":
                return {
                    "objectList": [
                        {
                            "objnam": "SYS",
                            "params": {
                                "PROPNAME": "Private Pool Name",
                                "SNAME": "System",
                                "VER": "3.014",
                                "MODE": "ENGLISH",
                            },
                        }
                    ]
                }
            return {"objectList": SNAPSHOT}
        assert command == "RequestParamList"
        requested = kwargs["objectList"]
        requests.append(requested)
        return {
            "objectList": [
                {
                    "objnam": item["objnam"],
                    "params": {
                        key: value
                        for key, value in fields.get(item["objnam"], {}).items()
                        if key in item["keys"]
                    },
                }
                for item in requested
            ]
        }

    connection.connect = connect
    connection.disconnect = disconnect
    connection.send_request = AsyncMock(side_effect=send_request)
    return connection


def notify(connection, objnam: str, params: dict[str, str]) -> None:
    """Deliver a NotifyList through the transport's notification callback."""
    connection.set_notification_callback.call_args.args[0](
        {"command": "NotifyList", "objectList": [{"objnam": objnam, "params": params}]}
    )


def requested_keys(requests: list[list[dict]], objnam: str) -> set[str]:
    """Return every key subscribed for one object."""
    return {
        key
        for batch in requests
        for item in batch
        if item["objnam"] == objnam
        for key in item["keys"]
    }


class Clock:
    """Deterministic monotonic and wall clocks."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.base = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)

    def monotonic(self) -> float:
        return self.now

    def utcnow(self) -> datetime:
        return self.base + timedelta(seconds=self.now - 1000.0)


def recorder_with_clock() -> tuple[EvidenceRecorder, Clock]:
    clock = Clock()
    return EvidenceRecorder(monotonic=clock.monotonic, utcnow=clock.utcnow), clock


async def test_recorder_records_schedule_before_and_after() -> None:
    """A STATUS flip is recorded with its prior value and timestamps (#218)."""
    recorder, clock = recorder_with_clock()
    recorder.connection_started()
    objects = {"SCH00": ("SCHED", None)}
    recorder.observe(
        [{"objnam": "SCH00", "params": {"STATUS": "ON", "SNAME": "Owner"}}],
        objects,
    )
    clock.now += 12.5
    recorder.observe(
        [{"objnam": "SCH00", "params": {"STATUS": "OFF"}}],
        objects,
    )
    events = recorder.events("schedules")
    assert [(e["before"], e["before_present"], e["after"]) for e in events] == [
        (None, False, "ON"),
        ("ON", True, "OFF"),
    ]
    assert events[1]["seconds_since_capture_start"] == 12.5
    assert events[1]["at"] == "2026-12-18T12:00:12.500000+00:00"
    assert events[1]["connection"] == 1
    # Names are user-chosen text and never captured.
    assert all(event["attribute"] != "SNAME" for event in events)


async def test_recorder_unchanged_values_are_receipts_not_changes() -> None:
    """Telemetry re-reports count as receipts with gaps, not as changes (#214)."""
    recorder, clock = recorder_with_clock()
    recorder.connection_started()
    objects = {"C1": ("CHEM", "ICHLOR"), "C2": ("CHEM", "ICHEM")}
    clock.now += 2
    recorder.observe([{"objnam": "C1", "params": {"SALT": "3200"}}], objects)
    first_change = recorder.as_dict()["telemetry_receipts"]["C1"]["SALT"][
        "last_changed_at"
    ]
    clock.now += 60
    recorder.observe(
        [
            {"objnam": "C1", "params": {"SALT": "3200"}},
            # IntelliChem SALT is outside the telemetry readback contract.
            {"objnam": "C2", "params": {"SALT": "1"}},
        ],
        objects,
    )
    # Only the first report is a change; the identical re-report is a receipt.
    assert [
        (e["before_present"], e["after"]) for e in recorder.events("telemetry")
    ] == [(False, "3200")]
    receipts = recorder.as_dict()["telemetry_receipts"]
    assert set(receipts) == {"C1"}
    telemetry = next(c for c in EVIDENCE_CATEGORIES if c.key == "telemetry")
    assert telemetry.snapshot_fields("CHEM", "ICHEM") == []
    assert telemetry.snapshot_fields("CHEM", "ICHLOR") == ["SALT"]
    salt = receipts["C1"]["SALT"]
    assert salt["receipts"] == 2
    assert salt["first_receipt_seconds_after_snapshot_start"] == 2
    assert salt["max_receipt_gap_seconds"] == 60
    assert salt["last_changed_at"] == first_change
    # A new connection starts a fresh epoch for recovery timing.
    recorder.connection_changed(False)
    clock.now += 30
    recorder.connection_started()
    clock.now += 5
    recorder.observe(
        [{"objnam": "C1", "params": {"SALT": "3100"}}],
        objects,
    )
    salt = recorder.as_dict()["telemetry_receipts"]["C1"]["SALT"]
    assert salt["receipts"] == 1
    assert salt["first_receipt_seconds_after_snapshot_start"] == 5
    assert salt["max_receipt_gap_seconds"] is None
    assert salt["last_changed_at"] != first_change
    assert recorder.events("telemetry")[-1]["before"] == "3200"
    events = recorder.as_dict()["connection_events"]
    assert [event["event"] for event in events] == [
        "snapshot_started",
        "disconnected",
        "snapshot_started",
    ]


async def test_recorder_categories_are_bounded_independently() -> None:
    """Frequent temperatures cannot evict a schedule change."""
    recorder, _clock = recorder_with_clock()
    objects = {"S1": ("SENSE", "POOL"), "SCH00": ("SCHED", None)}
    recorder.observe([{"objnam": "SCH00", "params": {"STATUS": "OFF"}}], objects)
    for value in range(MAX_EVENTS_PER_CATEGORY + 5):
        recorder.observe([{"objnam": "S1", "params": {"PROBE": str(value)}}], objects)
    timeline = recorder.as_dict()
    assert len(timeline["changes"]["telemetry"]) == MAX_EVENTS_PER_CATEGORY
    assert timeline["changes_dropped"]["telemetry"] == 5
    assert len(timeline["changes"]["schedules"]) == 1
    assert timeline["changes_dropped"]["schedules"] == 0


async def test_recorder_skips_malformed_and_unknown_entries() -> None:
    """Malformed wire entries and objects outside the model are ignored."""
    recorder, _clock = recorder_with_clock()
    recorder.observe(
        [
            "garbage",
            {"objnam": 5, "params": {}},
            {"objnam": "SCH00", "params": "STATUS"},
            {"objnam": "GONE", "params": {"STATUS": "OFF"}},
            {"objnam": "SCH00", "params": {7: "x", "STATUS": {"nested": 1}}},
        ],
        {"SCH00": ("SCHED", None)},
    )
    events = recorder.events("schedules")
    assert len(events) == 1
    assert events[0]["after"] == "<dict>"


async def test_sanitize_value_bounds_strings() -> None:
    """Values are kept as reported but bounded."""
    assert sanitize_value(None) is None
    assert sanitize_value(0) == 0
    assert sanitize_value("00000") == "00000"
    long = "x" * (MAX_VALUE_LENGTH + 10)
    assert sanitize_value(long) == "x" * MAX_VALUE_LENGTH + "…"


async def test_capture_attribute_map_adds_only_read_only_extras() -> None:
    """Capture adds HTSRC to a private copy; the shared default is unchanged."""
    assert "HTSRC" not in DEFAULT_ATTRIBUTES_MAP["BODY"]
    disabled = capture_attribute_map(DEFAULT_ATTRIBUTES_MAP, enabled=False)
    assert disabled == DEFAULT_ATTRIBUTES_MAP
    enabled = capture_attribute_map(DEFAULT_ATTRIBUTES_MAP, enabled=True)
    assert enabled["BODY"] == DEFAULT_ATTRIBUTES_MAP["BODY"] | {"HTSRC"}
    assert "HTSRC" not in DEFAULT_ATTRIBUTES_MAP["BODY"]
    for objtype, keys in DEFAULT_ATTRIBUTES_MAP.items():
        if objtype != "BODY":
            assert enabled[objtype] == keys


async def _start(hass: HomeAssistant, *, capture: bool, connections):
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={},
        title="Private Pool Name",
        options={CONF_EVIDENCE_CAPTURE: True} if capture else {},
    )
    entry.add_to_hass(hass)
    coordinator = IntelliCenterCoordinator(
        hass,
        entry,
        host="192.0.2.10",
        reconnect_delay=0,
        evidence_capture=capture,
    )
    entry.runtime_data = coordinator
    patcher = patch("pyintellicenter.controller.ICConnection", side_effect=connections)
    patcher.start()
    await coordinator.async_start()
    return entry, coordinator, patcher


async def test_capture_disabled_keeps_subscription_and_still_snapshots(
    hass: HomeAssistant,
) -> None:
    """Off by default: no HTSRC request and no timeline, but a usable snapshot."""
    requests: list[list[dict]] = []
    entry, coordinator, patcher = await _start(
        hass, capture=False, connections=[transport(FIELDS, requests)]
    )
    try:
        assert coordinator.evidence is None
        assert "HTSRC" not in requested_keys(requests, "B1")
        diagnostics = await async_get_config_entry_diagnostics(hass, entry)
        evidence = diagnostics["evidence_capture"]
        assert "error" not in evidence
        assert evidence["enabled"] is False
        assert evidence["timeline"] is None
        schedule = evidence["snapshot"]["schedules"]["SCH00"]
        assert schedule["fields"]["STATUS"]["value"] == "ON"
        assert schedule["fields"]["STATUS"]["receipt"]["current_connection"] is True
        # HTSRC is not subscribed, so it is reported missing rather than guessed.
        assert "HTSRC" in evidence["snapshot"]["heaters"]["B1"]["missing"]
    finally:
        await coordinator.async_stop()
        patcher.stop()


async def test_capture_enabled_end_to_end(hass: HomeAssistant) -> None:
    """Real controller, synthetic transport: every issue's section is populated."""
    requests: list[list[dict]] = []
    first = transport(FIELDS, requests)
    recovered = {**FIELDS, "C1": {"SALT": "3100"}}
    second = transport(recovered, [])
    entry, coordinator, patcher = await _start(
        hass, capture=True, connections=[first, second]
    )
    try:
        assert coordinator.evidence is not None
        # The only subscription change is the read-only HTSRC body field.
        assert "HTSRC" in requested_keys(requests, "B1")
        writes = [
            call
            for call in first.send_request.call_args_list
            if call.args[0] not in {"GetParamList", "RequestParamList"}
        ]
        assert writes == []

        # The user disables the schedule in the Pentair app.
        notify(first, "SCH00", {"STATUS": "OFF"})
        notify(first, "CV1", {"POSIT": "ON"})
        await hass.async_block_till_done()

        diagnostics = await async_get_config_entry_diagnostics(hass, entry)
        evidence = diagnostics["evidence_capture"]
        assert "error" not in evidence
        assert evidence["enabled"] is True
        assert evidence["option_set"] is True
        assert evidence["panel"] == {
            "firmware": "3.014",
            "unit_mode": "ENGLISH",
            "connected": True,
        }
        assert evidence["telemetry_refresh"] == {
            "enabled": True,
            "interval_seconds": 60,
        }
        changes = evidence["timeline"]["changes"]
        status = [
            (event["before"], event["after"])
            for event in changes["schedules"]
            if event["attribute"] == "STATUS"
        ]
        assert status == [(None, "ON"), ("ON", "OFF")]
        # Unrelated schedule settings were reported once and did not change.
        day = [event for event in changes["schedules"] if event["attribute"] == "DAY"]
        assert len(day) == 1
        posit = [
            (event["before"], event["after"])
            for event in changes["covers_and_freeze"]
            if event["attribute"] == "POSIT"
        ]
        assert posit == [(None, "OFF"), ("OFF", "ON")]
        assert evidence["advanced_settings_readback"]["SYS"] == {
            "MANOVR": {"raw": "OFF", "recognized": True},
            # Anything but canonical ON/OFF is shown but not recognized.
            "VALVE": {"raw": "SYS", "recognized": False},
        }
        heaters = evidence["snapshot"]["heaters"]
        assert heaters["B1"]["fields"]["HTSRC"]["value"] == "H1"
        assert heaters["B1"]["fields"]["HEATER"]["value"] == "00000"
        assert heaters["H1"]["subtype"] == "HCOMBO"
        assert heaters["H1"]["fields"]["COOL"]["value"] == "OFF"
        # PROBE/SOURCE are snapshot context for calibration, not its timeline.
        assert set(evidence["snapshot"]["calibration"]["S1"]["fields"]) == {
            "STATUS",
            "PROBE",
            "SOURCE",
            "CALIB",
        }
        assert evidence["calibration_controls"]["S1"] == {
            "control": "no_verified_profile",
            "profile_key": ["3.014", "POOL", "ENGLISH"],
            "offset_unit": "°F",
            "verified_limits": None,
        }

        # Telemetry recovery after a reconnect is timestamped per field.
        first.connected = False
        first.set_disconnect_callback.call_args.args[0](ICConnectionError("lost"))
        await asyncio.wait_for(asyncio.shield(coordinator._handler._starter_task), 3)
        assert coordinator.connected
        diagnostics = await async_get_config_entry_diagnostics(hass, entry)
        timeline = diagnostics["evidence_capture"]["timeline"]
        assert timeline["connection"] == 2
        # The initial start has no "connected" event; a fast reconnect is
        # debounced, so its loss appears only as the immediate transport loss.
        assert [event["event"] for event in timeline["connection_events"]] == [
            "snapshot_started",
            "transport_lost",
            "snapshot_started",
            "connected",
        ]
        # Before/after compares with the panel's last report, not with values
        # the integration invalidated locally for the reconnect (#218 review).
        schedule = [
            (event["attribute"], event["before"], event["after"], event["connection"])
            for event in timeline["changes"]["schedules"]
        ]
        assert [entry for entry in schedule if entry[3] == 2] == [
            ("STATUS", "OFF", "ON", 2)
        ]
        salt = timeline["telemetry_receipts"]["C1"]["SALT"]
        assert salt["current_connection"] is True
        assert salt["receipts"] == 1
        assert salt["first_receipt_seconds_after_snapshot_start"] >= 0
        salt_changes = [
            (event["before"], event["after"], event["connection"])
            for event in timeline["changes"]["telemetry"]
            if event["objnam"] == "C1"
        ]
        assert salt_changes == [(None, "3200", 1), ("3200", "3100", 2)]

        # Redaction: no user-chosen names or the property name in the section.
        text = json.dumps(diagnostics["evidence_capture"])
        assert "Owner Schedule" not in text
        assert "Private Pool Name" not in json.dumps(diagnostics)
    finally:
        await coordinator.async_stop()
        patcher.stop()


async def test_capture_failure_never_blocks_updates(hass: HomeAssistant) -> None:
    """A recorder error is logged; the model still applies the panel update."""
    requests: list[list[dict]] = []
    first = transport(FIELDS, requests)
    entry, coordinator, patcher = await _start(hass, capture=True, connections=[first])
    try:
        assert coordinator.evidence is not None
        with patch.object(
            coordinator.evidence, "observe", side_effect=RuntimeError("boom")
        ):
            notify(first, "SCH00", {"STATUS": "OFF"})
        assert coordinator.model["SCH00"]["STATUS"] == "OFF"
    finally:
        await coordinator.async_stop()
        patcher.stop()


async def test_evidence_section_error_is_contained(hass: HomeAssistant) -> None:
    """A failing evidence section leaves the rest of diagnostics intact."""
    requests: list[list[dict]] = []
    entry, coordinator, patcher = await _start(
        hass, capture=False, connections=[transport(FIELDS, requests)]
    )
    try:
        with patch(
            "custom_components.intellicenter.diagnostics.calibration_control_status",
            side_effect=RuntimeError("boom"),
        ):
            diagnostics = await async_get_config_entry_diagnostics(hass, entry)
        assert diagnostics["evidence_capture"] == {
            "error": "Error collecting evidence capture"
        }
        assert "error" not in diagnostics
        assert diagnostics["object_count"] > 0
    finally:
        await coordinator.async_stop()
        patcher.stop()


@pytest.mark.parametrize(
    ("system", "sensor", "supported", "expected"),
    [
        ({"MODE": "ENGLISH", "VER": "3.014"}, {"STATUS": "OK"}, False, "calib"),
        ({"VER": "3.014"}, {"CALIB": "0", "STATUS": "OK"}, False, "unit"),
        (
            {"MODE": "ENGLISH", "VER": "3.014"},
            {"CALIB": "0", "STATUS": "OK", "PROBE": "80"},
            False,
            "profile",
        ),
        (
            {"MODE": "ENGLISH", "VER": "3.014"},
            {"CALIB": "0", "STATUS": "FAULT", "PROBE": "80"},
            True,
            "health",
        ),
        (
            {"MODE": "ENGLISH", "VER": "3.014"},
            {"CALIB": "0", "STATUS": "OK", "PROBE": "80"},
            True,
            "eligible",
        ),
    ],
)
async def test_calibration_control_status_reasons(
    system, sensor, supported, expected
) -> None:
    """Diagnostics name the exact reason a calibration control is absent (#185)."""
    model = PoolModel(DEFAULT_ATTRIBUTES_MAP)
    model.add_objects(
        [
            {"objnam": "SYS", "params": {"OBJTYP": "SYSTEM", **system}},
            {"objnam": "S1", "params": {"OBJTYP": "SENSE", "SUBTYP": "POOL", **sensor}},
        ]
    )
    coordinator = MagicMock()
    coordinator.model = model
    coordinator.controller.get_sensor_probe_reading.return_value = 80
    key = ("3.014", "POOL", "ENGLISH")
    limits = sensor_calibration.CalibrationLimits(-9, 9, 1, "synthetic test")
    with patch.dict(
        sensor_calibration.CALIBRATION_SUPPORT,
        {key: limits} if supported else {},
        clear=True,
    ):
        status = sensor_calibration.calibration_control_status(coordinator, model["S1"])
    assert (
        status
        == {
            "calib": ("calib_not_reported", None),
            "unit": ("unsupported_sensor_or_panel_unit", None),
            "profile": ("no_verified_profile", key),
            "health": ("sensor_not_healthy", key),
            "eligible": ("eligible", key),
        }[expected]
    )


async def test_probe_churn_cannot_evict_calibration_changes() -> None:
    """PROBE/SOURCE are snapshot context for #185, not calibration timeline."""
    recorder, _clock = recorder_with_clock()
    objects = {"S1": ("SENSE", "POOL")}
    recorder.observe([{"objnam": "S1", "params": {"CALIB": "1"}}], objects)
    for value in range(MAX_EVENTS_PER_CATEGORY + 5):
        recorder.observe(
            [{"objnam": "S1", "params": {"PROBE": str(value), "SOURCE": str(value)}}],
            objects,
        )
    calibration = recorder.events("calibration")
    assert [(e["attribute"], e["after"]) for e in calibration] == [("CALIB", "1")]
    assert len(recorder.events("telemetry")) == MAX_EVENTS_PER_CATEGORY


async def test_manual_priority_owner_is_recorded_on_any_object_type() -> None:
    """MANOVR's owner type is unknown, so no reporting object may be missed."""
    recorder, _clock = recorder_with_clock()
    objects = {"X1": ("CIRCUIT", "GENERIC"), "P1": ("PUMP", None)}
    # Unsupported objects echo the key or report nothing; that is not evidence.
    for placeholder in ("MANOVR", "", None):
        recorder.observe([{"objnam": "P1", "params": {"MANOVR": placeholder}}], objects)
    for value in ("OFF", "OFF", "ON", "MANOVR"):
        recorder.observe([{"objnam": "X1", "params": {"MANOVR": value}}], objects)
    assert [
        (e["objnam"], e["objtype"], e["before"], e["after"])
        for e in recorder.events("advanced_settings")
    ] == [
        ("X1", "CIRCUIT", None, "OFF"),
        ("X1", "CIRCUIT", "OFF", "ON"),
        ("X1", "CIRCUIT", "ON", "MANOVR"),
    ]


async def test_capture_preprocessing_failure_never_blocks_updates(
    hass: HomeAssistant,
) -> None:
    """Any capture failure, not only observe(), leaves the update applied."""
    requests: list[list[dict]] = []
    first = transport(FIELDS, requests)
    entry, coordinator, patcher = await _start(hass, capture=True, connections=[first])
    try:
        with patch(
            "custom_components.intellicenter.coordinator._evidence_objects",
            side_effect=RuntimeError("boom"),
        ):
            notify(first, "SCH00", {"STATUS": "OFF"})
        assert coordinator.model["SCH00"]["STATUS"] == "OFF"
    finally:
        await coordinator.async_stop()
        patcher.stop()
