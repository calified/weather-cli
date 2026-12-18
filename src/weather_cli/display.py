from .codes import describe

LABELS = {
    "metric": {"temp": "°C", "wind": "km/h", "rain": "mm", "dp": 1},
    "imperial": {"temp": "°F", "wind": "mph", "rain": "in", "dp": 2},
}

MIN_CONDITION_WIDTH = 18


def _clock(value):
    if not value:
        return None
    return value.split("T")[-1][:5]


def _sun(d: dict, i: int) -> str:
    if "sunrise" not in d or "sunset" not in d:
        return ""
    rise, sset = _clock(d["sunrise"][i]), _clock(d["sunset"][i])
    if rise is None or sset is None:
        return "sun n/a"
    return f"sun {rise}–{sset}"


def _cells(d: dict, i: int, u: dict, is_past: bool) -> tuple:
    temp = f'{d["temperature_2m_min"][i]:.0f}–{d["temperature_2m_max"][i]:.0f}{u["temp"]}'
    if is_past:
        amount = d["precipitation_sum"][i]
        rain = "rain n/a" if amount is None else f'rain {amount:.{u["dp"]}f} {u["rain"]}'
    else:
        prob = d["precipitation_probability_max"][i]
        rain = "rain n/a" if prob is None else f"rain {prob}%"
    return d["time"][i], describe(d["weather_code"][i]), temp, rain, _sun(d, i)


def _table(rows: list, cond_width: int) -> list:
    temp_width = max(len(r[2]) for r in rows)
    rain_width = max(len(r[3]) for r in rows)
    lines = []
    for date, cond, temp, rain, sun in rows:
        line = f"{date}  {cond:<{cond_width}}  {temp:<{temp_width}}  {rain:<{rain_width}}"
        if sun:
            line += f"  {sun}"
        lines.append(line.rstrip())
    return lines


def render(place: str, w: dict, units: str = "metric", past: int = 0, air_line=None) -> str:
    u = LABELS[units]
    t, spd = u["temp"], u["wind"]
    cur, d = w["current"], w["daily"]
    cond_width = max([MIN_CONDITION_WIDTH] + [len(describe(c)) for c in d["weather_code"]])
    lines = [
        f"\n{place}",
        f'Now: {describe(cur["weather_code"])}, {cur["temperature_2m"]:.0f}{t} '
        f'(feels {cur["apparent_temperature"]:.0f}{t}), wind {cur["wind_speed_10m"]:.0f} {spd}',
    ]
    if air_line:
        lines.append(air_line)
    lines.append("")

    if past:
        s = "" if past == 1 else "s"
        lines.append(f"Past {past} day{s} (recorded, not forecast)")
        lines += _table([_cells(d, i, u, True) for i in range(past)], cond_width)
        lines.append("")
        lines.append("Forecast")

    lines += _table([_cells(d, i, u, False) for i in range(past, len(d["time"]))], cond_width)
    return "\n".join(lines) + "\n"