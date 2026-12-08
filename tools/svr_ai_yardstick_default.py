"""Make the built-in sharpness yardstick that ships with SpeciesViewer.

ONE JOB: from this computer's yardstick (your master's pictures, per camera:
how sharp the animal is) write speciesviewer/assets/ai_yardstick_default.json —
per camera only its 0 %, 1 %, … 100 % points, plus a "general" line (all
cameras, each counting the same) for cameras the default does not know.

INVARIANT: reads the yardstick (building it from the caches when needed: about
half a minute) and writes only that one asset file. No picture names, paths or
places go into it — camera models and sharpness numbers only.

AI… uses the default for a camera until your own master has enough measured
pictures from it (engine.ai_yardstick.MIN_PICTURES); a new user, or the small
example master without RAW files, gets a judgement from the start.

    python tools/svr_ai_yardstick_default.py [--dry-run]
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "speciesviewer"))
from engine import ai_yardstick as ys  # noqa: E402
from utils.config import _config  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true", help="show, write nothing")
    a = ap.parse_args(argv)
    master = _config.get("master", "masterbiotadatabase", fallback="").strip().strip('"')
    if not master:
        sys.exit("No master set up on this computer.")
    y = ys.get(master)
    own = y.by_camera
    if not own:
        sys.exit("Your master has no camera with enough measured pictures yet.")
    by = {cam: ys.quantiles(v) for cam, v in sorted(own.items())}
    pooled = [q for line in by.values() for q in line]   # each camera counts the same
    out = {"how": ys.HOW, "made": date.today().isoformat(),
           "by_camera": by, "general": ys.quantiles(pooled)}
    for cam, v in sorted(own.items()):
        print(f"  {cam:20} {len(v):6} pictures  median {by[cam][50]:.3g}")
    print(f"  {'general':20} {len(by):6} cameras   median {out['general'][50]:.3g}")
    if a.dry_run:
        print("Dry run: nothing written.")
        return 0
    ys.DEFAULT_FILE.write_text(json.dumps(out, indent=0), encoding="utf-8")
    print(f"Wrote {ys.DEFAULT_FILE} ({ys.DEFAULT_FILE.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
