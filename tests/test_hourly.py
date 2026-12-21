from datetime import datetime, timedelta, timezone

import pytest

from weather_cli import cli, hourly
from weather_cli.colours import colourise
from weather_cli.geocoding import Location

LOC = Location(lat=53.48, lon=-2.24, name="X, Y")


def zone_available(name):
    try:
        from zoneinfo import ZoneInfo

        ZoneInfo(name)
        return True
    except Exception:
        return False


needs_tzdata = pytest.mark.skipif(
    not zone_available("Europe/London"), reason="no timezone database installed"
)


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


def make(start, count, tz="Europe/London", offset=0, **overrides):
    stamps = [int((start + timedelta(hours=i)).timestamp()) for i in range(count)]
    data = {
        "timezone": tz,
        "utc_offset_seconds": offset,
        "hourly": {
            "time": stamps,
            "temperature_2m": [10.0 + i % 5 for i in range(count)],
            "apparent_temperature": [8.0 + i % 5 for i in range(count)],
            "precipitation_probability": [i % 100 for i in range(count)],
            "precipitation": [0.0 if i % 3 else 0.4 for i in range(count)],
            "wind_speed_10m": [12.0] * count,
            "weather_code": [3] * count,
        },
    }
    data["hourly"].update(overrides)
    return data


def test_fetch_requests_unix_times_and_an_extra_day(monkeypatch):
    seen = []
    monkeypatch.setattr(hourly, "get_json", lambda url, timeout=10: seen.append(url) or {})
    hourly.fetch(LOC, 3, "metric")
    url = seen[0]
    assert "forecast_days=4" in url
    assert "timeformat=unixtime" in url and "timezone=auto" in url
    for name in ("temperature_2m", "apparent_temperature", "precipitation_probability",
                 "precipitation", "wind_speed_10m", "weather_code"):
        assert name in url
    assert "fahrenheit" not in url

    hourly.fetch(LOC, 1, "imperial")
    assert "temperature_unit=fahrenheit" in seen[1]
    assert "wind_speed_unit=mph" in seen[1]
    assert "precipitation_unit=inch" in seen[1]


def test_today_starts_at_the_current_hour():
    rows = hourly.hours(make(utc(2026, 12, 19, 0), 24 * 4), 1, now=utc(2026, 12, 19, 14, 40))
    assert rows[0]["when"].strftime("%H:%M") == "14:00"
    assert rows[-1]["when"].strftime("%H:%M") == "23:00"
    assert len(rows) == 10


def test_multi_day_is_limited_to_the_requested_dates():
    rows = hourly.hours(make(utc(2026, 12, 19, 0), 24 * 5), 3, now=utc(2026, 12, 19, 0, 5))
    dates = sorted({r["when"].date().isoformat() for r in rows})
    assert dates == ["2026-12-19", "2026-12-20", "2026-12-21"]
    assert len(rows) == 72


def test_half_hour_timezones_keep_the_current_hour():
    data = make(utc(2026, 12, 19, 0, 30), 24, tz="Asia/Kolkata", offset=19800)
    rows = hourly.hours(data, 1, now=utc(2026, 12, 19, 9, 10))
    assert rows[0]["when"].strftime("%H:%M") == "14:00"


@needs_tzdata
def test_clocks_going_forward_skip_the_missing_hour():
    data = make(utc(2027, 3, 28, 0), 24)
    now = utc(2027, 3, 27, 12)
    rows = hourly.hours(data, 1, now=now)
    clocks = [r["when"].strftime("%H:%M") for r in rows]
    assert "01:00" not in clocks
    assert clocks[:3] == ["00:00", "02:00", "03:00"]
    assert len(rows) == 23
    out = hourly.render("Test", data, "metric", 1, now=now)
    assert "00:00 GMT" in out and "02:00 BST" in out


@needs_tzdata
def test_clocks_going_back_show_the_repeated_hour_with_zone_names():
    data = make(utc(2027, 10, 30, 23), 26)
    now = utc(2027, 10, 30, 12)
    rows = hourly.hours(data, 1, now=now)
    assert len(rows) == 25
    one_am = [r["when"].tzname() for r in rows if r["when"].strftime("%H:%M") == "01:00"]
    assert one_am == ["BST", "GMT"]
    out = hourly.render("Test", data, "metric", 1, now=now)
    assert "01:00 BST" in out and "01:00 GMT" in out


def test_normal_days_have_no_zone_labels():
    out = hourly.render("Test", make(utc(2026, 12, 19, 0), 48), "metric", 1, now=utc(2026, 12, 19, 10))
    assert "GMT" not in out


@pytest.mark.parametrize("zone_name", ["Not/AZone", None])
def test_unknown_timezone_falls_back_to_the_fixed_offset(zone_name):
    data = make(utc(2026, 12, 19, 0), 6, tz=zone_name, offset=3600)
    if zone_name is None:
        del data["timezone"]
    rows = hourly.hours(data, 1, now=utc(2026, 12, 18, 12))
    assert rows[0]["when"].strftime("%H:%M") == "01:00"


