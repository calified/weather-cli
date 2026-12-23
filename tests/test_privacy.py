import sys
import time

import pytest

from weather_cli import cli, config, forecast, geocoding, hourly, places, store
from weather_cli.geocoding import Location

SECRETS = ["Quillfeather", "Zephyrshire", "Zephyria", "12.3456", "65.4321", "12.35", "65.43", "myhideout"]

PLACE = Location(
    lat=12.3456, lon=65.4321, name="Quillfeather, Zephyria",
    city="Quillfeather", region="Zephyrshire", country="Zephyria",
    country_code="ZP", population=50_000,
)

DAILY = {
    "current": {"weather_code": 3, "temperature_2m": 10.0,
                "apparent_temperature": 8.0, "wind_speed_10m": 12.0},
    "daily": {
        "time": ["2026-12-19", "2026-12-20", "2026-12-21"],
        "weather_code": [61, 3, 0],
        "temperature_2m_max": [11, 10, 9],
        "temperature_2m_min": [5, 4, 3],
        "precipitation_probability_max": [10, 20, 5],
        "precipitation_sum": [0, 0, 0],
    },
}


def hourly_data():
    start = int(time.time())
    n = 30
    return {
        "timezone": "UTC", "utc_offset_seconds": 0,
        "hourly": {
            "time": [start + 3600 * i for i in range(n)],
            "temperature_2m": [10.0] * n, "apparent_temperature": [8.0] * n,
            "precipitation_probability": [20] * n, "precipitation": [0.0] * n,
            "wind_speed_10m": [12.0] * n, "weather_code": [3] * n,
        },
    }


@pytest.fixture
def world(monkeypatch):
    monkeypatch.setattr(geocoding, "search", lambda name, count=20: [PLACE])
    monkeypatch.setattr(geocoding, "from_ip", lambda: PLACE)
    monkeypatch.setattr(cli.picker, "can_ask", lambda: False)
    calls = []
    monkeypatch.setattr(forecast, "fetch", lambda loc, *a, **k: calls.append(loc) or DAILY)
    monkeypatch.setattr(hourly, "fetch", lambda loc, *a, **k: calls.append(loc) or hourly_data())
    return calls


def everything(argv, capsys):
    try:
        cli.main(argv)
        code = ""
    except SystemExit as e:
        code = str(e.code) if isinstance(e.code, str) else ""
    captured = capsys.readouterr()
    return captured.out + "\n" + captured.err + "\n" + code


def assert_no_location(text):
    for secret in SECRETS:
        assert secret.lower() not in text.lower(), f"leaked {secret!r} in:\n{text}"


def test_control_normal_mode_does_show_the_location(world, capsys):
    text = everything(["Quillfeather"], capsys)
    assert "Quillfeather, Zephyria" in text


def test_daily_report_hides_the_location(world, capsys):
    text = everything(["Quillfeather", "--privacy"], capsys)
    assert "Private Location" in text and "Overcast" in text
    assert_no_location(text)


def test_daily_report_with_past_days_hides_the_location(world, capsys):
    assert_no_location(everything(["Quillfeather", "--privacy", "-p", "1"], capsys))


def test_hourly_report_hides_the_location(world, capsys):
    text = everything(["Quillfeather", "--privacy", "--hourly", "--days", "2"], capsys)
    assert "Private Location" in text and "rain 20%" in text
    assert_no_location(text)


def test_detected_location_is_hidden_too(monkeypatch, capsys):
    monkeypatch.setattr(geocoding, "from_ip", lambda: pytest.fail("from_ip called"))
    text = everything(["--privacy"], capsys)
    assert "privacy mode is on" in text
    assert "not looked up from your IP address" in text
    assert_no_location(text)


