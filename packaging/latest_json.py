"""Builds `latest.json` for the Tauri updater from a staged release folder (task 8.2).

    python packaging/latest_json.py <folder> <version> <owner/repo> [--notes TEXT]

The release workflow stages each platform's update bundle and its `.sig` under the names below,
then runs this to write `<folder>/latest.json`. The app reads it from
https://github.com/<repo>/releases/latest/download/latest.json (tauri.conf.json). Fails if a
platform's bundle or signature is missing, because the updater rejects the whole file then.
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

# Updater platform key -> staged file name (spaces become dots, as GitHub does for asset names).
PLATFORMS = {
    "darwin-aarch64": "Wax.Drop_{v}_aarch64.app.tar.gz",
    "darwin-x86_64": "Wax.Drop_{v}_x64.app.tar.gz",
    "windows-x86_64": "Wax.Drop_{v}_x64-setup.exe",
}
SEMVER = re.compile(r"^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?$")


def build(folder, version, repo, notes, pub_date):
    if not SEMVER.match(version):
        raise SystemExit(f"version {version!r} is not SemVer (like 0.2.0 or 0.2.0-rc1)")
    folder = Path(folder)
    platforms, missing = {}, []
    for platform, pattern in PLATFORMS.items():
        name = pattern.format(v=version)
        sig = folder / f"{name}.sig"
        if not (folder / name).is_file():
            missing.append(f"{platform}: {name}")
        elif not sig.is_file():
            missing.append(f"{platform}: {sig.name}")
        else:
            platforms[platform] = {
                "signature": sig.read_text().strip(),
                "url": f"https://github.com/{repo}/releases/download/v{version}/{name}",
            }
    if missing:
        raise SystemExit("missing in " + str(folder) + ": " + ", ".join(missing))
    return {"version": version, "notes": notes, "pub_date": pub_date, "platforms": platforms}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("folder")
    p.add_argument("version")
    p.add_argument("repo")
    p.add_argument("--notes", default="")
    a = p.parse_args(argv)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    doc = build(a.folder, a.version, a.repo, a.notes, now)
    out = Path(a.folder) / "latest.json"
    out.write_text(json.dumps(doc, indent=2) + "\n")
    print(f"wrote {out}: {', '.join(doc['platforms'])}")


if __name__ == "__main__":
    main(sys.argv[1:])
