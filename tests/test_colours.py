from weather_cli.codes import WMO
from weather_cli.colours import CONDITIONS, colourise


def test_every_weather_description_can_be_coloured():
    assert set(CONDITIONS) == set(WMO.values()) | {"Unknown"}


def test_sun_times_are_coloured():
    text = "\nPlace\nNow: x\n\n2026-11-14  Overcast           0–10°C  rain 0%  sun 07:14–16:22\n"
    assert "\033[33msun 07:14–16:22\033[0m" in colourise(text)


def test_sun_na_is_coloured():
    text = "\nPlace\n\n2026-11-14  Overcast           0–10°C  rain 0%  sun n/a\n"
    assert "\033[33msun n/a\033[0m" in colourise(text)


def test_air_bands_get_their_colours():
    for line, code in [
        ("Air: Good (European AQI 10), PM2.5 2 ug/m3", "32"),
        ("Air: Fair (European AQI 34), PM2.5 9 ug/m3", "92"),
        ("Air: Moderate (US AQI 70), PM2.5 20 ug/m3", "33"),
        ("Air: Unhealthy for sensitive groups (US AQI 120), PM2.5 45 ug/m3", "91"),
        ("Air: Unhealthy (US AQI 162), PM2.5 71 ug/m3", "31"),
        ("Air: Very poor (European AQI 90), PM2.5 110 ug/m3", "31"),
        ("Air: Extremely poor (European AQI 140), PM2.5 200 ug/m3", "35"),
        ("Air: Hazardous (US AQI 350), PM2.5 280 ug/m3", "95"),
    ]:
        out = colourise("\nPlace\nNow: x\n" + line + "\n")
        band_text = line[len("Air: "):].split(", PM2.5")[0]
        assert f"\033[{code}m{band_text}\033[0m" in out, line


def test_very_poor_is_not_mistaken_for_poor():
    out = colourise("\nPlace\nAir: Very poor (European AQI 90)\n")
    assert "\033[31mVery poor (European AQI 90)\033[0m" in out


def test_new_winter_conditions_are_coloured():
    row = "2026-12-01  Light snow showers   -2–1°C  rain 40%"
    assert "\033[97mLight snow showers\033[0m" in colourise("\nPlace\n" + row + "\n")