def test_privacy_no_place_no_default_does_not_call_from_ip_and_explains(monkeypatch, capsys):
    monkeypatch.setattr(geocoding, "from_ip", lambda: pytest.fail("from_ip called"))
    text = everything(["--privacy"], capsys)
    assert "privacy mode is on" in text
    assert "not looked up from your IP address" in text
    assert "weather London" in text
    assert "weather config set default_location @home" in text
    assert_no_location(text)


def test_privacy_with_default_location_never_calls_from_ip(monkeypatch, capsys):
    monkeypatch.setattr(geocoding, "from_ip", lambda: pytest.fail("from_ip called"))
    places.save("home", "Quillfeather, Zephyrshire", PLACE)
    config.set_value("default_location", "@home")
    monkeypatch.setattr(forecast, "fetch", lambda *a, **k: DAILY)
    monkeypatch.setattr(geocoding, "search", lambda *a, **k: pytest.fail("search called"))
    monkeypatch.setattr(geocoding, "find", lambda *a, **k: pytest.fail("find called"))
    text = everything(["--privacy"], capsys)
    assert "Private Location" in text
    assert_no_location(text)


def test_privacy_with_place_never_calls_from_ip(world, capsys):
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(geocoding, "from_ip", lambda: pytest.fail("from_ip called"))
    try:
        text = everything(["Quillfeather", "--privacy"], capsys)
    finally:
        monkeypatch.undo()
    assert "Private Location" in text
    assert_no_location(text)


def test_privacy_off_still_uses_from_ip(monkeypatch, capsys):
    seen = []
    monkeypatch.setattr(geocoding, "from_ip", lambda: seen.append(True) or PLACE)
    monkeypatch.setattr(forecast, "fetch", lambda *a, **k: DAILY)
    text = everything([], capsys)
    assert seen == [True]
    assert "Quillfeather, Zephyria" in text


def test_the_real_location_is_still_used_for_the_request(world, capsys):
    everything(["Quillfeather", "--privacy"], capsys)
    everything(["Quillfeather", "--privacy", "--hourly"], capsys)
    assert [(loc.lat, loc.lon) for loc in world] == [(12.3456, 65.4321)] * 2


def test_not_found_error_does_not_echo_the_place(monkeypatch, capsys):
    monkeypatch.setattr(geocoding, "search", lambda name, count=20: [])
    text = everything(["Quillfeather", "--privacy"], capsys)
    assert "Couldn't find that place." in text
    assert_no_location(text)
    assert "Quillfeather" in everything(["Quillfeather"], capsys)


def test_not_found_with_a_region_does_not_echo_it(world, capsys):
    text = everything(["Quillfeather,", "Zephyrshire", "--privacy"], capsys)
    assert_no_location(text)
    text = everything(["Quillfeather,", "Narnia", "--privacy"], capsys)
    assert "Narnia" not in text and "Couldn't find that place." in text


def test_api_errors_are_scrubbed(monkeypatch, world, capsys):
    def boom(loc, *a, **k):
        raise OSError(f"failed for {loc.name} at {loc.lat},{loc.lon} (Zephyrshire)")

    monkeypatch.setattr(forecast, "fetch", boom)
    text = everything(["Quillfeather", "--privacy"], capsys)
    assert text.count("[hidden]") >= 2 and "Error: failed for" in text
    assert_no_location(text)
    assert "Quillfeather" in everything(["Quillfeather"], capsys)


def test_ambiguous_names_never_print_candidates_in_privacy_mode(monkeypatch, world, capsys):
    other = Location(1.0, 2.0, "x", city="Quillfeather", region="Zephyrshire", country="Zephyria",
                     country_code="ZP", population=49_000)
    monkeypatch.setattr(geocoding, "search", lambda name, count=20: [PLACE, other])
    monkeypatch.setattr(cli.picker, "can_ask", lambda: True)
    monkeypatch.setattr("builtins.input", lambda: pytest.fail("prompted"))
    text = everything(["Quillfeather", "--privacy"], capsys)
    assert "ambiguous or misspelled" in text
    assert_no_location(text)


