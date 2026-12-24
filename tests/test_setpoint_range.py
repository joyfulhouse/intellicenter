"""Water heater setpoints outside the advertised range are refused."""

import json
from pathlib import Path
from string import Formatter
from unittest.mock import AsyncMock, MagicMock

from homeassistant.components.water_heater import (
    DOMAIN as WATER_HEATER_DOMAIN,
    SERVICE_SET_TEMPERATURE,
    async_service_temperature_set,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.util.unit_system import METRIC_SYSTEM, US_CUSTOMARY_SYSTEM
from pyintellicenter import BODY_TYPE, PoolObject
import pytest

from custom_components.intellicenter.water_heater import PoolWaterHeater

pytestmark = pytest.mark.asyncio

FAHRENHEIT = UnitOfTemperature.FAHRENHEIT
CELSIUS = UnitOfTemperature.CELSIUS
INTEGRATION = Path(__file__).parent.parent / "custom_components" / "intellicenter"


@pytest.fixture
def water_heater(hass: HomeAssistant, mock_coordinator: MagicMock) -> PoolWaterHeater:
    """Return a water heater whose panel setpoint is 20 degrees."""
    body = PoolObject(
        "POOL1",
        {
            "OBJTYP": BODY_TYPE,
            "SUBTYP": "POOL",
            "SNAME": "Pool",
            "STATUS": "ON",
            "LSTTMP": "20",
            "LOTMP": "20",
            "HEATER": "HTR01",
            "HTMODE": "1",
        },
    )
    entity = PoolWaterHeater(mock_coordinator, body, ["HTR01"])
    entity.hass = hass
    mock_coordinator.controller.set_setpoint = AsyncMock()
    return entity


def use_units(entity: PoolWaterHeater, panel: str, display: str) -> None:
    """Set the panel's and Home Assistant's temperature units."""
    entity.coordinator.system_info = MagicMock(uses_metric=panel == CELSIUS)
    entity.hass.config.units = (
        METRIC_SYSTEM if display == CELSIUS else US_CUSTOMARY_SYSTEM
    )


async def set_temperature(entity: PoolWaterHeater, value: float) -> None:
    """Call the service handler, which converts to the panel's unit."""
    await async_service_temperature_set(
        entity,
        ServiceCall(
            entity.hass,
            WATER_HEATER_DOMAIN,
            SERVICE_SET_TEMPERATURE,
            {ATTR_TEMPERATURE: value},
        ),
    )


@pytest.mark.parametrize(
    ("panel", "display", "value", "shown", "low", "high"),
    [
        (FAHRENHEIT, CELSIUS, 45, "45 °C", "4.4 °C", "40 °C"),
        (FAHRENHEIT, CELSIUS, 40.3, "40.3 °C", "4.4 °C", "40 °C"),
        (FAHRENHEIT, CELSIUS, 4, "4 °C", "4.4 °C", "40 °C"),
        (FAHRENHEIT, FAHRENHEIT, 105, "105 °F", "40 °F", "104 °F"),
        (FAHRENHEIT, FAHRENHEIT, 104.6, "104.6 °F", "40 °F", "104 °F"),
        (FAHRENHEIT, FAHRENHEIT, 39, "39 °F", "40 °F", "104 °F"),
        (CELSIUS, FAHRENHEIT, 105, "105 °F", "41 °F", "104 °F"),
        (CELSIUS, FAHRENHEIT, 40, "40 °F", "41 °F", "104 °F"),
        (CELSIUS, CELSIUS, 41, "41 °C", "5 °C", "40 °C"),
        (CELSIUS, CELSIUS, 4, "4 °C", "5 °C", "40 °C"),
    ],
)
async def test_out_of_range_setpoint_is_refused(
    water_heater: PoolWaterHeater,
    panel: str,
    display: str,
    value: float,
    shown: str,
    low: str,
    high: str,
) -> None:
    """Nothing is written or remembered, and the error names the limits."""
    use_units(water_heater, panel, display)
    remembered = water_heater._last_setpoint
    assert remembered is not None

    with pytest.raises(ServiceValidationError) as refusal:
        await set_temperature(water_heater, value)

    assert refusal.value.translation_key == "setpoint_out_of_range"
    assert refusal.value.translation_placeholders == {
        "temperature": shown,
        "min_temp": low,
        "max_temp": high,
    }
    controller = water_heater.coordinator.controller
    controller.set_setpoint.assert_not_called()
    controller.request_changes.assert_not_called()
    assert water_heater._last_setpoint == remembered


@pytest.mark.parametrize("value", [float("inf"), float("-inf"), float("nan")])
async def test_non_finite_setpoint_is_refused(
    water_heater: PoolWaterHeater, value: float
) -> None:
    """A non-finite setpoint gives a clean error and is not written."""
    use_units(water_heater, FAHRENHEIT, CELSIUS)

    with pytest.raises(HomeAssistantError, match="Invalid temperature value"):
        await set_temperature(water_heater, value)

    water_heater.coordinator.controller.set_setpoint.assert_not_called()


@pytest.mark.parametrize(
    ("panel", "display", "low", "high"),
    [
        (FAHRENHEIT, FAHRENHEIT, 40, 104),
        (FAHRENHEIT, CELSIUS, 40, 104),
        (CELSIUS, FAHRENHEIT, 5, 40),
        (CELSIUS, CELSIUS, 5, 40),
    ],
)
async def test_every_displayed_setpoint_is_accepted(
    water_heater: PoolWaterHeater, panel: str, display: str, low: int, high: int
) -> None:
    """Every value from the displayed minimum to maximum can be set."""
    use_units(water_heater, panel, display)
    shown = water_heater.capability_attributes
    # Home Assistant shows tenths in Celsius and whole degrees in Fahrenheit.
    scale = 10 if display == CELSIUS else 1
    first, last = round(shown["min_temp"] * scale), round(shown["max_temp"] * scale)

    for step in range(first, last + 1):
        await set_temperature(water_heater, step / scale)

    set_setpoint = water_heater.coordinator.controller.set_setpoint
    written = [call.args[1] for call in set_setpoint.call_args_list]
    assert len(written) == last - first + 1
    assert (written[0], written[-1]) == (low, high)
    assert all(low <= degree <= high for degree in written)
    assert water_heater._last_setpoint == high


async def test_refusal_message_is_translated() -> None:
    """Every language has the message with the same placeholders."""
    files = [INTEGRATION / "strings.json", *(INTEGRATION / "translations").iterdir()]
    for file in files:
        strings = json.loads(file.read_text(encoding="utf-8"))
        message = strings["exceptions"]["setpoint_out_of_range"]["message"]
        fields = {field for _, field, _, _ in Formatter().parse(message) if field}
        assert fields == {"temperature", "min_temp", "max_temp"}, file.name
