"""Tests for the Thessla Green sensor and binary sensor platforms."""

from datetime import timedelta
from unittest.mock import MagicMock

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.thesslagreen.api import (
    AirPackBypass,
    PmKind,
    ThesslaGreenError,
)
from custom_components.thesslagreen.const import DOMAIN


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


@pytest.fixture
async def setup_airpack(
    hass: HomeAssistant, mock_clients: dict, airpack_entry: MockConfigEntry
) -> None:
    """Set up the AirPack4 entry."""
    await _setup(hass, airpack_entry)


@pytest.fixture
async def setup_particle(
    hass: HomeAssistant, mock_clients: dict, particle_entry: MockConfigEntry
) -> None:
    """Set up the Particle+ entry."""
    await _setup(hass, particle_entry)


@pytest.mark.usefixtures("setup_airpack")
@pytest.mark.parametrize(
    ("entity_id", "state"),
    [
        ("sensor.airpack4_outside_temperature", "2.8"),
        ("sensor.airpack4_supply_temperature", "14.1"),
        ("sensor.airpack4_extract_temperature", "18.3"),
        ("sensor.airpack4_temperature_after_pre_heater", "3.2"),
        ("sensor.airpack4_unit_room_temperature", "13.2"),
        ("sensor.airpack4_heat_recovery_efficiency", "72.2"),
        ("sensor.airpack4_supply_airflow", "160"),
        ("sensor.airpack4_exhaust_airflow", STATE_UNKNOWN),
        ("sensor.airpack4_supply_intensity", "48"),
        ("sensor.airpack4_manual_mode_intensity", "39"),
        ("sensor.airpack4_mode", "manual"),
        ("sensor.airpack4_season", "winter"),
        ("sensor.airpack4_special_function", "none"),
        ("sensor.airpack4_bypass", "inactive"),
        ("sensor.airpack4_anti_freeze_stage", "fpx1"),
        ("sensor.airpack4_supply_filter_wear", "68"),
        ("sensor.airpack4_supply_filter_replacement_date", "2027-07-24"),
        ("binary_sensor.airpack4_power", STATE_ON),
        ("binary_sensor.airpack4_warning", STATE_ON),
        ("binary_sensor.airpack4_error", STATE_OFF),
        ("binary_sensor.airpack4_bypass_damper", STATE_OFF),
        ("binary_sensor.airpack4_fans", STATE_ON),
    ],
)
async def test_airpack_states(hass: HomeAssistant, entity_id: str, state: str) -> None:
    """Test AirPack4 entity states."""
    assert (entity := hass.states.get(entity_id))
    assert entity.state == state


@pytest.mark.usefixtures("setup_airpack")
async def test_airpack_alarm_attributes(hass: HomeAssistant) -> None:
    """Test that active alarm codes are exposed."""
    assert hass.states.get("binary_sensor.airpack4_warning").attributes["codes"] == [
        "F146"
    ]
    error = hass.states.get("binary_sensor.airpack4_error")
    assert error.attributes["codes"] == []
    assert error.attributes["stop_code"] is None


@pytest.mark.usefixtures("setup_airpack")
async def test_airpack_device(
    hass: HomeAssistant,
    device_registry: dr.DeviceRegistry,
    airpack_entry: MockConfigEntry,
) -> None:
    """Test the device entry of the AirPack4."""
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, "airpack4_420d411c0000"), airpack_entry.entry_id
    )
    assert device.manufacturer == "Thessla Green"
    assert device.model == "AirPack4"
    assert device.serial_number == "420d 411c 0000"
    assert device.sw_version == "4.85.16"


@pytest.mark.usefixtures("setup_airpack")
async def test_airpack_disabled_by_default(
    hass: HomeAssistant, entity_registry: er.EntityRegistry
) -> None:
    """Test that sensors for optional hardware are registered but disabled."""
    for entity_id in (
        "sensor.airpack4_temperature_after_duct_heater",
        "sensor.airpack4_ground_heat_exchanger_temperature",
        "sensor.airpack4_supply_airflow_constant_flow",
        "binary_sensor.airpack4_heating_cable",
    ):
        assert (entry := entity_registry.async_get(entity_id))
        assert entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION
        assert hass.states.get(entity_id) is None


