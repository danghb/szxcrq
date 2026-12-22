"""Home Assistant integration for 苏州相城燃气."""
import logging
from datetime import timedelta

from homeassistant.const import Platform
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import GasClient
from .statistics import EnergyStatistics
from .energy import PORTAL_TIMEZONE

DOMAIN = "szxcgas"
PLATFORMS = [Platform.SENSOR]
LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass, entry):
    client = GasClient(async_get_clientsession(hass), **entry.data)
    energy = EnergyStatistics(hass, entry)

    async def update():
        try:
            today = dt_util.utcnow().astimezone(PORTAL_TIMEZONE).date()
            snapshot = await client.snapshot(today)
        except ValueError as err:
            raise UpdateFailed(str(err)) from err
        await energy.async_import(snapshot["records"], today)
        return snapshot

    coordinator = DataUpdateCoordinator(
        hass, LOGGER, name=DOMAIN, update_method=update,
        update_interval=timedelta(hours=6),
    )
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


async def async_reload_entry(hass, entry):
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass, entry):
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id, None)
        return True
    return False
