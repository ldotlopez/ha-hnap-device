"""Async HNAP device construction."""

from typing import Any

import aiohttp
import hnap
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession


async def async_create_device(
    hass: HomeAssistant,
    data: dict[str, Any],
    *,
    http_client: aiohttp.ClientSession | None = None,
) -> hnap.Device:
    """Create and discover a device using Home Assistant's aiohttp session."""
    config = hnap.DeviceConfig(
        hostname=data[CONF_HOST],
        password=data[CONF_PASSWORD],
        username=data[CONF_USERNAME],
    )
    return await hnap.DeviceFactory(
        config=config,
        http_client=(
            http_client if http_client is not None else async_get_clientsession(hass)
        ),
    )


_HNAP_NAMESPACE = "http://purenetworks.com/HNAP1/"
_GET_DEVICE_SETTINGS_BODY = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/">'
    "<soap:Body>"
    f'<GetDeviceSettings xmlns="{_HNAP_NAMESPACE}" />'
    "</soap:Body></soap:Envelope>"
)


async def async_is_hnap_device(hass: HomeAssistant, host: str) -> bool:
    """Return whether host answers an unauthenticated HNAP request."""
    session = async_get_clientsession(hass)
    try:
        async with session.post(
            f"http://{host}/HNAP1/",
            data=_GET_DEVICE_SETTINGS_BODY,
            headers={
                "SOAPAction": f'"{_HNAP_NAMESPACE}GetDeviceSettings"',
                "Content-Type": "text/xml; charset=utf-8",
            },
            timeout=aiohttp.ClientTimeout(total=10),
        ) as response:
            if response.status != 200:
                return False
            body = await response.text()
    except (aiohttp.ClientError, TimeoutError, OSError):
        return False
    # A DCS-935L camera answers unauthenticated calls with a login challenge
    # (LoginResponse) instead of GetDeviceSettingsResponse; both are HNAP.
    return _HNAP_NAMESPACE in body and any(
        element in body for element in ("GetDeviceSettingsResponse", "LoginResponse")
    )
