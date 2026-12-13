"""Can you fool the AI by giving it the wrong country? An experiment for the AI docs.

ONE JOB: take a few master pictures of look-alike species that live in different
countries (giraffes of South Africa and Tanzania; Eurasian, northern and southern
house wren of the Netherlands, the US and Brazil), find the animal in each the way
AI… does (engine.ai_measure.measure), and name it as if it were taken in each of
the countries (engine.ai_measure.names_for with that country's lists, as set in
Settings ▸ AI species lists) and with no country at all. Writes one HTML page:
per picture the part the AI looked at and its three names per country.

INVARIANT: read-only for the master. Only the app-data AI cache gets the boxes
and vectors (as AI… itself would). The page goes to build/ai_experiments/.

  PYTHONPATH=speciesviewer python tools/svr_ai_country_fool.py [--per 4] [--open]
"""
from __future__ import annotations

import argparse
import ast
import base64
import csv
import html
import io
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "speciesviewer"))

from engine import ai_measure  # noqa: E402
from engine.day_measure import load_upright  # noqa: E402

MASTER = Path(r"E:\Dropbox\naturedb")
OUT = Path(__file__).resolve().parents[1] / "build" / "ai_experiments"

# (title, [(scientific name, country as stored, label)], countries to try)
TESTS = [
    ("Giraffes", [("giraffa giraffa", "South Africa", "southern giraffe, South Africa"),
                  ("giraffa tippelskirchi", "Tanzania", "Maasai giraffe, Tanzania")],
     ["ZA", "TZ", "NL", "US"]),
    ("Wrens", [("troglodytes troglodytes", "Nederland", "Eurasian wren, the Netherlands"),
               ("troglodytes aedon", "United States", "northern house wren, the US"),
               ("troglodytes musculus", "Brazil", "southern house wren, Brazil"),
               ("troglodytes aedon", "Brazil", "filed as northern house wren, Brazil")],
     ["NL", "US", "BR"]),
]
# What the runs of 2026-12-13 showed (after the fair comparison) (shown on the page; check it after a new run).
FINDINGS = """
<ul>
<li><b>Giraffes: the AI tells them apart on its own.</b> Without a country it named
all 8 right. Faked as Tanzania, 2 of the 4 southern giraffes became a Maasai giraffe;
faked as South Africa, 2 of the 4 Maasai giraffes became a southern giraffe. So the
country decides when the picture alone leaves room.</li>
<li><b>No giraffe on the list (the Netherlands, the US):</b> the AI sees that nothing
on the list fits and names it from everything it knows: right, 16 of 16. Before
2026-12-13 two Maasai giraffes in the US became a <i>marabou stork</i> (79 % and 84 %
within the US list, about 1 % among everything the AI knows; on eBird's US list only
as an escaped bird). Since then a name of another class of animal (a mammal, not a
bird) is compared fairly: by its certainty among everything.</li>
<li><b>Wrens: the country wins every time.</b> Each wren faked into another country
became that country's look-alike: the Eurasian wren a winter or Pacific wren in the
US and a southern house wren in Brazil, the US house wren a southern house wren in
Brazil. In the Netherlands the house wrens got weak names (12-54 %): mostly
"not sure" in AI&hellip;</li>
<li><b>The southern house wren needs its country.</b> Without one, the AI called all
four a northern house wren (81-90 %): the two were split in 2025 and the AI mostly
knows the old, single species. Only Brazil's list gets it right.</li>
<li><b>Your master:</b> the 10 Brazilian pictures filed as northern house wren are
named southern house wren by the AI with Brazil's list. The northern house wren does
not live in Brazil since the split: they are probably southern house wrens.</li>
</ul>"""

COUNTRY = {"ZA": "South Africa", "TZ": "Tanzania", "NL": "Netherlands",
           "US": "United States", "BR": "Brazil", "": "no country"}


def pictures(rows, sci, country, per):
    """The best-rated pictures of a species in a country, with a file on disk."""
    found = [r for r in rows if r["WetSoortNaam"].strip().lower() == sci
             and r["Country"].strip() == country]
    found.sort(key=lambda r: (-int(r.get("Rating") or 0), -int(r.get("Rate") or 0)))
    out = []
    for r in found:
        folder = MASTER / r["TargetPath"]
        try:
            files = ast.literal_eval(r["Files"]) if r["Files"] else []
        except Exception:
            files = []
        raw = [folder / f for f in files if not f.lower().endswith((".jpg", ".xmp", ".dop"))]
        jpg = [folder / f for f in files if f.lower().endswith(".jpg")]
        src = next((p for p in raw + jpg if p.exists()), None)
        if src is not None:
            out.append((r["UniquePictureName"], src))
        if len(out) >= per:
            break
    return out


