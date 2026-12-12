"""Data update coordinator for the Thessla Green Modbus integration."""

import datetime as dt
import logging
from typing import override

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    CLIENTS,
    AirPackStatus,
    Identity,
    Model,
    ParticleStatus,
    ThesslaGreenError,
)
from .const import CONF_DEVICE_ID, CONF_MODEL, DEFAULT_INTERVAL, DEFAULT_TIMEOUT, DOMAIN

_LOGGER = logging.getLogger(__name__)

type ThesslaGreenConfigEntry = ConfigEntry[ThesslaGreenCoordinator]


class ThesslaGreenCoordinator(DataUpdateCoordinator[AirPackStatus | ParticleStatus]):
    """Poll one AirPack4 or Particle+ unit."""

    config_entry: ThesslaGreenConfigEntry
    identity: Identity

    def __init__(self, hass: HomeAssistant, entry: ThesslaGreenConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=dt.timedelta(seconds=DEFAULT_INTERVAL),
        )
        self.host: str = entry.data[CONF_HOST]
        self.model = Model(entry.data[CONF_MODEL])
        self.api = CLIENTS[self.model](
            self.host,
            entry.data[CONF_PORT],
            entry.data[CONF_DEVICE_ID],
            DEFAULT_TIMEOUT,
        )

    def _update_failed(self, err: ThesslaGreenError) -> UpdateFailed:
        return UpdateFailed(
            translation_domain=DOMAIN,
            translation_key="update_failed",
            translation_placeholders={"host": self.host, "error": str(err)},
        )

    @override
    async def _async_setup(self) -> None:
        try:
            self.identity = await self.api.async_get_identity()
        except ThesslaGreenError as err:
            raise self._update_failed(err) from err

    @override
    async def _async_update_data(self) -> AirPackStatus | ParticleStatus:
        try:
            return await self.api.async_get_status()
        except ThesslaGreenError as err:
            raise self._update_failed(err) from err

    @override
    async def async_shutdown(self) -> None:
        """Close the Modbus connection."""
        await super().async_shutdown()
        await self.api.close()
