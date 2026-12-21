import sys

from . import store

FILE = "config.ini"
SECTION = "settings"
KEYS = ("units", "days", "default_location", "watch_interval", "privacy")
DEFAULTS = {
    "units": "metric",
    "days": 3,
    "default_location": "",
    "watch_interval": 15,
    "privacy": False,
}
_TRUE = ("true", "yes", "on", "1")
_FALSE = ("false", "no", "off", "0")


def _whole(text, low, high, name):
    message = f"{name} must be a whole number from {low} to {high}"
    try:
        number = int(text)
    except ValueError:
        raise ValueError(message)
    if not low <= number <= high:
        raise ValueError(message)
    return number


def parse_value(key, text):
    text = text.strip()
    if key == "units":
        if text.lower() not in ("metric", "imperial"):
            raise ValueError("units must be metric or imperial")
        return text.lower()
    if key == "days":
        return _whole(text, 1, 7, "days")
    if key == "watch_interval":
        return _whole(text, 1, 1440, "watch_interval")
    if key == "privacy":
        if text.lower() in _TRUE:
            return True
        if text.lower() in _FALSE:
            return False
        raise ValueError("privacy must be true or false")
    if key == "default_location":
        if text.lower() in ("", "none", "off"):
            return ""
        if len(text) > 100 or any(ord(c) < 32 for c in text):
            raise ValueError("default_location must be a short single-line place name")
        return text
    raise ValueError(f"unknown setting '{key}'. Settings: {', '.join(KEYS)}")


def explicit():
    parser = store.read(FILE)
    found, invalid = {}, []
    if parser.has_section(SECTION):
        for key in KEYS:
            if parser.has_option(SECTION, key):
                try:
                    found[key] = parse_value(key, parser.get(SECTION, key))
                except ValueError:
                    invalid.append(key)
    return found, invalid


def load() -> dict:
    settings = dict(DEFAULTS)
    try:
        found, invalid = explicit()
    except store.StoreError:
        print("Warning: could not read the configuration file; using defaults. "
              "Run 'weather config reset' to start fresh.", file=sys.stderr)
        return settings
    settings.update(found)
    if invalid:
        print("Warning: ignoring invalid setting(s): " + ", ".join(invalid),
              file=sys.stderr)
    return settings


def _text(value) -> str:
    return str(value).lower() if isinstance(value, bool) else str(value)


def set_value(key, text):
    value = parse_value(key, text)
    parser = store.read(FILE)
    if not parser.has_section(SECTION):
        parser.add_section(SECTION)
    if key == "default_location" and value == "":
        parser.remove_option(SECTION, key)
    else:
        parser.set(SECTION, key, _text(value))
    store.write(FILE, parser)
    return value


def reset() -> None:
    try:
        (store.directory() / FILE).unlink()
    except FileNotFoundError:
        pass
    except OSError:
        raise store.StoreError("could not remove the configuration file")


def location() -> str:
    return store.shown(store.directory() / FILE)