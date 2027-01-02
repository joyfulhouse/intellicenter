"""Pentair Intellicenter binary sensors.

This module provides binary sensor entities for:
- Freeze protection circuits
- Heater status
- Schedule status
- Pump status
- Pump fault flags (diagnostic)
- IntelliChem alarm indicators (diagnostic)
"""

from __future__ import annotations

from collections.abc import Iterable
import logging
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from pyintellicenter import (
    ACT_ATTR,
    BODY_ATTR,
    BODY_TYPE,
    CHEM_TYPE,
    CIRCUIT_ATTR,
    CIRCUIT_TYPE,
    DAY_ATTR,
    GPM_ATTR,
    HEATER_ATTR,
    HEATER_TYPE,
    HTMODE_ATTR,
    LOTMP_ATTR,
    ORPHI_ATTR,
    ORPLO_ATTR,
    PHHI_ATTR,
    PHLO_ATTR,
    PUMP_STATUS_ON,
    PUMP_TYPE,
    PWR_ATTR,
    RPM_ATTR,
    SCHED_TYPE,
    SERVICE_ATTR,
    SNAME_ATTR,
    STATUS_ATTR,
    STATUS_ON,
    SYSTEM_TYPE,
    TIME_ATTR,
    TIMOUT_ATTR,
    UPDATE_ATTR,
    VACFLO_ATTR,
    PoolObject,
)

from . import (
    IntelliCenterConfigEntry,
    PoolEntity,
    ScheduleEntity,
    async_setup_pool_entities,
    protocol_on_off,
)
from .const import (
    CHEM_CONTROLLER_SUBTYPE,
    DNTSTP_ATTR,
    DOMAIN,
    PUMP_FAULT_ATTRS,
    SINGLE_ATTR,
)
from .coordinator import IntelliCenterCoordinator
from .sensor import normalize_system_mode

_LOGGER = logging.getLogger(__name__)

# Coordinator handles updates via push, so no parallel update limit needed
PARALLEL_UPDATES = 0

_CHEM_ALERT_ENTITY_KEY = "CHEM_ALERT"


