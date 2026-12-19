"""Integration tests for sync using mocked yt-dlp subprocess calls."""
import json
from unittest.mock import MagicMock, patch

import pytest

from auto_dj.playlist import enumerate_playlist


def _mock_run(stdout: str, returncode: int = 0) -> MagicMock:
    result = MagicMock()
    result.returncode = returncode
    result.stdout = stdout
    result.stderr = "error output"
    return result


def test_enumerate_playlist_returns_videos():
    fake_output = json.dumps({
        "entries": [
            {"id": "abc123", "title": "Track One"},
            {"id": "def456", "title": "Track Two"},
        ]
    })
    with patch("auto_dj.proc.run_child", return_value=_mock_run(fake_output)):
        videos = enumerate_playlist("https://www.youtube.com/playlist?list=test")

    assert len(videos) == 2
    assert videos[0]["id"] == "abc123"
    assert videos[0]["title"] == "Track One"
    assert videos[1]["id"] == "def456"
    assert videos[1]["title"] == "Track Two"


def test_enumerate_playlist_raises_on_nonzero_exit():
    with patch("auto_dj.proc.run_child", return_value=_mock_run("", returncode=1)):
        with pytest.raises(RuntimeError, match="yt-dlp failed"):
            enumerate_playlist("https://www.youtube.com/playlist?list=test")


def test_enumerate_playlist_skips_null_entries():
    fake_output = json.dumps({
        "entries": [
            {"id": "abc123", "title": "Track One"},
            None,
            {"id": "def456", "title": "Track Two"},
        ]
    })
    with patch("auto_dj.proc.run_child", return_value=_mock_run(fake_output)):
        videos = enumerate_playlist("https://www.youtube.com/playlist?list=test")

    assert len(videos) == 2


def test_enumerate_playlist_handles_missing_title():
    fake_output = json.dumps({
        "entries": [{"id": "abc123"}]
    })
    with patch("auto_dj.proc.run_child", return_value=_mock_run(fake_output)):
        videos = enumerate_playlist("https://www.youtube.com/playlist?list=test")

    assert videos[0]["title"] == "abc123"  # falls back to ID


def test_enumerate_playlist_returns_channel_key():
    fake_output = json.dumps({
        "entries": [{"id": "abc123", "title": "Track One", "channel": "DJ Channel"}]
    })
    with patch("auto_dj.proc.run_child", return_value=_mock_run(fake_output)):
        videos = enumerate_playlist("https://www.youtube.com/playlist?list=test")
    assert "channel" in videos[0]
    assert videos[0]["channel"] == "DJ Channel"


def test_enumerate_playlist_handles_warning_prefix():
    warning_prefix = "WARNING: Some yt-dlp warning\n"
    fake_output = warning_prefix + json.dumps({
        "entries": [{"id": "abc123", "title": "Track One"}]
    })
    with patch("auto_dj.proc.run_child", return_value=_mock_run(fake_output)):
        videos = enumerate_playlist("https://www.youtube.com/playlist?list=test")
    assert len(videos) == 1


def test_enumerate_playlist_falls_back_to_hqdefault_thumbnail():
    # Real flat-playlist entries have "thumbnails" (a list) but no "thumbnail".
    fake_output = json.dumps({
        "entries": [{"id": "abc123", "title": "T", "thumbnails": [{"url": "https://x/small.jpg"}]}]
    })
    with patch("auto_dj.proc.run_child", return_value=_mock_run(fake_output)):
        videos = enumerate_playlist("https://www.youtube.com/playlist?list=test")
    assert videos[0]["thumbnail"] == "https://i.ytimg.com/vi/abc123/hqdefault.jpg"
