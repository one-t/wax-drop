"""The "How to open" guide (task 8.4): pictures exist, release notes put each installer next to its steps."""
import importlib.util
import re
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "guide", Path(__file__).resolve().parent.parent / "packaging" / "guide.py"
)
guide = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(guide)

MD = guide.GUIDE.read_text(encoding="utf-8")
V = "0.2.0-rc1"


def test_every_picture_the_guide_shows_exists_and_has_a_source():
    shown = re.findall(r"!\[[^\]]+\]\(([^)]+)\)", MD)
    assert len(shown) == len(guide.PICTURE_SIZES)
    illustrations = (guide.PICTURES / "illustrations.html").read_text(encoding="utf-8")
    for src in shown:
        path = guide.GUIDE.parent / src
        assert path.is_file(), src
        assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n", src
        assert f'id="{path.stem}"' in illustrations, path.stem


def test_both_platforms_have_steps_that_get_past_the_warning():
    mac, win = guide.steps(MD, "Mac"), guide.steps(MD, "Windows")
    assert any("Open Anyway" in s for s in mac)
    assert any("Privacy & Security" in s for s in mac)
    assert any("More info" in s for s in win)
    assert any("Run anyway" in s for s in win)


def test_release_notes_link_each_installer_next_to_its_steps():
    notes = guide.notes(MD, V, "one-t/wax-drop")
    dl = f"https://github.com/one-t/wax-drop/releases/download/v{V}"
    mac, win = notes.split("### Windows")
    assert f"{dl}/Wax.Drop_{V}_aarch64.dmg" in mac
    assert f"{dl}/Wax.Drop_{V}_x64.dmg" in mac
    assert "Open Anyway" in mac and "Run anyway" not in mac
    assert f"{dl}/Wax.Drop_{V}_x64-setup.exe" in win
    assert "Run anyway" in win and "Open Anyway" not in win
    assert f"https://github.com/one-t/wax-drop/blob/v{V}/app/docs/how-to-open.md" in notes
    assert guide.PDF_NAME in notes
    assert "![" not in notes  # pictures stay in the guide, not the notes


def test_a_guide_without_a_platform_section_fails():
    with pytest.raises(SystemExit, match="Windows"):
        guide.notes("# Guide\n\n## Mac\n\n1. Open it.\n", V, "one-t/wax-drop")


def test_html_keeps_pictures_inside_their_step():
    out = guide.to_html("## Mac\n\n1. Click **Done**.\n   ![Done circled](a.png)\n2. Next.\n\nAfter.\n")
    assert '<h2>Mac</h2>' in out
    assert '<li>Click <b>Done</b>.<br><img src="a.png" alt="Done circled"></li>' in out
    assert out.count("<ol>") == 1 and "<li>Next.</li>" in out
    assert "<p>After.</p>" in out
