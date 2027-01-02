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

"""Config flow for HNAP device."""

import logging
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlparse

import aiohttp
import hnap
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.const import (
    CONF_HOST,
    CONF_NAME,
    CONF_PASSWORD,
    CONF_USERNAME,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
from homeassistant.helpers.service_info.ssdp import SsdpServiceInfo
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .const import CONF_PLATFORMS, DEFAULT_USERNAME, DOMAIN
from .coordinator import describe_error
from .device import async_create_device, async_is_hnap_device

_LOGGER = logging.getLogger(__name__)

# HNAP devices announce their HNAP endpoint over SSDP with a USN of
# "uuid:<mac without separators>-h", e.g. "uuid:b0c554015942-h" (DCS-935L).
_HNAP_USN_RE = re.compile(r"^uuid:([0-9a-f]{12})-h(?:::|$)", re.IGNORECASE)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_USERNAME, default=DEFAULT_USERNAME): str,
        vol.Required(CONF_PASSWORD): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)


async def validate_input(hass: HomeAssistant, data: dict[str, Any]) -> dict[str, Any]:
    """Validate credentials and return the discovered device's config-entry data."""
    device = None
    try:
        device = await async_create_device(hass, data)
        info = await device.get_info()
        try:
            actions = await device.soap_client.device_actions()
        except (
            aiohttp.ClientError,
            hnap.MethodCallError,
            hnap.AuthenticationError,
            OSError,
            TimeoutError,
            KeyError,
            TypeError,
            ValueError,
        ) as err:
            _LOGGER.debug(
                "%s: could not check for the Reboot action (%s); no reboot button",
                data[CONF_HOST],
                describe_error(err),
            )
            actions = []
    except hnap.AuthenticationError as err:
        raise InvalidAuth() from err
    except (aiohttp.ClientError, hnap.MethodCallError, OSError, TimeoutError) as err:
        raise CannotConnect() from err
    except TypeError as err:
        raise InvalidDeviceType() from err
    finally:
        if device is not None:
            await device.close()

    platforms = [Platform.BINARY_SENSOR]
    if device.device_type == hnap.DeviceType.CAMERA:
        platforms.append(Platform.CAMERA)
    if device.device_type == hnap.DeviceType.SIREN:
        platforms.append(Platform.SIREN)

    if "Reboot" in actions:
        platforms.append(Platform.BUTTON)

    return {
        CONF_NAME: info["ModelName"],
        "mac": format_mac(info["DeviceMacId"]),
        CONF_HOST: data[CONF_HOST],
        CONF_PASSWORD: data[CONF_PASSWORD],
        CONF_USERNAME: data[CONF_USERNAME],
        CONF_PLATFORMS: platforms,
    }


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for HNAP device."""

    VERSION = 1

    _discovered_host: str | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        if user_input is None:
            return self.async_show_form(
                step_id="user", data_schema=STEP_USER_DATA_SCHEMA
            )

        errors = {}
        try:
            info = await validate_input(self.hass, user_input)
        except CannotConnect:
            errors["base"] = "cannot_connect"
        except InvalidAuth:
            errors["base"] = "invalid_auth"
        except InvalidDeviceType:
            errors["base"] = "invalid_device_type"
        except Exception:
            _LOGGER.exception("Unexpected exception")
            errors["base"] = "unknown"
        else:
            await self.async_set_unique_id(info.pop("mac"))
            self._abort_if_unique_id_configured()
            return self.async_create_entry(title=info.pop(CONF_NAME), data=info)

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_DATA_SCHEMA, errors=errors
        )

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """Handle zeroconf discovery of the _dhnap._tcp service.

        The service's TXT record carries the device's MAC address and model
        (e.g. mac=90:8D:78:D7:5B:50, model_number=DCH-S220), so the device is
        identified before any login.
        """
        if discovery_info.ip_address.version != 4:
            return self.async_abort(reason="not_ipv4_address")
        mac = discovery_info.properties.get("mac")
        if not mac:
            return self.async_abort(reason="missing_mac")

        host = discovery_info.host
        _LOGGER.debug("%s: discovered via zeroconf (MAC %s)", host, mac)
        await self.async_set_unique_id(format_mac(mac))
        self._abort_if_unique_id_configured(updates={CONF_HOST: host})

        self._discovered_host = host
        self.context["title_placeholders"] = {
            "name": discovery_info.properties.get("model_number") or host
        }
        return await self.async_step_discovery_confirm()

    async def async_step_ssdp(
        self, discovery_info: SsdpServiceInfo
    ) -> ConfigFlowResult:
        """Handle SSDP discovery of an HNAP endpoint.

        Disabled: manifest.json has no "ssdp" matchers, because only some
        devices (e.g. DCS-935L cameras) announce over SSDP while zeroconf
        finds them all. Tested working with these matchers:

            "ssdp": [
              {"st": "hnap:NetworkCamera"},
              {"nt": "hnap:NetworkCamera"}
            ]
        """
        host = urlparse(discovery_info.ssdp_location or "").hostname
        if not host:
            return self.async_abort(reason="no_host")
        match = _HNAP_USN_RE.match(discovery_info.ssdp_usn)
        if not match:
            return self.async_abort(reason="missing_mac")

        _LOGGER.debug("%s: discovered via SSDP (%s)", host, discovery_info.ssdp_usn)
        await self.async_set_unique_id(format_mac(match.group(1)))
        self._abort_if_unique_id_configured(updates={CONF_HOST: host})

        self._discovered_host = host
        self.context["title_placeholders"] = {"name": host}
        return await self.async_step_discovery_confirm()

    async def async_step_dhcp(
        self, discovery_info: DhcpServiceInfo
    ) -> ConfigFlowResult:
        """Handle DHCP discovery.

        Disabled in favour of zeroconf: manifest.json has no "dhcp" matchers.
        To enable it again, add them back:

            "dhcp": [
              {"macaddress": "908D78*"},
              {"macaddress": "B0C554*"},
              {"macaddress": "C412F5*"},
              {"registered_devices": true}
            ]

        D-Link MAC prefixes: 90:8D:78 (DCH sensors and sirens), C4:12:F5
        (DCH-S150 motion sensor), B0:C5:54 (DCS-935L).
        """
        host = discovery_info.ip
        await self.async_set_unique_id(format_mac(discovery_info.macaddress))
        self._abort_if_unique_id_configured(updates={CONF_HOST: host})

        if not await async_is_hnap_device(self.hass, host):
            return self.async_abort(reason="not_hnap_device")

        self._discovered_host = host
        self.context["title_placeholders"] = {"name": discovery_info.hostname or host}
        return await self.async_step_discovery_confirm()

    async def async_step_discovery_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for credentials of a discovered device."""
        host = self._discovered_host
        assert host is not None
        schema = vol.Schema(
            {
                vol.Required(CONF_USERNAME, default=DEFAULT_USERNAME): str,
                vol.Required(CONF_PASSWORD): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
            }
        )

        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                info = await validate_input(self.hass, {CONF_HOST: host, **user_input})
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except InvalidDeviceType:
                errors["base"] = "invalid_device_type"
            except Exception:
                _LOGGER.exception("Unexpected exception")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(info.pop("mac"), raise_on_progress=False)
                self._abort_if_unique_id_configured(updates={CONF_HOST: host})
                return self.async_create_entry(title=info.pop(CONF_NAME), data=info)

        return self.async_show_form(
            step_id="discovery_confirm",
            data_schema=schema,
            description_placeholders={"host": host},
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start reauthentication for an existing entry."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Validate and save replacement credentials."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                info = await validate_input(
                    self.hass, {**entry.data, CONF_PASSWORD: user_input[CONF_PASSWORD]}
                )
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except Exception:
                _LOGGER.exception("Unexpected exception")
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: info[CONF_PASSWORD]}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_PASSWORD): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    )
                }
            ),
            errors=errors,
        )


class CannotConnect(HomeAssistantError):
    """Error to indicate we cannot connect."""


class InvalidAuth(HomeAssistantError):
    """Error to indicate there is invalid auth."""


class InvalidDeviceType(HomeAssistantError):
    """Error to indicate the device type is unsupported."""
