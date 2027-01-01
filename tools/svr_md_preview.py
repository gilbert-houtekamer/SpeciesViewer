"""Preview a Markdown document as one local HTML page, with its pictures.

ONE JOB: turn one .md file into a .html file NEXT TO IT (so relative picture
paths keep working) and open it in the browser. For documents being written
outside the manual, such as the Getting Started guide.

INVARIANT: reads the .md, writes only the .html beside it; nothing else.

Handles the subset those documents use: headings, paragraphs, nested lists,
tables, fenced code, pictures ![alt](<path with spaces>), links, raw HTML
blocks (<img align="right">, <br clear="right">). HTML comments are review
notes (TODO, PICTURE): shown as yellow boxes, or left out with --hide-notes.

The page looks like the Quick Start: a header with the title and the build
date, a contents list of the ## chapters, and a cover picture beside it
(--cover, a path relative to the .md file).

    python tools/svr_md_preview.py "D:/docs/get started.md" [--cover "images/duck.jpg"]
                                   [--hide-notes] [--no-open]
"""
from __future__ import annotations

import argparse
import html
import re
import webbrowser
from pathlib import Path
from urllib.parse import quote

CSS = """
:root { --bg:#F4EDE1; --card:#FBF7F0; --ink:#2E2A24; --muted:#6B6257; --accent:#B4532A; --line:#DCCFBA; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--ink);
       font: 17px/1.65 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
main { max-width: 860px; margin: 0 auto; padding: 40px 20px 72px; }
header { border-bottom: 1px solid var(--line); margin-bottom: 28px; padding-bottom: 16px; }
header h1 { font-size: 2.2rem; margin: 0 0 4px; }
header .sub { color: var(--muted); font-size: .95rem; }
.top { display: flex; gap: 24px; align-items: center; margin: 0 0 32px; }
nav { flex: 1; align-self: stretch; background: var(--card); border: 1px solid var(--line);
      border-radius: 8px; padding: 12px 20px; }
nav ol { margin: 6px 0 0; padding-left: 1.3em; }
.cover { width: 320px; height: 320px; object-fit: cover; border-radius: 8px;
         border: 1px solid var(--line); box-shadow: 0 4px 18px rgba(0,0,0,.10); }
@media (max-width: 640px) { .top { flex-direction: column-reverse; } .cover { width: 100%; height: auto; } }
h1 { font-size: 2.2rem; margin: .2em 0 .6em; }
h2 { font-size: 1.5rem; margin: 48px 0 10px; color: var(--accent); clear: both; }
h3 { font-size: 1.15rem; margin: 28px 0 8px; }
h4 { font-size: 1.05em; margin-top: 1.3em; }
img { max-width: 100%; height: auto; border-radius: 6px; }
p > img:only-child, .pic img { display: block; margin: 24px 0 8px; border: 1px solid var(--line);
       box-shadow: 0 4px 18px rgba(0,0,0,.10); background: #fff; }
img[align=right] { margin: .3em 0 1em 1.4em; border: 1px solid var(--line);
       box-shadow: 0 4px 18px rgba(0,0,0,.10); }
.pic { margin: 0 0 28px; }
table { border-collapse: collapse; margin: 1em 0; font-size: .92em; background: var(--card); }
th, td { border: 1px solid var(--line); padding: 6px 9px; vertical-align: top; text-align: left; }
th { background: #EFE5D4; }
code { font-size: .9em; background: var(--card); padding: 1px 4px; border-radius: 3px; }
pre { font-size: .9em; background: var(--card); border: 1px solid var(--line); border-radius: 6px;
      padding: 10px 14px; overflow-x: auto; line-height: 1.5; }
pre code { background: none; padding: 0; }
.note { background: #FFF3C4; border-left: 4px solid #E0B000; padding: 6px 12px; margin: 1em 0;
        font-size: .88em; color: #5a4a00; white-space: pre-wrap; border-radius: 4px; }
span.note { display: inline; padding: 1px 6px; margin: 0; border-left-width: 3px; }
.note::before { content: "Note for the author: "; font-weight: 600; }
a { color: var(--accent); }
@media print {
  body { background: #fff; font-size: 11pt; }
  main { max-width: none; padding: 0; }
  nav { display: none; }
  .cover { width: 60mm; height: 60mm; margin: 0 auto; }
  h2 { break-after: avoid; }
  .pic { break-inside: avoid; }
  img { box-shadow: none !important; }
  a { color: inherit; text-decoration: none; }
}
"""

