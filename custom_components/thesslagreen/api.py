"""Async read-only Modbus TCP client for Thessla Green AirPack4 and Particle+ units."""

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass, field
import datetime as dt
from enum import IntEnum, StrEnum
import logging

from pymodbus.client import AsyncModbusTcpClient
from pymodbus.exceptions import ModbusException

_LOGGER = logging.getLogger(__name__)

# Both units accept at most 16 registers per request.
MAX_REGISTERS_PER_READ = 16
# The AirPack4 answers "illegal address" to a read that crosses 8191/8192 (firmware 4.85.16).
BLOCK_STARTS = frozenset({8192})

NO_SENSOR = 0x8000
NO_AIRFLOW = 0xFFFF
# Air at about 20 °C: 1.2 kg/m³ x 1.005 kJ/(kg·K) / 3600 s/h, in kW per (m³/h · K).
AIR_HEAT_CAPACITY = 0.000335
# DAC outputs 0-4095 drive the fans and the heater and cooler valves at 0-10 V.
DAC_VOLTS_PER_STEP = 10 / 4095

# Air at about 20 °C: 1.2 kg/m³ x 1.005 kJ/(kg·K) / 3600 s/h, in kW per (m³/h · K).
AIR_HEAT_CAPACITY = 0.000335
# DAC outputs: 0-4095 = 0-10 V.
DAC_VOLTS_PER_STEP = 10 / 4095


class Model(StrEnum):
    """Supported unit models."""

    AIRPACK4 = "airpack4"
    PARTICLE = "particle"


MODEL_NAMES: dict[Model, str] = {
    Model.AIRPACK4: "AirPack4",
    Model.PARTICLE: "Particle+",
}

DEFAULT_DEVICE_IDS: dict[Model, int] = {
    Model.AIRPACK4: 10,
    Model.PARTICLE: 30,
}


class AirPackMode(IntEnum):
    """AirPack4 operating mode (holding 4208)."""

    AUTO = 0
    MANUAL = 1
    TEMPORARY = 2


class AirPackSeason(IntEnum):
    """Schedule used by the automatic mode (holding 4209)."""

    SUMMER = 0
    WINTER = 1


class AirPackSpecialMode(IntEnum):
    """AirPack4 special function (holding 4224)."""

    NONE = 0
    HOOD = 1
    FIREPLACE = 2
    AIRING_DOORBELL_SWITCH = 3
    AIRING_ON_OFF_SWITCH = 4
    HYGROSTAT = 5
    AIR_QUALITY = 6
    AIRING_MANUAL = 7
    AIRING_AUTO_SCHEDULE = 8
    AIRING_MANUAL_SCHEDULE = 9
    OPEN_WINDOWS = 10
    EMPTY_HOUSE = 11


class AirPackBypass(IntEnum):
    """Bypass status (holding 4330)."""

    INACTIVE = 0
    FREE_HEATING = 1
    FREE_COOLING = 2


class AirPackAntifreeze(IntEnum):
    """FPX anti-freeze stage (holding 4198)."""

    OFF = 0
    FPX1 = 1
    FPX2 = 2


class AirPackComfort(IntEnum):
    """COMFORT mode status (holding 4305)."""

    INACTIVE = 0
    HEATING = 1
    COOLING = 2


class AirPackGwc(IntEnum):
    """Ground heat exchanger status (holding 4263)."""

    INACTIVE = 0
    WINTER = 1
    SUMMER = 2


class AirPackFilterType(IntEnum):
    """Filter type (holding 8191, read)."""

    PRESSURE_SWITCH = 1
    FLAT = 2
    CLEANPAD = 3
    CLEANPAD_PURE = 4


class ParticleMode(IntEnum):
    """Particle+ operating mode (holding 17)."""

    MANUAL = 0
    AUTO = 1


class PmKind(IntEnum):
    """Dust fraction measured by the Particle+ sensors (holding 48)."""

    PM10 = 0
    PM25 = 1


class ParticleRegulation(IntEnum):
    """How the Particle+ automatic set point is given (holding 53)."""

    ABSOLUTE = 0
    RELATIVE = 1


