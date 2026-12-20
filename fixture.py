"""Fixture library for the 6.10 screenshots: 44 playlists, one with 3,412 tracks.

Run with AUTO_DJ_HOME pointing at an empty scratch folder; writes config.toml and state.db there.
"""
import os
import random
from pathlib import Path

from auto_dj.db import StateDB

home = Path(os.environ["AUTO_DJ_HOME"])
names = [
    "The Dancy Playlist", "Workout 2", "Makeout monster", "Workout", "Post-Club", "Leftfield Techno",
    "Halftime DnB", "Halftime DnB 2", "Monstercat DnB Halftime", "UKF Heavy Dubstep", "Techno 2026",
    "Future Trap and Bass", "indie essentials", "Indie Rock Essentials", "Psy Dub", "Electro Soul",
    "Kawaii", "Chicago Juke", "Glitch Hop", "Really Stupid Drops", "Indie Mixes",
    "Melodic House and Techno", "Bass House 2026", "Mat Burning Man EDM", "DSK Choonez and Bangerz",
    "Tech House", "Psy Tech", "Tetris Effect", "Bass House", "G-House", "Deep Sea Morning",
    "Deep Sea Boogie", "Deep Sea Midday", "Liquid DnB Sunday Session Extended Edition (all years)",
    "Breaks", "Lo-fi Beats", "Garage Classics", "Afro House", "Minimal", "Disco Edits",
    "Everything I ever liked (archive)", "Jungle", "New this week", "Ambient Mornings",
]
sizes = {"Everything I ever liked (archive)": 3412, "UKF Heavy Dubstep": 857, "Glitch Hop": 526}
rng = random.Random(610)
lines = ['output_dir = "' + str(home / "Music").replace("\\", "/") + '"', ""]
db = StateDB(home / "state.db") if "path" in StateDB.__init__.__code__.co_varnames else StateDB()
rows = []
for i, name in enumerate(names):
    url = f"https://www.youtube.com/playlist?list=PLFIX{i:03d}"
    lines += ["[[playlist]]", f'url = "{url}"', f'label = "{name}"', ""]
    if name == "New this week":
        continue  # never synced
    total = sizes.get(name, rng.randint(8, 400))
    failed = 0 if i % 3 == 0 else rng.choice([0, 1, 1, 2, 3, 6, 27])
    orphaned = 7 if name == "Techno 2026" else (2 if i % 11 == 5 else 0)
    pending = 40 if name == "Ambient Mornings" else 0
    for n in range(total):
        status = "downloaded"
        if n < failed:
            status = "failed"
        elif n < failed + orphaned:
            status = "orphaned"
        elif n < failed + orphaned + pending:
            status = "pending"
        rows.append((f"v{i:03d}{n:05d}"[:11], url, f"{name} track {n + 1}", f"Artist {n % 17}", status,
                     "2026-12-19T03:00:00" if status in ("downloaded", "orphaned") else None,
                     "Video unavailable" if status == "failed" else None))
(home / "config.toml").write_text("\n".join(lines))
with db._conn() as conn:
    conn.executemany(
        "INSERT INTO videos (video_id, playlist_id, title, channel, status, downloaded_at, last_error)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)", rows)
    conn.executemany("INSERT INTO playlists (playlist_id, label) VALUES (?, ?)",
                     [(f"https://www.youtube.com/playlist?list=PLFIX{i:03d}", n) for i, n in enumerate(names)
                      if n != "New this week"])
print(len(names), "playlists,", len(rows), "tracks")
