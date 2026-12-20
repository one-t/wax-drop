"""The "How to open" guide (task 8.4): its pictures, its PDF and the release notes built from it.

    python packaging/guide.py pictures            # re-render app/docs/how-to-open/*.png
    python packaging/guide.py pdf <out.pdf>       # the guide as a PDF, attached to each release
    python packaging/guide.py notes <version> <owner/repo> <out.md>

The steps are written once, in app/docs/how-to-open.md. The release notes copy each platform's
numbered steps next to that platform's installer link; the PDF is the whole page with its pictures.
Pictures and the PDF are drawn by headless Chrome (CHROME, else google-chrome/chromium on PATH).
"""
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUIDE = ROOT / "app" / "docs" / "how-to-open.md"
PICTURES = GUIDE.parent / "how-to-open"
PDF_NAME = "How-to-open-Wax-Drop.pdf"
# Picture name -> window size used to render it from illustrations.html.
PICTURE_SIZES = {
    "mac-not-opened": (520, 420),
    "mac-open-anyway": (760, 340),
    "win-more-info": (680, 470),
    "win-run-anyway": (680, 470),
}
STEP = re.compile(r"^(\d+)\. (.*)$")
IMAGE = re.compile(r"^\s*!\[([^\]]*)\]\(([^)]+)\)\s*$")


def _inline(text):
    text = html.escape(text, quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
    return re.sub(r"(?<![\"'>])(https://[^\s<]+)", r'<a href="\1">\1</a>', text)


def to_html(md):
    """The guide's Markdown subset (headings, paragraphs, numbered steps with pictures) as HTML."""
    out, para, in_list = [], [], False

    def flush():
        if para:
            out.append("<p>" + _inline(" ".join(para)) + "</p>")
            para.clear()

    for line in md.splitlines():
        image, step = IMAGE.match(line), STEP.match(line)
        if image and in_list:
            alt, src = image.groups()
            out[-1] = out[-1].removesuffix("</li>") + f'<br><img src="{src}" alt="{html.escape(alt)}"></li>'
            continue
        if step:
            flush()
            if not in_list:
                out.append("<ol>")
                in_list = True
            out.append("<li>" + _inline(step.group(2)) + "</li>")
            continue
        if in_list and line.strip() == "":
            out.append("</ol>")
            in_list = False
            continue
        if line.startswith("#"):
            flush()
            level = len(line) - len(line.lstrip("#"))
            out.append(f"<h{level}>{_inline(line[level:].strip())}</h{level}>")
        elif line.strip():
            para.append(line.strip())
        else:
            flush()
    flush()
    if in_list:
        out.append("</ol>")
    return "\n".join(out)


def steps(md, heading):
    """The numbered steps under the `## <heading>...` section, without their pictures."""
    found, section = [], False
    for line in md.splitlines():
        if line.startswith("## "):
            section = line[3:].startswith(heading)
        elif section and (step := STEP.match(line)):
            found.append(step.group(2))
    if not found:
        raise SystemExit(f"no numbered steps under a '## {heading}' heading in {GUIDE.name}")
    return found


def notes(md, version, repo):
    """Release notes: each platform's installer links next to its steps for opening it."""
    dl = f"https://github.com/{repo}/releases/download/v{version}"
    guide = f"https://github.com/{repo}/blob/v{version}/app/docs/how-to-open.md"
    lines = [
        "## Download",
        "",
        "Wax Drop isn't signed by Apple or Microsoft yet, so your computer warns you the first time "
        "you open it. Here's what to click.",
        "",
        "### Mac",
        "",
        f"- [Mac with Apple silicon (M1 or newer)]({dl}/Wax.Drop_{version}_aarch64.dmg)",
        f"- [Mac with an Intel processor]({dl}/Wax.Drop_{version}_x64.dmg)",
        "",
        *[f"{n}. {s}" for n, s in enumerate(steps(md, "Mac"), 1)],
        "",
        "### Windows",
        "",
        f"- [Windows 10 or 11 installer]({dl}/Wax.Drop_{version}_x64-setup.exe)",
        "",
        *[f"{n}. {s}" for n, s in enumerate(steps(md, "Windows"), 1)],
        "",
        f"Pictures of each step and what to do if you're stuck: [How to open Wax Drop]({guide}) "
        f"(also attached below as `{PDF_NAME}`).",
    ]
    return "\n".join(lines) + "\n"


def _chrome():
    for name in (os.environ.get("CHROME"), "google-chrome", "chromium", "chromium-browser"):
        if name and shutil.which(name):
            return shutil.which(name)
    raise SystemExit("headless Chrome not found: set CHROME or install google-chrome/chromium")


def _run_chrome(*args):
    with tempfile.TemporaryDirectory() as profile:
        cmd = [_chrome(), "--headless=new", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
               f"--user-data-dir={profile}", "--allow-file-access-from-files", *args]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)


def pictures():
    page = (PICTURES / "illustrations.html").as_uri()
    for name, (w, h) in PICTURE_SIZES.items():
        out = PICTURES / f"{name}.png"
        _run_chrome(f"--window-size={w},{h}", f"--screenshot={out}", f"{page}#{name}")
        print(f"wrote {out.relative_to(ROOT)}")


PRINT_CSS = """
body { font: 12pt/1.5 -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; color: #1d2125; max-width: 44em; margin: 0 auto; }
h1 { color: #8e1b24; } h2 { margin-top: 1.6em; border-bottom: 1px solid #ccc; page-break-after: avoid; }
li { margin: .5em 0; page-break-inside: avoid; } img { max-width: 80%; margin: .6em 0; border: 1px solid #ccc; }
code { font-size: 10.5pt; } a { color: #8e1b24; }
"""


def pdf(out):
    body = to_html(GUIDE.read_text(encoding="utf-8"))
    base = GUIDE.parent.as_uri() + "/"
    doc = (f'<!doctype html><html><head><meta charset="utf-8"><base href="{base}">'
           f"<title>How to open Wax Drop</title><style>{PRINT_CSS}</style></head><body>{body}</body></html>")
    out = Path(out).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "how-to-open.html"
        page.write_text(doc, encoding="utf-8")
        _run_chrome("--no-pdf-header-footer", f"--print-to-pdf={out}", page.as_uri())
    if not out.is_file() or out.read_bytes()[:5] != b"%PDF-":
        raise SystemExit(f"Chrome did not write a PDF to {out}")
    print(f"wrote {out} ({out.stat().st_size} bytes)")


def main(argv):
    if argv[:1] == ["pictures"] and len(argv) == 1:
        pictures()
    elif argv[:1] == ["pdf"] and len(argv) == 2:
        pdf(argv[1])
    elif argv[:1] == ["notes"] and len(argv) == 4:
        text = notes(GUIDE.read_text(encoding="utf-8"), argv[1], argv[2])
        Path(argv[3]).write_text(text, encoding="utf-8")
        print(text, end="")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
