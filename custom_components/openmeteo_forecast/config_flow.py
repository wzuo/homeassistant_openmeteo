"""UI configuration for the forecast location and language."""

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import (
    CONF_LATITUDE,
    CONF_LONGITUDE,
    CONF_NAME,
    CONF_TIME_ZONE,
)
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
)
from homeassistant.util import dt as dt_util

try:
    import probatio as schema
except ImportError:
    import voluptuous as schema

from .api import ForecastError, fetch_location_forecast
from .const import (
    CONFIG_ENTRY_VERSION,
    CONF_LANGUAGE,
    DEFAULT_LANGUAGE,
    DOMAIN,
    LANGUAGES,
)

LANGUAGE_SELECTOR = SelectSelector(
    SelectSelectorConfig(
        options=[{"value": code, "label": label} for code, label in LANGUAGES.items()]
    )
)


class OpenMeteoConfigFlow(ConfigFlow, domain=DOMAIN):
    """Add or reconfigure the forecast location."""

    VERSION = CONFIG_ENTRY_VERSION

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        return await self._async_location_form("user", user_input)

    async def async_step_reconfigure(self, user_input=None) -> ConfigFlowResult:
        return await self._async_location_form("reconfigure", user_input)

    async def _async_location_form(self, step_id, user_input) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry() if step_id == "reconfigure" else None
        defaults = (
            {CONF_LANGUAGE: DEFAULT_LANGUAGE, **entry.data}
            if entry
            else {
                CONF_NAME: self.hass.config.location_name or "Home",
                CONF_LATITUDE: self.hass.config.latitude,
                CONF_LONGITUDE: self.hass.config.longitude,
                CONF_TIME_ZONE: self.hass.config.time_zone,
                CONF_LANGUAGE: (
                    "pl" if self.hass.config.language.split("-")[0] == "pl" else "en"
                ),
            }
        )
        errors = {}
        if user_input is not None:
            data = {
                CONF_LANGUAGE: defaults[CONF_LANGUAGE],
                **user_input,
            }
            data[CONF_NAME] = data[CONF_NAME].strip()
            data[CONF_TIME_ZONE] = data[CONF_TIME_ZONE].strip()
            if not data[CONF_NAME]:
                errors[CONF_NAME] = "required"
            if await dt_util.async_get_time_zone(data[CONF_TIME_ZONE]) is None:
                errors[CONF_TIME_ZONE] = "invalid_time_zone"
            if data[CONF_LANGUAGE] not in LANGUAGES:
                errors[CONF_LANGUAGE] = "invalid_language"
                data[CONF_LANGUAGE] = defaults[CONF_LANGUAGE]
            if not errors:
                try:
                    await fetch_location_forecast(
                        async_get_clientsession(self.hass), data
                    )
                except ForecastError:
                    errors["base"] = "cannot_connect"
            if not errors:
                if entry:
                    return self.async_update_reload_and_abort(
                        entry, title=data[CONF_NAME], data=data
                    )
                return self.async_create_entry(title=data[CONF_NAME], data=data)
            defaults = data

        fields = {
            schema.Required(CONF_NAME, default=defaults[CONF_NAME]): TextSelector(),
            schema.Required(
                CONF_LATITUDE, default=defaults[CONF_LATITUDE]
            ): NumberSelector(
                NumberSelectorConfig(
                    min=-90, max=90, step="any", mode=NumberSelectorMode.BOX
                )
            ),
            schema.Required(
                CONF_LONGITUDE, default=defaults[CONF_LONGITUDE]
            ): NumberSelector(
                NumberSelectorConfig(
                    min=-180, max=180, step="any", mode=NumberSelectorMode.BOX
                )
            ),
            schema.Required(
                CONF_TIME_ZONE, default=defaults[CONF_TIME_ZONE]
            ): TextSelector(),
            schema.Required(
                CONF_LANGUAGE, default=defaults[CONF_LANGUAGE]
            ): LANGUAGE_SELECTOR,
        }
        return self.async_show_form(
            step_id=step_id, data_schema=schema.Schema(fields), errors=errors
        )
