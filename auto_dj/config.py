import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from .paths import HOME

CONFIG_PATH = HOME / "config.toml"


@dataclass
class PlaylistEntry:
    url: str
    label: str
    max_tracks: int = 0


@dataclass
class Config:
    playlists: list[PlaylistEntry]
    output_dir: Path = field(default_factory=lambda: Path("~/Music/Auto DJ").expanduser())
    download_delay_seconds: float = 2.0
    workers: int = 3


def sanitize_label(label: str) -> str:
    safe = re.sub(r'[/\\:*?"<>|]', '-', label)
    safe = re.sub(r'\.\.+', '.', safe)
    safe = safe.strip('. ')
    return safe or "playlist"


def load_config(require_playlists: bool = True) -> Config:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(
            f"Config not found at {CONFIG_PATH}. Run 'auto-dj init' to create one."
        )

    with open(CONFIG_PATH, "rb") as f:
        data = tomllib.load(f)

    playlists = []
    for entry in data.get("playlist", []):
        if "url" not in entry:
            raise ValueError("Each [[playlist]] entry must have a 'url' field")
        playlists.append(PlaylistEntry(
            url=entry["url"],
            label=entry.get("label", entry["url"]),
            max_tracks=int(entry.get("max_tracks", 0)),
        ))

    if require_playlists and not playlists:
        raise ValueError("No playlists configured. Add at least one [[playlist]] entry.")

    output_dir = Path(data.get("output_dir", "~/Music/Auto DJ")).expanduser()
    delay = float(data.get("download_delay_seconds", 2.0))
    workers = int(data.get("workers", 3))
    if workers < 1:
        raise ValueError("workers must be at least 1")

    return Config(
        playlists=playlists, output_dir=output_dir, download_delay_seconds=delay, workers=workers,
    )
