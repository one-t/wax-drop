"""CLI-level tests for sync, status and prune with yt-dlp and downloads mocked."""
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from auto_dj import cli
from auto_dj.config import Config, PlaylistEntry
from auto_dj.db import StateDB

URL = "https://www.youtube.com/playlist?list=PL1"


@pytest.fixture
def env(tmp_path):
    """Isolated config, state DB and logs; returns a helper namespace."""
    db = StateDB(tmp_path / "state.db")
    config = Config(
        playlists=[PlaylistEntry(url=URL, label="House")],
        output_dir=tmp_path / "music",
        download_delay_seconds=0,
    )
    downloaded = []

    def fake_download(video_id, output_dir, label, prefetched_info=None):
        if video_id.startswith("bad"):
            raise RuntimeError("Video unavailable")
        downloaded.append(video_id)
        path = output_dir / f"{video_id}_x.mp3"
        path.write_bytes(b"")
        return path

    class Env:
        pass

    e = Env()
    e.db, e.config, e.downloaded, e.tmp = db, config, downloaded, tmp_path
    e.playlist = []

    with patch.object(cli, "StateDB", return_value=db), \
         patch.object(cli, "load_config", return_value=config), \
         patch.object(cli, "_check_deps"), \
         patch.object(cli, "_notify"), \
         patch.object(cli, "ERRORS_LOG", tmp_path / "errors.log"), \
         patch.object(cli, "download_track", side_effect=fake_download), \
         patch.object(cli, "enumerate_playlist", side_effect=lambda url: e.playlist):
        yield e


def _videos(*ids):
    return [{"id": i, "title": f"Title {i}", "channel": "Chan", "thumbnail": None} for i in ids]


def _status(db, video_id):
    with db._conn() as conn:
        return conn.execute(
            "SELECT status FROM videos WHERE video_id = ?", (video_id,)
        ).fetchone()["status"]


def run(*args):
    return CliRunner().invoke(cli.main, list(args))


def test_sync_downloads_pending(env):
    env.playlist = _videos("aaaaaaaaaaa", "bbbbbbbbbbb")
    result = run("sync")
    assert result.exit_code == 0, result.output
    assert sorted(env.downloaded) == ["aaaaaaaaaaa", "bbbbbbbbbbb"]
    assert "Downloaded 2 track(s)" in result.output
    assert _status(env.db, "aaaaaaaaaaa") == "downloaded"


def test_sync_up_to_date(env):
    env.playlist = _videos("aaaaaaaaaaa")
    run("sync")
    result = run("sync")
    assert "Library is up to date" in result.output
    assert env.downloaded == ["aaaaaaaaaaa"]


def test_sync_limit(env):
    env.playlist = _videos("aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc")
    result = run("sync", "--limit", "1")
    assert result.exit_code == 0, result.output
    assert len(env.downloaded) == 1
    assert len(env.db.get_pending(URL)) == 2


def test_sync_dry_run(env):
    env.playlist = _videos("aaaaaaaaaaa")
    result = run("sync", "--dry-run")
    assert "Would download 1 track(s)" in result.output
    assert env.downloaded == []
    assert _status(env.db, "aaaaaaaaaaa") == "pending"


def test_sync_failure_marks_failed_and_continues(env):
    env.playlist = _videos("bad00000000", "aaaaaaaaaaa")
    result = run("sync")
    assert result.exit_code == 0, result.output
    assert _status(env.db, "bad00000000") == "failed"
    assert env.downloaded == ["aaaaaaaaaaa"]
    assert "Video unavailable" in (env.tmp / "errors.log").read_text()


def test_sync_marks_and_restores_orphans(env):
    env.playlist = _videos("aaaaaaaaaaa", "bbbbbbbbbbb")
    run("sync")
    env.playlist = _videos("aaaaaaaaaaa")
    run("sync")
    assert _status(env.db, "bbbbbbbbbbb") == "orphaned"
    assert (env.config.output_dir / "House" / "bbbbbbbbbbb_x.mp3").exists()

    result = run("status")
    assert "Orphaned" in result.output

    env.playlist = _videos("aaaaaaaaaaa", "bbbbbbbbbbb")
    run("sync")
    assert _status(env.db, "bbbbbbbbbbb") == "downloaded"
    assert env.downloaded.count("bbbbbbbbbbb") == 1


def test_orphans_ignore_max_tracks_window(env):
    env.config.playlists[0].max_tracks = 1
    env.playlist = _videos("aaaaaaaaaaa", "bbbbbbbbbbb")
    run("sync")
    run("sync")
    assert env.downloaded == ["bbbbbbbbbbb"]
    with env.db._conn() as conn:
        orphaned = conn.execute("SELECT COUNT(*) FROM videos WHERE status = 'orphaned'").fetchone()[0]
    assert orphaned == 0


def test_enumeration_failure_does_not_orphan(env):
    env.playlist = _videos("aaaaaaaaaaa")
    run("sync")
    with patch.object(cli, "enumerate_playlist", side_effect=RuntimeError("network")):
        result = run("sync")
    assert "failed to enumerate" in result.output
    assert _status(env.db, "aaaaaaaaaaa") == "downloaded"


def test_prune_keeps_ids_with_underscores(env):
    playlist_dir = env.config.output_dir / "House"
    playlist_dir.mkdir(parents=True)
    live = playlist_dir / "ab_cdEFgh12_Some_Track.mp3"
    gone = playlist_dir / "zzzzzzzzzzz_Old_Track.mp3"
    live.write_bytes(b"")
    gone.write_bytes(b"")
    env.playlist = _videos("ab_cdEFgh12")

    result = run("prune", "--yes")
    assert result.exit_code == 0, result.output
    assert live.exists()
    assert not gone.exists()
    assert "Pruned 1 file(s)" in result.output


def test_missing_config_exits_with_message(tmp_path):
    with patch("auto_dj.config.CONFIG_PATH", tmp_path / "missing.toml"):
        result = run("status")
    assert result.exit_code == 1
    assert "auto-dj init" in result.output
    assert "Traceback" not in result.output
