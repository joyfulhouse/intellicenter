"""Pentair Intellicenter switches.

This module provides switch entities for pool circuits, bodies of water,
superchlorinate mode, and vacation mode.
"""

from __future__ import annotations

from collections.abc import Iterable
import logging
from typing import Any, NoReturn

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from pyintellicenter import (
    BODY_TYPE,
    CHEM_TYPE,
    CIRCGRP_TYPE,
    HEATER_ATTR,
    HTMODE_ATTR,
    SCHED_TYPE,
    STATUS_ATTR,
    STATUS_OFF,
    STATUS_ON,
    SUPER_ATTR,
    SYSTEM_TYPE,
    VACFLO_ATTR,
    VOL_ATTR,
    PoolObject,
)

from . import (
    IntelliCenterConfigEntry,
    OnOffControlMixin,
    PoolEntity,
    ScheduleEntity,
    async_setup_pool_entities,
    is_user_circuit,
    protocol_on_off,
)
from .advanced_settings import MANOVR_ATTR, manual_priority_supported
from .const import CHLORINATOR_SUBTYPE, DNTSTP_ATTR, DOMAIN, MANHT_ATTR
from .coordinator import IntelliCenterCoordinator

_LOGGER = logging.getLogger(__name__)

# Coordinator handles updates via push, so no parallel update limit needed
PARALLEL_UPDATES = 0

SCHEDULE_TOGGLE_ISSUE_URL = "https://github.com/joyfulhouse/intellicenter/issues/218"


def _build_entities(
    coordinator: IntelliCenterCoordinator, candidates: Iterable[PoolObject]
) -> list[SwitchEntity]:
    """Build switch entities for the given candidate pool objects."""
    switches: list[SwitchEntity] = []
    for pool_obj in candidates:
        if pool_obj.objtype != CIRCGRP_TYPE and manual_priority_supported(
            pool_obj[MANOVR_ATTR]
        ):
            switches.append(ManualPrioritySwitch(coordinator, pool_obj))
        if pool_obj.objtype == BODY_TYPE:
            switches.append(PoolBody(coordinator, pool_obj))
        elif (
            pool_obj.objtype == CHEM_TYPE
            and pool_obj.subtype == CHLORINATOR_SUBTYPE
            and SUPER_ATTR in pool_obj.attribute_keys
        ):
            switches.append(
                PoolCircuit(
                    coordinator,
                    pool_obj,
                    attribute_key=SUPER_ATTR,
                    name="+ Superchlorinate",
                    icon="mdi:alpha-s-box-outline",
                )
            )
        elif is_user_circuit(pool_obj):
            if not (pool_obj.is_a_light or pool_obj.is_a_light_show):
                is_group = pool_obj.subtype == "CIRCGRP"
                switches.append(
                    PoolCircuit(
                        coordinator,
                        pool_obj,
                        icon=(
                            "mdi:alpha-g-box-outline"
                            if is_group
                            else "mdi:alpha-f-box-outline"
                        ),
                        enabled_by_default=pool_obj.is_featured or is_group,
                    )
                )
            switches.append(
                PoolCircuit(
                    coordinator,
                    pool_obj,
                    attribute_key=DNTSTP_ATTR,
                    name="+ Don't Stop",
                    icon="mdi:timer-off-outline",
                    enabled_by_default=False,
                    entity_category=EntityCategory.CONFIG,
                )
            )
        elif pool_obj.objtype == SCHED_TYPE:
            switches.append(PoolSchedule(coordinator, pool_obj))
        elif pool_obj.objtype == SYSTEM_TYPE:
            # Vacation mode uses convenience method
            switches.append(PoolVacation(coordinator, pool_obj))
            switches.append(ManualHeatSwitch(coordinator, pool_obj))
    return switches


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IntelliCenterConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Load Pentair switch entities based on a config entry."""
    async_setup_pool_entities(entry, async_add_entities, _build_entities)


class PoolCircuit(PoolEntity, OnOffControlMixin, SwitchEntity):
    """Representation of a standard pool circuit.

    Uses OnOffControlMixin for is_on, async_turn_on, async_turn_off.
    PoolEntity must come first to provide the awaited execute path for the mixin.
    """

    _attr_device_class = SwitchDeviceClass.SWITCH

    def __init__(
        self,
        coordinator: IntelliCenterCoordinator,
        pool_object: PoolObject,
        attribute_key: str | None = None,
        name: str | None = None,
        icon: str | None = None,
        enabled_by_default: bool = True,
        entity_category: EntityCategory | None = None,
    ) -> None:
        """Initialize a pool circuit switch."""
        super().__init__(
            coordinator,
            pool_object,
            attribute_key=attribute_key or STATUS_ATTR,
            name=name,
            icon=icon,
            enabled_by_default=enabled_by_default,
        )
        if entity_category is not None:
            self._attr_entity_category = entity_category

    @property
    def is_on(self) -> bool | None:
        """Return circuit state, or unknown for missing/malformed values."""
        if self._optimistic_state is not None:
            return self._optimistic_state
        return protocol_on_off(self._pool_object[self._attribute_key])


class PoolSchedule(ScheduleEntity, SwitchEntity):
    """Read-only view of a schedule's enabled state.

    Kept as a switch so existing entity IDs and automations keep resolving,
    but turning it on or off raises instead of writing to the panel.
    """

    _attr_icon = "mdi:calendar-check"
    _attr_device_class = SwitchDeviceClass.SWITCH

    def __init__(
        self,
        coordinator: IntelliCenterCoordinator,
        pool_object: PoolObject,
    ) -> None:
        """Initialize a schedule enable switch."""
        super().__init__(coordinator, pool_object, enabled_by_default=False)

    @property
    def name(self) -> str:
        """Return the schedule display name."""
        return f"Schedule ({self._pool_object.sname or 'Unknown'})"

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Refuse: the panel's local API cannot enable a schedule yet."""
        self._raise_schedule_toggle_unsupported()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Refuse: the panel's local API cannot disable a schedule yet."""
        self._raise_schedule_toggle_unsupported()

    def _raise_schedule_toggle_unsupported(self) -> NoReturn:
        """Raise without writing to the panel.

        IntelliCenter acknowledges a SETPARAMLIST write of SCHED.STATUS but
        does not apply it, so sending it would silently do nothing. The real
        command used by the Pentair app has not been captured yet (#218).
        """
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="schedule_toggle_unsupported",
            translation_placeholders={"issue_url": SCHEDULE_TOGGLE_ISSUE_URL},
        )


