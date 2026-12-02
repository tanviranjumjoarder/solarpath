"""Make the short explainer video (under two minutes) from the one-picture summary and real app screenshots.

    .venv/bin/python tools/build_explainer_video.py --ffmpeg /path/to/ffmpeg

The "camera" zooms into each panel of docs/figures (the problem, what SolarPath does, who decides), pulls back to
the architecture, then shows five real screens from the recorded walkthrough and the measured results. Numbers are
read from docs/evidence/. Writes docs/demo/SolarPath_demo.mp4.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from html import escape
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_figures  # noqa: E402

SCREENS = ROOT / "docs" / "demo" / "screens"
EV = ROOT / "docs" / "evidence"
VIEW = {"width": 1366, "height": 768}
STAGE_H = 672  # the caption strip uses the rest

# (start second, camera (cx, cy, zoom) or None, groups to reveal, caption)
FIGURE_SCENES = [
    (6.0, (210, 300, 1.4), ["head", "p1"], "Before a Florida installer sends a finished solar job to FPL, "
                                             "five papers must agree."),
    (8.0, None, ["p1docs"], None),
    (11.0, None, ["p1bad"], "Here the equipment summary says 22 × 400 W, the system sheet says 8.00 kW, "
                            "and the permit record is missing."),
    (16.0, None, ["p1text"], "Miss one, and FPL can send the application back. Today a coordinator "
                             "checks all of this by hand."),
    (21.5, (635, 300, 1.4), ["a1", "p2", "p2a"], "SolarPath reads every value and keeps the exact page "
                                                  "it came from."),
    (27.0, None, ["p2b"], None),
    (28.5, None, ["p2flags"], "It checks 14 written rules. A missing paper or a wrong sum becomes a flag "
                              "with an owner and a due date."),
    (35.0, None, ["p2c"], "AI is optional. Gemini or Claude may suggest a value, but it must be printed "
                          "on the page it cites."),
    (42.0, (1025, 300, 1.4), ["a2", "p3"], "A person makes the decision: the reviewer checks the sources "
                                           "and accepts."),
    (45.0, None, ["p3stamp"], None),
    (47.5, None, ["p3text"], "SolarPath keeps a sealed report and never submits anything to FPL. "
                             "If a paper changes later, the project goes back to review."),
    (54.5, (600, 360, 0.92), ["band"], "Under the hood: one FastAPI app, a source check, versioned rules "
                                       "and a guarded review step."),
]
SHOTS = [  # (start, screenshot from the recorded walkthrough, crop box in pixels or None, caption)
    (62.0, "02-queue.png", None, "The coordinator’s queue. Every project’s state comes from the rules."),
    (68.5, "07-p12-count-and-dc-conflict.png", None, "A real flag on DEMO-P12: 22 × 400 W = 8.8 kW, "
                                                     "but the system sheet states 8.00 kW."),
    (75.0, "10-source-viewer.png", None, "Every value links to its page, with the printed text highlighted."),
    (81.5, "ai-gemini-values.png", (0, 0, 2132, 1330), "Live Gemini run: 13 values read and cited. None counts until "
                                         "a person accepts it."),
    (88.0, "12-p01-accepted.png", None, "Accepted by a person, with a sealed report. FPL status stays Unknown."),
]
RESULTS_AT, END_AT, TOTAL = 94.5, 104.5, 111.0


def results() -> list[tuple[str, str]]:
    def load(name):
        return json.loads((EV / name).read_text())["summary"]

    a, b, m = load("evaluation_A.json"), load("evaluation_B.json"), load("evaluation_B_mock.json")
    rf = json.loads((EV / "realformat_live.json").read_text())["results"]
    r1 = next(r for r in rf if r.get("id") == "RF1")["score"]
    junit = (EV / "final_junit.xml").read_text()
    tests = int(junit.split('tests="', 1)[1].split('"', 1)[0])
    skipped = int(junit.split('skipped="', 1)[1].split('"', 1)[0])
    return [(f"{a['field_exact_match'][0]} / {a['field_exact_match'][1]}", "values read correctly by the rules "
                                                                          "(six held-out projects)"),
            (f"{b['field_exact_match'][0]} / {b['field_exact_match'][1]}", f"by Gemini, live; "
                                                                          f"{b['not_on_cited_page']} off their page"),
            (f"{a['false_ready'] + b['false_ready']}", "projects wrongly marked ready"),
            (f"{r1['correct']} / {len(r1['fields'])}", "values Gemini read on a real public plan set"),
            (f"{m['not_on_cited_page']} / {m['not_on_cited_page']}", "planted made-up values caught"),
            (f"{tests - skipped}", "automated tests passing")]


def page_html(work: Path) -> str:
    from PIL import Image

    svg = build_figures.build("video")
    srcs = []
    for _, name, box, _ in SHOTS:
        src = SCREENS / name
        if box:  # show only the readable part of a tall screenshot
            src = work / name
            Image.open(SCREENS / name).crop(box).save(src)
        srcs.append(src)
    shots = "".join(f'<div class="shot" id="s{i}"><img src="{src.as_uri()}" alt=""></div>'
                    for i, src in enumerate(srcs))
    cards = "".join(f'<div class="stat"><b>{escape(n)}</b><span>{escape(lbl)}</span></div>' for n, lbl in results())
    timeline = []
    for at, cam, groups, cap in FIGURE_SCENES:
        timeline.append({"t": at, "cam": cam, "show": groups, "cap": cap})
    for i, (at, _, _, cap) in enumerate(SHOTS):
        timeline.append({"t": at, "shot": i, "cap": cap})
    timeline += [{"t": RESULTS_AT, "layer": "results", "cap": "Tested on six held-out synthetic projects and on "
                                                                 "real public documents. Every miss is recorded."},
                 {"t": END_AT, "layer": "end", "cap": None}]
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
*{{box-sizing:border-box;margin:0}} body{{width:1366px;height:768px;overflow:hidden;background:#fbfaf6;
  font-family:"Helvetica Neue",Helvetica,Arial,sans-serif;color:#18211f}}
.layer{{position:absolute;inset:0 0 96px 0;opacity:0;transition:opacity .8s ease-out}} .layer.on{{opacity:1}}
#fig{{position:absolute;left:0;top:0;width:1200px;height:720px;transform-origin:0 0;
  transition:transform 1.6s cubic-bezier(.33,0,.2,1)}}
#fig svg{{width:1200px;height:720px}}
.shot{{position:absolute;inset:0 0 96px 0;opacity:0;transition:opacity .8s ease-out;display:flex;
  align-items:center;justify-content:center;background:#e9efec}}
.shot.on{{opacity:1}} .shot img{{max-width:1240px;max-height:620px;border-radius:12px;
  box-shadow:0 18px 50px rgba(12,58,48,.25);transform:scale(1);transition:transform 6.5s linear}}
.shot.on img{{transform:scale(1.06)}}
#cap{{position:absolute;left:0;right:0;bottom:0;height:96px;background:#0c3a30;color:#fff;display:flex;
  align-items:center;justify-content:center;padding:0 70px;text-align:center;font-size:25px;line-height:1.3;
  font-weight:500;transition:opacity .4s}}
#title,#end{{position:absolute;inset:0;background:#0c3a30;color:#fff;display:flex;flex-direction:column;
  justify-content:center;padding:0 110px;opacity:0;transition:opacity .9s ease-out}}
#title.on,#end.on{{opacity:1}}
#title h1{{font-size:84px;letter-spacing:-1px}}
#title p{{font-size:32px;color:#cfe8de;margin-top:14px;max-width:1000px}}
#title small,#end small{{font-size:20px;color:#9cc9b8;margin-top:40px}}
#end h2{{font-size:56px}} #end p{{font-size:28px;color:#cfe8de;margin-top:18px}}
#results{{background:#fbfaf6;display:flex;flex-direction:column;justify-content:center;padding:0 90px}}
#results h2{{font-size:40px;color:#0c3a30;margin-bottom:28px}}
.grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:22px}}
.stat{{background:#eef6f2;border:1.5px solid #cde2d8;border-radius:18px;padding:22px 24px}}
.stat b{{display:block;font-size:46px;color:#0f5c4a;line-height:1.05}}
.stat span{{display:block;font-size:19px;color:#3d4a46;margin-top:8px;line-height:1.3}}
</style></head><body>
<div class="layer on" id="figure"><div id="fig">{svg}</div></div>
{shots}
<div class="layer" id="results"><h2>What the tests showed</h2><div class="grid">{cards}</div></div>
<div id="cap"></div>
<div id="title" class="on"><h1>SolarPath</h1>
<p>Checking a solar installer’s papers before they go to FPL, so nothing is missing or contradictory.</p>
<small>Tanvir Anjum Joarder · CEN 4010 Principles of Software Engineering · Fall 2026</small></div>
<div id="end"><h2>SolarPath</h2><p>Code, report and full 9-minute walkthrough:</p>
<p><b>github.com/tanviranjumjoarder/solarpath</b></p>
<small>All project data shown is synthetic. SolarPath never submits anything to FPL.</small></div>
<script>
const T = {json.dumps(timeline)};
const fig = document.getElementById('fig'), cap = document.getElementById('cap');
function camera(c) {{ const [cx, cy, z] = c;
  fig.style.transform = `translate(${{683 - z * cx}}px, ${{{STAGE_H / 2} - z * cy}}px) scale(${{z}})`; }}
camera([210, 300, 1.4]); fig.style.transition = 'none'; requestAnimationFrame(() => fig.style.transition = '');
function setCap(text) {{ cap.style.opacity = 0;
  setTimeout(() => {{ cap.textContent = text; cap.style.opacity = 1; }}, 250); }}
function show(id, on) {{ document.getElementById(id).classList.toggle('on', on); }}
setTimeout(() => show('title', false), 5200);
for (const s of T) setTimeout(() => {{
  if (s.cam) camera(s.cam);
  if (s.show) s.show.forEach(id => document.getElementById(id).classList.add('on'));
  if (s.shot !== undefined) {{ document.querySelectorAll('.shot').forEach(e => e.classList.remove('on'));
    show('s' + s.shot, true); show('figure', false); }}
  if (s.layer) {{ document.querySelectorAll('.shot').forEach(e => e.classList.remove('on'));
    if (s.layer === 'results') show('results', true); else show('end', true); }}
  if (s.cap) setCap(s.cap); else if (s.cap === null && s.layer === 'end') cap.style.opacity = 0;
}}, s.t * 1000);
</script></body></html>"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ffmpeg", required=True, help="ffmpeg executable with libx264")
    ap.add_argument("--out", default=str(ROOT / "docs" / "demo" / "SolarPath_demo.mp4"))
    a = ap.parse_args()
    work = Path(tempfile.mkdtemp(prefix="solarpath-explainer-"))
    html = work / "explainer.html"
    html.write_text(page_html(work))
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport=VIEW, record_video_dir=str(work), record_video_size=VIEW)
        page = ctx.new_page()
        page.goto(html.as_uri())
        time.sleep(TOTAL)
        video = Path(page.video.path())
        ctx.close()
        browser.close()
    subprocess.run([a.ffmpeg, "-y", "-loglevel", "error", "-ss", "0.3", "-i", str(video),  # skip the blank first frame
                    "-t", f"{TOTAL:.1f}", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "22",
                    "-movflags", "+faststart", a.out], check=True)
    shutil.rmtree(work, ignore_errors=True)
    print(f"Wrote {a.out} ({TOTAL:.0f} s)")


if __name__ == "__main__":
    main()