def _build_entities(
    coordinator: IntelliCenterCoordinator, candidates: Iterable[PoolObject]
) -> list[
    PoolBinarySensor
    | ChemAlertBinarySensor
    | FirmwareUpdateBinarySensor
    | HeaterBinarySensor
    | PumpBinarySensor
    | ScheduleBinarySensor
    | SystemModeBinarySensor
]:
    """Build binary sensor entities for the given candidate pool objects."""
    sensors: list[
        PoolBinarySensor
        | ChemAlertBinarySensor
        | FirmwareUpdateBinarySensor
        | HeaterBinarySensor
        | PumpBinarySensor
        | ScheduleBinarySensor
        | SystemModeBinarySensor
    ] = []

    for obj in candidates:
        if obj.objtype == CIRCUIT_TYPE and obj.subtype == "FRZ":
            sensors.append(
                PoolBinarySensor(
                    coordinator,
                    obj,
                    icon="mdi:snowflake",
                    device_class=BinarySensorDeviceClass.COLD,
                    entity_category=EntityCategory.DIAGNOSTIC,
                )
            )
        elif obj.objtype == HEATER_TYPE:
            sensors.append(
                HeaterBinarySensor(
                    coordinator,
                    obj,
                )
            )
        elif obj.objtype == SCHED_TYPE:
            sensors.append(
                ScheduleBinarySensor(
                    coordinator,
                    obj,
                )
            )
        elif obj.objtype == PUMP_TYPE:
            sensors.append(PumpBinarySensor(coordinator, obj))
            for attribute, label in PUMP_FAULT_ATTRS.items():
                # A panel that doesn't know a flag omits it or echoes its name.
                if protocol_on_off(obj[attribute]) is not None:
                    sensors.append(
                        PoolBinarySensor(
                            coordinator,
                            obj,
                            attribute_key=attribute,
                            name=f"+ {label}",
                            device_class=BinarySensorDeviceClass.PROBLEM,
                            entity_category=EntityCategory.DIAGNOSTIC,
                        )
                    )
        elif obj.objtype == CHEM_TYPE and obj.subtype == CHEM_CONTROLLER_SUBTYPE:
            sensors.append(ChemAlertBinarySensor(coordinator, obj))
            # IntelliChem alarm indicators (diagnostic entities)
            if PHHI_ATTR in obj.attribute_keys:
                sensors.append(
                    PoolBinarySensor(
                        coordinator,
                        obj,
                        attribute_key=PHHI_ATTR,
                        name="+ (pH High Alarm)",
                        icon="mdi:alert-plus-outline",
                        device_class=BinarySensorDeviceClass.PROBLEM,
                        entity_category=EntityCategory.DIAGNOSTIC,
                    )
                )
            if PHLO_ATTR in obj.attribute_keys:
                sensors.append(
                    PoolBinarySensor(
                        coordinator,
                        obj,
                        attribute_key=PHLO_ATTR,
                        name="+ (pH Low Alarm)",
                        icon="mdi:alert-minus-outline",
                        device_class=BinarySensorDeviceClass.PROBLEM,
                        entity_category=EntityCategory.DIAGNOSTIC,
                    )
                )
            if ORPHI_ATTR in obj.attribute_keys:
                sensors.append(
                    PoolBinarySensor(
                        coordinator,
                        obj,
                        attribute_key=ORPHI_ATTR,
                        name="+ (ORP High Alarm)",
                        icon="mdi:alert-plus-outline",
                        device_class=BinarySensorDeviceClass.PROBLEM,
                        entity_category=EntityCategory.DIAGNOSTIC,
                    )
                )
            if ORPLO_ATTR in obj.attribute_keys:
                sensors.append(
                    PoolBinarySensor(
                        coordinator,
                        obj,
                        attribute_key=ORPLO_ATTR,
                        name="+ (ORP Low Alarm)",
                        icon="mdi:alert-minus-outline",
                        device_class=BinarySensorDeviceClass.PROBLEM,
                        entity_category=EntityCategory.DIAGNOSTIC,
                    )
                )
        elif obj.objtype == SYSTEM_TYPE:
            sensors.append(FirmwareUpdateBinarySensor(coordinator, obj))
            if SERVICE_ATTR in obj.attribute_keys:
                # Panel operating-mode problem indicator: on whenever the panel is
                # not in normal automatic operation (Service or Time Out), e.g.
                # left in service mode after maintenance or a power outage.
                sensors.append(SystemModeBinarySensor(coordinator, obj))
    return sensors


