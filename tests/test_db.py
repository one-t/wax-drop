import os
import tempfile
from pathlib import Path

import pytest

from auto_dj.db import StateDB


@pytest.fixture
def db():
    with tempfile.TemporaryDirectory() as tmpdir:
        yield StateDB(Path(tmpdir) / "test.db")


def test_upsert_adds_pending(db):
    db.upsert_video("v1", "pl1", "Track One")
    pending = db.get_pending("pl1")
    assert len(pending) == 1
    assert pending[0]["video_id"] == "v1"
    assert pending[0]["title"] == "Track One"


def test_mark_downloaded_removes_from_pending(db):
    db.upsert_video("v1", "pl1", "Track One")
    db.mark_downloaded("v1", "pl1")
    assert db.get_pending("pl1") == []


def test_mark_failed_removes_from_pending(db):
    db.upsert_video("v1", "pl1", "Track One")
    db.mark_failed("v1", "pl1")
    assert db.get_pending("pl1") == []


def test_upsert_does_not_reset_downloaded_status(db):
    db.upsert_video("v1", "pl1", "Track One")
    db.mark_downloaded("v1", "pl1")
    db.upsert_video("v1", "pl1", "Track One")  # second upsert must not reset to pending
    assert db.get_pending("pl1") == []


def test_pending_is_playlist_scoped(db):
    db.upsert_video("v1", "pl1", "Track One")
    db.upsert_video("v1", "pl2", "Track One")
    assert len(db.get_pending("pl1")) == 1
    assert len(db.get_pending("pl2")) == 1


def test_get_counts(db):
    db.upsert_video("v1", "pl1", "Track One")
    db.upsert_video("v2", "pl1", "Track Two")
    db.upsert_video("v3", "pl1", "Track Three")
    db.mark_downloaded("v1", "pl1")
    db.mark_failed("v2", "pl1")

    counts = {r["playlist_id"]: r for r in db.get_counts()}
    row = counts["pl1"]
    assert row["total"] == 3
    assert row["downloaded"] == 1
    assert row["pending"] == 1
    assert row["failed"] == 1


def test_reset_failed_requeues(db):
    db.upsert_video("v1", "pl1", "Track One")
    db.mark_failed("v1", "pl1")
    db.reset_failed()
    assert len(db.get_pending("pl1")) == 1


def test_reset_failed_scoped_to_playlist(db):
    db.upsert_video("v1", "pl1", "Track One")
    db.upsert_video("v2", "pl2", "Track Two")
    db.mark_failed("v1", "pl1")
    db.mark_failed("v2", "pl2")
    db.reset_failed("pl1")
    assert len(db.get_pending("pl1")) == 1
    assert len(db.get_pending("pl2")) == 0  # pl2 still failed


def test_upsert_updates_stale_title(db):
    db.upsert_video("v1", "pl1", "Old Title")
    db.upsert_video("v1", "pl1", "New Title")
    pending = db.get_pending("pl1")
    assert pending[0]["title"] == "New Title"


def _status(db, video_id):
    with db._conn() as conn:
        return conn.execute("SELECT status FROM videos WHERE video_id = ?", (video_id,)).fetchone()[0]


def test_sync_membership_orphans_and_restores(db):
    db.upsert_video("v1", "pl1", "Downloaded")
    db.mark_downloaded("v1", "pl1")
    db.upsert_video("v2", "pl1", "Pending")

    db.sync_membership("pl1", set())
    assert _status(db, "v1") == "orphaned"
    assert _status(db, "v2") == "orphaned"
    assert db.get_pending("pl1") == []

    db.sync_membership("pl1", {"v1", "v2"})
    assert _status(db, "v1") == "downloaded"
    assert _status(db, "v2") == "pending"


def test_counts_include_orphaned(db):
    db.upsert_video("v1", "pl1", "A")
    db.sync_membership("pl1", set())
    assert db.get_counts()[0]["orphaned"] == 1


@pytest.mark.skipif(not os.path.isdir("/proc/self/fd"), reason="needs /proc")
def test_connections_are_closed(tmp_path):
    """An open handle on state.db stops Windows moving or deleting it."""
    db = StateDB(tmp_path / "state.db")
    db.upsert_video("aaaaaaaaaaa", "u", "A")
    db.get_pending("u")
    db.mark_downloaded("aaaaaaaaaaa", "u")
    open_files = [os.readlink(f"/proc/self/fd/{fd}") for fd in os.listdir("/proc/self/fd")
                  if os.path.exists(f"/proc/self/fd/{fd}")]
    assert not [f for f in open_files if f.startswith(str(tmp_path))]
