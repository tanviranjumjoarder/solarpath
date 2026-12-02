"""Build the final presentation (docs/presentation/SolarPath_Final_Presentation.pptx).

    pip install python-pptx==1.0.2      # build-time only; not an application dependency
    python tools/build_presentation.py

Figures come from docs/demo/screens (tools/record_demo.py) and docs/presentation/img/architecture.png (the report's
CMP-03 figure). Numbers come from the evidence files listed in each slide's speaker notes.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "presentation" / "SolarPath_Final_Presentation.pptx"
SHOTS = ROOT / "docs" / "demo" / "screens"
IMG = ROOT / "docs" / "presentation" / "img"
REPO = "github.com/tanviranjumjoarder/solarpath"

DARK = RGBColor(0x0F, 0x3D, 0x33)
GREEN = RGBColor(0x0F, 0x5C, 0x4A)
AMBER = RGBColor(0xD9, 0x77, 0x06)
AMBER_SOFT = RGBColor(0xFE, 0xF3, 0xC7)
TINT = RGBColor(0xEE, 0xF6, 0xF2)
INK = RGBColor(0x17, 0x2A, 0x26)
MUTED = RGBColor(0x4A, 0x5C, 0x57)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
RED = RGBColor(0xB4, 0x23, 0x18)
HEAD, BODY = "Cambria", "Calibri"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
W = 13.333


def crop(name: str, box=(232, 31, 1366, 620)) -> str:
    """Working area of a screenshot, without the sidebar, saved next to the deck images."""
    src = SHOTS / name
    out = IMG / f"crop-{name}"
    im = Image.open(src)
    im.crop((box[0], box[1], min(box[2], im.width), min(box[3], im.height))).save(out)
    return str(out)


def text(slide, x, y, w, h, runs, size=16, color=INK, font=BODY, bold=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, spacing=6):
    """runs: a string, or a list of paragraphs; each paragraph a string or a list of (text, {opts})."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    paras = runs if isinstance(runs, list) else [runs]
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(spacing)
        for chunk in (para if isinstance(para, list) else [(para, {})]):
            t, o = chunk if isinstance(chunk, tuple) else (chunk, {})
            r = p.add_run()
            r.text = t
            f = r.font
            f.name = o.get("font", font)
            f.size = Pt(o.get("size", size))
            f.bold = o.get("bold", bold)
            f.italic = o.get("italic", False)
            f.color.rgb = o.get("color", color)
    return tb


def title(slide, t, sub=None, dark=False):
    text(slide, 0.6, 0.45, W - 1.2, 0.8, t, size=34, font=HEAD, bold=True, color=WHITE if dark else DARK)
    if sub:
        text(slide, 0.6, 1.22, W - 1.2, 0.5, sub, size=16, color=RGBColor(0xC8, 0xE0, 0xD6) if dark else MUTED)


def rect(slide, x, y, w, h, fill, line=None, rounded=True):
    s = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE,
                               Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(1)
    if rounded:
        s.adjustments[0] = 0.08
    s.shadow.inherit = False
    return s


def badge(slide, x, y, label, fill=GREEN, size=0.52, fsize=16):
    c = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(size), Inches(size))
    c.fill.solid()
    c.fill.fore_color.rgb = fill
    c.line.fill.background()
    c.shadow.inherit = False
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.size, r.font.bold, r.font.name, r.font.color.rgb = Pt(fsize), True, BODY, WHITE
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE


def picture(slide, path, x, y, w=None, h=None, border=True):
    pic = slide.shapes.add_picture(str(path), Inches(x), Inches(y), Inches(w) if w else None,
                                   Inches(h) if h else None)
    if border:
        pic.line.color.rgb = RGBColor(0xC9, 0xD9, 0xD2)
        pic.line.width = Pt(1)
    return pic


def caption(slide, x, y, w, t):
    text(slide, x, y, w, 0.4, t, size=12, color=MUTED)


def bg(slide, color):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = color


