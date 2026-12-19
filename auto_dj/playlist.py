import json

from . import proc
from .downloader import hqdefault_url
from .tools import ytdlp_command


def _playlist_json(url: str, timeout: float) -> dict:
    result = proc.run_child(
        [*ytdlp_command(), "--flat-playlist", "--dump-single-json", "--no-warnings", url],
        timeout=timeout,
    )
    if result.returncode != 0:
        raise RuntimeError(f"yt-dlp failed: {result.stderr.strip()}")

    stdout = result.stdout
    json_start = stdout.find('{')
    if json_start == -1:
        raise RuntimeError("yt-dlp returned no JSON output")
    return json.loads(stdout[json_start:])


def _entries(data: dict) -> list[dict]:
    return [e for e in data.get("entries") or [] if e and "id" in e]


def enumerate_playlist(url: str) -> list[dict]:
    """Return list of {"id", "title", "channel", "thumbnail"} for all videos in the playlist."""
    return [
        {
            "id": e["id"],
            "title": e.get("title") or e["id"],
            "channel": e.get("channel") or e.get("uploader"),
            "thumbnail": e.get("thumbnail") or hqdefault_url(e["id"]),
        }
        for e in _entries(_playlist_json(url, timeout=120))
    ]


def probe_playlist(url: str) -> dict:
    """{"title", "count"} of a reachable playlist; raises RuntimeError with yt-dlp's reason."""
    data = _playlist_json(url, timeout=60)
    if data.get("_type") != "playlist":
        raise RuntimeError("This link is a single video, not a playlist.")
    return {"title": data.get("title") or "", "count": len(_entries(data))}
