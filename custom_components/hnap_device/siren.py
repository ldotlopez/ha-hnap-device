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
# along with this program; if not, write to the Free Software
# Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301,
# USA.


"""Siren sensor for HNAP device integration."""

from typing import Any

import hnap
from homeassistant.components.siren import (
    ATTR_DURATION,
    ATTR_TONE,
    ATTR_VOLUME_LEVEL,
    SirenEntity,
    SirenEntityFeature,
)
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DEFAULT_SIREN_DURATION, DEFAULT_SIREN_TONE, DEFAULT_SIREN_VOLUME
from .coordinator import HNapConfigEntry
from .entity import HNapEntity


def _tone_name(sound: hnap.SirenSound) -> str:
    return sound.name.lower().replace("_", "-")


class HNAPSiren(HNapEntity, SirenEntity):
    _attr_supported_features = (
        SirenEntityFeature.TURN_ON
        | SirenEntityFeature.TURN_OFF
        | SirenEntityFeature.TONES
        | SirenEntityFeature.DURATION
        | SirenEntityFeature.VOLUME_SET
    )

    @property
    def _settings(self) -> hnap.SirenSettings | None:
        return (self.coordinator.data or {}).get("siren_settings")

    @property
    def available_tones(self) -> list[str]:
        """Tones the device reports, or every known tone if it does not."""
        sounds = (self._settings and self._settings.supported_sounds) or tuple(
            hnap.SirenSound
        )
        return [_tone_name(sound) for sound in sounds]

    @property
    def is_on(self) -> bool | None:
        return (self.coordinator.data or {}).get("siren")

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Play; unset options use the defaults configured on the device."""
        settings = self._settings
        tone = kwargs.get(ATTR_TONE) or (
            _tone_name(settings.default_sound)
            if settings and settings.default_sound
            else DEFAULT_SIREN_TONE
        )
        volume = (
            int(kwargs[ATTR_VOLUME_LEVEL] * 100)
            if kwargs.get(ATTR_VOLUME_LEVEL) is not None
            else (settings and settings.volume) or int(DEFAULT_SIREN_VOLUME * 100)
        )
        duration = kwargs.get(ATTR_DURATION) or (
            (settings and settings.duration) or DEFAULT_SIREN_DURATION
        )
        await self.device.play(
            sound=hnap.SirenSound.fromstring(tone), volume=volume, duration=duration
        )
        await self.coordinator.async_request_refresh()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.device.stop()
        await self.coordinator.async_request_refresh()


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: HNapConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    data = config_entry.runtime_data
    async_add_entities(
        [
            HNAPSiren(
                data.coordinator,
                unique_id=f"{config_entry.entry_id}-{Platform.SIREN}",
                device_info=data.device_info,
            )
        ]
    )
