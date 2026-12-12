"""Tests for the Thessla Green Modbus client."""

import datetime as dt
from unittest.mock import MagicMock

from pymodbus.exceptions import ModbusException
import pytest

from custom_components.thesslagreen.api import (
    AirPack,
    AirPackBypass,
    AirPackComfort,
    AirPackFilterType,
    AirPackGwc,
    AirPackMode,
    AirPackSpecialMode,
    Particle,
    ParticleMode,
    PmKind,
    ThesslaGreenError,
    _runs,
    decode_filter_date,
    decode_temperature,
)

# Raw registers read from an AirPack4 (unit 10) and a Particle+ (unit 30) on 2026-12-09.
AIRPACK_INPUT = {
    0: 4, 1: 85, 2: 2, 3: 1, 4: 16,
    16: 28, 17: 141, 18: 183, 19: 32, 20: 0, 21: 0, 22: 132,
    24: 0x42, 25: 0x0D, 26: 0x41, 27: 0x1C, 28: 0, 29: 0,
    271: 1, 272: 48, 273: 48, 274: 153, 275: 153, 276: 10, 277: 100, 298: 0,
}  # fmt: skip
# 1280-1283, 4192, 4263, 4271, 4305, 4704, 8190 and 8191 as read on 2026-12-12; 8442 (E250) set.
AIRPACK_HOLDING = {
    256: 160, 257: 0xFFFF, 1280: 2111, 1281: 2414, 1282: 0, 1283: 0, 4192: 1, 4198: 1,
    4208: 1, 4209: 1, 4210: 39, 4211: 10, 4224: 0, 4263: 0, 4271: 0, 4305: 0, 4330: 0,
    4384: 0, 4387: 1, 4482: 68, 4483: 76, 4660: 0x36F8, 4662: 0x36F8, 4704: 0,
    8190: 36, 8191: 4, 8192: 1, 8193: 1, 8338: 1, 8205: 1, 8442: 1,
}  # fmt: skip
AIRPACK_COILS = {9: 0, 10: 1, 11: 1, 12: 0, 13: 0, 14: 0, 15: 0}
PARTICLE_HOLDING = {
    16: 1, 17: 1, 33: 5, 36: 0xFFF6, 41: 0, 48: 1, 50: 6, 51: 7, 52: 50, 53: 0,
    54: 5, 55: 40, 56: 5, 57: 25, 64: 1, 65: 100, 96: 0x0201, 97: 0xDEAD, 98: 0x0004,
    4114: 69, 4115: 69, 4398: 0x33, 8192: 1, 8193: 1, 12352: 1,
    8128: 0xDC34, 8129: 0x411C, 8130: 0, 8131: 0x0304, 8132: 4,
}  # fmt: skip


def _response(**kwargs) -> MagicMock:
    response = MagicMock(**kwargs)
    response.isError.return_value = False
    return response


def _fake_modbus(
    input_registers: dict[int, int],
    holding_registers: dict[int, int],
    coils: dict[int, int],
) -> MagicMock:
    modbus = MagicMock(connected=True)
    modbus.requests = []

    def reader(function: str, registers: dict[int, int]):
        async def read(address, *, count, device_id):
            assert count <= 16
            assert not address < 8192 < address + count
            modbus.requests.append((function, address, count))
            return _response(
                registers=[registers.get(a, 0) for a in range(address, address + count)]
            )

        return read

    async def read_coils(address, *, count, device_id):
        modbus.requests.append(("coil", address, count))
        return _response(
            bits=[bool(coils[a]) for a in range(address, address + count)] + [False]
        )

    modbus.read_input_registers = reader("input", input_registers)
    modbus.read_holding_registers = reader("holding", holding_registers)
    modbus.read_coils = read_coils
    return modbus


@pytest.fixture
async def airpack() -> AirPack:
    """Return an AirPack4 client backed by a fake Modbus connection."""
    api = AirPack("10.0.1.42", device_id=10)
    api._client = _fake_modbus(AIRPACK_INPUT, AIRPACK_HOLDING, AIRPACK_COILS)
    return api


@pytest.fixture
async def particle() -> Particle:
    """Return a Particle+ client backed by a fake Modbus connection."""
    api = Particle("10.0.1.42", device_id=30)
    api._client = _fake_modbus({}, PARTICLE_HOLDING, {})
    return api


def test_decode_temperature() -> None:
    """Test signed x0.1 temperatures and the no-sensor value."""
    assert decode_temperature(28) == 2.8
    assert decode_temperature(0xFFF6) == -1.0
    assert decode_temperature(0x8000) is None


def test_decode_filter_date() -> None:
    """Test the packed filter date."""
    assert decode_filter_date(0x2D62) == dt.date(2022, 11, 2)
    assert decode_filter_date(0x36F8) == dt.date(2027, 7, 24)
    assert decode_filter_date(0) is None


def test_runs() -> None:
    """Test grouping addresses into reads of at most 16 registers."""
    assert _runs([5, 1, 2, 3, 7]) == [(1, 3), (5, 1), (7, 1)]
    assert _runs(range(20)) == [(0, 16), (16, 4)]
    assert _runs([8190, 8191, 8192, 8193]) == [(8190, 2), (8192, 2)]


