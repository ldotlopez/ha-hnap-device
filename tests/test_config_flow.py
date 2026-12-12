"""Tests for DHCP discovery in the config flow and the HNAP probe."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import aiohttp
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PASSWORD, CONF_USERNAME

from custom_components.hnap_device.config_flow import (
    CannotConnect,
    ConfigFlow,
    InvalidAuth,
)
from custom_components.hnap_device.const import CONF_PLATFORMS
from custom_components.hnap_device.device import async_is_hnap_device

CF = "custom_components.hnap_device.config_flow"
HNAP_BODY = (
    '<GetDeviceSettingsResponse xmlns="http://purenetworks.com/HNAP1/">'
    "<GetDeviceSettingsResult>ERROR</GetDeviceSettingsResult>"
    "</GetDeviceSettingsResponse>"
)


def _flow() -> ConfigFlow:
    flow = ConfigFlow()
    flow.hass = Mock()
    flow.context = {}
    flow.async_show_form = Mock(side_effect=lambda **kw: {"type": "form", **kw})
    flow.async_abort = Mock(side_effect=lambda **kw: {"type": "abort", **kw})
    flow.async_create_entry = Mock(side_effect=lambda **kw: {"type": "entry", **kw})
    flow.async_set_unique_id = AsyncMock()
    flow._abort_if_unique_id_configured = Mock()
    return flow


def _info(hostname="siren"):
    return SimpleNamespace(ip="192.0.2.5", macaddress="908D78AABBCC", hostname=hostname)


class TestDhcpDiscovery(unittest.IsolatedAsyncioTestCase):
    async def test_sets_unique_id_and_updates_host(self):
        flow = _flow()
        with patch(f"{CF}.async_is_hnap_device", AsyncMock(return_value=True)):
            await flow.async_step_dhcp(_info())
        flow.async_set_unique_id.assert_awaited_once_with("90:8d:78:aa:bb:cc")
        flow._abort_if_unique_id_configured.assert_called_once_with(
            updates={CONF_HOST: "192.0.2.5"}
        )

    async def test_aborts_when_not_hnap(self):
        flow = _flow()
        with patch(f"{CF}.async_is_hnap_device", AsyncMock(return_value=False)):
            result = await flow.async_step_dhcp(_info())
        self.assertEqual(result["reason"], "not_hnap_device")

    async def test_shows_confirm_form(self):
        flow = _flow()
        with patch(f"{CF}.async_is_hnap_device", AsyncMock(return_value=True)):
            result = await flow.async_step_dhcp(_info())
        self.assertEqual(result["step_id"], "discovery_confirm")
        self.assertEqual(result["description_placeholders"], {"host": "192.0.2.5"})
        self.assertEqual(flow.context["title_placeholders"], {"name": "siren"})

    async def test_name_falls_back_to_ip(self):
        flow = _flow()
        with patch(f"{CF}.async_is_hnap_device", AsyncMock(return_value=True)):
            await flow.async_step_dhcp(_info(hostname=""))
        self.assertEqual(flow.context["title_placeholders"], {"name": "192.0.2.5"})


class TestDiscoveryConfirm(unittest.IsolatedAsyncioTestCase):
    USER = {CONF_USERNAME: "admin", CONF_PASSWORD: "pw"}

    async def test_success_creates_entry(self):
        flow = _flow()
        flow._discovered_host = "192.0.2.5"
        info = {
            CONF_NAME: "DCH-S220",
            "mac": "90:8d:78:aa:bb:cc",
            CONF_HOST: "192.0.2.5",
            CONF_PASSWORD: "pw",
            CONF_USERNAME: "admin",
            CONF_PLATFORMS: [],
        }
        with patch(f"{CF}.validate_input", AsyncMock(return_value=info)) as validate:
            result = await flow.async_step_discovery_confirm(self.USER)
        validate.assert_awaited_once_with(
            flow.hass, {CONF_HOST: "192.0.2.5", **self.USER}
        )
        flow.async_set_unique_id.assert_awaited_once_with(
            "90:8d:78:aa:bb:cc", raise_on_progress=False
        )
        flow._abort_if_unique_id_configured.assert_called_once_with(
            updates={CONF_HOST: "192.0.2.5"}
        )
        self.assertEqual(result["type"], "entry")
        self.assertEqual(result["title"], "DCH-S220")
        self.assertEqual(result["data"][CONF_HOST], "192.0.2.5")

    async def _error(self, exc):
        flow = _flow()
        flow._discovered_host = "192.0.2.5"
        with patch(f"{CF}.validate_input", AsyncMock(side_effect=exc)):
            result = await flow.async_step_discovery_confirm(self.USER)
        self.assertEqual(result["step_id"], "discovery_confirm")
        return result["errors"]

    async def test_cannot_connect(self):
        self.assertEqual(await self._error(CannotConnect()), {"base": "cannot_connect"})

    async def test_invalid_auth(self):
        self.assertEqual(await self._error(InvalidAuth()), {"base": "invalid_auth"})


def _hass_with_post(post):
    return patch(
        "custom_components.hnap_device.device.async_get_clientsession",
        return_value=SimpleNamespace(post=post),
    )


def _response(status, body):
    resp = MagicMock()
    resp.status = status
    resp.text = AsyncMock(return_value=body)
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=resp)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


class TestIsHnapDevice(unittest.IsolatedAsyncioTestCase):
    async def test_true_for_hnap_response(self):
        post = Mock(return_value=_response(200, HNAP_BODY))
        with _hass_with_post(post):
            self.assertTrue(await async_is_hnap_device(Mock(), "192.0.2.5"))
        self.assertEqual(post.call_args.args[0], "http://192.0.2.5/HNAP1/")

    async def test_true_for_login_challenge(self):
        # DCS-935L answers unauthenticated calls with a login challenge.
        body = (
            '<LoginResponse xmlns="http://purenetworks.com/HNAP1/">'
            "<LoginResult>OK</LoginResult><Challenge>c</Challenge>"
            "</LoginResponse>"
        )
        with _hass_with_post(Mock(return_value=_response(200, body))):
            self.assertTrue(await async_is_hnap_device(Mock(), "192.0.2.5"))

    async def test_false_for_404(self):
        with _hass_with_post(Mock(return_value=_response(404, "<html/>"))):
            self.assertFalse(await async_is_hnap_device(Mock(), "192.0.2.5"))

    async def test_false_on_client_error(self):
        with _hass_with_post(Mock(side_effect=aiohttp.ClientError())):
            self.assertFalse(await async_is_hnap_device(Mock(), "192.0.2.5"))
