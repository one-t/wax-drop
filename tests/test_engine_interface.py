"""The machine-readable engine interface: --events, --json, editing commands, exit codes."""
import json
import sqlite3
import tomllib
from unittest.mock import MagicMock, patch

import pytest

from auto_dj import cli
from auto_dj.db import StateDB
from tests.test_cli import URL, _status, _videos, run


def events_of(result):
    """Parse stdout; every line must be a JSON object with type and ts."""
    lines = result.stdout.splitlines()
    parsed = [json.loads(line) for line in lines]
    for event in parsed:
        assert isinstance(event, dict) and {"type", "ts"} <= event.keys(), event
        assert event["ts"].endswith("Z")
    return parsed


def types(events):
    return [e["type"] for e in events]


# ------------------------------------------------------------------ 2.1 sync events


def test_sync_events_success(env):
    env.playlist = _videos("aaaaaaaaaaa", "bbbbbbbbbbb")
    result = run("sync", "--events")
    assert result.exit_code == 0, result.output
    ev = events_of(result)
    assert types(ev)[:3] == ["run_started", "playlist_started", "playlist_enumerated"]
    assert ev[1] == {**ev[1], "label": "House", "url": URL}
    assert ev[2]["found"] == 2 and ev[2]["pending"] == 2
    for vid in ("aaaaaaaaaaa", "bbbbbbbbbbb"):
        started = next(i for i, e in enumerate(ev) if e["type"] == "track_started" and e["video_id"] == vid)
        done = next(i for i, e in enumerate(ev) if e["type"] == "track_done" and e["video_id"] == vid)
        assert started < done
        assert ev[done]["url"] == URL and ev[done]["title"] == f"Title {vid}"
        assert ev[done]["path"].endswith(f"{vid}_x.mp3") and isinstance(ev[done]["seconds"], int)
    assert ev[-1]["type"] == "run_finished"
    assert {k: ev[-1][k] for k in ("downloaded", "failed", "enumeration_errors", "cancelled")} == \
        {"downloaded": 2, "failed": 0, "enumeration_errors": 0, "cancelled": False}
    # human output went to stderr, not stdout
    assert "Downloaded 2 track(s)" in result.stderr


def test_sync_events_failure_and_summary(env):
    env.playlist = _videos("aaaaaaaaaaa", "bad00000000", "bbbbbbbbbbb", "ccccccccccc")
    result = run("sync", "--events")
    assert result.exit_code == 4
    ev = events_of(result)
    failed = [e for e in ev if e["type"] == "track_failed"]
    assert len(failed) == 1 and failed[0]["video_id"] == "bad00000000"
    assert failed[0]["message"] == "Video unavailable"
    assert ev[-1]["type"] == "run_finished"
    assert (ev[-1]["downloaded"], ev[-1]["failed"], ev[-1]["cancelled"]) == (3, 1, False)


def test_sync_events_enumeration_error_continues(env, monkeypatch):
    other = "https://www.youtube.com/playlist?list=PL2"
    from auto_dj.config import PlaylistEntry
    env.config.playlists.insert(0, PlaylistEntry(url=other, label="Broken"))

    def enumerate_(url):
        if url == other:
            raise RuntimeError("yt-dlp failed: This playlist is private")
        return _videos("aaaaaaaaaaa")

    monkeypatch.setattr(cli, "enumerate_playlist", enumerate_)
    result = run("sync", "--events")
    assert result.exit_code == 4
    ev = events_of(result)
    assert types(ev) == ["run_started", "playlist_started", "playlist_error", "playlist_started",
                         "playlist_enumerated", "track_started", "track_done", "run_finished"]
    assert ev[2]["url"] == other and "private" in ev[2]["message"]
    assert ev[-1]["enumeration_errors"] == 1 and ev[-1]["downloaded"] == 1


def test_sync_without_events_prints_no_json(env):
    env.playlist = _videos("aaaaaaaaaaa")
    result = run("sync")
    assert "Downloaded 1 track(s)" in result.stdout
    assert "run_started" not in result.output


# ------------------------------------------------------------------ 2.2 fix-art / prune events


