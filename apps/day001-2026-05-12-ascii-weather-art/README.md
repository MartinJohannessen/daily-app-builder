# ASCII Weather Art Dashboard

A visually rich terminal weather dashboard rendered entirely with ASCII/Unicode art. Uses [Open-Meteo](https://open-meteo.com/) and [ip-api.com](http://ip-api.com/) — no API key required.

## Features

- Auto-detects your location via IP geolocation
- Current conditions: temperature (°C/°F), feels-like, humidity, wind, UV index, visibility — all color-coded
- Large multi-line ASCII art icons for weather conditions (sun, clouds, rain, snow, storm)
- 5-day forecast bar chart using block characters (█)
- 24-hour hourly temperature sparkline using braille Unicode characters
- Optional `--city` flag to look up any city by name

## Install

```bash
pip install -r requirements.txt
```

## Run

```bash
# Auto-detect location
python weather.py

# Look up a specific city
python weather.py --city 'Tokyo'
python weather.py --city 'New York'
python weather.py --city 'London'
```

## Requirements

- Python 3.10+
- `requests`
- `rich`

## Data Sources

- Weather data: [Open-Meteo API](https://api.open-meteo.com/v1/forecast) (free, no key)
- Geocoding: [Open-Meteo Geocoding](https://geocoding-api.open-meteo.com/v1/search) (free, no key)
- IP geolocation: [ip-api.com](http://ip-api.com/json) (free, no key)
