# HNAP devices for Home Assistant

[![HACS](https://img.shields.io/badge/HACS-Custom-orange.svg)](https://www.hacs.xyz/)
[![Validate with hassfest](https://github.com/ldotlopez/ha-hnap-device/actions/workflows/hassfest.yml/badge.svg)](https://github.com/ldotlopez/ha-hnap-device/actions/workflows/hassfest.yml)
[![Validate with HACS](https://github.com/ldotlopez/ha-hnap-device/actions/workflows/hacs.yml/badge.svg)](https://github.com/ldotlopez/ha-hnap-device/actions/workflows/hacs.yml)
[![GitHub Release](https://img.shields.io/github/v/release/ldotlopez/ha-hnap-device?include_prereleases)](https://github.com/ldotlopez/ha-hnap-device/releases)
[![CI](https://github.com/ldotlopez/ha-hnap-device/actions/workflows/ci.yml/badge.svg)](https://github.com/ldotlopez/ha-hnap-device/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/ldotlopez/ha-hnap-device)](LICENSE)
[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-zepolson-FFDD00?logo=buymeacoffee&logoColor=black)](https://www.buymeacoffee.com/zepolson)

This project brings supported HNAP devices into Home Assistant, so you can use
them in your home alongside your other smart devices. Communication takes
place locally on your network; the integration does not rely on a cloud
service. Devices are checked periodically, so updates are polling-based rather
than instantaneous.

Known tested devices:

- D-Link Motion Sensor (DCH-S150)
- D-Link Siren Device (DCH-S220)
- D-Link Wireless Internet Camera (DCS-935L)

The available entities depend on the device: motion sensors provide a motion sensor, sirens can be controlled from Home Assistant, and cameras provide a camera entity with snapshots and live view (RTSP H.264 stream). Devices that support it also get a **Reboot** button.

Turning a siren on without choosing a tone, volume or duration uses the defaults configured on the device (for example in the mydlink app); the tone list shows the sounds the device reports.

Each device's page shows its model, firmware and hardware version and a link to its web interface. Devices are registered by their network MAC address, so Home Assistant merges them with the same device found by other integrations, such as Nmap Tracker or your router's integration.

## Installation and configuration

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ldotlopez&repository=ha-hnap-device&category=integration)
[![Open your Home Assistant instance and start setting up HNAP device.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=hnap_device)

1. Install **HNAP device** through [HACS](https://www.hacs.xyz/): the first button above opens it in your Home Assistant's HACS (and offers to add the repository if it is not listed yet). Alternatively, add `ldotlopez/ha-hnap-device` as a custom repository with the **Integration** category.
2. Restart Home Assistant.
3. Add the integration with the second button above, or open **Settings > Devices & services**, select **Add integration**, and search for **HNAP device**.
4. Enter the device's network address, username, and password when prompted. Home Assistant will identify the device and add the entities it supports.

Use the username and password configured on the device. The device must be reachable from Home Assistant on the local network.

### Discovery

Home Assistant discovers D-Link HNAP devices through its DHCP discovery. A device is matched by its D-Link MAC prefix and then checked to confirm that it answers HNAP. Confirm a discovered device by entering its username and password. Devices that are already added get their IP address updated automatically when it changes.

Currently the matcher covers the D-Link MAC prefixes `90:8D:78` (DCH sensors and sirens) and `B0:C5:54` (DCS-935L); devices with other prefixes must be added manually.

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
Download diagnostics**): they contain the device settings and last poll, with
credentials, host, MAC address and device name removed.

For a device that is not supported yet, the `hnap` library's inspection tool
collects what is needed to add it; see
[Report an unsupported device](https://github.com/ldotlopez/python-hnap#report-an-unsupported-device).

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

## AI-assisted development

This is a small side project, and the time available to work on it is limited. AI tools are used to assist with some development tasks, but the integration is not developed entirely by AI.
