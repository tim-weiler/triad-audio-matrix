from homeassistant.components.switch import SwitchEntity
from homeassistant.helpers.device_registry import DeviceInfo
from .triad_matrix import TriadMatrixOutputChannel

async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    if discovery_info is None:
        return

    domain_data = hass.data.get("triad-audio-matrix", {})
    host = domain_data.get("host")
    port = domain_data.get("port", 52000)
    
    name = discovery_info.get("name")
    channel = discovery_info.get("channel")
    
    amp_channel = TriadMatrixOutputChannel(host, port, channel)
    async_add_entities([TriadLoudnessSwitch(name, amp_channel)])

class TriadLoudnessSwitch(SwitchEntity):
    def __init__(self, name, amp_channel: TriadMatrixOutputChannel):
        self._zone_name = name
        self._name = f"{name} Loudness"
        self._amp_channel = amp_channel

    @property
    def name(self):
        return self._name

    @property
    def unique_id(self):
        """Return a unique ID for the entity registry."""
        # Cast to string to bulletproof against None values
        safe_name = str(self._zone_name).lower().replace(' ', '_')
        return f"triad_matrix_{safe_name}_loudness"

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={("triad-audio-matrix", f"zone_{self._amp_channel.channel}")},
            name=self._zone_name,
            manufacturer="Triad",
            model="AMS 16x16 Audio Matrix",
            suggested_area=self._zone_name
        )

    @property
    def is_on(self):
        return self._amp_channel.loudness

    async def async_turn_on(self, **kwargs):
        self._amp_channel.loudness = True
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs):
        self._amp_channel.loudness = False
        self.async_write_ha_state()