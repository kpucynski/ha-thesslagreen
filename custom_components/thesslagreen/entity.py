"""Shared entity base for the Thessla Green Modbus integration."""

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import MODEL_NAMES
from .const import DOMAIN
from .coordinator import ThesslaGreenCoordinator


class ThesslaGreenEntity(CoordinatorEntity[ThesslaGreenCoordinator]):
    """An entity of one AirPack4 or Particle+ unit."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: ThesslaGreenCoordinator, description: EntityDescription
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        identity = coordinator.identity
        unique_id = coordinator.config_entry.unique_id
        self._attr_unique_id = f"{unique_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, unique_id)},
            name=MODEL_NAMES[coordinator.model],
            manufacturer="Thessla Green",
            model=MODEL_NAMES[coordinator.model],
            serial_number=identity.serial_number,
            sw_version=identity.firmware,
        )
