from unittest.mock import patch

import pytest

from auto_dj import paths
from auto_dj.db import StateDB


@pytest.fixture
def no_override(monkeypatch):
    monkeypatch.delenv("AUTO_DJ_HOME", raising=False)


def test_macos_home(no_override, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))  # Path.home() on Windows
    with patch("sys.platform", "darwin"):
        assert paths.home_dir() == tmp_path / "Library" / "Application Support" / "auto-dj"


def test_windows_home(no_override, tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    with patch("sys.platform", "win32"):
        assert paths.home_dir() == tmp_path / "Local" / "auto-dj"


def test_linux_home_is_legacy(no_override):
    with patch("sys.platform", "linux"):
        assert paths.home_dir() == paths.LEGACY_DIR


def test_override(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTO_DJ_HOME", str(tmp_path / "custom"))
    assert paths.home_dir() == tmp_path / "custom"


def _legacy_library(legacy):
    legacy.mkdir(parents=True)
    (legacy / "config.toml").write_text('[[playlist]]\nurl = "u"\n')
    db = StateDB(legacy / "state.db")
    db.upsert_video("aaaaaaaaaaa", "u", "A")
    db.mark_downloaded("aaaaaaaaaaa", "u")
    db.upsert_video("bbbbbbbbbbb", "u", "B")
    (legacy / "errors.log").write_text("old error\n")
    (legacy / "song.mp3").write_bytes(b"music")
    return [tuple(r) for r in db.get_counts()]


def test_migrate_moves_settings_not_music(no_override, tmp_path):
    legacy, home = tmp_path / "legacy", tmp_path / "new"
    before = _legacy_library(legacy)
    assert paths.migrate_legacy(home, legacy) is True
    for name in ("config.toml", "state.db", "errors.log"):
        assert (home / name).exists() and not (legacy / name).exists()
    assert (legacy / "song.mp3").read_bytes() == b"music"
    assert not (home / "song.mp3").exists()
    assert str(home) in (legacy / "MOVED.txt").read_text()
    assert [tuple(r) for r in StateDB(home / "state.db").get_counts()] == before


def test_migrate_runs_once(no_override, tmp_path):
    legacy, home = tmp_path / "legacy", tmp_path / "new"
    _legacy_library(legacy)
    assert paths.migrate_legacy(home, legacy) is True
    (legacy / "config.toml").write_text("# recreated by hand\n")
    assert paths.migrate_legacy(home, legacy) is False
    assert (legacy / "config.toml").exists()


def test_migrate_skipped_under_override(tmp_path, monkeypatch):
    legacy, home = tmp_path / "legacy", tmp_path / "new"
    _legacy_library(legacy)
    monkeypatch.setenv("AUTO_DJ_HOME", str(home))
    assert paths.migrate_legacy(home, legacy) is False
    assert (legacy / "config.toml").exists()


def test_migrate_noop_without_legacy(no_override, tmp_path):
    assert paths.migrate_legacy(tmp_path / "new", tmp_path / "legacy") is False
    assert not (tmp_path / "new").exists()
