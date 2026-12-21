import re

from . import store

FILE = "locations.ini"
SECTION = "locations"
VALID = re.compile(r"^[a-z0-9_-]{1,32}$")


def normalise(alias: str) -> str:
    return alias.strip().lstrip("@").lower()


def valid(alias: str) -> bool:
    return bool(VALID.match(alias))


def load() -> dict:
    parser = store.read(FILE)
    return dict(parser.items(SECTION)) if parser.has_section(SECTION) else {}


def lookup(alias: str):
    return load().get(normalise(alias))


def save(alias: str, label: str) -> None:
    parser = store.read(FILE)
    if not parser.has_section(SECTION):
        parser.add_section(SECTION)
    parser.set(SECTION, alias, label)
    store.write(FILE, parser)


def remove(alias: str) -> bool:
    parser = store.read(FILE)
    if not parser.has_section(SECTION) or not parser.remove_option(SECTION, alias):
        return False
    store.write(FILE, parser)
    return True


def label_for(loc) -> str:
    if not loc.city:
        raise ValueError("this location has no name that can be saved")
    where = loc.region or loc.country
    return f"{loc.city}, {where}" if where and where != loc.city else loc.city