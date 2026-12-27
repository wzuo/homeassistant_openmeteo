"""Publish the two local days for use by the forecast dashboard."""

from datetime import date

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import OpenMeteoConfigEntry, OpenMeteoCoordinator
from .const import OPEN_METEO_ATTRIBUTION


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OpenMeteoConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the forecast entity."""
    async_add_entities([OpenMeteoForecastSensor(entry)])


class OpenMeteoForecastSensor(CoordinatorEntity[OpenMeteoCoordinator], SensorEntity):
    """Expose the forecast date and two daily reports."""

    _attr_name = "OpenMeteo Forecast"
    _attr_icon = "mdi:weather-partly-cloudy"
    _attr_device_class = SensorDeviceClass.DATE
    _attr_attribution = OPEN_METEO_ATTRIBUTION
    _unrecorded_attributes = frozenset({"today", "tomorrow"})

    def __init__(self, entry: OpenMeteoConfigEntry) -> None:
        super().__init__(entry.runtime_data)
        self._attr_unique_id = entry.entry_id
        self._location = entry.title

    @property
    def native_value(self) -> date:
        return date.fromisoformat(self.coordinator.data["today"]["date"])

    @property
    def extra_state_attributes(self) -> dict:
        return {
            **self.coordinator.data,
            "location": self._location,
            "provider": "open_meteo",
            "model": "Best match",
            "time_zone": self.coordinator.zone.key,
            "language": self.coordinator.language,
        }
