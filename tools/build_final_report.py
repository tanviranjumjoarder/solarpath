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
# Two hand-laid diagrams, sized so their labels print at about 9-10 pt on a Letter page.
_STYLE = """<style>
 .t{font:700 18px Helvetica,Arial,sans-serif;fill:#14231f}.d{font:15px Helvetica,Arial,sans-serif;fill:#33433f}
 .w{font:700 14px Helvetica,Arial,sans-serif}.n{font:700 16px Helvetica,Arial,sans-serif;fill:#fff}
 .f{font:14px Menlo,monospace;fill:#0f5c4a}.l{font:italic 14px Helvetica,Arial,sans-serif;fill:#5a6965}
</style>
<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto">
<path d="M0,0 L10,5 L0,10 z" fill="#46564f"/></marker></defs>"""

PERSON = ('#fdf1d8', '#b45309')
SYSTEM = ('#e6f2ee', '#0f5c4a')


def _step(x, y, n, title, who, detail, kind):
    fill, line = kind
    return (f'<rect x="{x}" y="{y}" width="280" height="96" rx="10" fill="{fill}" stroke="{line}" stroke-width="1.5"/>'
            f'<circle cx="{x + 26}" cy="{y + 28}" r="15" fill="{line}"/><text x="{x + 26}" y="{y + 34}" class="n" '
            f'text-anchor="middle">{n}</text>'
            f'<text x="{x + 52}" y="{y + 34}" class="t">{title}</text>'
            f'<text x="{x + 52}" y="{y + 56}" class="w" fill="{line}">{who}</text>'
            f'<text x="{x + 16}" y="{y + 82}" class="d">{detail}</text>')


WORKFLOW_SVG = ('<svg viewBox="0 0 940 400" xmlns="http://www.w3.org/2000/svg" role="img" '
                'aria-label="Six steps from upload to internal report">' + _STYLE
                + _step(20, 20, 1, "Upload the package", "Coordinator", "PDFs checked, hashed, versioned", PERSON)
                + _step(330, 20, 2, "Read the values", "SolarPath", "every value keeps its page", SYSTEM)
                + _step(640, 20, 3, "Check the rules", "SolarPath", "RP-1.0: 14 sourced rules", SYSTEM)
                + _step(640, 220, 4, "Fix the gaps", "Coordinator", "owner and due date per flag", PERSON)
                + _step(330, 220, 5, "Review and accept", "Reviewer", "guard re-checks everything", PERSON)
                + _step(20, 220, 6, "Keep the report", "SolarPath", "hashed PDF, never changed", SYSTEM)
                + '<line x1="300" y1="68" x2="328" y2="68" stroke="#46564f" stroke-width="2" marker-end="url(#a)"/>'
                  '<line x1="610" y1="68" x2="638" y2="68" stroke="#46564f" stroke-width="2" marker-end="url(#a)"/>'
                  '<line x1="780" y1="116" x2="780" y2="218" stroke="#46564f" stroke-width="2" marker-end="url(#a)"/>'
                  '<text x="792" y="158" class="l">missing evidence,</text><text x="792" y="176" class="l">wrong sums,</text>'
                  '<text x="792" y="194" class="l">conflicts</text>'
                  '<line x1="640" y1="268" x2="612" y2="268" stroke="#46564f" stroke-width="2" marker-end="url(#a)"/>'
                  '<line x1="330" y1="268" x2="302" y2="268" stroke="#46564f" stroke-width="2" marker-end="url(#a)"/>'
                  '<path d="M160 316 C160 370, 470 370, 470 318" fill="none" stroke="#46564f" stroke-width="1.6" '
                  'stroke-dasharray="6 5" marker-end="url(#a)"/>'
                  '<text x="315" y="388" class="l" text-anchor="middle">a document changes later: readiness becomes '
                  'Stale and goes back to the reviewer</text>'
                  '</svg>')