def test_fix_art_events(env):
    folder = env.config.output_dir / "House"
    folder.mkdir(parents=True)
    names = [f"{c * 11}_Song.mp3" for c in "abcdefghij"]
    for n in names:
        (folder / n).write_bytes(b"")
    (folder / "zzzzzzzzzzz.mp3").write_bytes(b"")  # temp file of a running sync: skipped

    def add(path, vid):
        if vid.startswith("c"):
            raise OSError("thumbnail 404")
        return vid.startswith("a")

    with patch.object(cli, "add_missing_art", side_effect=add):
        result = run("fix-art", "--events")
    assert result.exit_code == 4
    ev = events_of(result)
    assert ev[0]["type"] == "job_started" and ev[0]["total"] == 10
    assert len([e for e in ev if e["type"] in ("item_done", "item_failed")]) == 10
    assert ev[-1] == {**ev[-1], "type": "job_finished", "updated": 1, "failed": 1, "cancelled": False}


def test_prune_events(env):
    env.playlist = _videos("aaaaaaaaaaa", "bbbbbbbbbbb")
    run("sync")
    env.playlist = _videos("aaaaaaaaaaa")
    result = run("prune", "--yes", "--events")
    assert result.exit_code == 0, result.output
    ev = events_of(result)
    done = [e for e in ev if e["type"] == "item_done"]
    assert [e["video_id"] for e in done] == ["bbbbbbbbbbb"]
    assert ev[-1]["type"] == "job_finished" and ev[-1]["deleted"] == 1


def test_prune_events_requires_yes_or_ids(env):
    result = run("prune", "--events")
    assert result.exit_code == 1
    assert "--yes or --ids" in result.output


# ------------------------------------------------------------------ 2.3 last_error


