"""Adds sync.log and errors.log to the 6.10 fixture library (AUTO_DJ_HOME), like a few nights of syncs."""
import os
import sqlite3
from pathlib import Path

home = Path(os.environ["AUTO_DJ_HOME"])
db = sqlite3.connect(home / "state.db")
labels = dict(db.execute("SELECT playlist_id, label FROM playlists"))
failed = db.execute("SELECT video_id, playlist_id FROM videos WHERE status = 'failed' ORDER BY rowid").fetchall()

sync = []
for night in (17, 18, 19):
    sync.append(f"=== Sync started 2026-12-{night}T03:00:02 ===")
    for i, (url, label) in enumerate(labels.items()):
        sync.append(f"Playlist: {label} ({url})")
        new = (i * night) % 4
        sync.append(f"  {new} new, {max(0, (i * 7) % 5 - 2)} failed, {(i * 13) % 400} already downloaded")
    sync.append(f"=== Sync finished 2026-12-{night}T03:{40 + night}:10: 61 downloaded, 9 failed ===")
(home / "sync.log").write_text("\n".join(sync) + "\n", encoding="utf-8")

messages = [
    "ERROR: [youtube] {id}: Video unavailable. This video has been removed by the uploader",
    "ERROR: [youtube] {id}: Video unavailable. This video is not available in your country",
    "ERROR: [youtube] {id}: Sign in to confirm your age. This video may be inappropriate for some users.",
    "ERROR: [youtube] {id}: Private video. Sign in if you've been granted access to this video",
]
errors = []
for n, (vid, url) in enumerate(failed):
    errors.append(f"[2026-12-19T03:{n % 60:02d}:{(n * 7) % 60:02d}] {vid}: " + messages[n % len(messages)].format(id=vid))
(home / "errors.log").write_text("\n".join(errors) + "\n", encoding="utf-8")
print(len(sync), "sync.log lines,", len(errors), "errors.log entries")