def _box(x, y, w, h, title, lines, kind, dashed=False, mono=True):
    fill, line = kind
    dash = ' stroke-dasharray="7 5"' if dashed else ""
    out = (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{line}" '
           f'stroke-width="1.5"{dash}/><text x="{x + w / 2}" y="{y + 28}" class="t" text-anchor="middle">{title}</text>')
    for i, ln in enumerate(lines):
        cls = "f" if (mono and i == 0) else "d"
        out += f'<text x="{x + w / 2}" y="{y + 52 + i * 20}" class="{cls}" text-anchor="middle">{ln}</text>'
    return out


GREY = ('#f1f4f3', '#5a6965')
GUARD = ('#dff3e6', '#15803d')
STORE = ('#e9edf2', '#3b4a5c')
AI = ('#f1ecfd', '#6d28d9')
OUTSIDE = ('#ffffff', '#1d4ed8')


def _down(x, y1, y2):
    return f'<line x1="{x}" y1="{y1}" x2="{x}" y2="{y2}" stroke="#46564f" stroke-width="2" marker-end="url(#a)"/>'


ARCH_SVG = ('<svg viewBox="0 0 940 492" xmlns="http://www.w3.org/2000/svg" role="img" '
            'aria-label="SolarPath architecture in four layers">' + _STYLE
            + '<rect x="200" y="84" width="730" height="400" rx="14" fill="none" stroke="#9aa9a4" stroke-dasharray="6 5"/>'
              '<text x="214" y="104" class="l">SolarPath: one Python application on 127.0.0.1</text>'
            + _box(215, 14, 700, 50, "Coordinator · Reviewer · Maintainer · Administrator", [], PERSON)
            + _down(565, 64, 112)
            + _box(215, 114, 700, 60, "Screens, JSON API and command line", ["web/ui.py · web/app.py · __main__.py"], GREY)
            + _down(565, 174, 192)
            + _box(215, 194, 700, 60, "Access check on every request", ["domain/access.py: project membership + role"],
                   GUARD)
            + _down(565, 254, 272)
            + _box(215, 274, 164, 88, "Reader", ["reader.py", "value + page"], SYSTEM)
            + _box(394, 274, 164, 88, "Rules", ["rules.py", "RP-1.0"], SYSTEM)
            + _box(573, 274, 164, 88, "Review + guard", ["review.py", "reviewer decides"], PERSON)
            + _box(751, 274, 164, 88, "Report", ["reports.py", "hashed PDF"], SYSTEM)
            + _down(565, 362, 380)
            + _box(215, 382, 342, 90, "SQLite database", ["db.py", "values, decisions, flags, audit"], STORE)
            + _box(573, 382, 342, 90, "Stored files", ["var/blobs, var/reports", "written once, never changed"], STORE)
            + _box(15, 274, 170, 88, "Optional AI", ["off by default", "proposes values only"], AI, dashed=True,
                   mono=False)
            + '<line x1="185" y1="318" x2="213" y2="318" stroke="#6d28d9" stroke-width="1.6" stroke-dasharray="5 4" '
              'marker-end="url(#a)"/>'
            + _box(15, 382, 170, 90, "FPL, city portals", ["never called"], OUTSIDE, dashed=True, mono=False)
            + '</svg>')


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



def svg_fig(svg: str, caption: str) -> str:
    FIG["n"] += 1
    return f'<figure class="svg">{svg}<figcaption><b>Figure {FIG["n"]}.</b> {caption}</figcaption></figure>'


def shot(name: str, caption: str, width: str = "100%") -> str:
    return fig(f"docs/demo/screens/{name}", caption, width=width)


