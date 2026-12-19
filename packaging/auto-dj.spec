# PyInstaller one-folder build of the engine (design.md, decision 2).
# Build from the repo root:  uv run --extra build pyinstaller packaging/auto-dj.spec --noconfirm
# Output: dist/auto-dj/auto-dj (auto-dj.exe on Windows) plus its _internal/ folder.
# yt-dlp, ffmpeg and deno are external tools found at run time, so they are not bundled.

import os

a = Analysis(
    [os.path.join(SPECPATH, "entry.py")],
    pathex=[os.path.dirname(SPECPATH)],  # repo root, so `auto_dj` is found from any cwd
    excludes=["yt_dlp", "tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="auto-dj",
    console=True,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="auto-dj", upx=False)
