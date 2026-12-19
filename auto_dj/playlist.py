import json
import subprocess

from .downloader import hqdefault_url
from .tools import ytdlp_command


def enumerate_playlist(url: str) -> list[dict]:
    """Return list of {"id": ..., "title": ...} for all videos in the playlist."""
    result = subprocess.run(
        [*ytdlp_command(), "--flat-playlist", "--dump-single-json", "--no-warnings", url],
        capture_output=True, text=True, timeout=120,
    )
    if result.returncode != 0:
        raise RuntimeError(f"yt-dlp failed: {result.stderr.strip()}")

    stdout = result.stdout
    json_start = stdout.find('{')
    if json_start == -1:
        raise RuntimeError("yt-dlp returned no JSON output")
    data = json.loads(stdout[json_start:])
    entries = data.get("entries", [])
    return [
        {
            "id": e["id"],
            "title": e.get("title") or e["id"],
            "channel": e.get("channel") or e.get("uploader"),
            "thumbnail": e.get("thumbnail") or hqdefault_url(e["id"]),
        }
        for e in entries
        if e and "id" in e
    ]