# AirPack4 alarm registers: address = 8192 + number, one register per alarm (0/1).
# E196, E197 and E198 share address 8390 in the manual, so that register is reported as one code.
# E250 and E252 are not in the 08.2022 table; other AirPack integrations read them and firmware
# 4.85.16 answers both.
AIRPACK_ERROR_CODES: dict[int, str] = {
    8192 + n: f"S{n}"
    for n in (2, 6, 7, 8, 9, 10, 13, 14, 15, 16, 17, 19, 20, 22, 23, 24, 25, 26)
    + (28, 29, 30, 31, 32)
}
AIRPACK_WARNING_CODES: dict[int, str] = {
    **{8192 + n: f"E{n}" for n in (99, 100, 101, 102, 103, 104, 105, 106, 108)},
    **{8192 + n: f"E{n}" for n in (138, 139, 140, 141)},
    **{8192 + n: f"F{n}" for n in (142, 143, 146, 147)},
    **{8192 + n: f"E{n}" for n in (144, 145, 148, 149, 150, 151, 152, 156, 157)},
    8390: "E196-E198",
    **{8192 + n: f"E{n}" for n in (200, 201, 202, 203, 249, 250, 251, 252)},
}

# Particle+ alarm bitmaps: holding 96 (bits 0-15) and 98 (bits 0-2).
PARTICLE_ALARM_BITS: tuple[str, ...] = (
    "S2",
    "E8",
    "E4",
    "S255",
    "E64",
    "E16",
    "E17",
    "E18",
    "S116",
    "E32",
    "E33",
    "E34",
    "S132",
    "E127",
    "E128",
    "E256",
)
PARTICLE_ALARM_BITS_1: tuple[str, ...] = ("S1", "S117", "S133")

PARTICLE_MESSAGES: dict[int, str] = {
    0x30: "new_prefilter",
    0x31: "new_hepa",
    0x32: "prefilter_replacement_soon",
    0x33: "replace_prefilter",
    0x34: "hepa_replacement_soon",
    0x35: "replace_hepa",
    0x36: "prefilter_resistance_high",
    0x38: "prefilter_missing",
    0x39: "hepa_resistance_high",
    0x3B: "hepa_missing",
    0x3C: "prefilter_30_days",
    0x3D: "prefilter_service_time_elapsed",
    0x3E: "hepa_30_days",
    0x3F: "hepa_service_time_elapsed",
    0x40: "replace_prefilter",
    0x41: "replace_hepa",
    0x42: "filter_calibration",
    0x43: "filter_check",
    0x44: "filter_calibration_check_alarms",
    0x45: "filter_check_check_alarms",
    0x46: "filter_calibration_airflow_error",
    0x47: "filter_check_airflow_error",
    0x48: "filter_check_finished",
    0x49: "filter_calibration_finished",
    0x4A: "filter_check_cannot_start",
    0x4C: "fan_error",
    0x4D: "prefilter_under_30_days",
    0x4E: "hepa_under_30_days",
    0x4F: "filters_30_days",
    0x50: "filters_service_time_elapsed",
    0x51: "replace_filters",
    0x52: "filters_under_30_days",
    0x53: "insert_correct_prefilter",
    0x54: "insert_correct_hepa",
}


class ThesslaGreenError(Exception):
    """Raised when the unit cannot be reached or rejects a request."""


def decode_temperature(raw: int) -> float | None:
    """Decode a signed x0.1 °C register; 0x8000 means no sensor reading."""
    if raw == NO_SENSOR:
        return None
    return (raw - 0x10000 if raw > 0x7FFF else raw) / 10


def decode_signed(raw: int) -> int:
    """Decode a two's complement 16-bit register."""
    return raw - 0x10000 if raw > 0x7FFF else raw


def decode_airflow(raw: int) -> int | None:
    """Decode an instantaneous airflow register; 65535 means CF off or a sensor fault."""
    return None if raw == NO_AIRFLOW else raw


def decode_filter_date(raw: int) -> dt.date | None:
    """Decode a packed date: day b0-b4, month b5-b8, year - 2000 b9-b15."""
    try:
        return dt.date(2000 + (raw >> 9), raw >> 5 & 0x0F, raw & 0x1F)
    except ValueError:
        return None


def _enum[E: IntEnum](enum: type[E], raw: int) -> E | None:
    try:
        return enum(raw)
    except ValueError:
        return None


def _bit_codes(bitmap: int, codes: tuple[str, ...]) -> list[str]:
    return [code for bit, code in enumerate(codes) if bitmap >> bit & 1]


def _runs(addresses: Iterable[int]) -> list[tuple[int, int]]:
    """Group addresses into contiguous (start, count) reads of at most 16 registers."""
    runs: list[tuple[int, int]] = []
    for address in sorted(addresses):
        if (
            runs
            and address == sum(runs[-1])
            and runs[-1][1] < MAX_REGISTERS_PER_READ
            and address not in BLOCK_STARTS
        ):
            runs[-1] = (runs[-1][0], runs[-1][1] + 1)
        else:
            runs.append((address, 1))
    return runs


