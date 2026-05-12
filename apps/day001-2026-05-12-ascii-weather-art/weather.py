#!/usr/bin/env python3
"""ASCII Weather Art Dashboard - terminal weather using Open-Meteo and ip-api.com"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from typing import Optional

import requests
from rich import box
from rich.align import Align
from rich.columns import Columns
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

console = Console()

# ---------------------------------------------------------------------------
# ASCII art icons (at least 5 lines tall)
# ---------------------------------------------------------------------------

ASCII_ICONS = {
    "clear": r"""
    \ | /
   --( )--
    /|\
   / | \
  /  |  \
""",
    "partly_cloudy": r"""
    \ | /
   --( )--
    /|\
  __(   )__
 (  _____  )
""",
    "overcast": r"""
  __________
 (          )
(  ________  )
 (__________)
(____________)
""",
    "drizzle": r"""
  __________
 (          )
(____________)
  ' ' ' ' '
 ' ' ' ' ' '
""",
    "rain": r"""
  __________
 (          )
(____________)
 // // // //
// // // //
""",
    "snow": r"""
  __________
 (          )
(____________)
 * * * * * *
* * * * * *
""",
    "thunderstorm": r"""
  __________
 (          )
(____________)
    /\  /\
   /  \/  \\
""",
}

# ---------------------------------------------------------------------------
# WMO weather code mapping
# ---------------------------------------------------------------------------

WMO_CODES = {
    0: ("Clear Sky", "clear"),
    1: ("Mainly Clear", "clear"),
    2: ("Partly Cloudy", "partly_cloudy"),
    3: ("Overcast", "overcast"),
    45: ("Foggy", "overcast"),
    48: ("Icy Fog", "overcast"),
    51: ("Light Drizzle", "drizzle"),
    53: ("Moderate Drizzle", "drizzle"),
    55: ("Dense Drizzle", "drizzle"),
    56: ("Freezing Drizzle", "drizzle"),
    57: ("Heavy Freezing Drizzle", "drizzle"),
    61: ("Slight Rain", "rain"),
    63: ("Moderate Rain", "rain"),
    65: ("Heavy Rain", "rain"),
    66: ("Freezing Rain", "rain"),
    67: ("Heavy Freezing Rain", "rain"),
    71: ("Slight Snow", "snow"),
    73: ("Moderate Snow", "snow"),
    75: ("Heavy Snow", "snow"),
    77: ("Snow Grains", "snow"),
    80: ("Slight Showers", "rain"),
    81: ("Moderate Showers", "rain"),
    82: ("Violent Showers", "rain"),
    85: ("Snow Showers", "snow"),
    86: ("Heavy Snow Showers", "snow"),
    95: ("Thunderstorm", "thunderstorm"),
    96: ("Thunderstorm w/ Hail", "thunderstorm"),
    99: ("Thunderstorm w/ Heavy Hail", "thunderstorm"),
}


def wmo_info(code: int) -> tuple[str, str]:
    return WMO_CODES.get(code, ("Unknown", "overcast"))


# ---------------------------------------------------------------------------
# Data fetching
# ---------------------------------------------------------------------------

def fetch_location() -> dict:
    resp = requests.get("http://ip-api.com/json", timeout=5)
    resp.raise_for_status()
    return resp.json()


def geocode_city(city: str) -> dict:
    params = {"name": city, "count": 1, "language": "en", "format": "json"}
    resp = requests.get(
        "https://geocoding-api.open-meteo.com/v1/search", params=params, timeout=5
    )
    resp.raise_for_status()
    data = resp.json()
    results = data.get("results")
    if not results:
        raise ValueError(f"City not found: {city!r}")
    r = results[0]
    return {
        "city": r.get("name", city),
        "country": r.get("country", ""),
        "lat": r["latitude"],
        "lon": r["longitude"],
    }


def fetch_weather(lat: float, lon: float) -> dict:
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": [
            "temperature_2m",
            "apparent_temperature",
            "relative_humidity_2m",
            "wind_speed_10m",
            "wind_direction_10m",
            "uv_index",
            "visibility",
            "weather_code",
        ],
        "hourly": ["temperature_2m", "weather_code"],
        "daily": [
            "weather_code",
            "temperature_2m_max",
            "temperature_2m_min",
        ],
        "forecast_days": 6,
        "timezone": "auto",
        "wind_speed_unit": "kmh",
    }
    resp = requests.get(
        "https://api.open-meteo.com/v1/forecast", params=params, timeout=10
    )
    resp.raise_for_status()
    return resp.json()


# ---------------------------------------------------------------------------
# Rendering helpers
# ---------------------------------------------------------------------------

def celsius_to_fahrenheit(c: float) -> float:
    return c * 9 / 5 + 32


def temp_color(t: float) -> str:
    if t >= 35:
        return "bold red"
    if t >= 25:
        return "yellow"
    if t >= 10:
        return "green"
    if t >= 0:
        return "cyan"
    return "bold blue"


def wind_direction_label(deg: float) -> str:
    dirs = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
    idx = round(deg / 45) % 8
    return dirs[idx]


def build_header(city: str, country: str, wmo_code: int) -> Panel:
    now = datetime.now()
    description, icon_key = wmo_info(wmo_code)
    icon_lines = ASCII_ICONS.get(icon_key, ASCII_ICONS["overcast"]).strip("\n")

    text = Text()
    text.append(f"  {city}, {country}\n", style="bold white")
    text.append(f"  {now.strftime('%A, %B %d %Y  %H:%M')}\n", style="dim white")
    text.append(f"  {description}\n\n", style="bold cyan")

    icon_color = {
        "clear": "yellow",
        "partly_cloudy": "yellow",
        "overcast": "white",
        "drizzle": "blue",
        "rain": "blue",
        "snow": "bold white",
        "thunderstorm": "bold yellow",
    }.get(icon_key, "white")

    icon_text = Text(icon_lines, style=icon_color)
    table = Table.grid(padding=(0, 2))
    table.add_row(icon_text, text)

    return Panel(
        Align.center(table),
        title="[bold cyan]Weather Dashboard[/bold cyan]",
        border_style="cyan",
        box=box.DOUBLE,
    )


def build_current_conditions(current: dict) -> Panel:
    temp_c = current["temperature_2m"]
    temp_f = celsius_to_fahrenheit(temp_c)
    feels_c = current["apparent_temperature"]
    feels_f = celsius_to_fahrenheit(feels_c)
    humidity = current["relative_humidity_2m"]
    wind_speed = current["wind_speed_10m"]
    wind_dir_deg = current["wind_direction_10m"]
    wind_dir = wind_direction_label(wind_dir_deg)
    uv = current.get("uv_index", 0)
    visibility = current.get("visibility", 0)

    table = Table.grid(padding=(0, 3))
    table.add_column(style="dim white", min_width=18)
    table.add_column(min_width=22)

    def tc(val):
        return Text(str(val), style=temp_color(val))

    temp_text = Text()
    temp_text.append(f"{temp_c:.1f}°C", style=temp_color(temp_c))
    temp_text.append("  /  ", style="dim")
    temp_text.append(f"{temp_f:.1f}°F", style=temp_color(temp_c))

    feels_text = Text()
    feels_text.append(f"{feels_c:.1f}°C", style=temp_color(feels_c))
    feels_text.append("  /  ", style="dim")
    feels_text.append(f"{feels_f:.1f}°F", style=temp_color(feels_c))

    humidity_color = "cyan" if humidity > 70 else "green" if humidity > 40 else "yellow"
    uv_color = "red" if uv >= 8 else "yellow" if uv >= 3 else "green"
    vis_km = visibility / 1000 if visibility > 100 else visibility

    table.add_row("Temperature", temp_text)
    table.add_row("Feels Like", feels_text)
    table.add_row("Humidity", Text(f"{humidity}%", style=humidity_color))
    table.add_row("Wind", Text(f"{wind_speed:.1f} km/h  {wind_dir} ({wind_dir_deg:.0f}°)", style="blue"))
    table.add_row("UV Index", Text(f"{uv:.1f}", style=uv_color))
    table.add_row("Visibility", Text(f"{vis_km:.1f} km", style="white"))

    return Panel(table, title="[bold yellow]Current Conditions[/bold yellow]", border_style="yellow", box=box.ROUNDED)


def build_forecast(daily: dict) -> Panel:
    dates = daily["time"][:6]
    codes = daily["weather_code"][:6]
    highs = daily["temperature_2m_max"][:6]
    lows = daily["temperature_2m_min"][:6]

    all_temps = [t for t in highs + lows if t is not None]
    if not all_temps:
        return Panel("No forecast data", title="5-Day Forecast")

    t_min = min(all_temps)
    t_max = max(all_temps)
    bar_height = 8
    bar_width = 7

    columns = []
    for i, (date_str, code, high, low) in enumerate(zip(dates, codes, highs, lows)):
        if high is None or low is None:
            continue
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        day_name = dt.strftime("%a") if i > 0 else "Today"

        def scale(t):
            if t_max == t_min:
                return bar_height // 2
            return int((t - t_min) / (t_max - t_min) * (bar_height - 1))

        high_row = scale(high)
        low_row = scale(low)

        col_text = Text(justify="center")
        _, icon_key = wmo_info(code)
        icon_chars = {"clear": "*", "partly_cloudy": "~", "overcast": "#",
                      "drizzle": ".", "rain": "/", "snow": "*", "thunderstorm": "!"}
        icon_ch = icon_chars.get(icon_key, "?")

        col_text.append(f"{day_name:^{bar_width}}\n", style="bold white")
        col_text.append(f"{icon_ch:^{bar_width}}\n", style="cyan")

        for row in range(bar_height - 1, -1, -1):
            if low_row <= row <= high_row:
                col_text.append("█" * bar_width + "\n",
                                 style=temp_color((high + low) / 2))
            else:
                col_text.append(" " * bar_width + "\n")

        col_text.append(f"{high:.0f}°".center(bar_width) + "\n", style=temp_color(high))
        col_text.append(f"{low:.0f}°".center(bar_width) + "\n", style=temp_color(low))
        columns.append(col_text)

    return Panel(
        Columns(columns, equal=True, expand=True),
        title="[bold green]5-Day Forecast[/bold green]",
        border_style="green",
        box=box.ROUNDED,
    )


# ---------------------------------------------------------------------------
# Braille sparkline
# ---------------------------------------------------------------------------

BRAILLE_DOTS = [
    [0x01, 0x02, 0x04, 0x40],
    [0x08, 0x10, 0x20, 0x80],
]
BRAILLE_BASE = 0x2800


def braille_sparkline(values: list[float], width: int = 60) -> str:
    if not values:
        return ""
    mn, mx = min(values), max(values)
    if mx == mn:
        mx = mn + 1

    # Each braille char is 2 columns wide, 4 rows tall
    # We use 4 rows for resolution
    rows = 4
    num_chars = min(width, len(values) // 2)
    if num_chars < 1:
        num_chars = 1

    # Resample values to 2*num_chars points
    import math
    step = len(values) / (2 * num_chars)
    sampled = [values[min(int(i * step), len(values) - 1)] for i in range(2 * num_chars)]

    def to_row(v):
        return int((v - mn) / (mx - mn) * (rows - 1))

    chars = []
    for i in range(num_chars):
        l_val = sampled[i * 2]
        r_val = sampled[i * 2 + 1]
        l_row = to_row(l_val)
        r_row = to_row(r_val)
        code = BRAILLE_BASE
        # Left column: dots 0-3 from bottom
        for bit_row in range(rows):
            if bit_row <= l_row:
                code |= BRAILLE_DOTS[0][bit_row]
        # Right column
        for bit_row in range(rows):
            if bit_row <= r_row:
                code |= BRAILLE_DOTS[1][bit_row]
        chars.append(chr(code))
    return "".join(chars)


def build_sparkline(hourly: dict) -> Panel:
    temps = hourly["temperature_2m"][:24]
    times = hourly["time"][:24]

    if not temps:
        return Panel("No hourly data", title="Hourly Sparkline")

    mn = min(t for t in temps if t is not None)
    mx = max(t for t in temps if t is not None)
    clean = [t if t is not None else mn for t in temps]

    spark = braille_sparkline(clean, width=console.width - 10)

    label_start = datetime.strptime(times[0], "%Y-%m-%dT%H:%M").strftime("%H:%M")
    label_end = datetime.strptime(times[-1], "%Y-%m-%dT%H:%M").strftime("%H:%M")

    text = Text()
    text.append(f"  {mn:.1f}°C ", style=temp_color(mn))
    text.append(spark, style="bold cyan")
    text.append(f" {mx:.1f}°C  ", style=temp_color(mx))
    text.append(f"\n  {label_start}", style="dim")
    text.append(" " * max(0, len(spark) - 12), style="dim")
    text.append(f"{label_end}", style="dim")

    return Panel(
        text,
        title="[bold magenta]Next 24h Temperature Sparkline[/bold magenta]",
        border_style="magenta",
        box=box.ROUNDED,
    )


# ---------------------------------------------------------------------------
# Error panel
# ---------------------------------------------------------------------------

def show_error(message: str) -> None:
    console.print(
        Panel(
            f"[bold red]{message}[/bold red]",
            title="[red]Error[/red]",
            border_style="red",
            box=box.ROUNDED,
        )
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="ASCII Weather Art Dashboard")
    parser.add_argument("--city", type=str, default=None, help="City name to look up")
    args = parser.parse_args()

    with console.status("[cyan]Detecting location...[/cyan]"):
        try:
            if args.city:
                geo = geocode_city(args.city)
                city = geo["city"]
                country = geo["country"]
                lat = geo["lat"]
                lon = geo["lon"]
            else:
                loc = fetch_location()
                city = loc.get("city", "Unknown")
                country = loc.get("country", "")
                lat = loc.get("lat", 0)
                lon = loc.get("lon", 0)
        except requests.exceptions.ConnectionError:
            show_error("Network error: could not connect. Check your internet connection.")
            sys.exit(1)
        except requests.exceptions.Timeout:
            show_error("Request timed out while detecting location.")
            sys.exit(1)
        except ValueError as e:
            show_error(str(e))
            sys.exit(1)
        except Exception as e:
            show_error(f"Location detection failed: {e}")
            sys.exit(1)

    with console.status(f"[cyan]Fetching weather for {city}...[/cyan]"):
        try:
            weather = fetch_weather(lat, lon)
        except requests.exceptions.ConnectionError:
            show_error("Network error: could not fetch weather data.")
            sys.exit(1)
        except requests.exceptions.Timeout:
            show_error("Request timed out while fetching weather.")
            sys.exit(1)
        except Exception as e:
            show_error(f"Weather fetch failed: {e}")
            sys.exit(1)

    current = weather.get("current", {})
    hourly = weather.get("hourly", {})
    daily = weather.get("daily", {})

    wmo_code = current.get("weather_code", 0)

    console.print(build_header(city, country, wmo_code))
    console.print(build_current_conditions(current))
    console.print(build_forecast(daily))
    console.print(build_sparkline(hourly))


if __name__ == "__main__":
    main()
