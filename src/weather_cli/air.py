import urllib.parse

from .http import get_json

URL = "https://air-quality-api.open-meteo.com/v1/air-quality"

EUROPEAN = [
    (20, "Good"),
    (40, "Fair"),
    (60, "Moderate"),
    (80, "Poor"),
    (100, "Very poor"),
]
EUROPEAN_TOP = "Extremely poor"

US = [
    (50, "Good"),
    (100, "Moderate"),
    (150, "Unhealthy for sensitive groups"),
    (200, "Unhealthy"),
    (300, "Very unhealthy"),
]
US_TOP = "Hazardous"


def scale_for(units: str) -> str:
    return "us" if units == "imperial" else "european"


def band(value: int, scale: str) -> str:
    steps, top = (US, US_TOP) if scale == "us" else (EUROPEAN, EUROPEAN_TOP)
    for limit, name in steps:
        if value <= limit:
            return name
    return top


def fetch(loc, scale: str) -> dict:
    index = "us_aqi" if scale == "us" else "european_aqi"
    query = urllib.parse.urlencode({
        "latitude": loc.lat,
        "longitude": loc.lon,
        "current": f"{index},pm2_5",
    })
    data = get_json(f"{URL}?{query}", timeout=8)
    current = data["current"]
    return {"index": current.get(index), "pm25": current.get("pm2_5")}


def format_line(data: dict, scale: str) -> str:
    value = data["index"]
    if value is None:
        return "Air: no data for this location"
    value = round(value)
    name = "US AQI" if scale == "us" else "European AQI"
    line = f"Air: {band(value, scale)} ({name} {value})"
    pm = data["pm25"]
    if pm is not None:
        line += f", PM2.5 {pm:.0f} ug/m3"
    return line


def summary(loc, units: str) -> str:
    scale = scale_for(units)
    try:
        return format_line(fetch(loc, scale), scale)
    except (OSError, ValueError, KeyError, TypeError):
        return "Air: unavailable right now"