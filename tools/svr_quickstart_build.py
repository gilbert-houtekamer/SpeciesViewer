"""Build the Quick Start (docs/manual/quickstart/quick-start.md) into one HTML page.

ONE JOB: turn the Quick Start markdown into docs/manual/quickstart/QuickStart.html,
beside its images/ folder, styled for the screen and for printing to PDF.

INVARIANT: only reads the markdown and writes the one HTML file; the images are
linked (relative), never changed. With --site it also puts a copy on the website
(see copy_to_site): only inside that site's quickstart/ folder, never committed.

The markdown is the small subset the Quick Start uses: # / ## / ### headings,
paragraphs, "- " lists, "> " notes, ![caption](src) pictures, **bold**, *italic*,
`code`, ``` blocks (one line each, as written) and [links](url). The reference manual has its own builder
(svr_manual_build.py); this one stays separate so the two never pull each
other's files in.

    python tools/svr_quickstart_build.py [--open] [--site [--site-dir DIR]]

--site copies the page and its pictures into the speciesviewer.com repository
(by default the folder speciesviewer-site beside this repository) as
quickstart/index.html + quickstart/images/. Review, commit and push it there.
"""
from __future__ import annotations

import argparse
import html
import shutil
import re
import webbrowser
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "manual" / "quickstart" / "quick-start.md"
OUT = SRC.with_name("QuickStart.html")
SITE = ROOT.parent / "speciesviewer-site"


def inline(text: str) -> str:
    codes: list[str] = []

    def stash(m):
        codes.append(html.escape(m.group(1)))
        return f"\x00{len(codes) - 1}\x00"

    text = re.sub(r"`([^`]+)`", stash, text)
    text = html.escape(text, quote=False)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<em>\1</em>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: f"<code>{codes[int(m.group(1))]}</code>", text)


def convert(md: str) -> tuple[str, str, list[tuple[str, str]], str]:
    """Return (title, body html, [(slug, h2 text)] for the contents, cover html).

    A picture directly under the "# title" is the cover: it goes beside the
    contents instead of into the text."""
    cover = ""
    out: list[str] = []
    toc: list[tuple[str, str]] = []
    title = "Quick Start"
    para: list[str] = []
    items: list[str] = []
    note: list[str] = []

    def flush():
        if para:
            out.append(f"<p>{inline(' '.join(para))}</p>")
            para.clear()
        if items:
            out.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in items) + "</ul>")
            items.clear()
        if note:
            out.append(f'<aside class="note">{inline(" ".join(note))}</aside>')
            note.clear()

    code: list[str] | None = None       # lines of an open ``` block, kept as they are

    for line in md.splitlines():
        s = line.strip()
        if code is not None:
            if s.startswith("```"):
                out.append(f"<pre>{html.escape(chr(10).join(code))}</pre>")
                code = None
            else:
                code.append(line)
            continue
        if s.startswith("```"):
            flush()
            code = []
            continue
        if not s:
            flush()
            continue
        if m := re.match(r"^(#{1,3})\s+(.*)$", s):
            flush()
            level, text = len(m.group(1)), m.group(2)
            if level == 1:
                title = text
                continue
            slug = re.sub(r"[^\w-]", "", text.lower().replace(" ", "-"))
            if level == 2:
                toc.append((slug, text))
            out.append(f'<h{level} id="{slug}">{inline(text)}</h{level}>')
        elif m := re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", s):
            flush()
            if not out and not cover:
                cover = (f'<img class="cover" src="{m.group(2)}" '
                         f'alt="{html.escape(m.group(1))}">')
                continue
            cap = inline(m.group(1))
            out.append(f'<figure><a href="{m.group(2)}"><img src="{m.group(2)}" '
                       f'alt="{html.escape(m.group(1))}" loading="lazy"></a>'
                       f"<figcaption>{cap}</figcaption></figure>")
        elif s.startswith("> "):
            if para or items:
                flush()
            note.append(s[2:])
        elif s.startswith("- "):
            if para or note:
                flush()
            items.append(s[2:])
        elif items and line.startswith("  "):
            items[-1] += " " + s
        else:
            (note if note else para).append(s)
    flush()
    return title, "\n".join(out), toc, cover


