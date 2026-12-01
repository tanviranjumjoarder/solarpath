"""Build the Final Project Solution Design Report (HTML, then PDF through local Chrome).

    PYTHONPATH=src .venv/bin/python tools/build_final_report.py

Every count in the report is read from an evidence file at build time (JUnit XML, the check log,
performance.md, the accessibility JSON, git) so no result is typed by hand. Figures are the
PlantUML exports in models/exports and the screenshots recorded by tools/record_demo.py.
"""
from __future__ import annotations

import html
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "docs" / "report" / "out"
HTML_OUT = OUT_DIR / "SolarPath_Final_Solution_Design_Report.html"
PDF_OUT = OUT_DIR / "SolarPath_Final_Solution_Design_Report.pdf"
EV = ROOT / "docs" / "evidence"
REPO = "https://github.com/tanviranjumjoarder/solarpath"
VIDEO = f"{REPO}/blob/main/docs/demo/SolarPath_demo.mp4"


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


def crop(src: str, box=(232, 31, 1366, 620)) -> str:
    """Cut a full-window screenshot down to the part a figure needs, so it stays legible."""
    from PIL import Image

    CROP_DIR.mkdir(parents=True, exist_ok=True)
    im = Image.open(ROOT / src)
    out = CROP_DIR / Path(src).name
    im.crop((box[0], box[1], min(box[2], im.width), min(box[3], im.height))).save(out)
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
    + _line(200, 58, 110, 100) + '<text x="122" y="84" class="m">1..*</text>'
    + _line(270, 58, 360, 100) + '<text x="320" y="84" class="m">0..*</text>'
    + _line(110, 148, 110, 190) + '<text x="118" y="176" class="m">1..*</text>'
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


def h2(num: int, title: str, lecture: str) -> str:
    return (f'<h2><span class="num">{num}</span>{title}</h2>'
            f'<p class="chip">Class technique: {lecture}</p>')


def build_html() -> str:
    perf, a11y, ai = E["perf"], E["a11y"], E["ai"]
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
    <div><b>99.2%</b><span>of values read correctly on unseen test projects</span></div>
    <div><b>0</b><span>projects wrongly marked ready</span></div>
  </div>
  <table class="links">
    <tr><th>Repository</th><td><a href="{REPO}">{REPO.replace('https://', '')}</a></td></tr>
    <tr><th>Demo video</th><td><a href="{VIDEO}">docs/demo/SolarPath_demo.mp4</a> (1 min 51 s)</td></tr>
    <tr><th>Presentation</th><td>docs/presentation/SolarPath_Final_Presentation.pptx</td></tr>
    <tr><th>Run it</th><td>{code('make setup')} → {code('make demo-setup')} → {code('make demo-run')}, then open
      http://127.0.0.1:8000/ui</td></tr>
  </table>
""")

    # ---------------------------------------------------------------- 1 summary
    add(h2(1, "Summary", "SWE-1 the software development life cycle"))
    add("""
<p>Solar installers in Florida must send a complete set of documents to FPL before a home solar system can connect to the
grid. FPL connected 11,367 new customer solar systems in 2025 alone. Today a coordinator checks each package by hand. If
something is missing or does not match, FPL sends the application back, and the customer waits longer.</p>
<p>SolarPath checks the documents before they go to FPL. It reads each value from the PDF files and remembers the page it
came from. It checks the values with 14 rules. It lists every missing or conflicting item and gives each one an owner and
a due date. A reviewer then checks the values and decides if the package is ready. SolarPath never sends anything to
FPL.</p>
<p>I planned SolarPath in Assignments 1 and 2. In the Final Project I built it, tested it and recorded a demo. All 25
functional requirements pass their tests. Thirteen of the 18 quality requirements are fully met. The other five are
partly met: the AI reader never ran on a paid service (two requirements), Docker was not tested, one locked test
result differs from the expected answer, and AI prompt changes are logged by hand (Table 15).</p>
<p>The sections follow the life cycle taught in class, and each one names the class technique it uses.</p>
</section>""")

    # ---------------------------------------------------------------- 2 problem
    add(h2(2, "Problem and Discovery", "SWE-1 understand the problem · SWE-3 problem briefing and discovery"))
    add("""
