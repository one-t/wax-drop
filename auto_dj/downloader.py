import json
import re
import shutil
import subprocess
import urllib.request
from pathlib import Path

from mutagen.id3 import APIC, ID3, TALB, TIT2, TPE1
from mutagen.mp3 import MP3


def sanitize_title(title: str, max_len: int = 100) -> str:
    return re.sub(r"[^A-Za-z0-9 _-]", "_", title)[:max_len]


def make_filename(video_id: str, title: str) -> str:
    return f"{video_id}_{sanitize_title(title)}.mp3"


def _get_video_info(video_id: str) -> dict:
    url = f"https://www.youtube.com/watch?v={video_id}"
    result = subprocess.run(
        ["yt-dlp", "--dump-single-json", "--no-playlist", "--no-warnings", url],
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
            with urllib.request.urlopen(thumbnail_url, timeout=10) as resp:
                image_data = resp.read()
            audio.tags["APIC"] = APIC(
                encoding=3,
                mime="image/jpeg",
                type=3,
                desc="Cover",
                data=image_data,
            )
        except Exception:
            pass  # cover art is optional; missing thumbnail should not block the download
    audio.save()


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


def download_track(
    video_id: str,
    output_dir: Path,
    playlist_label: str,
    prefetched_info: dict | None = None,
) -> Path:
    """Download audio for video_id into output_dir, embed metadata, return final MP3 path."""
    info = prefetched_info if prefetched_info is not None else _get_video_info(video_id)
    title = info.get("title", video_id)
    artist = info.get("channel") or info.get("uploader", "Unknown")
    thumbnail_url = info.get("thumbnail")

    filename = make_filename(video_id, title)
    final_path = output_dir / filename

    url = f"https://www.youtube.com/watch?v={video_id}"

    # Download to a predictable temp name (video_id only, no title)
    temp_template = str(output_dir / f"{video_id}.%(ext)s")

    result = subprocess.run(
        [
            "yt-dlp", "--extract-audio", "--audio-format", "mp3",
            "--audio-quality", "0", "--no-playlist", "--no-warnings",
            "-o", temp_template, url,
        ],
        capture_output=True, text=True, timeout=300,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip())

    temp_path = output_dir / f"{video_id}.mp3"
    temp_path.rename(final_path)

    _embed_metadata(final_path, title=title, artist=artist, album=playlist_label, thumbnail_url=thumbnail_url)
    _tag_bpm(final_path)
    return final_path