def test_missing_values_show_na_and_do_not_crash():
    data = make(
        utc(2026, 12, 19, 0), 3,
        temperature_2m=[None, 5.0, 5.0],
        precipitation_probability=[None, None, None],
        weather_code=[None, 3, 3],
    )
    del data["hourly"]["wind_speed_10m"]
    out = hourly.render("Test", data, "metric", 1, now=utc(2026, 12, 18, 12))
    first = [ln for ln in out.splitlines() if ln.startswith("00:00")][0]
    assert first.count("n/a") >= 4
    assert "rain n/a" in first and "wind n/a" in first


def test_empty_responses_say_so():
    assert "No hourly data available." in hourly.render("Test", {}, "metric", 1)
    assert "No hourly data available." in hourly.render("Test", {"hourly": {"time": []}}, "metric", 1)


def test_render_groups_by_date_with_headings():
    out = hourly.render("Test", make(utc(2026, 12, 19, 0), 72), "metric", 2, now=utc(2026, 12, 19, 0, 5))
    lines = out.splitlines()
    assert lines[1] == "Test"
    assert "Saturday 19 December" in lines and "Sunday 20 December" in lines
    assert "Monday 21 December" not in lines
    assert out.count("wind 12 km/h") == 48


def test_imperial_units_in_rows():
    out = hourly.render("Test", make(utc(2026, 12, 19, 0), 3), "imperial", 1, now=utc(2026, 12, 18, 12))
    assert "°F" in out and "mph" in out and "0.40 in" in out
    assert "°C" not in out and "km/h" not in out


def test_columns_line_up_with_mixed_widths():
    data = make(
        utc(2026, 12, 19, 0), 24,
        temperature_2m=[-12.0 if i % 2 else 5.0 for i in range(24)],
        weather_code=[57 if i % 2 else 0 for i in range(24)],
    )
    out = hourly.render("Test", data, "metric", 1, now=utc(2026, 12, 18, 12))
    rows = [ln for ln in out.splitlines() if ln[:2].isdigit()]
    assert len(rows) == 24
    assert len({ln.index("feels") for ln in rows}) == 1
    assert len({ln.index("wind") for ln in rows}) == 1


def test_hourly_output_is_coloured():
    data = make(utc(2026, 12, 19, 0), 3, precipitation=[0.0, 0.4, 7.5])
    out = colourise(hourly.render("Test", data, "metric", 1, now=utc(2026, 12, 18, 12)))
    assert "\033[1;33mSaturday 19 December\033[0m" in out
    assert "\033[2m00:00\033[0m" in out
    assert "\033[2m0.0 mm\033[0m" in out
    assert "\033[36m0.4 mm\033[0m" in out
    assert "\033[94m7.5 mm\033[0m" in out


def test_daily_colouring_is_unchanged_by_the_hourly_patterns():
    out = colourise("\nPlace\n\n2026-11-11  Rain   5–9°C  rain 3.2 mm\n")
    assert "\033[36mrain 3.2 mm\033[0m" in out
    assert "\033[2m2026-11-11\033[0m" in out


def test_days_default_depends_on_hourly():
    assert cli.parse_args(["X"]).days == 3
    assert cli.parse_args(["X", "-d", "5"]).days == 5
    assert cli.parse_args(["X", "--hourly"]).days == 1
    assert cli.parse_args(["X", "--hourly", "--days", "3"]).days == 3


def test_hourly_rejects_past():
    with pytest.raises(SystemExit) as e:
        cli.parse_args(["X", "--hourly", "--past"])
    assert e.value.code == 2


def test_hourly_flag_uses_the_hourly_report(monkeypatch):
    calls = {}

    def fake_fetch(loc, days, units):
        calls["fetch"] = (days, units)
        return {"fake": True}

    def fake_render(name, data, units, days):
        calls["render"] = (name, units, days)
        return "hourly report"

    monkeypatch.setattr(cli.hourly, "fetch", fake_fetch)
    monkeypatch.setattr(cli.hourly, "render", fake_render)
    monkeypatch.setattr(cli.forecast, "fetch", lambda *a, **k: pytest.fail("daily fetch used"))
    args = cli.parse_args(["X", "--hourly", "-d", "2", "-u", "imperial"])
    assert cli.build_report(LOC, args) == "hourly report"
    assert calls == {"fetch": (2, "imperial"), "render": ("X, Y", "imperial", 2)}


def test_without_hourly_the_daily_report_is_used(monkeypatch):
    monkeypatch.setattr(cli.hourly, "fetch", lambda *a, **k: pytest.fail("hourly fetch used"))
    monkeypatch.setattr(cli.forecast, "fetch", lambda loc, days, units, past: {"fake": 1})
    monkeypatch.setattr(cli, "render", lambda name, data, units, past, air_line=None: "daily report")
    assert cli.build_report(LOC, cli.parse_args(["X"])) == "daily report"


def test_hourly_api_failure_gives_a_clean_error(monkeypatch):
    monkeypatch.setattr(cli, "resolve_location", lambda words, *a, **k: LOC)

    def boom(loc, days, units):
        raise OSError("network down")

    monkeypatch.setattr(cli.hourly, "fetch", boom)
    with pytest.raises(SystemExit) as e:
        cli.main(["X", "--hourly"])
    assert str(e.value) == "Error: network down"