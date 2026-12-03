"""Build the Final Project Solution Design Report (HTML, then PDF through local Chrome).

    PYTHONPATH=src .venv/bin/python tools/build_final_report.py

Test totals, coverage, timings and accessibility counts are read from saved evidence at build time.
Locked evaluation results and historical CI identifiers cite their separate, versioned evidence. Figures are the
PlantUML exports in models/exports and the screenshots recorded by tools/record_demo.py.
"""
from __future__ import annotations

import ast
import html
import json
import re
import statistics
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "report" / "out"
HTML_OUT = OUT_DIR / "SolarPath_Final_Solution_Design_Report.html"
PDF_OUT = OUT_DIR / "SolarPath_Final_Solution_Design_Report.pdf"
SUPPORT_HTML = OUT_DIR / "SolarPath_Supporting_Details.html"
SUPPORT_PDF = OUT_DIR / "SolarPath_Supporting_Details.pdf"
EV = ROOT / "docs" / "evidence"
REPO = "https://github.com/tanviranjumjoarder/solarpath"
VIDEO = f"{REPO}/raw/main/docs/demo/SolarPath_demo.mp4"  # GitHub will not preview large videos; raw plays them
DECK = f"{REPO}/blob/main/docs/presentation/SolarPath_Final_Presentation"
# The GitHub Actions run that tested the code in this report (set after the push; see docs/evidence/final_validation.md).
CI_RUN, CI_SHA = "47174852778", "d9dee2d"
CI_RESULT = "424 passed, 3 skipped, domain coverage 96.71%; Docker image built and demo run"


# ------------------------------------------------------------------------------------------- evidence
def junit() -> dict:
    root = ET.parse(EV / "final_junit.xml").getroot()
    suites = root.findall("testsuite") if root.tag == "testsuites" else [root]
    cases, per_module = {}, {}
    for suite in suites:
        for tc in suite.iter("testcase"):
            status = "skipped" if tc.find("skipped") is not None else \
                "failed" if (tc.find("failure") is not None or tc.find("error") is not None) else "passed"
            cases[tc.get("name")] = status
            mod = tc.get("classname", "").split(".")[-1]
            per_module.setdefault(mod, {"passed": 0, "skipped": 0, "failed": 0})[status] += 1
    tot = {k: sum(m[k] for m in per_module.values()) for k in ("passed", "skipped", "failed")}
    secs = sum(float(s.get("time", 0)) for s in suites)
    return {"cases": cases, "modules": per_module, "total": tot, "seconds": secs}


def coverage() -> str:
    log = (EV / "final_check.log").read_text()
    m = re.search(r"Total coverage: ([\d.]+)%", log)
    return m.group(1) if m else "n/a"


def performance() -> dict:
    text = (EV / "performance.md").read_text()
    rows = re.findall(r"\| (NFR-0[78]) \| [^|]+\| ([\d.]+) s \| ([\d.]+) s \| ([\d.]+) s \|", text)
    return {r[0]: {"median": r[1], "p95": r[2], "max": r[3]} for r in rows}


def accessibility() -> dict:
    d = json.loads((EV / "final_accessibility.json").read_text())
    return {"pages": len(d["results"]), "violations": sum(len(r["violations"]) for r in d["results"]),
            "engine": d["engine"]}


def git_commits() -> int:
    try:
        return int(subprocess.check_output(["git", "rev-list", "--count", "HEAD"], cwd=ROOT, text=True))
    except Exception:
        return 0


def loc(path: str) -> int:
    return sum(len(f.read_text().splitlines()) for f in (ROOT / path).rglob("*.py"))


WORDS = {0: "none", 1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 9: "nine"}


def say(n: int) -> str:
    """Small counts as words in prose."""
    return WORDS.get(n, str(n))


def realformat() -> dict | None:
    """Public real-format documents (tools/evaluate_realformat.py): reader scores and the reviewer-entry flags."""
    f = EV / "realformat.json"
    if not f.exists():
        return None
    res = [r for r in json.loads(f.read_text())["results"] if "skipped" not in r]
    r04 = [fl["message"].split(". Next action")[0] for r in res for fl in r.get("reviewer_entry", {}).get("open_flags", [])
           if fl["rule"] == "R-04"]
    return {"docs": len(res), "labelled": sum(len(r["score"]["fields"]) for r in res),
            "correct": sum(r["score"]["correct"] for r in res),
            "invented": sum(len(r["score"]["unlabelled_values"]) for r in res),
            "unparseable": sum(1 for r in res for u in r["unit_check"] if u["parsed"] == "Unparseable"),
            "r04": r04[0] if r04 else None}


def cond_b() -> dict:
    """Condition B evidence from tools/evaluate_ai.py: the live run if it exists, and the no-network mock."""
    out = {}
    for key, name in (("live", "evaluation_B.json"), ("mock", "evaluation_B_mock.json")):
        f = EV / name
        out[key] = json.loads(f.read_text())["summary"] if f.exists() else None
    return out


def live_ai() -> dict | None:
    """The one live run (tools/run_live_gemini.py): Condition B misses sorted by kind, timing, and the
    real-format documents read by the same model."""
    f, g = EV / "evaluation_B.json", EV / "realformat_live.json"
    if not f.exists():
        return None
    data = json.loads(f.read_text())
    kinds = {"shortened": 0, "empty": 0, "other": 0}
    for proj in data["projects"]:
        for m in proj["fields"]["mismatches"]:
            found, expected = (ast.literal_eval(x) for x in m.split(": ", 1)[1].split(" vs ", 1))
            if found is None:
                kinds["empty"] += 1
            elif str(found).rstrip(".") in str(expected):
                kinds["shortened"] += 1
            else:
                kinds["other"] += 1
    lat = sorted(x for proj in data["projects"] for x in proj["latency_s"])
    out = {**data["summary"], "kinds": kinds, "p95": round(lat[max(0, int(0.95 * len(lat)) - 1)], 1),
           "median": round(statistics.median(lat), 1), "rf": None}
    if g.exists():
        res = {r["id"]: r for r in json.loads(g.read_text())["results"] if "skipped" not in r}
        out["rf"] = {k: {"correct": r["score"]["correct"], "labelled": len(r["score"]["fields"]),
                         "unsupported": len(r["not_on_cited_page"])} for k, r in res.items()}
        out["rf_cost"] = json.loads(g.read_text())["spent_usd"]
    return out


def ai_log_counts() -> dict:
    text = (ROOT / "docs" / "ai_log.md").read_text()
    out = {}
    for word in ("Accepted", "Revised", "Rejected"):
        out[word] = len(re.findall(rf"^\| AI-\d+ \|[^\n]*\| {word}", text, re.M))
    return out


E = {"junit": junit(), "cov": coverage(), "perf": performance(), "a11y": accessibility(),
     "commits": git_commits(), "src_loc": loc("src/solarpath"), "test_loc": loc("tests"),
     "ai": ai_log_counts(), "bugs": len(re.findall(r"^\| BUG-", (ROOT / "docs/bug_log.md").read_text(), re.M))}
T = E["junit"]["total"]


def case_state(name: str) -> str:
    """A test's outcome; a parametrized test passes only if every parameter case passed."""
    hits = [v for k, v in E["junit"]["cases"].items() if k == name or k.startswith(name + "[")]
    if not hits:
        return "missing"
    return "passed" if all(h == "passed" for h in hits) else ("failed" if "failed" in hits else "skipped")


def result(*tests: str) -> str:
    states = [case_state(t) for t in tests]
    if all(s == "passed" for s in states):
        return '<span class="ok">Pass</span>'
    return '<span class="bad">' + ", ".join(sorted(set(states))) + "</span>"


# ------------------------------------------------------------------------------------------- helpers
FIG = {"n": 0}
TAB = {"n": 0}


def esc(s: str) -> str:
    return html.escape(s, quote=False)


CROP_DIR = OUT_DIR / "img"
SHOT_SCALE = 2  # tools/record_demo.py --scale


def crop(src: str, box=(232, 31, 1366, 620)) -> str:
    """Cut a full-window screenshot down to the part a figure needs, so it stays legible."""
    from PIL import Image

    CROP_DIR.mkdir(parents=True, exist_ok=True)
    im = Image.open(ROOT / src)
    k = SHOT_SCALE  # boxes are in page (CSS) pixels; the screenshots are captured at this density
    out = CROP_DIR / Path(src).name
    im.crop((box[0] * k, box[1] * k, min(box[2] * k, im.width), min(box[3] * k, im.height))).save(out)
    return str(out.relative_to(ROOT))


def fig(src: str, caption: str, width: str = "100%", cls: str = "") -> str:
    FIG["n"] += 1
    path = Path(src)
    rel = Path("../../..") / path if not path.is_absolute() else path
    return (f'<figure class="{cls}"><img src="{rel.as_posix()}" style="max-width:{width}" alt="{esc(caption)}">'
            f"<figcaption><b>Figure {FIG['n']}.</b> {caption}</figcaption></figure>")


def pair(a: tuple[str, str], b: tuple[str, str]) -> str:
    return f'<div class="pair">{fig(a[0], a[1])}{fig(b[0], b[1])}</div>'


def table(head: list[str], rows: list[list[str]], caption: str = "", cls: str = "") -> str:
    cap = ""
    if caption:
        TAB["n"] += 1
        cap = f"<caption><b>Table {TAB['n']}.</b> {caption}</caption>"
    th = "".join(f"<th>{h}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{cls}">{cap}<thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>'


def code(s: str) -> str:
    return f"<code>{esc(s)}</code>"


# ------------------------------------------------------------------------------------------- figures
# Hand-laid diagrams. Full-width ones use a 940-unit canvas, half-width ones 470 units, so labels print at 9-10 pt.
_STYLE = """<style>
 .t{font:700 18px Helvetica,Arial,sans-serif;fill:#14231f}.d{font:15px Helvetica,Arial,sans-serif;fill:#3a4a46}
 .w{font:700 14px Helvetica,Arial,sans-serif}.n{font:700 16px Helvetica,Arial,sans-serif;fill:#fff}
 .f{font:14px Menlo,monospace;fill:#0f5c4a}.l{font:italic 14px Helvetica,Arial,sans-serif;fill:#5a6965}
 .lb{font:700 15px Helvetica,Arial,sans-serif;fill:#0f3d33}.s{font:700 17px Helvetica,Arial,sans-serif;fill:#14231f}
 .m{font:15px Helvetica,Arial,sans-serif;fill:#5a6965}
</style>
<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto">
<path d="M0,0 L10,5 L0,10 z" fill="#46564f"/></marker></defs>"""

PERSON = ('#fdf1d8', '#b45309')
SYSTEM = ('#e6f2ee', '#0f5c4a')
GREY = ('#f3f5f4', '#6b7975')
GUARD = ('#dff3e6', '#15803d')
STORE = ('#eaeef3', '#3b4a5c')
AI = ('#f3eefe', '#6d28d9')
OUTSIDE = ('#ffffff', '#1d4ed8')


def _arrow(x1, y1, x2, y2, dashed=False, color="#46564f"):
    dash = ' stroke-dasharray="6 5"' if dashed else ""
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="2"{dash} '
            f'marker-end="url(#a)"/>')


def _line(x1, y1, x2, y2, dashed=False):
    dash = ' stroke-dasharray="6 5"' if dashed else ""
    return f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#46564f" stroke-width="1.8"{dash}/>'


def _box(x, y, w, h, title, lines=(), kind=SYSTEM, dashed=False, mono_first=False, cls="t"):
    fill, line = kind
    dash = ' stroke-dasharray="7 5"' if dashed else ""
    ty = y + (h / 2 + 6 if not lines else 26)
    out = (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{line}" stroke-width="1.6"'
           f'{dash}/><text x="{x + w / 2}" y="{ty}" class="{cls}" text-anchor="middle">{title}</text>')
    for i, ln in enumerate(lines):
        c = "f" if (mono_first and i == 0) else "d"
        out += f'<text x="{x + w / 2}" y="{y + 49 + i * 19}" class="{c}" text-anchor="middle">{ln}</text>'
    return out


