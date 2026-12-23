"""Configure an account URL and optional HTTP proxy."""
import hashlib
from urllib.parse import parse_qs, urlsplit

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector, NumberSelectorConfig, NumberSelectorMode,
    TextSelector, TextSelectorConfig, TextSelectorType,
)

from .api import GasClient
from . import DOMAIN


def schema(defaults=None):
    defaults = defaults or {}
    return vol.Schema({
        vol.Required("url", default=defaults.get("url", "")): str,
        vol.Optional("proxy", default=defaults.get("proxy", "")): str,
        vol.Optional("proxy_username", default=defaults.get("proxy_username", "")): str,
        vol.Optional("proxy_password", default=defaults.get("proxy_password", "")):
            TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
        vol.Optional("tier1_limit", default=defaults.get("tier1_limit", 400)): NumberSelector(
            NumberSelectorConfig(min=1, max=100000, step=1, mode=NumberSelectorMode.BOX)),
        vol.Optional("tier2_limit", default=defaults.get("tier2_limit", 1000)): NumberSelector(
            NumberSelectorConfig(min=2, max=200000, step=1, mode=NumberSelectorMode.BOX)),
        vol.Optional("tier1_price", default=defaults.get("tier1_price", 3.02)): NumberSelector(
            NumberSelectorConfig(min=0, max=100, step=0.01, mode=NumberSelectorMode.BOX)),
        vol.Optional("tier2_price", default=defaults.get("tier2_price", 3.62)): NumberSelector(
            NumberSelectorConfig(min=0, max=100, step=0.01, mode=NumberSelectorMode.BOX)),
        vol.Optional("tier3_price", default=defaults.get("tier3_price", 4.53)): NumberSelector(
            NumberSelectorConfig(min=0, max=100, step=0.01, mode=NumberSelectorMode.BOX)),
    })


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                client = GasClient(async_get_clientsession(self.hass), **user_input)
                await client.snapshot()
            except ValueError:
                errors["base"] = "invalid_config"
            else:
                await self.async_set_unique_id(hashlib.sha256(client.url.encode()).hexdigest())
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="苏州相城燃气", data=user_input)
        return self.async_show_form(step_id="user", data_schema=schema(user_input), errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return OptionsFlow()


class OptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                await GasClient(async_get_clientsession(self.hass), **user_input).snapshot()
            except ValueError:
                errors["base"] = "invalid_config"
            else:
                old_params = parse_qs(urlsplit(self.config_entry.data["url"]).query)
                new_params = parse_qs(urlsplit(user_input["url"]).query)
                if any(old_params.get(key) != new_params.get(key)
                       for key in ("CustomerGuid", "CustomerID")):
                    return self.async_show_form(
                        step_id="init", data_schema=schema(user_input),
                        errors={"base": "different_account"},
                    )
                self.hass.config_entries.async_update_entry(self.config_entry, data=user_input)
                return self.async_create_entry(title="", data={})
        return self.async_show_form(step_id="init", data_schema=schema(user_input or self.config_entry.data), errors=errors)
