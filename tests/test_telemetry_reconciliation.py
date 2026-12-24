"""Home Assistant entity regressions for authoritative telemetry readbacks."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pyintellicenter import BODY_TYPE, CHEM_TYPE, SENSE_TYPE
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    MockEntityPlatform,
    async_fire_time_changed,
)

from custom_components.intellicenter import async_unload_entry
from custom_components.intellicenter.climate import PoolClimate
from custom_components.intellicenter.const import (
    CONF_TELEMETRY_ENABLED,
    CONF_TELEMETRY_INTERVAL,
)
from custom_components.intellicenter.coordinator import IntelliCenterCoordinator
from custom_components.intellicenter.sensor import (
    BodyLiveTemperatureSensor,
    PoolSensor,
    SensorProbeReading,
)
from custom_components.intellicenter.water_heater import PoolWaterHeater

SNAPSHOT = [
    {
        "objnam": "AIR",
        "params": {"OBJTYP": SENSE_TYPE, "SNAME": "Air", "SOURCE": "70", "PROBE": "72"},
    },
    {
        "objnam": "WATER",
        "params": {
            "OBJTYP": SENSE_TYPE,
            "SNAME": "Water",
            "SOURCE": "80",
            "PROBE": "82",
        },
    },
    {
        "objnam": "POOL1",
        "params": {
            "OBJTYP": BODY_TYPE,
            "SUBTYP": "POOL",
            "SNAME": "Pool",
            "STATUS": "ON",
            "HEATER": "HTR01",
            "HTMODE": "1",
            "TEMP": "80",
            "LSTTMP": "79",
        },
    },
    {
        "objnam": "ICHLOR1",
        "params": {
            "OBJTYP": CHEM_TYPE,
            "SUBTYP": "ICHLOR",
            "SNAME": "Salt",
            "SALT": "3000",
        },
    },
]

STALE_READBACK = [
    {"objnam": "AIR", "params": {"SOURCE": "70", "PROBE": "72"}},
    {"objnam": "WATER", "params": {"SOURCE": "80", "PROBE": "82"}},
    {"objnam": "POOL1", "params": {"TEMP": "80", "LSTTMP": "79"}},
    {"objnam": "ICHLOR1", "params": {"SALT": "3000"}},
]

AUTHORITATIVE_READBACK = [
    {"objnam": "AIR", "params": {"SOURCE": "68", "PROBE": "69"}},
    {"objnam": "WATER", "params": {"SOURCE": "77", "PROBE": "78"}},
    {"objnam": "POOL1", "params": {"TEMP": "76", "LSTTMP": "75"}},
    {"objnam": "ICHLOR1", "params": {"SALT": "3200"}},
]


class FakeConnection:
    """Provide protocol responses while retaining the real controller path."""

    connected = False

    def __init__(self, *_args: object, **_kwargs: object) -> None:
        self.notification_callback = None
        self.authoritative = False

    async def connect(self) -> None:
        self.connected = True

    async def disconnect(self) -> None:
        self.connected = False

    def set_notification_callback(self, callback) -> None:
        self.notification_callback = callback

    def set_disconnect_callback(self, callback) -> None:
        self.disconnect_callback = callback

    def add_notification_observer(self, _callback):
        return lambda: None

    async def send_request(self, command: str, **kwargs):
        if command == "RequestParamList":
            return {"objectList": []}
        assert command == "GetParamList"
        if kwargs.get("condition") == "OBJTYP=SYSTEM":
            return {
                "objectList": [
                    {
                        "objnam": "SYS",
                        "params": {
                            "OBJTYP": "SYSTEM",
                            "SNAME": "System",
                            "MODE": "ENGLISH",
                            "PROPNAME": "Synthetic pool",
                            "VER": "1.064",
                        },
                    }
                ]
            }
        return {
            "objectList": AUTHORITATIVE_READBACK
            if self.authoritative
            else STALE_READBACK
        }


def telemetry_workers() -> set[asyncio.Task]:
    """Find the running reconciliation tasks without accessing private fields."""
    return {
        task
        for task in asyncio.all_tasks()
        if task.get_name() == "intellicenter-telemetry-reconcile"
    }


async def save_options(hass: HomeAssistant, entry: MockConfigEntry, **options) -> None:
    """Save options through the real options flow and let the reload finish."""
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], options
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()


async def test_options_reload_replaces_telemetry_worker(hass: HomeAssistant) -> None:
    """Exercise the actual options flow reload with periodic reads off and on."""
    entry = MockConfigEntry(
        domain="intellicenter",
        data={CONF_HOST: "192.0.2.214"},
        options={CONF_TELEMETRY_INTERVAL: "invalid"},
    )
    entry.add_to_hass(hass)
    connection = FakeConnection()
    with (
        patch("pyintellicenter.controller.ICConnection", FakeConnection),
        patch.object(
            hass.config_entries, "async_forward_entry_setups", new_callable=AsyncMock
        ),
        patch.object(hass.config_entries, "async_unload_platforms", return_value=True),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        try:
            original = entry.runtime_data
            (worker,) = telemetry_workers()
            await save_options(hass, entry, **{CONF_TELEMETRY_ENABLED: False})
            disabled = entry.runtime_data
            assert disabled is not original and disabled.connected
            assert worker.done() and not telemetry_workers()
            with patch(
                "pyintellicenter.controller.ICConnection", return_value=connection
            ):
                await save_options(
                    hass,
                    entry,
                    **{CONF_TELEMETRY_ENABLED: True, CONF_TELEMETRY_INTERVAL: 90},
                )
            assert entry.runtime_data is not disabled
            assert len(telemetry_workers()) == 1
            air = entry.runtime_data.model.add_object("AIR", SNAPSHOT[0]["params"])
            assert air is not None
            await hass.async_block_till_done()
            connection.authoritative = True
            async_fire_time_changed(hass, datetime.now(UTC) + timedelta(seconds=65))
            await hass.async_block_till_done()
            assert air["PROBE"] == "72"
            async_fire_time_changed(hass, datetime.now(UTC) + timedelta(seconds=91))
            await hass.async_block_till_done()
            assert air["PROBE"] == "69"
        finally:
            assert await hass.config_entries.async_unload(entry.entry_id)
    assert not telemetry_workers()


@pytest.mark.asyncio
async def test_authoritative_readback_updates_ha_sensor_entities(
    hass: HomeAssistant,
) -> None:
    """Config-entry telemetry readback reaches sensors without another push."""
    entry = MockConfigEntry(
        domain="intellicenter",
        data={CONF_HOST: "192.0.2.212"},
        entry_id="issue_212",
    )
    entry.add_to_hass(hass)
    coordinator = IntelliCenterCoordinator(
        hass, entry, host="192.0.2.212", telemetry_reconcile_interval=30
    )
    air, water, body, chlorinator = (
        coordinator.model.add_object(item["objnam"], item["params"])
        for item in SNAPSHOT
    )
    assert air and water and body and chlorinator
    climate = PoolClimate(coordinator, body, ["HTR01"])
    water_heater = PoolWaterHeater(coordinator, body, ["HTR01"])

    entities = [
        PoolSensor(
            coordinator,
            air,
            device_class=SensorDeviceClass.TEMPERATURE,
            attribute_key="SOURCE",
        ),
        SensorProbeReading(coordinator, air),
        PoolSensor(
            coordinator,
            water,
            device_class=SensorDeviceClass.TEMPERATURE,
            attribute_key="SOURCE",
        ),
        SensorProbeReading(coordinator, water),
        BodyLiveTemperatureSensor(coordinator, body),
        PoolSensor(
            coordinator,
            body,
            device_class=SensorDeviceClass.TEMPERATURE,
            attribute_key="LSTTMP",
        ),
        PoolSensor(coordinator, chlorinator, device_class=None, attribute_key="SALT"),
    ]
    platform = MockEntityPlatform(hass, domain="sensor", platform_name="intellicenter")
    platform.config_entry = entry
    entities[1]._attr_entity_registry_enabled_default = True
    entities[3]._attr_entity_registry_enabled_default = True
    await platform.async_add_entities(entities)

    body_platforms = []
    connection = FakeConnection()
    try:
        for domain, entity in (("climate", climate), ("water_heater", water_heater)):
            body_platform = MockEntityPlatform(
                hass, domain=domain, platform_name="intellicenter"
            )
            body_platform.config_entry = entry
            body_platforms.append(body_platform)
            await body_platform.async_add_entities([entity])
        with patch("pyintellicenter.controller.ICConnection", return_value=connection):
            await coordinator.async_start()
            await hass.async_block_till_done()
            (worker,) = telemetry_workers()
            connection.notification_callback(
                {
                    "command": "NotifyList",
                    "objectList": [{"objnam": "AIR", "params": {"SOURCE": "68"}}],
                }
            )
            assert air["SOURCE"] == "68"
            assert air["PROBE"] == "72"
            connection.authoritative = True
            async_fire_time_changed(hass, datetime.now(UTC) + timedelta(seconds=31))
            await hass.async_block_till_done()

        assert [entity.native_value for entity in entities] == [
            68,
            69,
            77,
            78,
            76,
            75,
            3200,
        ]
        assert coordinator.connected
        await hass.async_block_till_done()
        assert [hass.states.get(entity.entity_id).state for entity in entities] == [
            "20.0",
            "20.5555555555556",
            "25.0",
            "25.5555555555556",
            "24.4444444444444",
            "23.8888888888889",
            "3200",
        ]
        assert air["SOURCE"] != air["PROBE"]
        assert water["SOURCE"] != water["PROBE"]
        assert climate.native_current_temperature == 75.0
        assert water_heater.native_current_temperature == 75.0
        for entity in (climate, water_heater):
            assert (
                hass.states.get(entity.entity_id).attributes["current_temperature"]
                == 23.9
            )
        assert telemetry_workers() == {worker}
        entry.runtime_data = coordinator
        with patch.object(
            hass.config_entries, "async_unload_platforms", new_callable=AsyncMock
        ) as unload_platforms:
            unload_platforms.return_value = True
            assert await async_unload_entry(hass, entry)
        assert worker.done()
        assert not telemetry_workers()

        with patch("pyintellicenter.controller.ICConnection", FakeConnection):
            await coordinator.async_start()
        (replacement_worker,) = telemetry_workers()
        assert replacement_worker is not worker
        assert not replacement_worker.done()
    finally:
        await coordinator.async_stop()
        for body_platform in body_platforms:
            await body_platform.async_reset()
        await platform.async_reset()
