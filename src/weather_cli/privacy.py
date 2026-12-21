import re

PRIVATE_NAME = "Private Location"


def secrets(args, loc=None) -> list:
    text = " ".join(args.place)
    found = [text] + [part.strip() for part in text.split(",")]
    if getattr(args, "name", None):
        found.append(args.name)
    if loc is not None:
        found += [loc.name, loc.city, loc.region, loc.country, str(loc.lat), str(loc.lon)]
    return [item for item in dict.fromkeys(found) if item and len(item) >= 2]


def scrub(text: str, hidden) -> str:
    for item in sorted(hidden, key=len, reverse=True):
        text = re.sub(re.escape(item), "[hidden]", text, flags=re.IGNORECASE)
    return text