class PoolBody(PoolCircuit):
    """Representation of a body of water."""

    _attr_icon = "mdi:pool"

    def __init__(
        self,
        coordinator: IntelliCenterCoordinator,
        pool_object: PoolObject,
    ) -> None:
        """Initialize a Pool body from the underlying circuit."""
        super().__init__(coordinator, pool_object)
        self._extra_state_attrs = {VOL_ATTR, HEATER_ATTR, HTMODE_ATTR}


class ManualPrioritySwitch(PoolEntity, SwitchEntity):
    """Manual operation priority on its panel-advertised owner."""

    _attr_device_class = SwitchDeviceClass.SWITCH
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:hand-back-right"

    def __init__(
        self,
        coordinator: IntelliCenterCoordinator,
        pool_object: PoolObject,
    ) -> None:
        """Initialize a separate MANOVR identity without changing Manual Heat."""
        super().__init__(
            coordinator,
            pool_object,
            attribute_key=MANOVR_ATTR,
            name="Manual operation priority",
        )

    def _supported_owner(self) -> PoolObject | None:
        """Require one unambiguous, currently recognized owner in the live model."""
        owners = [
            obj
            for obj in self.coordinator.model
            if obj.objtype != CIRCGRP_TYPE
            and manual_priority_supported(obj[MANOVR_ATTR])
        ]
        if len(owners) != 1 or owners[0].objnam != self._pool_object.objnam:
            return None
        return owners[0]

    @property
    def available(self) -> bool:
        """Disable writes after disconnect, loss of support, or ambiguous ownership."""
        return super().available and self._supported_owner() is not None

    @property
    def is_on(self) -> bool | None:
        """Report only panel state; a write acknowledgement is not readback."""
        owner = self._supported_owner()
        return protocol_on_off(owner[MANOVR_ATTR]) if owner is not None else None

    def coordinator_update_dependencies(self) -> dict[str, set[str] | None]:
        """Re-evaluate ownership when another advertised owner changes."""
        return {
            obj.objnam: {MANOVR_ATTR}
            for obj in self.coordinator.model
            if MANOVR_ATTR in obj.attribute_keys
            and obj.objnam != self._pool_object.objnam
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable manual operation priority."""
        await self._async_set_priority(STATUS_ON)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable manual operation priority."""
        await self._async_set_priority(STATUS_OFF)

    def _refusal_reason(self) -> str | None:
        """Name why a write would be refused, or None when it may be sent."""
        if not self.coordinator.connected:
            return "panel_not_connected"
        if not super().available:
            return "command_failed"
        recognized = [
            obj
            for obj in self.coordinator.model
            if obj.objtype != CIRCGRP_TYPE
            and manual_priority_supported(obj[MANOVR_ATTR])
        ]
        if len(recognized) > 1 or (
            len(recognized) == 1 and recognized[0].objnam != self._pool_object.objnam
        ):
            return "manual_priority_ambiguous"
        if not recognized:
            return "manual_priority_unconfirmed"
        return None

    async def _async_set_priority(self, value: str) -> None:
        """Await the write and propagate protocol failures without changing state.

        A refused write sends nothing; the error names the reason instead of
        reporting a command failure for a command that was never sent.
        """
        if not self.available:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key=self._refusal_reason() or "command_failed",
            )
        await self._async_execute_changes({MANOVR_ATTR: value})