@dataclass
class Identity:
    """Serial number and firmware of a unit."""

    serial_number: str
    firmware: str


@dataclass
class AirPackStatus:
    """State of an AirPack4 recuperator."""

    outside_temperature: float | None
    supply_temperature: float | None
    exhaust_temperature: float | None
    fpx_temperature: float | None
    duct_supply_temperature: float | None
    gwc_temperature: float | None
    ambient_temperature: float | None
    constant_flow_active: bool
    supply_percentage: int
    exhaust_percentage: int
    supply_flowrate: int
    exhaust_flowrate: int
    supply_air_flow: int | None
    exhaust_air_flow: int | None
    mode: AirPackMode | None
    season: AirPackSeason | None
    airflow_rate_manual: int
    airflow_rate_temporary: int
    special_mode: AirPackSpecialMode | None
    bypass: AirPackBypass | None
    antifreeze_stage: AirPackAntifreeze | None
    is_on: bool
    stop_code: int
    supply_filter_wear: int
    exhaust_filter_wear: int
    supply_filter_date: dt.date | None
    exhaust_filter_date: dt.date | None
    bypass_damper: bool
    info_output: bool
    fans_powered: bool
    heating_cable: bool
    work_permit: bool
    gwc_relay: bool
    hood_output: bool
    min_percentage: int
    max_percentage: int
    water_removal_active: bool
    antifreeze_active: bool
    gwc_mode: AirPackGwc | None
    gwc_regeneration: bool
    comfort: AirPackComfort | None
    comfort_temperature: float
    post_heater: bool
    filter_type: AirPackFilterType | None
    dac_supply: float
    dac_exhaust: float
    dac_heater: float
    dac_cooler: float
    has_warning: bool
    has_error: bool
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def _exchanger_inlet_temperature(self) -> float | None:
        # The exchanger inlet is the air after the FPX pre-heater when that sensor exists.
        if self.fpx_temperature is not None:
            return self.fpx_temperature
        return self.outside_temperature

    @property
    def _bypass_open(self) -> bool:
        return self.bypass not in (None, AirPackBypass.INACTIVE)

    @property
    def heat_recovery_efficiency(self) -> float | None:
        """Return the supply-side temperature efficiency of the heat exchanger in %."""
        inlet = self._exchanger_inlet_temperature
        supply = self.supply_temperature
        exhaust = self.exhaust_temperature
        if inlet is None or supply is None or exhaust is None:
            return None
        if abs(exhaust - inlet) < 1 or self._bypass_open:
            return None
        return round(
            max(0.0, min(100.0, (supply - inlet) / (exhaust - inlet) * 100)), 1
        )

    @property
    def heat_recovery_power(self) -> float | None:
        """Return the heat moved into the supply air by the exchanger in kW.

        Negative in summer, when the exchanger cools the supply air.
        """
        inlet = self._exchanger_inlet_temperature
        supply = self.supply_temperature
        flow = (
            self.supply_air_flow
            if self.supply_air_flow is not None
            else self.supply_flowrate
        )
        if inlet is None or supply is None or not flow or self._bypass_open:
            return None
        return round(AIR_HEAT_CAPACITY * flow * (supply - inlet), 3)


@dataclass
class ParticleStatus:
    """State of a Particle+ purifier."""

    is_on: bool
    mode: ParticleMode | None
    prefilter_pressure_drop: int
    hepa_pressure_drop: int
    filtration_blocked: bool
    pm_kind: PmKind | None
    pm_outdoor: int
    pm_indoor: int
    regulation: ParticleRegulation | None
    pm_setpoint: int
    fan_auto: int
    fan_manual: int
    prefilter_wear: int
    hepa_wear: int
    message: str | None
    message_code: int
    has_warning: bool
    has_error: bool
    enable_signal: bool
    alarms: list[str] = field(default_factory=list)

    @property
    def fan(self) -> int:
        """Return the fan drive of the active mode in %."""
        return self.fan_manual if self.mode is ParticleMode.MANUAL else self.fan_auto

    @property
    def warnings(self) -> list[str]:
        """Return active warning codes (E)."""
        return [code for code in self.alarms if code.startswith("E")]

    @property
    def errors(self) -> list[str]:
        """Return active error codes (S)."""
        return [code for code in self.alarms if code.startswith("S")]


