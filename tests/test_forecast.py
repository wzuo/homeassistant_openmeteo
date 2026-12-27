"""Regression tests for the time windows shown on the forecast dashboard."""

import unittest
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from custom_components.openmeteo_forecast.forecast import (
    ForecastPoint,
    local_midnight,
    parse_open_meteo,
    summarize_day,
)
from custom_components.openmeteo_forecast.frost_alert import frost_alert_message

WARSAW = ZoneInfo("Europe/Warsaw")
KOLKATA = ZoneInfo("Asia/Kolkata")


class ForecastTest(unittest.TestCase):
    def test_rain_accumulation_crosses_local_midnight(self):
        evening = date(2026, 12, 26)
        next_day = evening + timedelta(days=1)
        midnight = local_midnight(next_day, KOLKATA)
        point = ForecastPoint(
            midnight + timedelta(minutes=30), -0.5, 25.0, 0.6, precipitation=0.6
        )

        today = summarize_day([point], evening, KOLKATA)
        tomorrow = summarize_day([point], next_day, KOLKATA)

        self.assertEqual(today["rain_periods"], ["23:30–24:00"])
        self.assertEqual(tomorrow["rain_periods"], ["00:00–00:30"])
        self.assertEqual(today["precipitation_mm"], 0.3)
        self.assertEqual(tomorrow["precipitation_mm"], 0.3)
        self.assertIsNone(today["frost"])
        self.assertTrue(tomorrow["frost"])
        self.assertEqual(tomorrow["frost_periods"], ["00:30"])
        self.assertEqual(tomorrow["temperature_min"], -0.5)

    def test_sunshine_duration_is_prorated_at_local_midnight(self):
        day = date(2026, 6, 1)
        start = local_midnight(day, KOLKATA)
        point = ForecastPoint(
            start + timedelta(minutes=30), 12, 30, 0, sunshine_seconds=2880
        )

        result = summarize_day([point], day, KOLKATA)

        self.assertEqual(result["sun_periods"], ["00:00–00:30"])
        self.assertEqual(result["sun_hours"], 0.4)
        self.assertFalse(result["sun_complete"])
        self.assertTrue(result["partial"])
        self.assertIsNone(result["frost"])

    def test_complete_forecast_on_fall_back_day(self):
        day = date(2026, 10, 25)
        start = local_midnight(day, WARSAW)
        end = local_midnight(day + timedelta(days=1), WARSAW)
        self.assertEqual(end - start, timedelta(hours=25))
        points = [
            ForecastPoint(start + timedelta(hours=hour), 5 + hour, 25, 0, 1)
            for hour in range(26)
        ]

        result = summarize_day(points, day, WARSAW)

        self.assertFalse(result["partial"])
        self.assertFalse(result["frost"])
        self.assertEqual(result["rain_periods"], [])
        self.assertEqual(result["sun_hours"], 0)
        self.assertEqual(result["temperature_max"], 29)

    def test_open_meteo_uses_hour_ending_at_local_midnight(self):
        day = date(2026, 12, 26)
        tomorrow = day + timedelta(days=1)
        midnight = local_midnight(tomorrow, WARSAW)
        payload = {
            "hourly_units": {
                "time": "unixtime",
                "temperature_2m": "°C",
                "wind_gusts_10m": "km/h",
                "rain": "mm",
                "showers": "mm",
                "sunshine_duration": "s",
                "precipitation": "mm",
                "precipitation_probability": "%",
            },
            "hourly": {
                "time": [
                    int((midnight + timedelta(hours=offset)).timestamp())
                    for offset in range(-24, 25)
                ],
                "temperature_2m": [8] * 24 + [-2] * 25,
                "wind_gusts_10m": [10] * 24 + [35] + [10] * 24,
                "rain": [0] * 49,
                "showers": [0] * 24 + [0.2] + [0] * 24,
                "sunshine_duration": [0] * 10 + [1800] + [0] * 38,
                "precipitation": [0] * 24 + [0.2] + [0.1] * 24,
                "precipitation_probability": [12] * 24 + [65] + [32] * 24,
            },
        }

        points = parse_open_meteo(payload)
        today_summary = summarize_day(points, day, WARSAW)
        tomorrow_summary = summarize_day(points, tomorrow, WARSAW)

        self.assertEqual(today_summary["rain_periods"], ["23:00–24:00"])
        self.assertAlmostEqual(today_summary["precipitation_mm"], 0.2)
        self.assertEqual(today_summary["precipitation_probability_max"], 65)
        self.assertEqual(today_summary["gust_max"], 35)
        self.assertEqual(today_summary["sun_hours"], 0.5)
        self.assertEqual(today_summary["sun_periods"], ["09:00–10:00"])
        self.assertFalse(today_summary["frost"])
        self.assertFalse(today_summary["partial"])
        self.assertEqual(tomorrow_summary["rain_periods"], [])
        self.assertAlmostEqual(tomorrow_summary["precipitation_mm"], 2.4)
        self.assertEqual(tomorrow_summary["precipitation_probability_max"], 32)
        self.assertEqual(tomorrow_summary["frost_periods"], ["00:00–24:00"])
        self.assertEqual(tomorrow_summary["gust_max"], 10)
        self.assertTrue(tomorrow_summary["frost"])

    def test_frost_notification_respects_local_season_and_expiration(self):
        spring = date(2027, 4, 15)
        autumn = date(2027, 9, 15)

        def overnight(day):
            midnight = local_midnight(day, WARSAW)
            points = [
                ForecastPoint(midnight + timedelta(hours=hour), temp, 20, 0, 0)
                for hour, temp in [(1, -1), (2, -2), (3, 0)]
            ]
            return summarize_day(points, day, WARSAW)

        def message(day, hour, *summaries):
            now = datetime(day.year, day.month, day.day, hour, tzinfo=WARSAW)
            forecasts = {
                key: value
                for key, value in zip(("today", "tomorrow"), summaries, strict=False)
            }
            return frost_alert_message(forecasts, now, "Działka")

        april_frost = overnight(spring)
        self.assertIsNone(message(spring - timedelta(days=1), 23, april_frost))
        self.assertIn("01:00–03:00", message(spring, 0, april_frost))
        self.assertIsNone(message(spring, 3, april_frost))

        september_frost = overnight(autumn)
        day_after = autumn + timedelta(days=1)
        warning = message(autumn, 0, september_frost, overnight(day_after))
        self.assertIn("15.09", warning)
        self.assertNotIn("16.09", warning)
        self.assertIsNone(message(day_after, 0, overnight(day_after)))

    def test_frost_notification_formats_date_and_temperature_by_language(self):
        day = date(2027, 4, 15)
        now = local_midnight(day, WARSAW).astimezone(WARSAW)
        forecasts = {
            "today": {
                "date": day.isoformat(),
                "frost_until": (now + timedelta(hours=3)).timestamp(),
                "frost_periods": ["01:00–03:00"],
                "temperature_min": -2.5,
            },
        }

        self.assertIn(
            "**2027-04-15** · 01:00–03:00 · min. -2.5°C",
            frost_alert_message(forecasts, now, "Garden", "en"),
        )
        self.assertIn(
            "**15.04** · 01:00–03:00 · min. -2,5°C",
            frost_alert_message(forecasts, now, "Garden"),
        )


if __name__ == "__main__":
    unittest.main()