def test_old_database_is_upgraded_in_place(tmp_path):
    path = tmp_path / "state.db"
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE videos (video_id TEXT NOT NULL, playlist_id TEXT NOT NULL, title TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending', downloaded_at TEXT,
            PRIMARY KEY (video_id, playlist_id));
        CREATE TABLE playlists (playlist_id TEXT PRIMARY KEY, label TEXT NOT NULL);
        INSERT INTO videos VALUES ('aaaaaaaaaaa', 'u', 'A', 'downloaded', '2026-01-01');
        INSERT INTO videos VALUES ('bbbbbbbbbbb', 'u', 'B', 'pending', NULL);
    """)
    conn.commit()
    conn.close()

    db = StateDB(path)
    db.mark_failed("bbbbbbbbbbb", "u", "HTTP Error 403")
    rows = {r["video_id"]: r for r in db.get_tracks()}
    assert rows["aaaaaaaaaaa"]["status"] == "downloaded" and rows["aaaaaaaaaaa"]["last_error"] is None
    assert rows["bbbbbbbbbbb"]["last_error"] == "HTTP Error 403"
    db.mark_downloaded("bbbbbbbbbbb", "u")
    assert db.get_tracks()[1]["last_error"] is None
    StateDB(path)  # opening again is a no-op


def test_sync_records_last_error(env):
    env.playlist = _videos("bad00000000")
    run("sync")
    track = json.loads(run("tracks", "--json").stdout)[0]
    assert track["status"] == "failed" and track["last_error"] == "Video unavailable"


# ------------------------------------------------------------------ 2.4 queries


def test_status_json(env):
    env.playlist = _videos("aaaaaaaaaaa", "bad00000000")
    run("sync")
    data = json.loads(run("status", "--json").stdout)
    assert data == {"playlists": [{
        "url": URL, "label": "House", "max_tracks": 0, "synced": True,
        "total": 2, "downloaded": 1, "pending": 0, "failed": 1, "orphaned": 0,
    }]}


def test_tracks_json_and_playlist_filter(env):
    env.playlist = [
        {"id": "aaaaaaaaaaa", "title": "Moodymann - Shades of Jae", "channel": "KDJ", "thumbnail": None},
        {"id": "bbbbbbbbbbb", "title": "Untitled jam", "channel": "Some Channel", "thumbnail": None},
    ]
    run("sync")
    env.db.upsert_video("ccccccccccc", "https://www.youtube.com/playlist?list=PL9", "Other")
    every = json.loads(run("tracks", "--json").stdout)
    assert len(every) == 3
    mine = json.loads(run("tracks", "--json", "--playlist", URL).stdout)
    assert [t["video_id"] for t in mine] == ["aaaaaaaaaaa", "bbbbbbbbbbb"]
    a, b = mine
    assert (a["artist"], b["artist"]) == ("Moodymann", "Some Channel")
    assert a["status"] == "downloaded" and a["downloaded_at"]
    assert a["path"] == str(env.config.output_dir / "House" / "aaaaaaaaaaa_x.mp3")
    assert a["playlist_label"] == "House" and a["last_error"] is None
    (env.config.output_dir / "House" / "aaaaaaaaaaa_x.mp3").unlink()
    gone = json.loads(run("tracks", "--json", "--playlist", URL).stdout)[0]
    assert gone["status"] == "downloaded" and gone["path"] is None


def test_retry_selected_ids_only(env):
    other = "https://www.youtube.com/playlist?list=PL9"
    env.playlist = _videos("bad00000001", "bad00000002", "bad00000003", "aaaaaaaaaaa")
    run("sync")
    env.db.upsert_video("bad00000001", other, "Same video, other playlist")
    env.db.mark_failed("bad00000001", other, "Video unavailable")
    result = run("retry", "--url", URL, "--ids", "bad00000001,bad00000002", "--json")
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == {"reset": 2}
    rows = {(t["playlist_url"], t["video_id"]): t for t in json.loads(run("tracks", "--json").stdout)}
    assert rows[(URL, "bad00000001")]["status"] == "pending"
    assert rows[(URL, "bad00000002")]["status"] == "pending"
    assert rows[(URL, "bad00000003")]["status"] == "failed"  # not selected
    assert rows[(other, "bad00000001")]["status"] == "failed"  # same id, other playlist
    assert rows[(URL, "aaaaaaaaaaa")]["status"] == "downloaded"
    # only failed tracks are reset; --ids without --url covers every playlist
    assert json.loads(run("retry", "--ids", "aaaaaaaaaaa,bad00000001", "--json").stdout) == {"reset": 1}
    assert _status_in(env.db, other, "bad00000001") == "pending"
    assert _status_in(env.db, URL, "aaaaaaaaaaa") == "downloaded"
    # retry everything (the old behaviour) still works and reports a count
    assert json.loads(run("retry", "--json").stdout) == {"reset": 1}
    assert _status_in(env.db, URL, "bad00000003") == "pending"


def _status_in(db, url, video_id):
    with db._conn() as conn:
        return conn.execute(
            "SELECT status FROM videos WHERE video_id = ? AND playlist_id = ?", (video_id, url)
        ).fetchone()["status"]


# ------------------------------------------------------------------ 2.5 settings editing


@pytest.fixture
def cfg(tmp_path):
    """Real config file under a temp path, no mocks on load_config."""
    path = tmp_path / "config.toml"
    path.write_text(
        'output_dir = "~/Music/Auto DJ"\nextra_key = "kept"\n\n'
        '[[playlist]]\nurl = "https://www.youtube.com/playlist?list=PLA"\nlabel = "A"\n'
    )
    with patch.object(cli, "CONFIG_PATH", path), patch("auto_dj.config.CONFIG_PATH", path):
        yield path


def data_of(path):
    return tomllib.loads(path.read_text())


def test_config_show_json(cfg):
    data = json.loads(run("config", "show", "--json").stdout)
    assert data["exists"] is True and data["workers"] == 3
    assert data["playlists"] == [{"url": "https://www.youtube.com/playlist?list=PLA", "label": "A", "max_tracks": 0}]


def test_config_show_without_file(tmp_path):
    missing = tmp_path / "none.toml"
    with patch.object(cli, "CONFIG_PATH", missing), patch("auto_dj.config.CONFIG_PATH", missing):
        result = run("config", "show", "--json")
    assert result.exit_code == 0
    assert json.loads(result.stdout)["exists"] is False


def test_playlist_add_keeps_other_entries(cfg):
    result = run("playlist", "add", "https://youtube.com/playlist?list=PLB&si=share", "--label", "House",
                 "--max-tracks", "50")
    assert result.exit_code == 0, result.output
    data = data_of(cfg)
    assert data["playlist"] == [
        {"url": "https://www.youtube.com/playlist?list=PLA", "label": "A"},
        {"url": "https://www.youtube.com/playlist?list=PLB", "label": "House", "max_tracks": 50},
    ]
    assert data["extra_key"] == "kept" and data["output_dir"] == "~/Music/Auto DJ"


def test_playlist_add_label_from_probe(cfg):
    with patch.object(cli, "_check_deps"), \
         patch.object(cli, "probe_playlist", return_value={"title": "Deep Cuts", "count": 12}):
        result = run("playlist", "add", "https://www.youtube.com/watch?v=x&list=PLC")
    assert result.exit_code == 0, result.output
    assert data_of(cfg)["playlist"][-1] == {"url": "https://www.youtube.com/playlist?list=PLC", "label": "Deep Cuts"}


@pytest.mark.parametrize("args, message", [
    (["playlist", "add", "https://www.youtube.com/playlist?list=PLA&si=x", "--label", "New"], "already added"),
    (["playlist", "add", "https://www.youtube.com/playlist?list=PLZ", "--label", "a"], "folder"),
    (["playlist", "add", "https://example.com/playlist?list=PLZ", "--label", "Z"], "Not a YouTube playlist"),
    (["playlist", "add", "https://www.youtube.com/watch?v=abc", "--label", "Z"], "Not a YouTube playlist"),
    (["playlist", "add", "https://www.youtube.com/playlist?list=PLZ", "--label", "  "], "empty"),
    (["playlist", "add", "https://www.youtube.com/playlist?list=PLZ", "--label", "Z", "--max-tracks", "-1"], "max_tracks"),
    (["playlist", "edit", "https://www.youtube.com/playlist?list=NOPE", "--label", "Z"], "No configured playlist"),
    (["playlist", "remove", "https://www.youtube.com/playlist?list=NOPE"], "No configured playlist"),
    (["config", "set", "workers", "0"], "between 1 and"),
    (["config", "set", "workers", "lots"], "whole number"),
    (["config", "set", "download_delay_seconds", "--", "-1"], "between 0 and"),
    (["config", "set", "output_dir", "relative/path"], "full folder path"),
    (["config", "set", "colour", "red"], "Unknown setting"),
])
def test_invalid_edits_leave_config_untouched(cfg, args, message):
    before = cfg.read_bytes()
    result = run(*args)
    assert result.exit_code == 1, result.output
    assert message in result.output
    assert cfg.read_bytes() == before


def test_playlist_edit_and_remove(cfg):
    run("playlist", "add", "https://www.youtube.com/playlist?list=PLB", "--label", "B", "--max-tracks", "5")
    assert run("playlist", "edit", "https://www.youtube.com/playlist?list=PLB&si=1", "--label", "Bee",
               "--max-tracks", "0").exit_code == 0
    assert data_of(cfg)["playlist"][1] == {"url": "https://www.youtube.com/playlist?list=PLB", "label": "Bee"}
    assert run("playlist", "remove", "https://www.youtube.com/playlist?list=PLA").exit_code == 0
    assert [p["label"] for p in data_of(cfg)["playlist"]] == ["Bee"]


def test_config_set_values(cfg, tmp_path):
    assert run("config", "set", "workers", "5").exit_code == 0
    assert run("config", "set", "download_delay_seconds", "1.5").exit_code == 0
    assert run("config", "set", "output_dir", str(tmp_path / "Wax Drop")).exit_code == 0
    data = data_of(cfg)
    assert (data["workers"], data["download_delay_seconds"], data["output_dir"]) == (5, 1.5, str(tmp_path / "Wax Drop"))
    assert len(data["playlist"]) == 1


def _music(cfg, tmp_path):
    """Point the config at tmp/old with playlist A's folder (one MP3) and an unrelated folder."""
    old = tmp_path / "old"
    (old / "A").mkdir(parents=True)
    (old / "A" / "aaaaaaaaaaa_x.mp3").write_bytes(b"mp3")
    (old / "Other").mkdir()
    assert run("config", "set", "output_dir", str(old)).exit_code == 0
    return old, tmp_path / "new music"


