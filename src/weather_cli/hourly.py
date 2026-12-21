import urllib.parse
from datetime import datetime, timedelta, timezone

from .codes import describe
from .display import LABELS
from .http import get_json

WEEKDAYS = (
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
)
MONTHS = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)

VARIABLES = (
    "temperature_2m,apparent_temperature,precipitation_probability,"
    "precipitation,wind_speed_10m,weather_code"
)

MIN_CONDITION_WIDTH = 18


def fetch(loc, days: int, units: str = "metric") -> dict:
    params = {
        "latitude": loc.lat,
        "longitude": loc.lon,
        "hourly": VARIABLES,
        "timezone": "auto",
        "timeformat": "unixtime",
        "forecast_days": days + 1,
    }
    if units == "imperial":
        params["temperature_unit"] = "fahrenheit"
        params["wind_speed_unit"] = "mph"
        params["precipitation_unit"] = "inch"
    query = urllib.parse.urlencode(params)
    return get_json(f"https://api.open-meteo.com/v1/forecast?{query}")


def _zone(data: dict):
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo(data["timezone"])
    except Exception:
        return timezone(timedelta(seconds=data.get("utc_offset_seconds") or 0))


def _at(hourly: dict, key: str, i: int):
    values = hourly.get(key) or []
    return values[i] if i < len(values) else None


def hours(data: dict, days: int, now=None) -> list:
    hourly = data.get("hourly") or {}
    zone = _zone(data)
    cutoff = (now or datetime.now(timezone.utc)).timestamp() - 3600
    rows = []
    dates = []
    for i, stamp in enumerate(hourly.get("time") or []):
        if stamp <= cutoff:
            continue
        when = datetime.fromtimestamp(stamp, zone)
        if when.date() not in dates:
            if len(dates) == days:
                break
            dates.append(when.date())
        rows.append({
            "when": when,
            "temp": _at(hourly, "temperature_2m", i),
            "feels": _at(hourly, "apparent_temperature", i),
            "prob": _at(hourly, "precipitation_probability", i),
            "amount": _at(hourly, "precipitation", i),
            "wind": _at(hourly, "wind_speed_10m", i),
            "code": _at(hourly, "weather_code", i),
        })
    return rows


def _num(value, spec: str, suffix: str = "") -> str:
    return "n/a" if value is None else f"{value:{spec}}{suffix}"


def _cells(row: dict, u: dict, show_zone: bool) -> tuple:
    when = row["when"]
    clock = when.strftime("%H:%M") + (f" {when.tzname()}" if show_zone else "")
    cond = "n/a" if row["code"] is None else describe(row["code"])
    prob = "rain n/a" if row["prob"] is None else f'rain {row["prob"]:.0f}%'
    return (
        clock,
        cond,
        _num(row["temp"], ".0f", u["temp"]),
        "feels " + _num(row["feels"], ".0f", u["temp"]),
        prob,
        _num(row["amount"], f'.{u["dp"]}f', f' {u["rain"]}'),
        "wind " + _num(row["wind"], ".0f", f' {u["wind"]}'),
    )


def _heading(day) -> str:
    return f"{WEEKDAYS[day.weekday()]} {day.day} {MONTHS[day.month - 1]}"


def render(place: str, data: dict, units: str = "metric", days: int = 1, now=None) -> str:
    u = LABELS[units]
    rows = hours(data, days, now)
    if not rows:
        return f"\n{place}\n\nNo hourly data available.\n"

    groups = {}
    for row in rows:
        groups.setdefault(row["when"].date(), []).append(row)

    table = {}
    for day, group in groups.items():
        mixed = len({r["when"].utcoffset() for r in group}) > 1
        table[day] = [_cells(r, u, mixed) for r in group]

    every = [cells for cells_list in table.values() for cells in cells_list]
    widths = [max(len(c[i]) for c in every) for i in range(7)]
    widths[1] = max(widths[1], MIN_CONDITION_WIDTH)

    lines = [f"\n{place}"]
    for day, cells_list in table.items():
        lines.append("")
        lines.append(_heading(day))
        for clock, cond, temp, feels, prob, amount, wind in cells_list:
            line = (
                f"{clock:<{widths[0]}}  {cond:<{widths[1]}}  {temp:>{widths[2]}}  "
                f"{feels:<{widths[3]}}  {prob:<{widths[4]}}  {amount:>{widths[5]}}  {wind}"
            )
            lines.append(line.rstrip())
    return "\n".join(lines) + "\n"