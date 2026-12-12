"""Diagnostics support for the Thessla Green Modbus integration."""

import dataclasses
from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import ThesslaGreenConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, config_entry: ThesslaGreenConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = config_entry.runtime_data
    return {
        "model": coordinator.model,
        "identity": dataclasses.asdict(coordinator.identity),
        "status": dataclasses.asdict(coordinator.data),
    }