def test_config_set_output_dir_move(cfg, tmp_path):
    old, new = _music(cfg, tmp_path)
    result = run("config", "set", "output_dir", str(new), "--move")
    assert result.exit_code == 0, result.output
    assert "Moved 1 playlist folder" in result.output
    assert (new / "A" / "aaaaaaaaaaa_x.mp3").read_bytes() == b"mp3"
    assert not (old / "A").exists() and (old / "Other").is_dir()  # only playlist folders move
    assert data_of(cfg)["output_dir"] == str(new)


def test_config_set_output_dir_leave(cfg, tmp_path):
    old, new = _music(cfg, tmp_path)
    assert run("config", "set", "output_dir", str(new)).exit_code == 0
    assert (old / "A" / "aaaaaaaaaaa_x.mp3").exists() and not (new / "A").exists()
    assert data_of(cfg)["output_dir"] == str(new)


def test_config_set_output_dir_move_refused(cfg, tmp_path):
    old, new = _music(cfg, tmp_path)
    before = cfg.read_bytes()
    (new / "A").mkdir(parents=True)  # the new folder already has a folder of that name
    result = run("config", "set", "output_dir", str(new), "--move")
    assert result.exit_code == 1 and "already has a folder named A" in result.output
    assert (old / "A" / "aaaaaaaaaaa_x.mp3").exists() and cfg.read_bytes() == before
    assert run("config", "set", "workers", "4", "--move").exit_code == 1
    from auto_dj.lock import job_lock
    (new / "A").rmdir()
    with job_lock(cli.LOCK_PATH):
        assert run("config", "set", "output_dir", str(new), "--move").exit_code == 3
    assert (old / "A" / "aaaaaaaaaaa_x.mp3").exists() and cfg.read_bytes() == before


