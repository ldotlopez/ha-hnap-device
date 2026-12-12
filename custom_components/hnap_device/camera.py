"""Camera for HNAP device integration."""

import logging

import aiohttp
import hnap
from homeassistant.components.camera import Camera, CameraEntityFeature
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import HNapConfigEntry, describe_error
from .entity import HNapEntity

_LOGGER = logging.getLogger(__name__)
_SNAPSHOT_TIMEOUT = aiohttp.ClientTimeout(total=10)


class HNAPCamera(HNapEntity, Camera):
    """Snapshots over HTTP and live view from the camera's RTSP stream.

    Verified on a DCS-935L: /image/jpeg.cgi returns a JPEG and
    rtsp://...:554/play1.sdp is H.264 1280x720 with AAC audio.
    """

    _attr_name = None
    _attr_supported_features = CameraEntityFeature.STREAM

    def __init__(self, *args, **kwargs):
        HNapEntity.__init__(self, *args, **kwargs)
        Camera.__init__(self)

    async def stream_source(self) -> str | None:
        return self.device.stream_url

    async def async_camera_image(
        self, width: int | None = None, height: int | None = None
    ) -> bytes | None:
        device = self.device
        url = f"{device.http_base_url}{hnap.Camera.DEFAULT_PICTURE_PATH}"
        try:
            async with async_get_clientsession(self.hass).get(
                url,
                auth=aiohttp.BasicAuth(device.config.username, device.config.password),
                timeout=_SNAPSHOT_TIMEOUT,
            ) as response:
                response.raise_for_status()
                return await response.read()
        except (aiohttp.ClientError, TimeoutError, OSError) as err:
            _LOGGER.debug(
                "%s: snapshot failed: %s", self.coordinator.name, describe_error(err)
            )
            return None


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: HNapConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    data = config_entry.runtime_data
    async_add_entities(
        [
            HNAPCamera(
                data.coordinator,
                unique_id=f"{config_entry.entry_id}-{Platform.CAMERA}",
                device_info=data.device_info,
            )
        ]
    )
