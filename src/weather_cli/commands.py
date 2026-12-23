import os
import sys

from . import config, places, store

COMMANDS = ("save", "locations", "remove", "config")
HIDDEN = "(hidden)"


def _fail(message):
    sys.exit(f"Error: {message}")


def run(command, rest, args, resolve):
    try:
        if command == "save":
            _save(rest, args, resolve)
        elif command == "locations":
            _locations(args)
        elif command == "remove":
            _remove(rest, args)
        else:
            _config(rest, args)
    except store.StoreError as e:
        _fail(str(e))


def _save(rest, args, resolve):
    if not rest:
        _fail("give a place to save, e.g. weather save Manchester --name home")
    if not args.name:
        _fail("give it a name, e.g. weather save Manchester --name home")
    alias = places.normalise(args.name)
    if not places.valid(alias):
        _fail("names can use letters, numbers, - and _ (up to 32 characters)")
    loc = resolve(rest)
    try:
        label = places.label_for(loc)
    except ValueError as e:
        _fail(str(e))
    existed = alias in places.load()
    places.save(alias, label, loc)
    verb = "Updated" if existed else "Saved"
    print(f"{verb}." if args.privacy else f"{verb} @{alias}.")


def _locations(args):
    saved = places.load()
    if not saved:
        print("No saved locations. Save one with: weather save Manchester --name home")
        return
    if args.privacy:
        print(f"{len(saved)} saved location(s). Names are hidden while privacy mode is on "
              "(use --no-privacy to list them).")
        return
    width = max(len(alias) for alias in saved)
    for alias, label in sorted(saved.items()):
        print(f"@{alias:<{width}}  {label}")


def _remove(rest, args):
    if len(rest) != 1:
        _fail("usage: weather remove NAME")
    alias = places.normalise(rest[0])
    if places.remove(alias):
        print("Removed." if args.privacy else f"Removed @{alias}.")
    elif args.privacy:
        _fail("no saved location with that name")
    else:
        _fail(f"no saved location named '{alias}'")


def _config(rest, args):
    action = rest[0] if rest else "show"
    if action == "show":
        _show(args)
    elif action == "set":
        if len(rest) < 3:
            _fail("usage: weather config set KEY VALUE  (keys: " + ", ".join(config.KEYS) + ")")
        key, text = rest[1], " ".join(rest[2:])
        try:
            value = config.set_value(key, text)
        except ValueError as e:
            _fail(str(e))
        if key == "default_location":
            print("Set default_location.")
        else:
            print(f"Set {key} = {_plain(value)}.")
    elif action == "reset":
        config.reset()
        print("Configuration reset to defaults. Saved locations were not touched.")
    else:
        _fail("usage: weather config show | set KEY VALUE | reset")


def _plain(value):
    return str(value).lower() if isinstance(value, bool) else str(value)


def _show(args):
    found, invalid = config.explicit()
    print("Settings")
    for key in config.KEYS:
        value = found.get(key, config.DEFAULTS[key])
        tag = "" if key in found else "  (default)"
        if key == "default_location":
            text = "(not set)" if not value else (HIDDEN if args.privacy else value)
            tag = ""
        else:
            text = _plain(value)
        print(f"  {key:<17}{text}{tag}")
    if invalid:
        print("  ignored invalid: " + ", ".join(invalid))
    if os.environ.get("WEATHER_UNITS"):
        print("  note: WEATHER_UNITS is set and overrides 'units'")
    if not args.privacy:
        print(f"\nFile: {config.location()}")