def test_first_playlist_creates_config(tmp_path):
    path = tmp_path / "new" / "config.toml"
    with patch.object(cli, "CONFIG_PATH", path), patch("auto_dj.config.CONFIG_PATH", path):
        result = run("playlist", "add", "https://www.youtube.com/playlist?list=PLA", "--label", "A")
        assert result.exit_code == 0, result.output
        assert json.loads(run("config", "show", "--json").stdout)["playlists"][0]["label"] == "A"


def test_atomic_write_failure_keeps_old_file(cfg):
    before = cfg.read_bytes()
    with patch("auto_dj.configedit.os.replace", side_effect=OSError("disk full")):
        result = run("config", "set", "workers", "4")
    assert result.exit_code != 0
    assert cfg.read_bytes() == before
    assert [p.name for p in cfg.parent.iterdir()] == ["config.toml"]  # no temp file left


def test_probe_ok_and_private(cfg):
    with patch.object(cli, "_check_deps"), \
         patch.object(cli, "probe_playlist", return_value={"title": "Mix", "count": 7}):
        ok = run("playlist", "probe", "https://www.youtube.com/playlist?list=PLA", "--json")
    assert ok.exit_code == 0
    assert json.loads(ok.stdout) == {"ok": True, "url": "https://www.youtube.com/playlist?list=PLA",
                                     "title": "Mix", "count": 7}
    with patch.object(cli, "_check_deps"), \
         patch.object(cli, "probe_playlist", side_effect=RuntimeError("yt-dlp failed: ERROR: This playlist is private")):
        bad = run("playlist", "probe", "https://www.youtube.com/playlist?list=PLP", "--json")
    assert bad.exit_code != 0
    data = json.loads(bad.stdout)
    assert data["ok"] is False and "private" in data["reason"]
    bad_url = run("playlist", "probe", "https://www.youtube.com/watch?v=abc", "--json")
    assert bad_url.exit_code == 1 and json.loads(bad_url.stdout)["ok"] is False