def _svg(w, h, label, body):
    return (f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{label}">'
            + _STYLE + body + "</svg>")


# --- Context model (SWE-4): the system boundary, the people and the outside systems
CONTEXT_SVG = _svg(940, 330, "Context model", (
    _box(20, 20, 220, 64, "Coordinator", ["uploads PDFs, assigns tasks"], PERSON)
    + _box(20, 132, 220, 64, "Reviewer", ["decides values, accepts"], PERSON)
    + _box(20, 244, 220, 64, "Maintainer, admin", ["propose, activate rules"], PERSON)
    + '<rect x="330" y="70" width="280" height="190" rx="16" fill="#e6f2ee" stroke="#0f5c4a" stroke-width="2.4"/>'
      '<text x="470" y="140" class="t" text-anchor="middle" style="font-size:24px">SolarPath</text>'
      '<text x="470" y="170" class="d" text-anchor="middle">checks the package</text>'
      '<text x="470" y="192" class="d" text-anchor="middle">and shows the evidence</text>'
      '<text x="470" y="226" class="l" text-anchor="middle">never submits or approves</text>'
    + _arrow(240, 52, 328, 110) + _arrow(240, 164, 328, 164) + _arrow(240, 276, 328, 220)
    + _box(700, 20, 220, 64, "Internal report", ["hashed PDF, for people"], SYSTEM)
    + _arrow(612, 110, 698, 56)
    + _box(700, 124, 220, 82, "FPL and city portals", ["not connected; the", "coordinator submits"], OUTSIDE,
           dashed=True)
    + _box(700, 244, 220, 64, "Optional AI model", ["off by default"], AI, dashed=True)
    + _arrow(698, 276, 612, 232, dashed=True, color="#6d28d9")
))

# --- Interaction model (SWE-4): the six steps with the exception loops
def _step(x, y, n, title, who, detail, kind):
    fill, line = kind
    return (f'<rect x="{x}" y="{y}" width="280" height="96" rx="10" fill="{fill}" stroke="{line}" stroke-width="1.5"/>'
            f'<circle cx="{x + 26}" cy="{y + 28}" r="15" fill="{line}"/><text x="{x + 26}" y="{y + 34}" class="n" '
            f'text-anchor="middle">{n}</text><text x="{x + 52}" y="{y + 34}" class="t">{title}</text>'
            f'<text x="{x + 52}" y="{y + 56}" class="w" fill="{line}">{who}</text>'
            f'<text x="{x + 16}" y="{y + 82}" class="d">{detail}</text>')


WORKFLOW_SVG = _svg(940, 400, "Six steps from upload to internal report", (
    _step(20, 20, 1, "Upload the package", "Coordinator", "PDFs checked, hashed, versioned", PERSON)
    + _step(330, 20, 2, "Read the values", "SolarPath", "every value keeps its page", SYSTEM)
    + _step(640, 20, 3, "Check the rules", "SolarPath", "RP-1.0: 14 sourced rules", SYSTEM)
    + _step(640, 220, 4, "Fix the gaps", "Coordinator", "owner and due date per flag", PERSON)
    + _step(330, 220, 5, "Review and accept", "Reviewer", "guard re-checks everything", PERSON)
    + _step(20, 220, 6, "Keep the report", "SolarPath", "hashed PDF, never changed", SYSTEM)
    + _arrow(300, 68, 328, 68) + _arrow(610, 68, 638, 68) + _arrow(780, 116, 780, 218)
    + '<text x="792" y="158" class="l">missing evidence,</text><text x="792" y="176" class="l">wrong sums,</text>'
      '<text x="792" y="194" class="l">conflicts</text>'
    + '<path d="M640 240 L610 240 L610 170 L470 170 L470 118" fill="none" stroke="#46564f" '
      'stroke-width="1.6" stroke-dasharray="6 5" marker-end="url(#a)"/>'
      '<text x="295" y="160" class="l">new evidence: read and check again</text>'
    + _arrow(640, 268, 612, 268) + _arrow(330, 268, 302, 268)
    + '<path d="M160 316 C160 370, 470 370, 470 318" fill="none" stroke="#46564f" stroke-width="1.6" '
      'stroke-dasharray="6 5" marker-end="url(#a)"/>'
      '<text x="315" y="388" class="l" text-anchor="middle">a document changes later: readiness becomes Stale and '
      'goes back to the reviewer</text>'
))

# --- Structural model (SWE-4): the main domain classes and how they connect
DOMAIN_SVG = _svg(500, 390, "Domain model", (
    _box(150, 10, 170, 48, "Project", kind=SYSTEM)
    + _box(10, 100, 200, 48, "Document version", kind=SYSTEM)
    + _box(260, 100, 200, 48, "Flag", kind=SYSTEM)
    + _box(10, 190, 200, 48, "Value", kind=SYSTEM)
    + _box(260, 190, 200, 48, "Task", kind=PERSON)
    + _box(10, 280, 200, 48, "Review decision", kind=PERSON)
    + _box(260, 280, 200, 60, "Readiness decision", ["and its report"], kind=PERSON)
    + _line(200, 58, 110, 100) + '<text x="122" y="84" class="m">0..*</text>'
    + _line(270, 58, 360, 100) + '<text x="320" y="84" class="m">0..*</text>'
    + _line(110, 148, 110, 190) + '<text x="118" y="176" class="m">0..*</text>'
    + _line(360, 148, 360, 190) + '<text x="368" y="176" class="m">0..*</text>'
    + _line(110, 238, 110, 280) + '<text x="118" y="266" class="m">0..*</text>'
    + _line(320, 34, 484, 34) + _line(484, 34, 484, 310) + _line(484, 310, 460, 310)
    + '<text x="440" y="352" class="m">0..*</text>'
    + _line(210, 124, 260, 124, dashed=True) + '<text x="235" y="118" class="m" text-anchor="middle">cites</text>'
    + '<text x="10" y="372" class="l">amber = written by a person, green = made by SolarPath</text>'
))

# --- Behavioral model (SWE-4): project readiness states (SM-01, simplified)
def _st(x, y, w, label, kind=SYSTEM):
    return _box(x, y, w, 44, label, kind=kind, cls="s")


STATE_SVG = _svg(470, 390, "Project readiness states", (
    _st(150, 10, 170, "Collecting")
    + _st(150, 82, 170, "Processing")
    + _st(150, 154, 170, "Under review")
    + _st(10, 154, 120, "Blocked", kind=('#fdecea', '#b42318'))
    + _st(340, 154, 120, "Out of scope", kind=GREY)
    + _st(150, 226, 170, "Eligible")
    + _st(150, 298, 170, "Accepted", kind=PERSON)
    + _st(340, 298, 120, "Stale", kind=('#fff6e0', '#b45309'))
    + _arrow(235, 54, 235, 80) + _arrow(235, 126, 235, 152) + _arrow(235, 198, 235, 224)
    + _arrow(235, 270, 235, 296)
    + _arrow(148, 170, 132, 170) + _arrow(132, 186, 148, 186)
    + _arrow(322, 176, 338, 176)
    + _arrow(322, 320, 338, 320)
    + '<path d="M400 296 C400 240, 360 210, 322 188" fill="none" stroke="#46564f" stroke-width="2" '
      'marker-end="url(#a)"/>'
    + '<text x="10" y="372" class="l">only the reviewer moves Eligible to Accepted</text>'
))

# --- Solution architecture (SWE-5): layered pattern
def _band(y, h, name, note):
    return (f'<rect x="10" y="{y}" width="740" height="{h}" rx="12" fill="#fafbfb" stroke="#c9d3d0"/>'
            f'<text x="26" y="{y + 30}" class="lb">{name}</text><text x="26" y="{y + 50}" class="m">{note}</text>')


ARCH_SVG = _svg(940, 470, "Layered architecture", (
    _band(10, 104, "Presentation", "what people use")
    + _box(190, 30, 170, 66, "Screens", ["web/ui.py"], GREY, mono_first=True)
    + _box(375, 30, 170, 66, "JSON API", ["web/app.py"], GREY, mono_first=True)
    + _box(560, 30, 170, 66, "Command line", ["__main__.py"], GREY, mono_first=True)
    + _band(126, 210, "Application", "the business rules")
    + _box(190, 146, 540, 48, "Access check on every request: member + role", kind=GUARD)
    + _box(190, 206, 126, 110, "Reader", ["reader.py", "value + page"], SYSTEM, mono_first=True)
    + _box(328, 206, 126, 110, "Rules", ["rules.py", "RP-1.0"], SYSTEM, mono_first=True)
    + _box(466, 206, 126, 110, "Review", ["review.py", "tasks, guard"], PERSON, mono_first=True)
    + _box(604, 206, 126, 110, "Reports", ["reports.py", "hashed PDF"], SYSTEM, mono_first=True)
    + _band(348, 112, "Information", "what is stored")
    + _box(190, 366, 260, 76, "SQLite database", ["values, decisions, audit"], STORE)
    + _box(470, 366, 260, 76, "Files on disk", ["PDFs and reports, write-once"], STORE)
    + _box(775, 206, 155, 110, "Optional AI", ["off by default", "proposes only"], AI, dashed=True)
    + '<path d="M852 316 L852 328 L253 328 L253 318" fill="none" stroke="#6d28d9" stroke-width="2" '
      'stroke-dasharray="6 5" marker-end="url(#a)"/>'
    + _box(775, 30, 155, 66, "FPL, city", ["not connected"], OUTSIDE, dashed=True)
))