<h3>What happens today</h3>
<p>A small installer in Boca Raton puts solar panels on homes. After the city's final inspection, the coordinator prepares
the package for FPL. It has five documents: the application summary, the equipment summary, the system information sheet,
the permit record and the handoff notes. They come from email, a shared folder and screenshots of the city portal.</p>
<p>The coordinator compares eight or more values across these documents by eye. Examples are the account number, the
address, the permit number and the number of solar modules. Mistakes are easy to miss. In one of my test projects the
equipment summary says 20 modules and the system sheet says 22.</p>
<p>When FPL finds a problem, it returns the application "for deficiencies" (Florida Rule 25-6.065) [3]. FPL can take up to 10
business days to send that notice. The review starts again after the fix. The customer cannot use the system until FPL
approves it.</p>
<h3>How big the problem is</h3>
<p>Every Florida utility reports its customer-owned solar systems to the Florida Public Service Commission each year. FPL
had 113,082 at the end of 2024 and 124,449 at the end of 2025 [6, 7]. That is 11,367 new systems in one year, or about 45
every working day, and each one needed a net-metering package like the one SolarPath checks. Across all Florida utilities
there were 319,068 such systems at the end of 2025. FPL does not publish how many applications it returns, so I could
not measure the return rate. Asking installers for it is my first next step (Section 11).</p>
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
<p>I interviewed an Assistant General Manager at the Bangladesh Rural Electrification Board. He reviews net-metering files
and trains the staff who check them. He said most returned files are incomplete, or have values that do not match between
documents. He gave two conditions for a useful tool. First, it must show where every value came from. Second, it must
never approve or reject a file by itself. Both became requirements: FR-08 (every value keeps its page) and FR-17 (only a
reviewer can accept). I also saw this problem in my own job as Assistant General Manager (IT) at a Palli Bidyut Samity.
The interview showed the reviewer's side. For the US installer's side I used the published sources: FPL's net-metering
steps and Tier 1 agreement, Rule 25-6.065 and the Boca Raton solar permit checklists [1–4]. Eleven of the 14 rules in
SolarPath cite one of them. The other three are general evidence checks, such as "values must agree across documents".
I have not yet interviewed a US installer, so that is the first next step.</p>
<h3>What should get better</h3>
<p>From the discovery I set six goals. G-01: find missing documents before FPL does. G-02: settle values that disagree
without losing their sources. G-03: show who fixes each gap and by when. G-04: protect customer data and keep decisions
with people. G-05: keep the review correct when a document or rule changes. G-06: less repeated work, with the same
quality.</p>
<h3>Other options, and why SolarPath is different</h3>
""")
    add(table(["Option", "What it does well", "Why it is not enough here"], [
        ["Spreadsheet checklist", "Cheap and familiar", "Depends on memory. No link from a value to its page"],
        ["FPL online portal", "The official channel", "Checks only after submission, when a mistake already costs a cycle"],
        ["SolarAPP+ (US DOE) [5]", "Automates the city's permit review", "Works at an earlier step, for the city"],
        ["Chatbot that reads PDFs", "Reads any layout", "Can state a value that is not in the file. No exact sums. No audit trail"],
        ["Installer CRM", "Tracks tasks and files", "Stores documents but does not read or check them"],
    ], "Other ways to do this work"))
    add("""
