"""Localize the forecast dashboard using the integration's language."""

from collections.abc import Callable
from typing import Any

from homeassistant.components.frontend import DATA_PANELS
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.dashboard import LovelaceYAML
from homeassistant.const import (
    CONF_FILENAME,
    EVENT_LOVELACE_UPDATED,
    EVENT_PANELS_UPDATED,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.json import cached_json_fragment, json_fragment

from .const import DEFAULT_LANGUAGE

DASHBOARD_PATH = "openmeteo-forecast"
DASHBOARD_FILENAME = "openmeteo-dashboard.yaml"
FORECAST_VIEW_PATH = "prognoza"
DASHBOARD_TITLES = {
    "en": ("Weather Forecast", "Forecast"),
    "pl": ("Prognoza pogody", "Prognoza"),
}


class LocalizedForecastDashboard(LovelaceYAML):
    """Translate the dashboard and forecast view when Lovelace reads the YAML."""

    def __init__(self, dashboard: LovelaceYAML, title: str, view_title: str) -> None:
        super().__init__(dashboard.hass, dashboard.url_path, dashboard.config)
        self._title = title
        self._view_title = view_title

    async def async_load(self, force: bool) -> dict[str, Any]:
        config = await super().async_load(force)
        return {
            **config,
            "title": self._title,
            "views": [
                {**view, "title": self._view_title}
                if view.get("path") == FORECAST_VIEW_PATH
                else view
                for view in config.get("views", [])
            ],
        }

    async def async_json(self, force: bool) -> json_fragment:
        return cached_json_fragment(await self.async_load(force))


@callback
def async_localize_dashboard(
    hass: HomeAssistant, language: str
) -> Callable[[], None] | None:
    """Apply the forecast language to the configured dashboard and sidebar."""
    lovelace = hass.data.get(LOVELACE_DATA)
    if lovelace is None:
        return None

    dashboard = lovelace.dashboards.get(DASHBOARD_PATH)
    if (
        not isinstance(dashboard, LovelaceYAML)
        or not dashboard.config
        or dashboard.config.get(CONF_FILENAME) != DASHBOARD_FILENAME
    ):
        return None

    panel = hass.data.get(DATA_PANELS, {}).get(DASHBOARD_PATH)
    if panel is None or panel.component_name != "lovelace":
        return None

    title, view_title = DASHBOARD_TITLES.get(
        language, DASHBOARD_TITLES[DEFAULT_LANGUAGE]
    )
    original_title = panel.sidebar_title
    localized = LocalizedForecastDashboard(dashboard, title, view_title)
    lovelace.dashboards[DASHBOARD_PATH] = localized
    panel.sidebar_title = title
    hass.bus.async_fire(EVENT_PANELS_UPDATED)
    hass.bus.async_fire(EVENT_LOVELACE_UPDATED, {"url_path": DASHBOARD_PATH})

    @callback
    def restore() -> None:
        """Restore the YAML dashboard when the config entry is unloaded."""
        if lovelace.dashboards.get(DASHBOARD_PATH) is not localized:
            return
        lovelace.dashboards[DASHBOARD_PATH] = dashboard
        if hass.data.get(DATA_PANELS, {}).get(DASHBOARD_PATH) is panel:
            panel.sidebar_title = original_title
            hass.bus.async_fire(EVENT_PANELS_UPDATED)
        hass.bus.async_fire(EVENT_LOVELACE_UPDATED, {"url_path": DASHBOARD_PATH})

    return restore
