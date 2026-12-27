"""Triad Audio Matrix loudness switch platform."""

from homeassistant.components.switch import SwitchEntity
from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN
from .triad_matrix import TriadMatrixOutputChannel, parse_zone_channels


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Set up Triad loudness switch entities using shared zone channels."""
    runtime = hass.data[DOMAIN][config_entry.entry_id]
    zones = config_entry.data.get("zones", [])

    entities = [
        TriadLoudnessSwitch(
            zone["name"], runtime.channels[parse_zone_channels(zone)[0]]
        )
        for zone in zones
    ]
    async_add_entities(entities)


class TriadLoudnessSwitch(SwitchEntity):
    """Switch entity controlling Triad zone loudness."""

    def __init__(self, name: str, amp_channel: TriadMatrixOutputChannel) -> None:
        self._zone_name = name
        self._name = f"{name} Loudness"
        self._amp_channel = amp_channel

    @property
    def name(self) -> str:
        return self._name

    @property
    def unique_id(self) -> str:
        """Return a unique ID for the entity registry."""
        safe_name = str(self._zone_name).lower().replace(" ", "_").replace("'", "")
        return f"triad_matrix_{safe_name}_loudness"

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, f"zone_{self._amp_channel.channel}")},
            name=str(self._zone_name),
            manufacturer="Triad",
            model="AMS 16x16 Audio Matrix",
            suggested_area=self._zone_name,
        )

    @property
    def is_on(self) -> bool:
        return self._amp_channel.loudness

    async def async_turn_on(self, **kwargs) -> None:
        await self._amp_channel.async_set_loudness(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs) -> None:
        await self._amp_channel.async_set_loudness(False)
        self.async_write_ha_state()
