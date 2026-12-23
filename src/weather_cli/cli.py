import argparse
import os
import sys
import time

from . import air, commands, config, forecast, geocoding, hourly, picker, places, privacy
from .display import render

UNITS = ("metric", "imperial")

EPILOG = """commands:
  weather save PLACE --name NAME    save a location under a name
  weather locations                 list saved locations
  weather remove NAME               remove a saved location
  weather @NAME                     weather for a saved location
  weather config show               show settings
  weather config set KEY VALUE      change a setting (units, days, default_location,
                                    watch_interval, privacy)
  weather config reset              go back to the defaults"""


def past_days(value):
    try:
        n = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{value}' is not a number (use 1 to 7)")
    if not 1 <= n <= 7:
        raise argparse.ArgumentTypeError("must be between 1 and 7")
    return n


def minutes(value):
    try:
        n = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{value}' is not a number of minutes")
    if not 1 <= n <= 1440:
        raise argparse.ArgumentTypeError("must be between 1 and 1440")
    return n


def parse_args(argv=None, settings=None):
    settings = settings or config.DEFAULTS
    p = argparse.ArgumentParser(
        prog="weather", description="Check the weather.", epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument(
        "place", nargs="*",
        help="City name, optionally with a region: 'Paris, Texas', or @NAME for a saved "
             "location (default: your default location, else detected from IP)",
    )
    p.add_argument(
        "-d", "--days", type=int, default=None, choices=range(1, 8),
        help="forecast days, 1-7 (default 3, or 1 with --hourly)",
    )
    p.add_argument(
        "--hourly", action="store_true",
        help="show an hour-by-hour forecast, grouped by date, instead of the daily table",
    )
    p.add_argument(
        "-a", "--air", action="store_true",
        help="also show current air quality (US AQI with -u imperial, European AQI otherwise)",
    )
    p.add_argument(
        "-u", "--units", choices=list(UNITS), default=None,
        help="metric (°C, km/h) or imperial (°F, mph)",
    )
    p.add_argument(
        "-p", "--past",
        nargs="?", const=3, default=0, type=past_days, metavar="N",
        help="also show the past N days (1-7, default 3 if no number given)",
    )
    p.add_argument(
        "-w", "--watch", action="store_true",
        help="keep running and refresh the weather until you press Ctrl+C",
    )
    p.add_argument(
        "-e", "--every",
        type=minutes, default=None, metavar="MIN",
        help="minutes between refreshes in --watch mode (1-1440, default 15)",
    )
    p.add_argument(
        "--privacy", action=argparse.BooleanOptionalAction, default=None,
        help="hide location names in the output for this run (--no-privacy turns it off)",
    )
    p.add_argument("--name", metavar="NAME", help="name to use with 'weather save'")
    args = p.parse_args(argv)
    if args.every is not None and not args.watch:
        p.error("--every only works together with --watch")
    if args.hourly and args.past:
        p.error("--hourly cannot be combined with --past")
    if args.hourly and args.air:
        p.error("--air cannot be combined with --hourly")
    if args.units is None:
        env = os.environ.get("WEATHER_UNITS", "").lower()
        args.units = env if env in UNITS else settings["units"]
    if args.every is None:
        args.every = settings["watch_interval"]
    if args.days is None:
        args.days = 1 if args.hourly else settings["days"]
    if args.privacy is None:
        args.privacy = settings["privacy"]
    return args


def _location_from_saved(label, point):
    lat, lon = point
    parts = [part.strip() for part in label.split(",", 1)]
    city = parts[0]
    region = parts[1] if len(parts) > 1 else ""
    return geocoding.Location(
        lat=lat,
        lon=lon,
        name=label,
        city=city,
        region=region,
        country=region,
    )


def resolve_location(place_words, settings=None, private=False):
    settings = settings or config.DEFAULTS
    words = list(place_words)
    if not words:
        if not settings["default_location"]:
            if private:
                sys.exit("Error: privacy mode is on, so your location is not looked up from your IP address. "
                         "Pass a city (weather London) or set a default with: weather config set default_location @home")
            return geocoding.from_ip()
        words = [settings["default_location"]]

    text = " ".join(words)
    if text.startswith("@"):
        saved = places.lookup(text)
        if saved is None:
            if private:
                sys.exit("Error: no saved location with that name. "
                         "Run 'weather locations --no-privacy' to see yours.")
            sys.exit(f"Error: no saved location named '{places.normalise(text)}'. "
                     "Run 'weather locations' to see yours.")
        label, point = saved
        if point is not None:
            return _location_from_saved(label, point)
        text = label

    options, exact, needs_choice = geocoding.find(text)
    if not needs_choice:
        return options[0]
    if private:
        sys.exit("Error: that name is ambiguous or misspelled. Add a region, "
                 "e.g. 'Paris, Texas', or check the spelling.")
    if picker.can_ask():
        return picker.choose(options, text, exact)

    best = geocoding.with_region(options[0])
    if exact:
        note = (f"several places match '{text}'; using {best.name}. "
                "Add a region to choose another, e.g. 'Paris, Texas'.")
    else:
        note = f"no exact match for '{text}'; using {best.name}."
    print(f"Note: {note}", file=sys.stderr)
    return best


def _message(error, args, loc=None):
    text = str(error)
    if not args.privacy:
        return text
    if isinstance(error, geocoding.LocationError):
        return "Couldn't find that place."
    return privacy.scrub(text, privacy.secrets(args, loc))


def build_report(loc, args):
    name = privacy.PRIVATE_NAME if args.privacy else loc.name
    if args.hourly:
        data = hourly.fetch(loc, args.days, args.units)
        return hourly.render(name, data, args.units, args.days)
    data = forecast.fetch(loc, args.days, args.units, args.past)
    air_line = air.summary(loc, args.units) if args.air else None
    return render(name, data, args.units, args.past, air_line)


def clear_screen():
    os.system("cls" if os.name == "nt" else "clear")


def watch(loc, args, out):
    wait = args.every * 60
    last = None
    while True:
        error = None
        try:
            last = build_report(loc, args)
        except Exception as e:
            if last is None:
                sys.exit(f"Error: {_message(e, args, loc)}")
            error = " ".join(_message(e, args, loc).split())

        stamp = time.strftime("%H:%M:%S")
        if error:
            footer = (f"Update failed at {stamp} ({error}). Showing older data, "
                      f"retrying in {args.every} min. Ctrl+C to quit.")
        else:
            footer = (f"Updated {stamp}, refreshing every {args.every} min. "
                      "Ctrl+C to quit.")

        clear_screen()
        out(last + "\n" + footer)
        time.sleep(wait)


def main(argv=None, out=print):
    settings = config.load()
    args = parse_args(argv, settings)
    loc = None
    try:
        words = args.place
        if words and words[0] in commands.COMMANDS:
            commands.run(
                words[0], words[1:], args,
                lambda place: resolve_location(place, settings, args.privacy),
            )
            return
        if args.watch and not sys.stdout.isatty():
            sys.exit("Error: --watch needs an interactive terminal, not piped output.")
        loc = resolve_location(args.place, settings, args.privacy)
        if args.watch:
            watch(loc, args, out)
        else:
            out(build_report(loc, args))
    except KeyboardInterrupt:
        print(file=sys.stderr)
        sys.exit(130)
    except Exception as e:
        sys.exit(f"Error: {_message(e, args, loc)}")