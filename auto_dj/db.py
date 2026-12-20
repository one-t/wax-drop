import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .paths import HOME

DB_PATH = HOME / "state.db"


class StateDB:
    def __init__(self, path: Path = DB_PATH):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        """A connection that commits (or rolls back) and is CLOSED on exit.

        sqlite3's own `with conn:` only commits; an unclosed connection keeps state.db open,
        which on Windows stops it being moved or deleted.
        """
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self):
        with self._conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS videos (
                    video_id      TEXT NOT NULL,
                    playlist_id   TEXT NOT NULL,
                    title         TEXT NOT NULL,
                    status        TEXT NOT NULL DEFAULT 'pending',
                    downloaded_at TEXT,
                    PRIMARY KEY (video_id, playlist_id)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS playlists (
                    playlist_id TEXT PRIMARY KEY,
                    label       TEXT NOT NULL
                )
            """)
            # In-place upgrades for databases made by older versions.
            columns = {r["name"] for r in conn.execute("PRAGMA table_info(videos)")}
            for column in ("channel", "last_error"):
                if column not in columns:
                    conn.execute(f"ALTER TABLE videos ADD COLUMN {column} TEXT")

    def upsert_video(self, video_id: str, playlist_id: str, title: str, channel: str | None = None):
        with self._conn() as conn:
            conn.execute("""
                INSERT INTO videos (video_id, playlist_id, title, channel, status)
                VALUES (?, ?, ?, ?, 'pending')
                ON CONFLICT (video_id, playlist_id) DO UPDATE SET
                    title = excluded.title,
                    channel = COALESCE(excluded.channel, videos.channel)
            """, (video_id, playlist_id, title, channel))

    def get_pending(self, playlist_id: str) -> list[sqlite3.Row]:
        with self._conn() as conn:
            return conn.execute("""
                SELECT video_id, title FROM videos
                WHERE playlist_id = ? AND status = 'pending'
                ORDER BY rowid
            """, (playlist_id,)).fetchall()

    def get_statuses(self, playlist_id: str) -> dict[str, str]:
        """{video_id: status} for one playlist; read-only."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT video_id, status FROM videos WHERE playlist_id = ?", (playlist_id,)
            ).fetchall()
            return {r["video_id"]: r["status"] for r in rows}

    def mark_downloaded(self, video_id: str, playlist_id: str):
        now = datetime.now(timezone.utc).isoformat()
        with self._conn() as conn:
            conn.execute("""
                UPDATE videos SET status = 'downloaded', downloaded_at = ?, last_error = NULL
                WHERE video_id = ? AND playlist_id = ?
            """, (now, video_id, playlist_id))

    def mark_failed(self, video_id: str, playlist_id: str, error: str | None = None):
        with self._conn() as conn:
            conn.execute("""
                UPDATE videos SET status = 'failed', last_error = ?
                WHERE video_id = ? AND playlist_id = ?
            """, (error, video_id, playlist_id))

    def set_last_error(self, video_id: str, playlist_id: str, error: str):
        with self._conn() as conn:
            conn.execute(
                "UPDATE videos SET last_error = ? WHERE video_id = ? AND playlist_id = ?",
                (error, video_id, playlist_id),
            )

    def get_tracks(self, playlist_id: str | None = None) -> list[sqlite3.Row]:
        """Every tracked video (or one playlist's), in playlist order."""
        query = """
            SELECT video_id, playlist_id, title, channel, status, downloaded_at, last_error
            FROM videos {where} ORDER BY playlist_id, rowid
        """
        with self._conn() as conn:
            if playlist_id is None:
                return conn.execute(query.format(where="")).fetchall()
            return conn.execute(
                query.format(where="WHERE playlist_id = ?"), (playlist_id,)
            ).fetchall()

    def find_video(self, video_id: str) -> list[sqlite3.Row]:
        with self._conn() as conn:
            return conn.execute(
                "SELECT video_id, playlist_id, title, channel, status FROM videos WHERE video_id = ?",
                (video_id,),
            ).fetchall()

    def sync_membership(self, playlist_id: str, live_ids: set[str]):
        """Mark videos no longer in the playlist as orphaned; restore ones that reappeared."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT video_id, status, downloaded_at FROM videos WHERE playlist_id = ?",
                (playlist_id,),
            ).fetchall()
            for row in rows:
                if row["video_id"] not in live_ids and row["status"] != "orphaned":
                    new_status = "orphaned"
                elif row["video_id"] in live_ids and row["status"] == "orphaned":
                    new_status = "downloaded" if row["downloaded_at"] else "pending"
                else:
                    continue
                conn.execute(
                    "UPDATE videos SET status = ? WHERE video_id = ? AND playlist_id = ?",
                    (new_status, row["video_id"], playlist_id),
                )

    def forget_video(self, video_id: str, playlist_id: str):
        with self._conn() as conn:
            conn.execute(
                "DELETE FROM videos WHERE video_id = ? AND playlist_id = ?",
                (video_id, playlist_id),
            )

    def reset_failed(self, playlist_id: str | None = None, video_ids: list[str] | None = None) -> int:
        """Set failed tracks back to pending (optionally one playlist's, or only some videos).

        Returns how many tracks were reset.
        """
        query = "UPDATE videos SET status = 'pending' WHERE status = 'failed'"
        params: list[str] = []
        if playlist_id:
            query += " AND playlist_id = ?"
            params.append(playlist_id)
        if video_ids is not None:
            query += f" AND video_id IN ({','.join('?' * len(video_ids))})"
            params.extend(video_ids)
        with self._conn() as conn:
            return conn.execute(query, params).rowcount

    def get_label(self, playlist_id: str) -> str | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT label FROM playlists WHERE playlist_id = ?", (playlist_id,)
            ).fetchone()
            return row["label"] if row else None

    def set_label(self, playlist_id: str, label: str):
        with self._conn() as conn:
            conn.execute("""
                INSERT INTO playlists (playlist_id, label) VALUES (?, ?)
                ON CONFLICT (playlist_id) DO UPDATE SET label = excluded.label
            """, (playlist_id, label))

    def get_downloaded(self, playlist_id: str) -> list[sqlite3.Row]:
        with self._conn() as conn:
            return conn.execute("""
                SELECT video_id, title FROM videos
                WHERE playlist_id = ? AND status = 'downloaded'
            """, (playlist_id,)).fetchall()

    def get_counts(self) -> list[sqlite3.Row]:
        with self._conn() as conn:
            return conn.execute("""
                SELECT
                    playlist_id,
                    COUNT(*) AS total,
                    SUM(status = 'downloaded') AS downloaded,
                    SUM(status = 'pending') AS pending,
                    SUM(status = 'failed') AS failed,
                    SUM(status = 'orphaned') AS orphaned
                FROM videos
                GROUP BY playlist_id
            """).fetchall()
