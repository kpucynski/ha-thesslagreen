"""Config flow for the Thessla Green Modbus integration."""

import logging
from typing import Any, override

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)
import probatio

from .api import CLIENTS, DEFAULT_DEVICE_IDS, MODEL_NAMES, Model, ThesslaGreenError
from .const import CONF_DEVICE_ID, CONF_MODEL, DEFAULT_PORT, DEFAULT_TIMEOUT, DOMAIN

_LOGGER = logging.getLogger(__name__)


def _schema(model: Model) -> probatio.Schema:
    return probatio.Schema(
        {
            probatio.Required(CONF_HOST): str,
            probatio.Optional(CONF_PORT, default=DEFAULT_PORT): probatio.Port(),
            probatio.Optional(
                CONF_DEVICE_ID, default=DEFAULT_DEVICE_IDS[model]
            ): probatio.All(
                NumberSelector(
                    NumberSelectorConfig(
                        min=1, max=247, step=1, mode=NumberSelectorMode.BOX
                    )
                ),
                probatio.Coerce(int),
            ),
        }
    )


class ThesslaGreenConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for a Thessla Green unit."""

    VERSION = 1

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return self.async_show_menu(step_id="user", menu_options=list(Model))

    async def async_step_airpack4(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure an AirPack4 recuperator."""
        return await self._async_step_unit(Model.AIRPACK4, user_input)

    async def async_step_particle(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure a Particle+ purifier."""
        return await self._async_step_unit(Model.PARTICLE, user_input)

    async def _async_step_unit(
        self, model: Model, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            api = CLIENTS[model](
                user_input[CONF_HOST],
                user_input[CONF_PORT],
                user_input[CONF_DEVICE_ID],
                DEFAULT_TIMEOUT,
            )
            try:
                identity = await api.async_get_identity()
            except ThesslaGreenError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected exception")
                errors["base"] = "unknown"
            finally:
                await api.close()

            if not errors:
                await self.async_set_unique_id(
                    f"{model}_{identity.serial_number.replace(' ', '')}"
                )
                self._abort_if_unique_id_configured(updates=user_input)
                return self.async_create_entry(
                    title=f"{MODEL_NAMES[model]} {user_input[CONF_HOST]}",
                    data={**user_input, CONF_MODEL: model},
                )

        return self.async_show_form(
            step_id=model,
            data_schema=self.add_suggested_values_to_schema(_schema(model), user_input),
            errors=errors,
        )