async def async_setup_entry(
    hass: HomeAssistant,
    entry: IntelliCenterConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Load pool binary sensors based on a config entry."""
    async_add_entities([ConnectionBinarySensor(entry.runtime_data)])
    async_setup_pool_entities(entry, async_add_entities, _build_entities)


# -------------------------------------------------------------------------------------


class ConnectionBinarySensor(
    CoordinatorEntity[IntelliCenterCoordinator], BinarySensorEntity
):
    """Observe the local transport independently of equipment availability."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_has_entity_name = True
    _attr_translation_key = "connection"

    def __init__(self, coordinator: IntelliCenterCoordinator) -> None:
        """Subscribe to the existing coordinator's broadcasts."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_connection"

    @property
    def available(self) -> bool:
        """A known disconnection is still an available observation."""
        return True

    @property
    def is_on(self) -> bool:
        """Return whether the handler observes a live connection."""
        return self.coordinator.connected

    @property
    def device_info(self) -> DeviceInfo:
        """Describe the shared device even when no equipment was discovered."""
        system_info = self.coordinator.system_info
        return DeviceInfo(
            identifiers={(DOMAIN, self.coordinator.config_entry.entry_id)},
            manufacturer="Pentair",
            model="IntelliCenter",
            name=system_info.prop_name if system_info else "IntelliCenter",
            sw_version=system_info.sw_version if system_info else None,
        )

    async def async_update(self) -> None:
        """Keep manual refresh local; this push observer makes no requests."""


class PoolBinarySensor(PoolEntity, BinarySensorEntity):
    """Representation of a Pentair Binary Sensor.

    Used for freeze protection, schedule status, pump running status,
    and IntelliChem alarm indicators.
    """

    def __init__(
        self,
        coordinator: IntelliCenterCoordinator,
        pool_object: PoolObject,
        value_for_on: str = STATUS_ON,
        device_class: BinarySensorDeviceClass | None = None,
        entity_category: EntityCategory | None = None,
        **kwargs: Any,
    ) -> None:
        """Initialize a pool binary sensor.

        Args:
            coordinator: The coordinator for this integration
            pool_object: The PoolObject this sensor represents
            value_for_on: The attribute value that indicates "on" state
            device_class: The device class for this sensor
            entity_category: The entity category (e.g., DIAGNOSTIC)
            **kwargs: Additional arguments passed to PoolEntity
        """
        super().__init__(coordinator, pool_object, **kwargs)
        self._value_for_on = value_for_on
        if device_class:
            self._attr_device_class = device_class
        if entity_category:
            self._attr_entity_category = entity_category

    @property
    def is_on(self) -> bool:
        """Return true if sensor is on."""
        return bool(self._pool_object[self._attribute_key] == self._value_for_on)


# Real-time telemetry a variable-speed pump publishes while it turns. A pump
# that publishes none of these has only STATUS to go on.
PUMP_ACTIVITY_ATTRS = (RPM_ATTR, PWR_ATTR, GPM_ATTR)


class PumpBinarySensor(PoolEntity, BinarySensorEntity):
    """Pump running state, derived from telemetry rather than STATUS.

    IntelliCenter reports a pump's STATUS as ``PUMP_STATUS_ON`` ("10") while the
    pump is *enabled*, not while it is turning: on VSF pumps STATUS sits at "10"
    at 0 RPM, so a STATUS-keyed sensor reads ``on`` permanently (issue #112).
    The panel also never pushes STATUS for a pump - only the RPM/PWR/GPM
    telemetry - so a STATUS-keyed ``isUpdated`` never fires when a pump starts
    or stops, even where STATUS does move.

    Any of RPM, PWR or GPM reading above zero therefore means running. The
    telemetry is re-read on each evaluation rather than latched at construction:
    a pump's first dispatch can arrive before the panel has backfilled these
    attributes, the same gap the coordinator's ``_pending_redispatch`` covers.
    Single-speed pumps publish no telemetry at all and fall back to the STATUS
    comparison, so their behaviour is unchanged.

    ``attribute_key`` stays at its ``STATUS_ATTR`` default so ``unique_id`` -
    and therefore every existing pump entity - carries over unchanged.
    """

    _attr_device_class = BinarySensorDeviceClass.RUNNING

    @property
    def _activity_values(self) -> list[float]:
        """Return each pump telemetry reading that parses as a number.

        An attribute the pump does not publish is absent (``None``) or empty and
        is skipped; a published zero parses and counts as "not turning".
        """
        values: list[float] = []
        for attribute in PUMP_ACTIVITY_ATTRS:
            try:
                values.append(float(self._pool_object[attribute]))
            except (TypeError, ValueError):
                continue
        return values

    @property
    def is_on(self) -> bool:
        """Return True while the pump is actually turning."""
        values = self._activity_values
        if not values:
            # Single-speed pump: no telemetry, so STATUS is all we have.
            return bool(self._pool_object[STATUS_ATTR] == PUMP_STATUS_ON)
        return any(value > 0 for value in values)

    def isUpdated(self, updates: dict[str, dict[str, Any]]) -> bool:
        """Return whether telemetry - or, absent it, STATUS - changed."""
        return self._check_attributes_updated(
            updates, *PUMP_ACTIVITY_ATTRS, STATUS_ATTR
        )


class ChemAlertBinarySensor(PoolEntity, BinarySensorEntity):
    """Aggregate IntelliChem alarm state."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:flask-empty-remove-outline"
    _alert_attributes = (PHHI_ATTR, PHLO_ATTR, ORPHI_ATTR, ORPLO_ATTR)

    def __init__(
        self,
        coordinator: IntelliCenterCoordinator,
        pool_object: PoolObject,
    ) -> None:
        """Initialize the aggregate alert sensor."""
        super().__init__(
            coordinator,
            pool_object,
            attribute_key=_CHEM_ALERT_ENTITY_KEY,
            name="+ Chemistry Alert",
        )

    @property
    def _input_states(self) -> tuple[bool | None, ...]:
        """Return the normalized states of every alarm input."""
        return tuple(
            protocol_on_off(self._pool_object[attribute])
            for attribute in self._alert_attributes
        )

    @property
    def is_on(self) -> bool | None:
        """Return whether any chemistry alarm is active."""
        states = self._input_states
        if any(state is True for state in states):
            return True
        if all(state is False for state in states):
            return False
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return active alert names alongside the standard metadata."""
        attributes = super().extra_state_attributes
        if self.is_on is not None:
            attributes["active_alerts"] = (
                self._controller.get_chem_alerts(self._pool_object.objnam)
                if self._controller.has_chem_alert(self._pool_object.objnam)
                else []
            )
        return attributes

    def isUpdated(self, updates: dict[str, dict[str, Any]]) -> bool:
        """Return whether any contributing alarm attribute changed."""
        return self._check_attributes_updated(updates, *self._alert_attributes)


class FirmwareUpdateBinarySensor(PoolEntity, BinarySensorEntity):
    """Report whether the panel advertises an available firmware update."""

    _attr_device_class = BinarySensorDeviceClass.UPDATE
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: IntelliCenterCoordinator,
        pool_object: PoolObject,
    ) -> None:
        """Initialize the firmware-update availability sensor."""
        super().__init__(
            coordinator,
            pool_object,
            attribute_key=UPDATE_ATTR,
            name="Firmware Update Available",
        )

    @property
    def is_on(self) -> bool | None:
        """Map numeric update flags plus canonical protocol ON/OFF values."""
        value = self._pool_object[self._attribute_key]
        mapped = protocol_on_off(value)
        if mapped is not None:
            return mapped
        if value == "1":
            return True
        if value == "0":
            return False
        return None


# -------------------------------------------------------------------------------------


# Heater activity reason codes (#183). Stable strings for automations and
# diagnostics; see docs/heater-activity-attribution.md.
ACTIVITY_NO_BODY = "no_body_association"
ACTIVITY_BODY_MISSING = "associated_body_missing"
ACTIVITY_BODY_STATUS_UNKNOWN = "body_status_unknown"
ACTIVITY_BODY_MALFORMED = "body_activity_malformed"
ACTIVITY_SOURCE_UNVERIFIED = "body_active_source_unverified"
ACTIVITY_IDLE = "all_bodies_idle"


class HeaterBinarySensor(PoolEntity, BinarySensorEntity):
    """Representation of a Heater binary sensor.

    Report known inactivity without inferring physical source activity.

    Body HTMODE describes activity, while HEATER selects a source. Neither
    confirms that this physical heater is firing. Active or incomplete body
    telemetry therefore remains unknown pending hardware source evidence.
    """

    _attr_device_class = BinarySensorDeviceClass.HEAT
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:fire-circle"

    def __init__(
        self,
        coordinator: IntelliCenterCoordinator,
        pool_object: PoolObject,
        **kwargs: Any,
    ) -> None:
        """Initialize a heater binary sensor.

        Args:
            coordinator: The coordinator for this integration
            pool_object: The PoolObject (heater) this sensor represents
            **kwargs: Additional arguments passed to PoolEntity
        """
        super().__init__(coordinator, pool_object, **kwargs)

    @property
    def _bodies(self) -> set[str]:
        """Return the objnams of the bodies this heater serves, derived live.

        Reading BODY from the live pool object (instead of freezing it at
        construction - the issue-#57 staleness class) means a heater rewired
        to a different body keeps reporting correctly without a reload.
        """
        body_attr = self._pool_object[BODY_ATTR]
        return set(body_attr.split()) if isinstance(body_attr, str) else set()

    def coordinator_update_dependencies(self) -> dict[str, set[str] | None]:
        """Route updates from every body this heater can serve."""
        body_objnams = self._bodies | {
            body.objnam for body in self.coordinator.model.get_by_type(BODY_TYPE)
        }
        return {
            objnam: {STATUS_ATTR, HEATER_ATTR, HTMODE_ATTR} for objnam in body_objnams
        }

    def _assess_activity(self) -> tuple[bool | None, str, list[str]]:
        """Return (state, reason, considered bodies) from one evaluation.

        Off only when every relevant body reports no activity. Include both the
        live BODY association and bodies selecting this heater: HCOMBO can use
        HEATER=NULL, and shared heaters can be selected outside their configured
        BODY list. Selection never confirms physical firing.

        The reason codes explain an unknown state; they describe panel reports,
        not physical equipment, and never turn unknown into on (#183).
        """
        if not self._bodies:
            return None, ACTIVITY_NO_BODY, []
        bodies = {
            body.objnam: body
            for body in self.coordinator.model.get_by_type(BODY_TYPE)
            if body.objnam in self._bodies
            or body[HEATER_ATTR] == self._pool_object.objnam
        }
        considered = sorted(bodies)
        if not bodies or self._bodies - bodies.keys():
            return None, ACTIVITY_BODY_MISSING, considered
        for body in bodies.values():
            status = protocol_on_off(body[STATUS_ATTR])
            if status is False:
                continue
            if status is None:
                return None, ACTIVITY_BODY_STATUS_UNKNOWN, considered
            htmode = body[HTMODE_ATTR]
            if (
                not isinstance(htmode, str)
                or not htmode.isascii()
                or not htmode.isdecimal()
            ):
                return None, ACTIVITY_BODY_MALFORMED, considered
            if htmode.strip("0"):
                return None, ACTIVITY_SOURCE_UNVERIFIED, considered
        return False, ACTIVITY_IDLE, considered

    @property
    def is_on(self) -> bool | None:
        """Return off only when every relevant body reports no activity."""
        return self._assess_activity()[0]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Explain the state, so an unknown reading says why it is unknown."""
        attributes = super().extra_state_attributes
        _state, reason, considered = self._assess_activity()
        attributes["activity_reason"] = reason
        attributes["considered_bodies"] = considered
        return attributes

    def isUpdated(self, updates: dict[str, dict[str, Any]]) -> bool:
        """Return true if the entity is updated by the updates from IntelliCenter.

        Checks both:
        1. If any body's heating-related attributes changed
        2. If the heater object itself was updated (e.g., availability change)

        Args:
            updates: Dictionary of object updates

        Returns:
            True if this heater sensor's state may have changed
        """
        # Check if any body's heating-related attributes changed. Include the
        # heater's live BODY list as a fallback for objects not yet in the model.
        try:
            body_objnams = self._resolved_coordinator_update_dependencies().keys()
        except Exception:
            return True
        for objnam in body_objnams & updates.keys():
            if {STATUS_ATTR, HEATER_ATTR, HTMODE_ATTR} & updates[objnam].keys():
                return True

        # Also check if the heater object itself was updated
        if self._pool_object.objnam in updates:
            return True

        return False


# -------------------------------------------------------------------------------------


class ScheduleBinarySensor(ScheduleEntity, BinarySensorEntity):
    """Representation of a schedule status sensor.

    Shows whether a schedule is currently active (running).
    Named as "Schedule (Object Name)" for grouping in the UI.
    """

    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:calendar-clock"

    def __init__(
        self,
        coordinator: IntelliCenterCoordinator,
        pool_object: PoolObject,
    ) -> None:
        """Initialize a schedule binary sensor."""
        super().__init__(
            coordinator,
            pool_object,
            attribute_key=ACT_ATTR,
            enabled_by_default=False,
        )

    @property
    def name(self) -> str:
        """Return the name as 'Schedule (Object Name)'."""
        sname = self._pool_object.sname or "Unknown"
        return f"Schedule ({sname})"

    def coordinator_update_dependencies(self) -> dict[str, set[str] | None]:
        """Route changes from the circuit named in diagnostic attributes."""
        circuit = self._pool_object[CIRCUIT_ATTR]
        return {circuit: {SNAME_ATTR}} if circuit else {}

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return schedule configuration details when available."""
        attributes = super().extra_state_attributes
        if not attributes:
            return attributes
        objnam = self._pool_object.objnam

        circuit = self._controller.get_schedule_circuit(objnam)
        if circuit is not None:
            attributes[CIRCUIT_ATTR] = circuit
            circuit_object = self.coordinator.model[circuit]
            if circuit_object is not None and circuit_object.sname is not None:
                attributes["CIRCUIT_NAME"] = circuit_object.sname

        helper_values = {
            DAY_ATTR: self._controller.get_schedule_days(objnam),
            TIME_ATTR: self._controller.get_schedule_start_time(objnam),
            TIMOUT_ATTR: self._controller.get_schedule_stop_time(objnam),
        }
        for key, value in helper_values.items():
            if value is not None:
                attributes[key] = value

        for key in (
            HEATER_ATTR,
            LOTMP_ATTR,
            SINGLE_ATTR,
            DNTSTP_ATTR,
            VACFLO_ATTR,
        ):
            value = self._pool_object[key]
            if value is not None:
                attributes[key] = value

        return attributes

    def isUpdated(self, updates: dict[str, dict[str, Any]]) -> bool:
        """Return true when running state or schedule details change."""
        return super().isUpdated(updates) or self._check_attributes_updated(
            updates,
            CIRCUIT_ATTR,
            DAY_ATTR,
            TIME_ATTR,
            TIMOUT_ATTR,
            HEATER_ATTR,
            LOTMP_ATTR,
            SINGLE_ATTR,
            DNTSTP_ATTR,
            STATUS_ATTR,
            VACFLO_ATTR,
        )


# -------------------------------------------------------------------------------------


class SystemModeBinarySensor(PoolEntity, BinarySensorEntity):
    """Problem sensor: on when the panel is not in normal automatic operation.

    IntelliCenter suspends schedules (and therefore automatic valve and pump
    control) while the panel is in Service or Time Out mode -- a state it can
    be left in after maintenance or a power outage, silently stopping
    circulation. This sensor mirrors the ``System Mode`` enum sensor's source
    attribute (``SERVICE`` on the SYSTEM object, normalized through
    ``normalize_system_mode()``) as a ``PROBLEM`` binary sensor so standard
    problem-entity dashboards and alert automations pick it up without
    custom template YAML.

    ``is_on`` is True for ``service``/``timeout``, False for ``auto``, and
    None (unknown) for unrecognized protocol values -- an unexpected string
    must not raise a false alarm.
    """

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:cog-off-outline"

    def __init__(
        self,
        coordinator: IntelliCenterCoordinator,
        pool_object: PoolObject,
        **kwargs: Any,
    ) -> None:
        """Initialize the Not in Auto problem sensor.

        Args:
            coordinator: The coordinator for this integration
            pool_object: The SYSTEM PoolObject
            **kwargs: Additional arguments passed to PoolEntity
        """
        super().__init__(
            coordinator,
            pool_object,
            attribute_key=SERVICE_ATTR,
            name="Not in Auto",
            **kwargs,
        )

    @property
    def is_on(self) -> bool | None:
        """Return True when the panel mode is Service or Time Out."""
        mode = normalize_system_mode(self._pool_object[self._attribute_key])
        if mode is None:
            return None
        return mode != "auto"
