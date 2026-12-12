"""Diagnostics for HNAP device integration."""

import dataclasses
from enum import Enum
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from .coordinator import _CONNECTION_ERRORS, HNapConfigEntry, describe_error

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


def _as_list(value: Any) -> list[Any]:
    """HNAP lists with a single item come back as that item."""
    if value is None:
        return []
    return list(value) if isinstance(value, list) else [value]


async def _read_actions(device: Any, module_types: list[Any]) -> dict[str, Any]:
    """Actions the device and each of its modules list, to plan new features.

    One request for the device and one per module; read-only. A failure is
    reported in place, so diagnostics still download for an offline device.
    """
    soap_client = device.soap_client
    try:
        device_actions = await soap_client.device_actions()
    except _CONNECTION_ERRORS as err:
        return {"error": describe_error(err)}

    modules: dict[str, Any] = {}
    # Some devices (e.g. DCS-935L) do not list it and answer HTTP 400.
    if "GetModuleSOAPActions" in device_actions:
        for index in range(1, max(1, len(module_types)) + 1):
            module_id = str(index)
            try:
                modules[module_id] = _as_list(
                    await soap_client.module_actions(ModuleID=module_id)
                )
            except (*_CONNECTION_ERRORS, KeyError, TypeError) as err:
                modules[module_id] = {"error": describe_error(err)}
    return {"device": sorted(device_actions), "modules": modules}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: HNapConfigEntry
) -> dict[str, Any]:
    """Device settings, last poll and the actions the device lists.

    Credentials and identifiers are removed.
    """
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
        "actions": await _read_actions(
            coordinator.device, _as_list(data.settings.get("ModuleTypes"))
        ),
    }
