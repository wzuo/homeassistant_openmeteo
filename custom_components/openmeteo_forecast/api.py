"""HTTP access for Open-Meteo forecasts."""

import asyncio
from collections.abc import Mapping
from typing import Any

from aiohttp import ClientError, ClientSession
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE

from .forecast import OPEN_METEO_UNITS, ForecastPoint, parse_open_meteo

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"


class ForecastError(Exception):
    """Open-Meteo did not return a usable forecast."""


async def fetch_location_forecast(
    session: ClientSession, data: Mapping[str, Any]
) -> list[ForecastPoint]:
    """Fetch enough hours around the current UTC day for any local date boundary."""
    params = {
        "latitude": data[CONF_LATITUDE],
        "longitude": data[CONF_LONGITUDE],
        "hourly": ",".join(OPEN_METEO_UNITS),
        "timezone": "GMT",
        "timeformat": "unixtime",
        "past_days": 1,
        "forecast_days": 3,
    }
    try:
        async with (
            asyncio.timeout(15),
            session.get(OPEN_METEO_URL, params=params) as response,
        ):
            if response.status != 200:
                raise ForecastError(f"Open-Meteo returned HTTP {response.status}")
            try:
                return parse_open_meteo(await response.json())
            except (ValueError, OverflowError, OSError):
                raise ForecastError(
                    "Open-Meteo returned an unusable forecast"
                ) from None
    except (ClientError, TimeoutError):
        raise ForecastError("Could not retrieve the Open-Meteo forecast") from None
