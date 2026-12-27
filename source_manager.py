"""Shared source allocation and ownership manager for Triad Audio Matrix zones."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Callable, Awaitable

from homeassistant.components.media_player import MediaPlayerState
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.exceptions import HomeAssistantError

from .const import SOURCE_RESERVATION_SECONDS

_LOGGER = logging.getLogger(__name__)

_ACTIVE_STATES = {MediaPlayerState.PLAYING, MediaPlayerState.BUFFERING}
_UNAVAILABLE_STATES = {None, STATE_UNAVAILABLE, STATE_UNKNOWN}


class TriadSourceManager:
    """Coordinates exclusive allocation of physical matrix inputs across zones.

    Prevents:
    - Multiple zones grabbing the same output during async play_media startup latency
    - Stealing paused outputs while free outputs exist
    - Stale idle zones bleeding audio when their previous output is reassigned
    - Stopping a shared output when another zone is still listening to it
    """

    def __init__(
        self,
        hass: Any,
        sources: list[dict[str, Any]],
        reservation_seconds: float = SOURCE_RESERVATION_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._hass = hass
        self._sources = list(sources)
        self._reservation_seconds = reservation_seconds
        self._clock = clock
        self._lock = asyncio.Lock()

        # zone_channel -> zone entity (must implement async_detach_source(turn_off_amp: bool))
        self._zones: dict[int, Any] = {}
        # zone_channel -> source dict
        self._zone_source: dict[int, dict[str, Any]] = {}
        # source_name -> monotonic expiry timestamp
        self._reserved_until: dict[str, float] = {}
        # source_name -> monotonic last-used timestamp (for LRU paused reclamation)
        self._last_used: dict[str, float] = {}

    @property
    def sources(self) -> list[dict[str, Any]]:
        return self._sources

    def register_zone(self, channel: int, zone: Any) -> None:
        """Register a zone entity with the manager."""
        self._zones[channel] = zone

    def unregister_zone(self, channel: int) -> None:
        """Unregister a zone entity and clear its allocation record."""
        self._zones.pop(channel, None)
        old_source = self._zone_source.pop(channel, None)
        if old_source is not None and not self._owners_of(old_source["name"]):
            self._reserved_until.pop(old_source["name"], None)

    def _owners_of(self, source_name: str, exclude_channel: int | None = None) -> list[int]:
        return [
            ch
            for ch, src in self._zone_source.items()
            if src["name"] == source_name and ch != exclude_channel
        ]

    def _get_player_state(self, source: dict[str, Any]) -> str | None:
        player_id = source.get("media_player_id")
        if not player_id:
            return None
        state_obj = self._hass.states.get(player_id)
        return state_obj.state if state_obj is not None else None

    def _is_available(self, state: str | None) -> bool:
        return state not in _UNAVAILABLE_STATES

    def _is_reserved(self, source_name: str) -> bool:
        return self._clock() < self._reserved_until.get(source_name, 0.0)

    def _mark_allocated(self, channel: int, source: dict[str, Any]) -> None:
        now = self._clock()
        self._zone_source[channel] = source
        self._reserved_until[source["name"]] = now + self._reservation_seconds
        self._last_used[source["name"]] = now

    async def _detach_other_zones(self, source_name: str, exclude_channel: int) -> None:
        """Disconnect any other zones still routed to source_name so audio never bleeds."""
        other_channels = self._owners_of(source_name, exclude_channel=exclude_channel)
        for ch in other_channels:
            self._zone_source.pop(ch, None)
            zone = self._zones.get(ch)
            if zone is not None:
                _LOGGER.debug(
                    "Disconnecting idle/reclaimed zone channel %s from '%s'",
                    ch,
                    source_name,
                )
                await zone.async_detach_source(turn_off_amp=True)

    async def async_select_source(self, channel: int, source: dict[str, Any]) -> None:
        """Record an explicit manual source selection (allows intentional sharing)."""
        async with self._lock:
            old_source = self._zone_source.get(channel)
            self._zone_source[channel] = source
            self._last_used[source["name"]] = self._clock()
            if (
                old_source is not None
                and old_source["name"] != source["name"]
                and not self._owners_of(old_source["name"])
            ):
                self._reserved_until.pop(old_source["name"], None)

    async def async_acquire_source(
        self,
        channel: int,
        on_selected: Callable[[dict[str, Any]], Awaitable[None]],
    ) -> dict[str, Any]:
        """Acquire an exclusive hardware output for a zone about to play media.

        Calls ``on_selected(source)`` while holding the allocation lock if the zone
        needs to be routed to a new source, ensuring concurrent callers cannot pick
        the same output before routing + reservation completes.
        """
        async with self._lock:
            current = self._zone_source.get(channel)
            if current is not None:
                other_owners = self._owners_of(current["name"], exclude_channel=channel)
                current_state = self._get_player_state(current)
                if not other_owners and self._is_available(current_state):
                    self._mark_allocated(channel, current)
                    return current
                # Release stale/shared/unavailable source before picking a fresh one
                self._zone_source.pop(channel, None)

            # Priority 1: Completely unowned, unreserved, available, and idle/off
            for src in self._sources:
                name = src["name"]
                state = self._get_player_state(src)
                if not self._is_available(state):
                    continue
                if self._owners_of(name, exclude_channel=channel):
                    continue
                if self._is_reserved(name):
                    continue
                if state in _ACTIVE_STATES or state == MediaPlayerState.PAUSED:
                    continue
                self._mark_allocated(channel, src)
                await on_selected(src)
                return src

            # Priority 2: Reclaim an idle/off output still held by an idle zone
            idle_candidates: list[dict[str, Any]] = []
            for src in self._sources:
                name = src["name"]
                state = self._get_player_state(src)
                if not self._is_available(state):
                    continue
                if self._is_reserved(name):
                    continue
                if state in _ACTIVE_STATES or state == MediaPlayerState.PAUSED:
                    continue
                idle_candidates.append(src)

            if idle_candidates:
                # Reclaim the least-recently-used idle output first
                chosen = min(
                    idle_candidates,
                    key=lambda s: self._last_used.get(s["name"], 0.0),
                )
                await self._detach_other_zones(chosen["name"], exclude_channel=channel)
                self._mark_allocated(channel, chosen)
                await on_selected(chosen)
                return chosen

            # Priority 3: Reclaim the least-recently-used PAUSED output (after disconnecting it)
            paused_candidates: list[dict[str, Any]] = []
            for src in self._sources:
                name = src["name"]
                state = self._get_player_state(src)
                if not self._is_available(state):
                    continue
                if self._is_reserved(name):
                    continue
                if state == MediaPlayerState.PAUSED:
                    paused_candidates.append(src)

            if paused_candidates:
                chosen = min(
                    paused_candidates,
                    key=lambda s: self._last_used.get(s["name"], 0.0),
                )
                _LOGGER.info(
                    "Triad Matrix: All outputs assigned; reclaiming paused output '%s' for channel %s",
                    chosen["name"],
                    channel,
                )
                await self._detach_other_zones(chosen["name"], exclude_channel=channel)
                self._mark_allocated(channel, chosen)
                await on_selected(chosen)
                return chosen

            _LOGGER.warning(
                "Triad Matrix: All audio outputs are currently playing or reserved; "
                "cannot allocate output for zone channel %s",
                channel,
            )
            raise HomeAssistantError(
                "All Triad audio matrix outputs are currently in use."
            )

    async def async_release_zone(self, channel: int) -> tuple[dict[str, Any] | None, bool]:
        """Release a zone's ownership of its current source.

        Returns ``(released_source, is_last_owner)`` so the caller knows whether it is
        safe to stop the underlying hardware player.
        """
        async with self._lock:
            old_source = self._zone_source.pop(channel, None)
            if old_source is None:
                return None, False
            remaining = self._owners_of(old_source["name"])
            is_last_owner = len(remaining) == 0
            if is_last_owner:
                self._reserved_until.pop(old_source["name"], None)
            return old_source, is_last_owner

    async def async_can_stop_source(self, channel: int, source_name: str) -> bool:
        """Return True if no other zone is using ``source_name`` and clear its reservation."""
        async with self._lock:
            other_owners = self._owners_of(source_name, exclude_channel=channel)
            if not other_owners:
                self._reserved_until.pop(source_name, None)
                return True
            return False