def notes(slide, body, sources):
    slide.notes_slide.notes_text_frame.text = body + "\n\nSources: " + sources


def footer(slide, n, dark=False):
    text(slide, 0.6, 7.02, 8, 0.3, "SolarPath · CEN 4010 Final Project · Tanvir Anjum Joarder", size=10,
         color=RGBColor(0x9F, 0xC2, 0xB5) if dark else MUTED)
    text(slide, W - 1.6, 7.02, 1.0, 0.3, str(n), size=10, align=PP_ALIGN.RIGHT,
         color=RGBColor(0x9F, 0xC2, 0xB5) if dark else MUTED)


def new(dark=False):
    s = prs.slides.add_slide(BLANK)
    bg(s, DARK if dark else WHITE)
    return s


# ----------------------------------------------------------------------------------------------- 1 title
s = new(dark=True)
badge(s, 0.6, 0.9, "SP", fill=AMBER, size=0.8, fsize=22)
text(s, 0.6, 2.0, 11.5, 1.6, "SolarPath", size=60, font=HEAD, bold=True, color=WHITE)
text(s, 0.6, 3.1, 11.5, 1.0, "Evidence readiness review before the final FPL net-metering submission", size=26,
     color=RGBColor(0xC8, 0xE0, 0xD6))
text(s, 0.6, 4.35, 11.5, 1.0, [[("Tanvir Anjum Joarder", {"bold": True, "color": WHITE}), "  ·  Z23981706"],
                               "CEN 4010 Principles of Software Engineering · Final Project · Fall 2026 · Dr Fernando Koch"],
     size=16, color=RGBColor(0xC8, 0xE0, 0xD6))
rect(s, 0.6, 5.65, 12.1, 0.95, RGBColor(0x16, 0x4E, 0x42))
text(s, 0.85, 5.8, 11.7, 0.7, [[("Repository  ", {"bold": True, "color": AMBER_SOFT}), REPO,
                                ("      Demo video  ", {"bold": True, "color": AMBER_SOFT}), "docs/demo/SolarPath_demo.mp4",
                                ("      Report  ", {"bold": True, "color": AMBER_SOFT}), "docs/report/out/"]],
     size=14, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)
notes(s, "Introduce the coordinator's task: decide, before the final FPL submission, whether a solar project's "
         "document package is complete and consistent. SolarPath is a working local application; all data shown is "
         "synthetic, and utility approval stays outside the application.",
      "Final report page 1; README.md")

# ----------------------------------------------------------------------------------------------- 2 problem
s = new()
title(s, "Missed details come back as deficiency returns", "Before FPL step 5, a coordinator cross-checks the package by hand")
stats = [("11,367", "net increase in FPL's customer solar interconnections during 2025 (FPSC year-end counts)"),
         ("8+", "values compared by eye across 5+ documents: account, address, permit, module count, DC size"),
         ("10", "business days FPL may take to send a deficiency notice; the 30-day clock restarts after the fix")]
for i, (big, small) in enumerate(stats):
    x = 0.6 + i * 4.1
    rect(s, x, 2.0, 3.8, 2.6, TINT)
    text(s, x + 0.35, 2.2, 3.2, 1.2, big, size=52, font=HEAD, bold=True, color=GREEN)
    text(s, x + 0.35, 3.4, 3.15, 1.2, small, size=15, color=INK)
rect(s, 0.6, 4.95, 12.1, 1.75, AMBER_SOFT)
text(s, 0.95, 5.12, 11.4, 1.5, [[("Discovery call. ", {"bold": True}),
                                 "A net-metering reviewer and trainer at the Bangladesh Rural Electrification Board: "
                                 "incomplete files and values that disagree between documents are the main cause of "
                                 "returned applications. A pre-check helps only if it shows where each value came from "
                                 "and never approves or rejects anything. Seven questions, September 2026; full record "
                                 "in Supporting Details Table 2. No Florida installer interviewed yet."]], size=16, color=INK)
