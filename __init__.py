"""triad-audio-matrix custom component"""

import logging
import voluptuous as vol
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.discovery import async_load_platform

_LOGGER = logging.getLogger(__name__)

DOMAIN = "triad-audio-matrix"

CONF_HOST = "host"
CONF_PORT = "port"
CONF_SOURCE_LIST = "source_list"

# Define the schema for the auto-allocating hardware inputs
SOURCE_SCHEMA = vol.Schema({
    vol.Required("name"): cv.string,
    vol.Required("input"): cv.positive_int,
    vol.Required("media_player_id"): cv.entity_id,
})

# Validate the global configuration block in configuration.yaml
CONFIG_SCHEMA = vol.Schema({
    DOMAIN: vol.Schema({
        vol.Required(CONF_HOST): cv.string,
        vol.Optional(CONF_PORT, default=52000): cv.port,
        vol.Required(CONF_SOURCE_LIST): vol.All(cv.ensure_list, [SOURCE_SCHEMA]),
    })
}, extra=vol.ALLOW_EXTRA)


async def async_setup(hass, config):
    """Set up the global Triad Audio Matrix component."""
    if DOMAIN not in config:
        return True

    # Store the global data in the HA registry so media_player.py, switch.py, 
    # and number.py can access the host, port, and source_list.
    hass.data[DOMAIN] = config[DOMAIN]
    
    _LOGGER.info("Triad Audio Matrix global configuration initialized.")

    # Dynamically load the supplementary platforms for Loudness (switch) 
    # and EQ/Gain (number) alongside the media players.
    hass.async_create_task(
        async_load_platform(hass, "switch", DOMAIN, {}, config)
    )
    hass.async_create_task(
        async_load_platform(hass, "number", DOMAIN, {}, config)
    )

    # Note: If you still define your zones under `media_player:` in configuration.yaml, 
    # Home Assistant will automatically load the media_player platform. 
    # If you eventually move zone definitions into the global DOMAIN schema above, 
    # you would add an async_load_platform call for "media_player" here as well.

    return True