# ------------------------------------------------------------------------------------------- content
FRS = [
    ("FR-01", "Record project context; incomplete context stays Collecting and no check passes", "projects.py",
     ["test_boca_raton_mailing_address_is_not_jurisdiction", "test_missing_context_stays_collecting"]),
    ("FR-02", "Server-side membership and role check before any read or change; denials audited", "access.py",
     ["test_non_members_and_anonymous_are_denied_everywhere", "test_denied_requests_create_audit_events"]),
    ("FR-03", "Accept only safe PDFs (signature, unencrypted, ≤10 MiB, ≤20 pages, no JavaScript/launch actions)",
     "pdfcheck.py", ["test_invalid_files_are_rejected_with_a_reason_and_leave_nothing",
                     "test_every_pack_pdf_is_accepted"]),
    ("FR-04", "Store metadata and SHA-256; never modify stored bytes", "documents.py",
     ["test_stored_hash_equals_manifest_and_bytes_are_unchanged", "test_stored_file_is_write_once_and_named_by_hash"]),
    ("FR-05", "Same-hash upload returns the existing version; other projects learn nothing", "documents.py",
     ["test_duplicate_returns_existing_ids_whatever_the_filename",
      "test_same_bytes_in_another_project_is_independent_and_leaks_nothing"]),
    ("FR-06", "A revision appends an immutable version; only the latest is current", "documents.py",
     ["test_revision_appends_a_version_and_keeps_the_old_one"]),
    ("FR-07", "Schema-valid, tagged candidates start Unreviewed; invalid output quarantined whole", "extraction.py",
     ["test_p01_observations_are_schema_valid_unreviewed_and_tagged",
      "test_malformed_provider_output_is_quarantined_whole"]),
    ("FR-08", "A value must occur on its cited page and span, else Unsupported", "extraction.py",
     ["test_wrong_page_and_wrong_span_are_unsupported", "test_every_reader_observation_passes_literal_support"]),
    ("FR-09", "Missing, Unreadable, Ambiguous, Unsupported stay distinct; manual entry offered", "extraction.py",
     ["test_unreadable_scan_is_unreadable_and_offers_manual_entry",
      "test_ambiguous_date_stays_ambiguous_and_missing_is_never_zero"]),
    ("FR-10", "W↔kW only; kWh rejected for power; DC = count × W / 1000, unrounded", "units.py",
     ["test_energy_units_are_rejected_where_power_is_required", "test_p12_style_arithmetic_is_exact"]),
    ("FR-11", "Select the active pack by context; unknown → Unresolved, mismatch → OutOfScope", "rules.py",
     ["test_unknown_context_is_unresolved_and_collecting", "test_tier1_boundary_gross_power_rating_is_not_rounded"]),
    ("FR-12", "Apply R-02 to R-10, R-14 with sources; interpretation rules only NeedsConfirmation", "rules.py",
     ["test_flags_equal_the_oracle_on_dev_and_validation",
      "test_r14_sts_not_approved_is_needs_confirmation_never_blocking"]),
    ("FR-13", "One conflict flag links every disagreeing source; no winner chosen", "rules.py",
     ["test_conflict_flag_links_both_sources_and_picks_no_winner"]),
    ("FR-14", "Reviewer accepts, rejects, corrects or enters with reason and source; append-only", "review.py",
     ["test_correction_needs_reason_and_source_and_is_appended", "test_rerun_never_overwrites_a_decision"]),
    ("FR-15", "Re-run rules after any change; a flag closes only when its rule passes", "review.py",
     ["test_closing_a_task_never_closes_a_flag_but_the_late_document_does"]),
    ("FR-16", "Every blocking flag gets owner and due date; unowned and overdue escalate", "review.py",
     ["test_unassigned_then_overdue_with_the_injected_clock", "test_tasks_sorted_by_due_date_across_projects"]),
    ("FR-17", "Only a reviewer accepts readiness, in one transaction that re-checks everything", "review.py",
     ["test_two_reviewers_accepting_at_once_create_exactly_one_decision",
      "test_coordinator_cannot_accept_and_the_attempt_is_audited",
      "test_stale_expected_versions_are_refused_after_a_revision"]),
    ("FR-18", "Export an immutable, hashed, internal-only report", "reports.py",
     ["test_acceptance_exports_an_immutable_internal_only_report"]),
    ("FR-19", "A change marks readiness Stale; old reports stay byte-identical", "review.py, states.py",
     ["test_revision_makes_readiness_stale_and_keeps_the_old_report_byte_identical",
      "test_context_change_also_makes_readiness_stale"]),
    ("FR-20", "Bounded retry; resume under the same job ID; no duplicates", "worker.py",
     ["test_two_timeouts_end_failed_with_manual_review_offered",
      "test_interrupted_job_resumes_under_the_same_id_without_duplicates"]),
    ("FR-21", "Audit every significant action without secrets or document text", "audit.py",
     ["test_ordered_events_for_upload_revision_and_refusal", "test_audit_has_no_secrets_or_document_text"]),
    ("FR-22", "External milestones need a source; readiness never changes them", "review.py",
     ["test_internal_acceptance_leaves_external_milestones_unknown",
      "test_milestone_needs_a_source_document_and_date"]),
    ("FR-23", "Maintainer proposes a sourced pack; a different administrator activates", "rulepacks.py",
     ["test_proposal_needs_maintainer_and_a_different_admin_activates",
      "test_conflicting_notice_of_commencement_rule_cannot_be_activated"]),
    ("FR-24", "Filter authorized projects by status, owner, flag, due date, processing", "review.py",
     ["test_queue_filters_return_only_the_users_expected_projects"]),
    ("FR-25", "AI explanation drafts cite only rule text and values; enter the report only when approved",
     "explain.py", ["test_ai_draft_is_labeled_cites_only_source_values_and_enters_the_report_only_when_approved",
                    "test_template_is_used_when_ai_is_off_and_approved_text_is_in_the_report"]),
]



def svg_fig(svg: str, caption: str, cls: str = "svg") -> str:
    FIG["n"] += 1
    return f'<figure class="{cls}">{svg}<figcaption><b>Figure {FIG["n"]}.</b> {caption}</figcaption></figure>'


def shot(name: str, caption: str, width: str = "100%") -> str:
    return fig(f"docs/demo/screens/{name}", caption, width=width)


TEXT_PX = 700  # printable width of a Letter page with 0.6 in margins, in CSS pixels


def tight(name: str, box: tuple[int, int, int, int], caption: str, scale: float = 0.9) -> str:
    """A screenshot cropped to its content and printed near its native size, so its text stays readable."""
    width = min(100, round((box[2] - box[0]) * scale / TEXT_PX * 100))
    return fig(crop(f"docs/demo/screens/{name}", box), caption, width=f"{width}%")


LIVE = live_ai()


def live_text(short: bool = False) -> str:
    """One paragraph on the live Gemini run, written from the evidence files."""
    L = LIVE
    k, rf = L["kinds"], L["rf"] or {}
    miss = L["field_exact_match"][1] - L["field_exact_match"][0]
    rf1, rf2 = rf.get("RF1"), rf.get("RF2")
    text = (f"<b>Live AI evaluation.</b> On 1 December 2026 I ran Google’s {L['model']} once, with prompts and rules "
            f"unchanged, on the six locked projects ({L['ai_calls']} calls; USD {float(L['cost_usd']):.3f} at list price, "
            f"free tier). It matched {L['field_exact_match'][0]} of {L['field_exact_match'][1]} values exactly "
            f"(rule-based reader: 366). Of the {miss} misses, {k['shortened']} dropped a qualifier or full stop "
            f"(“SYNMOD” for “SYNMOD (fictional)”), {k['empty']} left a count or kW value empty, and {k['other']} kept "
            f"the printed 9.88 kW. No value cited a page it was not on, "
            + ("no project was" if not L["false_ready"] else f"{say(L['false_ready'])} projects were")
            + f" wrongly marked ready, and {say(L['call_outcomes'].get('http_error', 0))} HTTP errors succeeded on the "
            "worker’s second try. ")
    if rf1 and rf2:
        text += (f"On the public plan set it read {rf1['correct']} of {rf1['labelled']} labelled values (rule-based: 0). "
                 f"On the scanned diagram the source check marked {say(rf2['unsupported'])} values Unsupported, but a "
                 "module total of 19, added up from strings of 10 and 9, passed because “19” appears in a date on the "
                 "page; reviewer acceptance remains the control. ")
    if not short:
        text += (f"Upload-to-values time was median {L['median']} s and p95 {L['p95']} s with calls spaced 5 s apart "
                 "for the free tier. One model and six synthetic projects do not establish production accuracy.")
    return text


def h2(num: int, title: str) -> str:
    return f'<h2><span class="num">{num}</span>{title}</h2>'


