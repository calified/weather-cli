import os
import stat

import pytest

from weather_cli import cli, config, geocoding, store
from weather_cli.geocoding import Location

PLACE = Location(
    lat=12.3456, lon=65.4321, name="Quillfeather, Zephyria",
    city="Quillfeather", region="Zephyrshire", country="Zephyria",
    country_code="ZP", population=50_000,
)


def write_raw(text):
    folder = store.directory()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "config.ini").write_text(text, encoding="utf-8")


@pytest.mark.parametrize("key,text,expected", [
    ("units", "Imperial", "imperial"),
    ("days", "5", 5),
    ("watch_interval", "30", 30),
    ("privacy", "TRUE", True),
    ("privacy", "off", False),
    ("default_location", " Paris, Texas ", "Paris, Texas"),
    ("default_location", "none", ""),
])
def test_valid_values(key, text, expected):
    assert config.parse_value(key, text) == expected


@pytest.mark.parametrize("key,text", [
    ("units", "kelvin"), ("days", "0"), ("days", "8"), ("days", "x"),
    ("watch_interval", "0"), ("watch_interval", "1441"), ("privacy", "maybe"),
    ("default_location", "a\nb"), ("default_location", "x" * 101), ("colour", "red"),
])
def test_invalid_values(key, text):
    with pytest.raises(ValueError):
        config.parse_value(key, text)


def test_set_then_load_roundtrip_and_file_is_readable_text():
    assert config.set_value("units", "imperial") == "imperial"
    config.set_value("days", "5")
    config.set_value("privacy", "true")
    settings = config.load()
    assert settings["units"] == "imperial" and settings["days"] == 5 and settings["privacy"] is True
    assert settings["watch_interval"] == 15
    text = (store.directory() / "config.ini").read_text(encoding="utf-8")
    assert "[settings]" in text and "units = imperial" in text and "privacy = true" in text


def test_clearing_default_location_removes_it():
    config.set_value("default_location", "Paris, Texas")
    assert config.load()["default_location"] == "Paris, Texas"
    config.set_value("default_location", "none")
    assert config.load()["default_location"] == ""


def test_reset_removes_the_file_and_is_safe_twice():
    config.set_value("days", "4")
    config.reset()
    config.reset()
    assert config.load() == config.DEFAULTS


def test_unreadable_file_falls_back_to_defaults_with_a_warning(capsys):
    write_raw("this is not [[ an ini file")
    assert config.load() == config.DEFAULTS
    assert "could not read the configuration file" in capsys.readouterr().err


def test_unreadable_file_is_never_overwritten():
    write_raw("this is not [[ an ini file")
    with pytest.raises(store.StoreError):
        config.set_value("days", "4")
    assert (store.directory() / "config.ini").read_text(encoding="utf-8") == "this is not [[ an ini file"


def test_invalid_values_in_the_file_are_ignored_with_a_warning(capsys):
    write_raw("[settings]\ndays = 99\nunits = imperial\n")
    settings = config.load()
    assert settings["days"] == 3 and settings["units"] == "imperial"
    assert "days" in capsys.readouterr().err


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions only")
def test_files_and_folder_are_owner_only():
    config.set_value("days", "4")
    folder = store.directory()
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    assert stat.S_IMODE((folder / "config.ini").stat().st_mode) == 0o600


def test_default_folder_locations(monkeypatch, tmp_path):
    monkeypatch.delenv("WEATHER_CLI_HOME")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    expected = tmp_path / ("appdata" if os.name == "nt" else "xdg") / "weather-cli"
    assert store.directory() == expected


def test_cli_overrides_env_which_overrides_config(monkeypatch):
    settings = dict(config.DEFAULTS, units="imperial", days=5, watch_interval=30)
    assert cli.parse_args(["X"], settings).units == "imperial"
    monkeypatch.setenv("WEATHER_UNITS", "metric")
    assert cli.parse_args(["X"], settings).units == "metric"
    assert cli.parse_args(["X", "-u", "imperial"], settings).units == "imperial"
    monkeypatch.setenv("WEATHER_UNITS", "kelvin")
    assert cli.parse_args(["X"], settings).units == "imperial"


def test_config_days_and_interval_are_defaults_that_flags_override():
    settings = dict(config.DEFAULTS, days=5, watch_interval=30)
    assert cli.parse_args(["X"], settings).days == 5
    assert cli.parse_args(["X", "-d", "2"], settings).days == 2
    assert cli.parse_args(["X", "-w"], settings).every == 30
    assert cli.parse_args(["X", "-w", "-e", "7"], settings).every == 7


def test_config_days_applies_to_the_daily_table_only():
    settings = dict(config.DEFAULTS, days=5)
    assert cli.parse_args(["X", "--hourly"], settings).days == 1
    assert cli.parse_args(["X", "--hourly", "-d", "4"], settings).days == 4


def test_every_still_needs_watch_even_with_a_config_interval():
    with pytest.raises(SystemExit):
        cli.parse_args(["X", "-e", "5"], dict(config.DEFAULTS, watch_interval=30))


def test_privacy_comes_from_config_and_flags_override_it():
    on = dict(config.DEFAULTS, privacy=True)
    assert cli.parse_args(["X"]).privacy is False
    assert cli.parse_args(["X"], on).privacy is True
    assert cli.parse_args(["X", "--no-privacy"], on).privacy is False
    assert cli.parse_args(["X", "--privacy"]).privacy is True


def test_default_location_is_used_when_no_place_is_given(monkeypatch):
    monkeypatch.setattr(geocoding, "search", lambda name, count=20: [PLACE])
    monkeypatch.setattr(geocoding, "from_ip", lambda: pytest.fail("IP lookup used"))
    settings = dict(config.DEFAULTS, default_location="Quillfeather, Zephyrshire")
    assert cli.resolve_location([], settings).city == "Quillfeather"


def test_no_default_location_falls_back_to_ip(monkeypatch):
    monkeypatch.setattr(geocoding, "from_ip", lambda: Location(1.0, 2.0, "Somewhere, XX"))
    assert cli.resolve_location([]).name == "Somewhere, XX"


def test_config_commands(capsys):
    cli.main(["config", "set", "units", "imperial"])
    cli.main(["config", "set", "default_location", "Paris,", "Texas"])
    cli.main(["config", "show"])
    out = capsys.readouterr().out
    assert "Set units = imperial." in out
    assert "Set default_location." in out and "Paris" not in out.split("Settings")[0]
    assert "units" in out and "imperial" in out and "Paris, Texas" in out
    assert "File: " in out and "config.ini" in out
    cli.main(["config", "reset"])
    cli.main(["config", "show"])
    assert "(not set)" in capsys.readouterr().out


@pytest.mark.parametrize("argv", [
    ["config", "set", "units", "kelvin"],
    ["config", "set", "colour", "red"],
    ["config", "set", "days"],
    ["config", "bogus"],
])
def test_config_command_errors_are_clean(argv):
    with pytest.raises(SystemExit) as e:
        cli.main(argv)
    assert str(e.value).startswith("Error: ")