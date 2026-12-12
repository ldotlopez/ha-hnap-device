"""Data coordinator for HNAP device integration."""

import logging
from dataclasses import dataclass
from datetime import timedelta

import aiohttp
import hnap
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers.issue_registry import (
    IssueSeverity,
    async_create_issue,
    async_delete_issue,
)
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

try:
    from homeassistant.helpers.update_coordinator import UpdateFailedUnreachable
except ImportError:  # Older Home Assistant: unavailability is logged as an error.
    UpdateFailedUnreachable = UpdateFailed

from .const import DOMAIN, ISSUE_CONNECTION_LOST

_LOGGER = logging.getLogger(__name__)
_CONNECTION_ERRORS = (
    hnap.MethodCallError,
    hnap.AuthenticationError,
    aiohttp.ClientError,
    OSError,
    TimeoutError,
)


def describe_error(err: BaseException) -> str:
    """Describe an error for logs; some (e.g. TimeoutError) have no message."""
    message = str(err)
    return f"{type(err).__name__}: {message}" if message else type(err).__name__


@dataclass
class HNapData:
    device_info: dict[str, str]
    coordinator: "HNapCoordinator"

    @property
    def device(self) -> hnap.Device:
        """Return the current device."""
        return self.coordinator.device


type HNapConfigEntry = ConfigEntry[HNapData]


class HNapCoordinator(DataUpdateCoordinator[dict[str, bool]]):
    config_entry: HNapConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: HNapConfigEntry, device: hnap.Device
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{entry.title} ({entry.data[CONF_HOST]})",
            update_interval=timedelta(seconds=30),
        )
        self.entry = entry
        self.device = device
        self.connected = False
        self._connection_issue_created = False

    async def _async_update_data(self) -> dict[str, bool]:
        try:
            data = await self._async_poll_device()
        except _CONNECTION_ERRORS as err:
            _LOGGER.debug(
                "%s: poll failed (%s); retrying once", self.name, describe_error(err)
            )
            try:
                data = await self._async_poll_device()
            except _CONNECTION_ERRORS as retry_err:
                self._async_mark_connection_lost(retry_err)
                raise UpdateFailedUnreachable(describe_error(retry_err)) from retry_err
            _LOGGER.debug("%s: poll succeeded on retry", self.name)

        if self._connection_issue_created:
            # The coordinator itself logs the recovery at info level.
            _LOGGER.debug("%s: connection restored; clearing repair issue", self.name)
            async_delete_issue(
                self.hass,
                DOMAIN,
                f"{ISSUE_CONNECTION_LOST}_{self.entry.entry_id}",
            )
            self._connection_issue_created = False
        self.connected = True
        return data

    async def _async_poll_device(self) -> dict[str, bool]:
        data: dict[str, bool] = {}
        if self.device.device_type == hnap.DeviceType.SIREN:
            data["siren"] = bool(await self.device.is_playing())
        if self.device.device_type == hnap.DeviceType.MOTION:
            data["motion"] = bool(await self.device.is_active())
        return data

    def _async_mark_connection_lost(self, err: Exception) -> None:
        # The coordinator itself logs the first failure once; this traces
        # every failed retry.
        _LOGGER.debug(
            "%s: retry failed (%s); device unavailable", self.name, describe_error(err)
        )
        self.connected = False
        self._connection_issue_created = True
        async_create_issue(
            self.hass,
            DOMAIN,
            f"{ISSUE_CONNECTION_LOST}_{self.entry.entry_id}",
            is_fixable=False,
            is_persistent=True,
            severity=IssueSeverity.WARNING,
            translation_key=ISSUE_CONNECTION_LOST,
        )
