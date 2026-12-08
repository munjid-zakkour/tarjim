"""Build the Arabic reference (docs/المرجع-الشامل.md) as a PDF.

    python docs/pdf/build.py                      # -> dist/ترجِم-المرجع-الشامل.pdf
    python docs/pdf/build.py -o ~/Desktop/ref.pdf

Needs Google Chrome or Chromium (it shapes Arabic correctly; set CHROME=/path if it isn't found)
and `pdftotext` from poppler (brew install poppler / apt install poppler-utils).
markdown-it-py already comes with Tarjim (typer -> rich).

Two passes: the first finds the page of every heading (hidden Latin markers read back with
pdftotext), the second writes those page numbers into the table of contents.
"""
from __future__ import annotations

import argparse
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

from markdown_it import MarkdownIt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
SRC = ROOT / "docs" / "المرجع-الشامل.md"
REPO = "https://github.com/munjid-zakkour/tarjim/blob/main/"
MARK = ('<svg width="64" height="64" viewBox="0 0 64 64">'
        '<rect x="18" y="17" width="28" height="6.4" rx="1" fill="#0E1420"/>'
        '<rect x="28.8" y="17" width="6.4" height="22" rx="1" fill="#0E1420"/>'
        '<rect x="23" y="36.4" width="18" height="3.2" rx="1.4" fill="#0E1420"/>'
        '<rect x="20" y="46" width="15" height="3.2" rx="1.6" fill="#0E1420" opacity=".5"/>'
        '<circle cx="40" cy="47.6" r="2.1" fill="#0E1420" opacity=".5"/>'
        '<circle cx="46" cy="47.6" r="2.1" fill="#0E1420" opacity=".5"/></svg>')


def find_chrome() -> str:
    candidates = [os.environ.get("CHROME", ""),
                  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                  "/Applications/Chromium.app/Contents/MacOS/Chromium",
                  *(shutil.which(n) or "" for n in ("google-chrome", "google-chrome-stable",
                                                     "chromium", "chromium-browser", "chrome"))]
    for c in candidates:
        if c and Path(c).is_file():
            return c
    sys.exit("Chrome/Chromium not found: install it or set CHROME=/path/to/chrome")


def to_html_parts(md_text: str) -> tuple[str, str, list[tuple[str, int, str]]]:
    """Markdown -> (intro, body, headings); headings carry ids and page markers."""
    # the markdown's own TOC uses GitHub anchors; the PDF gets its own with page numbers
    md_text = re.sub(r"## المحتويات\n.*?\n---\n", "", md_text, flags=re.S)

    def fix_link(m: re.Match) -> str:
        text, href = m.group(1), m.group(2)
        if href.startswith(("http://", "https://", "#")):
            return m.group(0)
        path = posixpath.normpath(posixpath.join("docs", href))
        return f"[{text}]({REPO}{path})"     # repo files open on GitHub (the repo is public)

    md_text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", fix_link, md_text)
    body = MarkdownIt("commonmark").enable("table").render(md_text)
    body = re.sub(r"<h1>.*?</h1>", "", body, count=1)     # the title becomes the cover
    body = body.replace("<pre>", '<pre dir="ltr">')

    heads: list[tuple[str, int, str]] = []

    def add_id(m: re.Match) -> str:
        level, title = int(m.group(1)), m.group(2)
        hid = f"s{len(heads) + 1}"
        heads.append((hid, level, re.sub(r"<[^>]+>", "", title)))
        # Latin-only and bidi-isolated (Arabic reorders symbols); out of flow, so removing it
        # for the final pass cannot move anything
        return f'<h{level} id="{hid}"><span class="mk">MK{hid}END</span>{title}</h{level}>'

    body = re.sub(r"<h([23])>(.*?)</h\1>", add_id, body)
    intro, sep, rest = body.partition('<h2 id="s1">')
    return intro, sep + rest, heads


def page_html(intro: str, body: str, heads, pages: dict[str, int], markers: bool,
              version: str, css: str) -> str:
    rows = "".join(
        f'<li class="l{level}"><a href="#{hid}"><span class="t">{title}</span>'
        f'<span class="dots"></span><span class="n">{pages.get(hid) or "00"}</span></a></li>'
        for hid, level, title in heads)
    if not markers:
        body = re.sub(r'<span class="mk">MKs\d+END</span>', "", body)
    return f"""<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<title>ترجِم — المرجع الشامل</title><style>{css}</style></head><body>
<section class="cover"><div class="tile">{MARK}</div>
<h1>ترجِم</h1><div class="en">Tarjim — The Complete Reference</div>
<div class="sub">المرجع الشامل: كل أمر، وكل خيار، وكل زر في الواجهة.<br>ماذا يفعل، ومتى تختاره، وبماذا يفيدك.</div>
<div class="meta">Tarjim {version} · {date.today().isoformat()}</div>
<div class="intro">{intro}</div></section>
<section class="toc"><h2 class="toch">المحتويات</h2><ol>{rows}</ol></section>
{body}
</body></html>"""


def render(chrome: str, work: Path, html: str, pdf: Path) -> None:
    src = work / "ref.html"
    src.write_text(html, encoding="utf-8")
    subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    "--generate-pdf-document-outline", f"--user-data-dir={work / 'profile'}",
                    f"--print-to-pdf={pdf}", src.as_uri()], check=True, capture_output=True)


def find_pages(pdf: Path) -> dict[str, int]:
    text = subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True,
                          check=True).stdout
    found: dict[str, int] = {}
    for i, page in enumerate(text.split("\f"), start=1):
        for hid in re.findall(r"MK(s\d+)END", re.sub(r"\s+", "", page)):
            found.setdefault(hid, i)
    return found


def main() -> None:
    ap = argparse.ArgumentParser(description="Build the Arabic reference PDF.")
    ap.add_argument("-o", "--out", default=str(ROOT / "dist" / "ترجِم-المرجع-الشامل.pdf"))
    args = ap.parse_args()
    if not shutil.which("pdftotext"):
        sys.exit("pdftotext not found: brew install poppler / apt install poppler-utils")
    chrome = find_chrome()
    sys.path.insert(0, str(ROOT))
    from tarjim import __version__ as version

    intro, body, heads = to_html_parts(SRC.read_text(encoding="utf-8"))
    css = (HERE / "style.css").read_text(encoding="utf-8")
    out = Path(args.out).expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        probe = work / "pass.pdf"
        render(chrome, work, page_html(intro, body, heads, {}, True, version, css), probe)
        pages = find_pages(probe)
        missing = [h for h, _, _ in heads if h not in pages]
        assert not missing, f"headings not located: {missing}"
        # same layout as the final, now with real numbers: they must not move any heading
        render(chrome, work, page_html(intro, body, heads, pages, True, version, css), probe)
        assert find_pages(probe) == pages, "TOC page numbers shifted the layout"
        assert pages["s1"] == 3, f"TOC no longer fits on one page (section 1 is on page {pages['s1']})"
        render(chrome, work, page_html(intro, body, heads, pages, False, version, css), out)
    print(f"{out}  ({len(heads)} headings)")


if __name__ == "__main__":
    main()