def build_detailed_html() -> str:
    perf, a11y, ai = E["perf"], E["a11y"], E["ai"]
    b = cond_b()
    if b["live"] and LIVE:
        ai_eval = (f"<p>{live_text()} {code('tools/run_live_gemini.py')} reproduces the run; every miss is listed in "
                   "docs/evidence/evaluation_B.md and docs/evidence/realformat_live.md.</p>")
    else:
        M = b["mock"]
        ai_eval = ("<p><b>AI evaluation.</b> The AI reader has not run against a live model, because that needs a provider "
                   f"key (Anthropic, Gemini or an OpenAI-compatible endpoint). {code('tools/evaluate_ai.py --live')} is ready to run it once on the six locked test "
                   "projects, through the same checks and scoring as the rule-based reader, with a spending cap. "
                   + (f"Its no-network run feeds the AI path a reader that adds one invented value to each document: "
                      f"all {M['not_on_cited_page']} invented values were marked Unsupported and "
                      f"{M['false_ready']} of {len(M['projects_run'])} projects were wrongly marked ready "
                      "(docs/evidence/evaluation_B_mock.md). This tests the controls, not the model's accuracy.</p>"
                      if M else "</p>"))
    fr_pass = sum(all(case_state(t) == "passed" for t in ts) for _, _, _, ts in FRS)
    s = []
    add = s.append

    # ---------------------------------------------------------------- cover
    add(f"""
<section class="cover">
  <div class="band">
    <p class="kicker">CEN 5035-001 / CEN 4010-001: Software Engineering · Final Project Report</p>
    <h1>SolarPath</h1>
    <p class="sub">Checking a solar project's documents before the final FPL net-metering submission</p>
  </div>
  <p class="who"><b>Tanvir Anjum Joarder</b> · Z23981706 · tjoarder2026@fau.edu<br>
  Fall 2026 · Instructor: Dr Fernando Koch · 30 November 2026</p>
  <div class="stats">
    <div><b>{T['passed']}</b><span>automated tests pass</span></div>
    <div><b>{fr_pass} / {len(FRS)}</b><span>functional requirements pass</span></div>
    <div><b>99.2%</b><span>field agreement on synthetic test data (366 of 369 values)</span></div>
    <div><b>0</b><span>false-ready outcomes across 6 synthetic test projects</span></div>
  </div>
  <table class="links">
    <tr><th>Repository</th><td><a href="{REPO}">{REPO.replace('https://', '')}</a></td></tr>
    <tr><th>Demo video</th><td><a href="{VIDEO}">docs/demo/SolarPath_demo.mp4</a> (1 min 59 s explainer; full walkthrough 8 min 46 s)</td></tr>
    <tr><th>Presentation</th><td><a href="{DECK}.pptx">SolarPath_Final_Presentation.pptx</a> ·
      <a href="{DECK}.pdf">PDF</a></td></tr>
    <tr><th>Run it online</th><td><a href="https://codespaces.new/tanviranjumjoarder/solarpath?quickstart=1">Open in GitHub Codespaces</a>: the demo starts by itself
      (<a href="{REPO}/blob/main/docs/DEMO_ONLINE.md">DEMO_ONLINE.md</a>)</td></tr>
    <tr><th>Demo sign-ins</th><td>coordinator1, coordinator2, reviewer1, maintainer1, admin1; password {code('solarpath')} for every
      demo user (synthetic demo only)</td></tr>
    <tr><th>Run it locally</th><td>{code('make setup')} → {code('make demo-setup')} → {code('make demo-run')}, then open
      http://127.0.0.1:8000/ui</td></tr>
  </table>
""")

    # ---------------------------------------------------------------- 1 summary
    add(h2(1, "Summary"))
    add("""
<p>SolarPath checks solar-installation documents before the final FPL submission, helping coordinators find missing or conflicting evidence before it causes another review round.</p>
<p>It links extracted values to source pages, applies 14 rules and assigns follow-up owners and due dates. A human reviewer decides internal readiness; SolarPath never submits to FPL.</p>
<p>The Final Project implements the Assignments 1–2 design with tests and a recorded demo. All 25 functional requirements pass their mapped tests. Of 18 quality requirements, 15 are met within the tested scope and three are partial: live-AI timing, reading accuracy on real documents, and a locked-test discrepancy (Table 17).</p>

</section>""")

    # ---------------------------------------------------------------- 2 problem
    add(h2(2, "Problem and Discovery"))
    add("""
<h3>What happens today, step by step</h3>
<p>Before FPL connects a home solar system, someone must check that its papers are complete and consistent. For a Tier 1 job in Boca Raton:</p>
<ol class="steps">
<li>The homeowner wants solar but rarely knows the technical details: the module model, module count, ratings or inverter output.</li>
<li>The installer does the technical work: equipment, design, city permit and inspection, and the FPL application, which the homeowner signs. In short, the installer guides the homeowner through the whole process.</li>
<li>After the city’s final inspection, the installer’s coordinator gathers five documents: the application summary, equipment summary, system information sheet, permit record and handoff notes, from email, shared folders and city-portal screenshots.</li>
<li>The coordinator compares at least eight values by hand, including account, address, permit and module count. In test project P12, two documents disagree: 20 versus 22 modules.</li>
<li>A missing permit or a value that does not add up gets the application returned “for deficiencies” under Rule 25-6.065, with up to 10 business days for the notice [1, 3].</li>
<li>Each return restarts FPL’s review, and the system stays off until FPL approves [1, 3].</li>
<li>FPL’s customer solar connections rose from 113,082 to 124,449 in 2025, a net 11,367 or about 45 per working day [6, 7], so each avoidable return also adds to FPL’s workload. These are year-end counts, not applications; FPL’s return rate is not published.</li>
</ol>
<p>SolarPath is built for installers and is intended to be used in the installer’s office before submission. Today, a package with a gap is submitted, waits for FPL’s decision and comes back. It is then corrected, resubmitted and waits for a new review from the beginning, so the homeowner waits through two or more review rounds. SolarPath finds these gaps before submission, so mostly corrected packages reach FPL. This could reduce avoidable review rounds for homeowners and repeat work for FPL. The time saved has not been measured yet, and installer interviews are planned (Section 11). Table 1 shows who does what.</p>
<h3>Who is involved</h3>
""")
    add(table(["Person", "What they do", "What they need", "What only they decide"], [
        ["Homeowner (FPL customer)", "Signs the FPL application; supplies a missing paper on request; no login",
         "A clear request with a due date", "Whether to go solar"],
        ["Coordinator (installer)", "Uploads the papers, fixes what is flagged, then submits through FPL’s own process",
         "See what is missing, where each value came from, who acts next", "When to submit"],
        ["Reviewer (installer)", "A second staff member: checks each value against its page and accepts",
         "The source page next to every value", "Each value, and whether the package is ready"],
        ["Rule maintainer and admin", "Keep the rules current", "Rules with their sources and versions",
         "Which rule set is active"],
        ["Field crew and city", "Supply a missing paper on request; no login", "A clear request with a due date",
         "Their own facts"],
        ["FPL", "Reviews the submitted application, outside SolarPath", "A complete, consistent package",
         "Approval and permission to operate"],
    ], "The people around the package"))
    add("""
<h3>Discovery</h3>
<p>In September 2026, I interviewed an Assistant General Manager (Member Service) at the Bangladesh Rural Electrification Board who reviews net-metering files and trains staff. Table 2 links seven questions and paraphrased answers to requirements; his name is withheld.</p>
""")
    add(table(["Question", "What I heard (paraphrased)", "What it became"], [
        ["1. Walk me through an application. What do you check?", "Account details, capacity, panel and inverter data, "
         "then a site inspection. He signs off before the connection is authorized.", "A final document check before "
         "an authorization step; FR-01, FR-04"],
        ["2. What most often sends a file back?", "Missing papers, and values that disagree between documents: capacity, "
         "module or inverter counts and ratings.", "Rules R-02, R-04, R-05, R-11"],
        ["3. How do you check the numbers today?", "By hand. Experienced staff catch mismatches; new staff often miss "
         "them.", "Sums and comparisons are fixed rules, not AI; FR-10, FR-13"],
        ["4. How are problems tracked?", "A note goes back to the vendor. Corrected copies return later, and tracking "
         "versions and who still owes a document is manual.", "Versions, owners, due dates, re-check on every new "
         "version; FR-06, FR-15, FR-16, FR-19"],
        ["5. What do your trainees find hardest?", "Knowing which clause applies, and keeping up when the guideline "
         "changes.", "Rules cite their source and have versions; FR-11, FR-23"],
        ["6. Would a pre-check help? What must it not do?", "Yes, if it shows where each value came from. It must not "
         "approve or reject, and consumer data must stay protected.", "FR-08, FR-17, NFR-01"],
        ["7. Is this problem only in Bangladesh?", "No. Wherever net metering needs utility approval there is a similar "
         "document review.", "One engine with a rule set per utility; FR-11"],
    ], "Discovery record (source D1 in the register; notes paraphrased)"))
    add("""
<p>The interview concerns utility review in Bangladesh. The interview identified similar review problems; FPL-specific requirements were established separately. Both utilities approve customer-owned rooftop solar under net metering and check similar facts before connection (complete documents, a size within the limit, counts and ratings that agree, and an inspection), and FPL also returns incomplete applications for deficiencies [1–3]. BREB’s forms and limits do not carry over, so SolarPath’s limits and document lists come only from FPL, Florida and Boca Raton sources. My work as Assistant General Manager (IT) at a Palli Bidyut Samity exposed similar delays. Florida evidence comes from published sources [1–5]; eleven of 14 rules cite FPL, Rule 25-6.065 or Boca Raton. Table 3 separates evidence from assumptions.</p>
""")
    add(table(["Claim", "Evidence", "Status"], [
        ["Missing and mismatched documents cause returned files", "The discovery call; FPL returns applications "
         "\"for deficiencies\" [1, 3]", "Confirmed for the reviewer's side"],
        ["Which documents and values the FPL package needs", "FPL steps and Tier 1 agreement, Boca Raton checklists "
         "[1, 2, 4]", "From public sources"],
        ["Scale of connected systems, not annual package volume", "FPL year-end interconnection counts [6, 7]", "Measured stock; application count unknown"],
        ["How a Florida coordinator checks a package today, and how long it takes", "No interview yet", "Assumption"],
        ["How often FPL returns a package", "Not published", "Unknown"],
        ["Whether SolarPath saves time", "No user test", "Not shown"],
    ], "What is confirmed and what is assumed for Florida"))
    add("""
<h3>What should get better</h3>
<p>Six goals guide the design: G-01 find missing documents; G-02 resolve disagreements while retaining sources; G-03 assign owners and deadlines; G-04 protect data and human authority; G-05 preserve correctness after changes; G-06 reduce repeated work without lowering quality.</p>
<h3>Other options, and why SolarPath is different</h3>
""")
    add(table(["Option", "What its own documentation shows", "Where it stops for this check"], [
        ["Boca Raton permit checklist, or a spreadsheet [4]", "Lists the documents and items that must be present",
         "A person ticks items; nothing links a value to the page it came from"],
        ["FPL's own review [1, 3]", "The official check of the application", "Runs after submission, so a gap already "
         "costs a deficiency notice and another review round"],
        ["SolarAPP+, US DOE [5]", "Automated permit review for code-compliant home systems", "Serves the city's permit "
         "step, before the utility package"],
        ["PowerClerk, Clean Power Research [9]", "Used by more than 85 utilities to take in and route interconnection "
         "applications with rules-driven workflows", "Runs on the utility side; its product page does not claim to "
         "compare values across documents"],
        ["Amazon Textract with Amazon A2I [10]", "Extracts key-value pairs and sends low-confidence results to a person "
         "for review", "General tool with no FPL rules or cross-document checks built in; A2I is closed to new "
         "customers"],
        ["Installer project software, e.g. Scoop Solar [11]", "Project stages with owners, checklists and gates",
         "Its site describes workflow checks, not reading documents or comparing their values"],
    ], "Other ways to do this work (product pages read 30 November 2026)"))
    add("""
<p>SolarPath combines source-linked values, cross-document and arithmetic checks, versioned rules, guarded human acceptance and re-review after changes. The alternatives cover parts of this workflow at scales not tested here. Another utility would require new rules, document mappings and validation.</p>
<h3>Risks and how they are controlled</h3>
""")
    add(table(["Risk", "Control in SolarPath"], [
        ["A wrong value is accepted", "The value is shown next to its page. A reviewer must decide every required value."],
        ["An AI model invents a value", "AI is off by default. A value that is not on its page is marked Unsupported."],
        ["Someone sees another customer's data", "Every request checks project membership and role."],
        ["People treat 'ready' as FPL approval", "Reports say 'internal review only'. Internal readiness never sets FPL approval; external updates need a source."],
        ["A document changes after approval", "Readiness becomes Stale and goes back to the reviewer."],
    ], "Main risks and how they are controlled"))

    # ---------------------------------------------------------------- 3 boundary
    add(h2(3, "Product Boundary"))
    add(table(["Boundary question", "Answer"], [
        ["Capability: what outcome?", "A reviewed, internal decision that the package is complete and consistent, with a "
                                      "report that shows the evidence."],
        ["Scope: what is inside?", "Coordinator, reviewer, rule maintainer and admin. Five document types plus "
                                   "clarification emails. One step: after the city's final inspection, before the FPL "
                                   "submission. Boca Raton and FPL Tier 1 only."],
        ["Authority: what stays with people?", "Every value decision, the readiness decision, rule changes and the FPL "
                                               "submission."],
        ["Evidence: how can you see the boundary?", "Every report says 'internal review only'. FPL and city fields start "
                                                    "Unknown until a person records sourced evidence. Internal acceptance never changes those fields; no code submits to FPL or grants external approval."],
    ], "The product boundary"))
    add(svg_fig(CONTEXT_SVG, "Context model. SolarPath sits between the people and the outside systems. It is not "
                             "connected to FPL or the city. The AI model (Anthropic, Gemini or OpenAI-compatible) is optional and off."))

    # ---------------------------------------------------------------- 4 requirements
    add(h2(4, "Requirements"))
    add("""
<p>The Final Project retains Assignment 1 requirement IDs, linking discovery, implementation and tests across five requirement types.</p>
""")
    add(table(["Type", "Count", "Example"], [
        ["User requirements (UR)", "9", "UR-02: \"Before trusting a value, I can see the exact page it came from.\""],
        ["Functional (FR)", "25", "FR-08: a value must appear on the page it cites, or it is marked Unsupported."],
        ["Non-functional (NFR)", "18", "NFR-07: values appear within 5 seconds of upload, 95% of the time."],
        ["AI requirements (AIR)", "9", "AIR-04: the AI has no tools. It cannot change data or mark anything ready."],
        ["Constraints (CON)", "7", "CON-04: internal review only. No submission, signature or certification."],
    ], "The requirements baseline (registers/requirements.yaml)"))
    add("""
<p>Table 8 connects Assignment 2 validation questions to tests. Appendix A lists all 25 functional requirements; full mappings are in docs/traceability.csv.</p>
""")
    add(table(["Requirement", "Validation question", "Test", "Result"], [
        ["FR-08", "Can a value with a wrong page reach the report?", "Wrong page and wrong span are marked Unsupported",
         result("test_wrong_page_and_wrong_span_are_unsupported")],
        ["FR-15", "Can closing a task hide a missing document?", "Closing a task never closes a flag; the late document "
                                                                 "does", result("test_closing_a_task_never_closes_a_flag_but_the_late_document_does")],
        ["FR-17", "Can a wrong role or two people at once make a project ready?", "Coordinator is refused; two reviewers "
                                                                                  "create one decision",
         result("test_coordinator_cannot_accept_and_the_attempt_is_audited",
                "test_two_reviewers_accepting_at_once_create_exactly_one_decision")],
        ["NFR-07", "Are values ready fast enough?", "30 timed uploads",
         f'<span class="ok nw">p95 {perf["NFR-07"]["p95"]} s</span>'],
    ], "From requirement to test"))
    add("<p>The acceptance cases cover the normal path and each exception path. Each one is a demo project, so it can be "
        "seen in the running prototype (Section 8).</p>")
    add(table(["Case", "Demo project", "Expected", "Observed"], [
        ["Complete package (normal)", "P01", "Reviewer can accept after review", "Accepted, report exported"],
        ["Missing document", "P05", "Blocked until the document arrives", "As expected"],
        ["Values that disagree", "P09, P12", "One flag with both sources, no winner", "As expected"],
        ["Wrong arithmetic", "P12", "22 × 400 W = 8.8 kW, not the stated 8.00 kW", "Flagged by rule R-04"],
        ["Unclear rule", "P22", "Reviewer must confirm before acceptance", "Needs confirmation; test passes"],
        ["Change after acceptance", "P15", "Readiness becomes Stale", "Stale; old report unchanged"],
        ["Unsafe file", "any", "Refused with a reason; nothing stored", "As expected"],
    ], "Acceptance cases: normal and exception paths"))

    # ---------------------------------------------------------------- 5 models
    add(h2(5, "System Models"))
    add("""
<p>The 20 UML models in models/ cover context, interaction, structure and behaviour. Figures 1–4 simplify the implemented system; Figure 2 includes corrections and re-review after changes.</p>
""")
    add(svg_fig(WORKFLOW_SVG, "Interaction model. Amber steps belong to people, green steps are done by SolarPath. A flag "
                              "stays open until the evidence fixes it; closing a task does not close it."))
    add("<p>Figure 3 is the structural model: the main classes and how they connect. Figure 4 is the behavioral model: the "
        "states a project moves through.</p>")
    add('<div class="pair">'
        + svg_fig(DOMAIN_SVG, "Structural model (from CLS-01 and CLS-02). Multiplicities show child records per parent; a new project or document may have none yet.", cls="svg half")
        + svg_fig(STATE_SVG, "Behavioral model (from SM-01). Main transitions only; self-loops are omitted. Correcting out-of-scope context returns to Collecting; changed evidence can return Eligible to Under review.", cls="svg half") + "</div>")
    add("""
<p><b>Consistency review.</b> Tests compare modeled transitions and dependencies; separate tests cover runtime behaviour. Review added FlagAck and ExplanationDraft. DV-01 records direct database-class imports by domain logic. These checks do not prove all paths correct.</p>
""")

    # ---------------------------------------------------------------- 6 architecture
    add(h2(6, "Solution Architecture")
        + "<p>I designed the architecture in six steps. Table 10 gives my answer to each step.</p>")
    add(table(["Step", "Question", "SolarPath"], [
        ["1. Understand requirements", "What must it do, and under what limits?", "Check five PDFs against 14 rules, "
                                                                                  "keep sources, protect data, leave "
                                                                                  "the decision to a reviewer, run on "
                                                                                  "one computer with no paid services."],
        ["2. Key responsibilities", "What must stay separate?", "Reading values, checking rules, human review and "
                                                                "reporting. Access control is separate from all of them."],
        ["3. Major components", "Which part owns each job?", "Reader, Rules, Review (with tasks and the readiness "
                                                             "guard) and Reports, plus the stores (Figure 5)."],
        ["4. Architectural pattern", "Which pattern fits?", "Layered: Presentation, Application and Information "
                                                            "(Table 11)."],
        ["5. Interactions", "How do the parts talk?", "A JSON API. Reading a PDF runs as a background job; everything "
                                                      "else answers at once (Table 12)."],
        ["6. Infrastructure", "Where does it run?", "One computer, Python 3.12, SQLite and files in var/, address "
                                                    "127.0.0.1. GitHub Actions runs the tests on every push."],
    ], "The six design steps"))
    add(table(["Pattern", "Used?", "Reason"], [
        ["Layered", "Chosen", "Keeps screens, rules and stored data apart. The readiness check can run in one database "
                              "transaction."],
        ["Model–View–Controller", "Inside the top layer", "Screens are the views, routes are the controllers, database "
                                                          "records are the models."],
        ["Client–server", "Yes, simply", "The browser is the client. One local server enforces every rule."],
        ["Event-driven", "For one job", "An upload adds a background reading job. Everything else needs an answer at once."],
        ["Microservices", "No", "It would split the data that the readiness check must read in one step. No gain on one "
                                "machine."],
    ], "Architectural patterns compared"))
    add(svg_fig(ARCH_SVG, "Solution architecture: the layered pattern. Every request passes the access check before it "
                          "reaches the rules. The AI model (Anthropic, Gemini or OpenAI-compatible) is outside the core and off."))
    add("""
<p><b>Canonical architecture.</b> Document Intelligence supplies extraction, human review and reporting; Case and Workflow Intelligence supplies cases, owned tasks, deadlines and audit history. Fixed rules keep arithmetic exact, and reports use reviewed values to avoid unverified generated claims.</p>
<p><b>Rule changes (ADR-07).</b> Rule packs store applicability, sources and reasons; executable checks remain Python code. Logic changes need a reviewed, validated code release plus maintainer/admin activation. Editing rule text alone cannot change behaviour.</p>
""")
    add(table(["Interface", "Call", "How it answers", "If something is wrong"], [
        ["Upload a document", "POST /projects/{id}/documents", "At once; reading runs in the background",
         "Refused with a reason, nothing stored"],
        ["Decide a value", "POST …/observations/{oid}/decisions", "At once", "Needs a reason; a coordinator gets 403"],
        ["Accept readiness", "POST …/readiness/accept", "At once, in one transaction", "409 with the list of reasons"],
        ["Get the report", "GET …/reports/{rid}/file", "At once", "Project members only"],
        ["See the queue", "GET /queue", "At once", "Shows only your own projects"],
    ], "Main interfaces"))

    # ---------------------------------------------------------------- 7 process
    add(h2(7, "Process and Implementation")
        + "<p>I combined parts of several process models, recorded as decision ADR-05.</p>")
    add(table(["Process model", "How I used it"], [
        ["Plan-driven (Waterfall)", "Requirements, models and architecture were fixed in Assignments 1 and 2 before any "
                                    "code."],
        ["Incremental", "Four increments. Each one added a working part and passed its tests before the next began."],
        ["Extreme Programming (XP)", "Tests written first for the guard, access, rules and units. Tests run on every push."],
        ["Lean", "A Kanban board with one item in progress, and a bug log."],
        ["Agile / Scrum", "Not used. I worked alone, so there was no sprint team."],
    ], "Process model fit"))
    add(table(["Increment", "What it added", "Tests passing"], [
        ["A. Evidence intake", "Login, projects, safe upload, versions, audit", "44"],
        ["B. Reading values", "Reader, source check, units, background worker", "228"],
        ["C. Review and follow-up", "Rules, flags, decisions, tasks, readiness guard, queue", "292"],
        ["D. Reports and change", "Reports, Stale state, rule-set control, backup", "313"],
        ["Screens and hardening", "Web screens, optional AI behind a switch, CI, evaluation", "371"],
        ["Final", "Trace command, P12 demo, recorded demo, speed test", str(T['passed'])],
    ], "Delivery workflow"))
    add("""
<p><b>Controlled change.</b> docs/change_log.md records impacts and re-testing; docs/decisions.md records ADR-01–09. A maintainer proposes rule packs and a different administrator activates them. The six locked evaluation projects were not used for tuning.</p>
<p>Table 15 records departures from the Assignment 2 plan and their reasons.</p>
""")
    add(table(["Assignment 2 plan", "What I built", "Why"], [
        ["HTMX for page updates", "Plain forms and one small script", "Fewer parts, and everything works with the keyboard"],
        ["Test the AI extractor live", "Built; one live Gemini run", "Free-tier key; other providers tested offline"],
        ["A separate deadline service", "Overdue items worked out when the queue loads", "Same result on one machine; "
                                                                                       "easy to test"],
        ["Business logic never reads the database layer", "It does (deviation DV-01)", "Extra wrapper code added "
                                                                                      "nothing at this size"],
        ["Five document types", "Five, plus clarification emails", "The test data has emails that fix flags"],
        ["Stricter rule set RP-1.1 (my own later review)", "Deferred; RP-1.0 tested", "Kept the evaluated baseline: the "
         "locked test measured RP-1.0, so RP-1.1 needs its own evaluation"],
    ], "Planned versus built"))

    # ---------------------------------------------------------------- 8 prototype
    add(h2(8, "The Prototype Running"))
    add(f"""
<p>Six synthetic projects demonstrate the normal and exception paths. Screenshots follow the video; {code('tools/record_demo.py')} replays it in Chrome.</p>
<h3>Normal path: DEMO-P01</h3>
<p>The queue shows rule-derived states, open flags and next actions (Figure 6).</p>
""")
    add(shot("detail-queue-table.png", "The coordinator's queue. P05, P09 and P12 are blocked by the rules in the Open flags "
                                       "column."))
    add("""
<p>DEMO-P01 needs 36 reviewer decisions with reasons and source checks (Figures 7–8). Acceptance re-checks conditions, records actor/time and preserves a hashed report snapshot (Figure 9). Hashes detect alteration; they do not prevent filesystem edits.</p>
""")
    add(tight("detail-p01-guard-reasons.png", (0, 0, 1066, 337),
              "Before the review: the panel lists what still blocks acceptance."))
    add(tight("10-source-viewer.png", (250, 110, 1110, 510),
              "The source page for one value. The value is highlighted and marked Present."))
    add(tight("detail-p01-accepted-readiness.png", (0, 0, 1066, 138),
              "After the review: accepted by reviewer1, with the time recorded."))
    add("""
<h3>Exception paths</h3>
<p><b>Missing document (DEMO-P05).</b> R-02 blocks the missing permit. Marking its assigned task Done leaves the flag open; uploading the permit clears it (Figure 10).</p>
""")
    add(shot("04-p05-task-done-flag-open.png", "DEMO-P05: the task is Done, but rule R-02 still blocks the package."))
    add(f"""
<p><b>Conflicts (DEMO-P09/P12).</b> P09 links both conflicting addresses without choosing one. P12, from Assignment 2, contains 20 versus 22 modules and 8.00 kW versus 22 × 400 W = 8.8 kW. R-04/R-11 block acceptance (Figure 11); {code('python -m solarpath trace DEMO-P12')} reproduces the findings.</p>
""")
    add(shot("07-p12-count-and-dc-conflict.png", "DEMO-P12: the wrong sum (R-04) and the module count (R-11), each with "
                                                 "the page values it compared."))
    add("""
<p><b>Unsafe file.</b> Renamed text is refused without storage (Figure 12). Tests also cover encrypted, oversized and script-carrying PDFs.</p>
""")
    add(tight("detail-upload-refused.png", (0, 0, 640, 50), "The message for a file that is not a real PDF."))
    add("""
<p><b>Revision (DEMO-P15).</b> A changed inverter model creates a conflict, marks acceptance Stale and assigns re-review. The previous report remains unchanged (Figure 13).</p>
""")
    add(tight("detail-p15-stale-readiness.png", (0, 0, 1066, 221),
              "DEMO-P15 after the new document: the reviewer must look again."))
    add("<p><b>Wrong role and two people at once.</b> The screens do not offer these actions, so the API tests cover them. "
        "A coordinator who tries to accept is refused, and the attempt is logged. Two reviewers who accept at the same "
        "moment create exactly one decision.</p>")

    # ---------------------------------------------------------------- 9 validation
    add(h2(9, "Validation Results"))
    add(table(["Check", "Result"], [
        ["Current saved local test run (macOS)",
         f"{T['passed']} passed, {T['skipped']} skipped, {T['failed']} failed. The two skipped tests need public source "
         f"files that I do not redistribute. Source: final_junit.xml and final_check.log."],
        ["Linux CI (GitHub Actions)", f"<a href=\"{REPO}/actions/runs/{CI_RUN}\">Run {CI_RUN}</a>, commit {CI_SHA} (the "
         f"submitted code, 3 December 2026), passed: {CI_RESULT}. The extra skip is the real-format test, whose public documents are "
         "not redistributed."],
        ["Code covered by tests (business logic)", f"{E['cov']}%. The build fails below 80%."],
        ["Locked test: 6 synthetic projects held out from tuning", "366 of 369 fields agree with the oracle (99.2%). 0 of 6 projects wrongly "
                                                               "marked ready. 1 flag missed, 1 extra flag."],
        ["Planted bugs", "12 of 12 deliberate bugs made a test fail."],
        ["Accessibility check (axe-core 4.10.3)", f"{a11y['violations']} automated violations on {a11y['pages']} page states; not a complete accessibility assessment."],
        ["Speed, 30 runs each (one-page inputs; one accepted package)", f"Values ready: p95 {perf['NFR-07']['p95']} s (target 5 s). Report: p95 "
                                f"{perf['NFR-08']['p95']} s (target 10 s)."],
    ], "Validation results"))
    add(f'<p><b>Evidence guide.</b> <a href="{REPO}/blob/main/docs/evidence/final_validation.md">Validation index</a>; '
        f'<a href="{REPO}/blob/main/docs/evidence/final_check.log">local test log</a>; '
        f'<a href="{REPO}/blob/main/docs/evidence/evaluation_notes.md">locked-test scoring notes</a>; '
        f'<a href="{REPO}/blob/main/docs/evidence/performance.md">timing method and machine</a>; '
        f'<a href="{REPO}/blob/main/docs/model_card.md">model card</a>. '
        'The locked evaluation, mutation check and accessibility audit were run earlier and carried forward; '
        'they were not all repeated with the latest local suite. Zero observed failures in six synthetic projects '
        'does not establish a real-world failure rate.</p>')
    nfr = [
        ["NFR-01 Privacy", "Synthetic data only; no secrets in the repository or logs", "Handling of real customer data",
         "Met"],
        ["NFR-02 Security", "Every route checks membership and role (access tests)", "Penetration test; production "
         "login", "Met"],
        ["NFR-03 Traceability", "Literal-support checks; reviewed sources or labeled calculations", "Semantic correctness on real layouts", "Met"],
        ["NFR-04 Integrity", "Decisions are never overwritten", "None", "Met"],
        ["NFR-05 Human authority", "Reviewer guard tests; 0 false-ready out of 6 synthetic projects", "Real-use outcomes", "Met"],
        ["NFR-06 Usability", "Keyboard use; 0 automated accessibility violations", "Study with real users; screen "
         "reader test", "Met"],
        ["NFR-07 Response time", f"Reader p95 {perf['NFR-07']['p95']} s", "AI p95 6.5 s with free-tier pacing (target 5 s)", "Partly"],
        ["NFR-08 Report time", f"p95 {perf['NFR-08']['p95']} s", "Large real packages", "Met"],
        ["NFR-09 Reliability", "Two tries, then Failed; stopped jobs resume", "Long-running use", "Met"],
        ["NFR-10 Reading quality", "Reader 99.2%, Gemini 77.0% on synthetic data; Gemini 7 of 8 on a real plan set",
         "Real installer documents", "Partly"],
        ["NFR-11 Flag quality", "0 false-ready; one source difference on P20", "Real packages", "Partly"],
        ["NFR-12 AI controls", "No tools, spend threshold, call log; 32 of 32 planted values caught; live run 0 off-page", "A computed total on a scan",
         "Met"],
        ["NFR-13 Retention", "Project rows/files removed; one tombstone retained", "Copies in user-managed backups", "Met"],
        ["NFR-14 Controlled change", "Two-person rule change; a change register hashes every prompt, schema, price "
         "table and RP-1.0, and CI fails on an unlogged change", "Validation re-run is still started by a person",
         "Met"],
        ["NFR-15 Recovery", "Backup and restore checked by hashes", "Restore on another machine", "Met"],
        ["NFR-16 Reproducible data", "All 125 test PDFs rebuild exactly", "None", "Met"],
        ["NFR-17 Maintainability", f"{E['cov']}% coverage; lint clean; Linux CI passed on this code", "None", "Met"],
        ["NFR-18 Portability", "macOS and Linux; Docker image built and the demo run inside it in CI",
         "Windows (documented, not required)", "Met"],
    ]
    for r in nfr:
        met = r[3] == "Met"
        r[3] = f'<span class="{"ok" if met else "part"}">{"Met" if met else "Partial"}</span>'
    add(table(["Quality requirement", "What I observed", "Not yet evaluated", "Status"], nfr,
              "Non-functional requirements. \"Met\" means met within the tested prototype scope.", "nfr"))
    add("""
<p><b>What did not work.</b> P20’s R-08 had the correct severity but cited one source before clarification, versus two in the oracle: one missed and one extra flag. RP-1.0 and its original score remain unchanged. P08’s three mismatches record the printed 9.88 kW rather than the oracle’s calculated 9.875 kW. During the build I found and fixed """ + str(E["bugs"]) + """ bugs with regression tests. The concurrent-review “database is locked” failure was fixed by acquiring the database write lock before saving.</p>""")
    R = realformat()
    if R:
        add(f"""<p><b>Real-format test.</b> Three public documents with real layouts were read as the evidence slot they
would be uploaded as (tools/evaluate_realformat.py; labels in data/realformat/labels.json, each checked against its page).
The rule-based reader found {R['correct']} of {R['labelled']} labelled values and invented {R['invented']}. With three
plan-set values entered by a reviewer, the unchanged RP-1.0 rules reported “{R['r04']}”. {say(R['unparseable']).capitalize()} printed values
(“7.84 kWp”, “320W”) fail the unit parser as written; the parser was not changed after the locked test.</p>""")
    add("""
""")

    # ---------------------------------------------------------------- 10 AI
    add(h2(10, "How I Used AI"))
    add(f"""
<p><b>Inside SolarPath.</b> Optional helpers propose values, suggest document types and draft explanations, using Anthropic, Google Gemini or any OpenAI-compatible model, including a local one. AIR-08 requires both the selected provider’s key and an enable switch. Values must pass source checks; explanations with unsupported numbers fall back to a template. AI cannot accept readiness. The recorded demo uses the deterministic reader.</p>
{ai_eval}
<p><b>Development assistance.</b> I reviewed Claude Code and ChatGPT drafts of code, tests, diagrams and text; requirements, rules and decisions remained mine. docs/ai_log.md records {ai['Accepted']} accepted, {ai['Revised']} revised and {ai['Rejected']} rejected outputs. I rejected a 12 kW limit (the source specifies 10 kW AC) and a 33-class model that revealed two missing classes. CodePath AI110 informed mutation testing, the trace command, offline evaluation and model card.</p>
""")

    # ---------------------------------------------------------------- 11 limits
    add(h2(11, "Limitations and Next Steps"))
    add("""
<p>The 125 PDFs share one generator and known layouts; real installer accuracy is untested, and one live AI run (Section 8) is a small sample. Florida application/return volumes and time savings remain unknown, with no US installer trial. This single-computer prototype covers Boca Raton/FPL Tier 1 and lacks production login protection; the Docker image is built and run in CI.</p>
<p><b>Next steps:</b> (1) interview two US installers and time reviews on authorized documents; (2) validate RP-1.1 through the two-person release process; (3) evaluate a verified AI model within budget; (4) add production login/hosting if a pilot needs them.</p>
""")

    # ---------------------------------------------------------------- 12 traceability
    add(h2(12, "End-to-End Traceability"))
    add("<p>Each goal from Section 2 traces through the requirements, models, code and tests to something you can see in "
        "the demo. The full list is in Appendix A and docs/traceability.csv.</p>")
    add(table(["Goal", "Requirements", "Model", "Code", "Test evidence", "See"], [
        ["G-01 Find missing documents", "FR-03, FR-09, FR-12", "Fig. 2", "rules.py", "Rules match the expected flags on 19 "
                                                                                    "projects", "Fig. 6, 10"],
        ["G-02 Keep both sources", "FR-08, FR-13, FR-14", "Fig. 3", "extraction.py", "Source and conflict tests", "Fig. 8, 11"],
        ["G-03 Owner and due date", "FR-16, FR-24", "Fig. 3", "review.py", "Work list and overdue tests", "Fig. 6, 10"],
        ["G-04 People decide", "FR-02, FR-17, FR-22", "Fig. 4", "access.py, review.py", "Access and race tests",
         "Fig. 7, 9"],
        ["G-05 Correct after change", "FR-06, FR-19, FR-23", "Fig. 4", "states.py", "Stale and unchanged-report tests",
         "Fig. 13"],
        ["G-06 Less repeated work", "FR-07, FR-10, FR-20", "Fig. 2", "reader.py", "Synthetic field agreement and speed; user time savings not measured", "Video"],
    ], "From goal to evidence"))


    # ---------------------------------------------------------------- references
    add('<h2><span class="num">R</span>References</h2>')
    add("""<ol class="refs">
<li>Florida Power &amp; Light. <i>Net metering application process and FAQs</i>. fpl.com/netmetering.html (source W01).</li>
<li>Florida Power &amp; Light. <i>Interconnection Agreement for Customer-Owned Renewable Generation, Tier 1 (10 kW or
less)</i> (W03).</li>
<li>Florida Administrative Code. <i>Rule 25-6.065, Interconnection and Net Metering of Customer-Owned Renewable
Generation</i> (W08).</li>
<li>City of Boca Raton. <i>Solar (Thermal/Photovoltaic) Checklist</i> and <i>Permit Submittal Checklist,
Photovoltaic</i> (W04, W05).</li>
<li>US Department of Energy. <i>Streamlining Solar Permitting with SolarAPP+</i> (W07).</li>
<li>Florida Public Service Commission. <i>Interconnection and Net Metering of Customer-Sited Renewable Generation, year
ending 31 December 2024</i>, FPL row (W15).</li>
<li>Florida Public Service Commission. <i>Same report, year ending 31 December 2025</i>, FPL row and grand total
(W16).</li>
<li>T. A. Joarder. <i>SolarPath Assignment 1 and Assignment 2 reports</i>. CEN 5035/4010, Fall 2026 (docs/report/out/,
docs/history/).</li>
<li>Clean Power Research. <i>PowerClerk</i> product page. cleanpower.com/powerclerk (W17).</li>
<li>Amazon Web Services. <i>Using Amazon Augmented AI for Human Review</i>, Amazon SageMaker AI developer guide (W18).</li>
<li>Scoop Solar. Product home page. scoop.solar (W19).</li>
</ol>
<p class="end">Every source has its full link, retrieval date and the rules that use it in registers/source_register.yaml.
The discovery interview notes are private and paraphrased in Section 2.</p>""")


    # ---------------------------------------------------------------- appendix
    add('<h2 class="newpage"><span class="num">A</span>Every Functional Requirement and Its Tests</h2>')
    add("<p>Results come from the final test run. All tests per requirement: docs/traceability.csv. Full wording: "
        "registers/requirements.yaml.</p>")
    rows = [[f"<b>{i}</b>", req, code(mod), tests[0].replace("_", " ").removeprefix("test "),
             result(*tests)] for i, req, mod, tests in FRS]
    add(table(["ID", "Requirement", "Code", "Key test", "Result"], rows, cls="fr"))
    return PAGE.replace("{{BODY}}", "\n".join(s))


