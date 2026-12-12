# Thessla Green Modbus for Home Assistant

Home Assistant integration for **Thessla Green AirPack4** heat recovery ventilation units and **Particle+** air purifiers (PM filtration units), read over Modbus RTU through a Modbus TCP gateway. Each unit becomes a device with native Home Assistant sensors: temperatures, airflow, PM2.5 / PM10, filter pressure drop and wear, operating mode, special functions, bypass and alarms.

The integration is **read-only**. It never writes a register, so it can poll the units next to another Modbus master (a building automation controller, for example) that keeps control of them. The gateway must support several TCP clients and keep their requests apart.

Developed and tested with an AirPack4 (firmware 4.85.16) and a Particle+ (firmware 3.4.4) on one RS485 bus at 19200 8N1 behind a Waveshare RS232/485/422 TO POE ETH (B) gateway.

## Support

If this integration helps you see your ventilation and air quality in Home Assistant, you can support further development and maintenance:

[![Buy Me A Coffee](https://buymeacoffee.com/assets/img/custom_images/orange_img.png)](https://buymeacoffee.com/kpucynski)

Every coffee helps cover the time spent reading Modbus tables, testing on real units, and keeping the integration up to date. Thank you!

## Features

**AirPack4** (one device per unit):

- Outside, supply, extract, after pre-heater and unit room temperatures; duct heater and ground heat exchanger temperatures (disabled by default, for units with that hardware).
- Supply and exhaust airflow (m³/h) and intensity (%), and heat recovery efficiency calculated from the temperatures (unknown while the bypass is open).
- Heat recovery power (kW): the heat the exchanger adds to the supply air, calculated as 0.000335 × supply airflow (m³/h) × (supply temperature − exchanger inlet temperature). The inlet is the temperature after the pre-heater when the unit has that sensor, otherwise the outside temperature. Negative in summer, when the exchanger cools the supply air; unknown while the bypass is open. Feed it to a utility meter or an integration helper for energy (kWh).
- Operating mode (automatic, manual, temporary), season, special function (hood, fireplace, airing, open windows, empty house and others), bypass state, anti-freeze stage and filter type.
- Supply and exhaust filter wear and replacement dates.
- Power, warning and error binary sensors; the warning and error sensors list the active alarm codes (for example `F146`, `S13`, `E250`) as attributes.
- Bypass damper, fans and anti-freeze system binary sensors; heating cable, ground heat exchanger, hood damper and Constant Flow (disabled by default).
- Disabled by default, for diagnostics or units with the hardware: fan control voltages (0–10 V) and heater and cooler control voltages, minimum and maximum intensity, COMFORT mode and its temperature, ground heat exchanger mode and regeneration, post-heater, and the water removal procedure.

**Particle+** (one device per unit):

- Outdoor and indoor PM2.5 or PM10 (whichever the unit is set to measure) and the automatic mode set point.
- Fan drive (%), operating mode, pre-filter and HEPA filter pressure drop (Pa) and wear (%).
- Filter message shown on the panel (replace filter, filter missing, filter check and others).
- Power, warning, error, filtration paused and external enable signal binary sensors; warning and error list the active alarm codes.

Diagnostics download for both models. Each unit is polled every 30 seconds.

## Requirements

- Home Assistant 2026.11.0 or newer.
- A Modbus TCP gateway on the unit's RS485 bus, reachable from Home Assistant (port 502 by default). Connect it to the unit's **Air-B** port; the **Air++** port is meant for the Air++ panel.

## Installation

### HACS

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=kpucynski&repository=ha-thesslagreen&category=integration)

1. In HACS, open the menu in the top right and select **Custom repositories**.
2. Add `https://github.com/kpucynski/ha-thesslagreen` with type **Integration**.
3. Search for **Thessla Green Modbus**, download it, and restart Home Assistant.

### Manual

Copy `custom_components/thesslagreen` into the `custom_components` folder of your Home Assistant configuration directory and restart Home Assistant.

## Configuration

[![Open your Home Assistant instance and start setting up the integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=thesslagreen)

Go to **Settings → Devices & services → Add integration**, search for **Thessla Green Modbus**, choose **AirPack4** or **Particle+**, and enter:

| Field | Default | Description |
| --- | --- | --- |
| Host | | IP address or hostname of the Modbus TCP gateway |
| Port | 502 | Modbus TCP port |
| Modbus device ID | 10 (AirPack4), 30 (Particle+) | Modbus address of the unit's Air-B port |

Add each unit separately. Several units on one gateway are fine.

## Known limitations

- Read-only: modes, intensity and on/off cannot be changed from Home Assistant.
- The Particle+ creates PM sensors only for the dust fraction it measures at setup. After switching it between PM2.5 and PM10, reload the integration; the old sensors become unavailable.
- Particle+ PM values refresh every 10 seconds in automatic mode and every 30 minutes in manual mode or when the unit is off (a property of the unit).
- The AirPack4 manual prints alarms E196, E197 and E198 at the same register, so they are reported together as `E196-E198`.
- Alarm code registers are read only while a warning or error is active, to keep the bus load low.
- Heat recovery power is an estimate: it assumes air at about 20 °C (1.2 kg/m³, 1.005 kJ/(kg·K)) and ignores humidity, so it does not count heat recovered from condensation.
- Disabled sensors are still read on every poll; disabling them does not lower the bus load.

## Protocol

Based on the Thessla Green Modbus RTU register tables `MODBUS_USER_AirPack_4_08.2022.01` and `MODBUS_USER_Particle+_12.2020.02`. Both units accept at most 16 registers per request; the integration reads only documented, contiguous register blocks (about 22 requests per AirPack4 poll and 12 per Particle+ poll).

A few AirPack4 registers are not in the 08.2022 table. They come from the newer AirPack Home register table used by the [arypien/ha_thesslagreen_airpack_usb](https://github.com/arypien/ha_thesslagreen_airpack_usb) and [aLAN-LDZ/ThesslaGreen_HA](https://github.com/aLAN-LDZ/ThesslaGreen_HA) integrations, and were checked on firmware 4.85.16: alarms `E250` (8442, filter replacement due by time) and `E252` (8444, filter replacement due by pressure switch), the water removal procedure (input 298) and the filter type (holding 8191). The heat recovery power formula follows aLAN-LDZ. The AirPack4 rejects a read that crosses holding 8191/8192, so the integration splits reads there.

## Removal

Remove the integration under **Settings → Devices & services**, then remove the repository in HACS.
