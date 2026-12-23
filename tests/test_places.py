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
    assert "[locations]" in text and "home = Quillfeather, Zephyrshire" in text
    assert "[coordinates]" in text and "home = 12.35,65.43" in text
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
    assert world[-1].lat == 12.35 and world[-1].lon == 65.43
    assert "Quillfeather, Zephyrshire" in capsys.readouterr().out


def test_alias_works_with_other_flags_and_any_case(world):
    run(["save", "Quillfeather", "--name", "home"])
    assert run(["@HOME", "-d", "2", "-u", "imperial"]) is None


def test_alias_as_default_location(world, capsys):
    run(["save", "Quillfeather", "--name", "home"])
    run(["config", "set", "default_location", "@home"])
    capsys.readouterr()
    assert run([]) is None
    assert "Quillfeather" in capsys.readouterr().out


def test_alias_with_coordinates_makes_no_geocoding_calls(monkeypatch):
    monkeypatch.setattr(geocoding, "search", lambda *a, **k: pytest.fail("search called"))
    monkeypatch.setattr(geocoding, "find", lambda *a, **k: pytest.fail("find called"))
    monkeypatch.setattr(geocoding, "from_ip", lambda: pytest.fail("from_ip called"))
    monkeypatch.setattr(cli.picker, "can_ask", lambda: False)
    seen = []
    monkeypatch.setattr(forecast, "fetch", lambda loc, *a, **k: seen.append(loc) or DAILY)
    places.save("home", "Quillfeather, Zephyrshire", PLACE)
    assert run(["@home"]) is None
    assert seen[-1].lat == 12.35 and seen[-1].lon == 65.43
    assert seen[-1].name == "Quillfeather, Zephyrshire"
    assert seen[-1].city == "Quillfeather" and seen[-1].region == "Zephyrshire"


def test_default_location_alias_with_coordinates_makes_no_geocoding_calls(monkeypatch):
    monkeypatch.setattr(geocoding, "search", lambda *a, **k: pytest.fail("search called"))
    monkeypatch.setattr(geocoding, "find", lambda *a, **k: pytest.fail("find called"))
    monkeypatch.setattr(geocoding, "from_ip", lambda: pytest.fail("from_ip called"))
    monkeypatch.setattr(cli.picker, "can_ask", lambda: False)
    seen = []
    monkeypatch.setattr(forecast, "fetch", lambda loc, *a, **k: seen.append(loc) or DAILY)
    places.save("home", "Quillfeather, Zephyrshire", PLACE)
    assert run(["config", "set", "default_location", "@home"]) is None
    assert run([]) is None
    assert seen[-1].lat == 12.35 and seen[-1].lon == 65.43


def test_old_entry_without_coordinates_falls_back_to_lookup(monkeypatch):
    calls = []
    monkeypatch.setattr(geocoding, "search", lambda name, count=20: calls.append(name) or [PLACE])
    monkeypatch.setattr(geocoding, "from_ip", lambda: pytest.fail("from_ip called"))
    monkeypatch.setattr(cli.picker, "can_ask", lambda: False)
    seen = []
    monkeypatch.setattr(forecast, "fetch", lambda loc, *a, **k: seen.append(loc) or DAILY)
    parser = store.read("locations.ini")
    parser.add_section("locations")
    parser.set("locations", "home", "Quillfeather, Zephyrshire")
    store.write("locations.ini", parser)
    assert run(["@home"]) is None
    assert calls == ["Quillfeather"]
    assert seen[-1].lat == 12.3456


def test_invalid_coordinates_fall_back_to_lookup(monkeypatch):
    calls = []
    monkeypatch.setattr(geocoding, "search", lambda name, count=20: calls.append(name) or [PLACE])
    monkeypatch.setattr(geocoding, "from_ip", lambda: pytest.fail("from_ip called"))
    monkeypatch.setattr(cli.picker, "can_ask", lambda: False)
    seen = []
    monkeypatch.setattr(forecast, "fetch", lambda loc, *a, **k: seen.append(loc) or DAILY)
    parser = store.read("locations.ini")
    parser.add_section("locations")
    parser.set("locations", "home", "Quillfeather, Zephyrshire")
    parser.add_section("coordinates")
    parser.set("coordinates", "home", "nope")
    store.write("locations.ini", parser)
    assert run(["@home"]) is None
    assert calls == ["Quillfeather"]

    parser.set("coordinates", "home", "91,0")
    store.write("locations.ini", parser)
    calls.clear()
    assert run(["@home"]) is None
    assert calls == ["Quillfeather"]


def test_remove_and_resave_update_both_sections(world):
    run(["save", "Quillfeather", "--name", "home"])
    other = Location(1.23, 4.56, "Elsewhere, Zephyria", city="Elsewhere", region="Zephyrshire",
                     country="Zephyria", country_code="ZP", population=1)
    places.save("home", places.label_for(other), other)
    text = (store.directory() / "locations.ini").read_text(encoding="utf-8")
    assert "home = Elsewhere, Zephyrshire" in text
    assert "home = 1.23,4.56" in text
    run(["remove", "home"])
    text = (store.directory() / "locations.ini").read_text(encoding="utf-8")
    assert "home" not in text


def test_save_from_alias_copies_coordinates(monkeypatch):
    monkeypatch.setattr(geocoding, "search", lambda *a, **k: pytest.fail("search called"))
    monkeypatch.setattr(geocoding, "find", lambda *a, **k: pytest.fail("find called"))
    monkeypatch.setattr(geocoding, "from_ip", lambda: pytest.fail("from_ip called"))
    monkeypatch.setattr(cli.picker, "can_ask", lambda: False)
    monkeypatch.setattr(forecast, "fetch", lambda *a, **k: DAILY)
    places.save("home", "Quillfeather, Zephyrshire", PLACE)
    assert run(["save", "@home", "--name", "copy"]) is None
    text = (store.directory() / "locations.ini").read_text(encoding="utf-8")
    assert "copy = Quillfeather, Zephyrshire" in text
    assert "copy = 12.35,65.43" in text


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