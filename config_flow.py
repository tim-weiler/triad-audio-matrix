import voluptuous as vol
from homeassistant import config_entries
from .const import DOMAIN, CONF_HOST, CONF_PORT

class TriadAudioMatrixConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self):
        """Initialize variables to hold data between steps."""
        self.matrix_config = {}
        self.zones = []
        self.sources = []

    async def async_step_user(self, user_input=None):
        """Step 1: Setup Host and Port."""
        if user_input is not None:
            self.matrix_config.update(user_input)
            return await self.async_step_zone()

        data_schema = vol.Schema({
            vol.Required(CONF_HOST): str,
            vol.Required(CONF_PORT, default=52000): int,
        })
        return self.async_show_form(step_id="user", data_schema=data_schema)

    async def async_step_zone(self, user_input=None):
        """Step 2: Loop to add physical matrix output zones."""
        if user_input is not None:
            self.zones.append({
                "name": user_input["name"],
                "channel": user_input["channel"]
            })
            if user_input.get("add_another"):
                return await self.async_step_zone()
            else:
                return await self.async_step_source()

        data_schema = vol.Schema({
            vol.Required("name"): str,
            vol.Required("channel"): vol.All(vol.Coerce(int), vol.Range(min=1, max=16)),
            vol.Optional("add_another", default=True): bool,
        })
        return self.async_show_form(step_id="zone", data_schema=data_schema)

    async def async_step_source(self, user_input=None):
        """Step 3: Loop to add matrix inputs (streamers)."""
        if user_input is not None:
            self.sources.append({
                "name": user_input["name"],
                "input": user_input["input"],
                "media_player_id": user_input["media_player_id"]
            })
            if user_input.get("add_another"):
                return await self.async_step_source()
            else:
                self.matrix_config["zones"] = self.zones
                self.matrix_config["sources"] = self.sources
                return self.async_create_entry(
                    title=f"Triad Matrix ({self.matrix_config[CONF_HOST]})", 
                    data=self.matrix_config
                )

        data_schema = vol.Schema({
            vol.Required("name"): str,
            vol.Required("input"): vol.All(vol.Coerce(int), vol.Range(min=1, max=16)),
            vol.Required("media_player_id"): str,
            vol.Optional("add_another", default=True): bool,
        })
        return self.async_show_form(step_id="source", data_schema=data_schema)