def test_probe_uses_playlist_json():
    from auto_dj import playlist
    single = MagicMock(returncode=0, stdout='{"_type": "video", "id": "x"}', stderr="")
    with patch("auto_dj.proc.run_child", return_value=single):
        with pytest.raises(RuntimeError, match="single video"):
            playlist.probe_playlist("u")
    many = MagicMock(returncode=0, stderr="", stdout=json.dumps(
        {"_type": "playlist", "title": "T", "entries": [{"id": "a"}, None, {"id": "b"}]}))
    with patch("auto_dj.proc.run_child", return_value=many):
        assert playlist.probe_playlist("u") == {"title": "T", "count": 2}


# ------------------------------------------------------------------ 2.6 redownload / prune ids


def test_redownload_replaces_file(env):
    env.playlist = _videos("aaaaaaaaaaa")
    run("sync")
    old = env.config.output_dir / "House" / "aaaaaaaaaaa_x.mp3"
    old.write_bytes(b"old")

    def fresh(video_id, folder, label, prefetched_info=None):
        path = folder / f"{video_id}_New title.mp3"
        path.write_bytes(b"new")
        return path

    with patch.object(cli, "download_track", side_effect=fresh):
        result = run("redownload", "aaaaaaaaaaa", "--json")
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    new = env.config.output_dir / "House" / "aaaaaaaaaaa_New title.mp3"
    assert data["ok"] is True and data["path"] == str(new)
    assert new.read_bytes() == b"new" and not old.exists()
    assert sorted(p.name for p in new.parent.iterdir()) == ["aaaaaaaaaaa_New title.mp3"]


def test_failed_redownload_keeps_old_file(env):
    env.playlist = _videos("aaaaaaaaaaa")
    run("sync")
    old = env.config.output_dir / "House" / "aaaaaaaaaaa_x.mp3"
    old.write_bytes(b"old")

    def broken(video_id, folder, label, prefetched_info=None):
        (folder / f"{video_id}.webm.part").write_bytes(b"partial")
        raise RuntimeError("HTTP Error 403")

    with patch.object(cli, "download_track", side_effect=broken):
        result = run("redownload", "aaaaaaaaaaa", "--json")
    assert result.exit_code == 4
    assert json.loads(result.stdout) == {**json.loads(result.stdout), "ok": False, "message": "HTTP Error 403"}
    assert old.read_bytes() == b"old"
    assert sorted(p.name for p in old.parent.iterdir()) == ["aaaaaaaaaaa_x.mp3"]
    assert _status(env.db, "aaaaaaaaaaa") == "downloaded"


def test_redownload_of_failed_track_marks_downloaded(env):
    env.playlist = _videos("bad00000000")
    run("sync")
    with patch.object(cli, "download_track",
                      side_effect=lambda v, f, l, prefetched_info=None: (f / f"{v}_ok.mp3").write_bytes(b"") or f / f"{v}_ok.mp3"):
        assert run("redownload", "bad00000000").exit_code == 0
    assert _status(env.db, "bad00000000") == "downloaded"


def test_redownload_unknown_and_ambiguous(env):
    assert run("redownload", "nope0000000").exit_code == 1
    env.db.upsert_video("aaaaaaaaaaa", URL, "A")
    env.db.upsert_video("aaaaaaaaaaa", "https://www.youtube.com/playlist?list=PL2", "A")
    result = run("redownload", "aaaaaaaaaaa")
    assert result.exit_code == 1 and "--playlist" in result.output


def test_prune_list_json_and_ids(env):
    env.playlist = _videos("aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc")
    run("sync")
    env.playlist = _videos("aaaaaaaaaaa")
    listed = run("prune", "--list", "--json")
    assert listed.exit_code == 0, listed.output
    data = json.loads(listed.stdout)
    assert [o["video_id"] for o in data["orphans"]] == ["bbbbbbbbbbb", "ccccccccccc"] and data["errors"] == []
    folder = env.config.output_dir / "House"
    assert (folder / "bbbbbbbbbbb_x.mp3").exists()  # listing deletes nothing

    result = run("prune", "--ids", "ccccccccccc,aaaaaaaaaaa", "--events")
    assert result.exit_code == 0, result.output
    done = [e["video_id"] for e in events_of(result) if e["type"] == "item_done"]
    assert done == ["ccccccccccc"]  # aaaaaaaaaaa is not an orphan, so it is never deleted
    assert sorted(p.name for p in folder.iterdir()) == ["aaaaaaaaaaa_x.mp3", "bbbbbbbbbbb_x.mp3"]