def test_typo_notes_are_generic_in_privacy_mode(monkeypatch, world, capsys):
    monkeypatch.setattr(geocoding, "search", lambda name, count=20: [PLACE])
    text = everything(["Quillfeathr", "--privacy"], capsys)
    assert_no_location(text)


def test_unknown_alias_does_not_echo_the_alias(world, capsys):
    text = everything(["@myhideout", "--privacy"], capsys)
    assert "no saved location with that name" in text
    assert_no_location(text)
    assert "myhideout" in everything(["@myhideout"], capsys)


def test_locations_listing_is_hidden_in_privacy_mode(world, capsys):
    places.save("myhideout", "Quillfeather, Zephyrshire", PLACE)
    places.save("other", "Quillfeather, Zephyrshire", PLACE)
    text = everything(["locations", "--privacy"], capsys)
    assert "2 saved location(s)" in text
    assert_no_location(text)
    assert "@myhideout  Quillfeather, Zephyrshire" in everything(["locations"], capsys)


def test_save_and_remove_echo_nothing_identifying(world, capsys):
    text = everything(["save", "Quillfeather", "--name", "myhideout", "--privacy"], capsys)
    assert "Saved." in text
    assert_no_location(text)
    text = everything(["remove", "myhideout", "--privacy"], capsys)
    assert "Removed." in text
    assert_no_location(text)
    text = everything(["remove", "myhideout", "--privacy"], capsys)
    assert "no saved location with that name" in text
    assert_no_location(text)


def test_config_show_hides_the_default_location_and_the_path(world, capsys):
    config.set_value("default_location", "Quillfeather, Zephyrshire")
    text = everything(["config", "show", "--privacy"], capsys)
    assert "(hidden)" in text and "File:" not in text
    assert_no_location(text)
    assert "Quillfeather, Zephyrshire" in everything(["config", "show"], capsys)


def test_config_set_default_location_does_not_echo_it(world, capsys):
    text = everything(["config", "set", "default_location", "Quillfeather", "--privacy"], capsys)
    assert "Set default_location." in text
    assert_no_location(text)


def watch_text(monkeypatch, capsys, argv, loops=2):
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(cli, "clear_screen", lambda: print("<CLEAR>"))
    sleeps = []

    def fake_sleep(seconds):
        sleeps.append(seconds)
        if len(sleeps) >= loops:
            raise KeyboardInterrupt

    monkeypatch.setattr(cli.time, "sleep", fake_sleep)
    return everything(argv, capsys)


def test_watch_mode_hides_the_location_and_failures(monkeypatch, world, capsys):
    state = {"n": 0}

    def flaky(loc, *a, **k):
        state["n"] += 1
        if state["n"] > 1:
            raise OSError(f"lost {loc.name} {loc.lat}")
        return DAILY

    monkeypatch.setattr(forecast, "fetch", flaky)
    text = watch_text(monkeypatch, capsys, ["Quillfeather", "--privacy", "--watch"])
    assert "Update failed" in text and "Private Location" in text
    assert_no_location(text)


def test_privacy_setting_in_the_config_applies_and_flags_override(world, capsys):
    config.set_value("privacy", "true")
    assert_no_location(everything(["Quillfeather"], capsys))
    assert "Quillfeather, Zephyria" in everything(["Quillfeather", "--no-privacy"], capsys)


def test_the_flag_never_changes_the_saved_configuration(world, capsys):
    everything(["Quillfeather", "--privacy"], capsys)
    assert not (store.directory() / "config.ini").exists()
    config.set_value("units", "imperial")
    everything(["Quillfeather", "--privacy"], capsys)
    assert "privacy" not in (store.directory() / "config.ini").read_text(encoding="utf-8")


def test_no_debug_output_or_logs_are_written(world, capsys, tmp_path):
    everything(["Quillfeather", "--privacy"], capsys)
    files = [p for p in (tmp_path).rglob("*") if p.is_file()]
    assert files == []