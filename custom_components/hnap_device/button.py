"""Reboot button for HNAP device integration."""

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.const import EntityCategory, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import _CONNECTION_ERRORS, HNapConfigEntry, describe_error
from .entity import HNapEntity


class HNapRebootButton(HNapEntity, ButtonEntity):
    _attr_device_class = ButtonDeviceClass.RESTART
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "reboot"

    @property
    def available(self) -> bool:
        """Remain available so a misbehaving device can still be restarted."""
        return True

    async def async_press(self) -> None:
        try:
            await self.device.reboot()
        except _CONNECTION_ERRORS as err:
            raise HomeAssistantError(
                f"Could not reboot {self.coordinator.name}: {describe_error(err)}"
            ) from err


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: HNapConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    data = config_entry.runtime_data
    async_add_entities(
        [
            HNapRebootButton(
                data.coordinator,
                unique_id=f"{config_entry.entry_id}-{Platform.BUTTON}",
                device_info=data.device_info,
            )
        ]
    )