_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_LIST = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")
_RAW = re.compile(r"^\s*<(img|br|div|p|figure|table|span|a|hr)\b", re.I)


def _src(path: str) -> str:
    path = path.strip()
    if path.startswith("<") and path.endswith(">"):
        path = path[1:-1]
    if re.match(r"^[a-z]+:", path) or "%" in path:
        return path
    return quote(path, safe="/:#?&=")


def _link(url: str, text: str) -> str:
    """A link. Another website opens in a new tab, so the reader keeps the guide."""
    new = ' target="_blank" rel="noopener"' if url.startswith("http") else ""
    return f'<a href="{url}"{new}>{text}</a>'


def inline(text: str) -> str:
    codes: list[str] = []

    def stash(m):
        codes.append(html.escape(m.group(1)))
        return f"\x00{len(codes) - 1}\x00"

    text = re.sub(r"`([^`]+)`", stash, text)
    pics: list[str] = []

    def pic(m):
        pics.append(f'<img src="{html.escape(_src(m.group(2)), quote=True)}" '
                    f'alt="{html.escape(m.group(1), quote=True)}">')
        return f"\x01{len(pics) - 1}\x01"

    text = re.sub(r"!\[([^\]]*)\]\((<[^>]+>|[^)\s]+)\)", pic, text)
    text = html.escape(text, quote=False)
    text = re.sub(r"&lt;!--(.*?)--&gt;",
                  lambda m: f'<span class="note">{m.group(1).strip()}</span>', text)
    text = re.sub(r"&lt;(https?://[^&\s]+)&gt;",
                  lambda m: _link(m.group(1), m.group(1)), text)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)",
                  lambda m: _link(m.group(2), m.group(1)), text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w*])\*([^*\n]+?)\*(?![\w*])", r"<em>\1</em>", text)
    text = re.sub(r"(?<!\w)_([^_\n]+?)_(?!\w)", r"<em>\1</em>", text)
    text = re.sub(r"\x01(\d+)\x01", lambda m: pics[int(m.group(1))], text)
    return re.sub(r"\x00(\d+)\x00", lambda m: f"<code>{codes[int(m.group(1))]}</code>", text)


def slug(text: str) -> str:
    """The anchor of a heading: lower case, words joined by '-'."""
    text = re.sub(r"[*_`]", "", text).lower()
    return re.sub(r"[^\w]+", "-", text).strip("-")


