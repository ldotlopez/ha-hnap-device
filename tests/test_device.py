"""Tests for async HNAP device construction and coordinator polling."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import aiohttp
import hnap
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_USERNAME,
    Platform,
)
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.hnap_device import async_setup_entry, handle_service_call
from custom_components.hnap_device.config_flow import (
    CannotConnect,
    InvalidDeviceType,
    validate_input,
)
from custom_components.hnap_device.const import CONF_PLATFORMS
from custom_components.hnap_device.coordinator import (
    HNapCoordinator,
    UpdateFailedUnreachable,
    describe_error,
)
from custom_components.hnap_device.device import async_create_device


class TestAsyncDeviceFactory(unittest.IsolatedAsyncioTestCase):
    async def test_uses_home_assistant_shared_aiohttp_session(self):
        hass = Mock()
        client = Mock()
        device = Mock()
        config = hnap.DeviceConfig(
            hostname="device.local",
            password="secret",
            username="admin",
        )

        with (
            patch(
                "custom_components.hnap_device.device.async_get_clientsession",
                return_value=client,
            ) as get_client,
            patch(
                "custom_components.hnap_device.device.hnap.DeviceFactory",
                new_callable=AsyncMock,
                return_value=device,
            ) as factory,
        ):
            result = await async_create_device(
                hass,
                {
                    CONF_HOST: "device.local",
                    CONF_USERNAME: "admin",
                    CONF_PASSWORD: "secret",
                },
            )

        self.assertIs(result, device)
        get_client.assert_called_once_with(hass)
        factory.assert_awaited_once_with(config=config, http_client=client)

    async def test_device_close_does_not_close_injected_aiohttp_session(self):
        client = Mock()
        device = hnap.Camera(
            hnap.DeviceConfig(
                hostname="device.local",
                password="secret",
                username="admin",
            ),
            http_client=client,
        )

        await device.close()

        client.close.assert_not_called()

    async def test_validate_input_uses_device_type_and_closes_device(self):
        device = Mock()
        device.device_type = hnap.DeviceType.SIREN
        device.get_info = AsyncMock(
            return_value={
                "ModelName": "Device",
                "DeviceMacId": "00:11:22:33:44:55",
            }
        )
        device.close = AsyncMock()
        device.soap_client.device_actions = AsyncMock(return_value=["Reboot"])
        data = {
            CONF_HOST: "device.local",
            CONF_USERNAME: "admin",
            CONF_PASSWORD: "secret",
        }

        with patch(
            "custom_components.hnap_device.config_flow.async_create_device",
            new_callable=AsyncMock,
            return_value=device,
        ):
            result = await validate_input(Mock(), data)

        self.assertEqual(
            result[CONF_PLATFORMS],
            [Platform.BINARY_SENSOR, Platform.SIREN, Platform.BUTTON],
        )
        self.assertEqual(result[CONF_HOST], data[CONF_HOST])
        device.get_info.assert_awaited_once_with()
        device.close.assert_awaited_once_with()

    async def test_validate_input_omits_button_without_reboot_action(self):
        device = Mock()
        device.device_type = hnap.DeviceType.SIREN
        device.get_info = AsyncMock(
            return_value={"ModelName": "Device", "DeviceMacId": "00:11:22:33:44:55"}
        )
        device.close = AsyncMock()
        device.soap_client.device_actions = AsyncMock(return_value=["GetSiren"])

        with patch(
            "custom_components.hnap_device.config_flow.async_create_device",
            new_callable=AsyncMock,
            return_value=device,
        ):
            result = await validate_input(
                Mock(),
                {CONF_HOST: "h", CONF_USERNAME: "admin", CONF_PASSWORD: "secret"},
            )

        self.assertEqual(
            result[CONF_PLATFORMS], [Platform.BINARY_SENSOR, Platform.SIREN]
        )

    async def test_validate_input_maps_factory_type_error(self):
        with patch(
            "custom_components.hnap_device.config_flow.async_create_device",
            new_callable=AsyncMock,
            side_effect=TypeError("Unsupported device module types"),
        ):
            with self.assertRaises(InvalidDeviceType):
                await validate_input(
                    Mock(),
                    {
                        CONF_HOST: "device.local",
                        CONF_USERNAME: "admin",
                        CONF_PASSWORD: "secret",
                    },
                )

    async def test_validate_input_maps_aiohttp_errors(self):
        with patch(
            "custom_components.hnap_device.config_flow.async_create_device",
            new_callable=AsyncMock,
            side_effect=aiohttp.ClientError("device unavailable"),
        ):
            with self.assertRaises(CannotConnect):
                await validate_input(
                    Mock(),
                    {
                        CONF_HOST: "device.local",
                        CONF_USERNAME: "admin",
                        CONF_PASSWORD: "secret",
                    },
                )


def _settings(is_sounding=True):
    return hnap.SirenSettings(
        is_sounding=is_sounding,
        enabled=True,
        default_sound=hnap.SirenSound.DOOR_CHIME,
        volume=50,
        duration=30,
        supported_sounds=tuple(hnap.SirenSound),
    )


class TestCoordinatorPolling(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.coordinator = object.__new__(HNapCoordinator)
        self.coordinator.name = "Siren (device.local)"
        self.coordinator.device = object.__new__(hnap.Siren)
        self.coordinator.device.device_type = hnap.DeviceType.SIREN
        self.coordinator.connected = False
        self.coordinator._connection_issue_created = False

    async def test_awaits_device_poll(self):
        settings = _settings()
        self.coordinator.device.get_settings = AsyncMock(return_value=settings)

        result = await self.coordinator._async_update_data()

        self.assertEqual(result, {"siren": True, "siren_settings": settings})
        self.coordinator.device.get_settings.assert_awaited_once_with()
        self.assertTrue(self.coordinator.connected)

    async def test_retries_poll_once_on_same_device(self):
        device = self.coordinator.device
        device.get_settings = AsyncMock(
            side_effect=[aiohttp.ClientError("device unavailable"), _settings()]
        )
        self.coordinator.hass = Mock()
        self.coordinator.entry = SimpleNamespace(entry_id="entry", data={})

        with (
            patch(
                "custom_components.hnap_device.coordinator.async_create_issue"
            ) as create_issue,
            patch("custom_components.hnap_device.device.async_get_clientsession") as s,
        ):
            result = await self.coordinator._async_update_data()

        self.assertTrue(result["siren"])
        self.assertIs(self.coordinator.device, device)
        self.assertEqual(device.get_settings.await_count, 2)
        self.assertTrue(self.coordinator.connected)
        create_issue.assert_not_called()
        s.assert_not_called()

    async def test_reports_connection_loss_when_retry_fails(self):
        self.coordinator.device.get_settings = AsyncMock(
            side_effect=[
                aiohttp.ClientError("device unavailable"),
                hnap.MethodCallError("still unavailable"),
            ]
        )
        self.coordinator.hass = Mock()
        self.coordinator.entry = SimpleNamespace(entry_id="entry", data={})

        with (
            patch(
                "custom_components.hnap_device.coordinator.async_create_issue"
            ) as create_issue,
            self.assertRaises(UpdateFailed),
        ):
            await self.coordinator._async_update_data()

        self.assertFalse(self.coordinator.connected)
        self.assertTrue(self.coordinator._connection_issue_created)
        create_issue.assert_called_once()

    async def test_unreachable_error_describes_messageless_timeouts(self):
        self.coordinator.device.get_settings = AsyncMock(
            side_effect=[TimeoutError(), TimeoutError()]
        )
        self.coordinator.hass = Mock()
        self.coordinator.entry = SimpleNamespace(entry_id="entry", data={})

        with (
            patch("custom_components.hnap_device.coordinator.async_create_issue"),
            self.assertRaises(UpdateFailedUnreachable) as ctx,
        ):
            await self.coordinator._async_update_data()

        self.assertEqual(str(ctx.exception), "TimeoutError")


class TestCoordinatorName(unittest.TestCase):
    def test_name_identifies_model_and_host(self):
        entry = MagicMock(
            entry_id="e", title="DCH-S220", data={CONF_HOST: "siren.local"}
        )

        coordinator = HNapCoordinator(MagicMock(), entry, Mock())

        self.assertEqual(coordinator.name, "DCH-S220 (siren.local)")


class TestSetupNotReady(unittest.IsolatedAsyncioTestCase):
    async def test_first_refresh_failure_names_host_and_cause(self):
        entry = SimpleNamespace(
            entry_id="e",
            title="DCH-S220",
            data={CONF_HOST: "siren.local", CONF_PLATFORMS: []},
            runtime_data=None,
        )
        device = Mock()
        device.close = AsyncMock()
        device.get_info = AsyncMock(return_value={})
        not_ready = ConfigEntryNotReady()
        not_ready.__cause__ = UpdateFailedUnreachable("TimeoutError")
        coordinator = Mock()
        coordinator.async_config_entry_first_refresh = AsyncMock(side_effect=not_ready)

        with (
            patch(
                "custom_components.hnap_device.async_create_device",
                AsyncMock(return_value=device),
            ),
            patch(
                "custom_components.hnap_device._async_add_button_platform",
                AsyncMock(),
            ),
            patch(
                "custom_components.hnap_device.HNapCoordinator",
                return_value=coordinator,
            ),
            self.assertRaises(ConfigEntryNotReady) as ctx,
        ):
            await async_setup_entry(Mock(), entry)

        self.assertEqual(str(ctx.exception), "Cannot reach siren.local: TimeoutError")
        device.close.assert_awaited_once_with()


class TestDescribeError(unittest.TestCase):
    def test_includes_type_and_message(self):
        self.assertEqual(
            describe_error(aiohttp.ClientError("refused")), "ClientError: refused"
        )

    def test_falls_back_to_type_without_message(self):
        self.assertEqual(describe_error(TimeoutError()), "TimeoutError")


class TestServiceCall(unittest.IsolatedAsyncioTestCase):
    async def test_maps_errors_to_home_assistant_error(self):
        for err in (
            hnap.MethodCallError("boom"),
            hnap.AuthenticationError("bad"),
            TimeoutError(),
            aiohttp.ClientError(),
        ):
            with self.subTest(err=type(err).__name__):
                device = Mock()
                device.call = AsyncMock(side_effect=err)
                entry = SimpleNamespace(
                    entry_id="e",
                    title="Siren",
                    runtime_data=SimpleNamespace(device=device),
                )
                hass = Mock()
                hass.config_entries.async_entries.return_value = [entry]
                call = Mock()
                call.data = {"method": "GetSiren", "parameters": {}}
                call.return_response = False

                with (
                    patch(
                        "custom_components.hnap_device.service."
                        "async_extract_config_entry_ids",
                        AsyncMock(return_value={"e"}),
                    ),
                    self.assertRaises(HomeAssistantError),
                ):
                    await handle_service_call(hass, call)

    async def test_validate_input_ignores_failing_action_check(self):
        for err in (KeyError("SOAPActions"), aiohttp.ClientError(), TypeError()):
            with self.subTest(err=type(err).__name__):
                device = Mock()
                device.device_type = hnap.DeviceType.MOTION
                device.get_info = AsyncMock(
                    return_value={
                        "ModelName": "Device",
                        "DeviceMacId": "00:11:22:33:44:55",
                    }
                )
                device.close = AsyncMock()
                device.soap_client.device_actions = AsyncMock(side_effect=err)
                with patch(
                    "custom_components.hnap_device.config_flow.async_create_device",
                    new_callable=AsyncMock,
                    return_value=device,
                ):
                    result = await validate_input(
                        Mock(),
                        {CONF_HOST: "h", CONF_USERNAME: "a", CONF_PASSWORD: "p"},
                    )
                self.assertEqual(result[CONF_PLATFORMS], [Platform.BINARY_SENSOR])
                device.close.assert_awaited_once_with()


if __name__ == "__main__":
    unittest.main()
