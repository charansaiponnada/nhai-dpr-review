"""Build docs/documentation.pdf from docs/documentation.md.

Converts the Markdown to HTML (Times New Roman, A4) and prints it with a local Chromium browser
(Microsoft Edge or Chrome) in headless mode. Needs the `markdown` package (dev extra).

    python scripts/build_docs_pdf.py [--browser PATH]
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
SRC = DOCS / "documentation.md"
OUT = DOCS / "documentation.pdf"

BROWSERS = [
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "msedge",
    "google-chrome",
    "chromium",
    "chromium-browser",
]

CSS = """
@page { size: A4; margin: 22mm 20mm 22mm 20mm; }
html { font-family: "Times New Roman", Times, serif; font-size: 11.5pt; line-height: 1.45;
       color: #111; }
body { margin: 0; }
h1, h2, h3 { font-family: "Times New Roman", Times, serif; color: #111; page-break-after: avoid; }
h1 { font-size: 17pt; margin: 22pt 0 8pt; padding-bottom: 4pt; border-bottom: 0.6pt solid #999; }
h2 { font-size: 13.5pt; margin: 16pt 0 6pt; }
p, li { text-align: justify; hyphens: auto; }
p { margin: 0 0 7pt; }
ul, ol { margin: 0 0 8pt; padding-left: 20pt; }
li { margin-bottom: 3pt; }
code { font-family: "Courier New", Courier, monospace; font-size: 9.5pt; }
pre { font-family: "Courier New", Courier, monospace; font-size: 9pt; line-height: 1.3;
      background: #f5f5f5; border: 0.5pt solid #ccc; padding: 7pt 9pt; white-space: pre-wrap;
      page-break-inside: avoid; }
table { border-collapse: collapse; width: 100%; margin: 4pt 0 10pt; font-size: 10pt;
        page-break-inside: auto; }
tr { page-break-inside: avoid; }
th, td { border: 0.5pt solid #999; padding: 3pt 5pt; vertical-align: top; text-align: left; }
th { background: #eee; }
td code, th code { font-size: 8.5pt; }
img { display: block; max-width: 100%; margin: 6pt auto 2pt; border: 0.5pt solid #bbb; }
p.caption { text-align: center; font-style: italic; font-size: 10pt; margin-bottom: 10pt; }
.cover { height: 240mm; display: flex; flex-direction: column; justify-content: center;
         align-items: center; text-align: center; page-break-after: always; }
.cover img { width: 34mm; border: 0; margin-bottom: 14mm; }
.cover h1 { font-size: 28pt; border: 0; margin: 0 0 6pt; }
.cover .sub { font-size: 15pt; margin-bottom: 18mm; }
.cover .meta { font-size: 11pt; color: #444; }
.toc { page-break-after: always; }
.toc h1 { border: 0; }
.toc ul { list-style: none; padding-left: 0; }
.toc ul ul { padding-left: 16pt; }
.toc a { color: #111; text-decoration: none; }
a { color: #1a3d8f; text-decoration: none; }
"""


def front_matter(text: str) -> tuple[dict[str, str], str]:
    """Split a leading `---` block of `key: value` lines from the body."""
    meta: dict[str, str] = {}
    if text.startswith("---"):
        head, _, text = text[3:].partition("\n---")
        for line in head.strip().splitlines():
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
    return meta, text


def find_browser(given: str | None) -> str:
    for cand in [given] if given else BROWSERS:
        path = cand if Path(cand).exists() else shutil.which(cand)
        if path:
            return str(path)
    raise SystemExit("No Chromium browser found; pass --browser PATH")


def build_html(md_text: str) -> str:
    meta, body = front_matter(md_text)
    conv = markdown.Markdown(extensions=["tables", "fenced_code", "toc"], output_format="html5")
    html = conv.convert(body)
    # An image alone in a paragraph becomes a figure with its alt text as the caption.
    html = re.sub(
        r'<p>(<img alt="([^"]*)"[^>]*>)</p>', r'<div>\1</div><p class="caption">\2</p>', html
    )
    cover = f"""<section class="cover">
      <img src="images/icon.svg" alt="">
      <h1>{meta.get("title", "")}</h1>
      <div class="sub">{meta.get("subtitle", "")}</div>
      <div class="meta">github.com/charansaiponnada/nhai-dpr-review</div>
    </section>"""
    toc = f'<section class="toc"><h1>Contents</h1>{conv.toc}</section>'
    return (
        f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        f"<title>{meta.get('title', '')}</title><style>{CSS}</style></head>"
        f"<body>{cover}{toc}{html}</body></html>"
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--browser", help="path to msedge, chrome or chromium")
    args = ap.parse_args()
    browser = find_browser(args.browser)
    html = build_html(SRC.read_text(encoding="utf-8"))
    # Written next to the Markdown so relative image paths resolve.
    with tempfile.NamedTemporaryFile(
        "w", suffix=".html", dir=DOCS, delete=False, encoding="utf-8"
    ) as fh:
        fh.write(html)
        page = Path(fh.name)
    try:
        with tempfile.TemporaryDirectory() as profile:
            subprocess.run(
                [
                    browser,
                    "--headless=new",
                    "--disable-gpu",
                    f"--user-data-dir={profile}",
                    "--no-pdf-header-footer",
                    "--virtual-time-budget=10000",
                    f"--print-to-pdf={OUT}",
                    page.as_uri(),
                ],
                check=True,
                capture_output=True,
            )
    finally:
        page.unlink()
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
