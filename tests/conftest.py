"""Fixtures for the Thessla Green Modbus tests."""

from collections.abc import Generator
import datetime as dt
from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.const import CONF_HOST, CONF_PORT
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.thesslagreen.api import (
    AirPackAntifreeze,
    AirPackBypass,
    AirPackComfort,
    AirPackFilterType,
    AirPackGwc,
    AirPackMode,
    AirPackSeason,
    AirPackSpecialMode,
    AirPackStatus,
    Identity,
    Model,
    ParticleMode,
    ParticleRegulation,
    ParticleStatus,
    PmKind,
)
from custom_components.thesslagreen.const import CONF_DEVICE_ID, CONF_MODEL, DOMAIN


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Enable loading custom integrations in all tests."""


def make_airpack_status() -> AirPackStatus:
    """Return an AirPack4 in manual mode, winter, with a pending filter warning."""
    return AirPackStatus(
        outside_temperature=2.8,
        supply_temperature=14.1,
        exhaust_temperature=18.3,
        fpx_temperature=3.2,
        duct_supply_temperature=0.0,
        gwc_temperature=0.0,
        ambient_temperature=13.2,
        constant_flow_active=True,
        supply_percentage=48,
        exhaust_percentage=48,
        supply_flowrate=153,
        exhaust_flowrate=153,
        supply_air_flow=160,
        exhaust_air_flow=None,
        mode=AirPackMode.MANUAL,
        season=AirPackSeason.WINTER,
        airflow_rate_manual=39,
        airflow_rate_temporary=10,
        special_mode=AirPackSpecialMode.NONE,
        bypass=AirPackBypass.INACTIVE,
        antifreeze_stage=AirPackAntifreeze.FPX1,
        is_on=True,
        stop_code=0,
        supply_filter_wear=68,
        exhaust_filter_wear=76,
        supply_filter_date=dt.date(2027, 7, 24),
        exhaust_filter_date=dt.date(2027, 7, 24),
        bypass_damper=False,
        info_output=True,
        fans_powered=True,
        heating_cable=False,
        work_permit=False,
        gwc_relay=False,
        hood_output=False,
        min_percentage=10,
        max_percentage=100,
        water_removal_active=False,
        antifreeze_active=True,
        gwc_mode=AirPackGwc.INACTIVE,
        gwc_regeneration=False,
        comfort=AirPackComfort.INACTIVE,
        comfort_temperature=18.0,
        post_heater=False,
        filter_type=AirPackFilterType.CLEANPAD_PURE,
        dac_supply=5.16,
        dac_exhaust=5.89,
        dac_heater=0.0,
        dac_cooler=0.0,
        has_warning=True,
        has_error=False,
        warnings=["F146"],
        errors=[],
    )


def make_particle_status() -> ParticleStatus:
    """Return a Particle+ in automatic mode measuring PM2.5."""
    return ParticleStatus(
        is_on=True,
        mode=ParticleMode.AUTO,
        prefilter_pressure_drop=5,
        hepa_pressure_drop=13,
        filtration_blocked=False,
        pm_kind=PmKind.PM25,
        pm_outdoor=6,
        pm_indoor=7,
        regulation=ParticleRegulation.ABSOLUTE,
        pm_setpoint=5,
        fan_auto=1,
        fan_manual=100,
        prefilter_wear=69,
        hepa_wear=69,
        message=None,
        message_code=0,
        has_warning=False,
        has_error=False,
        enable_signal=True,
        alarms=[],
    )


AIRPACK_IDENTITY = Identity(serial_number="420d 411c 0000", firmware="4.85.16")
PARTICLE_IDENTITY = Identity(serial_number="dc34 411c 0000", firmware="3.4.4")


def _client(identity: Identity, status: AirPackStatus | ParticleStatus) -> MagicMock:
    client = MagicMock()
    client.async_get_identity = AsyncMock(return_value=identity)
    client.async_get_status = AsyncMock(return_value=status)
    client.close = AsyncMock()
    return client


@pytest.fixture
def mock_airpack() -> MagicMock:
    """Return a mocked AirPack4 client."""
    return _client(AIRPACK_IDENTITY, make_airpack_status())


@pytest.fixture
def mock_particle() -> MagicMock:
    """Return a mocked Particle+ client."""
    return _client(PARTICLE_IDENTITY, make_particle_status())


@pytest.fixture
def mock_clients(
    mock_airpack: MagicMock, mock_particle: MagicMock
) -> Generator[dict[Model, MagicMock]]:
    """Replace both client classes used by the coordinator and the config flow."""
    classes = {
        Model.AIRPACK4: MagicMock(return_value=mock_airpack),
        Model.PARTICLE: MagicMock(return_value=mock_particle),
    }
    with patch.dict("custom_components.thesslagreen.api.CLIENTS", classes):
        yield classes


@pytest.fixture
def airpack_entry() -> MockConfigEntry:
    """Return a config entry for the AirPack4."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="AirPack4 10.0.1.42",
        unique_id="airpack4_420d411c0000",
        data={
            CONF_HOST: "10.0.1.42",
            CONF_PORT: 502,
            CONF_DEVICE_ID: 10,
            CONF_MODEL: Model.AIRPACK4,
        },
    )


@pytest.fixture
def particle_entry() -> MockConfigEntry:
    """Return a config entry for the Particle+."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Particle+ 10.0.1.42",
        unique_id="particle_dc34411c0000",
        data={
            CONF_HOST: "10.0.1.42",
            CONF_PORT: 502,
            CONF_DEVICE_ID: 30,
            CONF_MODEL: Model.PARTICLE,
        },
    )
