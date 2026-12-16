"""Weather from Open-Meteo (free, no key).

Near dates (within the 16-day forecast window) get the forecast. Later dates get last year's observed
weather for the same calendar days, clearly labelled as a typical-weather guide, not a forecast.
"""

import datetime as dt

import requests
from smolagents import tool

from planner.config import HEADERS, HTTP_TIMEOUT

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
DAILY = "temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max"


def geocode(place: str) -> dict | None:
    """Open-Meteo matches one place name, so "Panaji, Goa, India" is tried whole, then as "Panaji"."""
    names = [place.strip()]
    first = place.split(",")[0].strip()
    if first and first != names[0]:
        names.append(first)
    for name in names:
        resp = requests.get(GEOCODE_URL, params={"name": name, "count": 1, "language": "en"},
                            headers=HEADERS, timeout=HTTP_TIMEOUT)
        resp.raise_for_status()
        results = resp.json().get("results") or []
        if results:
            return results[0]
    return None


@tool
def get_weather(place: str, start_date: str, days: int) -> str:
    """Weather for a place over the trip dates: daily max/min temperature (°C) and rain. Uses the
    forecast for dates in the next 16 days, otherwise last year's weather for the same days as a guide.

    Args:
        place: City or region name, e.g. "Munnar" or "Kyoto".
        start_date: First day of the trip, YYYY-MM-DD.
        days: Number of trip days (1-21).
    """
    try:
        start = dt.date.fromisoformat(start_date)
        days = max(1, min(int(days), 21))
        loc = geocode(place)
        if not loc:
            return f"Error: could not find a location called '{place}'. Try a nearby city name."
        end = start + dt.timedelta(days=days - 1)
        today = dt.date.today()
        params = {"latitude": loc["latitude"], "longitude": loc["longitude"], "timezone": "auto"}
        if start >= today and end <= today + dt.timedelta(days=15):
            label = "Forecast"
            url = FORECAST_URL
            params.update(daily=DAILY, start_date=start.isoformat(), end_date=end.isoformat())
        else:
            label = "Typical weather (same dates last year, not a forecast)"
            url = ARCHIVE_URL
            past_start = start.replace(year=today.year - 1) if start.year >= today.year else start
            past_end = past_start + dt.timedelta(days=days - 1)
            params.update(daily="temperature_2m_max,temperature_2m_min,precipitation_sum",
                          start_date=past_start.isoformat(), end_date=past_end.isoformat())
        resp = requests.get(url, params=params, headers=HEADERS, timeout=HTTP_TIMEOUT)
        resp.raise_for_status()
        return format_daily(resp.json().get("daily", {}), label, loc, start)
    except ValueError as exc:
        return f"Error: bad input ({exc}). Use start_date as YYYY-MM-DD."
    except Exception as exc:
        return f"Error: weather lookup failed ({type(exc).__name__}: {exc})"


def format_daily(daily: dict, label: str, loc: dict, trip_start: dt.date) -> str:
    name = ", ".join(x for x in [loc.get("name"), loc.get("admin1"), loc.get("country")] if x)
    lines = [f"{label} for {name}:"]
    tmax = daily.get("temperature_2m_max") or []
    tmin = daily.get("temperature_2m_min") or []
    rain = daily.get("precipitation_sum") or []
    prob = daily.get("precipitation_probability_max") or []
    for i in range(len(tmax)):
        day = trip_start + dt.timedelta(days=i)
        line = f"- Day {i + 1} ({day.isoformat()}): {tmin[i]}–{tmax[i]} °C, rain {rain[i] if i < len(rain) else '?'} mm"
        if i < len(prob) and prob[i] is not None:
            line += f" ({prob[i]}% chance)"
        lines.append(line)
    if len(lines) == 1:
        lines.append("No daily data returned.")
    return "\n".join(lines)
