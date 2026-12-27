"""Convert weather forecast points into local calendar-day summaries."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from itertools import pairwise
from math import isfinite
from zoneinfo import ZoneInfo

ONE_HOUR = timedelta(hours=1)
Interval = tuple[datetime, datetime]

OPEN_METEO_UNITS = {
    "temperature_2m": "°C",
    "wind_gusts_10m": "km/h",
    "rain": "mm",
    "showers": "mm",
    "sunshine_duration": "s",
    "precipitation": "mm",
    "precipitation_probability": "%",
}


@dataclass(frozen=True)
class ForecastPoint:
    """Values at one timestamp in °C, km/h, mm, seconds and percent."""

    at: datetime
    temperature: float | None
    gust: float | None
    rain: float | None
    sunshine_seconds: float | None = None
    precipitation: float | None = None
    precipitation_probability: float | None = None


def _number(value: object) -> float | None:
    if (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and isfinite(value)
    ):
        return value
    return None


def parse_open_meteo(payload: object) -> list[ForecastPoint]:
    """Read temperatures and hourly totals from the Open-Meteo UTC forecast."""
    if not isinstance(payload, dict) or not isinstance(
        hourly := payload.get("hourly"), dict
    ):
        raise ValueError("Missing Open-Meteo hourly forecast")
    units, times = payload.get("hourly_units"), hourly.get("time")
    if (
        not isinstance(units, dict)
        or units.get("time") != "unixtime"
        or not isinstance(times, list)
    ):
        raise ValueError("Missing Open-Meteo UTC timestamps")
    series = []
    for key, unit in OPEN_METEO_UNITS.items():
        values = hourly.get(key)
        if values is None and key in ("precipitation", "precipitation_probability"):
            series.append([None] * len(times))
            continue
        if (
            units.get(key) != unit
            or not isinstance(values, list)
            or len(values) != len(times)
        ):
            raise ValueError(f"Invalid Open-Meteo series: {key}")
        series.append(map(_number, values))

    points = {}
    for timestamp, temp, gust, rain, showers, sun, total, probability in zip(
        times, *series, strict=True
    ):
        if type(timestamp) is not int:
            raise ValueError("Invalid Open-Meteo timestamp")
        at = datetime.fromtimestamp(timestamp, UTC)
        rain_total = (
            round(rain + showers, 6)
            if rain is not None and showers is not None
            else None
        )
        sunshine = (
            sun if sun is not None and 0 <= sun <= ONE_HOUR.total_seconds() else None
        )
        if probability is not None and not 0 <= probability <= 100:
            probability = None
        if any(
            value is not None
            for value in (temp, gust, rain_total, sunshine, total, probability)
        ):
            points[at] = ForecastPoint(
                at,
                temp,
                gust,
                rain_total,
                sunshine_seconds=sunshine,
                precipitation=total,
                precipitation_probability=probability,
            )
    if not points:
        raise ValueError("No usable Open-Meteo values")
    return sorted(points.values(), key=lambda point: point.at)


def local_midnight(day: date, zone: ZoneInfo) -> datetime:
    """Return the UTC instant at the start of a local calendar day."""
    return datetime.combine(day, time.min, zone).astimezone(UTC)


def _clip(interval: Interval, bounds: Interval) -> Interval | None:
    start, end = max(interval[0], bounds[0]), min(interval[1], bounds[1])
    return (start, end) if start < end else None


def _merge(intervals: list[Interval]) -> list[Interval]:
    merged = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def _duration(intervals: list[Interval]) -> float:
    return sum((end - start).total_seconds() for start, end in intervals)


def _labels(intervals: list[Interval], zone: ZoneInfo, day_end: datetime) -> list[str]:
    labels = []
    for start, end in intervals:
        local_start, local_end = start.astimezone(zone), end.astimezone(zone)
        fmt = (
            "%H:%M %Z" if local_start.utcoffset() != local_end.utcoffset() else "%H:%M"
        )
        if start == end:
            labels.append(local_start.strftime(fmt))
            continue
        until = "24:00" if end == day_end else local_end.strftime(fmt)
        labels.append(f"{local_start.strftime(fmt)}–{until}")
    return labels


def summarize_day(
    points: list[ForecastPoint], day: date, zone: ZoneInfo
) -> dict:
    """Summarize one local day from forecast samples and their time windows."""
    start, end = (
        local_midnight(day, zone),
        local_midnight(day + timedelta(days=1), zone),
    )
    bounds = (start, end)
    day_seconds = (end - start).total_seconds()
    sun, sun_coverage = [], []
    rain, rain_coverage = [], []
    precipitation_coverage, probabilities = [], []
    freeze = []
    gust_coverage = []
    temperatures, gusts = [], []
    temperature_coverage = sunny_seconds = precipitation_mm = 0.0

    for point, following in pairwise(points):
        slot = _clip((point.at, min(following.at, point.at + ONE_HOUR)), bounds)
        if slot is None:
            continue
        seconds = (slot[1] - slot[0]).total_seconds()
        if point.temperature is not None:
            temperature_coverage += seconds
            if point.at < start:
                temperatures.append(point.temperature)
            if point.temperature < 0:
                freeze.append(slot)

    for point in points:
        if start <= point.at < end and point.temperature is not None:
            temperatures.append(point.temperature)
            if point.temperature < 0:
                freeze.append((point.at, point.at))
        if not (slot := _clip((point.at - ONE_HOUR, point.at), bounds)):
            continue
        share = (slot[1] - slot[0]) / ONE_HOUR
        if point.rain is not None:
            rain_coverage.append(slot)
            if point.rain >= 0.1:
                rain.append(slot)
        if point.precipitation is not None:
            precipitation_coverage.append(slot)
            precipitation_mm += point.precipitation * share
        if point.precipitation_probability is not None:
            probabilities.append(point.precipitation_probability)
        if point.gust is not None:
            gust_coverage.append(slot)
            gusts.append(point.gust)
        if point.sunshine_seconds is not None:
            sun_coverage.append(slot)
            if point.sunshine_seconds > 0:
                sun.append(slot)
                sunny_seconds += point.sunshine_seconds * share

    sun = _merge(sun)
    temp_complete = temperature_coverage >= day_seconds
    rain_complete = _duration(_merge(rain_coverage)) >= day_seconds
    sun_complete = _duration(_merge(sun_coverage)) >= day_seconds - 0.001
    freeze = _merge(freeze)

    return {
        "date": day.isoformat(),
        "sun_hours": round(sunny_seconds / 3600, 1)
        if sun_coverage or sun_complete
        else None,
        "sun_periods": _labels(sun, zone, end),
        "sun_complete": sun_complete,
        "rain_periods": _labels(_merge(rain), zone, end),
        "rain_complete": rain_complete,
        "precipitation_mm": round(precipitation_mm, 1)
        if precipitation_coverage
        else None,
        "precipitation_complete": _duration(precipitation_coverage) >= day_seconds,
        "precipitation_probability_max": round(max(probabilities))
        if probabilities
        else None,
        "temperature_min": round(min(temperatures), 1) if temperatures else None,
        "temperature_max": round(max(temperatures), 1) if temperatures else None,
        "gust_min": round(min(gusts), 1) if gusts else None,
        "gust_max": round(max(gusts), 1) if gusts else None,
        "frost": True if freeze else (False if temp_complete else None),
        "frost_periods": _labels(freeze, zone, end),
        "frost_until": freeze[-1][1].timestamp() if freeze else None,
        "partial": not (
            temp_complete
            and _duration(_merge(gust_coverage)) >= day_seconds
            and rain_complete
            and sun_complete
        ),
    }