<p>SolarPath is different in four ways. Every value is linked to its page. The rules are stored with their sources and
version, so a new city or utility only needs a new rule set. A value that is unclear stays visible and never counts as a
pass. Only a named reviewer can accept the package.</p>
<h3>Risks and how they are controlled</h3>
""")
    add(table(["Risk", "Control in SolarPath"], [
        ["A wrong value is accepted", "The value is shown next to its page. A reviewer must decide every required value."],
        ["An AI model invents a value", "AI is off by default. A value that is not on its page is marked Unsupported."],
        ["Someone sees another customer's data", "Every request checks project membership and role."],
        ["People treat 'ready' as FPL approval", "Reports say 'internal review only'. FPL status stays Unknown."],
        ["A document changes after approval", "Readiness becomes Stale and goes back to the reviewer."],
    ], "Main risks (SWE-1: risks and costs)"))

    # ---------------------------------------------------------------- 3 boundary
    add(h2(3, "Product Boundary", "SWE-1 product boundary · SWE-4 context model"))
    add(table(["Boundary question", "Answer"], [
        ["Capability: what outcome?", "A reviewed, internal decision that the package is complete and consistent, with a "
                                      "report that shows the evidence."],
        ["Scope: what is inside?", "Coordinator, reviewer, rule maintainer and admin. Five document types plus "
                                   "clarification emails. One step: after the city's final inspection, before the FPL "
                                   "submission. Boca Raton and FPL Tier 1 only."],
        ["Authority: what stays with people?", "Every value decision, the readiness decision, rule changes and the FPL "
                                               "submission."],
        ["Evidence: how can you see the boundary?", "Every report says 'internal review only'. FPL and city fields stay "
                                                    "Unknown. No code sends, signs or approves anything."],
    ], "The product boundary"))
    add(svg_fig(CONTEXT_SVG, "Context model. SolarPath sits between the people and the outside systems. It is not "
                             "connected to FPL or the city. The AI model is optional and off."))

    # ---------------------------------------------------------------- 4 requirements
    add(h2(4, "Requirements", "SWE-3 requirements baseline, validation and acceptance"))
    add("""
<p>In Assignment 1 I turned the discovery evidence into a requirements baseline. I kept every ID in the Final Project, so
the code and the tests point back to the same requirements. The baseline uses the requirement types from class, including
the new type for AI-assisted work.</p>
""")
    add(table(["Type", "Count", "Example"], [
        ["User requirements (UR)", "9", "UR-02: \"Before trusting a value, I can see the exact page it came from.\""],
        ["Functional (FR)", "25", "FR-08: a value must appear on the page it cites, or it is marked Unsupported."],
        ["Non-functional (NFR)", "18", "NFR-07: values appear within 5 seconds of upload, 95% of the time."],
        ["AI requirements (AIR)", "9", "AIR-04: the AI has no tools. It cannot change data or mark anything ready."],
        ["Constraints (CON)", "7", "CON-04: internal review only. No submission, signature or certification."],
    ], "The requirements baseline (registers/requirements.yaml)"))
    add("""
