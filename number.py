"""Triad Audio Matrix EQ number platform."""

from homeassistant.components.number import NumberEntity
from homeassistant.helpers.device_registry import DeviceInfo

from .const import DOMAIN
from .triad_matrix import TriadMatrixOutputChannel, parse_zone_channels

EQ_PROPERTIES = [
    ("bass", "Bass", -12, 12, 1),
    ("treble", "Treble", -12, 12, 1),
    # ("low_shelf_freq", "Low Shelf Freq", 20, 1000, 1),
    # ("low_shelf_gain", "Low Shelf Gain", -12, 12, 1),
    # ("low_shelf_q", "Low Shelf Q", 1, 10, 1),
    # ("high_shelf_freq", "High Shelf Freq", 1000, 20000, 1),
    # ("high_shelf_gain", "High Shelf Gain", -12, 12, 1),
    # ("high_shelf_q", "High Shelf Q", 1, 10, 1),
    # ("input_gain", "Input Gain", 0, 12, 1)  # input source only, not an output zone
]


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Set up Triad EQ number entities using shared zone channels."""
    runtime = hass.data[DOMAIN][config_entry.entry_id]
    zones = config_entry.data.get("zones", [])

    entities = []
    for zone in zones:
        amp_channel = runtime.channels[parse_zone_channels(zone)[0]]
        for prop, eq_name, min_val, max_val, step in EQ_PROPERTIES:
            entities.append(
                TriadEQNumber(
                    zone["name"], amp_channel, prop, eq_name, min_val, max_val, step
                )
            )

    async_add_entities(entities)


class TriadEQNumber(NumberEntity):
    """Generic NumberEntity for Triad Matrix EQ parameters."""

    def __init__(
        self,
        zone_name: str,
        amp_channel: TriadMatrixOutputChannel,
        property_attr: str,
        eq_name: str,
        min_val: int,
        max_val: int,
        step: int,
    ) -> None:
        self._zone_name = zone_name
        self._name = f"{zone_name} {eq_name}"
        self._amp_channel = amp_channel
        self._property_attr = property_attr

        self._attr_native_min_value = min_val
        self._attr_native_max_value = max_val
        self._attr_native_step = step

    @property
    def name(self) -> str:
        return self._name

    @property
    def native_value(self) -> int:
        return getattr(self._amp_channel, self._property_attr, 0)

    async def async_set_native_value(self, value: float) -> None:
        await self._amp_channel.async_set_eq_property(self._property_attr, int(value))
        self.async_write_ha_state()

    @property
    def unique_id(self) -> str:
        """Return a unique ID for the entity registry (preserved for backwards compatibility)."""
        safe_name = str(self._zone_name).lower().replace(" ", "_")
        return f"triad_matrix_{safe_name}_{self._property_attr}"

    @property
    def device_info(self) -> DeviceInfo:
        """Link this entity to the zone device."""
        return DeviceInfo(
            identifiers={(DOMAIN, f"zone_{self._amp_channel.channel}")},
            name=str(self._zone_name),
            manufacturer="Triad",
            model="AMS 16x16 Audio Matrix",
            suggested_area=str(self._zone_name),
        )
