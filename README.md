# HNAP devices for Home Assistant

[![HACS](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://www.hacs.xyz/)
[![Validate with hassfest](https://github.com/ldotlopez/ha-hnap-device/actions/workflows/hassfest.yml/badge.svg)](https://github.com/ldotlopez/ha-hnap-device/actions/workflows/hassfest.yml)
[![Validate with HACS](https://github.com/ldotlopez/ha-hnap-device/actions/workflows/hacs.yml/badge.svg)](https://github.com/ldotlopez/ha-hnap-device/actions/workflows/hacs.yml)
[![GitHub Release](https://img.shields.io/github/v/release/ldotlopez/ha-hnap-device?include_prereleases)](https://github.com/ldotlopez/ha-hnap-device/releases)
[![CI](https://github.com/ldotlopez/ha-hnap-device/actions/workflows/ci.yml/badge.svg)](https://github.com/ldotlopez/ha-hnap-device/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/ldotlopez/ha-hnap-device)](LICENSE)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-zepolson-FFDD00?logo=buymeacoffee&logoColor=black)](https://www.buymeacoffee.com/zepolson)

Local control of D-Link HNAP devices in Home Assistant: motion sensors, sirens
and webcams. The integration talks to each device directly on your network, with
no cloud service, and checks it every 30 seconds.

## Supported devices

| Device | Tested model | What you get |
|---|---|---|
| Motion sensor | D-Link DCH-S150 | Motion binary sensor |
| Siren | D-Link DCH-S220 | Siren with tones, volume and duration |
| Webcam | D-Link DCS-935L | Camera with snapshots and live view (RTSP H.264 stream) |
| Water leak detector (experimental) | D-Link DCH-S160 | Moisture binary sensor |

Water leak detector support is **experimental**: it is built from published
device data and has not been confirmed on a real DCH-S160 yet. An answer the
integration does not understand makes the sensor unavailable rather than
"dry", but until it is confirmed, keep the detector's own alarm and do not rely
on Home Assistant as your only leak warning. If you own one, please test it
and report back (see [Unsupported devices](#unsupported-devices)).

Every device also gets a diagnostic **Connection** sensor, and devices that
support it a **Reboot** button. Other HNAP devices may work if they report one
of these device types; see [Unsupported devices](#unsupported-devices) to help
add more.

## Features

- **Local and resilient:** after a device reboot or a dropped session the
  integration logs in again by itself; an unreachable device is shown as
  unavailable and reported as a Repair until it is back.
- **Discovery:** devices on your network are found through Home Assistant's
  zeroconf discovery and keep working when their IP address changes.
- **Device page:** model, firmware and hardware version, and a link to the
  device's web interface. Devices are registered by their network MAC address,
  so Home Assistant merges them with the same device found by other
  integrations, such as Nmap Tracker or your router's integration.
- **Siren defaults:** turning a siren on without choosing a tone, volume or
  duration uses the defaults configured on the device (for example in the
  mydlink app); the tone list shows the sounds the device reports.
- **Free-form HNAP commands:** the `hnap_device.call` action sends any HNAP
  method to a device and can return its response; see
  [Calling HNAP methods](#calling-hnap-methods).
- **Diagnostics:** downloadable device settings and last poll, with
  credentials and identifiers removed.
- **Reusable client library:** all HNAP communication lives in a separate
  project, [`hnap`](https://github.com/ldotlopez/python-hnap)
  ([PyPI](https://pypi.org/project/hnap/)), an async Python client that can be
  used on its own, outside Home Assistant. It also ships the inspection tool
  used to add new devices.

## Installation and configuration

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ldotlopez&repository=ha-hnap-device&category=integration)
[![Open your Home Assistant instance and start setting up HNAP device.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=hnap_device)

1. Install **HNAP device** through [HACS](https://www.hacs.xyz/): the first button above opens it in your Home Assistant's HACS (and offers to add the repository if it is not listed yet). Alternatively, add `ldotlopez/ha-hnap-device` as a custom repository with the **Integration** category.
2. Restart Home Assistant.
3. Add the integration with the second button above, or open **Settings > Devices & services**, select **Add integration**, and search for **HNAP device**.
4. Enter the device's network address, username, and password when prompted. Home Assistant will identify the device and add the entities it supports.

Use the username and password configured on the device. The device must be reachable from Home Assistant on the local network.

### Discovery

Home Assistant discovers D-Link HNAP devices through zeroconf (mDNS): they announce a `_dhnap._tcp` service ("D-Link HNAP Service") that carries their MAC address and model, so the discovery card shows the model (for example DCH-S220) before you log in. Confirm a discovered device by entering its username and password. Devices that are already added get their IP address updated automatically when it changes.

The DCH-S150 motion sensor, the DCH-S220 siren and the DCS-935L camera have been seen announcing it. A device that does not announce it must be added manually.

## Calling HNAP methods

The `hnap_device.call` action (**Call HNAP method**) sends any HNAP method to
the targeted devices, for automations or to explore what a device offers.
Target any entity of the device; `parameters` are passed as the method's
arguments. With **response** enabled, `results` holds one response per
targeted device:

```yaml
action: hnap_device.call
target:
  entity_id: siren.dch_s220
data:
  method: GetSirenAlarmSettings
response_variable: siren
```

```yaml
results:
  - GetSirenAlarmSettingsResult: OK
    DefaultSound: "5"
    Volume: "50"
    Duration: "30"
    IsSounding: "false"
    # ...
```

Only administrators can run this action; automations can use it too. The
method runs as given: methods such as `Set*` or `Reboot` change the device.
Methods and their parameters vary by model; `GetDeviceSettings` lists the
methods a device supports under `SOAPActions`.

## Connection status and troubleshooting

If a device becomes unreachable, its device entities show as unavailable while
the integration retries the connection every 30 seconds. The diagnostic
**Connection** binary sensor remains available to show whether communication is
restored. Home Assistant also displays a Repair notification explaining the
connection loss; it is cleared automatically after communication is restored.

After a device reboot the integration logs in again automatically. If a device
misbehaves, the **Reboot** button can restart it.

If the device remains unavailable, check that it is powered on, reachable from
Home Assistant on the local network, and that its configured credentials are
still valid.

When reporting a problem, attach the device's diagnostics (device page, **⋮ >
Download diagnostics**): they contain the device settings, the last poll and
the HNAP actions the device supports, with credentials, host, MAC address and
device name removed.


### Debug logging

The Home Assistant log shows one message when a device becomes unavailable and
another when it recovers, both naming the device as `<model> (<host>)`. For a
detailed trace, enable debug logging for the integration and the `hnap` client
library in `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.hnap_device: debug
    hnap: debug
```

The debug log shows every poll and retry, each HNAP request with its HTTP
status and duration, logins, and sessions the device rejected after a reboot.
Passwords and request contents are never logged. You can also enable it
temporarily from the integration page with **Enable debug logging**.

## Unsupported devices

Support for a new device is added from a report of what it answers over HNAP.
The `hnap` library includes a tool that collects it without changing anything
on the device (it only reads) and removes passwords, keys, network names,
serial numbers and most of the MAC address:

```console
pip install -U hnap
python -m hnap.inspect <device IP or hostname> -o report.json
```

Review `report.json` and attach it to a
[new issue](https://github.com/ldotlopez/ha-hnap-device/issues). Details are in
the library's
[Report an unsupported device](https://github.com/ldotlopez/python-hnap#report-an-unsupported-device)
section.

## AI-assisted development

This is a small side project, and the time available to work on it is limited. AI tools are used to assist with some development tasks, but the integration is not developed entirely by AI.
