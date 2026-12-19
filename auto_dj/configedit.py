"""Validated, atomic edits to config.toml (the only code that writes it, besides `init`)."""
import os
import re
import tempfile
import tomllib
import urllib.parse
from pathlib import Path

import tomli_w

from .config import sanitize_label

MAX_WORKERS = 10
MAX_DELAY = 600


class ConfigError(ValueError):
    """Invalid input; the config file was not changed."""


def read_raw(path: Path) -> dict:
    if not path.exists():
        return {}
    with open(path, "rb") as f:
        return tomllib.load(f)


_BARE_KEY = re.compile(r"^[A-Za-z0-9_-]+$")


def _is_table_list(key: str, value) -> bool:
    """A list of flat tables we can write as [[key]] blocks (like a hand-written config)."""
    return (
        bool(_BARE_KEY.match(key)) and isinstance(value, list) and bool(value)
        and all(isinstance(item, dict) for item in value)
        and not any(isinstance(v, (dict, list)) for item in value for v in item.values())
    )


def dumps(data: dict) -> str:
    """TOML text for `data`, with playlists as [[playlist]] blocks rather than an inline array."""
    blocks = {k: v for k, v in data.items() if _is_table_list(k, v)}
    rest = {k: v for k, v in data.items() if k not in blocks}
    text = tomli_w.dumps(rest)
    for key, items in blocks.items():
        for item in items:
            text += f"\n[[{key}]]\n" + tomli_w.dumps(item)
    if tomllib.loads(text) != data:  # never write something that reads back differently
        text = tomli_w.dumps(data)
    return text


def write_raw(data: dict, path: Path):
    """Write to a temp file next to `path`, then atomically replace it."""
    text = dumps(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".config-", suffix=".toml")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(text.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def list_id(url: str) -> str | None:
    """The `list=` id of a YouTube playlist URL, or None if it is not one."""
    parsed = urllib.parse.urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https"):
        return None
    if not (host == "youtu.be" or host == "youtube.com" or host.endswith(".youtube.com")):
        return None
    ids = urllib.parse.parse_qs(parsed.query).get("list")
    return ids[0] if ids and ids[0] else None


def canonical_url(url: str) -> str:
    pid = list_id(url)
    if pid is None:
        raise ConfigError(f"Not a YouTube playlist link (it needs a list=... part): {url}")
    return f"https://www.youtube.com/playlist?list={pid}"


def _playlists(data: dict) -> list[dict]:
    return data.setdefault("playlist", [])


def find_playlist(data: dict, url: str) -> int | None:
    """Index of the configured playlist with the same list id (or the same URL)."""
    pid = list_id(url)
    for i, entry in enumerate(data.get("playlist", [])):
        if entry.get("url") == url or (pid and list_id(entry.get("url", "")) == pid):
            return i
    return None


def _check_label(data: dict, label: str, skip: int | None = None) -> str:
    label = label.strip()
    if not label:
        raise ConfigError("The label can't be empty.")
    folder = sanitize_label(label).lower()
    for i, entry in enumerate(data.get("playlist", [])):
        other = entry.get("label", entry.get("url", ""))
        if i != skip and sanitize_label(other).lower() == folder:
            raise ConfigError(f'Another playlist already uses the folder "{sanitize_label(label)}".')
    return label


def _check_max_tracks(value: int) -> int:
    if value < 0:
        raise ConfigError("max_tracks must be 0 (all) or more.")
    return value


def _set_max_tracks(entry: dict, value: int):
    if value:
        entry["max_tracks"] = value
    else:
        entry.pop("max_tracks", None)


def add_playlist(data: dict, url: str, label: str, max_tracks: int = 0) -> dict:
    canonical = canonical_url(url)
    if find_playlist(data, canonical) is not None:
        raise ConfigError(f"That playlist is already added: {canonical}")
    entry = {"url": canonical, "label": _check_label(data, label)}
    _set_max_tracks(entry, _check_max_tracks(max_tracks))
    _playlists(data).append(entry)
    return entry


def edit_playlist(data: dict, url: str, label: str | None = None,
                  max_tracks: int | None = None) -> dict:
    index = find_playlist(data, url)
    if index is None:
        raise ConfigError(f"No configured playlist matches {url}")
    entry = data["playlist"][index]
    if label is not None:
        entry["label"] = _check_label(data, label, skip=index)
    if max_tracks is not None:
        _set_max_tracks(entry, _check_max_tracks(max_tracks))
    return entry


def remove_playlist(data: dict, url: str) -> dict:
    index = find_playlist(data, url)
    if index is None:
        raise ConfigError(f"No configured playlist matches {url}")
    return data["playlist"].pop(index)


def _output_dir(value: str) -> str:
    value = value.strip()
    path = Path(value).expanduser()
    if not value or not path.is_absolute():
        raise ConfigError("output_dir must be a full folder path, e.g. ~/Music/Wax Drop")
    if path.exists() and not path.is_dir():
        raise ConfigError(f"{path} exists and is not a folder.")
    return value


def _delay(value: str) -> float:
    try:
        number = float(value)
    except ValueError:
        raise ConfigError("download_delay_seconds must be a number.") from None
    if not 0 <= number <= MAX_DELAY:
        raise ConfigError(f"download_delay_seconds must be between 0 and {MAX_DELAY}.")
    return number


def _workers(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise ConfigError("workers must be a whole number.") from None
    if not 1 <= number <= MAX_WORKERS:
        raise ConfigError(f"workers must be between 1 and {MAX_WORKERS}.")
    return number


SETTINGS = {"output_dir": _output_dir, "download_delay_seconds": _delay, "workers": _workers}


def set_setting(data: dict, key: str, value: str):
    if key not in SETTINGS:
        raise ConfigError(f"Unknown setting {key!r}. Settings: {', '.join(SETTINGS)}")
    data[key] = SETTINGS[key](value)
    return data[key]
