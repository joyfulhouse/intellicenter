"""Setpoints converted from the display unit round to the nearest whole degree."""

from unittest.mock import AsyncMock, MagicMock

from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.util.unit_conversion import TemperatureConverter
from pyintellicenter import BODY_TYPE, HITMP_ATTR, PoolObject
import pytest

from custom_components.intellicenter import whole_degrees
from custom_components.intellicenter.climate import PoolClimate
from custom_components.intellicenter.number import PoolNumber
from custom_components.intellicenter.water_heater import PoolWaterHeater

pytestmark = pytest.mark.asyncio

FAHRENHEIT = UnitOfTemperature.FAHRENHEIT
CELSIUS = UnitOfTemperature.CELSIUS
# (value sent by Home Assistant in the panel's unit, whole degree to write)
CONVERTED = [
    (TemperatureConverter.convert(32, CELSIUS, FAHRENHEIT), 90),
    (TemperatureConverter.convert(82, FAHRENHEIT, CELSIUS), 28),
    (80, 80),
]


@pytest.fixture
def body() -> PoolObject:
    """Return a heated pool body."""
    return PoolObject(
        "POOL1",
        {
            "OBJTYP": BODY_TYPE,
            "SUBTYP": "POOL",
            "SNAME": "Pool",
            "STATUS": "ON",
            "LSTTMP": "78",
            "LOTMP": "72",
            "HITMP": "85",
            "HEATER": "HTR01",
            "HTMODE": "1",
        },
    )


@pytest.mark.parametrize(("sent", "written"), CONVERTED)
async def test_climate_setpoints_round(
    hass: HomeAssistant,
    body: PoolObject,
    mock_coordinator: MagicMock,
    sent: float,
    written: int,
) -> None:
    """Both climate setpoints are written as the nearest degree."""
    controller = mock_coordinator.controller
    controller.set_heating_setpoint = AsyncMock()
    controller.set_cooling_setpoint = AsyncMock()
    climate = PoolClimate(mock_coordinator, body, ["HTR01"])
    climate.hass = hass

    await climate.async_set_temperature(target_temp_low=sent, target_temp_high=sent)

    controller.set_heating_setpoint.assert_called_once_with("POOL1", written)
    controller.set_cooling_setpoint.assert_called_once_with("POOL1", written)


@pytest.mark.parametrize(("sent", "written"), CONVERTED)
async def test_water_heater_setpoint_rounds(
    hass: HomeAssistant,
    body: PoolObject,
    mock_coordinator: MagicMock,
    sent: float,
    written: int,
) -> None:
    """The written degree is also the one restored on turn-on."""
    # 28 is a Celsius panel's setpoint; the others are Fahrenheit.
    mock_coordinator.system_info = MagicMock(uses_metric=written == 28)
    water_heater = PoolWaterHeater(mock_coordinator, body, ["HTR01"])
    water_heater.hass = hass

    await water_heater.async_set_temperature(**{ATTR_TEMPERATURE: sent})

    mock_coordinator.controller.set_setpoint.assert_called_once_with("POOL1", written)
    assert water_heater._last_setpoint == written


@pytest.mark.parametrize(("sent", "written"), CONVERTED)
async def test_max_temperature_rounds(
    hass: HomeAssistant,
    body: PoolObject,
    mock_coordinator: MagicMock,
    sent: float,
    written: int,
) -> None:
    """The maximum temperature number is written as the nearest degree."""
    number = PoolNumber(mock_coordinator, body, attribute_key=HITMP_ATTR)
    number.hass = hass

    await number.async_set_native_value(sent)

    mock_coordinator.controller.request_changes.assert_called_once_with(
        "POOL1", {HITMP_ATTR: str(written)}
    )


async def test_displayed_setpoint_round_trips() -> None:
    """Re-sending a displayed climate or water heater setpoint keeps it.

    The maximum temperature number is shown in whole degrees Celsius, so it can
    still move by one degree Fahrenheit.
    """
    for panel, display, degrees in (
        (FAHRENHEIT, CELSIUS, range(40, 105)),
        (CELSIUS, FAHRENHEIT, range(5, 41)),
    ):
        # Home Assistant shows tenths in Celsius and whole degrees in Fahrenheit.
        digits = 1 if display == CELSIUS else 0
        for degree in degrees:
            shown = round(TemperatureConverter.convert(degree, panel, display), digits)
            sent = TemperatureConverter.convert(shown, display, panel)
            assert whole_degrees(sent) == degree