class ThesslaGreenClient:
    """Read-only client for one unit behind a Modbus TCP gateway."""

    model: Model

    def __init__(
        self, host: str, port: int = 502, device_id: int = 1, timeout: float = 5
    ) -> None:
        """Initialize the client."""
        self.host = host
        self._device_id = device_id
        self._client = AsyncModbusTcpClient(host, port=port, timeout=timeout, retries=1)
        self._lock = asyncio.Lock()

    async def close(self) -> None:
        """Close the connection."""
        self._client.close()

    async def _ensure_connected(self) -> None:
        if not self._client.connected and not await self._client.connect():
            raise ThesslaGreenError(f"Unable to connect to {self.host}")

    async def _read(self, function: str, address: int, count: int) -> list[int]:
        read = {
            "input": self._client.read_input_registers,
            "holding": self._client.read_holding_registers,
        }[function]
        try:
            response = await read(address, count=count, device_id=self._device_id)
        except ModbusException as err:
            raise ThesslaGreenError(
                f"Reading {function} registers at {address} failed"
            ) from err
        if response.isError():
            raise ThesslaGreenError(
                f"Reading {function} registers at {address} failed: {response}"
            )
        return response.registers

    async def _read_coils(self, address: int, count: int) -> list[bool]:
        try:
            response = await self._client.read_coils(
                address, count=count, device_id=self._device_id
            )
        except ModbusException as err:
            raise ThesslaGreenError(f"Reading coils at {address} failed") from err
        if response.isError():
            raise ThesslaGreenError(f"Reading coils at {address} failed: {response}")
        return response.bits[:count]

    async def _read_holding_map(self, addresses: Iterable[int]) -> dict[int, int]:
        values: dict[int, int] = {}
        for start, count in _runs(addresses):
            registers = await self._read("holding", start, count)
            values.update(zip(range(start, start + count), registers, strict=True))
        return values

    async def _get_identity(self) -> Identity:
        raise NotImplementedError

    async def _get_status(self) -> AirPackStatus | ParticleStatus:
        raise NotImplementedError

    async def async_get_identity(self) -> Identity:
        """Return the serial number and firmware of the unit."""
        async with self._lock:
            await self._ensure_connected()
            return await self._get_identity()

    async def async_get_status(self) -> AirPackStatus | ParticleStatus:
        """Return the current state of the unit."""
        async with self._lock:
            await self._ensure_connected()
            return await self._get_status()


