import tempfile
from pathlib import Path
from unittest.mock import patch

import pytest

from auto_dj.config import load_config, sanitize_label


def _write(path: Path, content: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)


def test_missing_config_raises_file_not_found():
    with tempfile.TemporaryDirectory() as tmpdir:
        missing = Path(tmpdir) / "nonexistent" / "config.toml"
        with patch("auto_dj.config.CONFIG_PATH", missing):
            with pytest.raises(FileNotFoundError):
                load_config()


def test_valid_config_loads():
    with tempfile.TemporaryDirectory() as tmpdir:
        config_path = Path(tmpdir) / "config.toml"
        _write(config_path, """
[[playlist]]
url = "https://www.youtube.com/playlist?list=test"
label = "Test"
""")
        with patch("auto_dj.config.CONFIG_PATH", config_path):
            config = load_config()
    assert len(config.playlists) == 1
    assert config.playlists[0].label == "Test"
    assert config.playlists[0].url == "https://www.youtube.com/playlist?list=test"


def test_missing_url_raises_value_error():
    with tempfile.TemporaryDirectory() as tmpdir:
        config_path = Path(tmpdir) / "config.toml"
        _write(config_path, """
[[playlist]]
label = "No URL"
""")
        with patch("auto_dj.config.CONFIG_PATH", config_path):
            with pytest.raises(ValueError, match="url"):
                load_config()


def test_no_playlists_raises_value_error():
    with tempfile.TemporaryDirectory() as tmpdir:
        config_path = Path(tmpdir) / "config.toml"
        _write(config_path, 'output_dir = "~/Music"')
        with patch("auto_dj.config.CONFIG_PATH", config_path):
            with pytest.raises(ValueError, match="No playlists"):
                load_config()


def test_invalid_toml_raises():
    with tempfile.TemporaryDirectory() as tmpdir:
        config_path = Path(tmpdir) / "config.toml"
        _write(config_path, "this is not = valid [ toml !")
        with patch("auto_dj.config.CONFIG_PATH", config_path):
            with pytest.raises(Exception):
                load_config()


def test_custom_output_dir():
    with tempfile.TemporaryDirectory() as tmpdir:
        config_path = Path(tmpdir) / "config.toml"
        _write(config_path, f"""
output_dir = "{tmpdir}"

[[playlist]]
url = "https://www.youtube.com/playlist?list=test"
label = "Test"
""")
        with patch("auto_dj.config.CONFIG_PATH", config_path):
            config = load_config()
    assert config.output_dir == Path(tmpdir)


def test_default_delay_is_two_seconds():
    with tempfile.TemporaryDirectory() as tmpdir:
        config_path = Path(tmpdir) / "config.toml"
        _write(config_path, """
[[playlist]]
url = "https://www.youtube.com/playlist?list=test"
label = "Test"
""")
        with patch("auto_dj.config.CONFIG_PATH", config_path):
            config = load_config()
    assert config.download_delay_seconds == 2.0


def test_multiple_playlists():
    with tempfile.TemporaryDirectory() as tmpdir:
        config_path = Path(tmpdir) / "config.toml"
        _write(config_path, """
[[playlist]]
url = "https://www.youtube.com/playlist?list=aaa"
label = "House"

[[playlist]]
url = "https://www.youtube.com/playlist?list=bbb"
label = "Techno"
""")
        with patch("auto_dj.config.CONFIG_PATH", config_path):
            config = load_config()
    assert len(config.playlists) == 2
    assert config.playlists[1].label == "Techno"


def test_max_tracks_parsed():
    with tempfile.TemporaryDirectory() as tmpdir:
        config_path = Path(tmpdir) / "config.toml"
        _write(config_path, """
[[playlist]]
url = "https://www.youtube.com/playlist?list=test"
label = "Test"
max_tracks = 5
""")
        with patch("auto_dj.config.CONFIG_PATH", config_path):
            config = load_config()
    assert config.playlists[0].max_tracks == 5


def test_max_tracks_default_zero():
    with tempfile.TemporaryDirectory() as tmpdir:
        config_path = Path(tmpdir) / "config.toml"
        _write(config_path, """
[[playlist]]
url = "https://www.youtube.com/playlist?list=test"
label = "Test"
""")
        with patch("auto_dj.config.CONFIG_PATH", config_path):
            config = load_config()
    assert config.playlists[0].max_tracks == 0


def test_sanitize_label_replaces_slashes():
    assert sanitize_label("House/Techno") == "House-Techno"


def test_sanitize_label_prevents_traversal():
    result = sanitize_label("../../etc")
    assert ".." not in result


def test_sanitize_label_backslash():
    assert sanitize_label("A\\B") == "A-B"


def test_sanitize_label_windows_invalid_chars():
    assert sanitize_label('Mix: 2024?') == "Mix- 2024-"
    assert sanitize_label('a*b"c<d>e|f') == "a-b-c-d-e-f"
