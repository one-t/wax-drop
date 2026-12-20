"""Daily `yt-dlp -U` before a sync (task 5.2)."""
import json
import subprocess
import sys
from datetime import date
from unittest.mock import patch

import pytest
from click.testing import CliRunner

from auto_dj import cli, proc, ytdlp_update

DAY = date(2026, 12, 20)


@pytest.fixture
def managed(tmp_path, monkeypatch):
    folder = tmp_path / "tools"
    folder.mkdir()
    ytdlp = folder / ("yt-dlp.exe" if sys.platform == "win32" else "yt-dlp")
    ytdlp.write_text("")
    monkeypatch.setenv("AUTO_DJ_TOOLS_DIR", str(folder))
    return ytdlp


def fake_ytdlp(update_rc=0, update_out="Updated yt-dlp to stable@2026.12.12 from yt-dlp/yt-dlp",
               version="2026.12.12"):
    calls = []

    def run_child(cmd, timeout):
        calls.append(cmd[1:])
        if cmd[1:] == ["-U"]:
            if update_rc:
                return subprocess.CompletedProcess(cmd, update_rc, "", update_out)
            return subprocess.CompletedProcess(cmd, 0, update_out + "\n", "")
        return subprocess.CompletedProcess(cmd, 0, version + "\n", "")

    return run_child, calls


def test_updates_managed_ytdlp_once_a_day(managed):
    run_child, calls = fake_ytdlp()
    with patch.object(proc, "run_child", side_effect=run_child):
        first = ytdlp_update.update_if_due(DAY)
        second = ytdlp_update.update_if_due(DAY)
        next_day = ytdlp_update.update_if_due(date(2026, 12, 21))
    assert first.ok and first.version == "2026.12.12"
    assert first.message.startswith("Updated yt-dlp to stable@2026.12.12")
    assert second is None
    assert next_day is not None and next_day.ok
    assert calls.count(["-U"]) == 2


def test_ytdlp_on_path_is_never_updated(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTO_DJ_TOOLS_DIR", str(tmp_path / "empty"))
    run_child, calls = fake_ytdlp()
    with patch.object(proc, "run_child", side_effect=run_child), \
         patch("shutil.which", return_value="/usr/bin/yt-dlp"):
        assert ytdlp_update.update_if_due(DAY) is None
    assert calls == []


def test_failed_update_is_retried_at_the_next_sync(managed):
    offline = "ERROR: Unable to obtain version info (Connection refused); Please try again later"
    run_child, calls = fake_ytdlp(update_rc=100, update_out=offline, version="2025.09.26")
    with patch.object(proc, "run_child", side_effect=run_child):
        first = ytdlp_update.update_if_due(DAY)
        second = ytdlp_update.update_if_due(DAY)
    assert not first.ok
    assert first.version == "2025.09.26"
    assert first.message == offline
    assert second is not None and not second.ok
    assert not (managed.parent / ytdlp_update.STAMP_NAME).exists()


def test_timeout_is_a_failure(managed):
    def run_child(cmd, timeout):
        if cmd[1:] == ["-U"]:
            raise subprocess.TimeoutExpired(cmd, timeout)
        return subprocess.CompletedProcess(cmd, 0, "2025.09.26\n", "")

    with patch.object(proc, "run_child", side_effect=run_child):
        result = ytdlp_update.update_if_due(DAY)
    assert not result.ok and "timed out" in result.message


def _sync_events(env):
    result = CliRunner().invoke(cli.main, ["sync", "--events"])
    events = [json.loads(line) for line in result.stdout.splitlines()]
    return result, [e["type"] for e in events], events


def test_sync_goes_on_after_a_failed_update(env, managed):
    env.playlist = [{"id": "aaaaaaaaaaa", "title": "Song A", "channel": "C"}]
    offline = "ERROR: Unable to obtain version info (Connection refused)"
    run_child, _ = fake_ytdlp(update_rc=100, update_out=offline, version="2025.09.26")
    with patch.object(proc, "run_child", side_effect=run_child):
        result, types, events = _sync_events(env)
    assert result.exit_code == 0, result.output
    assert types[:2] == ["run_started", "tool_update"]
    update = events[1]
    assert update["tool"] == "yt-dlp" and update["ok"] is False
    assert update["version"] == "2025.09.26" and update["message"] == offline
    assert "track_done" in types and types[-1] == "run_finished"
    assert env.downloaded == ["aaaaaaaaaaa"]
    assert f"yt-dlp update: {offline}" in (env.tmp / "errors.log").read_text()


def test_sync_without_managed_ytdlp_has_no_update_event(env, tmp_path, monkeypatch):
    monkeypatch.setenv("AUTO_DJ_TOOLS_DIR", str(tmp_path / "empty"))
    result, types, _ = _sync_events(env)
    assert result.exit_code == 0, result.output
    assert "tool_update" not in types


def test_dry_run_does_not_update(env, managed):
    run_child, calls = fake_ytdlp()
    with patch.object(proc, "run_child", side_effect=run_child):
        result = CliRunner().invoke(cli.main, ["sync", "--dry-run"])
    assert result.exit_code == 0, result.output
    assert calls == []
