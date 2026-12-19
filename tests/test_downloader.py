import sys
import pytest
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
    with patch("auto_dj.proc.run_child", side_effect=fake_ytdlp), \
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
    with patch("auto_dj.proc.run_child", side_effect=_run_results(tmp_path, *stderrs)) as run, \
         patch.object(downloader.proc.CANCEL, "wait", return_value=False) as sleep, \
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


def test_failed_download_removes_its_temp_files(tmp_path):
    other_temp = tmp_path / "zzzzzzzzzzz.webm.part"
    other_temp.write_bytes(b"other download in progress")
    finished = tmp_path / "abcdefghijk_Old title.mp3"
    finished.write_bytes(b"finished")

    def failing_ytdlp(*args, **kwargs):
        (tmp_path / "abcdefghijk.webm.part").write_bytes(b"partial")
        (tmp_path / "abcdefghijk.webm.ytdl").write_bytes(b"state")
        return MagicMock(returncode=1, stderr="ERROR: interrupted")

    info = {"title": "Title", "channel": "C", "thumbnail": None}
    with patch("auto_dj.proc.run_child", side_effect=failing_ytdlp):
        try:
            downloader.download_track("abcdefghijk", tmp_path, "L", prefetched_info=info)
        except RuntimeError:
            pass
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "abcdefghijk_Old title.mp3", "zzzzzzzzzzz.webm.part",
    ]


def test_remove_temp_files_keeps_finished_tracks(tmp_path):
    for name in ("aaaaaaaaaaa.mp3", "bbbbbbbbbbb.webm.part", "ccccccccccc_Song.mp3",
                 "dd-dd_dd-dd.m4a", "notes.txt"):
        (tmp_path / name).write_bytes(b"")
    assert downloader.remove_temp_files(tmp_path) == 3
    assert sorted(p.name for p in tmp_path.iterdir()) == ["ccccccccccc_Song.mp3", "notes.txt"]


def test_ytdlp_uses_managed_tools(tmp_path, monkeypatch):
    folder = tmp_path / "tools"
    folder.mkdir()
    exe = ".exe" if sys.platform == "win32" else ""
    for name in ("yt-dlp", "ffmpeg"):
        (folder / f"{name}{exe}").write_text("")
    monkeypatch.setenv("AUTO_DJ_TOOLS_DIR", str(folder))
    out = tmp_path / "out"
    out.mkdir()
    with patch("auto_dj.proc.run_child", side_effect=_run_results(out, None)) as run, \
         patch.object(downloader, "_embed_metadata"), patch.object(downloader, "_tag_bpm"), \
         patch("shutil.which", return_value=None):
        downloader.download_track("abcdefghijk", out, "L",
                                  prefetched_info={"title": "T", "channel": "C"})
    argv = run.call_args.args[0]
    assert argv[:3] == [str(folder / f"yt-dlp{exe}"), "--ffmpeg-location", str(folder)]


def test_cancel_during_403_backoff_stops_and_cleans_up(tmp_path):
    info = {"title": "Title", "channel": "C", "thumbnail": None}

    def forbidden(*args, **kwargs):
        (tmp_path / "abcdefghijk.webm.part").write_bytes(b"partial")
        return MagicMock(returncode=1, stdout="", stderr=FORBIDDEN)

    with patch("auto_dj.proc.run_child", side_effect=forbidden) as run, \
         patch.object(downloader.proc.CANCEL, "wait", return_value=True):
        with pytest.raises(downloader.proc.Cancelled):
            downloader.download_track("abcdefghijk", tmp_path, "L", prefetched_info=info)
    assert run.call_count == 1
    assert list(tmp_path.iterdir()) == []
