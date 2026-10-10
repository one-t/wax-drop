import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

PLIST_PATH = Path("~/Library/LaunchAgents/com.autodj.sync.plist").expanduser()
PLIST_LABEL = "com.autodj.sync"
WIN_TASK_NAME = "auto-dj-sync"
WIN_WRAPPER = Path("~/.config/auto-dj/sync.cmd").expanduser()
LOG_PATH = Path("~/.config/auto-dj/sync.log").expanduser()


def _plist_content(auto_dj_path: str, hour: int, log_path: str, path_env: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>{PLIST_LABEL}</string>
    <key>ProgramArguments</key>
    <array>
        <string>{escape(auto_dj_path)}</string>
        <string>sync</string>
    </array>
    <key>EnvironmentVariables</key>
    <dict>
        <key>PATH</key>
        <string>{escape(path_env)}</string>
    </dict>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>{hour}</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>
    <key>StandardOutPath</key>
    <string>{escape(log_path)}</string>
    <key>StandardErrorPath</key>
    <string>{escape(log_path)}</string>
</dict>
</plist>
"""


def _wrapper_content(auto_dj_path: str, log_path: str) -> str:
    return (
        "@echo off\r\n"
        "set PYTHONUTF8=1\r\n"
        f'"{auto_dj_path}" sync >> "{log_path}" 2>&1\r\n'
    )


def install_schedule(hour: int = 3):
    auto_dj_path = shutil.which("auto-dj")
    if not auto_dj_path:
        raise RuntimeError("auto-dj not found on PATH. Install it with 'pip install -e .' first.")

    if sys.platform == "win32":
        WIN_WRAPPER.parent.mkdir(parents=True, exist_ok=True)
        WIN_WRAPPER.write_text(_wrapper_content(auto_dj_path, str(LOG_PATH)))
        _run([
            "schtasks", "/Create", "/F", "/SC", "DAILY", "/ST", f"{hour:02d}:00",
            "/TN", WIN_TASK_NAME, "/TR", f'"{WIN_WRAPPER}"',
        ])
        return

    PLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
    PLIST_PATH.write_text(
        _plist_content(auto_dj_path, hour, str(LOG_PATH), os.environ.get("PATH", ""))
    )
    _run(["launchctl", "load", str(PLIST_PATH)])


def uninstall_schedule():
    if sys.platform == "win32":
        _run(["schtasks", "/Delete", "/F", "/TN", WIN_TASK_NAME])
        WIN_WRAPPER.unlink(missing_ok=True)
        return

    if not PLIST_PATH.exists():
        raise FileNotFoundError(f"No schedule installed (plist not found at {PLIST_PATH})")
    _run(["launchctl", "unload", str(PLIST_PATH)])
    PLIST_PATH.unlink()


def schedule_status() -> tuple[bool, str] | None:
    """Return (active, "HH:00") for the installed schedule, or None if none is installed."""
    if sys.platform == "win32":
        result = subprocess.run(
            ["schtasks", "/Query", "/TN", WIN_TASK_NAME, "/XML"],
            capture_output=True, text=True,
        )
        if result.returncode != 0:
            return None
        match = re.search(r"<StartBoundary>[^T<]*T(\d\d):", result.stdout)
        return True, f"{match.group(1)}:00" if match else "?"

    if not PLIST_PATH.exists():
        return None
    loaded = subprocess.run(
        ["launchctl", "list", PLIST_LABEL], capture_output=True, text=True,
    ).returncode == 0
    match = re.search(r"<key>Hour</key>\s*<integer>(\d+)</integer>", PLIST_PATH.read_text())
    return loaded, f"{int(match.group(1)):02d}:00" if match else "?"


def _run(args: list[str]):
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"{' '.join(args[:2])} failed: {result.stderr.strip()}")
