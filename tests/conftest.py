"""Keep every test away from the real settings folder.

auto_dj resolves its settings folder at import time, so AUTO_DJ_HOME must be set before
any test module imports it.
"""
import os
import tempfile

os.environ["AUTO_DJ_HOME"] = tempfile.mkdtemp(prefix="auto-dj-test-home-")
os.environ.pop("AUTO_DJ_TOOLS_DIR", None)


# Imported after AUTO_DJ_HOME is set (see above).
from unittest.mock import patch  # noqa: E402

import pytest  # noqa: E402

from auto_dj import cli  # noqa: E402
from auto_dj.config import Config, PlaylistEntry  # noqa: E402
from auto_dj.db import StateDB  # noqa: E402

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