class ManualHeatSwitch(PoolEntity, SwitchEntity):
    """Spa Manual Heat configuration switch."""

    _attr_device_class = SwitchDeviceClass.SWITCH
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:heat-wave"

    def __init__(
        self,
        coordinator: IntelliCenterCoordinator,
        pool_object: PoolObject,
    ) -> None:
        """Initialize Spa Manual Heat."""
        super().__init__(
            coordinator,
            pool_object,
            attribute_key=MANHT_ATTR,
            name="Spa Manual Heat",
        )

    @property
    def is_on(self) -> bool | None:
        """Return the configured state, or unknown if it has not synchronized."""
        return protocol_on_off(self._pool_object[self._attribute_key])

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable Spa Manual Heat."""
        await self._async_set_manual_heat(STATUS_ON)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable Spa Manual Heat."""
        await self._async_set_manual_heat(STATUS_OFF)

    async def _async_set_manual_heat(self, value: str) -> None:
        """Write MANHT and translate protocol failures."""
        await self._async_execute_command(
            self._controller.request_changes(
                self._pool_object.objnam, {MANHT_ATTR: value}
            ),
            translation_key="command_failed",
        )


class PoolVacation(PoolEntity, SwitchEntity):
    """Representation of vacation mode using convenience methods.

    Uses pyintellicenter set_vacation_mode() for control operations.
    This is a configuration entity that controls system-wide vacation behavior.
    """

    _attr_device_class = SwitchDeviceClass.SWITCH
    _attr_icon = "mdi:palm-tree"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_entity_registry_enabled_default = True

    def __init__(
        self,
        coordinator: IntelliCenterCoordinator,
        pool_object: PoolObject,
    ) -> None:
        """Initialize vacation mode switch."""
        super().__init__(
            coordinator,
            pool_object,
            attribute_key=VACFLO_ATTR,
            name="Vacation mode",
        )

    @property
    def is_on(self) -> bool:
        """Return true if vacation mode is enabled."""
        if self._optimistic_state is not None:
            return self._optimistic_state
        return bool(self._controller.is_vacation_mode())

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Enable vacation mode using convenience method."""
        await self._async_set_vacation_mode(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Disable vacation mode using convenience method."""
        await self._async_set_vacation_mode(False)

    async def _async_set_vacation_mode(self, state: bool) -> None:
        """Write vacation mode optimistically, reverting if the command fails."""
        self._optimistic_state = state
        self.async_write_ha_state()
        try:
            await self._async_execute_command(self._controller.set_vacation_mode(state))
        except HomeAssistantError:
            # The panel never received the change: drop the optimistic state so
            # the UI snaps back to reality, then surface the error to the call.
            self._clear_optimistic_state()
            self.async_write_ha_state()
            raise