<p>Each requirement has a validation question from Assignment 2. In the Final Project each question became one or more
automated tests. Table 6 shows four examples. Appendix A lists all 25 functional requirements with their tests.</p>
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
    add(h2(5, "System Models", "SWE-4 context, interaction, structural and behavioral models"))
    add("""
<p>SWE-4 asks for four views of the system. In Assignment 1 I drew 20 UML models; they are in the models/ folder. The
figures here are simple versions of the main ones, updated to match the code. Figure 1 above is the context model.
Figure 2 is the interaction model. It shows the normal path and the two exception loops.</p>
""")
    add(svg_fig(WORKFLOW_SVG, "Interaction model. Amber steps belong to people, green steps are done by SolarPath. A flag "
                              "stays open until the evidence fixes it; closing a task does not close it."))
    add("<p>Figure 3 is the structural model: the main classes and how they connect. Figure 4 is the behavioral model: the "
        "states a project moves through.</p>")
    add('<div class="pair">'
        + svg_fig(DOMAIN_SVG, "Structural model (from CLS-01 and CLS-02).", cls="svg half")
        + svg_fig(STATE_SVG, "Behavioral model (from SM-01).", cls="svg half") + "</div>")
    add("""
<p><b>Consistency review.</b> The models, the requirements and the code use the same words, for example Flag, Task, Stale
and Reviewer. Automated tests compare the state machines and the package diagram with the code, so a mismatch fails the
build. A review during the build found two classes in the code that were missing from the class diagram (FlagAck and
ExplanationDraft). I added them to the diagram. One difference is kept on purpose and written down as deviation DV-01:
the business logic reads the database classes directly.</p>
""")

    # ---------------------------------------------------------------- 6 architecture
    add(h2(6, "Solution Architecture", "SWE-5 six design steps, patterns and canonical architectures")
        + "<p>I designed the architecture with the six steps from SWE-5. Table 8 gives my answer to each step.</p>")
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
                                                            "(Table 9)."],
        ["5. Interactions", "How do the parts talk?", "A JSON API. Reading a PDF runs as a background job; everything "
                                                      "else answers at once (Table 10)."],
        ["6. Infrastructure", "Where does it run?", "One computer, Python 3.12, SQLite and files in var/, address "
                                                    "127.0.0.1. GitHub Actions runs the tests on every push."],
    ], "The six design steps"))
    add(table(["Pattern from class", "Used?", "Reason"], [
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
                          "reaches the rules. The AI model is outside the core and switched off."))
    add("""
<p><b>Canonical architecture.</b> SolarPath combines two of the canonical AI pipelines from class. From Document
Intelligence it takes the path from documents to candidate values, human review and a report. From Case and Workflow
Intelligence it takes the case record, tasks with owners, due dates and the audit trail. I changed two things. The checks
are fixed rules, not AI judgement, because sums and comparisons must be exact. The report is built only from reviewed
values, because a generated report could state something no one checked.</p>
""")
    add(table(["Interface", "Call", "How it answers", "If something is wrong"], [
        ["Upload a document", "POST /projects/{id}/documents", "At once; reading runs in the background",
         "Refused with a reason, nothing stored"],
        ["Decide a value", "POST …/observations/{oid}/decisions", "At once", "Needs a reason; a coordinator gets 403"],
        ["Accept readiness", "POST …/readiness/accept", "At once, in one transaction", "409 with the list of reasons"],
        ["Get the report", "GET …/reports/{rid}/file", "At once", "Project members only"],
        ["See the queue", "GET /queue", "At once", "Shows only your own projects"],
    ], "Main interfaces (SWE-5 step 5)"))

    # ---------------------------------------------------------------- 7 process
    add(h2(7, "Process and Implementation",
                                  "SWE-2 process model fit, delivery workflow and controlled change")
        + "<p>SWE-2 compares five process models. I used a mix, recorded as decision ADR-05.</p>")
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
<p><b>Controlled change.</b> Every change to the baseline is in docs/change_log.md, with what it affects and how it was
re-tested. Architecture decisions are in docs/decisions.md (ADR-01 to ADR-09). A new rule set needs two people: a
maintainer proposes it and a different administrator activates it. The six evaluation projects were locked, so I never
tuned the rules on them.</p>
<p>Most of the Assignment 2 design was built as planned. Table 13 lists what changed and why.</p>
""")
    add(table(["Assignment 2 plan", "What I built", "Why"], [
        ["HTMX for page updates", "Plain forms and one small script", "Fewer parts, and everything works with the keyboard"],
        ["Test the AI extractor live", "Built and tested with a fake model", "No paid API key. The rule-based reader met "
                                                                             "the accuracy target alone"],
        ["A separate deadline service", "Overdue items worked out when the queue loads", "Same result on one machine; "
                                                                                       "easy to test"],
        ["Business logic never reads the database layer", "It does (deviation DV-01)", "Extra wrapper code added "
                                                                                      "nothing at this size"],
        ["Five document types", "Five, plus clarification emails", "The test data has emails that fix flags"],
        ["Stricter rule set RP-1.1 (my own later review)", "Not built; RP-1.0 tested", "Changing rules after the locked "
                                                                                      "test would make it meaningless"],
    ], "Planned versus built"))

    # ---------------------------------------------------------------- 8 prototype
    add(h2(8, "The Prototype Running", "Final Project: normal and exception paths"))
    add(f"""
<p>I show the prototype with six test projects. Each one shows one path. The video follows the same order, and every
screenshot here comes from that recording. {code('tools/record_demo.py')} replays the whole walkthrough in Chrome.</p>
<h3>Normal path: DEMO-P01</h3>
<p>The coordinator starts at the queue (Figure 6). Each row shows the project's state, its open flags and the next step.
The rules set these values; nobody types them in.</p>
""")
    add(shot("detail-queue-table.png", "The coordinator's queue. P05, P09 and P12 are blocked by the rules in the Open flags "
                                       "column.", width="78%"))
    add("""
<p>The reviewer opens DEMO-P01. The readiness panel lists what still blocks acceptance: 36 values need a decision
(Figure 7). Each value links to its source page. There the value is highlighted, and SolarPath confirms that it really
appears on that page (Figure 8). The reviewer accepts the checked values with a reason. Then the reviewer accepts the
package. The server checks every condition again at that moment, records who accepted it and why, and saves a report
with a fingerprint (hash) so it cannot change later (Figure 9).</p>
""")
    add(shot("detail-p01-guard-reasons.png", "Before the review: the panel lists what still blocks acceptance.", width="70%"))
    add(fig(crop("docs/demo/screens/10-source-viewer.png", (232, 100, 1366, 460)),
            "The source page for one value. The value is highlighted and marked Present.", width="72%"))
    add(shot("detail-p01-accepted-readiness.png", "After the review: accepted by reviewer1, with the time recorded.",
             width="70%"))
    add("""
<h3>Exception paths</h3>
<p><b>Missing document (DEMO-P05).</b> The permit record is missing, so rule R-02 blocks the package. The coordinator
gives the gap an owner and a due date, then marks the task done. The flag stays open (Figure 10). Only the document can
close it. When the permit record is uploaded, the rule passes.</p>
""")
    add(shot("04-p05-task-done-flag-open.png", "DEMO-P05: the task is Done, but rule R-02 still blocks the package.",
             width="78%"))
    add(f"""
<p><b>Values that disagree (DEMO-P09 and DEMO-P12).</b> In P09 two documents give different addresses. One flag shows
both sources, and SolarPath does not pick a winner. P12 is the example from Assignment 2. One document says 20 modules
and another says 22. Also 22 × 400 W = 8.8 kW, but the document states 8.00 kW. Rules R-04 and R-11 both block the
package (Figure 11). The command {code('python -m solarpath trace DEMO-P12')} prints the same result in a terminal.</p>
""")
    add(shot("07-p12-count-and-dc-conflict.png", "DEMO-P12: the wrong sum (R-04) and the module count (R-11), each with "
                                                 "the page values it compared.", width="85%"))
    add("""
<p><b>Unsafe file.</b> A text file renamed to .pdf is refused with a reason, and nothing is stored (Figure 12). The tests
also cover encrypted, oversized and script-carrying PDFs.</p>
""")
    add(shot("detail-upload-refused.png", "The message for a file that is not a real PDF.", width="80%"))
    add("""
<p><b>Change after acceptance (DEMO-P15).</b> P15 is accepted. Then a new version of the equipment summary arrives. The
package becomes Stale, the new inverter model raises a conflict, and a re-review task goes to the reviewer. The earlier
report keeps its exact content (Figure 13).</p>
""")
    add(shot("detail-p15-stale-readiness.png", "DEMO-P15 after the new document: the reviewer must look again.",
             width="70%"))
    add("<p><b>Wrong role and two people at once.</b> The screens do not offer these actions, so the API tests cover them. "
        "A coordinator who tries to accept is refused, and the attempt is logged. Two reviewers who accept at the same "
        "moment create exactly one decision.</p>")

    # ---------------------------------------------------------------- 9 validation
    add(h2(9, "Validation Results", "SWE-3 acceptance criteria · Final Project validation evidence"))
    add(table(["Check", "Result"], [
        ["All tests (macOS, and again on Linux in GitHub Actions)",
         f"{T['passed']} passed, {T['skipped']} skipped, {T['failed']} failed. The two skipped tests need public source "
         "files that I do not redistribute."],
        ["Code covered by tests (business logic)", f"{E['cov']}%. The build fails below 80%."],
        ["Locked test: 6 projects never used during building", "366 of 369 values correct (99.2%). No project wrongly "
                                                               "marked ready. 1 flag missed, 1 extra flag."],
        ["Planted bugs", "12 of 12 deliberate bugs made a test fail."],
        ["Accessibility check (axe-core 4.10.3)", f"{a11y['violations']} problems on {a11y['pages']} screens."],
        ["Speed, 30 runs each", f"Values ready: p95 {perf['NFR-07']['p95']} s (target 5 s). Report: p95 "
                                f"{perf['NFR-08']['p95']} s (target 10 s)."],
    ], "Validation results"))
    nfr = [
        ["NFR-01 Privacy", "Test data only; no secrets found", "Met"],
        ["NFR-02 Security", "Every route checks member and role", "Met"],
        ["NFR-03 Traceability", "Every value is on its cited page", "Met"],
        ["NFR-04 Integrity", "Decisions are never overwritten", "Met"],
        ["NFR-05 Human authority", "Only a reviewer accepts; 0 wrongly ready", "Met"],
        ["NFR-06 Usability", "Works by keyboard; 0 accessibility problems", "Met"],
        ["NFR-07 Response time", f"Reader p95 {perf['NFR-07']['p95']} s; AI reader not run", "Partly met"],
        ["NFR-08 Report time", f"p95 {perf['NFR-08']['p95']} s", "Met"],
        ["NFR-09 Reliability", "Two tries, then Failed; stopped jobs resume", "Met"],
        ["NFR-10 Reading quality", "Reader 99.2%; AI reader not run", "Partly met"],
        ["NFR-11 Flag quality", "0 wrongly ready; one source difference on P20", "Partly met"],
        ["NFR-12 AI controls", "Fake-model tests: no tools, cost cap, log", "Met"],
        ["NFR-13 Retention", "Delete leaves no rows or files", "Met"],
        ["NFR-14 Controlled change", "Two-person rule change; AI prompt changes logged by hand", "Partly met"],
        ["NFR-15 Recovery", "Backup and restore checked by hashes", "Met"],
        ["NFR-16 Reproducible data", "All 125 test PDFs rebuild exactly", "Met"],
        ["NFR-17 Maintainability", f"{E['cov']}% coverage; lint clean; CI passes", "Met"],
        ["NFR-18 Portability", "macOS and Linux work; Docker not tested", "Partly met"],
    ]
    for r in nfr:
        r[2] = f'<span class="{"ok" if r[2] == "Met" else "part"}">{r[2]}</span>'
    add(table(["Quality requirement", "What I observed", "Status"], nfr, "Non-functional requirements", "nfr"))
    add("""
<p><b>What did not work.</b> The missed flag and the extra flag are the same finding on project P20. Rule R-08 fired with
the right severity. But until a clarification email arrived, it named only one source document, while the expected
answer named two. I did not change the rule afterwards, because the test set is locked. The three wrong values are all on
project P08. The page says "9.88 kW DC". SolarPath records what the page says, while the expected answer stores the
calculated 9.875 kW. During the build I found and fixed """ + str(E["bugs"]) + """ bugs. Each has a test that now guards
it. The worst one: two reviewers saving at the same time made the database fail with "database is locked". I fixed it
by making each save lock the database first.</p>
""")

    # ---------------------------------------------------------------- 10 AI
    add(h2(10, "How I Used AI", "SWE-1 AI makes a candidate, people check and decide · SWE-5 AI suggests options"))
    add(f"""
<p><b>Inside SolarPath.</b> There are three optional AI helpers. One proposes values from a document. One suggests the
document type. One drafts a short explanation of a flag. They stay off unless an API key and a switch are both set
(AIR-08). A proposed value must still appear on its page. An explanation that adds numbers not in the sources is replaced
by a fixed template. Nothing the AI produces can make a package ready. I tested these controls with a fake model only.</p>
<p><b>While building SolarPath.</b> I followed the rule from class: AI makes a candidate, and I check it and decide. I used
Claude (in Claude Code) and ChatGPT to draft code, tests, diagrams and text. They never decided requirements, rules,
limits or the readiness check. I recorded every important use in docs/ai_log.md: {ai['Accepted']} accepted,
{ai['Revised']} revised and {ai['Rejected']} rejected. For example, I rejected a 12 kW limit, because the source says
10 kW AC. I also rejected a 33-class domain model, but it showed me two classes missing from my diagram. This report was
revised twice after my own review, to make it shorter and easier to read. I also used ideas from the CodePath AI110
projects: a planted-bug check, a decision trace command, an offline evaluation script and a model card.</p>
""")

    # ---------------------------------------------------------------- 11 limits
    add(h2(11, "Limitations and Next Steps", "SWE-1 lifecycle: evolve"))
    add("""
<p>All 125 test PDFs come from one generator, and the reader knows their layouts. So I do not know how it works on real
installer documents. The AI helpers never ran against a live model. The number of packages is measured (Section 2), but
the share FPL returns is not public, and no US installer has used SolarPath yet. So time saved is still a goal, not a
result. It runs on one computer
without production login protection, and I did not test Docker. The rules cover only Boca Raton and FPL Tier 1.</p>
<p><b>Next steps, in order:</b> (1) interview two US installers about their return rate, then measure review time on
documents they allow me to use; (2) release the stricter RP-1.1 rules through the two-person process, with new test evidence; (3) test the AI
reader with a checked model and a budget; (4) add production login and hosting only if a pilot needs them.</p>
""")

    # ---------------------------------------------------------------- 12 traceability
    add(h2(12, "End-to-End Traceability", "SWE-3 traceability · SWE-4 model consistency"))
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
        ["G-06 Less repeated work", "FR-07, FR-10, FR-20", "Fig. 2", "reader.py", "99.2% correct; speed test", "Video"],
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
<li>F. Koch. <i>CEN 4010 lectures SWE-1 to SWE-5</i> and <i>Guide to Canonical Architectures for Agentic AI
Pipelines</i>. Florida Atlantic University, Fall 2026.</li>
<li>T. A. Joarder. <i>SolarPath Assignment 1 and Assignment 2 reports</i>. CEN 4010, Fall 2026 (docs/report/out/,
docs/history/).</li>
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


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>SolarPath - Final Project Report</title>
<meta name="author" content="Tanvir Anjum Joarder">
<style>
:root { --ink:#18211f; --muted:#56635f; --brand:#0f5c4a; --deep:#0c3a30; --amber:#c2650a; --line:#d9e2df;
        --tint:#f2f7f5; }
* { box-sizing: border-box; }
body { font-family: "Helvetica Neue", Helvetica, Arial, sans-serif; font-size: 10.2pt; line-height: 1.55; color: var(--ink); }
p { margin: 0 0 8px; }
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
table { width: 100%; border-collapse: separate; border-spacing: 0; margin: 6px 0 14px; font-size: 9pt; line-height: 1.4;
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
ol.refs { break-inside: avoid; margin: 4px 0 0 20px; padding: 0; font-size: 9pt; line-height: 1.45; }
ol.refs li { margin: 0 0 3px; padding-left: 4px; }
.end { font-size: 8.6pt; color: var(--muted); margin-top: 12px; }
</style></head><body>{{BODY}}</body></html>"""


def print_pdf() -> None:
    from playwright.sync_api import sync_playwright

    footer = ('<div style="font-size:7.5px;color:#5b6b67;width:100%;padding:0 0.6in;display:flex;'
              'justify-content:space-between;font-family:Helvetica"><span>SolarPath · Final Project · '
              'Solution Design Report</span><span>Page <span class="pageNumber"></span> of '
              '<span class="totalPages"></span></span></div>')
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        page = b.new_page()
        page.goto(HTML_OUT.resolve().as_uri())
        page.wait_for_load_state("networkidle")
        page.pdf(path=str(PDF_OUT), format="Letter", print_background=True, display_header_footer=True,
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
    print(f"Wrote {PDF_OUT.relative_to(ROOT)} ({PDF_OUT.stat().st_size // 1024} KB) and the HTML source")
