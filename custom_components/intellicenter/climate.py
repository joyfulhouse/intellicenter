"""Pentair IntelliCenter climate entities for pool/spa temperature control.

This module provides climate entities for bodies of water (pool/spa) that have
heat pumps capable of both heating AND cooling (UltraTemp systems). For bodies
with heating-only equipment (gas heaters, solar), use the water_heater entity.

Climate entities support:
- Dual setpoints (heating and cooling)
- HVAC modes: off and heat_cool (system auto-manages heating vs cooling)
- Preset modes: Heater selection (e.g., "Heater", "UltraTemp Preferred", "UltraTemp Only")
- Current temperature monitoring
"""

from __future__ import annotations

from collections.abc import Iterable
import logging
from typing import Any

from homeassistant.components.climate import ClimateEntity
from homeassistant.components.climate.const import (
    ATTR_TARGET_TEMP_HIGH,
    ATTR_TARGET_TEMP_LOW,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from pyintellicenter import (
    BODY_ATTR,
    COOL_ATTR,
    HEATER_ATTR,
    HITMP_ATTR,
    HTMODE_ATTR,
    LISTORD_ATTR,
    LOTMP_ATTR,
    LSTTMP_ATTR,
    MODE_ATTR,
    NULL_OBJNAM,
    SNAME_ATTR,
    STATUS_ATTR,
    STATUS_OFF,
    SUBTYP_ATTR,
    PoolObject,
)

from . import (
    IntelliCenterConfigEntry,
    PoolEntity,
    async_setup_pool_entities,
    bodies_affected_by,
    body_temperature_limits,
    heaters_for_body,
    whole_degrees,
)
from .coordinator import IntelliCenterCoordinator

_LOGGER = logging.getLogger(__name__)

# Coordinator handles updates via push, so no parallel update limit needed
PARALLEL_UPDATES = 0


def _build_entities(
    coordinator: IntelliCenterCoordinator, candidates: Iterable[PoolObject]
) -> list[PoolClimate]:
    """Build climate entities for cooling-capable bodies affected by candidates.

    Only bodies whose heat pump supports cooling get a climate entity. A body is
    (re)evaluated when it is itself a candidate OR when a candidate heater serves
    it (issue #42). Duplicate entities for already-known bodies are filtered by
    the caller via ``unique_id``; an existing entity keeps its (live) heater
    composition up to date itself (issue #57).
    """
    climate_entities: list[PoolClimate] = []
    for body in bodies_affected_by(coordinator, candidates):
        # Check if this body supports cooling (has UltraTemp heat pump)
        if not coordinator.controller.body_supports_cooling(body.objnam):
            continue

        # Build list of heaters that support this body
        heater_list = heaters_for_body(coordinator, body.objnam)

        if heater_list:
            climate_entities.append(PoolClimate(coordinator, body, heater_list))

    return climate_entities


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IntelliCenterConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up climate entities for bodies with cooling support."""
    # Deliberately NOT opted into retire_dependents (issue #124): the builder's
    # eligibility check, body_supports_cooling(), accepts a heater on stable
    # SUBTYP=="ULTRA" OR on COOL=="ON" - and COOL's semantics are ambiguous
    # between firmware revisions. This integration itself reads it as live
    # cooling *action* (is_body_cooling feeds hvac_action) while
    # pyintellicenter's attribute comment calls it "Cooling mode"; if a panel
    # toggles COOL at runtime, a climate entity created via the COOL fallback
    # would drop out of the builder while COOL is OFF and any unrelated removal
    # dispatch would falsely retire a live entity. That fails the
    # retire_dependents stability contract, and a wrong guess deletes user
    # entities - so the accepted tradeoff is a benign climate ghost after the
    # cooling heater is deleted (a reload retires it).
    async_setup_pool_entities(entry, async_add_entities, _build_entities)


class PoolClimate(PoolEntity, ClimateEntity):
    """Climate entity for pool/spa with heating and cooling support.

    This entity is created for bodies of water that have UltraTemp heat pumps,
    which can both heat and cool water. It exposes dual setpoints:
    - target_temperature_low: Heating setpoint (LOTMP) - heat UP to this temp
    - target_temperature_high: Cooling setpoint (HITMP) - cool DOWN to this temp
    """

    _attr_icon = "mdi:thermometer-water"
    _enable_turn_on_off_backwards_compat = False

    def __init__(
        self,
        coordinator: IntelliCenterCoordinator,
        pool_object: PoolObject,
        heater_list: list[str],
    ) -> None:
        """Initialize the climate entity."""
        super().__init__(
            coordinator,
            pool_object,
            extra_state_attributes=[HEATER_ATTR, HTMODE_ATTR],
        )
        # Heaters wired to this body are derived live from the model (see
        # `_heater_list`) so a heater added to an existing body shows up as a
        # preset on the next coordinator update without rebuilding the entity
        # (issue #57). The list captured at construction is retained only as a
        # fallback for when the live model cannot be enumerated.
        self._seed_heater_list = heater_list
        self._heater_list_cache: list[str] | None = None
        self._attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT_COOL]

    @property
    def _heater_list(self) -> list[str]:
        """Return the heaters wired to this body, derived from the live model.

        Cached between structural dependency invalidations so ordinary state
        pushes do not rescan the model. Falls back to the list captured at
        construction if the live model yields nothing, which keeps behaviour
        stable when the model is not enumerable.
        """
        if self._heater_list_cache is None:
            live = heaters_for_body(self.coordinator, self._pool_object.objnam)
            self._heater_list_cache = live if live else self._seed_heater_list
        return self._heater_list_cache

    @callback
    def _invalidate_coordinator_update_dependencies(self) -> None:
        """Clear the heater list with the existing structural dependency cache."""
        self._heater_list_cache = None
        super()._invalidate_coordinator_update_dependencies()

    def coordinator_update_dependencies(self) -> dict[str, set[str] | None]:
        """Route heater action/composition and shared unit updates here."""
        dependencies = self._system_update_dependencies(MODE_ATTR)
        dependencies.update(
            {
                heater: {
                    BODY_ATTR,
                    COOL_ATTR,
                    LISTORD_ATTR,
                    SNAME_ATTR,
                    SUBTYP_ATTR,
                }
                for heater in self._heater_list
            }
        )
        return dependencies

    @property
    def unique_id(self) -> str:
        """Return a unique ID."""
        base_id = super().unique_id
        return f"{base_id}_climate"

    @property
    def supported_features(self) -> ClimateEntityFeature:
        """Return the list of supported features."""
        return (
            ClimateEntityFeature.TARGET_TEMPERATURE_RANGE
            | ClimateEntityFeature.TURN_ON
            | ClimateEntityFeature.TURN_OFF
            | ClimateEntityFeature.PRESET_MODE
        )

    @property
    def native_temperature_unit(self) -> str:
        """Return the unit of measurement."""
        return self.pentairTemperatureSettings()

    @property
    def min_temp(self) -> float:
        """Return the minimum temperature."""
        return body_temperature_limits(self.coordinator)[0]

    @property
    def max_temp(self) -> float:
        """Return the maximum temperature."""
        return body_temperature_limits(self.coordinator)[1]

    @property
    def native_current_temperature(self) -> float | None:
        """Return the current water temperature."""
        return self._safe_float_conversion(self._pool_object[LSTTMP_ATTR])

    @property
    def native_target_temperature_low(self) -> float | None:
        """Return the heating setpoint (temperature to heat UP to)."""
        return self._safe_float_conversion(self._pool_object[LOTMP_ATTR])

    @property
    def native_target_temperature_high(self) -> float | None:
        """Return the cooling setpoint (temperature to cool DOWN to)."""
        return self._safe_float_conversion(self._pool_object[HITMP_ATTR])

    if not hasattr(ClimateEntity, "native_temperature_unit"):
        temperature_unit = native_temperature_unit
        current_temperature = native_current_temperature
        target_temperature_low = native_target_temperature_low
        target_temperature_high = native_target_temperature_high

    @property
    def hvac_mode(self) -> HVACMode:
        """Return the current HVAC mode."""
        heater = self._pool_object[HEATER_ATTR]

        # Mode is OFF when no heater is assigned
        # Mode is HEAT_COOL when a heater is assigned (system decides heating vs cooling)
        # Whether actively heating/cooling is shown via hvac_action property
        if heater == NULL_OBJNAM:
            return HVACMode.OFF

        return HVACMode.HEAT_COOL

    @property
    def preset_mode(self) -> str | None:
        """Return the current preset mode (selected heater)."""
        heater = self._pool_object[HEATER_ATTR]
        if heater in self._heater_list:
            heater_obj = self.coordinator.model[heater]
            if heater_obj is not None and heater_obj.sname is not None:
                return str(heater_obj.sname)
        return None

    @property
    def preset_modes(self) -> list[str]:
        """Return the list of available preset modes (heater options)."""
        presets: list[str] = []
        for heater in self._heater_list:
            heater_obj = self.coordinator.model[heater]
            if heater_obj is not None and heater_obj.sname is not None:
                presets.append(heater_obj.sname)
        return presets

    @property
    def hvac_action(self) -> HVACAction:
        """Return the current HVAC action."""
        status = self._pool_object[STATUS_ATTR]
        heater = self._pool_object[HEATER_ATTR]

        if status == STATUS_OFF or heater == NULL_OBJNAM:
            return HVACAction.OFF

        htmode = self._pool_object[HTMODE_ATTR]
        if htmode == "0":
            return HVACAction.IDLE

        # Cooling must be checked BEFORE heating: is_body_heating() is just
        # HTMODE != "0", which is also true while an UltraTemp actively COOLS
        # (the heat source is running). is_body_cooling() (heater COOL == ON)
        # is the more specific signal, so it wins.
        if self._controller.is_body_cooling(self._pool_object.objnam):
            return HVACAction.COOLING

        # Check if actively heating
        if self._controller.is_body_heating(self._pool_object.objnam):
            return HVACAction.HEATING

        # Heater is enabled but not actively heating or cooling
        return HVACAction.IDLE

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Set the HVAC mode."""
        if hvac_mode == HVACMode.OFF:
            await self._async_select_heater(NULL_OBJNAM)
        else:
            # Turn on heating/cooling by selecting the current or first available heater
            current_heater = self._pool_object[HEATER_ATTR]
            if current_heater and current_heater in self._heater_list:
                # Keep current heater selection
                await self._async_select_heater(current_heater)
            elif self._heater_list:
                # Select first heater if no current selection
                await self._async_select_heater(self._heater_list[0])

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Set the preset mode (heater selection)."""
        for heater in self._heater_list:
            heater_obj = self.coordinator.model[heater]
            if heater_obj is not None and preset_mode == heater_obj.sname:
                await self._async_select_heater(heater)
                break

    async def _async_select_heater(self, heater: str) -> None:
        """Select a heater and surface panel command failures."""
        await self._async_execute_changes({HEATER_ATTR: heater})

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set new target temperatures."""
        low_temp = kwargs.get(ATTR_TARGET_TEMP_LOW)
        high_temp = kwargs.get(ATTR_TARGET_TEMP_HIGH)

        if low_temp is not None:
            await self._async_execute_command(
                self._controller.set_heating_setpoint(
                    self._pool_object.objnam, self._coerce_setpoint(low_temp)
                )
            )

        if high_temp is not None:
            await self._async_execute_command(
                self._controller.set_cooling_setpoint(
                    self._pool_object.objnam, self._coerce_setpoint(high_temp)
                )
            )

    @staticmethod
    def _coerce_setpoint(value: Any) -> int:
        """Coerce a service-supplied setpoint to int or raise a clean error."""
        try:
            return whole_degrees(value)
        except (ValueError, TypeError) as err:
            raise HomeAssistantError(f"Invalid temperature value '{value}'") from err

    async def async_turn_on(self) -> None:
        """Turn on the climate entity."""
        if self._heater_list:
            await self._async_select_heater(self._heater_list[0])

    async def async_turn_off(self) -> None:
        """Turn off the climate entity."""
        await self._async_select_heater(NULL_OBJNAM)

    def isUpdated(self, updates: dict[str, dict[str, Any]]) -> bool:
        """Return true if the entity is updated."""
        if (
            not self.coordinator.structural_refresh
            and self._heater_list_cache is not None
            and any(
                LISTORD_ATTR in updates.get(heater, {})
                for heater in self._heater_list_cache
            )
        ):
            self._heater_list_cache = None
        my_updates = updates.get(self._pool_object.objnam, {})
        if bool(
            my_updates
            and {
                STATUS_ATTR,
                HEATER_ATTR,
                HTMODE_ATTR,
                LOTMP_ATTR,
                HITMP_ATTR,
                LSTTMP_ATTR,
            }
            & my_updates.keys()
        ):
            return True
        # hvac_action also depends on the heater objects' COOL attribute, which
        # arrives as an update for the HEATER objnam, not the body.
        try:
            dependencies = self._resolved_coordinator_update_dependencies()
        except Exception:
            dependencies = dict.fromkeys(self._heater_list)
        return any(COOL_ATTR in updates.get(objnam, {}) for objnam in dependencies)
