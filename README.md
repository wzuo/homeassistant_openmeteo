# OpenMeteo Forecast for Home Assistant

**OpenMeteo Forecast** adds a dashboard for today's and tomorrow's weather at one configured location. It shows periods of sunshine, rain, and frost, along with precipitation totals and probability, minimum and maximum temperatures, and wind gusts.

**Open-Meteo** provides hourly forecasts for the selected coordinates and automatically chooses a weather model. The integration uses the free, keyless endpoint for non-commercial use. [Open-Meteo pricing](https://open-meteo.com/en/pricing)

## Installation

1. Extract the deployment ZIP or use a checkout of this repository. Copy the `custom_components/openmeteo_forecast` folder into `/config/custom_components/` on your Home Assistant server. Create the destination directory if needed.
2. Copy `openmeteo-dashboard.yaml` into `/config/`.
3. Add the entry below to `configuration.yaml`. If you already have a `lovelace` section, add `openmeteo-forecast` under its `dashboards` mapping.

   ```yaml
   lovelace:
     dashboards:
       openmeteo-forecast:
         mode: yaml
         title: Weather Forecast
         icon: mdi:weather-partly-cloudy
         filename: openmeteo-dashboard.yaml
         show_in_sidebar: true
   ```

4. Restart Home Assistant. Go to **Settings → Devices & services → Add integration** and select **OpenMeteo Forecast**.
5. Set the forecast location and **Forecast language**. The form starts with Home Assistant's coordinates and time zone.
6. Open **Weather Forecast** or **Prognoza pogody** in the sidebar. If Home Assistant assigns an entity ID other than `sensor.openmeteo_forecast`, update both references in `openmeteo-dashboard.yaml` and refresh the dashboard.

## Forecast language

Select **English** or **Polski** for the sidebar, dashboard, forecast tab, and frost notifications. During setup, the default is Polish when Home Assistant's configured language is Polish, and English otherwise. Existing installations use Polish until a language is selected.

To change it later, go to **Settings → Devices & services → OpenMeteo Forecast**, open the integration entry's three-dot menu, and choose **Reconfigure**. The integration uses the dashboard URL and filename from the installation example to find and translate the dashboard automatically.

To upgrade an existing installation, replace the integration folder and restart Home Assistant. The existing dashboard entry in `configuration.yaml` provides the title shown before the integration loads. [Home Assistant YAML dashboard documentation](https://www.home-assistant.io/dashboards/dashboards/#adding-yaml-dashboards)

## Reading the forecast

- **Sunshine** is the sum of forecast sunshine durations across individual hours. The displayed intervals indicate hours with some expected sunshine.
- **Rain** indicates at least 0.1 mm of forecast rain and showers in an hourly window.
- **Total precipitation** includes rain and the water equivalent of forecast snow. **Precipitation probability** is the highest available hourly probability for the day.
- **Temperature and wind gusts** show the minimum and maximum values in the available data for the day. **Frost** shows the forecast periods with air temperatures below 0°C.
- Times use the location's configured time zone. The forecast refreshes every 30 minutes and at local midnight. The dashboard marks the summary as incomplete when forecast coverage is missing.

An alert appears in **Home Assistant Notifications** when the forecast predicts upcoming frost today or tomorrow. Alerts are active each year from **April 15 through September 15**, inclusive. The integration checks both the notification date and the forecast frost date in the location's time zone. The dashboard shows frost periods year-round.

## Data sent to Open-Meteo

Forecast requests send the configured latitude and longitude to Open-Meteo. [Open-Meteo API documentation](https://open-meteo.com/en/docs)

## License

The integration and dashboard configuration are released under the [MIT License](LICENSE). Forecast data are subject to Open-Meteo's terms. [Open-Meteo terms](https://open-meteo.com/en/terms)
