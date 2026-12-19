"""Cancelling a real `auto-dj sync --events` process whose (fake) yt-dlp hangs mid-download."""
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time
import uuid

import pytest

from auto_dj.db import StateDB

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="fake tools are Python scripts")

URL = "https://www.youtube.com/playlist?list=PLcancel"
IDS = ["aaaaaaaaaaa", "bbbbbbbbbbb", "ccccccccccc"]

FAKE_YTDLP = '''#!{python}
import json, subprocess, sys
args = sys.argv[1:]
if "--flat-playlist" in args:
    entries = [{{"id": i, "title": "Song " + i, "channel": "C"}} for i in {ids!r}]
    print(json.dumps({{"_type": "playlist", "title": "T", "entries": entries}}))
    sys.exit(0)
if "--extract-audio" in args:
    template = args[args.index("-o") + 1]
    open(template.replace("%(ext)s", "webm.part"), "w").write("partial")
    # stands in for ffmpeg: a grandchild that must die with the job
    subprocess.run([sys.executable, "-c", "import time; time.sleep(120)", "{marker}"])
sys.exit(1)
'''


@pytest.fixture
def job(tmp_path):
    marker = f"auto-dj-cancel-test-{uuid.uuid4().hex}"
    tools = tmp_path / "tools"
    tools.mkdir()
    ytdlp = tools / "yt-dlp"
    ytdlp.write_text(FAKE_YTDLP.format(python=sys.executable, ids=IDS, marker=marker))
    ytdlp.chmod(0o755)
    (tools / "ffmpeg").write_text("#!/bin/sh\n")
    (tools / "ffmpeg").chmod(0o755)
    home = tmp_path / "home"
    home.mkdir()
    music = tmp_path / "music"
    (home / "config.toml").write_text(
        f'output_dir = "{music}"\ndownload_delay_seconds = 0\n\n'
        f'[[playlist]]\nurl = "{URL}"\nlabel = "Cancel Me"\n'
    )
    env = {**os.environ, "AUTO_DJ_HOME": str(home), "AUTO_DJ_TOOLS_DIR": str(tools)}
    p = subprocess.Popen(
        [sys.executable, "-m", "auto_dj", "sync", "--events", "--workers", "2"],
        env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )
    lines: queue.Queue = queue.Queue()
    threading.Thread(target=lambda: [lines.put(line) for line in p.stdout], daemon=True).start()

    class Job:
        pass

    j = Job()
    j.p, j.lines, j.home, j.folder, j.marker = p, lines, home, music / "Cancel Me", marker
    yield j
    if p.poll() is None:
        p.kill()
    subprocess.run(["pkill", "-f", marker])


def _wait_for_two_downloads(job):
    events, deadline = [], time.time() + 30
    while time.time() < deadline:
        try:
            events.append(json.loads(job.lines.get(timeout=0.2)))
        except queue.Empty:
            pass
        started = [e for e in events if e["type"] == "track_started"]
        parts = list(job.folder.glob("*.webm.part")) if job.folder.exists() else []
        if len(started) == 2 and len(parts) == 2:
            return events
    pytest.fail(f"downloads never started: {events}, stderr: {job.p.stderr.read() if job.p.poll() is not None else ''}")


def _finish(job, events):
    job.p.wait(timeout=30)
    while not job.lines.empty():
        events.append(json.loads(job.lines.get()))
    return events


def _assert_cancelled_cleanly(job, events):
    assert job.p.returncode == 0, job.p.stderr.read()
    assert events[-1]["type"] == "run_finished"
    assert events[-1]["cancelled"] is True and events[-1]["downloaded"] == 0
    assert events[-1]["failed"] == 0
    assert not [e for e in events if e["type"] in ("track_done", "track_failed")]
    assert len([e for e in events if e["type"] == "track_started"]) == 2  # third never started
    db = StateDB(job.home / "state.db")
    assert {vid: s for vid, s in db.get_statuses(URL).items()} == {i: "pending" for i in IDS}
    assert list(job.folder.iterdir()) == []  # no <id>.* temporaries
    survivors = subprocess.run(["pgrep", "-f", job.marker], capture_output=True, text=True).stdout
    assert survivors == "", "ffmpeg stand-in survived the cancel"
    assert not (job.home / "job.lock").exists() or _lock_is_free(job.home / "job.lock")


def _lock_is_free(path):
    from auto_dj.lock import job_lock
    with job_lock(path):
        return True


def test_sigterm_cancels_sync(job):
    events = _wait_for_two_downloads(job)
    job.p.send_signal(signal.SIGTERM)
    _assert_cancelled_cleanly(job, _finish(job, events))


def test_stdin_cancel_line_cancels_sync(job):
    events = _wait_for_two_downloads(job)
    job.p.stdin.write("cancel\n")
    job.p.stdin.flush()
    _assert_cancelled_cleanly(job, _finish(job, events))