def _row(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _list(lines: list[str]) -> str:
    """Nested lists from their indentation; continuation lines join the item."""
    items = []                   # (indent, mark, text with its continuation lines)
    for line in lines:
        m = _LIST.match(line)
        if m:
            items.append([len(m.group(1)), m.group(2), m.group(3)])
        elif items:
            items[-1][2] += " " + line.strip()
    out, stack = [], []          # stack of (indent, tag)
    item_open = []
    for ind, mark, text in items:
        tag = "ol" if mark[0].isdigit() else "ul"
        while stack and ind < stack[-1][0]:
            out.append("</li>" if item_open.pop() else "")
            out.append(f"</{stack.pop()[1]}>")
        if not stack or ind > stack[-1][0]:
            stack.append((ind, tag))
            item_open.append(False)
            out.append(f"<{tag}>")
        if item_open[-1]:
            out.append("</li>")
        out.append("<li>" + inline(text))
        item_open[-1] = True
    while stack:
        out.append("</li>" if item_open.pop() else "")
        out.append(f"</{stack.pop()[1]}>")
    return "".join(out)


def convert(md: str, notes: bool = True) -> str:
    lines = md.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        s = line.strip()
        if not s:
            i += 1
            continue
        if s.startswith("```"):
            body = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                body.append(lines[i])
                i += 1
            out.append(f"<pre><code>{html.escape(chr(10).join(body))}</code></pre>")
            i += 1
            continue
        if s.startswith("<!--"):
            body = [s]
            while "-->" not in body[-1] and i + 1 < n:
                i += 1
                body.append(lines[i].strip())
            i += 1
            text = " ".join(body)
            text = text[text.index("<!--") + 4:text.rindex("-->")].strip()
            if notes:
                out.append(f'<div class="note">{html.escape(text)}</div>')
            continue
        if _RAW.match(line):
            body = [line]
            while not body[-1].rstrip().endswith(">") and i + 1 < n:
                i += 1
                body.append(lines[i])
            out.append("\n".join(body))
            i += 1
            continue
        m = _HEADING.match(s)
        if m:
            lvl = len(m.group(1))
            ident = f' id="{slug(m.group(2))}"' if lvl == 2 else ""
            out.append(f"<h{lvl}{ident}>{inline(m.group(2))}</h{lvl}>")
            i += 1
            continue
        if re.match(r"^([-*_])(\s*\1){2,}\s*$", s):
            out.append("<hr>")
            i += 1
            continue
        if "|" in s and i + 1 < n and _TABLE_SEP.match(lines[i + 1]):
            head = "".join(f"<th>{inline(c)}</th>" for c in _row(line))
            i += 2
            rows = []
            while i < n and "|" in lines[i] and lines[i].strip():
                rows.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in _row(lines[i])) + "</tr>")
                i += 1
            out.append(f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>")
            continue
        if _LIST.match(line):
            body = []
            while i < n and lines[i].strip() and not lines[i].strip().startswith("<!--"):
                body.append(lines[i])
                i += 1
            out.append(_list(body))
            continue
        if s.startswith(">"):
            body = []
            while i < n and lines[i].strip().startswith(">"):
                body.append(re.sub(r"^\s*>\s?", "", lines[i]))
                i += 1
            out.append(f"<blockquote>{convert(chr(10).join(body), notes)}</blockquote>")
            continue
        para = []
        while i < n and lines[i].strip() and not (
                lines[i].strip().startswith(("```", "<!--", "#")) or _RAW.match(lines[i])
                or (para and _LIST.match(lines[i]))):
            para.append(lines[i].strip())
            i += 1
        text = inline(" ".join(para))
        only_pic = re.fullmatch(r'<img src="[^"]*" alt="([^"]*)">', text)
        if only_pic:
            out.append(f'<figure class="pic">{text}</figure>')
        else:
            out.append(f"<p>{text}</p>")
    return "\n".join(out)


def _header(md: str, title: str, cover: str | None) -> str:
    """Title + build date, then the contents (## chapters) beside the cover."""
    from datetime import date
    chapters = [h.strip() for h in re.findall(r"^##\s+(.+?)\s*#*\s*$", md, re.M)]
    items = "".join(f'<li><a href="#{slug(h)}">{inline(h)}</a></li>' for h in chapters)
    pic = (f'<img class="cover" src="{html.escape(_src(cover), quote=True)}" alt="">'
           if cover else "")
    return (f'<header><h1>{inline(title)}</h1>'
            f'<div class="sub">Built {date.today().isoformat()}</div></header>\n'
            f'<div class="top"><nav><strong>Contents</strong><ol>{items}</ol></nav>{pic}</div>\n')


def build(md_path: Path, notes: bool = True, cover: str | None = None) -> Path:
    md = md_path.read_text(encoding="utf-8")
    m = re.search(r"^#\s+(.+)$", md, re.M)
    title = m.group(1).strip() if m else md_path.stem
    body_md = md[:m.start()] + md[m.end():] if m else md   # the title moves into the header
    page = (f'<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{html.escape(title)}</title><style>{CSS}</style></head>"
            f"<body><main>\n{_header(md, title, cover)}{convert(body_md, notes)}\n</main></body></html>\n")
    out = md_path.with_suffix(".html")
    out.write_text(page, encoding="utf-8")
    return out


GETSTARTED = Path(__file__).resolve().parent.parent / "docs/manual/getstarted/get-started.md"


def build_getstarted(md_path: Path = GETSTARTED) -> Path:
    """The page behind Help ▸ Getting Started, as users get it: with its cover,
    without the author's notes."""
    return build(md_path, notes=False, cover="images/gs-cover-pygmy-goose.jpg")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("markdown", type=Path)
    ap.add_argument("--cover", help="cover picture beside the contents, relative to the .md file")
    ap.add_argument("--hide-notes", action="store_true", help="leave the <!-- --> notes out")
    ap.add_argument("--no-open", action="store_true", help="do not open the browser")
    a = ap.parse_args(argv)
    out = build(a.markdown, notes=not a.hide_notes, cover=a.cover)
    print(f"Written: {out}")
    if not a.no_open:
        webbrowser.open(out.resolve().as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
