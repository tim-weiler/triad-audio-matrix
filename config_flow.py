"""Config flow and options flow for Triad Audio Matrix."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback

from .const import CONF_HOST, CONF_PORT, DEFAULT_PORT, DOMAIN
from .triad_matrix import normalize_channels, parse_zone_channels


def parse_channels_input(raw: str | int) -> list[int]:
    """Parse a channel string such as '4' or '4, 1' into a deduplicated list of ints (1..16)."""
    if isinstance(raw, int):
        return list(normalize_channels(raw))
    tokens = [tok for tok in re.split(r"[\s,]+", str(raw).strip()) if tok]
    if not tokens:
        raise ValueError("Empty channel list")
    parsed = [int(tok) for tok in tokens]
    return list(normalize_channels(parsed))


def format_channels_input(zone: dict[str, Any]) -> str:
    """Format a zone's channels as a comma-separated string for UI forms."""
    return ", ".join(str(ch) for ch in parse_zone_channels(zone))


class TriadAudioMatrixConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Initial UI setup flow for Triad Audio Matrix."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize variables to hold data between steps."""
        self.matrix_config: dict[str, Any] = {}
        self.zones: list[dict[str, Any]] = []
        self.sources: list[dict[str, Any]] = []

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Return the options flow handler."""
        return TriadAudioMatrixOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        """Step 1: Setup Host and Port."""
        if user_input is not None:
            self.matrix_config.update(user_input)
            return await self.async_step_zone()

        data_schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_PORT, default=DEFAULT_PORT): int,
            }
        )
        return self.async_show_form(step_id="user", data_schema=data_schema)

    async def async_step_zone(self, user_input: dict[str, Any] | None = None):
        """Step 2: Loop to add physical matrix output zones (single or multi-channel)."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                channels = parse_channels_input(user_input["channels"])
            except ValueError:
                errors["channels"] = "invalid_channels"
            else:
                self.zones.append(
                    {
                        "name": user_input["name"].strip(),
                        "channel": channels[0],
                        "channels": channels,
                    }
                )
                if user_input.get("add_another"):
                    return await self.async_step_zone()
                return await self.async_step_source()

        data_schema = vol.Schema(
            {
                vol.Required("name"): str,
                vol.Required("channels"): str,
                vol.Optional("add_another", default=True): bool,
            }
        )
        return self.async_show_form(
            step_id="zone", data_schema=data_schema, errors=errors
        )

    async def async_step_source(self, user_input: dict[str, Any] | None = None):
        """Step 3: Loop to add matrix inputs (streamers)."""
        if user_input is not None:
            self.sources.append(
                {
                    "name": user_input["name"].strip(),
                    "input": int(user_input["input"]),
                    "media_player_id": user_input["media_player_id"].strip(),
                }
            )
            if user_input.get("add_another"):
                return await self.async_step_source()

            self.matrix_config["zones"] = self.zones
            self.matrix_config["sources"] = self.sources
            return self.async_create_entry(
                title=f"Triad Matrix ({self.matrix_config[CONF_HOST]})",
                data=self.matrix_config,
            )

        data_schema = vol.Schema(
            {
                vol.Required("name"): str,
                vol.Required("input"): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=16)
                ),
                vol.Required("media_player_id"): str,
                vol.Optional("add_another", default=True): bool,
            }
        )
        return self.async_show_form(step_id="source", data_schema=data_schema)


class TriadAudioMatrixOptionsFlow(config_entries.OptionsFlow):
    """Options flow to edit, combine, add, or remove Triad Audio Matrix zones."""

    def __init__(self) -> None:
        self._selected_zone_index: int | None = None

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        """Show the options menu."""
        return self.async_show_menu(
            step_id="init",
            menu_options=["edit_zone", "add_zone", "delete_zone"],
        )

    async def async_step_edit_zone(self, user_input: dict[str, Any] | None = None):
        """Step 1 of editing a zone: choose which zone to edit."""
        zones = list(self.config_entry.data.get("zones", []))
        if not zones:
            return self.async_abort(reason="no_zones")

        if user_input is not None:
            self._selected_zone_index = int(user_input["zone_index"])
            return await self.async_step_edit_zone_details()

        zone_choices = {
            str(idx): f"{z['name']} (channels: {format_channels_input(z)})"
            for idx, z in enumerate(zones)
        }
        return self.async_show_form(
            step_id="edit_zone",
            data_schema=vol.Schema(
                {vol.Required("zone_index"): vol.In(zone_choices)}
            ),
        )

    async def async_step_edit_zone_details(
        self, user_input: dict[str, Any] | None = None
    ):
        """Step 2 of editing a zone: update its name and channel(s)."""
        zones = [dict(z) for z in self.config_entry.data.get("zones", [])]
        idx = self._selected_zone_index
        if idx is None or idx >= len(zones):
            return self.async_abort(reason="no_zones")

        current = zones[idx]
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                channels = parse_channels_input(user_input["channels"])
            except ValueError:
                errors["channels"] = "invalid_channels"
            else:
                zones[idx] = {
                    "name": user_input["name"].strip(),
                    "channel": channels[0],
                    "channels": channels,
                }
                new_data = dict(self.config_entry.data)
                new_data["zones"] = zones
                self.hass.config_entries.async_update_entry(
                    self.config_entry, data=new_data
                )
                return self.async_create_entry(title="", data={})

        return self.async_show_form(
            step_id="edit_zone_details",
            data_schema=vol.Schema(
                {
                    vol.Required("name", default=current["name"]): str,
                    vol.Required(
                        "channels", default=format_channels_input(current)
                    ): str,
                }
            ),
            errors=errors,
        )

    async def async_step_add_zone(self, user_input: dict[str, Any] | None = None):
        """Add a new single- or multi-channel zone."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                channels = parse_channels_input(user_input["channels"])
            except ValueError:
                errors["channels"] = "invalid_channels"
            else:
                zones = [dict(z) for z in self.config_entry.data.get("zones", [])]
                zones.append(
                    {
                        "name": user_input["name"].strip(),
                        "channel": channels[0],
                        "channels": channels,
                    }
                )
                new_data = dict(self.config_entry.data)
                new_data["zones"] = zones
                self.hass.config_entries.async_update_entry(
                    self.config_entry, data=new_data
                )
                return self.async_create_entry(title="", data={})

        return self.async_show_form(
            step_id="add_zone",
            data_schema=vol.Schema(
                {
                    vol.Required("name"): str,
                    vol.Required("channels"): str,
                }
            ),
            errors=errors,
        )

    async def async_step_delete_zone(self, user_input: dict[str, Any] | None = None):
        """Remove an existing zone from the config entry."""
        zones = [dict(z) for z in self.config_entry.data.get("zones", [])]
        if not zones:
            return self.async_abort(reason="no_zones")

        if user_input is not None:
            idx = int(user_input["zone_index"])
            if 0 <= idx < len(zones):
                zones.pop(idx)
                new_data = dict(self.config_entry.data)
                new_data["zones"] = zones
                self.hass.config_entries.async_update_entry(
                    self.config_entry, data=new_data
                )
            return self.async_create_entry(title="", data={})

        zone_choices = {
            str(idx): f"{z['name']} (channels: {format_channels_input(z)})"
            for idx, z in enumerate(zones)
        }
        return self.async_show_form(
            step_id="delete_zone",
            data_schema=vol.Schema(
                {vol.Required("zone_index"): vol.In(zone_choices)}
            ),
        )
