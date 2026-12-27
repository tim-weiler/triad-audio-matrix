"""Triad Audio Matrix media player platform."""

import logging
from typing import Any

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    RepeatMode,
)
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_track_state_change_event

from .const import DEFAULT_ON_VOLUME, DOMAIN
from .source_manager import TriadSourceManager
from .triad_matrix import TriadMatrixOutputChannel, parse_zone_channels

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
    runtime = hass.data[DOMAIN][config_entry.entry_id]
    zones = config_entry.data.get("zones", [])
    sources = config_entry.data.get("sources", [])

    entities = []
    for zone in zones:
        primary_channel = parse_zone_channels(zone)[0]
        entities.append(
            TriadAudioMatrixMediaPlayer(
                hass=hass,
                name=zone["name"],
                on_volume=DEFAULT_ON_VOLUME,
                amp_channel=runtime.channels[primary_channel],
                source_list=sources,
                source_manager=runtime.source_manager,
            )
        )
    async_add_entities(entities)


class TriadAudioMatrixMediaPlayer(MediaPlayerEntity):
    """Media player entity for a single Triad Audio Matrix output zone."""

    def __init__(
        self,
        hass,
        name: str,
        on_volume: float,
        amp_channel: TriadMatrixOutputChannel,
        source_list: list[dict[str, Any]],
        source_manager: TriadSourceManager,
    ) -> None:
        self.hass = hass
        self._domain = DOMAIN
        self._name = name
        self._source: dict[str, Any] | None = None
        self._source_list = source_list
        self._source_manager = source_manager
        self._on_volume = on_volume / 100
        self._mute_volume = on_volume / 100
        self._state = STATE_OFF
        self._available = True
        self._muted = False
        self._unsub_tracker = None
        self._ampChannel = amp_channel

        self._source_manager.register_zone(self._ampChannel.channel, self)

    async def async_will_remove_from_hass(self) -> None:
        """Run when entity will be removed from hass."""
        self._clear_source_tracker()
        self._source_manager.unregister_zone(self._ampChannel.channel)

    def _clear_source_tracker(self) -> None:
        if self._unsub_tracker is not None:
            self._unsub_tracker()
            self._unsub_tracker = None

    def _subscribe_source_tracker(self, player_id: str | None) -> None:
        self._clear_source_tracker()
        if player_id:
            self._unsub_tracker = async_track_state_change_event(
                self.hass,
                [player_id],
                self._async_source_state_changed,
            )

    @property
    def channel(self) -> int:
        return self._ampChannel.channel

    @property
    def unique_id(self) -> str:
        """Return a unique ID for the entity registry."""
        safe_name = str(self._name).lower().replace(" ", "_").replace("'", "")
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
            suggested_area=str(self._name),
        )

    async def async_update(self):
        pass

    @property
    def should_poll(self) -> bool:
        return False

    @property
    def icon(self) -> str | None:
        return "mdi:speaker"

    @property
    def is_volume_muted(self) -> bool:
        return self._muted

    @property
    def name(self) -> str:
        return self._name

    @property
    def volume_level(self) -> float:
        """Volume level of the media player (0..1)."""
        return self._ampChannel.volume

    @property
    def supported_features(self):
        return SUPPORT_TRIAD_AMS

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose physical Triad matrix output channel(s) controlled by this zone."""
        return {"matrix_channels": list(self._ampChannel.channels)}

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
        return (
            bool(src_state.attributes.get("media_image_remotely_accessible", False))
            if src_state
            else False
        )

    @property
    def shuffle(self) -> bool | None:
        src_state = self._get_source_state()
        return src_state.attributes.get("shuffle") if src_state else None

    @property
    def repeat(self) -> RepeatMode | str | None:
        src_state = self._get_source_state()
        return src_state.attributes.get("repeat") if src_state else None

    @property
    def source(self) -> str | None:
        if self._source is None:
            return None
        return self._source["name"]

    @property
    def source_list(self) -> list[str]:
        return [s["name"] for s in self._source_list]

    # ----------------------------------------------------------------------
    # Event Tracking & Source Routing
    # ----------------------------------------------------------------------

    async def _async_source_state_changed(self, event) -> None:
        """Push an update when the underlying streamer changes tracks or state."""
        self.async_write_ha_state()

    async def _async_route_to_source(self, source_dict: dict[str, Any]) -> None:
        """Route this zone's matrix channel to ``source_dict`` and track its state."""
        if self._state != STATE_ON:
            await self.async_turn_on()

        self._source = source_dict
        await self._ampChannel.async_set_source(int(source_dict["input"]))
        self._subscribe_source_tracker(source_dict.get("media_player_id"))
        self.async_write_ha_state()

    async def async_detach_source(self, turn_off_amp: bool = True) -> None:
        """Detach this zone from its source (called when an idle/paused output is reclaimed)."""
        self._clear_source_tracker()
        self._source = None
        if turn_off_amp:
            await self._ampChannel.async_set_volume(0.0)
            await self._ampChannel.async_set_source(0)
            self._muted = False
            self._state = STATE_OFF
        self.async_write_ha_state()

    async def async_select_source(self, source: str) -> None:
        """Manually route this zone to a named matrix input."""
        for src in self._source_list:
            if src["name"] == source:
                await self._source_manager.async_select_source(self._ampChannel.channel, src)
                await self._async_route_to_source(src)
                return
        _LOGGER.warning("Triad Matrix: Unknown source '%s' for zone '%s'", source, self._name)

    # ----------------------------------------------------------------------
    # Transport Controls & Delegation
    # ----------------------------------------------------------------------

    async def async_play_media(
        self, media_type: str, media_id: str, **kwargs: Any
    ) -> None:
        source = await self._source_manager.async_acquire_source(
            self._ampChannel.channel,
            self._async_route_to_source,
        )

        # Ensure amp is powered on and routed even if reusing an exclusively owned source
        if self._state != STATE_ON or self._source != source:
            await self._async_route_to_source(source)

        action_data: dict[str, Any] = {
            "entity_id": source["media_player_id"],
            "media_content_id": media_id,
            "media_content_type": media_type,
        }
        for key in ("enqueue", "announce", "extra"):
            if key in kwargs and kwargs[key] is not None:
                action_data[key] = kwargs[key]

        await self.hass.services.async_call("media_player", "play_media", action_data)
        self.async_write_ha_state()

    async def async_media_play(self) -> None:
        source = await self._source_manager.async_acquire_source(
            self._ampChannel.channel,
            self._async_route_to_source,
        )
        if self._state != STATE_ON or self._source != source:
            await self._async_route_to_source(source)

        if source.get("media_player_id"):
            await self.hass.services.async_call(
                "media_player",
                "media_play",
                {"entity_id": source["media_player_id"]},
            )
            self.async_write_ha_state()

    async def async_media_pause(self) -> None:
        if self._source is not None and self._source.get("media_player_id"):
            await self.hass.services.async_call(
                "media_player",
                "media_pause",
                {"entity_id": self._source["media_player_id"]},
            )
            self.async_write_ha_state()

    async def async_media_stop(self) -> None:
        if self._source is not None and self._source.get("media_player_id"):
            can_stop = await self._source_manager.async_can_stop_source(
                self._ampChannel.channel,
                self._source["name"],
            )
            if can_stop:
                await self.hass.services.async_call(
                    "media_player",
                    "media_stop",
                    {"entity_id": self._source["media_player_id"]},
                )
            else:
                # Another zone is sharing this source: detach only this zone instead of stopping others
                await self._source_manager.async_release_zone(self._ampChannel.channel)
                await self.async_detach_source(turn_off_amp=True)
            self.async_write_ha_state()

    async def async_media_play_pause(self) -> None:
        if self._source is None or self._state != STATE_ON:
            source = await self._source_manager.async_acquire_source(
                self._ampChannel.channel,
                self._async_route_to_source,
            )
            if self._state != STATE_ON or self._source != source:
                await self._async_route_to_source(source)

        if self._source is not None and self._source.get("media_player_id"):
            await self.hass.services.async_call(
                "media_player",
                "media_play_pause",
                {"entity_id": self._source["media_player_id"]},
            )
            self.async_write_ha_state()

    async def async_media_next_track(self) -> None:
        if self._source is not None and self._source.get("media_player_id"):
            await self.hass.services.async_call(
                "media_player",
                "media_next_track",
                {"entity_id": self._source["media_player_id"]},
            )
            self.async_write_ha_state()

    async def async_media_previous_track(self) -> None:
        if self._source is not None and self._source.get("media_player_id"):
            await self.hass.services.async_call(
                "media_player",
                "media_previous_track",
                {"entity_id": self._source["media_player_id"]},
            )
            self.async_write_ha_state()

    async def async_media_seek(self, position) -> None:
        if self._source is not None and self._source.get("media_player_id"):
            await self.hass.services.async_call(
                "media_player",
                "media_seek",
                {
                    "entity_id": self._source["media_player_id"],
                    "seek_position": position,
                },
            )
            self.async_write_ha_state()

    async def async_set_shuffle(self, shuffle: bool) -> None:
        if self._source is not None and self._source.get("media_player_id"):
            await self.hass.services.async_call(
                "media_player",
                "shuffle_set",
                {
                    "entity_id": self._source["media_player_id"],
                    "shuffle": shuffle,
                },
            )
            self.async_write_ha_state()

    async def async_set_repeat(self, repeat: RepeatMode) -> None:
        if self._source is not None and self._source.get("media_player_id"):
            await self.hass.services.async_call(
                "media_player",
                "repeat_set",
                {
                    "entity_id": self._source["media_player_id"],
                    "repeat": repeat,
                },
            )
            self.async_write_ha_state()

    # ----------------------------------------------------------------------
    # Volume & Power Controls
    # ----------------------------------------------------------------------

    async def async_turn_on(self) -> None:
        if self._state != STATE_ON:
            await self._ampChannel.async_set_volume(self._on_volume)
            self._muted = False
            self._state = STATE_ON
            self.async_write_ha_state()

    async def async_turn_off(self) -> None:
        await self._ampChannel.async_set_volume(0.0)
        await self._ampChannel.async_set_source(0)

        released_source, is_last_owner = await self._source_manager.async_release_zone(
            self._ampChannel.channel
        )
        source_to_check = released_source or self._source

        if is_last_owner and source_to_check and source_to_check.get("media_player_id"):
            player_id = source_to_check["media_player_id"]
            entity = self.hass.states.get(player_id)
            if entity and entity.state in (
                MediaPlayerState.PLAYING,
                MediaPlayerState.PAUSED,
                MediaPlayerState.BUFFERING,
            ):
                await self.hass.services.async_call(
                    "media_player",
                    "media_stop",
                    {"entity_id": player_id},
                )

        self._clear_source_tracker()
        self._source = None
        self._muted = False
        self._state = STATE_OFF
        self.async_write_ha_state()

    async def async_mute_volume(self, mute: bool) -> None:
        if mute:
            self._muted = True
            self._mute_volume = self._ampChannel.volume
            await self._ampChannel.async_set_volume(0.0)
        else:
            self._muted = False
            await self._ampChannel.async_set_volume(self._mute_volume)
        self.async_write_ha_state()

    async def async_volume_up(self) -> None:
        new_vol = min(1.0, self._ampChannel.volume + 0.02)
        self._muted = False
        await self._ampChannel.async_set_volume(new_vol)
        self.async_write_ha_state()

    async def async_volume_down(self) -> None:
        new_vol = max(0.0, self._ampChannel.volume - 0.02)
        await self._ampChannel.async_set_volume(new_vol)
        self.async_write_ha_state()

    async def async_set_volume_level(self, volume: float) -> None:
        clamped = max(0.0, min(1.0, float(volume)))
        if clamped > 0:
            self._muted = False
        await self._ampChannel.async_set_volume(clamped)
        self.async_write_ha_state()
