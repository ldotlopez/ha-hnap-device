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
# along with this program; if not, write to the Free Software Foundation,
# Inc., 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301,
# USA.

import logging
from typing import Any

import aiohttp
import hnap
import voluptuous as vol
from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    HomeAssistantError,
    ServiceValidationError,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import service
from homeassistant.helpers.issue_registry import async_delete_issue
from homeassistant.helpers.typing import ConfigType

from .const import CONF_PLATFORMS, DOMAIN, ISSUE_CONNECTION_LOST
from .coordinator import (
    _CONNECTION_ERRORS,
    HNapConfigEntry,
    HNapCoordinator,
    HNapData,
    describe_error,
)
from .device import async_create_device
from .entity import build_device_info

_LOGGER = logging.getLogger(__name__)
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
SERVICE_CALL_SCHEMA = cv.make_entity_service_schema(
    {
        vol.Required("method"): vol.All(cv.string, vol.Length(min=1)),
        vol.Optional("parameters", default=dict): {cv.string: object},
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async def _handle(call: ServiceCall) -> dict[str, list[Any]] | None:
        return await handle_service_call(hass, call)

    # Admin only: it can run any method, including Reboot and Set*.
    service.async_register_admin_service(
        hass,
        DOMAIN,
        "call",
        _handle,
        schema=SERVICE_CALL_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HNapConfigEntry) -> bool:
    try:
        device = await async_create_device(hass, entry.data)
    except hnap.AuthenticationError as err:
        raise ConfigEntryAuthFailed(describe_error(err)) from err
    except (aiohttp.ClientError, hnap.MethodCallError, OSError, TimeoutError) as err:
        raise ConfigEntryNotReady(
            f"Cannot reach {entry.data[CONF_HOST]}: {describe_error(err)}"
        ) from err

    try:
        await _async_add_button_platform(hass, entry, device)
        settings = await device.get_info()
        coordinator = HNapCoordinator(hass, entry, device)
        try:
            await coordinator.async_config_entry_first_refresh()
        except ConfigEntryNotReady as err:
            # Home Assistant gives no reason for wrapped errors; name the cause.
            raise ConfigEntryNotReady(
                f"Cannot reach {entry.data[CONF_HOST]}: "
                f"{err.__cause__ or 'unknown error'}"
            ) from err
        try:
            serial_number = await device.get_serial_number()
        except _CONNECTION_ERRORS:
            serial_number = None
        device_info = build_device_info(
            settings, host=entry.data[CONF_HOST], serial_number=serial_number
        )
        entry.runtime_data = HNapData(
            device_info=device_info, coordinator=coordinator, settings=settings
        )
        await hass.config_entries.async_forward_entry_setups(
            entry, _entry_platforms(entry)
        )
    except BaseException:
        await device.close()
        entry.runtime_data = None
        raise

    return True


async def _async_add_button_platform(
    hass: HomeAssistant, entry: HNapConfigEntry, device: hnap.Device
) -> None:
    """Add the reboot button to entries created before it existed."""
    platforms = list(entry.data[CONF_PLATFORMS])
    if Platform.BUTTON in platforms:
        return
    try:
        actions = await device.soap_client.device_actions()
    except (*_CONNECTION_ERRORS, KeyError, TypeError, ValueError) as err:
        _LOGGER.debug(
            "%s: could not check for the Reboot action (%s); no reboot button",
            entry.data[CONF_HOST],
            describe_error(err),
        )
        return
    if "Reboot" in actions:
        _LOGGER.debug(
            "%s: device supports Reboot; adding the reboot button",
            entry.data[CONF_HOST],
        )
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_PLATFORMS: [*platforms, Platform.BUTTON]}
        )


async def async_unload_entry(hass: HomeAssistant, entry: HNapConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(
        entry, _entry_platforms(entry)
    )
    if unloaded:
        async_delete_issue(
            hass,
            DOMAIN,
            f"{ISSUE_CONNECTION_LOST}_{entry.entry_id}",
        )
        await entry.runtime_data.device.close()
    return unloaded


def _entry_platforms(entry: HNapConfigEntry) -> list[Platform]:
    """Include the diagnostic connection entity for existing entries."""
    return list(dict.fromkeys([*entry.data[CONF_PLATFORMS], Platform.BINARY_SENSOR]))


async def handle_service_call(
    hass: HomeAssistant, call: ServiceCall
) -> dict[str, list[Any]] | None:
    config_ids = await service.async_extract_config_entry_ids(call)
    entries = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.entry_id in config_ids and entry.runtime_data is not None
    ]
    if not entries:
        raise ServiceValidationError("No matching HNAP device targeted")

    results = []
    for entry in entries:
        try:
            result = await entry.runtime_data.device.call(
                call.data["method"],
                **call.data["parameters"],
            )
        except _CONNECTION_ERRORS as err:
            raise HomeAssistantError(
                f"HNAP method {call.data['method']} failed on {entry.title}: "
                f"{describe_error(err)}"
            ) from err
        if call.return_response:
            results.append(result)

    if call.return_response:
        return {"results": results}
    return None
