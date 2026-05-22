import shutil
import subprocess
from pathlib import Path
from xml.sax.saxutils import escape

PLIST_PATH = Path("~/Library/LaunchAgents/com.autodj.sync.plist").expanduser()
PLIST_LABEL = "com.autodj.sync"


def _plist_content(auto_dj_path: str, hour: int, log_path: str) -> str:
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


def install_schedule(hour: int = 3):
    auto_dj_path = shutil.which("auto-dj")
    if not auto_dj_path:
        raise RuntimeError("auto-dj not found on PATH. Install it with 'pip install -e .' first.")

    log_path = str(Path("~/.config/auto-dj/sync.log").expanduser())
    PLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
    PLIST_PATH.write_text(_plist_content(auto_dj_path, hour, log_path))

    result = subprocess.run(
        ["launchctl", "load", str(PLIST_PATH)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"launchctl load failed: {result.stderr.strip()}")


def uninstall_schedule():
    if not PLIST_PATH.exists():
        raise FileNotFoundError(f"No schedule installed (plist not found at {PLIST_PATH})")

    result = subprocess.run(
        ["launchctl", "unload", str(PLIST_PATH)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"launchctl unload failed: {result.stderr.strip()}")
    PLIST_PATH.unlink()
