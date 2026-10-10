from pathlib import Path
from unittest.mock import MagicMock, patch

from mutagen.id3 import ID3

from auto_dj import downloader

# One silent MPEG-1 Layer III frame (128kbps, 44.1kHz) is enough for mutagen.
MP3_FRAME = b"\xff\xfb\x90\x64" + b"\x00" * 413


def make_mp3(path: Path) -> Path:
    path.write_bytes(MP3_FRAME * 4)
    return path


def test_fetch_art_uses_response_mime():
    resp = MagicMock()
    resp.read.return_value = b"img"
    resp.headers.get_content_type.return_value = "image/webp"
    resp.__enter__.return_value = resp
    with patch("urllib.request.urlopen", return_value=resp):
        assert downloader._fetch_art("https://x/y.webp") == (b"img", "image/webp")


def test_add_missing_art(tmp_path):
    path = make_mp3(tmp_path / "abcdefghijk_T.mp3")
    with patch.object(downloader, "_fetch_art", return_value=(b"img", "image/jpeg")) as fetch:
        assert downloader.add_missing_art(path, "abcdefghijk") is True
        assert downloader.add_missing_art(path, "abcdefghijk") is False
    fetch.assert_called_once_with("https://i.ytimg.com/vi/abcdefghijk/hqdefault.jpg")
    assert ID3(path).getall("APIC")[0].data == b"img"


def test_download_overwrites_existing_final_file(tmp_path):
    """Windows' rename refuses to overwrite; simulate that and check the final move still works."""
    final = tmp_path / "abcdefghijk_Title.mp3"
    final.write_bytes(b"old")

    def fake_ytdlp(*args, **kwargs):
        (tmp_path / "abcdefghijk.mp3").write_bytes(b"new")
        return MagicMock(returncode=0, stderr="")

    def windows_rename(self, target):
        raise FileExistsError(target)

    info = {"title": "Title", "channel": "C", "thumbnail": None}
    with patch("subprocess.run", side_effect=fake_ytdlp), \
         patch.object(Path, "rename", windows_rename), \
         patch.object(downloader, "_embed_metadata"), \
         patch.object(downloader, "_tag_bpm"):
        downloader.download_track("abcdefghijk", tmp_path, "L", prefetched_info=info)
    assert final.read_bytes() == b"new"


def _run_results(tmp_path, *stderrs):
    """subprocess.run side effect: fail with each stderr in turn; None means succeed."""
    results = iter(stderrs)

    def fake_ytdlp(*args, **kwargs):
        err = next(results)
        if err is None:
            (tmp_path / "abcdefghijk.mp3").write_bytes(b"new")
            return MagicMock(returncode=0, stderr="")
        return MagicMock(returncode=1, stderr=err)
    return fake_ytdlp


def _download(tmp_path, *stderrs):
    info = {"title": "Title", "channel": "C", "thumbnail": None}
    with patch("subprocess.run", side_effect=_run_results(tmp_path, *stderrs)) as run, \
         patch.object(downloader.time, "sleep") as sleep, \
         patch.object(downloader, "_embed_metadata"), \
         patch.object(downloader, "_tag_bpm"):
        try:
            downloader.download_track("abcdefghijk", tmp_path, "L", prefetched_info=info)
            error = None
        except RuntimeError as e:
            error = e
    return run.call_count, [c.args[0] for c in sleep.call_args_list], error


FORBIDDEN = "ERROR: unable to download video data: HTTP Error 403: Forbidden"


def test_403_then_success_is_retried(tmp_path):
    calls, sleeps, error = _download(tmp_path, FORBIDDEN, None)
    assert (calls, sleeps, error) == (2, [5], None)
    assert (tmp_path / "abcdefghijk_Title.mp3").read_bytes() == b"new"


def test_persistent_403_gives_up_after_three_attempts(tmp_path):
    calls, sleeps, error = _download(tmp_path, FORBIDDEN, FORBIDDEN, FORBIDDEN)
    assert (calls, sleeps) == (3, [5, 15])
    assert "403" in str(error)


def test_other_errors_not_retried(tmp_path):
    calls, sleeps, error = _download(tmp_path, "ERROR: [youtube] x: Video unavailable")
    assert (calls, sleeps) == (1, [])
    assert "Video unavailable" in str(error)
