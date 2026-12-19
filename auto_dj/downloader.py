import json
import re
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

from mutagen.id3 import APIC, ID3, TALB, TIT2, TPE1
from mutagen.mp3 import MP3

from .tools import ytdlp_command


def sanitize_title(title: str, max_len: int = 100) -> str:
    return re.sub(r"[^A-Za-z0-9 _-]", "_", title)[:max_len]


def make_filename(video_id: str, title: str) -> str:
    return f"{video_id}_{sanitize_title(title)}.mp3"


_ARTIST_SEPARATOR = re.compile(r"\s+[-\u2013\u2014]\s+")


def split_artist_title(title: str, channel: str) -> tuple[str, str]:
    """Split "Artist - Title" into (artist, title); fall back to (channel, title)."""
    parts = _ARTIST_SEPARATOR.split(title, maxsplit=1)
    if len(parts) == 2 and parts[0].strip() and parts[1].strip():
        return parts[0].strip(), parts[1].strip()
    return channel, title


def _get_video_info(video_id: str) -> dict:
    url = f"https://www.youtube.com/watch?v={video_id}"
    result = subprocess.run(
        [*ytdlp_command(), "--dump-single-json", "--no-playlist", "--no-warnings", url],
        capture_output=True, text=True, timeout=60,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())
    return json.loads(result.stdout)


def _embed_metadata(path: Path, title: str, artist: str, album: str, thumbnail_url: str | None):
    audio = MP3(path, ID3=ID3)
    try:
        audio.add_tags()
    except Exception:
        pass
    audio.tags["TIT2"] = TIT2(encoding=3, text=title)
    audio.tags["TPE1"] = TPE1(encoding=3, text=artist)
    audio.tags["TALB"] = TALB(encoding=3, text=album)
    if thumbnail_url:
        try:
            image_data, mime = _fetch_art(thumbnail_url)
            audio.tags["APIC"] = APIC(
                encoding=3,
                mime=mime,
                type=3,
                desc="Cover",
                data=image_data,
            )
        except Exception:
            pass  # cover art is optional; missing thumbnail should not block the download
    audio.save()


def hqdefault_url(video_id: str) -> str:
    """Thumbnail URL that exists for every YouTube video and is always JPEG."""
    return f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"


def _fetch_art(url: str) -> tuple[bytes, str]:
    with urllib.request.urlopen(url, timeout=10) as resp:
        mime = resp.headers.get_content_type()
        return resp.read(), mime if mime.startswith("image/") else "image/jpeg"


def add_missing_art(path: Path, video_id: str) -> bool:
    """Embed the video's thumbnail if the MP3 has no cover art. Return True if art was added."""
    audio = MP3(path, ID3=ID3)
    if audio.tags is None:
        audio.add_tags()
    elif audio.tags.getall("APIC"):
        return False
    image_data, mime = _fetch_art(hqdefault_url(video_id))
    audio.tags["APIC"] = APIC(encoding=3, mime=mime, type=3, desc="Cover", data=image_data)
    audio.save()
    return True


def retag_album(path: Path, album: str):
    audio = MP3(path, ID3=ID3)
    if audio.tags is None:
        return
    audio.tags["TALB"] = TALB(encoding=3, text=album)
    audio.save()


def _tag_bpm(path: Path):
    if not shutil.which("bpm-tag"):
        return
    subprocess.run(
        ["bpm-tag", "-f", str(path)],
        capture_output=True, text=True, timeout=120,
    )


RETRY_403_DELAYS = (5, 15)

# Temporary files are named "<11-char video id>.<ext>" (e.g. "<id>.webm.part", "<id>.mp3");
# finished files are "<id>_<title>.mp3", so the 12th character tells them apart.
_TEMP_NAME = re.compile(r"^[A-Za-z0-9_-]{11}\.")


def remove_temp_files(output_dir: Path, video_id: str | None = None) -> int:
    """Delete temporary download files in output_dir (one video's, or all). Return the count."""
    if not output_dir.is_dir():
        return 0
    removed = 0
    for path in output_dir.iterdir():
        name = path.name
        if not path.is_file() or not _TEMP_NAME.match(name):
            continue
        if video_id is not None and not name.startswith(f"{video_id}."):
            continue
        try:
            path.unlink()
            removed += 1
        except OSError:
            pass  # still open (e.g. Windows); the next sync's start-up cleanup gets it
    return removed


def download_track(
    video_id: str,
    output_dir: Path,
    playlist_label: str,
    prefetched_info: dict | None = None,
) -> Path:
    """Download audio for video_id into output_dir, embed metadata, return final MP3 path.

    On any failure (or interruption) the video's temporary files are removed.
    """
    try:
        return _download_track(video_id, output_dir, playlist_label, prefetched_info)
    except BaseException:
        remove_temp_files(output_dir, video_id)
        raise


def _download_track(
    video_id: str,
    output_dir: Path,
    playlist_label: str,
    prefetched_info: dict | None,
) -> Path:
    info = prefetched_info if prefetched_info is not None else _get_video_info(video_id)
    title = info.get("title", video_id)
    channel = info.get("channel") or info.get("uploader") or "Unknown"
    tag_artist, tag_title = split_artist_title(title, channel)
    thumbnail_url = info.get("thumbnail")

    filename = make_filename(video_id, title)
    final_path = output_dir / filename

    url = f"https://www.youtube.com/watch?v={video_id}"

    # Download to a predictable temp name (video_id only, no title)
    temp_template = str(output_dir / f"{video_id}.%(ext)s")

    # HTTP 403s are usually transient (stale stream URLs); a fresh yt-dlp run often succeeds.
    for delay in (*RETRY_403_DELAYS, None):
        result = subprocess.run(
            [
                *ytdlp_command(), "--extract-audio", "--audio-format", "mp3",
                "--audio-quality", "320K", "--no-playlist", "--no-warnings",
                "-o", temp_template, url,
            ],
            capture_output=True, text=True, timeout=300,
        )
        if result.returncode == 0:
            break
        if delay is None or "HTTP Error 403" not in result.stderr:
            raise RuntimeError(result.stderr.strip())
        time.sleep(delay)

    temp_path = output_dir / f"{video_id}.mp3"
    temp_path.replace(final_path)

    _embed_metadata(final_path, title=tag_title, artist=tag_artist, album=playlist_label, thumbnail_url=thumbnail_url)
    _tag_bpm(final_path)
    return final_path
