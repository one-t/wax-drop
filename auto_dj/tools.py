"""Find yt-dlp, ffmpeg and deno: the app's managed tools folder first, then PATH."""
import os
import shutil
import sys
from pathlib import Path


def tools_dir() -> Path | None:
    value = os.environ.get("AUTO_DJ_TOOLS_DIR")
    return Path(value).expanduser() if value else None


def _in_tools_dir(name: str) -> Path | None:
    folder = tools_dir()
    if folder is None:
        return None
    candidate = folder / (f"{name}.exe" if sys.platform == "win32" else name)
    return candidate if candidate.is_file() else None


def managed_tool(name: str) -> Path | None:
    """`name` in AUTO_DJ_TOOLS_DIR (the app's own copy), or None; PATH is not searched."""
    return _in_tools_dir(name)


def find_tool(name: str) -> str | None:
    """Absolute path of `name`, from AUTO_DJ_TOOLS_DIR first, then PATH; None if missing."""
    found = _in_tools_dir(name)
    return str(found) if found else shutil.which(name)


def searched_locations() -> str:
    folder = tools_dir()
    return f"{folder} and PATH" if folder else "PATH"


def ytdlp_command() -> list[str]:
    """yt-dlp executable plus the options that point it at our ffmpeg and deno."""
    cmd = [find_tool("yt-dlp") or "yt-dlp"]
    ffmpeg = find_tool("ffmpeg")
    if ffmpeg:
        cmd += ["--ffmpeg-location", str(Path(ffmpeg).parent)]
    # Only the app-managed deno: --js-runtimes needs a yt-dlp new enough to know it,
    # which the app guarantees for its own tools but a PATH install may not be.
    deno = _in_tools_dir("deno")
    if deno:
        cmd += ["--js-runtimes", f"deno:{deno}"]
    return cmd
