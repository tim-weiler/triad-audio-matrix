"""Triad Audio Matrix Home Assistant integration."""

from dataclasses import dataclass
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_HOST, CONF_PORT, DEFAULT_PORT, DOMAIN
from .source_manager import TriadSourceManager
from .triad_matrix import TriadMatrixClient, TriadMatrixOutputChannel

_LOGGER = logging.getLogger(__name__)

PLATFORMS = ["media_player", "switch", "number"]


@dataclass
class TriadMatrixRuntime:
    """Shared runtime objects for a single Triad Audio Matrix config entry."""

    client: TriadMatrixClient
    channels: dict[int, TriadMatrixOutputChannel]
    source_manager: TriadSourceManager


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Triad Audio Matrix from a UI config entry."""
    hass.data.setdefault(DOMAIN, {})

    data = entry.data
    host = data[CONF_HOST]
    port = int(data.get(CONF_PORT, DEFAULT_PORT))
    zones = data.get("zones", [])
    sources = data.get("sources", [])

    client = TriadMatrixClient(host, port)
    channels = {
        int(zone["channel"]): TriadMatrixOutputChannel(
            host, port, int(zone["channel"]), client=client
        )
        for zone in zones
    }
    source_manager = TriadSourceManager(hass, sources)

    hass.data[DOMAIN][entry.entry_id] = TriadMatrixRuntime(
        client=client,
        channels=channels,
        source_manager=source_manager,
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok
