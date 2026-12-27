from homeassistant.components.switch import SwitchEntity
from homeassistant.helpers.device_registry import DeviceInfo
from .triad_matrix import TriadMatrixOutputChannel
from .const import DOMAIN, CONF_HOST, CONF_PORT

async def async_setup_entry(hass, config_entry, async_add_entities):
    data = config_entry.data
    host = data[CONF_HOST]
    port = data.get(CONF_PORT, 52000)
    zones = data.get("zones", [])
    
    entities = []

    for zone in zones:
        amp_channel = TriadMatrixOutputChannel(host, port, int(zone["channel"]))
        entities.append(TriadLoudnessSwitch(zone["name"], amp_channel))
        
    async_add_entities(entities)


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
        safe_name = str(self._zone_name).lower().replace(' ', '_').replace("'", '')
        return f"triad_matrix_{safe_name}_loudness"

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={("triad-audio-matrix", f"zone_{self._amp_channel.channel}")},
            name=str(self._zone_name),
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
