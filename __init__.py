"""Triad Audio Matrix Home Assistant integration."""

from dataclasses import dataclass
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_HOST, CONF_PORT, DEFAULT_PORT, DOMAIN
from .source_manager import TriadSourceManager
from .triad_matrix import (
    TriadMatrixClient,
    TriadMatrixOutputChannel,
    parse_zone_channels,
)

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["media_player", "switch", "number"]


@dataclass
class TriadMatrixRuntime:
    """Shared runtime objects for a single Triad Audio Matrix config entry."""

    client: TriadMatrixClient
    channels: dict[int, TriadMatrixOutputChannel]
    source_manager: TriadSourceManager


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the integration when its config entry or options are updated."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Triad Audio Matrix from a UI config entry."""
    hass.data.setdefault(DOMAIN, {})

    data = entry.data
    host = data[CONF_HOST]
    port = int(data.get(CONF_PORT, DEFAULT_PORT))
    zones = data.get("zones", [])
    sources = data.get("sources", [])

    client = TriadMatrixClient(host, port)
    channels: dict[int, TriadMatrixOutputChannel] = {}
    for zone in zones:
        zone_channels = parse_zone_channels(zone)
        channels[zone_channels[0]] = TriadMatrixOutputChannel(
            host, port, zone_channels, client=client
        )

    source_manager = TriadSourceManager(hass, sources)

    hass.data[DOMAIN][entry.entry_id] = TriadMatrixRuntime(
        client=client,
        channels=channels,
        source_manager=source_manager,
    )

    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok
