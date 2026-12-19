"""Child processes that can be cancelled, and the cancel request itself.

A job is cancelled by SIGTERM, Ctrl-C (SIGINT), or a line "cancel" on stdin (Windows has no
SIGTERM for console children). Each yt-dlp/ffmpeg child runs in its own process group, so
cancelling stops the whole tree, not just yt-dlp.
"""
import os
import signal
import subprocess
import sys
import threading
import time
from contextlib import contextmanager

CANCEL = threading.Event()
_POLL = 0.2


class Cancelled(Exception):
    """The job was asked to stop."""


def _kill_tree(p: subprocess.Popen):
    if p.poll() is not None:
        return
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        return
    try:
        os.killpg(p.pid, signal.SIGTERM)
        try:
            p.wait(timeout=3)
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def run_child(cmd: list[str], timeout: float) -> subprocess.CompletedProcess:
    """Like subprocess.run(cmd, capture_output=True, text=True, timeout=timeout), but
    stops the child's whole process group and raises Cancelled when CANCEL is set."""
    if CANCEL.is_set():
        raise Cancelled()
    windows = sys.platform == "win32"
    p = subprocess.Popen(
        cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, start_new_session=not windows,
        creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if windows else 0,
    )
    deadline = time.monotonic() + timeout
    try:
        while True:
            try:
                out, err = p.communicate(timeout=_POLL)
                return subprocess.CompletedProcess(cmd, p.returncode, out, err)
            except subprocess.TimeoutExpired:
                if CANCEL.is_set():
                    raise Cancelled()
                if time.monotonic() > deadline:
                    raise subprocess.TimeoutExpired(cmd, timeout)
    finally:
        _kill_tree(p)
        if p.poll() is None:
            p.wait()


def _watch_stdin():
    try:
        for line in sys.stdin:
            if line.strip() == "cancel":
                CANCEL.set()
                return
    except (OSError, ValueError):
        pass


@contextmanager
def cancellation(watch_stdin: bool = False):
    """Turn SIGTERM / Ctrl-C (and, if asked, a stdin "cancel" line) into CANCEL for a job.

    A second Ctrl-C raises KeyboardInterrupt as usual.
    """
    CANCEL.clear()

    def on_signal(signum, frame):
        if signum == signal.SIGINT:
            if CANCEL.is_set():
                raise KeyboardInterrupt
            sys.stderr.write("\nCancelling... (press Ctrl-C again to stop immediately)\n")
        CANCEL.set()

    previous = {}
    if threading.current_thread() is threading.main_thread():
        for sig in (signal.SIGTERM, signal.SIGINT, getattr(signal, "SIGBREAK", None)):
            if sig is not None:
                previous[sig] = signal.signal(sig, on_signal)
    if watch_stdin:
        threading.Thread(target=_watch_stdin, daemon=True).start()
    try:
        yield
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
