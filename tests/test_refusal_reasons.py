"""Refused controls and unknown diagnostics explain themselves.

Every refusal below happens before anything is sent to the panel, so the error
names the reason instead of reporting a failed command (#185, #186). The heater
diagnostic names why it is unknown without ever reporting on (#183).
"""

from __future__ import annotations

from unittest.mock import MagicMock, PropertyMock, patch

from homeassistant.exceptions import HomeAssistantError
from pyintellicenter import BODY_TYPE, HEATER_TYPE, SYSTIM_TYPE, PoolModel, PoolObject
import pytest

from custom_components.intellicenter.advanced_settings import MANOVR_ATTR
from custom_components.intellicenter.binary_sensor import HeaterBinarySensor
from custom_components.intellicenter.coordinator import DEFAULT_ATTRIBUTES_MAP
from custom_components.intellicenter.sensor_calibration import (
    CALIBRATION_SUPPORT,
    CalibrationLimits,
    build_calibration_entities,
)
from custom_components.intellicenter.switch import (
    ManualPrioritySwitch,
    _build_entities as build_switches,
)

FIRMWARE = "synthetic-contract-only"


def _heater(body: str | None = "B1") -> PoolObject:
    params = {"OBJTYP": HEATER_TYPE, "SNAME": "Heater"}
    if body is not None:
        params["BODY"] = body
    return PoolObject("H1", params)


def _body(objnam: str = "B1", **params: str) -> PoolObject:
    return PoolObject(objnam, {"OBJTYP": BODY_TYPE, "SNAME": "Pool", **params})


@pytest.mark.parametrize(
    ("heater_body", "bodies", "state", "reason", "considered"),
    [
        (None, [], None, "no_body_association", []),
        ("B1 B2", [_body("B1", STATUS="OFF")], None, "associated_body_missing", ["B1"]),
        ("B1", [_body("B1", HTMODE="0")], None, "body_status_unknown", ["B1"]),
        (
            "B1",
            [_body("B1", STATUS="ON", HTMODE="heat")],
            None,
            "body_activity_malformed",
            ["B1"],
        ),
        (
            "B1",
            [_body("B1", STATUS="ON", HTMODE="1")],
            None,
            "body_active_source_unverified",
            ["B1"],
        ),
        (
            "B1",
            [
                _body("B1", STATUS="ON", HTMODE="00"),
                # HCOMBO bodies can select this heater with HEATER outside BODY.
                _body("B2", STATUS="OFF", HEATER="H1", HTMODE="4"),
            ],
            False,
            "all_bodies_idle",
            ["B1", "B2"],
        ),
    ],
)
async def test_heater_activity_reason(
    mock_coordinator: MagicMock, heater_body, bodies, state, reason, considered
) -> None:
    """The attribute names why the state is unknown and agrees with is_on."""
    mock_coordinator.model = MagicMock()
    mock_coordinator.model.get_by_type.return_value = bodies
    sensor = HeaterBinarySensor(mock_coordinator, _heater(heater_body))
    assert sensor.is_on is state
    attributes = sensor.extra_state_attributes
    assert attributes["activity_reason"] == reason
    assert attributes["considered_bodies"] == considered
    # Existing identity attributes are retained.
    assert attributes["OBJNAM"] == "H1"