@pytest.mark.usefixtures("setup_particle")
@pytest.mark.parametrize(
    ("entity_id", "state"),
    [
        ("sensor.particle_outdoor_pm2_5", "6"),
        ("sensor.particle_indoor_pm2_5", "7"),
        ("sensor.particle_pm2_5_set_point", "5"),
        ("sensor.particle_fan", "1"),
        ("sensor.particle_mode", "auto"),
        ("sensor.particle_pre_filter_pressure_drop", "5"),
        ("sensor.particle_hepa_filter_pressure_drop", "13"),
        ("sensor.particle_hepa_filter_wear", "69"),
        ("sensor.particle_filter_message", STATE_UNKNOWN),
        ("binary_sensor.particle_power", STATE_ON),
        ("binary_sensor.particle_warning", STATE_OFF),
        ("binary_sensor.particle_error", STATE_OFF),
        ("binary_sensor.particle_filtration_paused", STATE_OFF),
        ("binary_sensor.particle_external_enable_signal", STATE_ON),
    ],
)
async def test_particle_states(hass: HomeAssistant, entity_id: str, state: str) -> None:
    """Test Particle+ entity states."""
    assert (entity := hass.states.get(entity_id))
    assert entity.state == state


@pytest.mark.usefixtures("setup_particle")
async def test_particle_only_measured_fraction(hass: HomeAssistant) -> None:
    """Test that PM10 entities are not created while the unit measures PM2.5."""
    assert hass.states.get("sensor.particle_outdoor_pm10") is None


async def test_particle_fraction_changed(
    hass: HomeAssistant,
    mock_clients: dict,
    mock_particle: MagicMock,
    particle_entry: MockConfigEntry,
) -> None:
    """Test that PM2.5 entities become unavailable when the unit switches to PM10."""
    await _setup(hass, particle_entry)
    mock_particle.async_get_status.return_value.pm_kind = PmKind.PM10
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert hass.states.get("sensor.particle_outdoor_pm2_5").state == STATE_UNAVAILABLE


async def test_efficiency_during_bypass(
    hass: HomeAssistant,
    mock_clients: dict,
    mock_airpack: MagicMock,
    airpack_entry: MockConfigEntry,
) -> None:
    """Test that efficiency is unknown while the bypass is open."""
    mock_airpack.async_get_status.return_value.bypass = AirPackBypass.FREE_COOLING
    await _setup(hass, airpack_entry)
    assert (
        hass.states.get("sensor.airpack4_heat_recovery_efficiency").state
        == STATE_UNKNOWN
    )


async def test_setup_retry(
    hass: HomeAssistant,
    mock_clients: dict,
    mock_airpack: MagicMock,
    airpack_entry: MockConfigEntry,
) -> None:
    """Test that setup is retried while the unit does not answer."""
    mock_airpack.async_get_identity.side_effect = ThesslaGreenError("timeout")
    await _setup(hass, airpack_entry)
    assert airpack_entry.state is ConfigEntryState.SETUP_RETRY


async def test_update_failed_and_unload(
    hass: HomeAssistant,
    mock_clients: dict,
    mock_airpack: MagicMock,
    airpack_entry: MockConfigEntry,
) -> None:
    """Test entities go unavailable on a failed poll and the connection closes on unload."""
    await _setup(hass, airpack_entry)
    mock_airpack.async_get_status.side_effect = ThesslaGreenError("timeout")
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert (
        hass.states.get("sensor.airpack4_outside_temperature").state
        == STATE_UNAVAILABLE
    )

    await hass.config_entries.async_unload(airpack_entry.entry_id)
    assert airpack_entry.state is ConfigEntryState.NOT_LOADED
    mock_airpack.close.assert_awaited()
