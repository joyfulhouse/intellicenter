"""Diagnostics show what the panel listed, including objects the model skips."""

import json
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.intellicenter.coordinator import IntelliCenterCoordinator
from custom_components.intellicenter.diagnostics import (
    async_get_config_entry_diagnostics,
)

POOL = {"objnam": "B1101", "params": {"OBJTYP": "BODY", "SNAME": "Pool"}}
USER = {"objnam": "U0001", "params": {"OBJTYP": "PERMIT", "SNAME": "Private User"}}
TYPED = {"objnam": "SCH00", "params": {"OBJTYP": "SCHED", "SNAME": "Pool"}}
# The panel echoes a field name back when it has no value for it.
ECHOED = {"objnam": "SCH00", "params": {"OBJTYP": "OBJTYP", "SNAME": "Private Name"}}


def panel(objects: list):
    """Return a connection to a synthetic panel that lists these objects."""
    connection = MagicMock(connected=False)

    async def connect():
        connection.connected = True

    async def disconnect():
        connection.connected = False

    async def send_request(command, **kwargs):
        if command == "RequestParamList":
            return {"objectList": []}
        assert command == "GetParamList"
        if kwargs["condition"] == "OBJTYP=SYSTEM":
            system = {"PROPNAME": "Home", "SNAME": "System", "VER": "3.014"}
            return {
                "objectList": [
                    {"objnam": "SYS", "params": {**system, "MODE": "ENGLISH"}}
                ]
            }
        return {"objectList": objects}

    connection.connect = connect
    connection.disconnect = disconnect
    connection.send_request = AsyncMock(side_effect=send_request)
    return connection


async def object_lists(hass: HomeAssistant, *panels: list) -> list[dict]:
    """Connect once per panel state and return each diagnostics section."""
    entry = MockConfigEntry(domain="intellicenter", data={"host": "192.0.2.218"})
    entry.add_to_hass(hass)
    coordinator = IntelliCenterCoordinator(hass, entry, host="192.0.2.218")
    entry.runtime_data = coordinator
    sections = []
    with patch(
        "pyintellicenter.controller.ICConnection",
        side_effect=[panel(objects) for objects in panels],
    ):
        for _ in panels:
            await coordinator.async_start()
            try:
                result = await async_get_config_entry_diagnostics(hass, entry)
            finally:
                await coordinator.async_stop()
            assert "error" not in result
            assert "Private" not in json.dumps(result["panel_object_list"])
            sections.append(result["panel_object_list"])
    return sections


@pytest.mark.parametrize(
    ("schedules", "types", "without_type"),
    [
        ([TYPED], {"BODY": 1, "PERMIT": 1, "SCHED": 1}, []),
        ([ECHOED], {"BODY": 1, "PERMIT": 1}, ["SCH00"]),
        ([], {"BODY": 1, "PERMIT": 1}, []),
    ],
    ids=["listed", "listed without a type", "not listed"],
)
async def test_missing_schedule_can_be_explained(
    hass: HomeAssistant, schedules: list, types: dict, without_type: list
) -> None:
    """An omitted schedule differs from one listed without a type (#218)."""
    objects = [POOL, USER, *schedules]

    assert await object_lists(hass, objects) == [
        {"entries": len(objects), "types": types, "without_type": without_type}
    ]


async def test_reconnect_replaces_the_list(hass: HomeAssistant) -> None:
    """The section describes the latest connect only."""
    first, second = await object_lists(hass, [POOL, ECHOED], [POOL, TYPED])

    assert first["without_type"] == ["SCH00"]
    assert second == {
        "entries": 2,
        "types": {"BODY": 1, "SCHED": 1},
        "without_type": [],
    }


async def test_malformed_entries_do_not_break_startup(hass: HomeAssistant) -> None:
    """The library tolerates malformed entries, so the summary must as well."""
    malformed = [{"objnam": "X1"}, {"objnam": "X2", "params": None}]

    (section,) = await object_lists(hass, [POOL, *malformed])

    assert section["types"] == {"BODY": 1}
    assert section["without_type"] == ["X1", "X2"]
