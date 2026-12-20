"""Human output and, with --events, a JSON-lines event stream on stdout."""
import json
import threading
from datetime import datetime, timezone
from pathlib import Path

import click


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Output:
    """`say` prints human text (to stderr in events mode); `emit` prints one JSON event per
    line to stdout in events mode and does nothing otherwise. Safe to call from threads."""

    def __init__(self, events: bool = False, log_path: Path | None = None):
        self.events = events
        self.log_path = log_path
        self._lock = threading.Lock()

    def say(self, message: str = "", err: bool = False):
        with self._lock:
            click.echo(message, err=err or self.events)
            if self.log_path:
                with open(self.log_path, "a", encoding="utf-8") as f:
                    f.write(message + "\n")

    def emit(self, type_: str, **fields):
        if not self.events:
            return
        line = json.dumps({"type": type_, "ts": utc_now(), **fields})  # ASCII: cp1252 pipes (#32)
        with self._lock:
            click.echo(line)
