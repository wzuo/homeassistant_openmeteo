"""Two-day weather forecast for Home Assistant."""

import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_KEY, CONF_TIME_ZONE, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.importlib import async_import_module
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import ForecastError, fetch_location_forecast
from .const import CONFIG_ENTRY_VERSION, CONF_LANGUAGE, DEFAULT_LANGUAGE, DOMAIN
from .forecast import local_midnight, summarize_day
from .frost_alert import frost_alert_message

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR]


class OpenMeteoCoordinator(DataUpdateCoordinator[dict]):
    """Fetch and summarize fresh forecasts for the configured point."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, zone: ZoneInfo) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=30),
            always_update=False,
        )
        self.zone = zone
        self.settings = entry.data
        self.language = self.settings.get(CONF_LANGUAGE, DEFAULT_LANGUAGE)
        self.session = async_get_clientsession(hass)
        self._location = entry.title
        self._frost_id = f"{DOMAIN}_frost_{entry.entry_id}"
        self._frost_message: str | None = None

    async def _async_update_data(self) -> dict:
        try:
            points = await fetch_location_forecast(self.session, self.settings)
        except ForecastError as err:
            self._sync_frost_notification(self.data, datetime.now(self.zone))
            raise UpdateFailed(str(err)) from err

        now = datetime.now(self.zone)
        today = now.date()
        summaries = {
            "today": summarize_day(points, today, self.zone),
            "tomorrow": summarize_day(points, today + timedelta(days=1), self.zone),
        }
        self._sync_frost_notification(summaries, now)
        return summaries

    @callback
    def _sync_frost_notification(self, summaries: dict | None, now: datetime) -> None:
        message = frost_alert_message(summaries, now, self._location, self.language)
        if message == self._frost_message:
            return
        if message is None:
            self.dismiss_frost_notification()
        else:
            persistent_notification.async_create(
                self.hass,
                message,
                title=(
                    "Prognozowany przymrozek" if self.language == "pl" else "Frost forecast"
                ),
                notification_id=self._frost_id,
            )
            self._frost_message = message

    @callback
    def dismiss_frost_notification(self) -> None:
        """Remove the location's frost notification."""
        if self._frost_message is not None:
            persistent_notification.async_dismiss(self.hass, self._frost_id)
            self._frost_message = None

    def track_midnight(self):
        """Refresh when the configured location changes calendar day."""

        def schedule():
            tomorrow = datetime.now(self.zone).date() + timedelta(days=1)
            return async_track_point_in_utc_time(
                self.hass, refresh, local_midnight(tomorrow, self.zone)
            )

        async def refresh(_at):
            nonlocal cancel
            cancel = schedule()
            await self.async_request_refresh()

        cancel = schedule()

        def stop():
            cancel()

        return stop


type OpenMeteoConfigEntry = ConfigEntry[OpenMeteoCoordinator]


async def async_migrate_entry(hass: HomeAssistant, entry: OpenMeteoConfigEntry) -> bool:
    """Remove obsolete provider settings from older config entries."""
    if entry.version == 1:
        data = {
            key: value
            for key, value in entry.data.items()
            if key not in (CONF_API_KEY, "model", "provider")
        }
        hass.config_entries.async_update_entry(
            entry, data=data, version=CONFIG_ENTRY_VERSION
        )
    return entry.version == CONFIG_ENTRY_VERSION


async def async_setup_entry(hass: HomeAssistant, entry: OpenMeteoConfigEntry) -> bool:
    """Set up the forecast sensor from a UI entry."""
    zone = await dt_util.async_get_time_zone(entry.data[CONF_TIME_ZONE])
    if zone is None:
        raise ConfigEntryError("Invalid time zone")
    coordinator = OpenMeteoCoordinator(hass, entry, zone)
    await coordinator.async_config_entry_first_refresh()
    entry.async_on_unload(coordinator.dismiss_frost_notification)
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    if "lovelace" in hass.config.components:
        dashboard = await async_import_module(hass, f"{__name__}.dashboard")
        if restore_dashboard := dashboard.async_localize_dashboard(
            hass, coordinator.language
        ):
            entry.async_on_unload(restore_dashboard)
    entry.async_on_unload(coordinator.track_midnight())
    return True


async def async_unload_entry(hass: HomeAssistant, entry: OpenMeteoConfigEntry) -> bool:
    """Unload the forecast platform."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