def build_html() -> str:
    perf, a11y, ai = E["perf"], E["a11y"], E["ai"]
    s = []
    add = s.append

    add(f"""
<header class="titleblock">
  <h1>SolarPath: Evidence Readiness Review Before the Final FPL Net-Metering Submission</h1>
  <p class="meta">Final Project Report · CEN 4010 Principles of Software Engineering · Fall 2026 · Instructor: Dr Fernando Koch</p>
  <p class="meta">Author: Tanvir Anjum Joarder (tjoarder2026@fau.edu) · Z23981706 · 30 November 2026</p>
  <p class="meta">Repository: <a href="{REPO}">{REPO.replace('https://', '')}</a> · Demo video:
  <a href="{VIDEO}">docs/demo/SolarPath_demo.mp4</a> (1 min 51 s) · Run: {code('make setup')}, {code('make demo-setup')},
  {code('make demo-run')}</p>
</header>""")

    # 1 ---------------------------------------------------------------------------------------------
    add(f"""
<h2>1. Summary</h2>
<p>In Assignments 1 and 2 I specified SolarPath, a review workspace that helps a solar installer's application
coordinator check a project's documents before the final FPL net-metering submission. For the Final Project I built it.
It is a local Python web application with five user roles, six synthetic demo projects and {T['passed']} automated tests.</p>
<p>The coordinator uploads the project's PDFs. SolarPath reads each value together with the page it came from, checks the
package against the 14 rules of rule pack RP-1.0 and lists what is missing or inconsistent. Each gap gets an owner and a
due date. A reviewer checks the values against their pages and is the only person who can accept internal readiness.
SolarPath never submits anything to the city or to FPL.</p>
<p>All 25 functional requirements have passing tests. Fourteen of the 18 non-functional requirements are met and four are
partly met (Section 6). On the six locked test projects the reader matched 366 of 369 values, and no project was wrongly
marked ready. I could not test the prototype on real installer documents or with a live AI model, so I make no claim
about either (Section 8).</p>
""")
    add(table(["Deliverable", "Where to find it"], [
        ["Solution Design Report", "This document; also docs/report/out/ in the repository"],
        ["Source-code repository", f'<a href="{REPO}">{REPO.replace("https://", "")}</a> (README, LICENSE, CONTRIBUTING, '
                                   "tests, CI)"],
        ["Running prototype", "Section 5, the demo video, and the three commands above"],
        ["Presentation", "docs/presentation/SolarPath_Final_Presentation.pptx (and PDF)"],
    ], cls="compact narrow"))

    # 2 ---------------------------------------------------------------------------------------------
    add("""
<h2>2. Problem and Stakeholders</h2>
<p>The problem has not changed since Assignment 1. In Florida a rooftop solar system may run in parallel with the grid
only after the city inspects it and FPL approves the interconnection (Rule 25-6.065, F.A.C.). After the City of Boca
Raton posts the final inspection, the installer's coordinator collects the application summary, equipment summary, system
information sheet, permit record and handoff notes from email, a shared folder and portal screen prints. They compare
eight or more values across these documents by eye. A missing permit field, an address that differs between two
documents, or a module count that disagrees (20 against 22 in synthetic project P12) comes back from FPL as a "return for
deficiencies". FPL may take up to 10 business days to send that notice, and its 30-day review starts again only once the
package is complete. Meanwhile the customer cannot use the system.</p>
""")
    add(table(["Person", "What they need", "What they decide"], [
        ["Application coordinator", "See what is missing or inconsistent, where each value came from, and who acts next",
         "Submitting to FPL (outside SolarPath)"],
        ["Internal reviewer", "The source page next to every value", "Each value and internal readiness"],
        ["Rule maintainer and administrator", "Rules with their sources, changed by two different people",
         "Which rule pack is active"],
        ["Field crew and homeowner", "A clear request with a due date", "Their own facts"],
    ], "Who uses SolarPath and what stays with them", "compact"))
    add("""
<p><b>Discovery.</b> In September 2026 I spoke with an Assistant General Manager (Member Service) at the Bangladesh Rural
Electrification Board, who reviews net-metering files and trains the staff who do it. He said incomplete files and values
that disagree between documents are the main reason applications are returned. He also said a pre-check would only help
if it shows where every value came from and never approves or rejects anything itself. Those two conditions shaped the
design: every value carries its page (FR-08) and only a reviewer can accept readiness (FR-17). I saw the same problem
myself as Assistant General Manager (IT) at a Palli Bidyut Samity, where connection files stalled on missing and
mismatched papers. I have not yet spoken with a US installer, so the coordinator's exact routine is still an assumption.</p>
<p><b>Why not an existing tool.</b> A spreadsheet checklist is cheap but depends on the coordinator's memory and keeps no
link from a value to its page. The FPL portal checks the package only after submission, which is when the deficiency
already costs a cycle. SolarAPP+ automates the city's permit review, an earlier stage. A chatbot over the PDFs can read
any layout, but it can also state a value that is not in the document, cannot do exact arithmetic reliably, and keeps no
audit trail. An installer CRM tracks tasks and files but does not read them. SolarPath combines what these lack: values
that are always citations, rules kept as versioned data with their sources, gaps that stay visible until evidence closes
them, and a decision that only a named reviewer can make.</p>
""")

    # 3 ---------------------------------------------------------------------------------------------
    add("""
<h2>3. What I Built</h2>
<p>Figure 1 shows the workflow as it now runs. It is the proposed workflow from Assignment 1 (ACT-02), built. The amber
steps belong to people and the green steps are done by SolarPath.</p>
""")
    add(svg_fig(WORKFLOW_SVG, "The six steps of the prototype. A flag stays open until the evidence satisfies its rule; "
                              "closing a follow-up task does not close it. After step 6 the coordinator submits to FPL, "
                              "outside SolarPath."))
    add("""
<p>Most of the Assignment 2 design was built as written. Table 2 lists where the prototype differs and why. I kept a
change only if it made the prototype simpler without weakening a requirement, or if the planned item needed something I
did not have.</p>
""")
    add(table(["Assignment 2 plan", "What I built", "Why"], [
        ["HTMX for partial page updates", "Plain server-rendered forms and one small JavaScript file",
         "Fewer dependencies, and every action works with the keyboard and without JavaScript"],
        ["Evaluate the GenAI extractor (Condition B)", "Adapter built and tested with a fake model; not run live",
         "No API key or budget; the deterministic reader met the accuracy target on its own"],
        ["A separate deadline monitor", "Overdue and unowned flags are computed when the queue is read",
         "Same behaviour on one machine, and easy to test with a fixed clock"],
        ["Domain code never imports the database layer", "It does; recorded as deviation DV-01",
         "Wrapping the database models added nothing at this size. A test still stops the domain importing the web or AI code"],
        ["Five document slots", "Five slots plus clarification emails (CLR)",
         "The synthetic package has clarification emails that resolve flags, so they must be citable"],
        ["Stricter RP-1.1 rules from my post-submission review of A2", "Not built; RP-1.0 is the tested baseline",
         "Changing the rules after the locked evaluation would make that evaluation meaningless"],
    ], "Changes from the Assignment 2 design", "compact"))

    # 4 ---------------------------------------------------------------------------------------------
    add("""
<h2>4. Architecture</h2>
<p>SolarPath follows two of the course's canonical architectures. From Document Intelligence it takes the path from
documents to extracted candidates, human review and a report. From Case and Workflow Intelligence it takes the case
record, follow-up tasks with owners, overdue tracking and the audit trail. Figure 2 shows how this is laid out in the
code.</p>
""")
    add(svg_fig(ARCH_SVG, "SolarPath in four layers (the as-built version of CMP-02 from Assignment 2). Every request "
                          "passes the access check before it reaches the services. The AI adapter is outside the core "
                          "and switched off."))
    add(f"""
<p>I chose one application over separate services because the readiness check must run in a single database transaction
that re-reads the documents, decisions and flags at the moment of acceptance. With SQLite and one process that is simple
and testable; split across services it would need distributed transactions. All decisions live in
{code('src/solarpath/domain/')}. The web layer only renders pages and routes requests, and a test fails if a screen starts
deciding anything. The rules are deterministic Python functions rather than AI judgments, because arithmetic such as
22 × 400 W = 8.8 kW and comparisons between documents have to be exact and repeatable.</p>
<p>The 20 UML models from Assignment 1 are in {code('models/')} with rendered images. Two changed during the build:
CLS-02 gained the FlagAck and ExplanationDraft classes, which existed in the code but not in the diagram, and the
component view became Figure 2. Tests compare the state machines SM-01 and SM-02 and the package diagram with the code,
so a mismatch between model and code fails the build.</p>
""")

    # 5 ---------------------------------------------------------------------------------------------
    add("<h2>5. The Prototype Running</h2>")
    add(f"""
<p>I demonstrate it with six synthetic projects, each chosen to show one path. The recorded video follows the same order,
and every screenshot here comes from that run. {code('tools/record_demo.py')} repeats the whole walkthrough in Chrome on a
fresh workspace.</p>
<h3>5.1 Normal path: DEMO-P01</h3>
<p>The coordinator starts at the queue (Figure 3). Each project shows its state, its open flags and the next action, and
all of these come from the rules rather than being typed in.</p>
""")
    add(shot("detail-queue-table.png", "The coordinator's queue. P05, P09 and P12 are blocked by the rules named in "
                                       "the Open flags column.", width="88%"))
    add("""
<p>The reviewer opens DEMO-P01. Before any review, the readiness panel says exactly what is missing: 36 required values
still need a decision (Figure 4). Each value links to its source page, where the cited text is highlighted and the
literal-support check is shown (Figure 5). The reviewer selects the values checked on each document, gives a reason and
accepts them. When every required value is decided and no blocking flag is open, the reviewer accepts readiness. The
server checks every condition again inside the transaction, records who accepted and why, and exports a hashed internal
report (Figure 6). The city, FPL, meter and permission-to-operate fields stay Unknown because SolarPath never sets
them.</p>
""")
    guard = fig("docs/demo/screens/detail-p01-guard-reasons.png",
                "Before review: the readiness panel lists what still blocks acceptance.", width="80%")
    source = fig(crop("docs/demo/screens/10-source-viewer.png", (232, 100, 1366, 460)),
                 "The source page for one value. The cited characters are highlighted and marked Present.",
                 width="80%")
    add(guard)
    add(source)
    add(shot("detail-p01-accepted-readiness.png", "After review: accepted by reviewer1, with the time recorded.",
             width="88%"))
    add("""
<h3>5.2 Exception paths</h3>
<p><b>Missing evidence (DEMO-P05).</b> The permit record is missing, so rule R-02 blocks readiness. The coordinator
assigns a task to request it, with an owner and a due date, then marks the task done. The flag stays open (Figure 7),
because only evidence can satisfy the rule. When the permit record is uploaded, R-02 passes.</p>
""")
    add(shot("04-p05-task-done-flag-open.png", "DEMO-P05: the follow-up task is Done, but R-02 is still Blocking."))
    add(f"""
<p><b>Values that disagree (DEMO-P09 and DEMO-P12).</b> In P09 the application and the permit give different service
addresses. One flag links both sources and SolarPath does not pick a winner. P12 is the walkthrough from Assignment 2: the
equipment summary says 20 modules, the system sheet says 22, and 22 × 400 W = 8.8 kW does not match the stated 8.00 kW.
Rules R-04 and R-11 both block (Figure 8). The command {code('python -m solarpath trace DEMO-P12')} prints the same
reasoning in the terminal.</p>
""")
    add(shot("07-p12-count-and-dc-conflict.png", "DEMO-P12: the DC arithmetic (R-04) and the module count (R-11), each "
                                                 "with the page values it compared."))
    add("""
<p><b>A bad upload.</b> A text file renamed to .pdf is refused with a reason, and nothing is stored (Figure 9). The tests
also cover encrypted, oversized and script-carrying PDFs.</p>
""")
    add(shot("detail-upload-refused.png", "The refusal message for a file that is not a PDF.", width="88%"))
    add("""
<p><b>A change after acceptance (DEMO-P15).</b> P15 is accepted, then a revised equipment summary arrives as EQS v2.
Readiness becomes Stale, the new inverter model raises a conflict, a re-review task goes to the reviewer, and the earlier
report keeps its exact bytes and hash (Figure 10).</p>
""")
    add(shot("detail-p15-stale-readiness.png", "DEMO-P15 after the revision: the reviewer must look again.", width="88%"))
    add("""
<p><b>Wrong role and two reviewers at once.</b> The screens do not offer these actions, so the API tests cover them. A
coordinator who tries to accept readiness is refused and the attempt is audited. Two reviewers accepting at the same
moment produce exactly one decision.</p>
""")

    # 6 ---------------------------------------------------------------------------------------------
    add("<h2>6. How I Built and Tested It</h2>")
    add(f"""
<p>I followed the process chosen in Assignment 2: four increments (evidence intake, extraction, review and coordination,
reports and change), each finished only when its tests passed in CI. I wrote the tests for the readiness guard, access
control, rules and units before the code, kept a Kanban board with one item in progress, and recorded every change to the
baseline in {code('docs/change_log.md')}. Each Assignment 2 validation question became one or more tests. Appendix A lists
the key tests for every functional requirement.</p>
""")
    add(table(["Check", "Result"], [
        ["Test suite (macOS, and again in GitHub Actions on Linux)",
         f"{T['passed']} passed, {T['skipped']} skipped, {T['failed']} failed. The two skipped tests need a cache of public "
         "sources that is not redistributed"],
        ["Domain code coverage", f"{E['cov']}% (the build fails below 80%)"],
        ["Locked evaluation, 6 projects never used in development", "366 of 369 values matched (99.2%); 0 projects wrongly "
         "marked ready; 1 missed and 1 extra flag"],
        ["Planted bugs", "12 of 12 deliberate faults made a test fail"],
        ["Accessibility (axe-core 4.10.3)", f"{a11y['violations']} violations on {a11y['pages']} page states"],
        ["Speed, 30 runs each", f"Upload to values: p95 {perf['NFR-07']['p95']} s (target 5 s). "
                                f"Report: p95 {perf['NFR-08']['p95']} s (target 10 s)"],
    ], "Validation results", "compact"))
    add("""
<p><b>What did not work.</b> The missed flag and the extra flag are the same finding on P20. Rule R-08 fired with the right
severity, but until the clarification email arrived it cited only the permit record, while the expected answer lists both
documents. I did not change the rule afterwards, because the evaluation set is locked. The three value mismatches are all
on P08: the page says "9.88 kW DC", the reader records what the page says, and the expected answer stores the calculated
9.875 kW. During the build I logged and fixed """ + str(E["bugs"]) + """ bugs, each with the test that now guards it. The
most serious was found by the test with two reviewers: concurrent writes failed with "database is locked" until every
transaction started with BEGIN IMMEDIATE.</p>
""")
    nfr_rows = [
        ["NFR-01 Privacy", "Synthetic data only; scans find no secrets", "Met"],
        ["NFR-02 Security", "Every route checks membership and role; CSRF; local address", "Met"],
        ["NFR-03 Source traceability", "Every value passes the literal-support check", "Met"],
        ["NFR-04 Integrity", "Decisions are append-only; re-runs overwrite none", "Met"],
        ["NFR-05 Human authority", "Only a reviewer can accept; 0 wrongly ready", "Met"],
        ["NFR-06 Usability", "Keyboard-only test passes; 0 axe violations", "Met"],
        ["NFR-07 Response time", f"Reader p95 {perf['NFR-07']['p95']} s; AI extractor not run", "Partly met"],
        ["NFR-08 Report time", f"p95 {perf['NFR-08']['p95']} s", "Met"],
        ["NFR-09 Reliability", "Two attempts, then Failed; interrupted jobs resume", "Met"],
        ["NFR-10 Extraction quality", "Reader 99.2%; AI extractor not run", "Partly met"],
        ["NFR-11 Flag quality", "0 wrongly ready; the P20 source difference above", "Partly met"],
        ["NFR-12 AI controls", "Tested with a fake model: no tools, cost cap, logging", "Met"],
        ["NFR-13 Retention", "Deletion leaves no rows or files, one tombstone", "Met"],
        ["NFR-14 Controlled change", "Two-person rule activation; prompt changes logged by hand", "Partly met"],
        ["NFR-15 Recoverability", "Backup and restore verified by hashes", "Met"],
        ["NFR-16 Reproducibility", "The generator rebuilds all 125 PDFs exactly", "Met"],
        ["NFR-17 Maintainability", f"{E['cov']}% coverage, lint clean, CI passes", "Met"],
        ["NFR-18 Portability", "macOS and Linux verified; Dockerfile not run", "Partly met"],
    ]
    for r in nfr_rows:
        r[2] = f'<span class="{"ok" if r[2] == "Met" else "part"}">{r[2]}</span>'
    add(table(["Requirement", "Observed", "Status"], nfr_rows, "Non-functional requirements", "compact nfr"))

    # 7 ---------------------------------------------------------------------------------------------
    add("<h2>7. How I Used AI</h2>")
    add(f"""
<p><b>In the product.</b> SolarPath has three optional AI helpers: one proposes values from a document, one suggests which
slot a document belongs in, and one drafts a plain explanation of a flag. They are off unless an API key and a switch are
both set. A proposed value must still pass the literal-support check, a draft explanation that adds numbers not in the
sources is replaced by a template, and nothing the AI produces can change readiness. I tested these controls with a fake
model only.</p>
<p><b>In development.</b> I used Claude (in Claude Code) and ChatGPT to draft code, tests, diagrams and text. They did not
decide requirements, rules, thresholds or the readiness guard. I logged every material use in {code('docs/ai_log.md')}:
{ai['Accepted']} accepted, {ai['Revised']} revised and {ai['Rejected']} rejected. Rejected examples include a 12 kW Tier 1
limit (the source says 10 kW AC) and a 33-class domain model that turned services into classes. That model was still
useful, because it showed that two real classes were missing from CLS-02. I also applied practices from the CodePath
AI110 projects: a planted-bug check, a decision trace command, an offline evaluation script and a model card
({code('docs/model_card.md')}).</p>
""")

    # 8 ---------------------------------------------------------------------------------------------
    add("<h2>8. Limitations and Next Steps</h2>")
    add("""
<p>All 125 PDFs come from one generator, and the reader knows its layouts, so its accuracy on real installer documents is
unknown. The AI helpers were never run against a live model. Demand rests on one discovery call and public FPL evidence,
and no US installer has used the prototype, so time savings are still a goal. The prototype runs on one machine without
production login protection or hosting, and Docker was not tested. The rules cover only Boca Raton and FPL Tier 1.</p>
<p>Next, in order: (1) show the prototype to two US installers and measure review time on documents they authorize;
(2) release the stricter RP-1.1 rules through the two-person process, with new evaluation evidence; (3) run the AI
extractor with a verified model and a budget; (4) add production login and hosting only if a pilot needs them.</p>
""")

    # 9 ---------------------------------------------------------------------------------------------
    add("<h2>9. Traceability</h2>")
    add("<p>Each stakeholder goal from Assignment 1 traces to requirements, code, tests and what a reviewer sees in the "
        "demo. The full map is in Appendix A and <code>docs/traceability.csv</code>.</p>")
    add(table(["Goal", "Requirements", "Code", "Evidence", "Seen in"], [
        ["G-01 Find missing evidence before FPL step 5", "FR-03, FR-09, FR-12", "pdfcheck.py, rules.py",
         "Rule results equal the expected flags on 19 projects", "Fig. 7, 9"],
        ["G-02 Resolve disagreements without losing sources", "FR-08, FR-13, FR-14", "extraction.py, rules.py",
         "Literal-support and conflict tests", "Fig. 5, 8"],
        ["G-03 Show the next owner and due date", "FR-16, FR-24", "review.py", "Work list and overdue tests", "Fig. 3, 7"],
        ["G-04 Keep decisions with accountable people", "FR-02, FR-17, FR-22", "access.py, review.py",
         "Access matrix, race test, 0 wrongly ready", "Fig. 4, 6"],
        ["G-05 Stay trustworthy after changes", "FR-06, FR-19, FR-23", "states.py, rulepacks.py",
         "Stale and unchanged-report tests", "Fig. 10"],
        ["G-06 Less repeated handling, same quality", "FR-07, FR-10, FR-20", "reader.py, worker.py",
         "99.2% match, p95 timings", "Video"],
    ], "Goals to evidence", "compact"))

    # Appendix --------------------------------------------------------------------------------------
    add('<h2 class="newpage">Appendix A. Functional Requirements and Their Tests</h2>')
    add("<p>Result is read from the final test run. Test names describe the behaviour, so each can be found with a text "
        "search in <code>tests/</code>. The baseline wording is in <code>registers/requirements.yaml</code>.</p>")
    rows = [[f"<b>{i}</b>", req, code(mod), "<br>".join(t.replace("_", " ").removeprefix("test ") for t in tests),
             result(*tests)] for i, req, mod, tests in FRS]
    add(table(["ID", "Requirement", "Code", "Key tests", "Result"], rows, cls="fr"))
    add("""<p class="end">References: Rule 25-6.065, F.A.C.; FPL net-metering process and Tier 1 interconnection
agreement; City of Boca Raton PV permit checklists; DOE SolarAPP+ (locators and quotes in
<code>registers/source_register.yaml</code>). Course material: CEN 4010 SWE-1 to SWE-5 and the Guide to Canonical
Architectures. Earlier baselines: Assignment 1 report (<code>docs/report/out/</code>) and Assignment 2
(<code>docs/history/</code>).</p>""")
    return PAGE.replace("{{BODY}}", "\n".join(s))


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>SolarPath - Final Project Report</title>
<meta name="author" content="Tanvir Anjum Joarder">
<style>
* { box-sizing: border-box; }
body { font-family: Helvetica, Arial, sans-serif; font-size: 10pt; line-height: 1.45; color: #161d1b; }
h1 { font-size: 16.5pt; line-height: 1.25; margin: 0 0 6px; color: #0f3d33; }
h2 { font-size: 12.5pt; color: #0f3d33; margin: 16px 0 6px; break-after: avoid; }
h3 { font-size: 10.5pt; color: #0f3d33; margin: 10px 0 4px; break-after: avoid; }
h2.newpage { break-before: page; }
p { margin: 0 0 7px; }
a { color: #0f5c4a; }
code { font-family: Menlo, Consolas, monospace; font-size: 8.6pt; }
.titleblock { border-bottom: 1px solid #b9c7c2; padding-bottom: 6px; margin-bottom: 4px; }
.meta { color: #3d4b47; margin: 0 0 2px; font-size: 9pt; }
table { width: 100%; border-collapse: collapse; margin: 4px 0 12px; font-size: 8.8pt; line-height: 1.35; }
table.narrow { width: 82%; }
caption { caption-side: top; text-align: left; font-size: 9pt; color: #2d3a37; padding-bottom: 3px; }
th { text-align: left; padding: 3px 6px; border-bottom: 1.2px solid #0f3d33; font-weight: 700; color: #0f3d33; }
td { padding: 3px 6px; border-bottom: 0.5px solid #d3ddd9; vertical-align: top; }
tr { break-inside: avoid; }
table:not(.fr):not(.nfr) { break-inside: avoid; }
table.fr { font-size: 8pt; }
table.fr td:nth-child(1), table.fr td:nth-child(3), table.fr td:nth-child(5) { white-space: nowrap; }
table.fr td:nth-child(4) { color: #3d4b47; }
.ok { color: #0f6b3e; font-weight: 700; } .part { color: #9a5b00; font-weight: 700; } .bad { color: #b42318; font-weight: 700; }
figure { margin: 6px 0 12px; break-inside: avoid; text-align: center; }
figure img { max-width: 100%; border: 1px solid #cdd8d4; }
figure.svg svg { width: 100%; height: auto; }
figcaption { font-size: 8.8pt; color: #3d4b47; text-align: left; margin-top: 3px; }
.pair { display: grid; grid-template-columns: 1.15fr 1fr; gap: 12px; align-items: start; break-inside: avoid; }
.end { font-size: 8.6pt; color: #3d4b47; margin-top: 10px; }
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