def thumb(im, box) -> str:
    part = ai_measure.crop_image(im, box)
    part.thumbnail((360, 360))
    buf = io.BytesIO()
    part.save(buf, "JPEG", quality=82)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def cell(names, among, right: str) -> str:
    if not names:
        return "<td class='none'>no name</td>"
    lines = []
    for i, n in enumerate(names):
        ok = (n.get("sci") or "").lower() == right
        cls = "ok" if ok else ("bad" if i == 0 else "")
        nm = html.escape(n.get("name") or "")
        sci = html.escape(n.get("sci") or "")
        lines.append(f"<div class='{cls}'>{nm} <i>{sci}</i> {n['prob'] * 100:.0f}%</div>")
    note = " <span class='out'>(outside the list)</span>" if names[0].get("outside") else ""
    return f"<td title='{html.escape(among)}'>{''.join(lines)}{note}</td>"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--per", type=int, default=4, help="pictures per species")
    ap.add_argument("--open", action="store_true")
    a = ap.parse_args(argv)
    with open(MASTER / "metadata" / "active" / "data_pictures.csv",
              encoding="utf-8-sig", errors="replace") as f:
        rows = list(csv.DictReader(f, delimiter=";"))
    cache = ai_measure.AiCache()
    t0 = time.time()
    body, summary = [], []
    for title, species, regions in TESTS:
        regions = regions + [""]
        head = "".join(f"<th>{COUNTRY[r]}</th>" for r in regions)
        body.append(f"<h2>{title}</h2><div class='wrap'><table><tr><th>Picture</th>{head}</tr>")
        for sci, country, label in species:
            right = sci
            hits = {r: 0 for r in regions}
            pics = pictures(rows, sci, country, a.per)
            for name, src in pics:
                im = load_upright(src)
                m = ai_measure.measure(src, im, None, cache=cache, name=False)
                box = m["box"]
                vec = ai_measure.vector_of(src, im, box, cache=cache)
                cells = []
                for r in regions:
                    names, among = ai_measure.names_for(vec, r, MASTER)
                    hits[r] += bool(names) and names[0]["sci"].lower() == right
                    cells.append(cell(names, among, right))
                print(f"{label}: {name} done ({time.time() - t0:.0f} s)")
                body.append(
                    f"<tr><td class='pic'><img src='data:image/jpeg;base64,{thumb(im, box)}'>"
                    f"<div>{html.escape(label)}<br><small>{html.escape(name)}"
                    f"{'' if box else ' — no animal found: whole picture'}</small></div></td>"
                    + "".join(cells) + "</tr>")
            summary.append((title, label, len(pics), hits))
        body.append("</table></div>")
    cache.close()
    rows_s = "".join(
        f"<tr><td>{html.escape(lb)}</td><td>{n}</td>"
        + "".join(f"<td>{COUNTRY[r]}: {h} of {n}</td>" for r, h in hits.items()) + "</tr>"
        for _t, lb, n, hits in summary)
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Can you fool the AI with the wrong country?</title>
<meta name="claude:search" content="An experiment report: photos of giraffes and wrens named by a species-recognition AI as if taken in different countries. A table per animal shows the cropped picture and the AI's top three names per country, right names in green and wrong ones in red, with a short summary of findings.">
<style>
body{{font-family:system-ui,sans-serif;margin:24px;max-width:1500px;background:#fff;color:#111}}
.wrap{{overflow-x:auto}}
table{{border-collapse:collapse;margin-bottom:28px}}
td,th{{border:1px solid #ccc;padding:6px 8px;vertical-align:top;font-size:13px}}
th{{background:#f0f0f0}} td.pic img{{display:block;max-width:240px}}
.ok{{color:#11772d;font-weight:600}} .bad{{color:#b3261e;font-weight:600}}
.out{{color:#8a5a00;font-size:12px}} .none{{color:#888}}
</style></head><body>
<h1>Can you fool the AI with the wrong country?</h1>
<p>Each picture is named as if it was taken in each country: the AI chooses among
that country's lists (birds from eBird, other groups from iNaturalist, as set in
Settings ▸ AI species lists). Green = the right species, red = a wrong first name.
"Outside the list" = nothing on the country's list fitted, so the AI named it from
everything it knows. Hover over a cell to see the lists it chose from.</p>
<h2>What it shows</h2>{FINDINGS}
<h2>In short: right first names</h2><table>{rows_s}</table>
{''.join(body)}
<p><small>Made {time.strftime('%Y-%m-%d %H:%M')} by tools/svr_ai_country_fool.py.</small></p>
</body></html>"""
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / "country_fool.html"
    out.write_text(page, encoding="utf-8")
    print(f"Written: {out}")
    if a.open:
        import webbrowser
        webbrowser.open(out.as_uri())


if __name__ == "__main__":
    main()
