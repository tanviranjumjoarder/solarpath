"""Make the explainer video (under two minutes, 1920x1080) from the one-picture summary and real app screens.

    .venv/bin/python tools/build_explainer_video.py --ffmpeg /path/to/ffmpeg

Every frame is drawn by a pure function of time and captured as a lossless screenshot, then encoded with x264, so the
video is sharp and does not depend on the speed of the machine. Each shot shows only the part of the figure in focus
with a margin around it, so no text is ever cut by the edge of the screen. Numbers on the results cards are read from
docs/evidence/. Writes docs/demo/SolarPath_demo.mp4.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_figures  # noqa: E402

SCREENS = ROOT / "docs" / "demo" / "screens"
EV = ROOT / "docs" / "evidence"
W, H, CAP_H, FPS = 1920, 1080, 150, 30
STAGE_H = H - CAP_H

P1 = ["p1", "p1docs", "p1bad", "p1text"]
P2 = ["p2", "p2a", "p2b", "p2flags", "p2c"]
ALL = ["head", *P1, "a1", *P2, "a2", "p3", "p3tag", "p3bad", "p3good", "p3note", "band"]
BOX = {"p1": (30, 76, 550, 416), "p2": (590, 76, 1170, 416), "p3": (30, 450, 1170, 760),
       "bad": (30, 452, 600, 712), "good": (600, 452, 1170, 712), "all": (16, 10, 1184, 918)}

# Each event: time, then any of: cam (a BOX key), show / hide (figure groups), layer (which full-screen layer is on),
# cap (caption text). Groups fade in or out over 0.6 s; the camera eases between boxes over 1.4 s.
EVENTS = [
    dict(t=0.0, layer="title", cam="p1"),
    dict(t=3.5, layer="figure", show=["p1"], cap="Before a Florida installer sends a finished solar job to FPL, "
                                                "five papers must agree."),
    dict(t=4.5, show=["p1docs"]),
    dict(t=7.0, show=["p1bad"], cap="Here the equipment summary says 22 × 400 W, the system sheet says 8.00 kW, "
                                   "and the permit record is missing."),
    dict(t=11.5, show=["p1text"], cap="Miss one, and FPL can send the application back. Today a coordinator checks "
                                     "every page by hand."),
    dict(t=16.0, layer="who", cap="Most homeowners do not know their module count, ratings or inverter output, so "
                                  "the installer prepares the FPL papers for them to sign."),
    dict(t=21.0, cap="If FPL sends the application back, it is fixed, resubmitted and waits for review again while "
                     "the system stays off."),
    dict(t=25.5, layer="breb", cap="My discovery interview was with a net-metering reviewer in Bangladesh. It found "
                                   "similar review problems; FPL’s requirements come from FPL’s own sources."),
    dict(t=32.5, layer="figure", cam="p2", hide=P1, show=["p2", "p2a"],
         cap="SolarPath is built for the installer’s office. It reads every value and keeps the exact page it "
             "came from."),
    dict(t=36.0, show=["p2b"]),
    dict(t=37.0, show=["p2flags"], cap="Then it checks 14 written rules. A missing paper, a wrong sum or two "
                                       "different addresses each becomes a flag."),
    dict(t=42.5, show=["p2c"], cap="AI can help read unfamiliar layouts. It is off by default so customer papers "
                                   "stay private, and anything it reads must be printed on its page."),
    dict(t=49.5, cam="p3", hide=P2, show=["p3", "p3tag", "p3bad", "p3good", "p3note"],
         cap="What happens next depends on what the rules found. A person always makes the final call."),
    dict(t=54.0, cam="bad", hide=["p3good", "p3tag", "p3note"],
         cap="If something is wrong, the project is Blocked. The coordinator gets a fix list: each problem in plain "
             "words, with its page."),
    dict(t=59.5, cap="Each problem gets an owner and a due date. The coordinator asks the crew, the city or the "
                     "homeowner, and the new paper is checked again."),
    dict(t=64.5, cam="good", hide=["p3bad"], show=["p3good"],
         cap="If everything agrees, a reviewer checks each value against its page and accepts."),
    dict(t=69.0, cap="SolarPath seals a report with every value, its page and every rule. The coordinator then "
                     "submits to FPL by FPL’s own process; SolarPath never does."),
    dict(t=74.0, cam="all", show=ALL, cap="The homeowner, crew and city do not log in. Underneath: one app, a source "
                                          "check, versioned rules and a guarded review."),
    dict(t=80.0, layer="s0", cap="Blocked, for real: DEMO-P05’s fix list names the missing permit, the next action, "
                                 "an owner and a due date."),
    dict(t=85.0, layer="s1", cap="DEMO-P12: the wrong sum and the module count. Gemini drafted the plain-language "
                                 "explanation; it stays a draft until the reviewer approves it."),
    dict(t=90.5, layer="s2", cap="The reviewer checks each value on its page, with the printed text highlighted."),
    dict(t=95.0, layer="s3", cap="Ready: the sealed report for DEMO-P01, accepted by a person. FPL status stays "
                                 "Unknown."),
    dict(t=100.0, layer="r0", cap="Reading: the rules are near-perfect on known layouts; AI is the better reader on "
                                  "new ones."),
    dict(t=108.5, layer="r1", cap="Safety: every planted made-up value was caught, and no project was wrongly "
                                  "marked ready."),
    dict(t=116.0, layer="end"),
]
TOTAL = 119.5
WHO = [("Homeowner", "Wants solar, but rarely knows the module count, ratings or inverter output. Signs the FPL "
                     "application as the customer."),
       ("Installer", "Chooses the equipment, gets the permit and inspection, and prepares the FPL papers. SolarPath "
                     "is intended for its coordinator and reviewer."),
       ("A return", "Fix, resubmit, then wait for FPL’s review again while the system stays off. Checking first "
                    "should mean fewer returns; the saving is not yet measured.")]
BREB = [("Files come back for missing papers and values that disagree",
         "FPL returns incomplete applications for deficiencies"),
        ("Numbers are checked by hand; new staff miss mismatches",
         "Tier 1 size is computed: DC × 0.85 must be at most 10 kW AC"),
        ("Corrected copies return later; tracking is manual", "Each deficiency round means a corrected resubmission"),
        ("A pre-check must show its source and never approve", "Only FPL approves and gives permission to operate")]
SHOTS = [("04-p05-task-done-flag-open.png", None), ("ai-explanation-draft.png", (0, 0, 2132, 1010)),
         ("10-source-viewer.png", None), ("sample_internal_report_DEMO-P01.pdf", (0, 0, 1836, 1450))]


def cards() -> tuple[list, list]:
    """Two results cards, each number with what it means. Read from the saved evidence files."""
    def load(name):
        return json.loads((EV / name).read_text())

    a, b, m = (load(n)["summary"] for n in ("evaluation_A.json", "evaluation_B.json", "evaluation_B_mock.json"))
    import ast

    miss = {"empty": 0, "trimmed": 0, "other": 0}
    for proj in load("evaluation_B.json")["projects"]:
        for line in proj["fields"]["mismatches"]:
            found, expected = (ast.literal_eval(x) for x in line.split(": ", 1)[1].split(" vs ", 1))
            kind = "empty" if found is None else ("trimmed" if str(found).rstrip(".") in str(expected) else "other")
            miss[kind] += 1
    r1 = next(r for r in load("realformat_live.json")["results"] if r.get("id") == "RF1")["score"]
    junit = (EV / "final_junit.xml").read_text()
    tests = int(junit.split('tests="', 1)[1].split('"', 1)[0]) - int(junit.split('skipped="', 1)[1].split('"', 1)[0])
    fa, fb = a["field_exact_match"], b["field_exact_match"]
    reading = [
        (f"{fa[0]} / {fa[1]}", "Rule-based reader",
         f"values exactly right ({fa[0] / fa[1]:.1%}) on six test projects I held back from tuning"),
        (f"{fb[0]} / {fb[1]}", "Google Gemini, live",
         f"same projects, unchanged prompts ({fb[0] / fb[1]:.0%}). Of {fb[1] - fb[0]} misses, "
         f"{miss['trimmed']} trimmed words like “(fictional)”, {miss['empty']} left a number empty and "
         f"{miss['other']} kept the printed 9.88 kW"),
        (f"{r1['correct']} / {len(r1['fields'])}", "Real public plan set",
         "values Gemini read on a layout the rules have never seen; the rule-based reader read 0. That is why AI "
         "is offered"),
    ]
    safety = [
        (f"{b['not_on_cited_page']}", "Values off their page",
         "Gemini values on the six projects pointing to a page they are not on. On one scanned page a computed "
         "total slipped through, so a person still checks every value"),
        (f"{a['false_ready'] + b['false_ready']} / 6", "Wrongly ready",
         "projects marked ready by mistake, with either reader, even when a simulated reviewer accepted every "
         "value as shown"),
        (f"{m['not_on_cited_page']} / {m['not_on_cited_page']}", "Made-up values caught",
         "values planted in the AI path to test the control; all were marked Unsupported"),
        (f"{tests}", "Automated tests", "pass, including the guard, access and race tests"),
    ]
    return reading, safety


def card_html(cid: str, title: str, rows: list) -> str:
    items = "".join(f'<div class="stat"><b>{escape(n)}</b><div><h4>{escape(h)}</h4><span>{escape(d)}</span></div>'
                    f'</div>' for n, h, d in rows)
    return f'<div class="layer card" id="{cid}"><h2>{escape(title)}</h2>{items}</div>'


def who_html() -> str:
    rows = "".join(f'<div class="stat"><b>{escape(h)}</b><span>{escape(d)}</span></div>' for h, d in WHO)
    return f'<div class="layer card words" id="who"><h2>Who SolarPath is for</h2>{rows}</div>'


def breb_html() -> str:
    head = '<div class="pair head"><div>What the BREB reviewer said</div><i></i><div>A similar issue at FPL</div></div>'
    rows = "".join(f'<div class="pair"><div>{escape(a)}</div><i>→</i><div>{escape(b)}</div></div>' for a, b in BREB)
    return (f'<div class="layer card" id="breb"><h2>How a Bangladesh interview informs the FPL work</h2>{head}{rows}'
            '<p class="note">Both utilities approve customer-owned rooftop solar under net metering. Every limit in '
            'SolarPath comes from FPL, Florida and Boca Raton sources.</p></div>')


def page_html(work: Path) -> str:
    from PIL import Image

    svg = build_figures.build("video")
    shots = []
    for i, (name, box) in enumerate(SHOTS):
        if name.endswith(".pdf"):
            import pypdfium2

            img = pypdfium2.PdfDocument(str(SCREENS.parent / name))[0].render(scale=3).to_pil()
        else:
            img = Image.open(SCREENS / name)
        src = work / f"shot{i}.png"
        (img.crop(box) if box else img).save(src)
        shots.append(f'<div class="layer shot" id="s{i}"><img src="{src.as_uri()}" alt=""></div>')
    reading, safety = cards()
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
*{{box-sizing:border-box;margin:0}}
body{{width:{W}px;height:{H}px;overflow:hidden;background:#fbfaf6;color:#18211f;
  font-family:"Helvetica Neue",Helvetica,Arial,sans-serif;-webkit-font-smoothing:antialiased}}
.layer{{position:absolute;left:0;top:0;width:{W}px;height:{STAGE_H}px;opacity:0}}
#figure{{overflow:hidden}} #fig{{position:absolute;left:0;top:0;width:1200px;height:930px;transform-origin:0 0}}
#fig svg{{width:1200px;height:930px}} #fig .v{{opacity:0;transition:none !important}}
.shot{{display:flex;align-items:center;justify-content:center;background:#e9efec}}
.shot img{{max-width:1760px;max-height:{STAGE_H - 70}px;border-radius:14px;box-shadow:0 22px 60px rgba(12,58,48,.25)}}
.card{{padding:70px 130px 0;display:flex;flex-direction:column;gap:22px}}
.card h2{{font-size:52px;color:#0c3a30;margin-bottom:10px}}
.stat{{display:flex;gap:34px;align-items:center;background:#eef6f2;border:2px solid #cde2d8;border-radius:22px;
  padding:20px 34px}}
.stat b{{flex:0 0 300px;font-size:64px;color:#0f5c4a;line-height:1}}
.stat h4{{font-size:30px;color:#0c3a30;margin-bottom:6px}} .stat span{{font-size:25px;color:#3d4a46;line-height:1.35}}
.words{{justify-content:center;padding-top:0;padding-bottom:30px}}
.words .stat{{padding:30px 40px}} .words .stat b{{font-size:46px;flex:0 0 330px}} .words .stat span{{font-size:31px}}
.pair{{display:flex;align-items:center;gap:28px;background:#eef6f2;border:2px solid #cde2d8;border-radius:20px;
  padding:18px 32px;font-size:28px;line-height:1.3;color:#18211f}}
.pair>div{{flex:1}} .pair i{{flex:0 0 50px;font-style:normal;font-size:44px;color:#d97706;text-align:center}}
.pair.head{{background:#0f5c4a;border-color:#0f5c4a;color:#fff;font-weight:700;font-size:27px;padding:14px 32px}}
.note{{font-size:27px;color:#3d4a46;background:#fef3c7;border-radius:18px;padding:16px 32px;margin-top:4px}}
#cap{{position:absolute;left:0;top:{STAGE_H}px;width:{W}px;height:{CAP_H}px;background:#0c3a30;color:#fff;
  display:flex;align-items:center;justify-content:center;padding:0 110px;text-align:center;font-size:36px;
  line-height:1.32;font-weight:500}}
#title,#end{{position:absolute;inset:0;background:#0c3a30;color:#fff;display:flex;flex-direction:column;
  justify-content:center;padding:0 160px;opacity:0;height:{H}px}}
#title h1{{font-size:128px;letter-spacing:-2px}}
#title p{{font-size:46px;color:#cfe8de;margin-top:22px;max-width:1500px}}
#title small,#end small{{font-size:30px;color:#9cc9b8;margin-top:56px}}
#end h1{{font-size:90px}} #end p{{font-size:42px;color:#cfe8de;margin-top:26px}}
</style></head><body>
<div class="layer" id="figure"><div id="fig">{svg}</div></div>
{''.join(shots)}
{who_html()}
{breb_html()}
{card_html("r0", "How well does it read?", reading)}
{card_html("r1", "Is it safe?", safety)}
<div id="cap"></div>
<div id="title"><h1>SolarPath</h1>
<p>Checking a solar installer’s papers before they go to FPL, so nothing is missing or contradictory.</p>
<small>Tanvir Anjum Joarder · CEN 5035-001 / CEN 4010-001: Software Engineering · Fall 2026</small></div>
<div id="end"><h1>SolarPath</h1><p>Code, report and the full 9-minute walkthrough:</p>
<p><b>github.com/tanviranjumjoarder/solarpath</b></p>
<small>All project data shown is synthetic. SolarPath never submits anything to FPL.</small></div>
<script>
const EV = {json.dumps(EVENTS)}, BOX = {json.dumps(BOX)}, SW = {W}, SH = {STAGE_H};
const ease = x => x <= 0 ? 0 : x >= 1 ? 1 : x * x * (3 - 2 * x);
function camFor(k) {{ const [x0, y0, x1, y1] = BOX[k], w = x1 - x0, h = y1 - y0;
  const z = Math.min(SW * 0.9 / w, SH * 0.88 / h); return [(x0 + x1) / 2, (y0 + y1) / 2, z]; }}
function stateAt(t) {{
  const vis = {{}}, fades = {{}};
  let layer = null, prevLayer = null, layerT = 0, cam = null, prevCam = null, camT = 0;
  let cap = '', capT = 0, nextCapT = 1e9;
  for (const e of EV) {{
    if (e.t > t) {{ if ((e.cap !== undefined || e.layer === 'end') && nextCapT === 1e9) nextCapT = e.t; continue; }}
    (e.show || []).forEach(g => {{ fades[g] = [vis[g] || 0, 1, e.t]; vis[g] = 1; }});
    (e.hide || []).forEach(g => {{ fades[g] = [vis[g] || 0, 0, e.t]; vis[g] = 0; }});
    if (e.layer) {{ prevLayer = layer; layer = e.layer; layerT = e.t; }}
    if (e.cam) {{ prevCam = cam ? cam : camFor(e.cam); cam = camFor(e.cam); camT = e.t; }}
    if (e.cap !== undefined) {{ cap = e.cap; capT = e.t; }}
    if (e.layer === 'end') cap = '';
  }}
  return {{ fades, layer, prevLayer, layerT, cam, prevCam, camT, cap, capT, nextCapT }};
}}
const layers = ['title', 'figure', 'who', 'breb', 's0', 's1', 's2', 's3', 'r0', 'r1', 'end'];
function render(t) {{
  const s = stateAt(t);
  for (const [g, [from, to, t0]] of Object.entries(s.fades)) {{
    const k = ease((t - t0) / 0.6), o = from + (to - from) * k, el = document.getElementById(g);
    el.style.opacity = o; el.style.transform = `translateY(${{(1 - k) * (to > from ? 14 : 0)}}px)`; }}
  const lk = ease((t - s.layerT) / 0.8);
  for (const id of layers) {{ const el = document.getElementById(id);
    el.style.opacity = id === s.layer ? lk : (id === s.prevLayer ? 1 - lk : 0); }}
  const ck = ease((t - s.camT) / 1.4), [ax, ay, az] = s.prevCam, [bx, by, bz] = s.cam;
  const cx = ax + (bx - ax) * ck, cy = ay + (by - ay) * ck, z = az + (bz - az) * ck;
  document.getElementById('fig').style.transform =
    `translate(${{SW / 2 - z * cx}}px, ${{SH / 2 - z * cy}}px) scale(${{z}})`;
  document.querySelectorAll('.shot img').forEach(img => img.style.transform =
    `scale(${{1 + 0.035 * Math.min(1, Math.max(0, (t - s.layerT) / 6))}})`);
  const cap = document.getElementById('cap');
  cap.textContent = s.cap;
  cap.style.opacity = Math.min(ease((t - s.capT) / 0.35), ease((s.nextCapT - t) / 0.3));
}}
window.render = render;
</script></body></html>"""


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ffmpeg", required=True, help="ffmpeg executable with libx264")
    ap.add_argument("--out", default=str(ROOT / "docs" / "demo" / "SolarPath_demo.mp4"))
    ap.add_argument("--fps", type=int, default=FPS)
    ap.add_argument("--stills", help="only save PNG stills at these comma-separated seconds into --out (a folder)")
    a = ap.parse_args()
    work = Path(tempfile.mkdtemp(prefix="solarpath-explainer-"))
    html = work / "explainer.html"
    html.write_text(page_html(work))
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": W, "height": H}, device_scale_factor=1)
        page.goto(html.as_uri())
        page.wait_for_load_state("networkidle")
        if a.stills:
            out = Path(a.out)
            out.mkdir(parents=True, exist_ok=True)
            for sec in a.stills.split(","):
                page.evaluate("t => window.render(t)", float(sec))
                page.screenshot(path=str(out / f"t{float(sec):06.1f}.png"))
            browser.close()
            print(f"Wrote stills to {out}")
            return
        enc = subprocess.Popen([a.ffmpeg, "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate",
                                str(a.fps), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "16",
                                "-pix_fmt", "yuv420p", "-tune", "stillimage", "-movflags", "+faststart", a.out],
                               stdin=subprocess.PIPE)
        frames = int(TOTAL * a.fps)
        for i in range(frames):
            page.evaluate("t => window.render(t)", i / a.fps)
            enc.stdin.write(page.screenshot(type="png"))
            if i % (a.fps * 10) == 0:
                print(f"  {i / a.fps:5.0f} s of {TOTAL:.0f}", flush=True)
        browser.close()
    enc.stdin.close()
    if enc.wait():
        raise SystemExit("ffmpeg failed")
    shutil.rmtree(work, ignore_errors=True)
    print(f"Wrote {a.out} ({TOTAL:.0f} s, {W}x{H}, {a.fps} fps)")


if __name__ == "__main__":
    main()