def _priority_switch(coordinator: MagicMock, *owners: tuple[str, object]):
    coordinator.model = PoolModel(DEFAULT_ATTRIBUTES_MAP)
    objects = [
        coordinator.model.add_object(objnam, {"OBJTYP": SYSTIM_TYPE, MANOVR_ATTR: raw})
        for objnam, raw in owners
    ]
    switches = [
        entity
        for entity in build_switches(coordinator, list(coordinator.model))
        if isinstance(entity, ManualPrioritySwitch)
    ]
    return switches[0], objects


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ("disconnect", "panel_not_connected"),
        ("unrecognized", "manual_priority_unconfirmed"),
        ("second_owner", "manual_priority_ambiguous"),
        ("moved", "manual_priority_ambiguous"),
    ],
)
async def test_manual_priority_refusal_names_reason(
    mock_coordinator: MagicMock, change, expected
) -> None:
    """A refused MANOVR write is not reported as a failed command (#186)."""
    switch, (owner,) = _priority_switch(mock_coordinator, ("OWNER", "OFF"))
    type(mock_coordinator).connected = PropertyMock(return_value=True)
    assert switch.available
    if change == "disconnect":
        type(mock_coordinator).connected = PropertyMock(return_value=False)
    elif change == "unrecognized":
        owner.update({MANOVR_ATTR: "MANOVR"})
    elif change == "second_owner":
        mock_coordinator.model.add_object(
            "OTHER", {"OBJTYP": SYSTIM_TYPE, MANOVR_ATTR: "ON"}
        )
    else:
        owner.update({MANOVR_ATTR: "MANOVR"})
        mock_coordinator.model.add_object(
            "OTHER", {"OBJTYP": SYSTIM_TYPE, MANOVR_ATTR: "ON"}
        )
    # The real availability gate refuses; nothing is patched around it.
    assert not switch.available
    with pytest.raises(HomeAssistantError) as error:
        await switch.async_turn_on()
    assert error.value.translation_key == expected
    mock_coordinator.controller.request_changes.assert_not_called()


SENSOR = {
    "OBJTYP": "SENSE",
    "SUBTYP": "POOL",
    "SNAME": "Water 1",
    "STATUS": "OK",
    "PROBE": "20",
    "SOURCE": "20",
    "CALIB": "0",
}


@pytest.fixture
def calibration_number(mock_coordinator: MagicMock):
    """A calibration number under synthetic (not device) policy."""
    with patch.dict(CALIBRATION_SUPPORT, clear=True):
        CALIBRATION_SUPPORT[FIRMWARE, "POOL", "METRIC"] = CalibrationLimits(
            -4, 6, 1, "Synthetic test policy, not device evidence"
        )
        mock_coordinator.model = PoolModel(DEFAULT_ATTRIBUTES_MAP)
        system = mock_coordinator.model.add_object(
            "SYS", {"OBJTYP": "SYSTEM", "MODE": "METRIC", "VER": FIRMWARE}
        )
        sensor = mock_coordinator.model.add_object("water-west", SENSOR)
        mock_coordinator.controller.get_sensor_probe_reading.return_value = 20
        mock_coordinator.controller.get_sensor_calibration.return_value = 0
        type(mock_coordinator).connected = PropertyMock(return_value=True)
        number = build_calibration_entities(mock_coordinator, [sensor])[0]
        assert number.available
        yield mock_coordinator, number, system, sensor


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ("disconnect", "panel_not_connected"),
        ("firmware", "calibration_profile_unverified"),
        ("unhealthy", "calibration_sensor_not_healthy"),
        ("malformed", "calibration_readback_invalid"),
        ("out_of_range", "calibration_readback_invalid"),
        ("stale", "calibration_readback_pending"),
        ("removed", "calibration_unavailable"),
    ],
)
async def test_calibration_refusal_names_reason(
    calibration_number, change, expected
) -> None:
    """A refused calibration write says which gate stopped it (#185)."""
    coordinator, number, system, sensor = calibration_number
    if change == "disconnect":
        type(coordinator).connected = PropertyMock(return_value=False)
    elif change == "firmware":
        system.update({"VER": "3.014"})
    elif change == "unhealthy":
        sensor.update({"STATUS": "FAULT"})
    elif change == "malformed":
        sensor.update({"CALIB": "bad"})
    elif change == "out_of_range":
        sensor.update({"CALIB": "7"})
    elif change == "stale":
        # Not yet re-read on this connection (valid value, unconfirmed freshness).
        coordinator.calibration_is_fresh.return_value = False
    else:
        coordinator.model.remove_object(sensor.objnam)
    with pytest.raises(HomeAssistantError) as exc:
        await number.async_set_native_value(1)
    assert exc.value.translation_key == expected
    if expected == "calibration_profile_unverified":
        assert exc.value.translation_placeholders == {
            "firmware": "3.014",
            "subtype": "POOL",
            "mode": "METRIC",
        }
    coordinator.controller.request_changes.assert_not_called()