def build_html() -> str:
    """Short submission report; the detailed evidence stays in the Supporting Details companion."""
    FIG['n'] = TAB['n'] = 0
    detailed = build_detailed_html()
    figures = re.findall(r'<figure\b.*?</figure>', detailed, re.S)
    tables = re.findall(r'<table\b.*?</table>', detailed, re.S)
    assert len(figures) == 13 and len(tables) == 20
    refs = re.search(r'<ol class="refs">.*?</ol>', detailed, re.S).group()
    pages = []

    def page(title: str, content: str):
        head = f'<h2>{title}</h2>' if title else ''
        pages.append(f'<section class="submission-page">{head}{content}</section>')

    def drop_col(t: str, i: int) -> str:
        """The same table without column i, for the short report."""
        def row(m):
            cells = re.findall(r'<t[hd]>.*?</t[hd]>', m.group(0), re.S)
            del cells[i]
            return '<tr>' + ''.join(cells) + '</tr>'
        return re.sub(r'<tr>.*?</tr>', row, t, flags=re.S)

    def link(path: str, label: str) -> str:
        kind = 'tree' if (ROOT / path).is_dir() else ('raw' if path.endswith('.mp4') else 'blob')
        return f'<a href="{REPO}/{kind}/main/{path}">{label}</a>'

    companion = link('docs/report/out/SolarPath_Supporting_Details.pdf', 'Supporting details')
    R = realformat()
    if R:
        rf_limit = (f"On {say(R['docs'])} public real-format documents the rule-based reader found {R['correct']} of {R['labelled']} "
                    f"labelled values and invented {R['invented']}.")
    else:
        rf_limit = ""
    import build_figures  # the one-picture summary, shared with the README and the explainer video

    L = LIVE
    a_sum = json.loads((EV / "evaluation_A.json").read_text())["summary"]
    hero = svg_fig(build_figures.build(False), "SolarPath in one picture. Top: the problem and what SolarPath checks. "
                   "Middle: what happens when the papers are wrong or right. Bottom: how it is built.", cls="hero")
    live_line = (f"In one live run, Google’s {L['model']} read {L['field_exact_match'][0]} of "
                 f"{L['field_exact_match'][1]}, and none of its values pointed to the wrong page."
                 if L else "")
    rf1 = (L.get("rf") or {}).get("RF1") if L else None
    ai_results = ""
    if L:
        k = L["kinds"]
        ai_results = (
            f"<p><b>Live AI run.</b> On 1 December 2026 I ran Google’s {L['model']} once on the same six projects, "
            f"without changing the prompts or the rules. It got {L['field_exact_match'][0]} of "
            f"{L['field_exact_match'][1]} values exactly right; the rule-based reader got {a_sum['field_exact_match'][0]}. "
            f"Most misses were trimming, such as “SYNMOD” for “SYNMOD (fictional)”, but {k['empty']} numbers came back "
            "empty. No value pointed to a page it was not on, and no project was marked ready by mistake. It ran on "
            f"the free tier; at list price it would have cost about USD {float(L['cost_usd']):.2f}.</p>"
            "<p><b>What that means.</b> On layouts the rules already know, AI is the less exact reader, which is one "
            "reason it is off by default. The safety result matters more: the run used a simulated reviewer who "
            "accepted every value as shown, and still no project became ready by mistake, because the rules and the "
            "acceptance guard decide readiness, not the reader. An empty value shows up as Missing and blocks; a "
            "trimmed one sits next to its page for the reviewer.</p>")
    if R and rf1:
        ai_results += (
            f"<p><b>Real documents.</b> I also tried {say(R['docs'])} public documents with real layouts. The "
            f"rule-based reader found {R['correct']} of {R['labelled']} labelled values: it does not know those "
            "layouts, so the values come back Missing and a person types them in. Gemini read "
            f"{rf1['correct']} of {rf1['labelled']} values on the public plan set. On a scanned diagram it gave a "
            "module total of 19 that is not printed anywhere, and the source check let it through only because “19” "
            "appears in a date on that page. That is why a person still accepts every value. See "
            f"{link('docs/evidence/realformat_live.md', 'real-document results')}.</p>")
    trace = re.sub(r"<tr>(<t[hd]>.*?</t[hd]>)(<t[hd]>.*?</t[hd]>)<t[hd]>.*?</t[hd]>(.*?)<t[hd]>[^<]*(?:<[^/][^>]*>[^<]*</[^>]+>)?[^<]*</t[hd]></tr>",
                   r"<tr>\1\2\3</tr>", tables[18])
    techniques = table(["Course technique", "How I used it", "Evidence"], [
        ["Requirements baseline", "9 user, 25 functional, 18 quality, 9 AI requirements and 7 constraints, with IDs "
         "kept from Assignment 1", link("registers/requirements.yaml", "requirements.yaml")],
        ["UML modelling", "20 models: context, interaction, class and state (the state model above); tests check the code against "
         "the modelled transitions", link("models", "models/")],
        ["Architecture and decisions", "Layered pattern on two canonical architectures (Document Intelligence, Case "
         "and Workflow Intelligence); nine recorded decisions", link("docs/decisions.md", "ADR-01 to ADR-09")],
        ["Process", "Baseline fixed first (A1, A2), then four increments; tests first for the guard, access and rules; "
         "a one-item Kanban board", companion],
        ["Validation", "Locked six-project acceptance set, 12 planted bugs caught, accessibility audit, CI on every "
         "push", link("docs/evidence/final_validation.md", "validation index")],
        ["Change control and traceability", "Every change logged with its effect and re-test; 25 requirements "
         "mapped to tests", link("docs/traceability.csv", "traceability.csv")],
        ["Responsible AI", "Model card, AI log of accepted, revised and rejected outputs, one live evaluation",
         link("docs/model_card.md", "model card")],
    ], "Course techniques used, and where to see them")
    page('', f'''
<div class="brief-title">Checking a solar installer’s papers before they go to FPL</div>
<p class="who"><b>Tanvir Anjum Joarder</b> · Z23981706 · CEN 5035-001 / CEN 4010-001: Software Engineering (CRN 18075) · Fall 2026 ·
Dr Fernando Koch<br>Code: <a href="{REPO}">github.com/tanviranjumjoarder/solarpath</a> · Video:
<a href="{VIDEO}">2-minute explainer</a>, {link('docs/demo/SolarPath_full_walkthrough.mp4',
'full walkthrough with live Gemini')} · Run: <a href="https://codespaces.new/tanviranjumjoarder/solarpath?quickstart=1">online in Codespaces</a> or {code('make setup && make demo-setup && make demo-run')}</p>
{hero}
<div class="inshort">
<p><b>The problem.</b> Before a Florida installer sends a finished rooftop system to FPL, five documents have to be
complete and agree with each other. If one is missing or two disagree, FPL can send the application back [1–4].
Today a coordinator checks this by hand.</p>
<p><b>What I built.</b> A web app that reads each document, ties every value to the page it came from and runs 14
written rules. Problems go on a fix list with an owner and a due date; when nothing is left, a reviewer accepts and a
sealed report is kept. It never submits, signs or approves anything itself.</p>
<p><b>What I found.</b> On six test projects I held back from tuning, it read {a_sum['field_exact_match'][0]} of
{a_sum['field_exact_match'][1]} values correctly and never marked a project ready by mistake. {live_line} All test projects are synthetic.</p>
</div>''')

    page('1. The problem and who it is for', f'''
<p>Wherever a utility must approve a home solar system before it connects, someone has to check that the papers are
complete and agree. I built the first rule set for one concrete context, Boca Raton and FPL Tier 1, because its rules are public; other
utilities need their own rule pack, not a new system.</p>
<p>For a Tier 1 job in Boca Raton, the process today works like this:</p>
<ol class="steps">
<li>The homeowner wants solar but rarely knows the technical details: the module model, module count, ratings or
inverter output.</li>
<li>The installer does the technical work: equipment, design, city permit and inspection, and the FPL application,
which the homeowner signs. In short, the installer guides the homeowner through the whole process.</li>
<li>After the city’s final inspection, the installer’s coordinator gathers five documents: the application summary,
equipment summary, system information sheet, permit and inspection record, and handoff notes. The account, address,
permit number, module count and system size appear in several of them.</li>
<li>The coordinator compares these values by hand across email, shared folders and the city portal.</li>
<li>A missing permit or a size that does not add up can get the application returned for deficiencies [1–4].</li>
<li>Each return restarts FPL’s review, and the system stays off in the meantime [1, 3].</li>
</ol>
<p>SolarPath is built for installers and is intended to be used in the installer’s office before submission. Today, a
package with a gap is submitted, waits for FPL’s decision and comes back. It is then corrected, resubmitted and waits
for a new review from the beginning, so the homeowner waits through two or more review rounds. SolarPath finds these
gaps before submission, so mostly corrected packages reach FPL. This could reduce avoidable review rounds for homeowners and repeat work for FPL. The time saved has not been measured yet. Table 1 shows who does what.</p>
{drop_col(tables[1], 2)}
<p><b>Why I think this is real.</b> In September 2026 I interviewed a reviewer and trainer at the Bangladesh Rural
Electrification Board, who checks net-metering files before a connection is authorized. I asked seven questions; each
answer became a requirement or a rule (Table 2). The interview identified similar review problems; FPL-specific requirements were established separately. BREB and FPL both approve customer-owned rooftop solar under net
metering, and both check for complete documents, a size within the limit, counts and ratings that agree, and an
inspection before the system runs [1–3]. BREB’s own forms and limits do not carry over; every limit in SolarPath comes
from FPL, Florida and Boca Raton sources. FPL’s year-end count of customer solar interconnections rose by 11,367 in 2025
[6, 7], a net increase rather than a count of applications, so each avoidable return also adds to FPL’s workload.</p>
{tables[2].replace('<table class="', '<table class="split ', 1)}
<p><b>What is confirmed and what is assumed.</b> The FPL documents, values and limits come from public FPL, Florida
and Boca Raton sources [1–4], and FPL’s returns for deficiencies are confirmed by FPL and Rule 25-6.065 [1, 3]. Still
unknown: how a Florida coordinator checks a package today and how long it takes (no interview yet), how often FPL
returns a package (not published), and whether SolarPath saves time (no user test). Supporting Details Table 3 has the
full list.</p>
<p><b>What already exists.</b> I read the documentation of six alternatives (Table 3). Each covers part of the job.
None checks one package across its documents against written rules before a named reviewer decides. SolarPath combines
values cited to their page, cross-document rules, a guarded human decision and re-review after any change, at the one
step where a missed detail is still cheap to fix.</p>
{tables[4].replace('<table class="', '<table class="split ', 1)}
<h3>2. What it has to do</h3>
<p>I kept the requirement IDs from Assignment 1. The scope is one checkpoint: after the city inspection and before the
FPL submission, for Boca Raton and FPL Tier 1 systems.</p>
{tables[7]}''')

    page('3. How it works', f'''
<p>A coordinator uploads the PDFs. SolarPath checks that each file is a real PDF, stores it under its hash, and reads
it. Every value keeps the page it came from. The rules then run, and each missing document, wrong sum or conflict
becomes a flag that someone owns. A reviewer looks at each value next to its page and accepts the package when nothing
blocking is left. If a document changes after that, the project goes back to review.</p>
{figures[3].replace('<figure class="svg half">', '<figure class="svg state">', 1)}
<p><b>What comes back.</b> If something is wrong, the project is Blocked and the coordinator sees a fix list. Each
item says what is wrong in plain words, which page it is on, and what to do next, for example “R-02: no current PMT
document. Next action: obtain it from the installer.” The coordinator gives it an owner and a due date, and overdue
items rise to the top of the queue. A reviewer can also add a short plain-language explanation, written from a template
or drafted by AI, which the coordinator can pass on. If everything agrees, the reviewer accepts and SolarPath seals a
report listing every value with its page, every rule result and who accepted it; FPL’s status stays “Unknown” until
FPL decides. The homeowner never logs in. Requests reach them through the coordinator.</p>
{figures[4].replace('<figure class="svg">', '<figure class="svg arch">', 1)}
<p><b>Three design choices.</b> (1) One application, not microservices: accepting a package has to re-check
everything in a single database transaction, which is simple in one process and hard across services. (2) The rules
are Python code inside a versioned rule pack (RP-1.0, 14 rules), so changing a rule means a reviewed release and
new tests. (3) AI sits outside the core. It has no tools, it can only propose a value,
and that value must be printed on the page it cites or it is marked Unsupported.</p>
<p><b>Implementation.</b> Python 3.12, FastAPI and SQLite: {E['src_loc']:,} lines of application code and
{E['test_loc']:,} lines of tests, built over more than {E['commits'] // 10 * 10} commits. The next table shows where
the course techniques appear in the work.</p>
{techniques}''')

    page('4. What it looks like', f'''
<p>The recorded demo goes through one normal path and several things that go wrong. The screens below come from that
recording. All projects are synthetic.</p>
<div class="wide">{figures[10]}</div>
<div class="one">{figures[7]}</div>
<p><b>Normal path.</b> DEMO-P01 is reviewed value by value and accepted; a sealed report is exported and FPL’s status
stays Unknown. <b>Exception paths.</b> DEMO-P05 is missing its permit, and closing the task does not clear the flag;
only the document does. DEMO-P09 has two addresses, and both are kept. DEMO-P12 states 8.00 kW for 22 × 400 W panels.
A file that is not a real PDF is refused. DEMO-P15 changes after acceptance and goes back to review.</p>
{tables[15]}''')

    page('5. Did it work?', f'''
{tables[16]}
{ai_results}
<p><b>What went wrong.</b> On P08 the page says 9.88 kW and my test answer key says 9.875 kW; the reader keeps what
the page says, so those count as three misses. On P20 one flag cited one document where it should have cited two.
I did not change the rules after seeing these results, because the six test projects were locked before the run.
Fifteen of the 18 quality requirements are met within this prototype’s scope. Three are partial (AI timing on a
free-tier key, reading accuracy on real documents, the P20 citation); the full table is
in the {companion}.</p>''')

    page('6. AI, limits and next steps', f'''
<p><b>AI in the product.</b> Optional helpers propose values, suggest a document’s slot and draft plain explanations
of flags, using Anthropic, Google Gemini or any OpenAI-compatible model. In a planted test all 32 made-up values sent
through the AI path were marked Unsupported.</p>
<p><b>Why AI is off by default.</b> Turning it on sends customer papers, with names, addresses and account numbers, to
an outside company, and that should be the installer’s choice. On layouts it knows, the rule-based reader was also
more accurate (366 of 369 against Gemini’s 284) and needs no internet or fees. On unfamiliar layouts AI is the better
reader (7 of 8 values on the public plan set against none), so an installer who gets papers from many sources should
turn it on. The source check and the reviewer still apply.</p>
<p><b>AI in building it.</b> I used Claude Code and ChatGPT to draft code, tests, diagrams and text, and I reviewed
what they produced. I rejected some of it, including a 12 kW threshold where the source says 10 kW AC. Every material
use is in {link('docs/ai_log.md', 'the AI log')}.</p>
{trace}
<p><b>Limits.</b> All 125 test PDFs come from one generator, so the reader knows their layouts. {rf_limit} No
installer has used SolarPath yet, and there is no production login. The Windows setup is documented but not run.</p>
<p><b>Next.</b> Interview two Florida coordinators and time a real review. Accept units such as “kWp” and “320W”.
Run the AI reader on more models and real packages. Add hosting and login only if a pilot needs them.</p>
<h3>References <span class="sub">(links and retrieval dates: {link('registers/source_register.yaml', 'source register')})</span></h3>
{refs}''')

    body = '\n'.join(pages)
    # Renumber retained table captions in their final reading order; figures keep their original 1–13 identifiers.
    number = 0
    def renumber(match):
        nonlocal number
        number += 1
        return f'<caption><b>Table {number}.</b>'
    body = re.sub(r'<caption><b>Table \d+\.</b>', renumber, body)
    fig_n = 0

    def refig(match):
        nonlocal fig_n
        fig_n += 1
        return f'<figcaption><b>Figure {fig_n}.</b>'
    body = re.sub(r'<figcaption><b>Figure \d+\.</b>', refig, body)
    css = '''<style>
.submission-page { break-before: page; }
.submission-page:first-child { break-before: auto; }
.submission-page > h2:first-child { margin-top: 0; margin-bottom: 10px; }
.brief-title { font-size: 17pt; color: var(--deep); font-weight: 600; margin: 0 0 12px; }
.submission-page p { font-size: 10.5pt; line-height: 1.4; }
.submission-page h3 { margin-top: 10px; }
.submission-page table { margin-bottom: 10px; }
.submission-page figure { margin-bottom: 10px; }
.submission-page ul { font-size: 10.5pt; line-height: 1.45; padding-left: 20px; }
.submission-page table.nfr { font-size: 8.7pt; }
.submission-page table.nfr td { padding: 4px 6px; }
.brief-title { font-size: 19pt; }
p.who { font-size: 9.6pt; color: var(--muted); margin-bottom: 10px; }
figure.hero { border: 0; padding: 0; margin: 4px 0 10px; }
figure.hero svg { width: 92%; height: auto; border-radius: 10px; }
.inshort { border-left: 4px solid var(--brand); background: var(--tint); border-radius: 0 10px 10px 0; padding: 10px 14px 4px; }
.inshort p { font-size: 10.6pt; margin-bottom: 7px; }
figure.arch svg { width: 74%; }
figure.state svg { width: 46%; }
.submission-page table.split { break-inside: auto; }
.submission-page thead { display: table-header-group; }
.submission-page + .submission-page { break-before: auto; margin-top: 22px; }
.one figure img { max-width: 44% !important; }
.wide figure img { max-width: 88% !important; }
.submission-page td, .submission-page th { padding-top: 4px; padding-bottom: 4px; }
.submission-page ol.refs { font-size: 8.4pt; line-height: 1.35; }
.submission-page table { font-size: 8.6pt; }
h3 .sub { font-weight: 400; font-size: 9pt; color: var(--muted); }
</style>'''
    return PAGE.replace('{{BODY}}',body).replace('</head>',css+'</head>')


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>SolarPath - Final Project Report</title>
<meta name="author" content="Tanvir Anjum Joarder">
<style>
:root { --ink:#18211f; --muted:#56635f; --brand:#0f5c4a; --deep:#0c3a30; --amber:#c2650a; --line:#d9e2df;
        --tint:#f2f7f5; }
* { box-sizing: border-box; }
body { font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; font-size: 10.5pt; line-height: 1.45; color: var(--ink); }
p { margin: 0 0 8px; text-align: left; hyphens: none; -webkit-hyphens: none; orphans: 3; widows: 3; }
a { color: var(--brand); text-decoration: none; }
code { font-family: Menlo, Consolas, monospace; font-size: 8.6pt; color: var(--deep); }
b { color: #0f1715; }

/* cover */
.cover { break-after: page; }
.cover .band { background: var(--deep); color: #fff; border-radius: 14px; padding: 34px 34px 30px; margin-bottom: 18px; }
.cover .kicker { font-size: 9pt; letter-spacing: .08em; text-transform: uppercase; color: #a9d2c4; margin: 0 0 10px; }
.cover h1 { font-size: 40pt; line-height: 1; margin: 0 0 10px; letter-spacing: -.01em; }
.cover .sub { font-size: 14pt; color: #e3f1ec; margin: 0; }
.cover .who { font-size: 10pt; color: var(--muted); margin: 0 0 16px; }
.stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin: 0 0 18px; }
.stats div { background: var(--tint); border-radius: 10px; padding: 12px 12px 10px; }
.stats b { display: block; font-size: 20pt; color: var(--brand); line-height: 1.1; }
.stats span { font-size: 8.8pt; color: var(--muted); line-height: 1.3; display: block; margin-top: 4px; }
table.links { width: 100%; margin: 0 0 18px; }
table.links th { width: 110px; background: none; color: var(--muted); font-weight: 600; border: 0;
  border-bottom: 1px solid var(--line); }
table.links td { border-bottom: 1px solid var(--line); }
.toc { border: 1px solid var(--line); border-radius: 12px; padding: 14px 18px; }
.toch { font-weight: 700; color: var(--deep); margin: 0 0 6px; }
.toc ol { columns: 2; margin: 0 0 6px 18px; padding: 0; font-size: 10pt; }
.tocx { font-size: 9.4pt; color: var(--muted); margin: 0; }

/* headings */
h2 { font-size: 15pt; color: var(--deep); margin: 22px 0 2px; break-after: avoid; display: flex; align-items: center; }
h2 .num { display: inline-flex; align-items: center; justify-content: center; width: 26px; height: 26px; border-radius: 7px;
  background: var(--brand); color: #fff; font-size: 11.5pt; margin-right: 10px; }
h2.newpage { break-before: page; }
.chip { display: block; width: fit-content; font-size: 8.4pt; color: var(--amber); background: #fff4e6; border-radius: 999px;
  padding: 2px 10px; margin: 4px 0 10px 36px; font-weight: 600; break-after: avoid; }
h3 { font-size: 11pt; color: var(--deep); margin: 12px 0 4px; break-after: avoid; }

/* tables */
table { width: 100%; border-collapse: separate; border-spacing: 0; margin: 6px 0 14px; font-size: 9pt; line-height: 1.35;
  break-inside: avoid; }
caption { caption-side: top; text-align: left; font-size: 9pt; color: var(--muted); padding: 0 0 5px; }
th { text-align: left; padding: 6px 8px; background: var(--tint); color: var(--deep); font-weight: 700;
  border-top: 1px solid var(--line); border-bottom: 1px solid var(--line); }
th:first-child { border-left: 1px solid var(--line); border-top-left-radius: 8px; }
th:last-child { border-right: 1px solid var(--line); border-top-right-radius: 8px; }
td { padding: 5px 8px; border-bottom: 1px solid var(--line); vertical-align: top; }
td:first-child { border-left: 1px solid var(--line); }
td:last-child { border-right: 1px solid var(--line); }
tr:last-child td:first-child { border-bottom-left-radius: 8px; }
tr:last-child td:last-child { border-bottom-right-radius: 8px; }
tr { break-inside: avoid; }
table.nfr, table.fr { break-inside: auto; }
table.fr { font-size: 7.8pt; line-height: 1.25; }
table.fr td { padding: 2px 6px; }
table.fr td:nth-child(1), table.fr td:nth-child(3), table.fr td:nth-child(5) { white-space: nowrap; }
table.fr td:nth-child(4) { color: var(--muted); }
.ok { color: #0f7a45; font-weight: 700; } .part { color: #a35a00; font-weight: 700; } .bad { color: #b42318; font-weight: 700; }

/* figures */
figure { margin: 8px 0 16px; break-inside: avoid; text-align: center; }
figure img { max-width: 100%; border: 1px solid var(--line); border-radius: 8px; }
figure.svg { border: 1px solid var(--line); border-radius: 12px; padding: 12px 12px 8px; }
figure.svg svg { width: 100%; height: auto; }
figcaption { font-size: 8.8pt; color: var(--muted); text-align: left; margin-top: 6px; }
.pair { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; break-inside: avoid; }
.pair figure { margin: 0 0 14px; }
.keep { break-inside: avoid; }
.nw { white-space: nowrap; }
p:has(+ table), p:has(+ figure), p:has(+ .pair) { break-after: avoid; }
ol.refs { break-inside: auto; margin: 4px 0 0 20px; padding: 0; font-size: 9pt; line-height: 1.45; }
ol.steps { margin: 4px 0 8px 22px; padding: 0; }
ol.steps li { margin: 0 0 3px; padding-left: 4px; }
ol.refs li { break-inside: avoid; margin: 0 0 3px; padding-left: 4px; }
.end { font-size: 8.6pt; color: var(--muted); margin-top: 12px; }
</style></head><body>{{BODY}}</body></html>"""


def print_pdf(html: Path = HTML_OUT, pdf: Path = PDF_OUT, label: str = "Solution Design Report") -> None:
    from playwright.sync_api import sync_playwright

    footer = ('<div style="font-size:7.5px;color:#5b6b67;width:100%;padding:0 0.6in;display:flex;'
              'justify-content:space-between;font-family:Helvetica"><span>SolarPath · Final Project · '
              f'{label}</span><span>Page <span class="pageNumber"></span> of '
              '<span class="totalPages"></span></span></div>')
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        page = b.new_page()
        page.goto(html.resolve().as_uri())
        page.wait_for_load_state("networkidle")
        page.pdf(path=str(pdf), format="Letter", print_background=True, display_header_footer=True,
                 header_template="<div></div>", footer_template=footer,
                 margin={"top": "0.55in", "bottom": "0.65in", "left": "0.6in", "right": "0.6in"})
        b.close()


def update_traceability() -> None:
    """Add the key tests and their final-run result to docs/traceability.csv (keeps the existing columns)."""
    import csv

    path = ROOT / "docs" / "traceability.csv"
    rows = list(csv.DictReader(path.open()))
    tests = {i: ts for i, _, _, ts in FRS}
    fields = ["Requirement", "Baseline statement", "Implementation", "Verification", "Key tests", "Final result",
              "Scope"]
    for r in rows:
        ts = tests.get(r["Requirement"], [])
        r["Key tests"] = "; ".join(ts)
        r["Final result"] = "Pass" if ts and all(case_state(x) == "passed" for x in ts) else "Not run"
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    update_traceability()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    HTML_OUT.write_text(build_html())
    print_pdf()
    FIG["n"] = TAB["n"] = 0
    SUPPORT_HTML.write_text(build_detailed_html())
    print_pdf(SUPPORT_HTML, SUPPORT_PDF, "Supporting Details")
    print(f"Wrote {PDF_OUT.relative_to(ROOT)} ({PDF_OUT.stat().st_size // 1024} KB) and the HTML source")
