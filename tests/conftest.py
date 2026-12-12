"""Fixtures for Pentair IntelliCenter integration tests."""

from collections.abc import Generator
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from pyintellicenter import (
    BODY_TYPE,
    CHEM_TYPE,
    CIRCGRP_TYPE,
    CIRCUIT_TYPE,
    HEATER_TYPE,
    PMPCIRC_TYPE,
    PUMP_TYPE,
    SCHED_TYPE,
    SENSE_TYPE,
    STATUS_OFF,
    STATUS_ON,
    SYSTEM_TYPE,
    ICModelController,
    ICSystemInfo,
    PoolModel,
    PoolObject,
)
import pytest

from custom_components.intellicenter.coordinator import (
    DEFAULT_ATTRIBUTES_MAP,
    IntelliCenterCoordinator,
)
from custom_components.intellicenter.restrictions import RestrictionIndex

ON_OFF_UNKNOWN_CASES = [
    (STATUS_ON, True),
    (STATUS_OFF, False),
    (None, None),
    ("GARBAGE", None),
]

# Enable custom integrations
pytest_plugins = "pytest_homeassistant_custom_component"


@pytest.fixture
def heater_lookup_counter() -> Generator[SimpleNamespace]:
    """Count PoolModel heater lookups while preserving the real lookup."""
    original_get_by_type = PoolModel.get_by_type
    counter = SimpleNamespace(count=0)

    def count_heater_lookups(
        pool_model: PoolModel, obj_type: str, subtype: str | None = None
    ) -> list[PoolObject]:
        if obj_type == HEATER_TYPE:
            counter.count += 1
        return original_get_by_type(pool_model, obj_type, subtype)

    with patch.object(PoolModel, "get_by_type", count_heater_lookups):
        yield counter


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable custom integrations for all tests."""
    yield


@pytest.fixture
def mock_system_info() -> ICSystemInfo:
    """Return a mock ICSystemInfo object."""
    mock_info = MagicMock(spec=ICSystemInfo)
    # Configure property return values using PropertyMock
    type(mock_info).unique_id = property(lambda self: "test-unique-id-123")
    type(mock_info).prop_name = property(lambda self: "Test Pool System")
    type(mock_info).sw_version = property(lambda self: "2.0.0")
    type(mock_info).uses_metric = property(lambda self: False)
    return mock_info


@pytest.fixture
def mock_controller(mock_system_info: ICSystemInfo) -> Generator[MagicMock]:
    """Return a mock ICBaseController for config-flow validation.

    Also stubs out ``async_setup_entry`` so that a flow finishing with
    ``CREATE_ENTRY`` does not trigger a real integration setup (and thus a real
    IntelliCenter TCP connection) when the entry is added. Without this, the
    connection handler spawns a background reconnect task that opens a socket
    and lingers past the test, failing HA's ``verify_cleanup`` fixture.
    """
    with (
        patch(
            "custom_components.intellicenter.config_flow.ICBaseController"
        ) as mock_controller_class,
        patch(
            "custom_components.intellicenter.async_setup_entry",
            new_callable=AsyncMock,
            return_value=True,
        ),
    ):
        mock_instance = MagicMock()
        mock_instance.start = AsyncMock()
        mock_instance.stop = AsyncMock()
        mock_instance.system_info = mock_system_info
        mock_controller_class.return_value = mock_instance
        yield mock_instance


@pytest.fixture
def pool_model_data() -> list[dict[str, Any]]:
    """Return test data for a complete pool model."""
    return [
        # System object
        {
            "objnam": "SYS01",
            "params": {
                "OBJTYP": SYSTEM_TYPE,
                "SNAME": "IntelliCenter System",
                "PROPNAME": "Test Pool System",
                "MODE": "ENGLISH",
                "VER": "2.0.0",
                "STATUS": "READY",
            },
        },
        # Pool body
        {
            "objnam": "POOL1",
            "params": {
                "OBJTYP": BODY_TYPE,
                "SUBTYP": "POOL",
                "SNAME": "Pool",
                "STATUS": "ON",
                "LSTTMP": "78",
                "LOTMP": "72",
                "HEATER": "HTR01",
                "HTMODE": "1",
            },
        },
        # Spa body
        {
            "objnam": "SPA01",
            "params": {
                "OBJTYP": BODY_TYPE,
                "SUBTYP": "SPA",
                "SNAME": "Spa",
                "STATUS": "OFF",
                "LSTTMP": "102",
                "LOTMP": "80",
                "HEATER": "HTR01",
                "HTMODE": "0",
            },
        },
        # IntelliBrite light (supports color effects)
        {
            "objnam": "LIGHT1",
            "params": {
                "OBJTYP": CIRCUIT_TYPE,
                "SUBTYP": "INTELLI",
                "SNAME": "Pool Light",
                "STATUS": "OFF",
                "USE": "WHITER",
                "FEATR": "ON",
            },
        },
        # Regular light (no color effects)
        {
            "objnam": "LIGHT2",
            "params": {
                "OBJTYP": CIRCUIT_TYPE,
                "SUBTYP": "LIGHT",
                "SNAME": "Spa Light",
                "STATUS": "OFF",
                "FEATR": "ON",
            },
        },
        # Light show
        {
            "objnam": "SHOW1",
            "params": {
                "OBJTYP": CIRCUIT_TYPE,
                "SUBTYP": "LITSHO",
                "SNAME": "Party Show",
                "STATUS": "OFF",
                "FEATR": "ON",
            },
        },
        # Featured circuit (switch)
        {
            "objnam": "CIRC01",
            "params": {
                "OBJTYP": CIRCUIT_TYPE,
                "SUBTYP": "GENERIC",
                "SNAME": "Pool Cleaner",
                "STATUS": "OFF",
                "FEATR": "ON",
                "TIME": "120",
                "DNTSTP": "OFF",
            },
        },
        # Non-featured circuit (switch is opt-in)
        {
            "objnam": "CIRC02",
            "params": {
                "OBJTYP": CIRCUIT_TYPE,
                "SUBTYP": "GENERIC",
                "SNAME": "Aux Circuit",
                "STATUS": "OFF",
                "FEATR": "OFF",
                "TIME": "60",
                "DNTSTP": "ON",
            },
        },
        # Pump (variable speed/flow with limits)
        {
            "objnam": "PUMP1",
            "params": {
                "OBJTYP": PUMP_TYPE,
                "SUBTYP": "VSF",
                "SNAME": "Pool Pump",
                "STATUS": "10",
                "PWR": "1200",
                "RPM": "2000",
                "GPM": "55",
                "MIN": "450",
                "MAX": "3450",
                "MINF": "15",
                "MAXF": "140",
            },
        },
        # Pump circuit settings (PMPCIRC)
        {
            "objnam": "PMPCIRC01",
            "params": {
                "OBJTYP": PMPCIRC_TYPE,
                "SNAME": "Pool Pump Circuit 1",
                "PARENT": "PUMP1",
                "CIRCUIT": "POOL1",
                "SELECT": "GPM",
                "SPEED": "2400",
                "GPM": "80",
            },
        },
        # Heater
        {
            "objnam": "HTR01",
            "params": {
                "OBJTYP": HEATER_TYPE,
                "SUBTYP": "GAS",
                "SNAME": "Gas Heater",
                "STATUS": "OFF",
                "BODY": "POOL1 SPA01",
                "LISTORD": "1",
            },
        },
        # Chemistry sensor (IntelliChem)
        {
            "objnam": "CHEM1",
            "params": {
                "OBJTYP": CHEM_TYPE,
                "SUBTYP": "ICHEM",
                "SNAME": "IntelliChem",
                "PHVAL": "7.4",
                "ORPVAL": "650",
                "PHTNK": "5",
                "ORPTNK": "3",
            },
        },
        # Temperature sensor
        {
            "objnam": "SENSE1",
            "params": {
                "OBJTYP": SENSE_TYPE,
                "SUBTYP": "AIR",
                "SNAME": "Air Temp",
                "SOURCE": "68",
            },
        },
        # Schedule
        {
            "objnam": "SCHED1",
            "params": {
                "OBJTYP": SCHED_TYPE,
                "SNAME": "Morning Filter",
                "STATUS": "OFF",
                "ACT": "OFF",
                "CIRCUIT": "CIRC01",
                "DAY": "MTWRF",
                "TIME": "08:00",
                "TIMOUT": "10:00",
                "HEATER": "HTR01",
                "LOTMP": "82",
                "SINGLE": "OFF",
                "DNTSTP": "ON",
            },
        },
    ]


@pytest.fixture
def pool_model(pool_model_data: list[dict[str, Any]]) -> PoolModel:
    """Return a PoolModel with test data."""
    model = PoolModel(DEFAULT_ATTRIBUTES_MAP)
    model.add_objects(pool_model_data)
    return model


@pytest.fixture
def complete_light_group_model() -> PoolModel:
    """Return a real two-member GloBrite light-group topology."""
    model = PoolModel(DEFAULT_ATTRIBUTES_MAP)
    model.add_objects(
        [
            {"objnam": "SYS", "params": {"OBJTYP": SYSTEM_TYPE, "VER": "1.064"}},
            {
                "objnam": "GROUP",
                "params": {
                    "OBJTYP": CIRCUIT_TYPE,
                    "SUBTYP": "LITSHO",
                    "SNAME": "Color Group",
                    "STATUS": "OFF",
                    "USE": "WHITER",
                },
            },
            {
                "objnam": "GROUP_ROW_2",
                "params": {
                    "OBJTYP": CIRCGRP_TYPE,
                    "PARENT": "GROUP",
                    "CIRCUIT": "GLOW2",
                    "LISTORD": "2",
                },
            },
            {
                "objnam": "GROUP_ROW_1",
                "params": {
                    "OBJTYP": CIRCGRP_TYPE,
                    "PARENT": "GROUP",
                    "CIRCUIT": "GLOW1",
                    "LISTORD": "1",
                },
            },
            {
                "objnam": "GLOW1",
                "params": {
                    "OBJTYP": CIRCUIT_TYPE,
                    "SUBTYP": "GLOW",
                    "SNAME": "GloBrite One",
                    "STATUS": "OFF",
                    "USE": "WHITER",
                },
            },
            {
                "objnam": "GLOW2",
                "params": {
                    "OBJTYP": CIRCUIT_TYPE,
                    "SUBTYP": "GLOW",
                    "SNAME": "GloBrite Two",
                    "STATUS": "OFF",
                    "USE": "WHITER",
                },
            },
        ]
    )
    return model


@pytest.fixture
def pool_object_light() -> PoolObject:
    """Return a PoolObject representing an IntelliBrite light."""
    return PoolObject(
        "LIGHT1",
        {
            "OBJTYP": CIRCUIT_TYPE,
            "SUBTYP": "INTELLI",
            "SNAME": "Pool Light",
            "STATUS": "OFF",
            "USE": "WHITER",
            "FEATR": "ON",
        },
    )


@pytest.fixture
def pool_object_switch() -> PoolObject:
    """Return a PoolObject representing a featured circuit (switch)."""
    return PoolObject(
        "CIRC01",
        {
            "OBJTYP": CIRCUIT_TYPE,
            "SUBTYP": "GENERIC",
            "SNAME": "Pool Cleaner",
            "STATUS": "OFF",
            "FEATR": "ON",
        },
    )


@pytest.fixture
def pool_object_pump() -> PoolObject:
    """Return a PoolObject representing a variable speed/flow pump."""
    return PoolObject(
        "PUMP1",
        {
            "OBJTYP": PUMP_TYPE,
            "SUBTYP": "VSF",
            "SNAME": "Pool Pump",
            "STATUS": "10",
            "PWR": "1200",
            "RPM": "2000",
            "GPM": "55",
            "MIN": "450",
            "MAX": "3450",
            "MINF": "15",
            "MAXF": "140",
        },
    )


@pytest.fixture
def pool_object_pmpcirc() -> PoolObject:
    """Return a PoolObject representing a pump circuit setting."""
    return PoolObject(
        "PMPCIRC01",
        {
            "OBJTYP": PMPCIRC_TYPE,
            "SNAME": "Pool Pump Circuit 1",
            "PARENT": "PUMP1",
            "CIRCUIT": "POOL1",
            "SELECT": "GPM",
            "SPEED": "2400",
            "GPM": "80",
        },
    )


@pytest.fixture
def pool_object_body() -> PoolObject:
    """Return a PoolObject representing a pool body."""
    return PoolObject(
        "POOL1",
        {
            "OBJTYP": BODY_TYPE,
            "SUBTYP": "POOL",
            "SNAME": "Pool",
            "STATUS": "ON",
            "LSTTMP": "78",
            "LOTMP": "72",
            "HEATER": "HTR01",
            "HTMODE": "1",
        },
    )


@pytest.fixture
def mock_model_controller(
    pool_model: PoolModel,
) -> Generator[ICModelController]:
    """Return a mock ICModelController for integration tests."""
    with patch(
        "custom_components.intellicenter.ICModelController"
    ) as mock_controller_class:
        mock_instance = MagicMock(spec=ICModelController)
        mock_instance.start = AsyncMock()
        mock_instance.stop = AsyncMock()
        mock_instance.request_changes = AsyncMock()
        mock_instance.model = pool_model

        # Add system info properties
        system_obj = pool_model["SYS01"]
        mock_instance.system_info = MagicMock()
        type(mock_instance.system_info).unique_id = property(
            lambda self: "test-unique-id-123"
        )
        type(mock_instance.system_info).prop_name = property(
            lambda self: system_obj.properties.get("PROPNAME", "Test Pool System")
        )
        type(mock_instance.system_info).sw_version = property(
            lambda self: system_obj.properties.get("VER", "2.0.0")
        )
        type(mock_instance.system_info).uses_metric = property(
            lambda self: system_obj.properties.get("MODE") == "METRIC"
        )

        mock_controller_class.return_value = mock_instance
        yield mock_instance


@pytest.fixture
def mock_coordinator(
    hass: HomeAssistant,
    pool_model: PoolModel,
) -> MagicMock:
    """Return a mock IntelliCenterCoordinator for entity tests."""
    mock_coord = MagicMock(spec=IntelliCenterCoordinator)

    # Configure hass reference (needed for async_create_task in entities)
    mock_coord.hass = hass

    # Configure entry
    mock_entry = MagicMock(spec=ConfigEntry)
    mock_entry.entry_id = "test_entry"
    mock_entry.data = {CONF_HOST: "192.168.1.100"}
    mock_coord.config_entry = mock_entry

    # Configure model
    mock_coord.model = pool_model

    mock_coord.restrictions = RestrictionIndex(pool_model)

    # Configure controller with all convenience methods
    mock_controller = MagicMock()
    real_model_controller = ICModelController("192.0.2.1", pool_model)

    def get_circuit_group_members(parent_objnam: str) -> list[PoolObject]:
        """Delegate membership lookup to the real controller and active model."""
        real_model_controller._model = mock_coord.model
        return real_model_controller.get_circuit_group_members(parent_objnam)

    def get_circuits_in_group(group_objnam: str) -> list[PoolObject]:
        """Delegate circuit resolution to the real controller and active model."""
        real_model_controller._model = mock_coord.model
        return real_model_controller.get_circuits_in_group(group_objnam)

    mock_controller.request_changes = AsyncMock()
    mock_controller.get_circuit_group_members = MagicMock(
        side_effect=get_circuit_group_members
    )
    mock_controller.get_circuits_in_group = MagicMock(side_effect=get_circuits_in_group)

    def get_light_group_capabilities(group_objnam: str) -> Any:
        """Delegate Color Sync eligibility to the real library gate.

        The cached system info comes from ``mock_coord.system_info``; the
        model's single SYSTEM object (if any) supplies its object name.
        """
        real_model_controller._model = mock_coord.model
        info = mock_coord.system_info
        systems = mock_coord.model.get_by_type(SYSTEM_TYPE)
        real_model_controller._system_info = (
            None
            if info is None
            else ICSystemInfo(
                systems[0].objnam if systems else "SYS",
                {
                    "VER": info.sw_version,
                    "PROPNAME": "Pool",
                    "SNAME": "Pool",
                    "MODE": "ENGLISH",
                },
            )
        )
        return real_model_controller.get_light_group_capabilities(group_objnam)

    mock_controller.get_light_group_capabilities = MagicMock(
        side_effect=get_light_group_capabilities
    )
    # Convenience methods from pyintellicenter v0.1.2
    mock_controller.set_vacation_mode = AsyncMock()
    mock_controller.set_ph_setpoint = AsyncMock()
    mock_controller.set_orp_setpoint = AsyncMock()
    mock_controller.set_chlorinator_output = AsyncMock()
    mock_controller.set_light_effect = AsyncMock()
    mock_controller.set_setpoint = AsyncMock()
    mock_controller.set_heat_mode = AsyncMock()
    mock_controller.get_chlorinator_output = MagicMock(
        return_value={"primary": 50, "secondary": 50}
    )
    mock_controller.is_vacation_mode = MagicMock(return_value=False)
    mock_controller.is_schedule_enabled = MagicMock(return_value=False)
    mock_controller.get_schedule_circuit = MagicMock(return_value=None)
    mock_controller.get_schedule_days = MagicMock(return_value=None)
    mock_controller.get_schedule_start_time = MagicMock(return_value=None)
    mock_controller.get_schedule_stop_time = MagicMock(return_value=None)
    # Convenience methods from pyintellicenter v0.1.3
    mock_controller.set_alkalinity = AsyncMock()
    mock_controller.set_calcium_hardness = AsyncMock()
    mock_controller.set_cyanuric_acid = AsyncMock()
    mock_controller.get_alkalinity = MagicMock(return_value=100)
    mock_controller.get_calcium_hardness = MagicMock(return_value=300)
    mock_controller.get_cyanuric_acid = MagicMock(return_value=40)
    mock_controller.get_saturation_index = MagicMock(return_value=None)
    mock_controller.get_chem_alerts = MagicMock(return_value=[])
    mock_controller.has_chem_alert = MagicMock(return_value=False)
    # Pump circuit speed helper - default to None, tests can override return_value
    mock_controller.get_pump_circuit_speed = MagicMock(return_value=None)
    mock_controller.get_sensor_probe_reading = MagicMock(return_value=None)
    mock_controller.get_sensor_calibration = MagicMock(return_value=None)
    # Cooling support detection - default to False (no cooling support)
    mock_controller.body_supports_cooling = MagicMock(return_value=False)
    # Heating/cooling setpoint methods
    mock_controller.set_heating_setpoint = AsyncMock()
    mock_controller.set_cooling_setpoint = AsyncMock()
    # Body heating detection
    mock_controller.is_body_heating = MagicMock(return_value=False)
    # Body cooling detection
    mock_controller.is_body_cooling = MagicMock(return_value=False)
    mock_coord.controller = mock_controller

    # Configure system info
    system_obj = pool_model["SYS01"]
    mock_coord.system_info = MagicMock()
    type(mock_coord.system_info).unique_id = property(lambda self: "test-unique-id-123")
    type(mock_coord.system_info).prop_name = property(
        lambda self: system_obj.properties.get("PROPNAME", "Test Pool System")
    )
    type(mock_coord.system_info).sw_version = property(
        lambda self: system_obj.properties.get("VER", "2.0.0")
    )
    type(mock_coord.system_info).uses_metric = property(
        lambda self: system_obj.properties.get("MODE") == "METRIC"
    )

    # Configure connection state
    mock_coord.connected = True

    return mock_coord


@pytest.fixture
def complete_group_light(
    complete_light_group_model: PoolModel,
    mock_coordinator: MagicMock,
) -> Any:
    """Return the parent entity for the evidence-backed Color Sync topology."""
    from custom_components.intellicenter.light import _build_entities

    mock_coordinator.model = complete_light_group_model
    system_info = MagicMock()
    system_info.sw_version = "1.064"
    mock_coordinator.system_info = system_info
    return next(
        entity
        for entity in _build_entities(
            mock_coordinator, list(complete_light_group_model)
        )
        if entity._pool_object.objnam == "GROUP"
    )


@pytest.fixture
def mock_config_entry() -> MagicMock:
    """Return a mock config entry for tests."""
    entry = MagicMock(spec=ConfigEntry)
    entry.entry_id = "test_entry"
    entry.data = {CONF_HOST: "192.168.1.100"}
    entry.options = {}
    entry.async_on_unload = MagicMock()
    entry.add_update_listener = MagicMock()
    return entry


@pytest.fixture
def mock_write_ha_state() -> Generator[MagicMock]:
    """Mock async_write_ha_state to allow testing entities not added to HA.

    Use this fixture when testing entity methods that call async_write_ha_state
    (like async_turn_on/async_turn_off with optimistic updates) without
    properly registering the entity with Home Assistant.
    """
    with patch(
        "homeassistant.helpers.entity.Entity.async_write_ha_state"
    ) as mock_write:
        yield mock_write
