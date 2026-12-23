"""Gilbert's questions and the agent's answers from a Claude Code session, as Markdown.

ONE JOB: read one session transcript (.jsonl under ~/.claude/projects/<this repo>/) and
write each question with the agent's answer (its last text of that turn) to a .md file.
INVARIANT: read-only on the transcript; tool calls, tool output, pictures and system
notes are left out; a question still without an answer is left out.

    python tools/sv_session_qa.py                    # newest session → Desktop, + clipboard
    python tools/sv_session_qa.py --out notes.md --no-clipboard
    python tools/sv_session_qa.py --session <file.jsonl>
"""
import argparse
import json
import re
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
STRIP = re.compile(r"<(system-reminder|ide_selection|ide_opened_file|command-[a-z]+|"
                   r"local-command-stdout)>.*?</\1>", re.S)


def project_dir():
    """Where Claude Code keeps this repo's sessions: every non-alphanumeric char → '-'."""
    return Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(REPO))


def newest_session():
    files = sorted(project_dir().glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
    if not files:
        sys.exit(f"No sessions found in {project_dir()}")
    return files[-1]


def local_time(stamp):
    if not stamp:
        return ""
    t = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return t.astimezone().strftime("%Y-%m-%d %H:%M")


def read_turns(session):
    """[{q, time, a: [texts]}] in order; sidechains, meta and compact summaries skipped."""
    turns, cur = [], None
    for line in session.open(encoding="utf-8"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("isSidechain") or d.get("isMeta") or d.get("isCompactSummary"):
            continue
        content = (d.get("message") or {}).get("content")
        if d.get("type") == "user":
            if isinstance(content, str):
                parts = [content]
            elif isinstance(content, list):
                parts = [b.get("text", "") for b in content if b.get("type") == "text"]
            else:
                continue
            text = STRIP.sub("", "\n".join(parts)).strip()
            if not text or text.startswith("[Request interrupted"):
                continue
            cur = {"q": text, "time": local_time(d.get("timestamp")), "a": []}
            turns.append(cur)
        elif d.get("type") == "assistant" and cur is not None and isinstance(content, list):
            cur["a"] += [b["text"].strip() for b in content
                         if b.get("type") == "text" and b["text"].strip()]
    return [t for t in turns if t["a"]]


def to_markdown(turns, me, agent):
    out = ["# SpeciesViewer — questions and answers\n"]
    for i, t in enumerate(turns, 1):
        q = "\n".join("> " + line for line in t["q"].splitlines())
        out.append(f"## {i}. {t['time']}\n\n**{me}:**\n\n{q}\n\n**{agent}:**\n\n{t['a'][-1]}\n")
    return "\n".join(out)


def copy_to_clipboard(text):
    cmd = {"darwin": ["pbcopy"], "win32": ["clip"]}.get(sys.platform, ["xclip", "-selection", "clipboard"])
    try:
        subprocess.run(cmd, input=text.encode("utf-16-le" if sys.platform == "win32" else "utf-8"),
                       check=True)
        return True
    except (OSError, subprocess.CalledProcessError):
        return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--session", type=Path, help="a .jsonl transcript (default: the newest)")
    ap.add_argument("--out", type=Path,
                    default=Path.home() / "Desktop" / f"SpeciesViewer-QA-{date.today()}.md")
    ap.add_argument("--me", default="Gilbert")
    ap.add_argument("--agent", default="McClaude" if sys.platform == "darwin" else "Claude")
    ap.add_argument("--no-clipboard", action="store_true")
    args = ap.parse_args()

    turns = read_turns(args.session or newest_session())
    text = to_markdown(turns, args.me, args.agent)
    args.out.write_text(text, encoding="utf-8")
    print(f"{len(turns)} questions → {args.out}")
    if not args.no_clipboard:
        print("Copied to the clipboard." if copy_to_clipboard(text) else "Clipboard not available.")


if __name__ == "__main__":
    main()
