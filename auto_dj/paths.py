"""Where auto-dj keeps its settings, state and logs, and the one-time move from ~/.config."""
import os
import sys
from pathlib import Path

LEGACY_DIR = Path("~/.config/auto-dj").expanduser()
LEGACY_FILES = ("config.toml", "state.db", "sync.log", "errors.log")


def default_home() -> Path:
    """The platform's settings folder for auto-dj (ignores AUTO_DJ_HOME)."""
    if sys.platform == "darwin":
        return Path("~/Library/Application Support/auto-dj").expanduser()
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path("~/AppData/Local").expanduser())
        return Path(base) / "auto-dj"
    return LEGACY_DIR


def home_dir() -> Path:
    """Settings folder: AUTO_DJ_HOME if set, otherwise the platform default."""
    override = os.environ.get("AUTO_DJ_HOME")
    return Path(override).expanduser() if override else default_home()


HOME = home_dir()


def migrate_legacy(home: Path = HOME, legacy: Path = LEGACY_DIR) -> bool:
    """Move config, state and logs from ~/.config/auto-dj into `home` once.

    Runs only for the platform default folder (not under AUTO_DJ_HOME), only when `home`
    has no config.toml and the legacy folder has one. MP3s are never touched.
    Returns True if files were moved.
    """
    if os.environ.get("AUTO_DJ_HOME") or home == legacy:
        return False
    if (home / "config.toml").exists() or not (legacy / "config.toml").exists():
        return False

    home.mkdir(parents=True, exist_ok=True)
    for name in LEGACY_FILES:
        src = legacy / name
        if src.exists():
            src.replace(home / name)
    (legacy / "MOVED.txt").write_text(
        f"auto-dj settings, state and logs moved to:\n{home}\n", encoding="utf-8"
    )
    return True
