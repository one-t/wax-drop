"""Daily self-update of the app's own yt-dlp before a sync.

YouTube breaks old yt-dlp versions within weeks, so the app's yt-dlp (the standalone build in
AUTO_DJ_TOOLS_DIR, which checks its own update signature) runs `yt-dlp -U` before the first
sync of each day. A yt-dlp found on PATH is left alone: it may be a pip or Homebrew install
that `-U` cannot or should not replace. A failed update is retried at the next sync; the sync
itself always goes ahead with whatever yt-dlp is installed.
"""
import subprocess
from dataclasses import dataclass
from datetime import date

from . import proc
from .tools import managed_tool

STAMP_NAME = "yt-dlp-updated-on"
UPDATE_TIMEOUT = 120


@dataclass
class UpdateResult:
    ok: bool
    version: str | None
    message: str


def _version(ytdlp: str) -> str | None:
    try:
        result = proc.run_child([ytdlp, "--version"], timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    lines = result.stdout.strip().splitlines()
    return lines[0] if result.returncode == 0 and lines else None


def update_if_due(today: date | None = None) -> UpdateResult | None:
    """Run `yt-dlp -U` on the managed yt-dlp unless it already updated today.

    Returns None when nothing was attempted (no managed yt-dlp, already done today).
    Raises proc.Cancelled if the job is cancelled meanwhile.
    """
    ytdlp = managed_tool("yt-dlp")
    if ytdlp is None:
        return None
    today = today or date.today()
    stamp = ytdlp.parent / STAMP_NAME
    try:
        if stamp.read_text(encoding="utf-8").strip() == today.isoformat():
            return None
    except OSError:
        pass

    try:
        result = proc.run_child([str(ytdlp), "-U"], timeout=UPDATE_TIMEOUT)
    except subprocess.TimeoutExpired:
        return UpdateResult(False, _version(str(ytdlp)), f"timed out after {UPDATE_TIMEOUT} s")
    except OSError as e:
        return UpdateResult(False, None, str(e))

    output = (result.stdout + result.stderr).strip()
    if result.returncode != 0:
        errors = [line for line in output.splitlines() if line.startswith("ERROR")]
        message = (errors or output.splitlines() or [f"exit code {result.returncode}"])[-1]
        return UpdateResult(False, _version(str(ytdlp)), message)

    stamp.write_text(today.isoformat(), encoding="utf-8")
    last = output.splitlines()[-1] if output else "yt-dlp is up to date"
    return UpdateResult(True, _version(str(ytdlp)), last)
