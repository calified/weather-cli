import pytest


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    monkeypatch.setenv("WEATHER_CLI_HOME", str(tmp_path / "weather-cli-home"))
    monkeypatch.delenv("WEATHER_UNITS", raising=False)