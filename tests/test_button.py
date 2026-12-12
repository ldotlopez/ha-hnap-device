"""Tests for the reboot button and its setup upgrade."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import aiohttp
import hnap
from homeassistant.const import Platform
from homeassistant.exceptions import HomeAssistantError

from custom_components.hnap_device import _async_add_button_platform
from custom_components.hnap_device.button import HNapRebootButton
from custom_components.hnap_device.const import CONF_PLATFORMS
from custom_components.hnap_device.entity import build_device_info

INFO = {
    "DeviceMacId": "00:11:22:33:44:55",
    "VendorName": "D-Link",
    "ModelName": "DCH-S220",
    "DeviceName": "Siren",
}


def _button(reboot=None, last_update_success=False):
    device = Mock()
    device.reboot = reboot or AsyncMock()
    coordinator = SimpleNamespace(
        device=device,
        last_update_success=last_update_success,
        name="Siren (h)",
    )
    button = HNapRebootButton.__new__(HNapRebootButton)
    button.coordinator = coordinator
    return button, device


class TestRebootButton(unittest.IsolatedAsyncioTestCase):
    async def test_press_reboots_device(self):
        button, device = _button()
        await button.async_press()
        device.reboot.assert_awaited_once_with()

    async def test_press_maps_errors(self):
        for err in (hnap.MethodCallError("x"), aiohttp.ClientError(), TimeoutError()):
            button, _ = _button(AsyncMock(side_effect=err))
            with self.assertRaises(HomeAssistantError):
                await button.async_press()

    async def test_available_when_coordinator_failed(self):
        button, _ = _button(last_update_success=False)
        self.assertTrue(button.available)

    async def test_translation_key_names_entity(self):
        button = HNapRebootButton(
            SimpleNamespace(),
            unique_id="e-button",
            device_info=build_device_info(INFO, host="h"),
        )
        self.assertEqual(button._attr_translation_key, "reboot")
        self.assertFalse(hasattr(button, "_attr_name"))


class TestSetupUpgrade(unittest.IsolatedAsyncioTestCase):
    def _run(self, platforms, actions=None, error=None):
        device = Mock()
        device.soap_client.device_actions = AsyncMock(
            return_value=actions, side_effect=error
        )
        entry = SimpleNamespace(data={CONF_PLATFORMS: platforms, "host": "h"})
        hass = Mock()
        return hass, entry, device

    async def test_adds_button_when_supported(self):
        hass, entry, device = self._run([Platform.SIREN], ["Reboot"])
        await _async_add_button_platform(hass, entry, device)
        hass.config_entries.async_update_entry.assert_called_once_with(
            entry,
            data={"host": "h", CONF_PLATFORMS: [Platform.SIREN, Platform.BUTTON]},
        )

    async def test_skips_when_unsupported(self):
        hass, entry, device = self._run([Platform.SIREN], ["GetSiren"])
        await _async_add_button_platform(hass, entry, device)
        hass.config_entries.async_update_entry.assert_not_called()

    async def test_skips_check_when_already_present(self):
        hass, entry, device = self._run([Platform.BUTTON])
        await _async_add_button_platform(hass, entry, device)
        device.soap_client.device_actions.assert_not_called()

    async def test_continues_when_check_fails(self):
        hass, entry, device = self._run(
            [Platform.SIREN], error=aiohttp.ClientError("down")
        )
        await _async_add_button_platform(hass, entry, device)
        hass.config_entries.async_update_entry.assert_not_called()

    async def test_continues_when_check_raises_key_error(self):
        hass, entry, device = self._run([Platform.SIREN], error=KeyError("SOAPActions"))
        await _async_add_button_platform(hass, entry, device)
        hass.config_entries.async_update_entry.assert_not_called()


if __name__ == "__main__":
    unittest.main()
