"""Sensors for Thessla Green AirPack4 and Particle+ units."""

from collections.abc import Callable
from dataclasses import dataclass
import datetime as dt
from enum import IntEnum
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfPower,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfVolumeFlowRate,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .api import (
    PARTICLE_MESSAGES,
    AirPackAntifreeze,
    AirPackBypass,
    AirPackComfort,
    AirPackFilterType,
    AirPackGwc,
    AirPackMode,
    AirPackSeason,
    AirPackSpecialMode,
    Model,
    ParticleMode,
    ParticleRegulation,
    PmKind,
)
from .coordinator import ThesslaGreenConfigEntry
from .entity import ThesslaGreenEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class ThesslaGreenSensorDescription(SensorEntityDescription):
    """Describes a sensor of an AirPack4 or Particle+ unit."""

    value_fn: Callable[[Any], StateType | dt.date]
    pm_kind: PmKind | None = None


def _temperature(key: str, enabled: bool = True) -> dict[str, Any]:
    return {
        "key": key,
        "translation_key": key,
        "device_class": SensorDeviceClass.TEMPERATURE,
        "state_class": SensorStateClass.MEASUREMENT,
        "native_unit_of_measurement": UnitOfTemperature.CELSIUS,
        "entity_registry_enabled_default": enabled,
    }


def _percentage(key: str, **kwargs: Any) -> dict[str, Any]:
    return {
        "key": key,
        "translation_key": key,
        "state_class": SensorStateClass.MEASUREMENT,
        "native_unit_of_measurement": PERCENTAGE,
        **kwargs,
    }


def _airflow(key: str, enabled: bool = True) -> dict[str, Any]:
    return {
        "key": key,
        "translation_key": key,
        "device_class": SensorDeviceClass.VOLUME_FLOW_RATE,
        "state_class": SensorStateClass.MEASUREMENT,
        "native_unit_of_measurement": UnitOfVolumeFlowRate.CUBIC_METERS_PER_HOUR,
        "entity_registry_enabled_default": enabled,
    }


def _enum_sensor(
    key: str,
    enum: type[IntEnum],
    value_fn: Callable[[Any], IntEnum | None],
    **kwargs: Any,
) -> ThesslaGreenSensorDescription:
    return ThesslaGreenSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.ENUM,
        options=[member.name.lower() for member in enum],
        value_fn=lambda data: (
            None if (value := value_fn(data)) is None else value.name.lower()
        ),
        **kwargs,
    )


def _pm(
    key: str, kind: PmKind, value_fn: Callable[[Any], int], **kwargs: Any
) -> ThesslaGreenSensorDescription:
    suffix = "pm25" if kind is PmKind.PM25 else "pm10"
    return ThesslaGreenSensorDescription(
        key=f"{key}_{suffix}",
        translation_key=f"{key}_{suffix}",
        device_class=SensorDeviceClass.PM25
        if kind is PmKind.PM25
        else SensorDeviceClass.PM10,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=CONCENTRATION_MICROGRAMS_PER_CUBIC_METER,
        pm_kind=kind,
        value_fn=value_fn,
        **kwargs,
    )


