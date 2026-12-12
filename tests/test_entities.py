"""Tests for device info, siren defaults, the camera entity and diagnostics."""

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import aiohttp
import hnap
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.camera import CameraEntityFeature
from homeassistant.components.siren import ATTR_DURATION, ATTR_TONE, ATTR_VOLUME_LEVEL
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.hnap_device.binary_sensor import HNAPWater
from custom_components.hnap_device.camera import HNAPCamera
from custom_components.hnap_device.coordinator import HNapCoordinator
from custom_components.hnap_device.diagnostics import (
    _read_actions,
    async_get_config_entry_diagnostics,
)
from custom_components.hnap_device.entity import build_device_info
from custom_components.hnap_device.siren import HNAPSiren

# GetDeviceSettings from a DCH-S220 siren (MAC changed).
SIREN_SETTINGS = {
    "Type": "ConnectedHomeClient",
    "DeviceName": "DCH-S220",
    "VendorName": "D-Link",
    "ModelDescription": "D-Link Siren Alarm",
    "ModelName": "DCH-S220",
    "DeviceMacId": "90:8D:78:12:34:56",
    "FirmwareVersion": "1.23",
    "HardwareVersion": "A2",
    "PresentationURL": "http://dch.local",
    "ModuleTypes": ["Audio Renderer"],
}


def _siren_settings(**overrides):
    values = {
        "is_sounding": False,
        "enabled": True,
        "default_sound": hnap.SirenSound.DOOR_CHIME,
        "volume": 50,
        "duration": 30,
        "supported_sounds": (hnap.SirenSound.FIRE, hnap.SirenSound.BEEP),
    }
    values.update(overrides)
    return hnap.SirenSettings(**values)


class TestDeviceInfo(unittest.TestCase):
    def test_includes_merge_keys_and_versions(self):
        info = build_device_info(
            SIREN_SETTINGS, host="siren.local", serial_number="SN1"
        )

        # nmap, DHCP and router integrations match on the lowercase MAC.
        self.assertEqual(
            info["connections"], {(CONNECTION_NETWORK_MAC, "90:8d:78:12:34:56")}
        )
        self.assertEqual(info["identifiers"], {("mac", "90:8D:78:12:34:56")})
        self.assertEqual(info["manufacturer"], "D-Link")
        self.assertEqual(info["model"], "DCH-S220")
        self.assertEqual(info["sw_version"], "1.23")
        self.assertEqual(info["hw_version"], "A2")
        self.assertEqual(info["serial_number"], "SN1")
        self.assertEqual(info["configuration_url"], "http://siren.local")

    def test_omits_missing_values(self):
        settings = {
            k: v
            for k, v in SIREN_SETTINGS.items()
            if k not in ("FirmwareVersion", "HardwareVersion")
        }
        info = build_device_info(settings, host="siren.local")

        for key in ("sw_version", "hw_version", "serial_number"):
            self.assertNotIn(key, info)


def _siren(settings):
    siren = HNAPSiren.__new__(HNAPSiren)
    device = Mock()
    device.play = AsyncMock()
    siren.coordinator = SimpleNamespace(
        data={"siren": False, "siren_settings": settings},
        device=device,
        async_request_refresh=AsyncMock(),
    )
    return siren, device


class TestSiren(unittest.IsolatedAsyncioTestCase):
    async def test_turn_on_uses_device_defaults(self):
        siren, device = _siren(_siren_settings())

        await siren.async_turn_on()

        device.play.assert_awaited_once_with(
            sound=hnap.SirenSound.DOOR_CHIME, volume=50, duration=30
        )

    async def test_explicit_options_win(self):
        siren, device = _siren(_siren_settings())

        await siren.async_turn_on(
            **{ATTR_TONE: "fire", ATTR_VOLUME_LEVEL: 0.2, ATTR_DURATION: 5}
        )

        device.play.assert_awaited_once_with(
            sound=hnap.SirenSound.FIRE, volume=20, duration=5
        )

    async def test_falls_back_without_settings(self):
        siren, device = _siren(None)

        await siren.async_turn_on()

        device.play.assert_awaited_once_with(
            sound=hnap.SirenSound.POLICE, volume=100, duration=15
        )

    def test_available_tones_follow_device(self):
        siren, _ = _siren(_siren_settings())
        self.assertEqual(siren.available_tones, ["fire", "beep"])

        siren, _ = _siren(None)
        self.assertEqual(len(siren.available_tones), len(hnap.SirenSound))