# ------------------------------------------------------------------ 2.8 doctor and exit codes


def _fake_tools(tmp_path, names):
    folder = tmp_path / "tools"
    folder.mkdir()
    for name in names:
        script = folder / name
        version = {"yt-dlp": "2026.12.12", "deno": "deno 2.9.9 (stable)"}.get(
            name, f"{name} version 9.0.1 Copyright")
        script.write_text(f"#!/bin/sh\necho '{version}'\n")
        script.chmod(0o755)
    return folder


@pytest.mark.skipif(__import__("sys").platform == "win32", reason="shell-script fake tools")
def test_doctor_json_all_found(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTO_DJ_TOOLS_DIR", str(_fake_tools(tmp_path, ["yt-dlp", "ffmpeg", "ffprobe", "deno"])))
    result = run("doctor", "--json")
    assert result.exit_code == 0, result.output
    data = json.loads(result.stdout)
    assert data["ok"] is True
    assert {n: t["version"] for n, t in data["tools"].items()} == \
        {"yt-dlp": "2026.12.12", "ffmpeg": "9.0.1", "ffprobe": "9.0.1", "deno": "2.9.9"}
    assert data["tools"]["deno"]["required"] is False
    assert set(data["paths"]) == {"home", "config", "state", "sync_log", "errors_log"}


@pytest.mark.skipif(__import__("sys").platform == "win32", reason="shell-script fake tools")
def test_doctor_missing_ffmpeg(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTO_DJ_TOOLS_DIR", str(_fake_tools(tmp_path, ["yt-dlp", "ffprobe"])))
    with patch("shutil.which", return_value=None):
        result = run("doctor", "--json")
    assert result.exit_code == 2
    data = json.loads(result.stdout)
    assert data["ok"] is False and data["tools"]["ffmpeg"] == {**data["tools"]["ffmpeg"], "found": False, "path": None}


def test_missing_tools_hint_from_the_app_never_says_brew(tmp_path, monkeypatch):
    # Bug #34: run by the app (AUTO_DJ_TOOLS_DIR set), exit 2 must not tell people to use a terminal.
    monkeypatch.setenv("AUTO_DJ_TOOLS_DIR", str(tmp_path / "empty-tools"))
    with patch("shutil.which", return_value=None):
        result = run("sync")
    assert result.exit_code == 2
    assert "brew" not in result.output and "winget" not in result.output
    assert "Wax Drop couldn't get its download tools" in result.output.strip().splitlines()[-1]


def test_missing_tools_hint_for_the_cli_still_says_how_to_install(monkeypatch):
    monkeypatch.delenv("AUTO_DJ_TOOLS_DIR", raising=False)
    with patch("shutil.which", return_value=None):
        result = run("sync")
    assert result.exit_code == 2
    assert "Install with:" in result.output


def test_exit_codes(env, tmp_path):
    env.playlist = _videos("aaaaaaaaaaa")
    assert run("sync").exit_code == 0
    assert run("sync", "--bogus-option").exit_code == 1  # usage error (Click's default would be 2)
    assert run("no-such-command").exit_code == 1
    with patch.object(cli, "load_config", side_effect=ValueError("bad config")):
        assert run("sync").exit_code == 1
    from auto_dj.lock import job_lock
    with job_lock(cli.LOCK_PATH):
        assert run("sync").exit_code == 3
    env.playlist = _videos("bad00000000")
    assert run("sync").exit_code == 4


def test_config_keeps_playlist_blocks(cfg):
    run("playlist", "add", "https://www.youtube.com/playlist?list=PLB", "--label", "Bee", "--max-tracks", "5")
    text = cfg.read_text()
    assert text.count("[[playlist]]") == 2 and "playlist = [" not in text
    assert text.index("extra_key") < text.index("[[playlist]]")  # top-level keys stay above


def test_app_sync_writes_sync_log(env, tmp_path):
    log = tmp_path / "sync.log"
    env.playlist = _videos("aaaaaaaaaaa", "bad00000000")
    with patch.object(cli, "SYNC_LOG", log):
        run("sync")  # a plain CLI run: the schedule redirects its output, the engine writes nothing
        assert not log.exists()
        env.playlist = _videos("aaaaaaaaaaa", "bbbbbbbbbbb", "bad00000000")
        result = run("sync", "--events")
        run("sync", "--events", "--dry-run")  # nothing downloaded, nothing logged
    lines = log.read_text(encoding="utf-8").splitlines()
    assert lines[0].startswith("--- Sync started ")
    assert sum(line.startswith("--- Sync started") for line in lines) == 1
    # the log holds the same human lines the app showed live (stderr in events mode)
    assert [x for x in result.stderr.splitlines() if x.strip()] == [x for x in lines[1:] if x.strip()]
    assert any("Downloaded 1 track(s)" in x for x in lines)


def test_logs_json(env, tmp_path):
    log = tmp_path / "sync.log"
    env.playlist = [{"id": "bad00000000", "title": "Broken Tune", "channel": "C", "thumbnail": None}]
    with patch.object(cli, "SYNC_LOG", log):
        assert json.loads(run("logs", "--json").stdout) == {"sync": [], "errors": []}
        run("sync", "--events")
        with open(env.tmp / "errors.log", "a", encoding="utf-8") as f:
            f.write("not a log line\n")
        data = json.loads(run("logs", "--json").stdout)
        assert data["sync"][0].startswith("--- Sync started ")
        assert any("✗" in line for line in data["sync"])
        assert run("logs", "--json").stdout.isascii()  # Windows pipes are cp1252, not UTF-8
        failed, odd = data["errors"]
        assert failed["track"] == "bad00000000" and failed["title"] == "Broken Tune"
        assert failed["message"] == "Video unavailable" and failed["time"].startswith("20")
        assert odd == {"time": None, "track": None, "title": None, "message": "not a log line"}
        assert json.loads(run("logs", "--json", "-n", "1").stdout)["errors"] == [odd]


def test_dumps_round_trips_odd_shapes():
    from auto_dj import configedit
    for data in ({}, {"playlist": []}, {"a": {"nested": 1}, "playlist": [{"url": "u", "label": "L"}]},
                 {"playlist": [{"url": "u", "tags": ["x"]}]}):
        assert tomllib.loads(configedit.dumps(data)) == data


# ------------------------------------------------------------------ Windows pipes (#32)

ODD_TITLE = "Song \u2713 \u2192 \U0001f3b5 \u6771\u4eac"  # none of these exist in cp1252


def test_json_and_events_are_ascii_for_cp1252_pipes(env):
    env.playlist = [{"id": "aaaaaaaaaaa", "title": ODD_TITLE, "channel": "C", "thumbnail": None}]
    sync = run("sync", "--events")
    assert sync.exit_code == 0, sync.output
    assert sync.stdout.isascii()
    assert any(e.get("title") == ODD_TITLE for e in events_of(sync))
    tracks = run("tracks", "--json").stdout
    assert tracks.isascii()
    assert json.loads(tracks)[0]["title"] == ODD_TITLE


def test_real_engine_under_cp1252_stdout(tmp_path):
    """The engine as a real process with a cp1252 stdout, like a pipe on Windows."""
    import os
    import subprocess
    import sys
    (tmp_path / "config.toml").write_text(
        f'[[playlist]]\nurl = "https://www.youtube.com/playlist?list=PLA"\nlabel = "{ODD_TITLE}"\n',
        encoding="utf-8",
    )
    proc = subprocess.run(
        [sys.executable, "-m", "auto_dj", "config", "show", "--json"],
        capture_output=True,
        env={**os.environ, "AUTO_DJ_HOME": str(tmp_path), "PYTHONIOENCODING": "cp1252"},
    )
    assert proc.returncode == 0, proc.stderr.decode("utf-8", "replace")
    assert json.loads(proc.stdout.decode("ascii"))["playlists"][0]["label"] == ODD_TITLE