footer(s, 2)
notes(s, "Walk through the real workflow: the city posts the final inspection, the coordinator gathers five or more "
         "documents and compares values by eye. Each miss becomes an FPL return for deficiencies. Scale: FPL went from "
         "113,082 to 124,449 customer solar systems during 2025, about 45 new packages every working day. FPL does not "
         "publish its return rate. Quote the discovery call: its two conditions became FR-08 (every value keeps its "
         "page) and FR-17 (only a reviewer accepts). Faster review is a goal, not a measured result.",
      "Supporting Details Section 2; FPSC net-metering reports 2024 and 2025 (W15, W16); Rule 25-6.065; FPL net-metering steps")

# ----------------------------------------------------------------------------------------------- 3 value + originality
s = new()
title(s, "A pre-check that cites, never decides", "One combination at one step; six named alternatives are compared, with sources, in Supporting Details Table 4")
cards = [("1", "Every value is a citation", "Each candidate keeps its page and character span. A value not literally "
                                            "on its page becomes Unsupported."),
         ("2", "Rules are versioned data", "14 sourced rules in RP-1.0, changed only by two people. Another utility "
                                           "needs updated rules, mappings and validation."),
         ("3", "Uncertainty stays visible", "Missing, Unreadable, Ambiguous and NeedsConfirmation never turn into "
                                            "Pass. Conflicts keep both sources."),
         ("4", "People keep the decision", "Only a reviewer accepts readiness, through a guard that re-checks "
                                           "everything in one transaction.")]