AIRPACK_SENSORS: tuple[ThesslaGreenSensorDescription, ...] = (
    ThesslaGreenSensorDescription(
        **_temperature("outside_temperature"),
        value_fn=lambda data: data.outside_temperature,
    ),
    ThesslaGreenSensorDescription(
        **_temperature("supply_temperature"),
        value_fn=lambda data: data.supply_temperature,
    ),
    ThesslaGreenSensorDescription(
        **_temperature("exhaust_temperature"),
        value_fn=lambda data: data.exhaust_temperature,
    ),
    ThesslaGreenSensorDescription(
        **_temperature("fpx_temperature"), value_fn=lambda data: data.fpx_temperature
    ),
    ThesslaGreenSensorDescription(
        **_temperature("duct_supply_temperature", enabled=False),
        value_fn=lambda data: data.duct_supply_temperature,
    ),
    ThesslaGreenSensorDescription(
        **_temperature("gwc_temperature", enabled=False),
        value_fn=lambda data: data.gwc_temperature,
    ),
    ThesslaGreenSensorDescription(
        **_temperature("ambient_temperature"),
        value_fn=lambda data: data.ambient_temperature,
    ),
    ThesslaGreenSensorDescription(
        **_percentage("heat_recovery_efficiency", suggested_display_precision=0),
        value_fn=lambda data: data.heat_recovery_efficiency,
    ),
    ThesslaGreenSensorDescription(
        **_airflow("supply_air_flow"), value_fn=lambda data: data.supply_air_flow
    ),
    ThesslaGreenSensorDescription(
        **_airflow("exhaust_air_flow"), value_fn=lambda data: data.exhaust_air_flow
    ),
    ThesslaGreenSensorDescription(
        **_airflow("supply_flowrate", enabled=False),
        value_fn=lambda data: data.supply_flowrate,
    ),
    ThesslaGreenSensorDescription(
        **_airflow("exhaust_flowrate", enabled=False),
        value_fn=lambda data: data.exhaust_flowrate,
    ),
    ThesslaGreenSensorDescription(
        **_percentage("supply_percentage"), value_fn=lambda data: data.supply_percentage
    ),
    ThesslaGreenSensorDescription(
        **_percentage("exhaust_percentage"),
        value_fn=lambda data: data.exhaust_percentage,
    ),
    ThesslaGreenSensorDescription(
        **_percentage("airflow_rate_manual", entity_category=EntityCategory.DIAGNOSTIC),
        value_fn=lambda data: data.airflow_rate_manual,
    ),
    ThesslaGreenSensorDescription(
        **_percentage(
            "airflow_rate_temporary",
            entity_category=EntityCategory.DIAGNOSTIC,
            entity_registry_enabled_default=False,
        ),
        value_fn=lambda data: data.airflow_rate_temporary,
    ),
    _enum_sensor("mode", AirPackMode, lambda data: data.mode),
    _enum_sensor("season", AirPackSeason, lambda data: data.season),
    _enum_sensor("special_mode", AirPackSpecialMode, lambda data: data.special_mode),
    _enum_sensor("bypass", AirPackBypass, lambda data: data.bypass),
    _enum_sensor(
        "antifreeze_stage",
        AirPackAntifreeze,
        lambda data: data.antifreeze_stage,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
    ThesslaGreenSensorDescription(
        **_percentage("supply_filter_wear"),
        value_fn=lambda data: data.supply_filter_wear,
    ),
    ThesslaGreenSensorDescription(
        **_percentage("exhaust_filter_wear"),
        value_fn=lambda data: data.exhaust_filter_wear,
    ),
    ThesslaGreenSensorDescription(
        key="supply_filter_date",
        translation_key="supply_filter_date",
        device_class=SensorDeviceClass.DATE,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.supply_filter_date,
    ),
    ThesslaGreenSensorDescription(
        key="exhaust_filter_date",
        translation_key="exhaust_filter_date",
        device_class=SensorDeviceClass.DATE,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.exhaust_filter_date,
    ),
    ThesslaGreenSensorDescription(
        key="heat_recovery_power",
        translation_key="heat_recovery_power",
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.KILO_WATT,
        suggested_display_precision=2,
        value_fn=lambda data: data.heat_recovery_power,
    ),
    *(
        ThesslaGreenSensorDescription(
            **_percentage(
                f"{name}_percentage",
                entity_category=EntityCategory.DIAGNOSTIC,
                entity_registry_enabled_default=False,
            ),
            value_fn=lambda data, name=name: getattr(data, f"{name}_percentage"),
        )
        for name in ("min", "max")
    ),
    *(
        ThesslaGreenSensorDescription(
            key=f"dac_{name}",
            translation_key=f"dac_{name}",
            device_class=SensorDeviceClass.VOLTAGE,
            state_class=SensorStateClass.MEASUREMENT,
            native_unit_of_measurement=UnitOfElectricPotential.VOLT,
            entity_category=EntityCategory.DIAGNOSTIC,
            entity_registry_enabled_default=False,
            value_fn=lambda data, name=name: getattr(data, f"dac_{name}"),
        )
        for name in ("supply", "exhaust", "heater", "cooler")
    ),
    _enum_sensor(
        "comfort",
        AirPackComfort,
        lambda data: data.comfort,
        entity_registry_enabled_default=False,
    ),
    ThesslaGreenSensorDescription(
        **_temperature("comfort_temperature", enabled=False),
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.comfort_temperature,
    ),
    _enum_sensor(
        "gwc_mode",
        AirPackGwc,
        lambda data: data.gwc_mode,
        entity_registry_enabled_default=False,
    ),
    _enum_sensor(
        "filter_type",
        AirPackFilterType,
        lambda data: data.filter_type,
        entity_category=EntityCategory.DIAGNOSTIC,
    ),
)

PARTICLE_SENSORS: tuple[ThesslaGreenSensorDescription, ...] = (
    *(
        description
        for kind in PmKind
        for description in (
            _pm("pm_outdoor", kind, lambda data: data.pm_outdoor),
            _pm("pm_indoor", kind, lambda data: data.pm_indoor),
            _pm(
                "pm_setpoint",
                kind,
                lambda data: data.pm_setpoint,
                entity_category=EntityCategory.DIAGNOSTIC,
            ),
        )
    ),
    ThesslaGreenSensorDescription(**_percentage("fan"), value_fn=lambda data: data.fan),
    ThesslaGreenSensorDescription(
        **_percentage(
            "fan_manual",
            entity_category=EntityCategory.DIAGNOSTIC,
            entity_registry_enabled_default=False,
        ),
        value_fn=lambda data: data.fan_manual,
    ),
    _enum_sensor("particle_mode", ParticleMode, lambda data: data.mode),
    _enum_sensor(
        "regulation",
        ParticleRegulation,
        lambda data: data.regulation,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
    ),
    *(
        ThesslaGreenSensorDescription(
            key=f"{name}_pressure_drop",
            translation_key=f"{name}_pressure_drop",
            device_class=SensorDeviceClass.PRESSURE,
            state_class=SensorStateClass.MEASUREMENT,
            native_unit_of_measurement=UnitOfPressure.PA,
            value_fn=lambda data, name=name: getattr(data, f"{name}_pressure_drop"),
        )
        for name in ("prefilter", "hepa")
    ),
    ThesslaGreenSensorDescription(
        **_percentage("prefilter_wear"), value_fn=lambda data: data.prefilter_wear
    ),
    ThesslaGreenSensorDescription(
        **_percentage("hepa_wear"), value_fn=lambda data: data.hepa_wear
    ),
    ThesslaGreenSensorDescription(
        key="message",
        translation_key="message",
        device_class=SensorDeviceClass.ENUM,
        options=sorted(set(PARTICLE_MESSAGES.values())),
        value_fn=lambda data: data.message,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ThesslaGreenConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors for the unit."""
    coordinator = config_entry.runtime_data
    if coordinator.model is Model.AIRPACK4:
        descriptions = AIRPACK_SENSORS
    else:
        # Only the dust fraction the unit measures now gets entities; a change needs a reload.
        kind = coordinator.data.pm_kind
        descriptions = tuple(
            description
            for description in PARTICLE_SENSORS
            if description.pm_kind in (None, kind)
        )
    async_add_entities(
        ThesslaGreenSensor(coordinator, description) for description in descriptions
    )


class ThesslaGreenSensor(ThesslaGreenEntity, SensorEntity):
    """A sensor of an AirPack4 or Particle+ unit."""

    entity_description: ThesslaGreenSensorDescription

    @property
    def available(self) -> bool:
        """Return False when the unit measures another dust fraction than this sensor."""
        kind = self.entity_description.pm_kind
        return super().available and (
            kind is None or self.coordinator.data.pm_kind is kind
        )

    @property
    def native_value(self) -> StateType | dt.date:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.coordinator.data)
