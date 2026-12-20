"""latest.json for the in-app updater (task 8.2): built from the files the release workflow staged."""
import importlib.util
import json
from pathlib import Path

import pytest

_spec = importlib.util.spec_from_file_location(
    "latest_json", Path(__file__).resolve().parent.parent / "packaging" / "latest_json.py"
)
latest_json = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(latest_json)

V = "0.2.0-rc1"
UPDATE_FILES = {
    "darwin-aarch64": f"Wax.Drop_{V}_aarch64.app.tar.gz",
    "darwin-x86_64": f"Wax.Drop_{V}_x64.app.tar.gz",
    "windows-x86_64": f"Wax.Drop_{V}_x64-setup.exe",
}


def _stage(folder, skip_sig=None):
    for platform, name in UPDATE_FILES.items():
        (folder / name).write_bytes(b"bundle")
        if platform != skip_sig:
            (folder / f"{name}.sig").write_text(f"sig-of-{platform}\n")
    (folder / f"Wax.Drop_{V}_aarch64.dmg").write_bytes(b"dmg")


def test_lists_every_platform_with_its_signature_and_release_url(tmp_path):
    _stage(tmp_path)
    doc = latest_json.build(tmp_path, V, "one-t/wax-drop", "Notes", "2026-12-20T03:00:00Z")
    assert doc["version"] == V
    assert doc["notes"] == "Notes"
    assert doc["pub_date"] == "2026-12-20T03:00:00Z"
    assert set(doc["platforms"]) == set(UPDATE_FILES)
    for platform, name in UPDATE_FILES.items():
        entry = doc["platforms"][platform]
        assert entry["signature"] == f"sig-of-{platform}"
        assert entry["url"] == f"https://github.com/one-t/wax-drop/releases/download/v{V}/{name}"


def test_main_writes_latest_json_into_the_folder(tmp_path):
    _stage(tmp_path)
    latest_json.main([str(tmp_path), V, "one-t/wax-drop", "--notes", "Hi"])
    doc = json.loads((tmp_path / "latest.json").read_text())
    assert doc["version"] == V and doc["notes"] == "Hi"
    assert doc["pub_date"].endswith("Z")


def test_a_missing_signature_fails_and_names_the_file(tmp_path):
    _stage(tmp_path, skip_sig="windows-x86_64")
    with pytest.raises(SystemExit, match=r"x64-setup\.exe\.sig"):
        latest_json.build(tmp_path, V, "one-t/wax-drop", "", "2026-12-20T03:00:00Z")


def test_a_missing_platform_fails(tmp_path):
    _stage(tmp_path)
    (tmp_path / UPDATE_FILES["darwin-x86_64"]).unlink()
    with pytest.raises(SystemExit, match="darwin-x86_64"):
        latest_json.build(tmp_path, V, "one-t/wax-drop", "", "2026-12-20T03:00:00Z")


@pytest.mark.parametrize("bad", ["v0.2.0", "0.2", "0.2.0 rc1", ""])
def test_a_version_that_is_not_semver_fails(tmp_path, bad):
    _stage(tmp_path)
    with pytest.raises(SystemExit, match="SemVer"):
        latest_json.build(tmp_path, bad, "one-t/wax-drop", "", "2026-12-20T03:00:00Z")
