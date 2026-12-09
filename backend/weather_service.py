from __future__ import annotations

import asyncio
import json
import urllib.request
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel

OPEN_METEO_URL = (
    "https://api.open-meteo.com/v1/forecast"
    "?latitude=17.3850&longitude=78.4867"
    "&current=temperature_2m,precipitation,wind_speed_10m,weather_code"
)

WMO_CODE_LABELS: dict[int, str] = {
    0: "Clear Sky",
    1: "Mainly Clear",
    2: "Partly Cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Rime Fog",
    51: "Light Drizzle",
    53: "Moderate Drizzle",
    55: "Dense Drizzle",
    61: "Light Rain",
    63: "Moderate Rain",
    65: "Heavy Rain",
    71: "Light Snow",
    80: "Rain Showers",
    81: "Heavy Showers",
    82: "Violent Showers",
    95: "Thunderstorm",
    96: "Thunderstorm + Hail",
    99: "Severe Thunderstorm",
}


class WeatherTelemetry(BaseModel):
    """Real-time meteorological telemetry for the Hyderabad sector."""

    temperature_c: float = 29.4
    precipitation_mm: float = 0.0
    wind_speed_kmh: float = 12.6
    weather_code: int = 2
    condition: str = "Partly Cloudy"
    source: Literal["OPEN_METEO_LIVE", "FALLBACK_SENSOR"] = "FALLBACK_SENSOR"
    updated_at: str = ""


def describe_wmo_code(code: int) -> str:
    """Translate a WMO weather code into a concise human-readable condition."""
    return WMO_CODE_LABELS.get(code, f"Code {code}")


def _fetch_open_meteo_sync() -> WeatherTelemetry:
    req = urllib.request.Request(
        OPEN_METEO_URL,
        headers={"User-Agent": "SANJEEVANI-5/1.2"},
    )
    with urllib.request.urlopen(req, timeout=3.5) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    current = data.get("current") or {}
    temp = float(current.get("temperature_2m", 29.4))
    precip = float(current.get("precipitation", 0.0))
    wind = float(current.get("wind_speed_10m", 12.6))
    code = int(current.get("weather_code", 2))

    return WeatherTelemetry(
        temperature_c=round(temp, 1),
        precipitation_mm=round(precip, 1),
        wind_speed_kmh=round(wind, 1),
        weather_code=code,
        condition=describe_wmo_code(code),
        source="OPEN_METEO_LIVE",
        updated_at=datetime.now(timezone.utc).strftime("%H:%M:%S"),
    )


async def fetch_hyderabad_weather(previous: WeatherTelemetry | None = None) -> WeatherTelemetry:
    """Fetch live Open-Meteo telemetry for Hyderabad with silent offline fallback."""
    try:
        return await asyncio.to_thread(_fetch_open_meteo_sync)
    except Exception:
        if previous is not None:
            return previous
        return WeatherTelemetry(
            temperature_c=29.4,
            precipitation_mm=0.2,
            wind_speed_kmh=13.4,
            weather_code=2,
            condition="Partly Cloudy",
            source="FALLBACK_SENSOR",
            updated_at=datetime.now(timezone.utc).strftime("%H:%M:%S"),
        )
