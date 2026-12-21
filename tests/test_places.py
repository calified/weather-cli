import os
import stat

import pytest

from weather_cli import cli, forecast, geocoding, places, store
from weather_cli.geocoding import Location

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


@pytest.fixture
def world(monkeypatch):
    monkeypatch.setattr(geocoding, "search", lambda name, count=20: [PLACE])
    monkeypatch.setattr(geocoding, "from_ip", lambda: pytest.fail("IP lookup used"))
    monkeypatch.setattr(cli.picker, "can_ask", lambda: False)
    seen = []
    monkeypatch.setattr(forecast, "fetch", lambda loc, *a, **k: seen.append(loc) or DAILY)
    return seen


def run(argv):
    try:
        cli.main(argv)
    except SystemExit as e:
        return str(e.code)


def test_names():
    assert places.normalise(" @Home ") == "home"
    assert places.valid("home-2_x") and not places.valid("my home") and not places.valid("")
    assert not places.valid("x" * 33) and not places.valid("a/b")


def test_label_has_no_coordinates():
    assert places.label_for(PLACE) == "Quillfeather, Zephyrshire"
    assert places.label_for(Location(1.0, 2.0, "x", city="Singapore", region="Singapore")) == "Singapore"
    assert places.label_for(Location(1.0, 2.0, "x", city="Reykjavik", country="Iceland")) == "Reykjavik, Iceland"
    with pytest.raises(ValueError):
        places.label_for(Location(1.0, 2.0, "Somewhere, XX"))


def test_save_list_remove_roundtrip(world, capsys):
    assert run(["save", "Quillfeather", "--name", "Home"]) is None
    assert run(["save", "Quillfeather", "--name", "work"]) is None
    assert run(["save", "Quillfeather", "--name", "work"]) is None
    out = capsys.readouterr().out
    assert out.count("Saved @home.") == 1 and "Updated @work." in out
    run(["locations"])
    listing = capsys.readouterr().out
    assert "@home  Quillfeather, Zephyrshire" in listing and "@work  Quillfeather, Zephyrshire" in listing
    run(["remove", "@home"])
    assert "Removed @home." in capsys.readouterr().out
    assert places.load() == {"work": "Quillfeather, Zephyrshire"}


def test_the_file_holds_only_names_not_coordinates_or_ips(world):
    run(["save", "Quillfeather", "--name", "home"])
    text = (store.directory() / "locations.ini").read_text(encoding="utf-8")
    assert text.strip() == "[locations]\nhome = Quillfeather, Zephyrshire"
    assert "12.3456" not in text and "65.4321" not in text


@pytest.mark.skipif(os.name == "nt", reason="POSIX permissions only")
def test_locations_file_is_owner_only(world):
    run(["save", "Quillfeather", "--name", "home"])
    assert stat.S_IMODE((store.directory() / "locations.ini").stat().st_mode) == 0o600


def test_ip_locations_are_never_saved(world):
    assert "give a place to save" in run(["save", "--name", "home"])
    assert places.load() == {}


def test_save_needs_a_valid_name(world):
    assert "give it a name" in run(["save", "Quillfeather"])
    assert "letters, numbers" in run(["save", "Quillfeather", "--name", "my home"])
    assert places.load() == {}


def test_weather_at_alias_uses_the_real_location(world, capsys):
    run(["save", "Quillfeather", "--name", "home"])
    capsys.readouterr()
    assert run(["@home"]) is None
    assert world[-1].lat == 12.3456 and world[-1].lon == 65.4321
    assert "Quillfeather, Zephyrshire, Zephyria" in capsys.readouterr().out


def test_alias_works_with_other_flags_and_any_case(world):
    run(["save", "Quillfeather", "--name", "home"])
    assert run(["@HOME", "-d", "2", "-u", "imperial"]) is None


def test_alias_as_default_location(world, capsys):
    run(["save", "Quillfeather", "--name", "home"])
    run(["config", "set", "default_location", "@home"])
    capsys.readouterr()
    assert run([]) is None
    assert "Quillfeather" in capsys.readouterr().out


def test_unknown_alias_and_remove_errors(world):
    assert "no saved location named 'nope'" in run(["@nope"])
    assert "no saved location named 'nope'" in run(["remove", "nope"])
    assert "usage" in run(["remove"])


def test_no_saved_locations_message(capsys):
    run(["locations"])
    assert "No saved locations" in capsys.readouterr().out


def test_save_uses_the_picker_when_ambiguous_and_a_person_is_there(monkeypatch, world):
    other = Location(1.0, 2.0, "x", city="Quillfeather", region="Elsewhere", country="Zephyria",
                     country_code="ZP", population=49_000)
    monkeypatch.setattr(geocoding, "search", lambda name, count=20: [PLACE, other])
    monkeypatch.setattr(cli.picker, "can_ask", lambda: True)
    monkeypatch.setattr("builtins.input", lambda: "2")
    run(["save", "Quillfeather", "--name", "home"])
    assert places.load() == {"home": "Quillfeather, Elsewhere"}


def test_unreadable_locations_file_gives_a_clean_error(world):
    folder = store.directory()
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "locations.ini").write_text("garbage [[", encoding="utf-8")
    assert run(["locations"]) == "Error: could not read the saved file"