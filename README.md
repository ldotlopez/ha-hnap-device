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

The available entities depend on the device: motion sensors provide a motion sensor, and sirens can be controlled from Home Assistant. Devices that support it also get a **Reboot** button.

## Installation and configuration

1. Install **HNAP device** through [HACS](https://www.hacs.xyz/). If it is not listed, add `ldotlopez/ha-hnap-device` as a custom repository with the **Integration** category.
2. Restart Home Assistant.
3. In Home Assistant, open **Settings > Devices & services**, select **Add integration**, and search for **HNAP device**.
4. Enter the device's network address, username, and password when prompted. Home Assistant will identify the device and add the entities it supports.

Use the username and password configured on the device. The device must be reachable from Home Assistant on the local network.

### Discovery

Home Assistant discovers D-Link HNAP devices through its DHCP discovery. A device is matched by its D-Link MAC prefix and then checked to confirm that it answers HNAP. Confirm a discovered device by entering its username and password. Devices that are already added get their IP address updated automatically when it changes.

Currently the matcher only covers the D-Link MAC prefix `90:8D:78`; devices with other prefixes must be added manually.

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
