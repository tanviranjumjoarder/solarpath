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
VIDEO = f"{REPO}/blob/main/docs/demo/SolarPath_demo.mp4"
DECK = f"{REPO}/blob/main/docs/presentation/SolarPath_Final_Presentation"
# The GitHub Actions run that tested the code in this report (set after the push; see docs/evidence/final_validation.md).
CI_RUN, CI_SHA = "46727804900", "79f2f38"
CI_RESULT = "420 passed, 3 skipped, domain coverage 96.71%"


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
    <p class="kicker">CEN 4010 Principles of Software Engineering · Final Project Report</p>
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
    <tr><th>Demo video</th><td><a href="{VIDEO}">docs/demo/SolarPath_demo.mp4</a> (8 min 46 s, with a live Gemini chapter)</td></tr>
    <tr><th>Presentation</th><td><a href="{DECK}.pptx">SolarPath_Final_Presentation.pptx</a> ·
      <a href="{DECK}.pdf">PDF</a></td></tr>
    <tr><th>Run it</th><td>{code('make setup')} → {code('make demo-setup')} → {code('make demo-run')}, then open
      http://127.0.0.1:8000/ui</td></tr>
  </table>
""")

    # ---------------------------------------------------------------- 1 summary
    add(h2(1, "Summary"))
    add("""
<p>SolarPath checks solar-installation documents before the final FPL submission, helping coordinators find missing or conflicting evidence before it causes another review round.</p>
<p>It links extracted values to source pages, applies 14 rules and assigns follow-up owners and due dates. A human reviewer decides internal readiness; SolarPath never submits to FPL.</p>
<p>The Final Project implements the Assignments 1–2 design with tests and a recorded demo. All 25 functional requirements pass their mapped tests. Of 18 quality requirements, 13 are met within the tested scope and five are partial: live-AI timing and accuracy, Docker, a locked-test discrepancy and manual prompt-change logging (Table 17).</p>

</section>""")

    # ---------------------------------------------------------------- 2 problem
    add(h2(2, "Problem and Discovery"))
    add("""
<h3>What happens today</h3>
<p>After the city’s final inspection, a Boca Raton installer prepares five FPL documents: the application summary, equipment summary, system information sheet, permit record and handoff notes. Sources include email, shared folders and city-portal screenshots.</p>
<p>The coordinator manually compares at least eight values, including account, address, permit and module count. In test project P12, two documents disagree: 20 versus 22 modules.</p>
<p>FPL returns incomplete applications “for deficiencies” under Rule 25-6.065 [3], with up to 10 business days for notice. Corrections require further review; operation awaits FPL approval.</p>
<h3>How big the problem is</h3>
<p>Florida PSC reports show FPL solar interconnections rising from 113,082 in 2024 to 124,449 in 2025: a net increase of 11,367, about 45 per working day [6, 7]. These are year-end counts, not annual applications. Florida’s total was 319,068 renewable interconnections in 2025. FPL’s return rate remains unknown; installer interviews are planned (Section 11).</p>
<h3>Who is involved</h3>
""")
    add(table(["Person", "What they do", "What they need", "What only they decide"], [
        ["Coordinator", "Collects documents, fixes gaps", "See what is missing, where each value came from, who acts next",
         "Sending the package to FPL"],
        ["Reviewer", "Checks the package", "The source page next to every value", "Each value, and whether the package is ready"],
        ["Rule maintainer and admin", "Keep the rules current", "Rules with their sources and versions",
         "Which rule set is active"],
        ["Field crew and homeowner", "Supply missing facts", "A clear request with a due date", "Their own facts"],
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
<p>The interview concerns utility review in Bangladesh. My work as Assistant General Manager (IT) at a Palli Bidyut Samity exposed similar delays. Florida evidence comes from published sources [1–5]; eleven of 14 rules cite FPL, Rule 25-6.065 or Boca Raton. Table 3 separates evidence from assumptions.</p>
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
         f"last application code change), passed: {CI_RESULT}. The extra skip is the real-format test, whose public documents are "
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
        ["NFR-14 Controlled change", "Two-person rule change; prompt changes logged by hand", "Automated prompt-change "
         "log", "Partly"],
        ["NFR-15 Recovery", "Backup and restore checked by hashes", "Restore on another machine", "Met"],
        ["NFR-16 Reproducible data", "All 125 test PDFs rebuild exactly", "None", "Met"],
        ["NFR-17 Maintainability", f"{E['cov']}% coverage; lint clean; Linux CI passed on this code", "None", "Met"],
        ["NFR-18 Portability", "macOS and Linux work", "Docker; Windows", "Partly"],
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
<p>The 125 PDFs share one generator and known layouts; real installer accuracy is untested, and one live AI run (Section 8) is a small sample. Florida application/return volumes and time savings remain unknown, with no US installer trial. This single-computer prototype covers Boca Raton/FPL Tier 1, lacks production login protection and has not been tested in Docker.</p>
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
<li>T. A. Joarder. <i>SolarPath Assignment 1 and Assignment 2 reports</i>. CEN 4010, Fall 2026 (docs/report/out/,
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
    """Eleven-page submission; detailed evidence remains in the repository companion."""
    FIG['n'] = TAB['n'] = 0
    detailed = build_detailed_html()
    figures = re.findall(r'<figure\b.*?</figure>', detailed, re.S)
    tables = re.findall(r'<table\b.*?</table>', detailed, re.S)
    assert len(figures) == 13 and len(tables) == 20
    refs = re.search(r'<ol class="refs">.*?</ol>', detailed, re.S).group()
    pages = []

    def page(title: str, content: str):
        pages.append(f'<section class="submission-page"><h2>{title}</h2>{content}</section>')

    def link(path: str, label: str) -> str:
        kind = 'tree' if (ROOT / path).is_dir() else 'blob'
        return f'<a href="{REPO}/{kind}/main/{path}">{label}</a>'

    companion = link('docs/report/out/SolarPath_Supporting_Details.pdf', 'Supporting details')
    R = realformat()
    if R:
        rf_text = (f"<p><b>Real-format test.</b> On {say(R['docs'])} public documents with real layouts (a 14-sheet installer "
                   "plan set, a utility one-line diagram and FPL’s blank Tier 1 agreement), the rule-based reader found "
                   f"{R['correct']} of {R['labelled']} labelled values and invented {R['invented']}: unfamiliar layouts "
                   "come back Missing, which blocks acceptance and opens manual entry. With three plan-set values entered "
                   f"by a reviewer, the unchanged rules reported “{R['r04']}”; the published plan set does contain that "
                   f"mismatch. {say(R['unparseable']).capitalize()} printed values (“7.84 kWp”, “320W”) fail the unit parser as written. "
                   f"See {link('docs/evidence/realformat.md', 'real-format results')}.</p>")
        rf_limit = (f"On {say(R['docs'])} public real-format documents the rule-based reader found {R['correct']} of {R['labelled']} "
                    f"labelled values and invented {R['invented']}.")
    else:
        rf_text, rf_limit = "", ""
    page('SolarPath · Final Solution Design Report', f'''
<div class="brief-title">Checking solar documents before the final FPL submission</div>
<p><b>Tanvir Anjum Joarder</b> · Z23981706 · tjoarder2026@fau.edu<br>
CEN 4010 Principles of Software Engineering · Fall 2026 · Dr Fernando Koch</p>
{tables[0]}
<h3>1. Problem, stakeholders and contribution</h3>
<p>After the city’s final inspection, a Boca Raton installer assembles five documents: the application and equipment
summaries, system information sheet, permit record and handoff notes. Coordinators compare account, address, permit and
capacity details across email, shared folders and city records. Missing or inconsistent evidence can cause FPL to return
an application for deficiencies [1–4]. SolarPath performs an internal pre-check; utility approval remains external.</p>
{tables[1]}
<p><b>Discovery and scale.</b> A September 2026 interview with a Bangladesh Rural Electrification Board reviewer/trainer
identified missing papers, inconsistent ratings and manual version tracking. These informed source checks, fixed rules,
owned follow-up and retained human authority. My Palli Bidyut Samity IT experience supports this context; Florida
coordinator behaviour remains an assumption pending a local interview. FPL’s year-end solar counts rose from 113,082 to
124,449 in 2025 [6, 7]: a net increase of 11,367, not an annual application count.</p>
<p><b>Distinct approach.</b> SolarAPP+ addresses permitting [5]; PowerClerk routes utility applications [9]; Textract/A2I
supports extraction and human review [10]; Scoop Solar manages project workflows [11]. SolarPath combines page-linked
values, cross-document arithmetic checks, versioned rules, guarded reviewer acceptance and re-review after changes.
The detailed discovery and comparison remain in {companion}.</p>
<p><b>Delivered.</b> A local prototype, recorded demo and reproducible tests. The reader is deterministic; optional AI
(Anthropic, Gemini or OpenAI-compatible) is mock-tested. Pages 8–10 give results, a real-format test and limits.</p>''')

    page('2. Requirements and product boundary', f'''
<p>Assignment 1 requirement IDs remain unchanged. The goals are to find missing evidence, preserve conflicting sources,
assign follow-up, protect data and human authority, re-check changes, and reduce repeated work.</p>
{tables[7]}
<p><b>Scope.</b> Boca Raton/FPL Tier 1 at CP-FINAL: after city inspection, before utility submission. Five document types
plus clarification correspondence. Coordinators upload and assign work; reviewers decide values and readiness;
maintainers propose rule packs and a different administrator activates them.</p>
{figures[0]}
<p><b>Authority and controls.</b> Membership and roles protect each project. Safe PDFs are versioned and hashed;
unsupported values require review. Internal acceptance never sets external approval: FPL/city milestones start Unknown
and require sourced evidence. No function submits, signs or grants utility approval. Requirements and acceptance tests
are linked on pages 8 and 10; the full 25-row mapping remains in {link('docs/traceability.csv','the traceability register')}.</p>''')

    page('3. System models and review flow', f'''
<p>The 20 UML models in {link('models','models/')} cover context, interaction, structure and behaviour.
These simplified views preserve the implemented workflow, correction loop and change handling.</p>
{figures[1]}
<div class="pair">{figures[2]}{figures[3]}</div>
<p><b>Consistency.</b> Tests compare modeled transitions and dependencies; separate tests check runtime behaviour.
Review added FlagAck and ExplanationDraft. DV-01 permits direct database-class imports by domain logic. These checks
support consistency without proving every path correct.</p>''')

    page('4. Architecture, implementation and changes', f'''
{figures[4]}
<p><b>Design rationale.</b> One FastAPI/Jinja application uses SQLite, versioned files and a background extraction worker.
The layered design separates screens, domain services and storage while keeping acceptance in one transaction.
Microservices would complicate that transaction without helping this local prototype. Document Intelligence supplies
extraction/review/reporting; Case and Workflow Intelligence supplies tasks and audit history. Exact arithmetic remains
rule-based, and reports use reviewed values.</p>
<p><b>Rules and process.</b> ADR-07 separates versioned rule metadata from executable Python checks: logic changes need a
reviewed release and validation, not just new rule text. Work followed A1/A2 baselines, incremental delivery, selected XP
tests and a one-item Kanban board. Changes and re-testing are recorded in docs/change_log.md; ADR-01–09 explain decisions.</p>
{tables[15]}''')

    page('5. Demonstration · intake and review', f'''
<p>Six synthetic projects cover normal and exception paths in the {link('docs/demo/SolarPath_demo.mp4','recorded demo')}.
{code('tools/record_demo.py')} replays the walkthrough. The queue shows rule-derived states, flags and next actions.</p>
{figures[5]}
<p><b>Normal path: DEMO-P01.</b> The reviewer must decide 36 values with reasons and source checks before acceptance.
The server re-checks the guard at submission, so the screen alone cannot authorize readiness.</p>
{figures[6]}''')

    page('5. Demonstration · evidence and missing documents', f'''
{figures[7]}
<p>Each proposed value links to the exact source page. After review, acceptance records actor/time and preserves a hashed
report snapshot. Hashes detect alteration; they do not prevent filesystem edits.</p>
{figures[8]}
<p><b>DEMO-P05.</b> A missing permit triggers R-02. Marking its assigned task Done does not close the flag; uploading the
permit lets the rule pass.</p>
{figures[9]}''')

    page('5. Demonstration · conflicts, rejection and changes', f'''
<p><b>DEMO-P09/P12.</b> P09 links conflicting addresses without choosing one. P12 contains 20 versus 22 modules and
8.00 kW versus 22 × 400 W = 8.8 kW. R-04/R-11 block acceptance; {code('python -m solarpath trace DEMO-P12')}
reproduces the findings.</p>
{figures[10]}
<p><b>Unsafe input.</b> Renamed text is refused without storage. Tests also cover encrypted, oversized and script-carrying PDFs.</p>
{figures[11]}
<p><b>DEMO-P15.</b> A revised inverter model creates a conflict, makes acceptance Stale and assigns re-review. The earlier
report remains unchanged.</p>
{figures[12]}
<p><b>Authority and concurrency.</b> API tests verify that coordinator acceptance is refused and audited, while two
simultaneous reviewers create exactly one acceptance decision.</p>''')

    page('6. Validation results and acceptance evidence', f'''
{tables[16]}
<p><b>Provenance.</b> The local suite and Linux CI ran on the same code. The locked evaluation, mutation check
and accessibility audit were carried forward, not all repeated with the latest local suite. Six synthetic projects do not
establish real-world accuracy or a failure rate. See {link('docs/evidence/final_validation.md','validation index')},
{link('docs/evidence/final_check.log','test log')} and {link('docs/evidence/performance.md','timing method and machine')}.</p>
{rf_text}
{tables[8]}
<p><b>Observed outcomes.</b> P01 accepts after review; P05 remains blocked until evidence arrives; P09/P12 retain both
conflicting sources; P22 requires confirmation; P15 becomes Stale after revision; unsafe uploads leave no stored file.
Figures 6–13 show representative paths; {link('docs/demo_script.md','the demo script')} gives reproduction steps.</p>''')

    page('7. Quality requirements and known discrepancies', f'''
<p>Thirteen of 18 quality requirements are met within the tested prototype scope; five remain partial. “Met” describes
the evidence below, not production certification.</p>
{tables[17]}
<p><b>Locked-test discrepancies.</b> P20’s R-08 had correct severity but cited one document before clarification rather
than the oracle’s two: one missed and one extra flag. P08’s three field mismatches preserve the printed 9.88 kW rather
than the oracle’s calculated 9.875 kW. RP-1.0 and its original score remain unchanged; a future fix needs new validation.
{link('docs/evidence/evaluation_notes.md','Scoring notes')} explain both cases.</p>
<p><b>Defect learning.</b> {E['bugs']} recorded bugs have regression tests. The concurrent-review “database is locked”
failure was fixed by acquiring the write lock before saving; the two-reviewer test verifies one decision.</p>''')

    page('8. AI, limitations and end-to-end traceability', f'''
<p><b>Runtime AI.</b> Optional helpers propose values, suggest document types and draft explanations. They work with
Anthropic, Google Gemini or any OpenAI-compatible model, including one running locally; a switch plus the selected
provider's own key enables them, and SolarPath never changes provider or model after a failure. All three use the same
prompts and checks. Source validation rejects unsupported values; explanations with unsupported numbers fall back to a
template. AI cannot accept readiness. The mock evaluation caught all 32 planted unsupported values with zero false-ready
outcomes across six projects. The spend threshold checks recorded cost, not a guaranteed billing ceiling.</p>
<p>{live_text(short=True)}See {link('docs/evidence/evaluation_B.md','live results')}.</p>
<p><b>Development AI.</b> I reviewed Claude Code and ChatGPT drafts of code, tests, diagrams and text. Rejected outputs
included a 12 kW threshold where the source specifies 10 kW AC and a 33-class model that exposed two missing classes.
{link('docs/ai_log.md','The AI log')} records material assistance and revisions; {link('docs/model_card.md','the model card')}
describes controls and limitations.</p>
{tables[18]}
<p><b>Limits and next steps.</b> All 125 PDFs share one generator and known layouts. {rf_limit} Real-installer
accuracy and time savings are unproven; no US installer trial has occurred. The prototype lacks production login
protection and Docker validation. Next: accept units such as
“kWp” and “320W” with new held-out validation; interview two US installers and time authorized reviews; validate RP-1.1 through
two-person release; repeat the AI run on more models and real packages; add hosting/security if a pilot needs them.
See {link("docs/evidence/submission_risks.md", "risk controls and planned pilot")} for measures and stop conditions.</p>''')

    page('9. References and supporting evidence', f'''
{refs}
<p>Full source URLs, retrieval dates and rule links: {link('registers/source_register.yaml','source register')}.
The interview is paraphrased; private notes are not published.</p>
<h3>Material retained in the repository</h3>
<p>{companion} preserves the seven-question discovery record, alternatives comparison, design-step worksheet,
process/increment history, API table and full functional-requirement appendix. These support the concise submission
without repeating the previously assessed baseline.</p>
<ul>
<li>{link('registers/requirements.yaml','Requirements baseline')} and {link('docs/traceability.csv','all 25 requirement-to-test mappings')}.</li>
<li>{link('docs/evidence/final_validation.md','Validation index')}, {link('docs/evidence/evaluation_notes.md','locked-test notes')} and {link('docs/evidence/evaluation_B_mock.md','mock AI evaluation')} and {link('docs/evidence/realformat.md','real-format test')}.</li>
<li>{link('docs/decisions.md','Architecture decisions')}, {link('docs/change_log.md','controlled changes')} and {link('docs/bug_log.md','defects and regression evidence')}.</li>
<li>{link('README.md','Setup, run and test instructions')}, {link('docs/demo_script.md','demo walkthrough')} and {link('docs/presentation/SolarPath_Final_Presentation.pptx','presentation')}.</li>
</ul>
<p><b>Reproduce.</b> Run {code('make setup')}, {code('make demo-setup')} and {code('make demo-run')}; open
http://127.0.0.1:8000/ui. Run {code('make check')} for lint, tests and the domain-coverage gate. Test data is synthetic;
credentials and runtime databases are excluded from distribution.</p>''')
    body = '\n'.join(pages)
    # Renumber retained table captions in their final reading order; figures keep their original 1–13 identifiers.
    number = 0
    def renumber(match):
        nonlocal number
        number += 1
        return f'<caption><b>Table {number}.</b>'
    body = re.sub(r'<caption><b>Table \d+\.</b>', renumber, body)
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
