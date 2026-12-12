"""Tests for the Thessla Green config flow."""

from unittest.mock import MagicMock

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.thesslagreen.api import Model, ThesslaGreenError
from custom_components.thesslagreen.const import CONF_DEVICE_ID, CONF_MODEL, DOMAIN


async def _start(hass: HomeAssistant, model: Model) -> dict:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.MENU
    assert result["menu_options"] == ["airpack4", "particle"]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": model}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == model
    return result


@pytest.mark.usefixtures("mock_clients")
@pytest.mark.parametrize(
    ("model", "device_id", "title", "unique_id"),
    [
        (Model.AIRPACK4, 10, "AirPack4 10.0.1.42", "airpack4_420d411c0000"),
        (Model.PARTICLE, 30, "Particle+ 10.0.1.42", "particle_dc34411c0000"),
    ],
)
async def test_user_flow(
    hass: HomeAssistant, model: Model, device_id: int, title: str, unique_id: str
) -> None:
    """Test adding each model with its default Modbus address."""
    result = await _start(hass, model)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "10.0.1.42"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == title
    assert result["data"] == {
        CONF_HOST: "10.0.1.42",
        CONF_PORT: 502,
        CONF_DEVICE_ID: device_id,
        CONF_MODEL: model,
    }
    assert result["result"].unique_id == unique_id


async def test_device_id_from_number_box(
    hass: HomeAssistant, mock_clients: dict[Model, MagicMock]
) -> None:
    """Test that the number box value is stored as an integer device ID."""
    result = await _start(hass, Model.PARTICLE)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "10.0.1.42", CONF_DEVICE_ID: 31.0}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_DEVICE_ID] == 31
    mock_clients[Model.PARTICLE].assert_called_with("10.0.1.42", 502, 31, 5)


@pytest.mark.parametrize(
    ("side_effect", "error"),
    [
        (ThesslaGreenError("timeout"), "cannot_connect"),
        (RuntimeError("boom"), "unknown"),
    ],
)
@pytest.mark.usefixtures("mock_clients")
async def test_user_flow_errors(
    hass: HomeAssistant,
    mock_airpack: MagicMock,
    side_effect: Exception,
    error: str,
) -> None:
    """Test errors shown by the flow, and recovery afterwards."""
    identity = mock_airpack.async_get_identity.return_value
    mock_airpack.async_get_identity.side_effect = side_effect
    result = await _start(hass, Model.AIRPACK4)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "10.0.1.42"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}
    mock_airpack.close.assert_awaited()

    mock_airpack.async_get_identity.side_effect = None
    mock_airpack.async_get_identity.return_value = identity
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "10.0.1.42"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.usefixtures("mock_clients")
async def test_already_configured(
    hass: HomeAssistant, airpack_entry: MockConfigEntry
) -> None:
    """Test that the same unit cannot be added twice; a new address is stored."""
    airpack_entry.add_to_hass(hass)
    result = await _start(hass, Model.AIRPACK4)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "10.0.1.43"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert airpack_entry.data[CONF_HOST] == "10.0.1.43"
