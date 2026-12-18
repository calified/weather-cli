import pytest

from weather_cli import air
from weather_cli.geocoding import Location

LOC = Location(lat=53.48, lon=-2.24, name="Manchester, United Kingdom")


@pytest.mark.parametrize("value,expected", [
    (0, "Good"), (20, "Good"), (21, "Fair"), (40, "Fair"), (41, "Moderate"),
    (60, "Moderate"), (61, "Poor"), (80, "Poor"), (81, "Very poor"),
    (100, "Very poor"), (101, "Extremely poor"), (250, "Extremely poor"),
])
def test_european_bands(value, expected):
    assert air.band(value, "european") == expected


@pytest.mark.parametrize("value,expected", [
    (0, "Good"), (50, "Good"), (51, "Moderate"), (100, "Moderate"),
    (101, "Unhealthy for sensitive groups"), (150, "Unhealthy for sensitive groups"),
    (151, "Unhealthy"), (200, "Unhealthy"), (201, "Very unhealthy"),
    (300, "Very unhealthy"), (301, "Hazardous"), (500, "Hazardous"),
])
def test_us_bands(value, expected):
    assert air.band(value, "us") == expected


def test_scale_follows_units():
    assert air.scale_for("metric") == "european"
    assert air.scale_for("imperial") == "us"


def test_format_line_european():
    line = air.format_line({"index": 33.6, "pm25": 9.2}, "european")
    assert line == "Air: Fair (European AQI 34), PM2.5 9 ug/m3"


def test_format_line_us():
    line = air.format_line({"index": 162, "pm25": 71.0}, "us")
    assert line == "Air: Unhealthy (US AQI 162), PM2.5 71 ug/m3"


def test_format_line_without_pm25():
    assert air.format_line({"index": 10, "pm25": None}, "european") == "Air: Good (European AQI 10)"


def test_format_line_with_no_data():
    assert air.format_line({"index": None, "pm25": None}, "european") == "Air: no data for this location"


def test_fetch_asks_for_the_right_index(monkeypatch):
    seen = []

    def fake_get_json(url, timeout=10):
        seen.append(url)
        return {"current": {"european_aqi": 12, "us_aqi": 40, "pm2_5": 3.0}}

    monkeypatch.setattr(air, "get_json", fake_get_json)

    assert air.fetch(LOC, "european") == {"index": 12, "pm25": 3.0}
    assert "current=european_aqi%2Cpm2_5" in seen[0]
    assert seen[0].startswith("https://air-quality-api.open-meteo.com/v1/air-quality?")

    assert air.fetch(LOC, "us") == {"index": 40, "pm25": 3.0}
    assert "current=us_aqi%2Cpm2_5" in seen[1]


def test_summary_uses_units_to_pick_scale(monkeypatch):
    monkeypatch.setattr(
        air, "get_json",
        lambda url, timeout=10: {"current": {"european_aqi": 30, "us_aqi": 70, "pm2_5": 5.0}},
    )
    assert "European AQI 30" in air.summary(LOC, "metric")
    assert "US AQI 70" in air.summary(LOC, "imperial")


@pytest.mark.parametrize("failure", [OSError("offline"), ValueError("bad json"), KeyError("current")])
def test_summary_never_raises(monkeypatch, failure):
    def boom(url, timeout=10):
        raise failure

    monkeypatch.setattr(air, "get_json", boom)
    assert air.summary(LOC, "metric") == "Air: unavailable right now"