CSS = """
:root { --bg:#F4EDE1; --card:#FBF7F0; --ink:#2E2A24; --muted:#6B6257; --accent:#B4532A; --line:#DCCFBA; }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--ink);
       font:17px/1.65 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif; }
main { max-width:860px; margin:0 auto; padding:40px 20px 72px; }
header { border-bottom:1px solid var(--line); margin-bottom:28px; padding-bottom:16px; }
header h1 { font-size:2.2rem; margin:0 0 4px; }
header .sub { color:var(--muted); font-size:.95rem; }
.top { display:flex; gap:24px; align-items:center; margin:0 0 32px; }
nav { flex:1; align-self:stretch; background:var(--card); border:1px solid var(--line);
      border-radius:8px; padding:12px 20px; }
.cover { width:230px; height:230px; object-fit:cover; border-radius:8px;
         border:1px solid var(--line); box-shadow:0 4px 18px rgba(0,0,0,.10); }
@media (max-width:640px) { .top { flex-direction:column-reverse; } .cover { width:100%; height:auto; } }
nav ol { margin:6px 0 0; padding-left:1.3em; }
h2 { font-size:1.5rem; margin:48px 0 10px; color:var(--accent); }
h3 { font-size:1.15rem; margin:28px 0 8px; }
figure { margin:24px 0 28px; }
figure img { width:100%; height:auto; border:1px solid var(--line); border-radius:6px;
             box-shadow:0 4px 18px rgba(0,0,0,.10); background:#fff; }
figcaption { color:var(--muted); font-size:.92rem; margin-top:8px; }
.note { background:#FFF3C4; border-left:4px solid #E0B000; padding:8px 14px;
        margin:16px 0; font-size:.95rem; border-radius:4px; }
code { font-size:.9em; background:var(--card); padding:1px 4px; border-radius:3px; }
pre { font-size:.9em; background:var(--card); border:1px solid var(--line); border-radius:6px;
      padding:10px 14px; overflow-x:auto; line-height:1.5; }
a { color:var(--accent); }
@media print {
  body { background:#fff; font-size:11pt; }
  main { max-width:none; padding:0; }
  nav { display:none; }
  .cover { width:60mm; height:60mm; margin:0 auto; }
  h2 { break-after:avoid; }
  figure { break-inside:avoid; }
  figure img { box-shadow:none; }
  a { color:inherit; text-decoration:none; }
}
"""


def build(src: Path = SRC, out: Path = OUT) -> Path:
    title, body, toc, cover = convert(src.read_text(encoding="utf-8"))
    nav = "".join(f'<li><a href="#{s}">{inline(t)}</a></li>' for s, t in toc)
    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>{CSS}</style>
</head>
<body>
<main>
<header><h1>{inline(title)}</h1>
<div class="sub">Draft · built {date.today().isoformat()}</div></header>
<div class="top"><nav><strong>Contents</strong><ol>{nav}</ol></nav>{cover}</div>
{body}
</main>
</body>
</html>
"""
    out.write_text(page, encoding="utf-8")
    return out


def copy_to_site(site: Path, page: Path = OUT) -> Path:
    """Mirror the page and its pictures into <site>/quickstart/. A picture no
    longer in images/ is removed from the copy too, so the site carries no
    leftovers. Touches nothing outside <site>/quickstart/."""
    if not (site / "CNAME").is_file():
        raise SystemExit(f"{site} does not look like the website repository (no CNAME)")
    dest = site / "quickstart"
    (dest / "images").mkdir(parents=True, exist_ok=True)
    shutil.copy2(page, dest / "index.html")
    src_images = page.parent / "images"
    keep = {f.name for f in src_images.iterdir() if f.is_file()}
    for f in src_images.iterdir():
        if f.is_file():
            shutil.copy2(f, dest / "images" / f.name)
    for f in (dest / "images").iterdir():
        if f.is_file() and f.name not in keep:
            f.unlink()
            print(f"  removed from the site copy: {f.name}")
    return dest / "index.html"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--open", action="store_true", help="open the result in a browser")
    ap.add_argument("--site", action="store_true",
                    help="also copy it into the website repository's quickstart/ folder")
    ap.add_argument("--site-dir", type=Path, default=SITE,
                    help=f"the website repository (default: {SITE})")
    a = ap.parse_args(argv)
    out = build()
    print(f"Wrote {out} ({out.stat().st_size // 1024} KB)")
    if a.site:
        print(f"Copied to {copy_to_site(a.site_dir, out)}; "
              f"check it, then commit and push in {a.site_dir}")
    if a.open:
        webbrowser.open(out.as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
