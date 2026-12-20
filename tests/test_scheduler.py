"""Scheduler tests with launchctl/schtasks mocked; Windows paths simulated via sys.platform."""
import json
from unittest.mock import MagicMock, patch

import pytest

from auto_dj import cli, scheduler
from tests.test_cli import run


def _ok(stdout=""):
    return MagicMock(returncode=0, stdout=stdout, stderr="")


@pytest.fixture
def paths(tmp_path):
    with patch.object(scheduler, "PLIST_PATH", tmp_path / "com.autodj.sync.plist"), \
         patch.object(scheduler, "WIN_WRAPPER", tmp_path / "sync.cmd"), \
         patch.object(scheduler, "LOG_PATH", tmp_path / "sync.log"):
        yield tmp_path


def test_launchd_plist_includes_install_path(paths):
    with patch("sys.platform", "darwin"), \
         patch("shutil.which", return_value="/opt/homebrew/bin/auto-dj"), \
         patch.dict("os.environ", {"PATH": "/opt/homebrew/bin:/usr/bin"}), \
         patch("subprocess.run", return_value=_ok()):
        scheduler.install_schedule(3)
    plist = scheduler.PLIST_PATH.read_text()
    assert "<key>EnvironmentVariables</key>" in plist
    assert "<string>/opt/homebrew/bin:/usr/bin</string>" in plist


def test_launchd_status(paths):
    with patch("sys.platform", "darwin"), \
         patch("shutil.which", return_value="/x/auto-dj"), \
         patch("subprocess.run", return_value=_ok()):
        scheduler.install_schedule(5)
        assert scheduler.schedule_status() == (True, "05:00")


def test_status_not_installed(paths):
    with patch("sys.platform", "darwin"):
        assert scheduler.schedule_status() is None


def test_windows_install_writes_wrapper_and_task(paths):
    exe = r"C:\Python\Scripts\auto-dj.exe"
    with patch("sys.platform", "win32"), \
         patch("shutil.which", return_value=exe), \
         patch("subprocess.run", return_value=_ok()) as run:
        scheduler.install_schedule(6)
    wrapper = scheduler.WIN_WRAPPER.read_text()
    assert f'"{exe}" sync >> "{scheduler.LOG_PATH}" 2>&1' in wrapper
    assert "PYTHONUTF8=1" in wrapper
    args = run.call_args.args[0]
    assert args[:2] == ["schtasks", "/Create"]
    for flag, value in [("/SC", "DAILY"), ("/ST", "06:00"), ("/TN", "auto-dj-sync")]:
        assert args[args.index(flag) + 1] == value
    assert args[args.index("/TR") + 1] == f'"{scheduler.WIN_WRAPPER}"'


def test_windows_uninstall(paths):
    scheduler.WIN_WRAPPER.write_text("x")
    with patch("sys.platform", "win32"), patch("subprocess.run", return_value=_ok()) as run:
        scheduler.uninstall_schedule()
    assert run.call_args.args[0][:2] == ["schtasks", "/Delete"]
    assert not scheduler.WIN_WRAPPER.exists()


def test_windows_status(paths):
    xml = "<Task><Triggers><CalendarTrigger><StartBoundary>2026-10-10T06:00:00</StartBoundary>"
    with patch("sys.platform", "win32"), patch("subprocess.run", return_value=_ok(xml)):
        assert scheduler.schedule_status() == (True, "06:00")


def test_windows_status_not_installed(paths):
    with patch("sys.platform", "win32"), \
         patch("subprocess.run", return_value=MagicMock(returncode=1, stdout="", stderr="")):
        assert scheduler.schedule_status() is None


# ------------------------------------------------------------------ schedule status --json (task 6.1)


def _status_json(status):
    with patch.object(cli, "schedule_status", return_value=status):
        result = run("schedule", "status", "--json")
    assert result.exit_code == 0, result.output
    return json.loads(result.stdout)


def test_status_json_not_installed():
    assert _status_json(None) == {"installed": False, "active": False, "hour": None}


def test_status_json_active_with_hour():
    assert _status_json((True, "05:00")) == {"installed": True, "active": True, "hour": 5}


def test_status_json_installed_not_loaded_unknown_hour():
    assert _status_json((False, "?")) == {"installed": True, "active": False, "hour": None}
