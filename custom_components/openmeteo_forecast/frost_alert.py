"""Build frost notifications for the configured location's growing season."""

from datetime import date, datetime

from .const import DEFAULT_LANGUAGE


def _in_season(day: date) -> bool:
    return (4, 15) <= (day.month, day.day) <= (9, 15)


def frost_alert_message(
    summaries: dict | None,
    now: datetime,
    location: str,
    language: str = DEFAULT_LANGUAGE,
) -> str | None:
    """Report future frost windows on seasonal dates in local time."""
    if not summaries or not _in_season(now.date()):
        return None

    warnings = []
    for day in summaries.values():
        forecast_date = date.fromisoformat(day["date"])
        frost_until = day["frost_until"]
        if (
            frost_until is not None
            and frost_until > now.timestamp()
            and _in_season(forecast_date)
        ):
            periods = ", ".join(day["frost_periods"])
            minimum = f"{day['temperature_min']:.1f}"
            if language == "pl":
                date_label = forecast_date.strftime("%d.%m")
                minimum = minimum.replace(".", ",")
            else:
                date_label = forecast_date.isoformat()
            warnings.append(f"- **{date_label}** · {periods} · min. {minimum}°C")
    if not warnings:
        return None
    return f"**{location}**\n\n" + "\n".join(warnings)
