""" triad-audio-matrix """

import logging
from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.components.media_player import (
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaPlayerDeviceClass,
    RepeatMode
)
from homeassistant.const import (
    STATE_ON,
    STATE_OFF
)
from homeassistant.helpers.event import async_track_state_change_event

from .triad_matrix import TriadMatrixOutputChannel
from .const import DOMAIN, CONF_HOST, CONF_PORT

_LOGGER = logging.getLogger(__name__)

SUPPORT_TRIAD_AMS = (
    MediaPlayerEntityFeature.VOLUME_SET
    | MediaPlayerEntityFeature.VOLUME_STEP
    | MediaPlayerEntityFeature.TURN_ON
    | MediaPlayerEntityFeature.TURN_OFF
    | MediaPlayerEntityFeature.SELECT_SOURCE
    | MediaPlayerEntityFeature.VOLUME_MUTE
    | MediaPlayerEntityFeature.NEXT_TRACK
    | MediaPlayerEntityFeature.PLAY
    | MediaPlayerEntityFeature.PAUSE
    | MediaPlayerEntityFeature.PLAY_MEDIA
    | MediaPlayerEntityFeature.STOP
    | MediaPlayerEntityFeature.PREVIOUS_TRACK
    | MediaPlayerEntityFeature.SEEK
    | MediaPlayerEntityFeature.SHUFFLE_SET
    | MediaPlayerEntityFeature.REPEAT_SET
)


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Set up the media player platform from the dynamic ConfigEntry."""
    data = config_entry.data
    host = data[CONF_HOST]
    port = data.get(CONF_PORT, 52000)
    zones = data.get("zones", [])
    sources = data.get("sources", [])
    
    entities = []
    for zone in zones:
        entities.append(
            TriadAudioMatrixMediaPlayer(
                hass, 
                zone["name"], 
                15, # Default volume
                host, 
                port, 
                int(zone["channel"]), 
                sources
            )
        )
    async_add_entities(entities)


class TriadAudioMatrixMediaPlayer(MediaPlayerEntity):

    def __init__(self, hass, name, on_volume, host, port, channel, source_list):
        self.hass = hass
        self._domain = DOMAIN
        self._name = name
        self._source = None
        self._source_list = source_list
        self._on_volume = on_volume / 100
        self._mute_volume = on_volume / 100
        self._state = STATE_OFF
        self._available = True
        self._muted = False
        self._unsub_tracker = None
        
        self._ampChannel = TriadMatrixOutputChannel(host, port, channel)

    async def async_will_remove_from_hass(self) -> None:
        """Run when entity will be removed from hass."""
        if self._unsub_tracker is not None:
            self._unsub_tracker()
            self._unsub_tracker = None

    @property
    def unique_id(self):
        """Return a unique ID for the entity registry."""
        safe_name = str(self._name).lower().replace(' ', '_').replace("'", "")
        return f"triad_matrix_{safe_name}"

    @property
    def device_class(self):
        """Return the class of this device."""
        return MediaPlayerDeviceClass.SPEAKER

    @property
    def device_info(self) -> DeviceInfo:
        """Return device information to link this entity to the zone device."""
        return DeviceInfo(
            identifiers={(DOMAIN, f"zone_{self._ampChannel.channel}")},
            name=str(self._name),
            manufacturer="Triad",
            model="AMS 16x16 Audio Matrix",
            suggested_area=str(self._name)
        )
        
    async def async_update(self):
        pass

    @property
    def should_poll(self):
        return False

    @property
    def icon(self) -> str | None:
        return "mdi:speaker"
    
    @property
    def is_volume_muted(self):
        return self._muted

    @property
    def name(self):
        return self._name

    @property
    def volume_level(self):
        """Volume level of the media player (0..1)."""
        return self._ampChannel.volume 

    @property
    def supported_features(self):
        return SUPPORT_TRIAD_AMS

    # ----------------------------------------------------------------------
    # Metadata & State Delegation
    # ----------------------------------------------------------------------

    def _get_source_state(self):
        """Helper to get state object of the currently assigned hardware player."""
        if self._source and self._source.get("media_player_id"):
            return self.hass.states.get(self._source["media_player_id"])
        return None

    @property
    def state(self):
        """Return the state of the device, mirroring the active source when turned on."""
        if self._state == STATE_ON:
            src_state = self._get_source_state()
            if src_state is not None:
                return src_state.state
        return self._state

    @property
    def media_content_type(self) -> str | None:
        src_state = self._get_source_state()
        return src_state.attributes.get("media_content_type") if src_state else None

    @property
    def media_title(self) -> str | None:
        src_state = self._get_source_state()
        return src_state.attributes.get("media_title") if src_state else None

    @property
    def media_artist(self) -> str | None:
        src_state = self._get_source_state()
        return src_state.attributes.get("media_artist") if src_state else None

    @property
    def media_album_name(self) -> str | None:
        src_state = self._get_source_state()
        return src_state.attributes.get("media_album_name") if src_state else None

    @property
    def media_duration(self) -> int | None:
        src_state = self._get_source_state()
        return src_state.attributes.get("media_duration") if src_state else None

    @property
    def media_position(self) -> int | None:
        src_state = self._get_source_state()
        return src_state.attributes.get("media_position") if src_state else None

    @property
    def media_position_updated_at(self):
        src_state = self._get_source_state()
        return src_state.attributes.get("media_position_updated_at") if src_state else None

    @property
    def entity_picture(self) -> str | None:
        src_state = self._get_source_state()
        return src_state.attributes.get("entity_picture") if src_state else None

    @property
    def media_image_url(self) -> str | None:
        src_state = self._get_source_state()
        return src_state.attributes.get("media_image_url") if src_state else None

    @property
    def media_image_remotely_accessible(self) -> bool:
        src_state = self._get_source_state()
        return bool(src_state.attributes.get("media_image_remotely_accessible", False)) if src_state else False

    @property
    def shuffle(self) -> bool | None:
        src_state = self._get_source_state()
        return src_state.attributes.get("shuffle") if src_state else None

    @property
    def repeat(self) -> RepeatMode | str | None:
        src_state = self._get_source_state()
        return src_state.attributes.get("repeat") if src_state else None

    @property
    def source(self):
        if self._source is None:
            return None
        return self._source["name"]

    @property
    def source_list(self):
        return [s["name"] for s in self._source_list]

    # ----------------------------------------------------------------------
    # Event Tracking for Underlying Player
    # ----------------------------------------------------------------------

    async def _async_source_state_changed(self, event):
        """Push an update when the underlying streamer changes tracks or state."""
        self.async_write_ha_state()

    # ----------------------------------------------------------------------
    # Transport Controls & Delegation
    # ----------------------------------------------------------------------

    def _get_available_source(self):
        """Find an unused hardware source by checking the HA state machine."""
        for s in self._source_list:
            player_id = s.get("media_player_id")
            if not player_id:
                continue
            
            state_obj = self.hass.states.get(player_id)
            if state_obj is None or state_obj.state not in [MediaPlayerState.PLAYING, MediaPlayerState.BUFFERING]:
                return s
        return None

    async def async_select_source(self, source):
        if self._unsub_tracker is not None:
            self._unsub_tracker()
            self._unsub_tracker = None

        if self._state != STATE_ON:
            await self.async_turn_on()

        for s in self._source_list:
            if s["name"] == source:
                self._source = s
                self._ampChannel.source = int(s["input"])

                if self._source.get("media_player_id"):
                    self._unsub_tracker = async_track_state_change_event(
                        self.hass,
                        [self._source["media_player_id"]],
                        self._async_source_state_changed
                    )
                break
        
        self.schedule_update_ha_state()

    async def async_play_media(self, media_type: str, media_id: str, **kwargs: Any) -> None:
        if self._state != STATE_ON:
            await self.async_turn_on()

        if self._source is None:
            available_source = self._get_available_source()
            if available_source:
                await self.async_select_source(available_source["name"])
            else:
                _LOGGER.warning("Triad Matrix: All hardware in use, defaulting to first source")
                available_source = self._source_list[0]
                await self.async_select_source(available_source["name"])                

        action_data = {
            "entity_id": self._source["media_player_id"],
            "media_content_id": media_id,
            "media_content_type": media_type
        }
            
        await self.hass.services.async_call('media_player', 'play_media', action_data)
        self.schedule_update_ha_state()

    async def async_media_play(self):
        if self._state != STATE_ON:
            await self.async_turn_on()

        if self._source is None:
            available_source = self._get_available_source()
            if available_source:
                await self.async_select_source(available_source["name"])

        if self._source is not None and self._source.get("media_player_id"):
            action_data = { "entity_id": self._source["media_player_id"] }
            await self.hass.services.async_call('media_player', 'media_play', action_data)
            self.schedule_update_ha_state()

    async def async_media_pause(self):
        if self._source is not None and self._source.get("media_player_id"):
            action_data = { "entity_id": self._source["media_player_id"] }
            await self.hass.services.async_call('media_player', 'media_pause', action_data)
            self.schedule_update_ha_state()

    async def async_media_stop(self):
        if self._source is not None and self._source.get("media_player_id"):
            action_data = { "entity_id": self._source["media_player_id"] }
            await self.hass.services.async_call('media_player', 'media_stop', action_data)
            self.schedule_update_ha_state()

    async def async_media_play_pause(self):
        if self._state != STATE_ON:
            await self.async_turn_on()

        if self._source is None:
            available_source = self._get_available_source()
            if available_source:
                await self.async_select_source(available_source["name"])

        if self._source is not None and self._source.get("media_player_id"):
            action_data = { "entity_id": self._source["media_player_id"] }
            await self.hass.services.async_call('media_player', 'media_play_pause', action_data)
            self.schedule_update_ha_state()

    async def async_media_next_track(self):
        if self._source is not None and self._source.get("media_player_id"):
            action_data = { "entity_id": self._source["media_player_id"] }
            await self.hass.services.async_call('media_player', 'media_next_track', action_data)
            self.schedule_update_ha_state()

    async def async_media_previous_track(self):
        if self._source is not None and self._source.get("media_player_id"):
            action_data = { "entity_id": self._source["media_player_id"] }
            await self.hass.services.async_call('media_player', 'media_previous_track', action_data)
            self.schedule_update_ha_state()

    async def async_media_seek(self, position):
        if self._source is not None and self._source.get("media_player_id"):
            action_data = {
                "entity_id": self._source["media_player_id"],
                "seek_position": position
            }
            await self.hass.services.async_call('media_player', 'media_seek', action_data)
            self.schedule_update_ha_state()

    async def async_set_shuffle(self, shuffle):
        if self._source is not None and self._source.get("media_player_id"):
            action_data = {
                "entity_id": self._source["media_player_id"],
                "shuffle": shuffle
            }
            await self.hass.services.async_call('media_player', 'shuffle_set', action_data)
            self.schedule_update_ha_state()

    async def async_set_repeat(self, repeat):
        if self._source is not None and self._source.get("media_player_id"):
            action_data = {
                "entity_id": self._source["media_player_id"],
                "repeat": repeat
            }
            await self.hass.services.async_call('media_player', 'repeat_set', action_data)
            self.schedule_update_ha_state()

    # ----------------------------------------------------------------------
    # Volume & Power Controls
    # ----------------------------------------------------------------------

    async def async_turn_on(self):
        self._ampChannel.volume = self._on_volume
        self._state = STATE_ON
        self.schedule_update_ha_state()

    async def async_turn_off(self):
        self._ampChannel.volume = 0
        self._ampChannel.source = 0

        if self._source is not None and self._source.get("media_player_id"):
            player_id = self._source["media_player_id"]
            entity = self.hass.states.get(player_id)
            if entity and entity.state in [MediaPlayerState.PLAYING, MediaPlayerState.PAUSED]:
                action_data = { "entity_id": player_id }
                await self.hass.services.async_call('media_player', 'media_stop', action_data)

        if self._unsub_tracker is not None:
            self._unsub_tracker()
            self._unsub_tracker = None

        self._source = None
        self._state = STATE_OFF
        self.schedule_update_ha_state()

    async def async_mute_volume(self, mute: bool) -> None:
        if mute:
            self._muted = True
            self._mute_volume = self._ampChannel.volume
            self._ampChannel.volume = 0
        else:
            self._muted = False
            self._ampChannel.volume = self._mute_volume
        self.schedule_update_ha_state()

    async def async_volume_up(self):
        self._ampChannel.volume = self._ampChannel.volume + 0.02
        self.schedule_update_ha_state()

    async def async_volume_down(self):
        self._ampChannel.volume = self._ampChannel.volume - 0.02
        self.schedule_update_ha_state()

    async def async_set_volume_level(self, volume):
        self._ampChannel.volume = volume
        self.schedule_update_ha_state()
