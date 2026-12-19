from pathlib import Path
import sys
from unittest.mock import patch

from auto_dj import tools


def _exe(folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (f"{name}.exe" if sys.platform == "win32" else name)
    path.write_text("")
    return path


def test_tools_dir_wins_over_path(tmp_path, monkeypatch):
    managed = _exe(tmp_path / "tools", "yt-dlp")
    monkeypatch.setenv("AUTO_DJ_TOOLS_DIR", str(tmp_path / "tools"))
    with patch("shutil.which", return_value="/usr/bin/yt-dlp"):
        assert tools.find_tool("yt-dlp") == str(managed)


def test_falls_back_to_path(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTO_DJ_TOOLS_DIR", str(tmp_path / "empty"))
    with patch("shutil.which", return_value="/usr/bin/ffmpeg"):
        assert tools.find_tool("ffmpeg") == "/usr/bin/ffmpeg"


def test_ytdlp_command_with_managed_tools(tmp_path, monkeypatch):
    folder = tmp_path / "tools"
    ytdlp, ffmpeg, deno = (_exe(folder, n) for n in ("yt-dlp", "ffmpeg", "deno"))
    monkeypatch.setenv("AUTO_DJ_TOOLS_DIR", str(folder))
    with patch("shutil.which", return_value=None):
        cmd = tools.ytdlp_command()
    assert cmd == [
        str(ytdlp), "--ffmpeg-location", str(folder), "--js-runtimes", f"deno:{deno}",
    ]


def test_ytdlp_command_path_only(monkeypatch):
    monkeypatch.delenv("AUTO_DJ_TOOLS_DIR", raising=False)
    which = {"yt-dlp": "/opt/homebrew/bin/yt-dlp", "ffmpeg": "/opt/homebrew/bin/ffmpeg",
             "deno": "/opt/homebrew/bin/deno"}
    with patch("shutil.which", side_effect=which.get):
        cmd = tools.ytdlp_command()
    # deno on PATH is found by yt-dlp itself; --js-runtimes is only passed for the managed one
    assert cmd == ["/opt/homebrew/bin/yt-dlp", "--ffmpeg-location", str(Path("/opt/homebrew/bin"))]


def test_missing_everything(monkeypatch):
    monkeypatch.delenv("AUTO_DJ_TOOLS_DIR", raising=False)
    with patch("shutil.which", return_value=None):
        assert tools.ytdlp_command() == ["yt-dlp"]
        assert tools.searched_locations() == "PATH"
