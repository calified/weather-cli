from weather_cli.codes import describe


def test_known_code():
    assert describe(0) == "Clear sky"


def test_unknown_code():
    assert describe(12345) == "Unknown"

def test_winter_codes_are_known():
    assert describe(85) == "Light snow showers"
    assert describe(86) == "Heavy snow showers"
    assert describe(66) == "Freezing rain"
    assert describe(56) == "Freezing drizzle"
    assert describe(77) == "Snow grains"
    assert describe(97) == "Heavy thunderstorm"