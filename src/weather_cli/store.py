import configparser
import os
import tempfile
from pathlib import Path


class StoreError(Exception):
    pass


def directory() -> Path:
    override = os.environ.get("WEATHER_CLI_HOME")
    if override:
        return Path(override)
    if os.name == "nt":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "weather-cli"
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "weather-cli"


def shown(path: Path) -> str:
    text, home = str(path), str(Path.home())
    return "~" + text[len(home):] if text.startswith(home) else text


def _new():
    return configparser.ConfigParser(interpolation=None)


def _restrict(path: Path, mode: int) -> None:
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def read(filename: str):
    parser = _new()
    path = directory() / filename
    if not path.exists():
        return parser
    try:
        with open(path, encoding="utf-8") as handle:
            parser.read_file(handle)
    except (OSError, UnicodeDecodeError, configparser.Error):
        raise StoreError("could not read the saved file")
    return parser


def write(filename: str, parser) -> None:
    folder = directory()
    try:
        created = not folder.exists()
        folder.mkdir(parents=True, exist_ok=True)
        if created:
            _restrict(folder, 0o700)
        fd, tmp = tempfile.mkstemp(dir=folder, prefix=".tmp-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                parser.write(handle)
            os.replace(tmp, folder / filename)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        _restrict(folder / filename, 0o600)
    except OSError:
        raise StoreError("could not write the saved file (check folder permissions)")