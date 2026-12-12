"""Schedule observations with a real controller and synthetic transport."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.core import HomeAssistant
from pyintellicenter import ICConnectionError
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    MockEntityPlatform,
)

from custom_components.intellicenter.binary_sensor import ScheduleBinarySensor
from custom_components.intellicenter.coordinator import IntelliCenterCoordinator
from custom_components.intellicenter.switch import PoolSchedule


def transport(fields):
    """Answer only discovery and subscription requests."""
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
                                "PROPNAME": "Pool",
                                "SNAME": "System",
                                "VER": "3.014",
                                "MODE": "ENGLISH",
                            },
                        }
                    ]
                }
            return {
                "objectList": [
                    {"objnam": "SCH00", "params": {"OBJTYP": "SCHED", "SNAME": "Pool"}}
                ]
            }
        assert command == "RequestParamList"
        return {"objectList": [{"objnam": "SCH00", "params": fields}]}

    connection.connect = connect
    connection.disconnect = disconnect
    connection.send_request = AsyncMock(side_effect=send_request)
    return connection


@pytest.mark.parametrize(
    ("fields", "expected", "late"),
    [
        ({}, ("unknown", "unknown"), False),
        ({}, ("unknown", "unknown"), True),
        ({"STATUS": "ON"}, ("on", "unknown"), False),
        ({"ACT": "OFF"}, ("unknown", "off"), False),
        ({"STATUS": "INVALID", "ACT": "INVALID"}, ("unknown", "unknown"), False),
        ({"STATUS": "OFF", "ACT": "ON"}, ("off", "on"), False),
    ],
)
async def test_schedule_reconnect(hass: HomeAssistant, fields, expected, late):
    """A fast reconnect cannot reuse an omitted enabled or running value."""
    entry = MockConfigEntry(domain="intellicenter", data={})
    entry.add_to_hass(hass)
    coordinator = IntelliCenterCoordinator(
        hass, entry, host="192.0.2.218", reconnect_delay=0
    )
    initial = {"STATUS": "OFF", "ACT": "ON"}
    first, second = transport(initial), transport(fields)
    platforms = []
    with patch("pyintellicenter.controller.ICConnection", side_effect=[first, second]):
        try:
            await coordinator.async_start()
            schedule = coordinator.model["SCH00"]
            switch = PoolSchedule(coordinator, schedule)
            running = ScheduleBinarySensor(coordinator, schedule)
            for domain, entity in (("switch", switch), ("binary_sensor", running)):
                platform = MockEntityPlatform(
                    hass, domain=domain, platform_name="intellicenter"
                )
                platform.config_entry = entry
                platforms.append(platform)
                entity._attr_entity_registry_enabled_default = True
                await platform.async_add_entities([entity])

            def states():
                return tuple(
                    hass.states.get(entity.entity_id).state
                    for entity in (switch, running)
                )

            assert states() == ("off", "on")
            if late:

                async def late_notification():
                    first.set_notification_callback.call_args.args[0](
                        {
                            "command": "NotifyList",
                            "objectList": [{"objnam": "SCH00", "params": initial}],
                        }
                    )

                first.disconnect = late_notification
            first.connected = False
            first.set_disconnect_callback.call_args.args[0](ICConnectionError("lost"))
            await asyncio.wait_for(
                asyncio.shield(coordinator._handler._starter_task), 3
            )
            assert coordinator.connected and coordinator.model["SCH00"] is schedule
            assert states() == expected
            for entity in (switch, running):
                status = hass.states.get(entity.entity_id).attributes.get("Status")
                assert status == (
                    None if expected[0] == "unknown" else fields["STATUS"]
                )
            second.set_notification_callback.call_args.args[0](
                {
                    "command": "NotifyList",
                    "objectList": [{"objnam": "SCH00", "params": initial}],
                }
            )
            await hass.async_block_till_done()
            assert states() == ("off", "on")
            await coordinator.controller.get_all_objects(["OBJTYP"])
            assert (switch.is_on, running.is_on) == (False, True)
        finally:
            for platform in platforms:
                await platform.async_reset()
            await coordinator.async_stop()


async def test_schedule_removed_or_replaced(hass: HomeAssistant):
    """Retiring entities must not report a different object's state."""
    entry = MockConfigEntry(domain="intellicenter", data={})
    coordinator = IntelliCenterCoordinator(hass, entry, host="192.0.2.218")
    schedule = coordinator.model.add_object(
        "SCH00", {"OBJTYP": "SCHED", "STATUS": "ON", "ACT": "OFF"}
    )
    switch = PoolSchedule(coordinator, schedule)
    running = ScheduleBinarySensor(coordinator, schedule)
    assert (switch.is_on, running.is_on) == (True, False)
    schedule.update({"OBJTYP": "CIRCUIT"})
    assert (switch.is_on, running.is_on) == (None, None)
    schedule.update({"OBJTYP": "SCHED"})
    coordinator.model.remove_object("SCH00")
    assert (switch.is_on, running.is_on) == (None, None)
    for params in (
        {"OBJTYP": "SCHED"},
        {"OBJTYP": "SCHED", "STATUS": "INVALID"},
        {"OBJTYP": "SCHED", "STATUS": "ON", "ACT": "OFF"},
        {"OBJTYP": "CIRCUIT", "STATUS": "ON"},
    ):
        coordinator.model.add_object("SCH00", params)
        assert (switch.is_on, running.is_on) == (None, None)
        assert not switch.extra_state_attributes and not running.extra_state_attributes
        with patch.object(switch, "async_write_ha_state") as write:
            coordinator.data = {"SCH00": {"STATUS": "ON"}}
            switch._handle_coordinator_update()
            write.assert_not_called()
        coordinator.model.remove_object("SCH00")