async def test_airpack_identity(airpack: AirPack) -> None:
    """Test serial number and firmware of the AirPack4."""
    identity = await airpack.async_get_identity()
    assert identity.serial_number == "420d 411c 0000"
    assert identity.firmware == "4.85.16"


async def test_airpack_status(airpack: AirPack) -> None:
    """Test decoding of the AirPack4 registers."""
    status = await airpack.async_get_status()
    assert status.outside_temperature == 2.8
    assert status.supply_temperature == 14.1
    assert status.exhaust_temperature == 18.3
    assert status.ambient_temperature == 13.2
    assert status.supply_air_flow == 160
    assert status.exhaust_air_flow is None
    assert status.mode is AirPackMode.MANUAL
    assert status.special_mode is AirPackSpecialMode.NONE
    assert status.bypass is AirPackBypass.INACTIVE
    assert status.is_on
    assert status.supply_filter_date == dt.date(2027, 7, 24)
    assert status.fans_powered and not status.bypass_damper
    assert status.warnings == ["F146", "E250"]
    assert status.errors == ["S13"]
    assert status.heat_recovery_efficiency == 72.2
    assert status.heat_recovery_power == 0.584
    assert (status.min_percentage, status.max_percentage) == (10, 100)
    assert status.antifreeze_active and not status.post_heater
    assert not status.water_removal_active and not status.gwc_regeneration
    assert status.gwc_mode is AirPackGwc.INACTIVE
    assert status.comfort is AirPackComfort.INACTIVE
    assert status.comfort_temperature == 18.0
    assert status.filter_type is AirPackFilterType.CLEANPAD_PURE
    assert (status.dac_supply, status.dac_exhaust) == (5.16, 5.89)
    assert status.dac_heater == 0.0


async def test_airpack_alarm_registers_only_with_flags(airpack: AirPack) -> None:
    """Test that alarm code registers are read only while a summary flag is set."""
    await airpack.async_get_status()
    with_flags = len(airpack._client.requests)
    airpack._client.requests.clear()
    AIRPACK_HOLDING_NO_ALARM = {**AIRPACK_HOLDING, 8192: 0, 8193: 0}
    airpack._client = _fake_modbus(
        AIRPACK_INPUT, AIRPACK_HOLDING_NO_ALARM, AIRPACK_COILS
    )
    status = await airpack.async_get_status()
    assert status.warnings == [] and status.errors == []
    assert len(airpack._client.requests) == 22
    assert with_flags == 22 + 13


async def test_heat_recovery_bypass(airpack: AirPack) -> None:
    """Test that efficiency and power are not reported while the bypass is active."""
    airpack._client = _fake_modbus(
        AIRPACK_INPUT, {**AIRPACK_HOLDING, 4330: 2}, AIRPACK_COILS
    )
    status = await airpack.async_get_status()
    assert status.heat_recovery_efficiency is None
    assert status.heat_recovery_power is None


async def test_heat_recovery_power_without_cf(airpack: AirPack) -> None:
    """Test that power falls back to the Constant Flow airflow and needs a flow."""
    airpack._client = _fake_modbus(
        AIRPACK_INPUT, {**AIRPACK_HOLDING, 256: 0xFFFF}, AIRPACK_COILS
    )
    status = await airpack.async_get_status()
    assert status.heat_recovery_power == round(0.000335 * 153 * (14.1 - 3.2), 3)
    airpack._client = _fake_modbus(
        {**AIRPACK_INPUT, 274: 0}, {**AIRPACK_HOLDING, 256: 0xFFFF}, AIRPACK_COILS
    )
    status = await airpack.async_get_status()
    assert status.heat_recovery_power is None


async def test_particle_identity(particle: Particle) -> None:
    """Test serial number and firmware of the Particle+."""
    identity = await particle.async_get_identity()
    assert identity.serial_number == "dc34 411c 0000"
    assert identity.firmware == "3.4.4"


async def test_particle_status(particle: Particle) -> None:
    """Test decoding of the Particle+ registers."""
    status = await particle.async_get_status()
    assert status.is_on
    assert status.mode is ParticleMode.AUTO
    assert status.pm_kind is PmKind.PM25
    assert status.pm_outdoor == 6
    assert status.pm_indoor == 7
    assert status.hepa_pressure_drop == -10
    assert status.fan == 1
    assert status.message == "replace_prefilter"
    assert status.alarms == ["S2", "E32", "S133"]
    assert status.warnings == ["E32"]
    assert status.errors == ["S2", "S133"]
    assert len(particle._client.requests) == 12


async def test_read_error(particle: Particle) -> None:
    """Test that Modbus errors are wrapped."""

    async def fail(*args, **kwargs):
        raise ModbusException("timeout")

    particle._client.read_holding_registers = fail
    with pytest.raises(ThesslaGreenError):
        await particle.async_get_status()


async def test_error_response(particle: Particle) -> None:
    """Test that exception responses are wrapped."""
    response = MagicMock()
    response.isError.return_value = True

    async def error(*args, **kwargs):
        return response

    particle._client.read_holding_registers = error
    with pytest.raises(ThesslaGreenError):
        await particle.async_get_identity()


async def test_connect_failure() -> None:
    """Test that a failed connection is reported."""
    api = Particle("10.0.1.42")
    api._client = MagicMock(connected=False)

    async def connect():
        return False

    api._client.connect = connect
    with pytest.raises(ThesslaGreenError):
        await api.async_get_status()