class TestCamera(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.device = hnap.Camera(
            hnap.DeviceConfig(hostname="camera.local", password="secret")
        )
        coordinator = SimpleNamespace(
            device=self.device, name="DCS-935L (camera.local)"
        )
        self.camera = HNAPCamera(
            coordinator,
            unique_id="e-camera",
            device_info=build_device_info(SIREN_SETTINGS, host="camera.local"),
        )
        self.camera.hass = Mock()

    async def test_stream_source_is_rtsp(self):
        self.assertEqual(
            await self.camera.stream_source(),
            "rtsp://admin:secret@camera.local:554/play1.sdp",
        )
        self.assertEqual(self.camera.supported_features, CameraEntityFeature.STREAM)

    async def test_snapshot_uses_basic_auth_without_credentials_in_url(self):
        response = MagicMock()
        response.raise_for_status = Mock()
        response.read = AsyncMock(return_value=b"jpeg")
        session = Mock()
        session.get = MagicMock()
        session.get.return_value.__aenter__ = AsyncMock(return_value=response)
        session.get.return_value.__aexit__ = AsyncMock(return_value=False)

        with patch(
            "custom_components.hnap_device.camera.async_get_clientsession",
            return_value=session,
        ):
            image = await self.camera.async_camera_image()

        self.assertEqual(image, b"jpeg")
        url = session.get.call_args.args[0]
        self.assertEqual(url, "http://camera.local:80/image/jpeg.cgi")
        self.assertEqual(
            session.get.call_args.kwargs["auth"], aiohttp.BasicAuth("admin", "secret")
        )

    async def test_snapshot_failure_returns_none(self):
        session = Mock()
        session.get = Mock(side_effect=aiohttp.ClientError("refused"))

        with patch(
            "custom_components.hnap_device.camera.async_get_clientsession",
            return_value=session,
        ):
            self.assertIsNone(await self.camera.async_camera_image())


class TestCameraPolling(unittest.IsolatedAsyncioTestCase):
    async def test_camera_poll_checks_device(self):
        coordinator = object.__new__(HNapCoordinator)
        coordinator.name = "Camera (camera.local)"
        coordinator.device = Mock()
        coordinator.device.device_type = hnap.DeviceType.CAMERA
        coordinator.device.soap_client.device_info = AsyncMock(return_value={})
        coordinator.connected = False
        coordinator._connection_issue_created = False

        self.assertEqual(await coordinator._async_update_data(), {"camera": True})
        coordinator.device.soap_client.device_info.assert_awaited_once_with()


class TestWater(unittest.IsolatedAsyncioTestCase):
    def _coordinator(self):
        coordinator = object.__new__(HNapCoordinator)
        coordinator.name = "DCH-S160 (water.local)"
        coordinator.device = Mock()
        coordinator.device.device_type = hnap.DeviceType.WATER
        coordinator.connected = False
        coordinator._connection_issue_created = False
        return coordinator

    async def test_poll_reads_water_state(self):
        coordinator = self._coordinator()
        coordinator.device.is_active = AsyncMock(return_value=True)

        self.assertEqual(await coordinator._async_update_data(), {"water": True})

    async def test_unexpected_answer_is_not_read_as_dry(self):
        coordinator = self._coordinator()
        coordinator.device.is_active = AsyncMock(
            side_effect=hnap.MethodCallError("Unexpected water detector state")
        )
        coordinator._async_mark_connection_lost = Mock()

        with self.assertRaises(UpdateFailed):
            await coordinator._async_update_data()

    def test_entity_is_moisture_sensor(self):
        entity = object.__new__(HNAPWater)
        entity.coordinator = SimpleNamespace(data={"water": False})

        self.assertEqual(entity.device_class, BinarySensorDeviceClass.MOISTURE)
        self.assertIs(entity.is_on, False)


class TestDiagnostics(unittest.IsolatedAsyncioTestCase):
    async def test_redacts_credentials_and_identifiers(self):
        coordinator = SimpleNamespace(
            device=SimpleNamespace(
                device_type=hnap.DeviceType.SIREN,
                soap_client=SimpleNamespace(
                    device_actions=AsyncMock(
                        return_value=["Reboot", "GetModuleSOAPActions"]
                    ),
                    module_actions=AsyncMock(return_value="GetSirenAlarmSettings"),
                ),
            ),
            connected=True,
            last_update_success=True,
            data={"siren": False, "siren_settings": _siren_settings()},
        )
        entry = SimpleNamespace(
            data={
                CONF_HOST: "siren.local",
                CONF_USERNAME: "admin",
                CONF_PASSWORD: "secret",
                "platforms": ["siren"],
            },
            runtime_data=SimpleNamespace(
                coordinator=coordinator, settings=SIREN_SETTINGS
            ),
        )

        result = await async_get_config_entry_diagnostics(Mock(), entry)

        text = repr(result)
        for secret in ("secret", "siren.local", "90:8D:78:12:34:56", "dch.local"):
            self.assertNotIn(secret, text)
        self.assertEqual(result["device_type"], "siren")
        self.assertEqual(result["device_settings"]["ModelName"], "DCH-S220")
        self.assertEqual(
            result["data"]["siren_settings"]["default_sound"], "door_chime"
        )
        self.assertEqual(
            result["data"]["siren_settings"]["supported_sounds"], ["fire", "beep"]
        )
        self.assertEqual(
            result["actions"],
            {
                "device": ["GetModuleSOAPActions", "Reboot"],
                "modules": {"1": ["GetSirenAlarmSettings"]},
            },
        )
        entry.runtime_data.coordinator.device.soap_client.module_actions.assert_awaited_once_with(
            ModuleID="1"
        )

    async def test_actions_report_errors_instead_of_failing(self):
        device = SimpleNamespace(
            soap_client=SimpleNamespace(
                device_actions=AsyncMock(side_effect=TimeoutError())
            )
        )

        self.assertEqual(
            await _read_actions(device, ["Audio Renderer"]),
            {"error": "TimeoutError"},
        )

    async def test_modules_skipped_when_not_listed(self):
        soap_client = SimpleNamespace(
            device_actions=AsyncMock(return_value=["Reboot"]),
            module_actions=AsyncMock(),
        )

        result = await _read_actions(
            SimpleNamespace(soap_client=soap_client), ["Camera"]
        )

        self.assertEqual(result, {"device": ["Reboot"], "modules": {}})
        soap_client.module_actions.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
