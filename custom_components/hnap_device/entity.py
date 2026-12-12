#
# Copyright (C) 2021 Luis López <luis@cuarentaydos.com>
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU General Public License
# as published by the Free Software Foundation; either version 2
# of the License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301,
# USA.


from collections.abc import Mapping

import hnap
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, format_mac
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import HNapCoordinator


def build_device_info(
    settings: Mapping[str, str], *, host: str, serial_number: str | None = None
) -> DeviceInfo:
    """Device registry entry from GetDeviceSettings.

    The MAC connection is the address the device uses on the network (checked
    against ARP on a DCH-S220 and a DCS-935L), so Home Assistant merges this
    device with the ones nmap, DHCP or router integrations create for it.
    """
    mac = settings["DeviceMacId"]
    optional = {
        "sw_version": settings.get("FirmwareVersion"),
        "hw_version": settings.get("HardwareVersion"),
        "serial_number": serial_number,
    }
    return DeviceInfo(
        identifiers={("mac", mac)},
        connections={(CONNECTION_NETWORK_MAC, format_mac(mac))},
        manufacturer=settings["VendorName"],
        model=settings["ModelName"],
        name=settings["DeviceName"],
        configuration_url=f"http://{host}",
        **{key: value for key, value in optional.items() if value},
    )


class HNapEntity(CoordinatorEntity[HNapCoordinator]):
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: HNapCoordinator,
        *,
        unique_id: str,
        device_info: DeviceInfo,
        name: str | None = None,
    ):
        super().__init__(coordinator)
        self._attr_unique_id = unique_id
        if name is not None or getattr(self, "_attr_translation_key", None) is None:
            # An explicit None name would override the translated entity name.
            self._attr_name = name
        self._attr_device_info = device_info

    @property
    def device(self) -> hnap.Device:
        """Return the current device."""
        return self.coordinator.device