for i, (n, h, d) in enumerate(cards):
    x, y = 0.6 + (i % 2) * 6.15, 2.0 + (i // 2) * 2.35
    rect(s, x, y, 5.95, 2.1, TINT)
    badge(s, x + 0.3, y + 0.3, n)
    text(s, x + 1.05, y + 0.3, 4.6, 0.5, h, size=20, font=HEAD, bold=True, color=DARK)
    text(s, x + 1.05, y + 0.85, 4.6, 1.2, d, size=15, color=INK)
footer(s, 3)
notes(s, "Stakeholder value: the coordinator sees gaps and owners before submission; the reviewer sees the source "
         "next to every value. Fewer correction cycles is a goal, not a measured result. Originality: Supporting Details Table 4 "
         "compares the city checklist, FPL's own review, SolarAPP+, PowerClerk, Amazon Textract with A2I and Scoop "
         "Solar, each from its own documentation. None is a direct replacement; the combination is what is new.",
      "Supporting Details Section 2, Table 4 (alternatives with sources); registers/rule_pack/RP-1.0.yaml")

# ----------------------------------------------------------------------------------------------- 4 architecture
s = new()
title(s, "Two canonical architectures, one guarded process", "Document Intelligence + Case and Workflow Intelligence, as built")
picture(s, IMG / "architecture.png", 0.6, 1.85, w=8.4)
text(s, 9.35, 1.95, 3.4, 4.9, [
    [("One application. ", {"bold": True}), "The readiness check must run in one database transaction."],
    [("C1–C8 control points ", {"bold": True}), "from Assignment 2, each now a module with tests."],
    [("Rules are plain code. ", {"bold": True}), "Sums and comparisons have to be exact every time."],
    [("AI is optional ", {"bold": True}), "and off by default; it only proposes candidates."],
    [("Business rules live in one layer. ", {"bold": True}), "A test fails if a screen starts deciding."]],
     size=15, spacing=10)
footer(s, 4)
notes(s, "Point to the boxes top to bottom: people, workbench, access control, the services with their control "
         "points, the reader and the optional AI adapter, then the stores. Microservices and a serverless pipeline were "
         "considered and rejected because the readiness guard needs one transaction over documents, decisions and flags. "
         "The one documented deviation is DV-01: the domain imports the database classes.",
      "Supporting Details Section 6, Figure 5, Tables 10-12; docs/decisions.md ADR-01 to ADR-09")

# ----------------------------------------------------------------------------------------------- 5 workflow
s = new()
title(s, "Six steps from upload to an accountable report", "Each step keeps the evidence the next decision needs")
picture(s, IMG / "workflow.png", 0.6, 1.9, w=6.3)
picture(s, ROOT / "docs/demo/screens/detail-queue-table.png", 7.15, 1.9, w=5.55)
text(s, 0.6, 5.0, 6.2, 1.8, [
    [("Closing a task never closes a flag. ", {"bold": True}), "Only new evidence or a reviewer decision does."],
    [("A later change makes readiness Stale ", {"bold": True}), "and sends the project back to the reviewer."]],
     size=15, spacing=10)
text(s, 7.15, 4.85, 5.55, 1.5, [[("The queue shows what needs attention. ", {"bold": True}),
                                 "State, open flags and next action come from the rules, not from someone typing them."]],
     size=15)
footer(s, 5)
notes(s, "This is the ACT-02 workflow, implemented. Step 5 is amber because it is the human decision point. Explain "
         "the queue: states are text, not colour alone, and come from the rules rather than being typed.",
      "Supporting Details Section 5, Figure 2; docs/demo/screens/02-queue.png")

# ----------------------------------------------------------------------------------------------- 6 normal path
s = new()
title(s, "Normal path: decide with the source in view", "DEMO-P01, a complete synthetic package")
picture(s, crop("10-source-viewer.png"), 0.6, 1.9, w=5.95)
caption(s, 0.6, 5.5, 5.95, "Source page: the cited span is highlighted and its literal-support result shown")
picture(s, crop("12-p01-accepted.png"), 6.75, 1.9, w=5.95)
caption(s, 6.75, 5.5, 5.95, "Accepted by reviewer1; flags closed; hashed internal report exported")
text(s, 0.6, 6.05, 12.1, 0.8, "36 required values reviewed with a reason · NeedsConfirmation acknowledged · guard "
                              "re-checks versions, rule pack, reviews and flags at commit · FPL status stays Unknown",
     size=14, color=DARK, bold=True)
footer(s, 6)
notes(s, "Live demo or video at 2:45. Click a value's page link: the highlight proves the value is literally on that "
         "page. Accept values per document with a reason. The accept button is enabled only when the guard's "
         "conditions hold, and the server re-checks them inside the transaction anyway.",
      "docs/demo_script.md; docs/demo/SolarPath_demo.mp4; Supporting Details Section 8, Figures 6-9")

# ----------------------------------------------------------------------------------------------- 7 exception paths
s = new()
title(s, "Exception paths are handled, not hidden", "Recorded in the same walkthrough")
grid = [("04-p05-task-done-flag-open.png", None, "Missing permit (P05): task Done, R-02 still Blocking"),
        ("07-p12-count-and-dc-conflict.png", None, "P12: 22 × 400 W = 8.8 kW vs 8.00 kW; 20 vs 22 modules"),
        ("08-upload-rejected.png", (232, 100, 1366, 620), "Not a PDF: refused with a reason, nothing stored"),
        ("13-p15-stale-after-revision.png", (232, 100, 1366, 620), "P15 after EQS v2: Stale + re-review task")]
for i, (name, box, cap) in enumerate(grid):
    x, y = 0.6 + (i % 2) * 6.15, 1.8 + (i // 2) * 2.62
    path = crop(name, box) if box else SHOTS / name
    im = Image.open(path)
    ratio = im.height / im.width
    w = min(5.95, 2.15 / ratio)
    picture(s, path, x, y, w=w)
    caption(s, x, y + w * ratio + 0.06, 5.95, cap)
footer(s, 7)
notes(s, "Four exception paths: missing evidence, conflicting values plus wrong arithmetic (the Assignment 2 P12 "
         "walkthrough), unsafe input, and a change after acceptance. Not visible in screens but tested in the API: a "
         "coordinator's acceptance attempt is refused and audited; two reviewers accepting at once create exactly one "
         "decision. The trace command prints the P12 reasoning in the terminal.",
      "Supporting Details Section 8, Figures 10-13; docs/demo/trace_DEMO-P12.md")

# ----------------------------------------------------------------------------------------------- 8 validation
s = new()
title(s, "Validation evidence, read from the test output", "Final run, 1 Dec 2026, macOS + Chrome; Linux CI run 46727804900 passed")
stats = [("421", "tests passed", "2 skipped (source cache), 0 failed"),
         ("96.8%", "domain coverage", "80% gate"),
         ("99.2%", "field agreement", "366 of 369 values, synthetic test data"),
         ("0", "false-ready outcomes", "across 6 synthetic test projects"),
         ("12/12", "planted bugs caught", "guard, access, rules, states"),
         ("0.09 s", "p95 upload → candidates", "target 5 s, 30 runs")]
for i, (big, mid, small) in enumerate(stats):
    x, y = 0.6 + (i % 3) * 4.1, 1.95 + (i // 3) * 2.45
    rect(s, x, y, 3.8, 2.15, TINT)
    text(s, x + 0.3, y + 0.18, 3.3, 0.95, big, size=44, font=HEAD, bold=True, color=GREEN)
    text(s, x + 0.3, y + 1.15, 3.3, 0.4, mid, size=17, bold=True, color=INK)
    text(s, x + 0.3, y + 1.55, 3.3, 0.5, small, size=13, color=MUTED)
footer(s, 8)
notes(s, "Every number here is generated: JUnit XML for the tests, the coverage log, evaluation.md for the locked "
         "set (run once, never tuned), planted_bugs.md, performance.md. axe-core found 0 violations on 9 page states. "
         "Coverage shows code was exercised, not that it is correct.",
      "docs/evidence/final_validation.md, final_junit.xml, evaluation.md, planted_bugs.md, performance.md")

# ----------------------------------------------------------------------------------------------- 9 honest
s = new()
title(s, "What did not work, and what remains partial", "Stated plainly in the report's NFR table")
left = [[("1 missed + 1 false flag (P20). ", {"bold": True}),
         "Same R-08 finding: right rule and severity, but it cited the permit alone until the clarification email "
         "arrived. Not tuned away: the acceptance set is locked."],
        [("3 field mismatches (P08). ", {"bold": True}),
         "The page says 9.88 kW; the oracle stores the computed 9.875 kW. The reader records what the page says."],
        [("27 bugs logged and fixed, ", {"bold": True}),
         "each with the test that now guards it. The worst: concurrent writes failed until every transaction began "
         "with BEGIN IMMEDIATE."]]
text(s, 0.6, 1.95, 6.2, 4.8, left, size=15, spacing=12)
rect(s, 7.15, 1.95, 5.55, 3.55, AMBER_SOFT)
text(s, 7.5, 2.15, 5.0, 0.5, "Partly met NFRs", size=20, font=HEAD, bold=True, color=DARK)
text(s, 7.5, 2.75, 5.0, 2.7, [
    [("NFR-07 / NFR-10: ", {"bold": True}), "live Gemini: p95 6.5 s; 77% exact on synthetic"],
    [("NFR-11: ", {"bold": True}), "the P20 source-set difference above"],
    [("NFR-14: ", {"bold": True}), "prompt and model changes logged by hand"],
    [("NFR-18: ", {"bold": True}), "Dockerfile provided, not executed"],
    ["The other 13 are met within the tested prototype scope."]], size=15, spacing=10)
footer(s, 9)
notes(s, "Do not hide the misses. Explain why the evaluation was not re-run after looking at the results. The full "
         "18-row NFR table with evidence is Table 17 in Section 9 of the Supporting Details.",
      "docs/evidence/evaluation_notes.md; docs/bug_log.md; Supporting Details Section 9, Table 17")

# ----------------------------------------------------------------------------------------------- 10 AI
s = new()
title(s, "AI assists; people stay accountable", "Inside the product and in how it was built")
rect(s, 0.6, 1.95, 5.95, 4.75, TINT)
text(s, 0.95, 2.15, 5.3, 0.5, "In the product", size=20, font=HEAD, bold=True, color=DARK)
text(s, 0.95, 2.75, 5.3, 3.9, [
    "Three optional agents: extraction, slot check, explanation drafts",
    "Anthropic, Gemini or OpenAI-compatible (incl. local); off until switch + key",
    "One document per call, no tools, untrusted-data framing",
    "Output must pass schema and literal-support checks",
    "Unknown price stops the call; USD 2.00 cap",
    "Live Gemini: 284 of 369 exact, 0 off-page, 0 false-ready"],
    size=15, spacing=8)
rect(s, 6.75, 1.95, 5.95, 4.75, TINT)
text(s, 7.1, 2.15, 5.3, 0.5, "In development", size=20, font=HEAD, bold=True, color=DARK)
text(s, 7.1, 2.75, 5.3, 3.9, [
    "Claude and ChatGPT drafted code, tests, diagrams and prose",
    "AI never decided requirements, rules, thresholds or guard logic",
    "Every material use logged as accepted, revised or rejected",
    "Rejected: a 12 kW threshold, landscape pages, a 33-class model",
    "CodePath AI110 practice applied: planted bugs, decision trace, model card, offline evaluation"],
     size=15, spacing=8)
footer(s, 10)
notes(s, "Separate AI inside the product from AI used to build it. The 33-class rule-free draft was rejected but "
         "exposed two classes missing from CLS-02. The one live run used Gemini on a free-tier key, budget USD 2.",
      "docs/ai_log.md; docs/model_card.md; docs/codepath_lessons_applied.md; tests/app/test_agents.py")

# ----------------------------------------------------------------------------------------------- 11 planned vs implemented
s = new()
title(s, "Planned versus implemented", "The Assignment 2 design was built; these are the deliberate changes")
rows = [("HTMX partial updates", "Server forms + one small JS file", "Fewer dependencies; works without JS"),
        ("Condition B (GenAI) evaluation", "One live Gemini run + no-network run", "Free-tier key; prompts unchanged"),
        ("Domain imports nothing from db", "Declared deviation DV-01", "A test pins the boundary that matters"),
        ("Deadline monitor service", "Escalations computed on read", "Same behaviour on one machine"),
        ("P12 walkthrough demo", "DEMO-P12 + trace command", "Added in the final pass"),
        ("RP-1.1 (post-A2 self-review)", "Deferred; RP-1.0 tested", "Needs a reviewed release under FR-23")]
tbl = s.shapes.add_table(len(rows) + 1, 3, Inches(0.6), Inches(1.95), Inches(12.1), Inches(4.6)).table
for j, (wd, hd) in enumerate([(3.9, "Assignment 2 plan"), (4.0, "Final prototype"), (4.2, "Why")]):
    tbl.columns[j].width = Inches(wd)
    c = tbl.cell(0, j)
    c.text = hd
for i, r in enumerate(rows, start=1):
    for j, v in enumerate(r):
        tbl.cell(i, j).text = v
for i in range(len(rows) + 1):
    for j in range(3):
        c = tbl.cell(i, j)
        c.fill.solid()
        c.fill.fore_color.rgb = GREEN if i == 0 else (TINT if i % 2 else WHITE)
        for p in c.text_frame.paragraphs:
            for r in p.runs:
                r.font.size, r.font.name = Pt(15), BODY
                r.font.bold = i == 0
                r.font.color.rgb = WHITE if i == 0 else INK
footer(s, 11)
notes(s, "Each change either simplified the prototype without weakening a requirement, or needed something the "
         "course setting does not provide. RP-1.1 was deferred to keep the evaluated baseline: the locked test measured "
         "RP-1.0, so RP-1.1 needs its own evaluation.",
      "Supporting Details Section 7, Table 15; docs/change_log.md")

# ----------------------------------------------------------------------------------------------- 12 limits
s = new()
title(s, "Limitations and next steps", "Honest scope of a bounded course prototype")
text(s, 0.6, 1.95, 6.0, 4.8, [
    [("Synthetic benchmark. ", {"bold": True}), "On 3 public real-format documents the reader found 0 of 10 values, "
     "invented none; with reviewer entry, R-04 caught a real 7.84 vs 8.96 kW mismatch."],
    [("One live AI run. ", {"bold": True}), "Gemini left 20 numbers empty; a computed 19 passed on a scan."],
    [("One discovery call. ", {"bold": True}), "No US installer has used it; time savings are a hypothesis."],
    [("Local deployment. ", {"bold": True}), "No production auth, hosting or Docker run."],
    [("RP-1.0 scope. ", {"bold": True}), "Boca Raton, FPL Tier 1 only."]], size=16, spacing=12)
for i, step in enumerate(["Trial with two US installers on authorized documents; measure review time",
                          "Release RP-1.1 through FR-23 with new acceptance evidence",
                          "Repeat the AI run on more models and real installer packages",
                          "Production authentication and hosting only if a pilot needs them"]):
    y = 1.95 + i * 1.18
    badge(s, 7.0, y + 0.08, str(i + 1), fill=AMBER)
    text(s, 7.75, y + 0.1, 5.0, 1.0, step, size=16, color=INK)
footer(s, 12)
notes(s, "Next steps are ordered by risk: real users and documents first, then the stricter rules, then more AI runs. "
         "The live Gemini run is one model, six synthetic projects and three public documents.",
      "Supporting Details Section 8; docs/evidence/realformat.md; docs/evidence/evaluation_B.md")

# ----------------------------------------------------------------------------------------------- 13 run it
s = new(dark=True)
title(s, "Run it and inspect the evidence", "Three commands, no paid services", dark=True)
rect(s, 0.6, 2.0, 6.3, 2.6, RGBColor(0x16, 0x4E, 0x42))
text(s, 0.95, 2.25, 5.8, 2.2, ["git clone https://" + REPO, "cd solarpath && make setup", "make demo-setup",
                               "make demo-run", "open http://127.0.0.1:8000/ui"],
     size=12, font="Courier New", color=WHITE, spacing=6)
text(s, 7.3, 2.0, 5.4, 4.7, [
    [("Report  ", {"bold": True, "color": AMBER_SOFT}), "docs/report/out/SolarPath_Final_Solution_Design_Report.pdf"],
    [("Video  ", {"bold": True, "color": AMBER_SOFT}), "docs/demo/SolarPath_demo.mp4 (2 min explainer)"],
    [("Evidence  ", {"bold": True, "color": AMBER_SOFT}), "docs/evidence/final_validation.md"],
    [("Traceability  ", {"bold": True, "color": AMBER_SOFT}), "docs/traceability.csv"],
    [("Model card  ", {"bold": True, "color": AMBER_SOFT}), "docs/model_card.md"],
    [("Trace in the terminal  ", {"bold": True, "color": AMBER_SOFT}), "python -m solarpath trace DEMO-P12"]],
     size=14, color=WHITE, spacing=12)
text(s, 0.6, 5.0, 6.3, 1.5, "Demo passwords are generated locally in var/demo/demo_users.txt. All data is synthetic. "
                           "SolarPath never submits, signs or approves anything.", size=14,
     color=RGBColor(0xC8, 0xE0, 0xD6))
footer(s, 13, dark=True)
notes(s, "Run the setup before class and keep the recording ready as a backup. Confirm the repository is visible "
         "to the instructor.",
      "README.md; docs/demo_script.md; docs/FINAL_SUBMISSION.md")

prs.core_properties.title = "SolarPath - Final Presentation"
prs.core_properties.author = "Tanvir Anjum Joarder"
prs.save(OUT)
print(f"Wrote {OUT.relative_to(ROOT)} ({len(prs.slides)} slides)")
