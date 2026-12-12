"""Diagnostics for HNAP device integration."""

import dataclasses
from enum import Enum
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from .coordinator import HNapConfigEntry

TO_REDACT = {
    CONF_HOST,
    CONF_PASSWORD,
    CONF_USERNAME,
    "DeviceMacId",
    "DeviceName",
    "PresentationURL",
}


def _plain(value: Any) -> Any:
    """Make coordinator data (dataclasses, enums) JSON-friendly."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return _plain(dataclasses.asdict(value))
    if isinstance(value, Enum):
        return value.name.lower()
    if isinstance(value, dict):
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    return value


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: HNapConfigEntry
) -> dict[str, Any]:
    """Device settings and last poll, without credentials or identifiers."""
    data = entry.runtime_data
    coordinator = data.coordinator
    device_type = coordinator.device.device_type
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "device_type": device_type.value if device_type else None,
        "device_settings": async_redact_data(data.settings, TO_REDACT),
        "connected": coordinator.connected,
        "last_update_success": coordinator.last_update_success,
        "data": _plain(coordinator.data),
    }
