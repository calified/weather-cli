import re

from weather_cli.display import render

SAMPLE = {
    "current": {
        "weather_code": 3, "temperature_2m": 10.2,
        "apparent_temperature": 8.0, "wind_speed_10m": 12.0,
    },
    "daily": {
        "time": ["2026-11-13", "2026-11-14", "2026-11-15"],
        "weather_code": [61, 3, 0],
        "temperature_2m_max": [11, 10, 9],
        "temperature_2m_min": [5, 4, 3],
        "precipitation_probability_max": [None, 20, 5],
        "precipitation_sum": [3.2, 0.0, 0.0],
    },
}

def test_no_past_has_no_headings():
    out = render("Test", SAMPLE, "metric", 0)
    assert "Past" not in out
    assert "Forecast" not in out


def test_past_section_is_labelled():
    out = render("Test", SAMPLE, "metric", 1)
    assert "Past 1 day (recorded, not forecast)" in out
    assert "rain 3.2 mm" in out
    assert "Forecast" in out

SUN = {
    "current": SAMPLE["current"],
    "daily": {
        **SAMPLE["daily"],
        "sunrise": ["2026-11-13T07:12", "2026-11-14T07:14", "2026-11-15T07:16"],
        "sunset": ["2026-11-13T16:24", "2026-11-14T16:22", "2026-11-15T16:20"],
    },
}


def test_sun_times_are_shown_in_every_row():
    out = render("Test", SUN, "metric", 0)
    assert "sun 07:12–16:24" in out
    assert "sun 07:14–16:22" in out
    assert "sun 07:16–16:20" in out


def test_sun_times_also_show_for_past_days():
    out = render("Test", SUN, "metric", 1)
    past_row = [ln for ln in out.splitlines() if ln.startswith("2026-11-13")][0]
    assert past_row.endswith("sun 07:12–16:24")


def test_no_sun_column_when_data_is_missing():
    assert "sun" not in render("Test", SAMPLE, "metric", 0)


def test_missing_sun_value_shows_na():
    data = {"current": SUN["current"], "daily": {**SUN["daily"], "sunrise": [None, None, None]}}
    assert "sun n/a" in render("Test", data, "metric", 0)


def test_air_line_sits_under_the_now_line():
    out = render("Test", SAMPLE, "metric", 0, "Air: Fair (European AQI 34), PM2.5 9 ug/m3")
    lines = out.split("\n")
    assert lines[1] == "Test"
    assert lines[2].startswith("Now: ")
    assert lines[3] == "Air: Fair (European AQI 34), PM2.5 9 ug/m3"
    assert lines[4] == ""


def test_no_air_line_by_default_and_layout_unchanged():
    out = render("Test", SAMPLE, "metric", 0)
    assert "Air:" not in out
    assert out.split("\n")[3] == ""


def test_long_condition_names_keep_columns_aligned():
    data = {
        "current": SAMPLE["current"],
        "daily": {**SAMPLE["daily"], "weather_code": [57, 3, 0]},
    }
    rows = [ln for ln in render("Test", data, "metric", 0).splitlines() if ln.startswith("2026")]
    starts = {re.search(r"\d+–\d+°C", ln).start() for ln in rows}
    assert len(starts) == 1


def test_sun_column_lines_up_even_with_mixed_widths():
    data = {
        "current": SAMPLE["current"],
        "daily": {
            **SUN["daily"],
            "precipitation_probability_max": [5, 100, 40],
            "temperature_2m_max": [-3, 4, 12],
            "temperature_2m_min": [-12, 0, 6],
        },
    }
    rows = [ln for ln in render("Test", data, "metric", 0).splitlines() if ln.startswith("2026")]
    assert len({ln.index("sun ") for ln in rows}) == 1
    assert len({re.search(r"-?\d+–-?\d+°C", ln).start() for ln in rows}) == 1