class AirPack(ThesslaGreenClient):
    """Client for an AirPack4 recuperator (default unit 10)."""

    model = Model.AIRPACK4

    async def _get_identity(self) -> Identity:
        version = await self._read("input", 0, 5)
        serial = await self._read("input", 24, 6)
        # Each serial register holds one byte; pairs form the "1a2b 3c4d 5e6f" groups.
        groups = (
            f"{serial[i] & 0xFF:02x}{serial[i + 1] & 0xFF:02x}" for i in range(0, 6, 2)
        )
        return Identity(
            serial_number=" ".join(groups),
            firmware=f"{version[0]}.{version[1]}.{version[4]}",
        )

    async def _get_status(self) -> AirPackStatus:
        temperatures = await self._read("input", 16, 7)
        flows = await self._read("input", 271, 7)
        water_removal = await self._read("input", 298, 1)
        coils = await self._read_coils(9, 7)
        holding = await self._read_holding_map(
            (256, 257, 1280, 1281, 1282, 1283, 4192, 4198, 4208, 4209, 4210, 4211)
            + (4224, 4263, 4271, 4305, 4330, 4384, 4387, 4482, 4483, 4660, 4662)
            + (4704, 8190, 8191, 8192, 8193)
        )
        has_warning = bool(holding[8192])
        has_error = bool(holding[8193])
        warnings = (
            await self._active_codes(AIRPACK_WARNING_CODES) if has_warning else []
        )
        errors = await self._active_codes(AIRPACK_ERROR_CODES) if has_error else []
        return AirPackStatus(
            outside_temperature=decode_temperature(temperatures[0]),
            supply_temperature=decode_temperature(temperatures[1]),
            exhaust_temperature=decode_temperature(temperatures[2]),
            fpx_temperature=decode_temperature(temperatures[3]),
            duct_supply_temperature=decode_temperature(temperatures[4]),
            gwc_temperature=decode_temperature(temperatures[5]),
            ambient_temperature=decode_temperature(temperatures[6]),
            constant_flow_active=bool(flows[0]),
            supply_percentage=flows[1],
            exhaust_percentage=flows[2],
            supply_flowrate=flows[3],
            exhaust_flowrate=flows[4],
            supply_air_flow=decode_airflow(holding[256]),
            exhaust_air_flow=decode_airflow(holding[257]),
            mode=_enum(AirPackMode, holding[4208]),
            season=_enum(AirPackSeason, holding[4209]),
            airflow_rate_manual=holding[4210],
            airflow_rate_temporary=holding[4211],
            special_mode=_enum(AirPackSpecialMode, holding[4224]),
            bypass=_enum(AirPackBypass, holding[4330]),
            antifreeze_stage=_enum(AirPackAntifreeze, holding[4198]),
            is_on=bool(holding[4387]),
            stop_code=holding[4384],
            supply_filter_wear=holding[4482],
            exhaust_filter_wear=holding[4483],
            supply_filter_date=decode_filter_date(holding[4660]),
            exhaust_filter_date=decode_filter_date(holding[4662]),
            bypass_damper=coils[0],
            info_output=coils[1],
            fans_powered=coils[2],
            heating_cable=coils[3],
            work_permit=coils[4],
            gwc_relay=coils[5],
            hood_output=coils[6],
            min_percentage=flows[5],
            max_percentage=flows[6],
            water_removal_active=bool(water_removal[0]),
            antifreeze_active=bool(holding[4192]),
            gwc_mode=_enum(AirPackGwc, holding[4263]),
            gwc_regeneration=bool(holding[4271]),
            comfort=_enum(AirPackComfort, holding[4305]),
            comfort_temperature=holding[8190] / 2,
            post_heater=bool(holding[4704]),
            filter_type=_enum(AirPackFilterType, holding[8191]),
            dac_supply=round(holding[1280] * DAC_VOLTS_PER_STEP, 2),
            dac_exhaust=round(holding[1281] * DAC_VOLTS_PER_STEP, 2),
            dac_heater=round(holding[1282] * DAC_VOLTS_PER_STEP, 2),
            dac_cooler=round(holding[1283] * DAC_VOLTS_PER_STEP, 2),
            has_warning=has_warning,
            has_error=has_error,
            warnings=warnings,
            errors=errors,
        )

    async def _active_codes(self, codes: dict[int, str]) -> list[str]:
        values = await self._read_holding_map(codes)
        return [code for address, code in codes.items() if values[address]]


class Particle(ThesslaGreenClient):
    """Client for a Particle+ purifier (default unit 30)."""

    model = Model.PARTICLE

    async def _get_identity(self) -> Identity:
        registers = await self._read("holding", 8128, 5)
        version = registers[3]
        return Identity(
            serial_number=" ".join(f"{word:04x}" for word in registers[:3]),
            firmware=f"{version >> 8}.{version & 0xFF}.{registers[4]}",
        )

    async def _get_status(self) -> ParticleStatus:
        holding = await self._read_holding_map(
            (16, 17, 33, 36, 41, 48, 50, 51, 52, 53, 54, 55, 56, 57, 64, 65)
            + (96, 97, 98, 4114, 4115, 4398, 8192, 8193, 12352)
        )
        regulation = _enum(ParticleRegulation, holding[53])
        message_code = holding[4398]
        return ParticleStatus(
            is_on=bool(holding[16]),
            mode=_enum(ParticleMode, holding[17]),
            prefilter_pressure_drop=decode_signed(holding[33]),
            hepa_pressure_drop=decode_signed(holding[36]),
            filtration_blocked=bool(holding[41]),
            pm_kind=_enum(PmKind, holding[48]),
            # 50 is PmSensor OUT, after the filters (air to the rooms); 51 is PmSensor IN, the incoming air.
            pm_outdoor=holding[51],
            pm_indoor=holding[50],
            regulation=regulation,
            pm_setpoint=holding[56]
            if regulation is ParticleRegulation.RELATIVE
            else holding[54],
            fan_auto=holding[64],
            fan_manual=holding[65],
            prefilter_wear=holding[4114],
            hepa_wear=holding[4115],
            message=PARTICLE_MESSAGES.get(message_code),
            message_code=message_code,
            has_warning=bool(holding[8192]),
            has_error=bool(holding[8193]),
            enable_signal=bool(holding[12352]),
            alarms=_bit_codes(holding[96], PARTICLE_ALARM_BITS)
            + _bit_codes(holding[98], PARTICLE_ALARM_BITS_1),
        )


CLIENTS: dict[Model, type[ThesslaGreenClient]] = {
    Model.AIRPACK4: AirPack,
    Model.PARTICLE: Particle,
}
