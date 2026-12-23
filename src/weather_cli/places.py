import re

from . import store

FILE = "locations.ini"
SECTION = "locations"
COORDS = "coordinates"
VALID = re.compile(r"^[a-z0-9_-]{1,32}$")


def normalise(alias: str) -> str:
    return alias.strip().lstrip("@").lower()


def valid(alias: str) -> bool:
    return bool(VALID.match(alias))


def load() -> dict:
    parser = store.read(FILE)
    return dict(parser.items(SECTION)) if parser.has_section(SECTION) else {}


def _coord_text(loc) -> str:
    return f"{loc.lat:.2f},{loc.lon:.2f}"


def _valid_coord(lat, lon) -> bool:
    return -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0


def coords(alias: str):
    parser = store.read(FILE)
    if not parser.has_section(COORDS) or not parser.has_option(COORDS, alias):
        return None
    raw = parser.get(COORDS, alias).strip()
    parts = raw.split(",")
    if len(parts) != 2:
        return None
    try:
        lat = float(parts[0])
        lon = float(parts[1])
    except ValueError:
        return None
    if not _valid_coord(lat, lon):
        return None
    return lat, lon


def lookup(alias: str):
    name = normalise(alias)
    label = load().get(name)
    if label is None:
        return None
    return label, coords(name)


def save(alias: str, label: str, loc) -> None:
    parser = store.read(FILE)
    if not parser.has_section(SECTION):
        parser.add_section(SECTION)
    if not parser.has_section(COORDS):
        parser.add_section(COORDS)
    parser.set(SECTION, alias, label)
    parser.set(COORDS, alias, _coord_text(loc))
    store.write(FILE, parser)


def remove(alias: str) -> bool:
    parser = store.read(FILE)
    changed = False
    if parser.has_section(SECTION):
        changed = parser.remove_option(SECTION, alias) or changed
    if parser.has_section(COORDS):
        changed = parser.remove_option(COORDS, alias) or changed
    if changed:
        store.write(FILE, parser)
    return changed


def label_for(loc) -> str:
    if not loc.city:
        raise ValueError("this location has no name that can be saved")
    where = loc.region or loc.country
    return f"{loc.city}, {where}" if where and where != loc.city else loc.city