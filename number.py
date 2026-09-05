from homeassistant.components.number import NumberEntity
from homeassistant.helpers.device_registry import DeviceInfo
from .triad_matrix import TriadMatrixOutputChannel

EQ_PROPERTIES = [
    ("low_shelf_freq", "Low Shelf Freq", 20, 1000, 1),
    ("low_shelf_gain", "Low Shelf Gain", -24, 24, 1),
    ("low_shelf_q", "Low Shelf Q", 1, 10, 1),
    ("high_shelf_freq", "High Shelf Freq", 1000, 20000, 1),
    ("high_shelf_gain", "High Shelf Gain", -24, 24, 1),
    ("high_shelf_q", "High Shelf Q", 1, 10, 1),
    ("input_gain", "Input Gain", 0, 18, 1)
]

async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    if discovery_info is None:
        return

    domain_data = hass.data.get("triad-audio-matrix", {})
    host = domain_data.get("host")
    port = domain_data.get("port", 52000)
    
    channel = discovery_info.get("channel")
    
    # Add a fallback to ensure name is always a string
    name = discovery_info.get("name") or f"Zone {channel}"
    
    amp_channel = TriadMatrixOutputChannel(host, port, channel)
    
    entities = []
    for prop, eq_name, min_val, max_val, step in EQ_PROPERTIES:
        entities.append(TriadEQNumber(name, amp_channel, prop, eq_name, min_val, max_val, step))
        
    async_add_entities(entities)

class TriadEQNumber(NumberEntity):
    def __init__(self, zone_name, amp_channel: TriadMatrixOutputChannel, property_attr, eq_name, min_val, max_val, step):
        self._zone_name = zone_name
        self._name = f"{zone_name} {eq_name}"
        self._amp_channel = amp_channel
        self._property_attr = property_attr
        self._attr_native_min_value = min_val
        self._attr_native_max_value = max_val
        self._attr_native_step = step

    @property
    def name(self):
        return self._name

    @property
    def native_value(self):
        return getattr(self._amp_channel, self._property_attr, 0)

    async def async_set_native_value(self, value: float):
        setattr(self._amp_channel, self._property_attr, int(value))
        self.async_write_ha_state()

    @property
    def unique_id(self):
        """Return a unique ID for the entity registry."""
        # Cast to string to bulletproof against None values
        safe_name = str(self._zone_name).lower().replace(' ', '_')
        return f"triad_matrix_{safe_name}_{self._property_attr}"

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={("triad-audio-matrix", f"zone_{self._amp_channel.channel}")},
            name=str(self._zone_name),
            manufacturer="Triad",
            model="AMS 16x16 Audio Matrix",
            suggested_area=str(self._zone_name)
        )