"""Tests for SSDP discovery in the config flow."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PASSWORD, CONF_USERNAME

from custom_components.hnap_device.config_flow import (
    CannotConnect,
    ConfigFlow,
    InvalidAuth,
)
from custom_components.hnap_device.const import CONF_PLATFORMS


def _flow() -> ConfigFlow:
    flow = ConfigFlow()
    flow.hass = Mock()
    flow.context = {}
    flow.async_show_form = Mock(side_effect=lambda **kw: {"type": "form", **kw})
    flow.async_abort = Mock(side_effect=lambda **kw: {"type": "abort", **kw})
    flow.async_create_entry = Mock(side_effect=lambda **kw: {"type": "entry", **kw})
    return flow


def _info(location, upnp=None, udn=None):
    if upnp is None:
        upnp = {"friendlyName": "Siren"}
    return SimpleNamespace(ssdp_location=location, upnp=upnp, ssdp_udn=udn)


class TestSsdpDiscovery(unittest.IsolatedAsyncioTestCase):
    async def test_no_host_aborts(self):
        flow = _flow()
        flow._async_abort_entries_match = Mock()
        result = await flow.async_step_ssdp(_info("/desc.xml"))
        self.assertEqual(result["reason"], "no_host")
        flow._async_abort_entries_match.assert_not_called()

    async def test_ssdp_shows_confirm_form(self):
        flow = _flow()
        flow._async_abort_entries_match = Mock()
        flow.async_set_unique_id = AsyncMock()
        flow._abort_if_unique_id_configured = Mock()
        result = await flow.async_step_ssdp(_info("http://192.0.2.5:80/desc.xml"))
        flow._async_abort_entries_match.assert_called_once_with(
            {CONF_HOST: "192.0.2.5"}
        )
        self.assertEqual(result["step_id"], "discovery_confirm")
        self.assertEqual(result["description_placeholders"], {"host": "192.0.2.5"})
        self.assertEqual(flow.context["title_placeholders"], {"name": "Siren"})

    async def test_confirm_success_creates_entry(self):
        flow = _flow()
        flow._discovered_host = "192.0.2.5"
        flow.async_set_unique_id = AsyncMock()
        flow._abort_if_unique_id_configured = Mock()
        info = {
            CONF_NAME: "DCH-S220",
            "mac": "aa:bb:cc:dd:ee:ff",
            CONF_HOST: "192.0.2.5",
            CONF_PASSWORD: "pw",
            CONF_USERNAME: "admin",
            CONF_PLATFORMS: [],
        }
        with patch(
            "custom_components.hnap_device.config_flow.validate_input",
            AsyncMock(return_value=info),
        ) as validate:
            result = await flow.async_step_discovery_confirm(
                {CONF_USERNAME: "admin", CONF_PASSWORD: "pw"}
            )
        validate.assert_awaited_once_with(
            flow.hass,
            {CONF_HOST: "192.0.2.5", CONF_USERNAME: "admin", CONF_PASSWORD: "pw"},
        )
        flow.async_set_unique_id.assert_awaited_once_with(
            "aa:bb:cc:dd:ee:ff", raise_on_progress=False
        )
        flow._abort_if_unique_id_configured.assert_called_once_with(
            updates={CONF_HOST: "192.0.2.5"}
        )
        self.assertEqual(result["type"], "entry")
        self.assertEqual(result["title"], "DCH-S220")
        self.assertEqual(result["data"][CONF_HOST], "192.0.2.5")

    async def test_confirm_cannot_connect(self):
        flow = _flow()
        flow._discovered_host = "192.0.2.5"
        with patch(
            "custom_components.hnap_device.config_flow.validate_input",
            AsyncMock(side_effect=CannotConnect()),
        ):
            result = await flow.async_step_discovery_confirm(
                {CONF_USERNAME: "admin", CONF_PASSWORD: "pw"}
            )
        self.assertEqual(result["errors"], {"base": "cannot_connect"})
        self.assertEqual(result["step_id"], "discovery_confirm")

    async def test_ssdp_sets_provisional_udn_unique_id(self):
        flow = _flow()
        flow._async_abort_entries_match = Mock()
        flow.async_set_unique_id = AsyncMock()
        flow._abort_if_unique_id_configured = Mock()
        await flow.async_step_ssdp(
            _info("http://192.0.2.5/d.xml", upnp={"UDN": "uuid:abc"}, udn="uuid:x")
        )
        flow.async_set_unique_id.assert_awaited_once_with("uuid:abc")
        flow._abort_if_unique_id_configured.assert_called_once_with()

    async def test_ssdp_name_falls_back_to_host(self):
        flow = _flow()
        flow._async_abort_entries_match = Mock()
        flow.async_set_unique_id = AsyncMock()
        flow._abort_if_unique_id_configured = Mock()
        await flow.async_step_ssdp(_info("http://192.0.2.5/d.xml", upnp={}))
        self.assertEqual(flow.context["title_placeholders"], {"name": "192.0.2.5"})

    async def test_confirm_invalid_auth(self):
        flow = _flow()
        flow._discovered_host = "192.0.2.5"
        with patch(
            "custom_components.hnap_device.config_flow.validate_input",
            AsyncMock(side_effect=InvalidAuth()),
        ):
            result = await flow.async_step_discovery_confirm(
                {CONF_USERNAME: "admin", CONF_PASSWORD: "pw"}
            )
        self.assertEqual(result["errors"], {"base": "invalid_auth"})
