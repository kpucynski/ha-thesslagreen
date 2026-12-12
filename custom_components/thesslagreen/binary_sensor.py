"""Binary sensors for Thessla Green AirPack4 and Particle+ units."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import Model
from .coordinator import ThesslaGreenConfigEntry
from .entity import ThesslaGreenEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class ThesslaGreenBinarySensorDescription(BinarySensorEntityDescription):
    """Describes a binary sensor of an AirPack4 or Particle+ unit."""

    is_on_fn: Callable[[Any], bool]
    attributes_fn: Callable[[Any], dict[str, Any]] | None = None


POWER = ThesslaGreenBinarySensorDescription(
    key="power",
    device_class=BinarySensorDeviceClass.POWER,
    is_on_fn=lambda data: data.is_on,
)
WARNING = ThesslaGreenBinarySensorDescription(
    key="warning",
    translation_key="warning",
    device_class=BinarySensorDeviceClass.PROBLEM,
    is_on_fn=lambda data: data.has_warning,
    attributes_fn=lambda data: {"codes": data.warnings},
)

AIRPACK_BINARY_SENSORS: tuple[ThesslaGreenBinarySensorDescription, ...] = (
    POWER,
    WARNING,
    ThesslaGreenBinarySensorDescription(
        key="error",
        translation_key="error",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=lambda data: data.has_error,
        attributes_fn=lambda data: {
            "codes": data.errors,
            "stop_code": f"S{data.stop_code}" if data.stop_code else None,
        },
    ),
    ThesslaGreenBinarySensorDescription(
        key="bypass_damper",
        translation_key="bypass_damper",
        device_class=BinarySensorDeviceClass.OPENING,
        is_on_fn=lambda data: data.bypass_damper,
    ),
    ThesslaGreenBinarySensorDescription(
        key="fans",
        translation_key="fans",
        device_class=BinarySensorDeviceClass.RUNNING,
        is_on_fn=lambda data: data.fans_powered,
    ),
    ThesslaGreenBinarySensorDescription(
        key="constant_flow",
        translation_key="constant_flow",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        is_on_fn=lambda data: data.constant_flow_active,
    ),
    ThesslaGreenBinarySensorDescription(
        key="heating_cable",
        translation_key="heating_cable",
        device_class=BinarySensorDeviceClass.HEAT,
        entity_registry_enabled_default=False,
        is_on_fn=lambda data: data.heating_cable,
    ),
    ThesslaGreenBinarySensorDescription(
        key="gwc",
        translation_key="gwc",
        device_class=BinarySensorDeviceClass.RUNNING,
        entity_registry_enabled_default=False,
        is_on_fn=lambda data: data.gwc_relay,
    ),
    ThesslaGreenBinarySensorDescription(
        key="hood",
        translation_key="hood",
        entity_registry_enabled_default=False,
        is_on_fn=lambda data: data.hood_output,
    ),
    ThesslaGreenBinarySensorDescription(
        key="antifreeze",
        translation_key="antifreeze",
        device_class=BinarySensorDeviceClass.RUNNING,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda data: data.antifreeze_active,
    ),
    ThesslaGreenBinarySensorDescription(
        key="post_heater",
        translation_key="post_heater",
        device_class=BinarySensorDeviceClass.HEAT,
        entity_registry_enabled_default=False,
        is_on_fn=lambda data: data.post_heater,
    ),
    ThesslaGreenBinarySensorDescription(
        key="gwc_regeneration",
        translation_key="gwc_regeneration",
        device_class=BinarySensorDeviceClass.RUNNING,
        entity_registry_enabled_default=False,
        is_on_fn=lambda data: data.gwc_regeneration,
    ),
    ThesslaGreenBinarySensorDescription(
        key="water_removal",
        translation_key="water_removal",
        device_class=BinarySensorDeviceClass.RUNNING,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        is_on_fn=lambda data: data.water_removal_active,
    ),
)

PARTICLE_BINARY_SENSORS: tuple[ThesslaGreenBinarySensorDescription, ...] = (
    POWER,
    WARNING,
    ThesslaGreenBinarySensorDescription(
        key="error",
        translation_key="error",
        device_class=BinarySensorDeviceClass.PROBLEM,
        is_on_fn=lambda data: data.has_error,
        attributes_fn=lambda data: {"codes": data.errors},
    ),
    ThesslaGreenBinarySensorDescription(
        key="filtration_paused",
        translation_key="filtration_paused",
        is_on_fn=lambda data: data.filtration_blocked,
    ),
    ThesslaGreenBinarySensorDescription(
        key="enable_signal",
        translation_key="enable_signal",
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda data: data.enable_signal,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ThesslaGreenConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up binary sensors for the unit."""
    coordinator = config_entry.runtime_data
    descriptions = (
        AIRPACK_BINARY_SENSORS
        if coordinator.model is Model.AIRPACK4
        else PARTICLE_BINARY_SENSORS
    )
    async_add_entities(
        ThesslaGreenBinarySensor(coordinator, description)
        for description in descriptions
    )


class ThesslaGreenBinarySensor(ThesslaGreenEntity, BinarySensorEntity):
    """A binary sensor of an AirPack4 or Particle+ unit."""

    entity_description: ThesslaGreenBinarySensorDescription

    @property
    def is_on(self) -> bool:
        """Return the state."""
        return self.entity_description.is_on_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the active alarm codes."""
        if (attributes_fn := self.entity_description.attributes_fn) is None:
            return None
        return attributes_fn(self.coordinator.data)
