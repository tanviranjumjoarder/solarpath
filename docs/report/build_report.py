#!/usr/bin/env python3
"""Build the SolarPath Solution Design Report (interactive HTML + submission PDF).

Every table is generated from registers/ and data/; every executed-check number
is read from docs/evidence/*.xml. Nothing numeric is typed into the template.

    python docs/report/build_report.py            # HTML + PDF
    python docs/report/build_report.py --no-pdf   # HTML only
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OUT = HERE / "out"

AUTHOR = {"name": "Tanvir Anjum Joarder", "email": "tjoarder2026@fau.edu", "z": "Z23981706",
          "course": "CEN5035-001 (18075) Software Engineering, Fall 2026",
          "materials": "CEN 4010 Principles of Software Engineering course materials",
          "instructor": "Dr Fernando Koch", "assignment": "Assignment 1: Solution Ideation and Requirements Analysis",
          "date": "26 September 2026", "baseline": "2.2",
          "repo": "https://github.com/tanviranjumjoarder/solarpath",
          "prior_role": "Assistant General Manager (IT) at a Palli Bidyut Samity, one of the rural electricity distribution cooperatives in Bangladesh"}


def load(p: str):
    return yaml.safe_load((ROOT / p).read_text())


def svg_inline(did: str) -> str:
    s = (ROOT / "models/exports" / f"{did}.svg").read_text()
    s = re.sub(r"<\?plantuml[^>]*\?>", "", s)
    s = re.sub(r'\sstyle="width:[^"]*"', "", s, count=1)
    s = re.sub(r'\swidth="[\d.]+px"\s+height="[\d.]+px"', "", s, count=1)
    s = s.replace('preserveAspectRatio="none"', 'preserveAspectRatio="xMidYMid meet"', 1)
    s = s.replace("<svg ", f'<svg role="img" aria-labelledby="t-{did}" class="uml" data-id="{did}" ', 1)
    s = re.sub(r"(<svg[^>]*>)", rf'\1<title id="t-{did}">{did} diagram</title>', s, count=1)
    return s


CLASS_TRACE = {
    "Project": ["FR-01", "FR-17", "FR-24"], "ProjectContext": ["FR-01", "FR-11"], "Membership": ["FR-02"], "User": ["FR-02"],
    "Document": ["FR-04"], "DocumentVersion": ["FR-04", "FR-05", "FR-06", "FR-19"], "ExtractionJob": ["FR-20"],
    "ExtractionRun": ["FR-07", "NFR-12"], "Observation": ["FR-07", "FR-08", "FR-09", "FR-10", "FR-13"],
    "ReviewDecision": ["FR-14"], "RulePack": ["FR-11", "FR-23"], "Rule": ["FR-12"], "Flag": ["FR-12", "FR-13", "FR-15"],
    "Task": ["FR-16"], "ReadinessDecision": ["FR-17"], "ReportSnapshot": ["FR-18", "FR-19"],
    "ExternalMilestone": ["FR-22"], "AuditEvent": ["FR-21"], "ValueStatus": ["FR-09"], "ReviewStatus": ["FR-14", "NFR-04"],
}
STATE_TRACE = {
    "Collecting": ["FR-01"], "Processing": ["FR-20"], "UnderReview": ["FR-14", "FR-15"], "OutOfScope": ["FR-11"],
    "Blocked": ["FR-12", "FR-15"], "Eligible": ["FR-17"], "Accepted": ["FR-17", "FR-18"], "Stale": ["FR-19"],
    "Received": ["FR-03"], "Rejected": ["FR-03"], "Registered": ["FR-04", "FR-05"], "Queued": ["FR-20"],
    "Extracted": ["FR-07"], "Failed": ["FR-20"], "Recoverable": ["FR-20"], "ManualReview": ["FR-09"],
    "Reviewed": ["FR-14"], "Superseded": ["FR-06", "FR-19"],
}
OBJ_TRACE = {"P": "Project", "C": "ProjectContext", "E": "DocumentVersion", "S": "DocumentVersion", "O1": "Observation",
             "O2": "Observation", "O3": "Observation", "R11": "Rule", "R04": "Rule", "F1": "Flag", "F2": "Flag",
             "T1": "Task", "RP": "RulePack"}


def element_trace(fr: list) -> dict:
    """Per diagram: element alias -> requirement IDs, used by the interactive click panel."""
    out = {"CLS-01": CLASS_TRACE, "CLS-02": CLASS_TRACE, "SM-01": STATE_TRACE, "SM-02": STATE_TRACE,
           "OBJ-01": {k: CLASS_TRACE[v] for k, v in OBJ_TRACE.items()}}
    cmp_src = (ROOT / "models/CMP-01_components.puml").read_text()
    cmp = {}
    for label, alias in re.findall(r'component "([^"]+)" as (\w+)', cmp_src):
        first = label.split("\\n")[0].strip()
        cmp[alias] = [r["id"] for r in fr if first in r["build_component"]]
    cmp.setdefault("FS", []).extend(["FR-07", "FR-13"])
    cmp.setdefault("EXT", []).extend(["FR-07", "NFR-12"])
    out["CMP-01"] = cmp
    uc_src = (ROOT / "models/UC-01_use_cases.puml").read_text()
    uc = {}
    for label, alias in re.findall(r'usecase "(UC-\d+)[^"]*" as (\w+)', uc_src):
        uc[alias] = [r["id"] for r in fr if r["uc"] == label]
    out["UC-01"] = uc
    return out


def junit(name: str) -> dict:
    root = ET.parse(ROOT / "docs/evidence" / name).getroot()
    suite = root if root.tag == "testsuite" else root.find("testsuite")
    cases = [{"name": c.get("name"), "ok": not (c.find("failure") is not None or c.find("error") is not None)}
             for c in suite.iter("testcase")]
    return {"tests": int(suite.get("tests")), "failures": int(suite.get("failures")), "errors": int(suite.get("errors")),
            "skipped": int(suite.get("skipped", 0)), "time": suite.get("time"), "timestamp": suite.get("timestamp"),
            "cases": cases, "passed": sum(c["ok"] for c in cases)}


def main(pdf: bool) -> None:
    req = load("registers/requirements.yaml")
    rp = load("registers/rule_pack/RP-1.0.yaml")
    src = load("registers/source_register.yaml")
    dia = load("models/diagrams.yaml")
    spec = load("data/generator/projects.yaml")
    manifest = list(csv.DictReader((ROOT / "data/manifest.csv").open()))
    oracle = {p.stem: json.loads(p.read_text()) for p in sorted((ROOT / "data/oracle").glob("P*.json"))}
    ev_data, ev_reg = junit("EV-01_02_dataset.xml"), junit("EV-03_04_05_registers.xml")
    env_txt = dict(line.split(": ", 1) for line in (ROOT / "docs/evidence/environment.txt").read_text().splitlines() if ": " in line)

    fams = []
    for fid, f in spec["families"].items():
        pids = [p for p, s in spec["projects"].items() if s["family"] == fid]
        docs = [m for m in manifest if m["project"] in pids]
        acc = next(p for p in pids if spec["projects"][p]["split"] == "acc")
        fams.append({"id": fid, **f, "projects": f"{pids[0]}-{pids[-1]}", "docs": len(docs), "acc": acc,
                     "readiness": Counter(oracle[p]["expected_readiness"] for p in pids)})
    proj_rows = []
    for pid, s in spec["projects"].items():
        o = oracle[pid]
        defect = "; ".join(f"{f['rule']} {f['severity']} ({f['field']})" for f in o["expected_flags"]) or "none (clean)"
        ev = "; ".join(e["event"].replace("_", " ") for e in s.get("events", []))
        proj_rows.append({"id": pid, "family": s["family"], "split": s["split"], "layout": s["layout"],
                          "docs": sum(1 for m in manifest if m["project"] == pid), "defect": defect, "events": ev,
                          "readiness": o["expected_readiness"]})
    stats = {"projects": len(oracle), "docs": len(manifest),
             "base": sum(m["arrival"] == "base" for m in manifest),
             "sup": sum(m["arrival"] == "supplementary" for m in manifest),
             "layouts": Counter(m["layout"] for m in manifest),
             "split_docs": Counter(m["split"] for m in manifest),
             "fields": sum(len(d["fields"]) for o in oracle.values() for d in o["documents"].values()),
             "flags": sum(len(o["expected_flags"]) for o in oracle.values()),
             "events": sum(len(s.get("events", [])) for s in spec["projects"].values())}
    fr = req["functional"]
    nfr = req["nonfunctional"]
    diagrams = dia["diagrams"]
    uml_types = sorted({d["type"].split(" (")[0] for d in diagrams} - {"Context view"})
    rules = rp["rules"]
    fr_by_uc = defaultdict(list)
    for r in fr:
        fr_by_uc[r["uc"]].append(r["id"])
    regen = next(c for c in ev_data["cases"] if c["name"] == "test_regeneration_is_byte_identical")
    ev02 = {"tests": 1, "passed": int(regen["ok"])}
    ev01 = {"tests": ev_data["tests"] - 1, "passed": ev_data["passed"] - ev02["passed"]}
    ev_total = ev_data["tests"] + ev_reg["tests"]
    ev_total_passed = ev_data["passed"] + ev_reg["passed"]
    n_src_rules = sum(r["kind"] != "design" for r in rules)
    n_design_rules = sum(r["kind"] == "design" for r in rules)
    kpis = [
        {"n": len(fr), "label": "functional requirements", "sub": f"{sum(r['priority'] == 'Must' for r in fr)} Must, {sum(r['priority'] == 'Should' for r in fr)} Should"},
        {"n": len(nfr), "label": "measurable quality requirements", "sub": "SWE-3 NFR taxonomy"},
        {"n": len(diagrams), "label": "system models", "sub": f"{len(uml_types)} UML diagram types + context view"},
        {"n": stats["docs"], "label": "synthetic evidence PDFs", "sub": f"{stats['projects']} projects, 6 defect families"},
        {"n": len(rules), "label": "active documentary rules", "sub": f"{sum(r['kind'] != 'design' for r in rules)} source-based, {sum(r['kind'] == 'design' for r in rules)} design; {len({x for r in rules for x in r.get('sources', []) if x.startswith('W')})} public sources cited"},
        {"n": f"{ev_total_passed}/{ev_total}", "label": "artifact checks passed", "sub": f"EV-01 {ev01['tests']} + EV-02 {ev02['tests']} + EV-03 to EV-05 {ev_reg['tests']}"},
    ]
    ctx = dict(a=AUTHOR, req=req, fr=fr, nfr=nfr, rp=rp, rules=rules, src=src["sources"], dia=diagrams,
               svgs={d["id"]: svg_inline(d["id"]) for d in diagrams}, fams=fams, proj_rows=proj_rows, stats=stats,
               ev_data=ev_data, ev_reg=ev_reg, env=env_txt, kpis=kpis, uml_types=uml_types,
               not_used=dia["not_used"], diag_by_id={d["id"]: d for d in diagrams}, fr_by_uc=fr_by_uc,
               oracle=oracle, ev01=ev01, ev02=ev02, ev_total=ev_total, ev_total_passed=ev_total_passed,
               n_src_rules=n_src_rules, n_design_rules=n_design_rules, zip_name=ZIP_NAME,
               trace=element_trace(fr), **CONTENT)
    envj = Environment(loader=FileSystemLoader(HERE), autoescape=select_autoescape(["html", "j2"]),
                       trim_blocks=True, lstrip_blocks=True)
    envj.filters["svgsafe"] = lambda s: __import__("markupsafe").Markup(s)
    html = envj.get_template("template.html.j2").render(**ctx)
    OUT.mkdir(exist_ok=True)
    out_html = OUT / "SolarPath_Solution_Design_Report.html"
    out_html.write_text(html)
    print(f"HTML {out_html} ({len(html) // 1024} KB)")
    if pdf:
        raw = OUT / "_raw.pdf"
        print_pdf(out_html, raw)
        z = make_package()
        finalize_pdf(raw, z, OUT / "SolarPath_Solution_Design_Report.pdf",
                     {"fr": len(fr), "nfr": len(nfr), "models": len(diagrams), "rules": len(rules),
                      "pdfs": stats["docs"], "checks": f"{ev_total_passed}/{ev_total}"})
        raw.unlink()


ZIP_NAME = "SolarPath_v2.2_Supporting_Package.zip"


def make_package() -> Path:
    """ZIP of every tracked or unignored repository file (excluding the PDF being built) plus a manifest."""
    import hashlib
    import subprocess
    import zipfile
    files = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
                           capture_output=True, text=True, check=True).stdout.split()
    files = sorted({f for f in files if (ROOT / f).is_file() and not f.endswith(".pdf") or f.startswith("data/")})
    files = [f for f in files if not f.startswith("docs/report/out/") or f.endswith(".html")]
    lines = ["SolarPath v2.1 supporting package. Every file below with its SHA-256.", ""]
    zpath = OUT / ZIP_NAME
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            data = (ROOT / f).read_bytes()
            z.writestr(f"solarpath/{f}", data)
            lines.append(f"{hashlib.sha256(data).hexdigest()}  {f}")
        z.writestr("solarpath/PACKAGE_MANIFEST.txt", "\n".join(lines) + "\n")
    n_pdf = sum(1 for f in files if f.startswith("data/runtime_inputs/") and f.endswith(".pdf"))
    print(f"ZIP  {zpath} ({zpath.stat().st_size // 1024} KB, {len(files)} files, {n_pdf} synthetic PDFs)")
    return zpath


def finalize_pdf(raw: Path, zpath: Path, out: Path, counts: dict) -> None:
    """Embed the supporting package and set document metadata."""
    import pymupdf
    doc = pymupdf.open(raw)
    doc.set_metadata({"title": "SolarPath: Evidence Readiness Review Before Final FPL Net-Metering Submission",
                      "author": f"{AUTHOR['name']} ({AUTHOR['email']})",
                      "subject": f"{AUTHOR['assignment']}; requirements baseline {AUTHOR['baseline']}",
                      "keywords": "requirements engineering, UML, net metering, FPL, document intelligence, CEN5035, CEN4010",
                      "creator": "SolarPath report builder (Jinja2 + Chrome)", "producer": "PyMuPDF"})
    desc = (f"Matches this report: {counts['pdfs']} synthetic PDFs, {counts['fr']} FRs, {counts['nfr']} NFRs, "
            f"{counts['models']} models, {counts['rules']} active rules, {counts['checks']} checks passed")
    doc.embfile_add(ZIP_NAME, zpath.read_bytes(), filename=ZIP_NAME, desc=desc)
    doc.save(out, garbage=3, deflate=True)
    print(f"PDF  {out} (attachment embedded, author metadata set)")


def print_pdf(html: Path, pdf: Path) -> None:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome")
        pg = b.new_page()
        pg.emulate_media(media="print")
        pg.goto(html.as_uri(), wait_until="networkidle")
        pg.evaluate("document.fonts.ready")
        foot = ('<div style="font:8px Helvetica,Arial,sans-serif;color:#56627A;width:100%;padding:0 14mm;'
                'display:flex;justify-content:space-between"><span>SolarPath Solution Design Report ' + AUTHOR['baseline'] + ' &middot; '
                'Tanvir Anjum Joarder</span><span>Page <span class="pageNumber"></span> of '
                '<span class="totalPages"></span></span></div>')
        pg.pdf(path=str(pdf), prefer_css_page_size=True, print_background=True, display_header_footer=True,
               header_template="<div></div>", footer_template=foot,
               outline=True, tagged=True)
        b.close()
    print(f"PDF  {pdf}")


# ----------------------------------------------------------------------------- authored content
CONTENT = {
    "lecture_index": [
        ("SWE-1", "pp.12-16", "Five problem questions: concept, stakeholders, current work, outcomes, risks and cost", "Sections 1 and 2; Appendix F"),
        ("SWE-1", "p.18", "CTO challenge: who provides, reviews, corrects, decides", "Section 2 stakeholder matrix"),
        ("SWE-1", "pp.21-22", "Product beyond code; SDLC phases and activities", "Appendix D SDLC map"),
        ("SWE-1", "pp.27-32", "AI in planning, design, development, testing; check and decide", "Appendices A, D and H"),
        ("SWE-1", "pp.35-37", "Product boundary: capability, scope, authority, boundary evidence", "Section 2 (scope and boundaries); CTX-01"),
        ("SWE-1", "pp.38-40", "Lifecycle coordination", "Appendix D change control; SM-01; SQ-04"),
        ("SWE-1", "pp.41-43", "Capability structure: approved inputs, candidate work, assurance, accountable outcome", "Appendix A; FR-07 to FR-18"),
        ("SWE-1", "pp.44-46", "Architecture fit", "Appendix A.3; CMP-01 (C3 names)"),
        ("SWE-1", "pp.47-49", "Quality and accountability", "Section 5; NFR-03 to NFR-05"),
        ("SWE-2", "pp.13-16", "Discovery, process fit, delivery workflow, controlled change", "Section 2; Appendix D"),
        ("SWE-2", "pp.19, 23-24", "CTO challenge; plan-driven vs agile; hybrid approaches", "Appendix D.2"),
        ("SWE-2", "pp.26-41", "Incremental, Waterfall, Agile/Scrum, Lean, XP (when to use, problems)", "Appendices D.2 to D.4"),
        ("SWE-2", "pp.43-45", "Reuse-oriented engineering", "Appendix D.5"),
        ("SWE-2", "pp.47-53", "AI-enabled processes and overuse failures", "Appendix D.6"),
        ("SWE-3", "p.12", "Document Intelligence architecture", "Appendices A and C (CMP-01)"),
        ("SWE-3", "pp.13-15", "Briefing to discovery to baseline to system model", "Sections 2 to 5; Appendices A to C"),
        ("SWE-3", "pp.23-24", "User, system and AI-assisted requirements", "Section 4; Appendices A and J"),
        ("SWE-3", "pp.26-31", "Functional and non-functional requirements; NFR taxonomy", "Sections 4 and 5"),
        ("SWE-3", "pp.33-38", "Precise, complete, consistent requirements", "Sections 4, 5; EV-04"),
        ("SWE-3", "pp.43-46", "AI support for elicitation, analysis, validation, management", "Appendices D.6 and H"),
        ("SWE-4", "pp.12, 14", "What the model must represent; CTO challenge", "Appendix C"),
        ("SWE-4", "pp.20-23", "Context, interaction, structural, behavioral perspectives", "Appendix C overview"),
        ("SWE-4", "pp.27-36", "UML categories and the eight taught diagram types", "Appendix C, all figures"),
        ("SWE-4", "pp.39-42", "Human-AI-Human loop; models across the SDLC", "Appendices C and D"),
        ("SWE-4", "p.45", "Exercise 4: clear infographics that explain each model", "Model cards in Appendix C"),
    ],
    "cto": [
        ("SWE-1 p.18", "Who provides, reviews, corrects and decides on information?",
         "Section 2 roles matrix: the coordinator provides and owns follow-up; the reviewer reviews, corrects and decides internal readiness; FPL and the city decide approvals."),
        ("SWE-2 p.19", "What evidence says a change is needed, and how will the change be controlled?",
         "FPL returns deficient applications (W01 step 6; Rule 25-6.065(7)(b)). Frequency at a real installer is unmeasured (AS-01). Control: hybrid process, CR records, increments A-D with Done criteria (Appendix D)."),
        ("SWE-3 p.17", "Which needs, behavior, qualities and acceptance criteria belong in the baseline?",
         "Goals G-01 to G-06 and UR-01 to UR-09; 25 FRs; 18 NFRs; 9 AI-assisted requirements; TC and QT acceptance conditions tied to named fixtures."),
        ("SWE-4 p.14", "Do all views share vocabulary, requirements and authority, and which gaps could cause rework?",
         "Automated checks (EV-03) found two gaps: sequence lifelines missing from CMP-01 and a missing refusal transition in SM-01. Both were fixed before submission."),
    ],
    "process": [
        ("Waterfall", "SWE-2 pp.30-32", "Formal, phase-gated course deliverables need reviewable documents; but rules and AI extraction quality will change.", "Used for baselines only: this report is a gated requirements and model baseline."),
        ("Incremental", "SWE-2 pp.27-29", "Four slices can each be demonstrated and tested; feedback shapes the next slice.", "Primary delivery model for the final project (Increments A-D)."),
        ("Agile / Scrum", "SWE-2 pp.33-35", "Short review cycles help; a solo student has no Scrum team or product owner.", "Scrum-inspired increment review and retrospective note; no full Scrum claimed."),
        ("Lean", "SWE-2 pp.36-38", "The product itself targets waiting, rework and unclear ownership; the build also needs visible flow.", "Kanban with WIP limit 1 build + 1 review; blocker reasons and cycle time recorded."),
        ("XP", "SWE-2 pp.39-41", "Guards, access control and rules are high-risk and suit test-first.", "Tests written with or before code for rules, guard and access; CI on every push."),
        ("Reuse-oriented", "SWE-2 pp.43-45", "Mature libraries exist for PDFs, web, storage and tests.", "Each dependency has a recorded fit, license and fallback (Appendix D.5)."),
    ],
    "sdlc": [
        ("Planning", "Plan v2, master prompt v2, decisions D1-D11", "-", "Done"),
        ("Requirement analysis", "Source verification, RP-1.0, synthetic pack, requirements 2.0", "CTX-01, ACT-01, UC-01", "Done (this report)"),
        ("System design", "Domain, components, deployment, interactions, states", "CLS-01, OBJ-01, CMP-01, DEP-01, PKG-01, SQ-01-05, SM-01-02", "Done (this report)"),
        ("Implement", "Increments A-D in the final project", "PKG-01 (import rules)", "Planned"),
        ("Test", "EV-01 to EV-05 now; TC-01-25 and QT-01-18 later", "SQ, ACT, TIM walkthroughs", "Artifact checks executed; software tests not run"),
        ("Deploy", "Local demo per DEP-01", "DEP-01", "Planned"),
        ("Maintain", "Change control, staleness, rule-pack versions", "SQ-04, SM-01", "Designed"),
    ],
    "reuse": [
        ("FastAPI + Jinja2", "MIT / BSD-3", "Server-side authorization on every route (FR-02)", "Flask"),
        ("HTMX (vendored file)", "0BSD", "Partial page updates without a JS build step", "Plain forms"),
        ("SQLite + SQLAlchemy 2", "Public domain / MIT", "Real transactions for the readiness guard (FR-17)", "PostgreSQL"),
        ("pypdf, pdfplumber, pypdfium2", "BSD-3 / MIT / Apache-2.0", "Validation, text with positions, rasterizing", "Manual entry path"),
        ("ReportLab", "BSD", "Deterministic PDFs for the pack and snapshots", "WeasyPrint"),
        ("Pydantic, jsonschema", "MIT", "Extraction contract validation (FR-07)", "Hand-written checks"),
        ("pytest, Playwright, axe-core", "MIT / Apache-2.0 / MPL-2.0", "XP tests, UI and accessibility checks", "Manual checklist"),
        ("PlantUML 1.2026.8", "GPL (tool only, not linked)", "Editable text sources for every model", "Hand-drawn SVG"),
        ("Anthropic Python SDK", "MIT", "Optional GenAI adapter (off by default)", "Deterministic reader"),
    ],
    "ai_process": [
        ("Discovery", "SWE-2 p.49", "Treating AI assumptions as verified evidence", "Every source re-fetched and hashed; assumptions labeled AS-01 to AS-06"),
        ("Specification", "SWE-2 p.50", "Treating generated requirements as approved", "Baseline marked author-reviewed, stakeholder validation pending; EV-04 checks"),
        ("Design", "SWE-2 p.51", "Accepting diagrams that do not match requirements", "EV-03 cross-view checks; two gaps found and fixed"),
        ("Implementation", "SWE-2 p.52", "Merging unreviewed or unexplained code", "Final project: tests first, CI, author review of each increment"),
        ("Validation", "SWE-2 p.53", "Trusting generated results without evidence", "Numbers read from JUnit XML; software tests shown as Not run"),
    ],
    "walkthroughs": [
        ("SQ-01", "P01 upload of a valid APP document: authorized, registered, one job queued.", "P17 cross-project read: denied at step 4, no content returned; P13 duplicate returns the existing version."),
        ("SQ-02", "P01 EQS extracted, every value found on page 1, flags evaluated (none).", "P22 malformed output quarantined; P20 wrong-page citation becomes Unsupported; P24 context OutOfScope."),
        ("SQ-03", "P04: all values reviewed, zero flags, guard passes, report rendered.", "P16: acceptance sent with the pre-revision version is refused and a re-review task is created."),
        ("SQ-04", "P15 EQS v2 after acceptance: readiness Stale, old report unchanged and marked Superseded.", "P16 revision creates a new module-model conflict (expected_flags_after_revision)."),
        ("SQ-05", "Attempt 1 succeeds; job Succeeded.", "P21: two 30 s timeouts, job Failed, manual path offered; P23 restart resumes the same job."),
    ],
    "evaluation": [
        ("Field exact match", "Normalized value equals oracle, legible non-null fields", "Per extractor; numerator/denominator; per field"),
        ("Correct abstention", "Unreadable or Ambiguous fields returned as such, not guessed", "Count of correct abstentions / abstention opportunities"),
        ("Missed blockers", "Oracle flags not raised", "Target 0 (NFR-11)"),
        ("False flags", "Flags on valid items", "Raw count; precision when defined"),
        ("False-ready outcomes", "Readiness reached while an oracle blocker exists", "Target 0 (NFR-05, NFR-11)"),
        ("Latency p95", "Upload to candidates; report generation", "30 runs, declared machine (NFR-07, NFR-08)"),
        ("Cost", "Provider tokens and USD per batch", "Cap USD 2.00 (NFR-12)"),
    ],
    "cr001": [
        "Removed statements that an attached synthetic pack and executed checks existed when they were not shipped; rebuilt the pack (125 PDFs) and re-ran every check (Appendix E.3).",
        "Removed the later platform modules (SolarCompare and others) from the promise; the product is SolarPath evidence review only.",
        "Re-verified all sources on 25 Sep 2026 and added Rule 25-6.065 F.A.C. (W08). FPL's current process has seven steps including pre-approval.",
        "RP-1.0 now has 13 active rules (was 8): added service-rating (R-06), 115% sizing (R-07), UL 1741 statement (R-09), pre-approval and agreement (R-10); R-08 now uses FPL key guideline 4 fields.",
        "Added FR-25 (AI-drafted flag explanation, reviewer-gated); strengthened FR-08 (literal-support check); bound FR-11 to FR-13 to named fixtures.",
        "Rewrote NFR-02, NFR-07, NFR-10, NFR-13 and NFR-15 so a local prototype can prove them; added NFR-17 and NFR-18; categories now follow the SWE-3 taxonomy; every NFR has a numeric target.",
        "Added 9 user requirements (UR) and 9 AI-assisted requirements (AIR).",
        "Models: 15 to 19 figures covering 12 UML types; shared color legend; lecture-style cards; OBJ-01 and COM-01 generated from the dataset.",
    ],
    "cr002": [
        "Title and checkpoint wording now say 'before the final FPL net-metering submission' (the FPL application starts earlier, at pre-approval).",
        "Interpretation rules no longer block: R-06 (service-rating formula) and the new R-14 (mechanical sign-off mapped to the city STS inspection) raise NeedsConfirmation, which the reviewer must acknowledge; R-08 keeps only its sourced fields. FR-12, FR-17, NFR-11, AS-04, AS-05, RISK-09, SQ-02, SQ-03, SM-01 and ACT-02 updated; P22's expected outcome is now EligibleAfterConfirmation.",
        "Executed-check reporting separates EV-01 and EV-02 and states one total.",
        "Risk register rebuilt as a full-width table; CTO answers moved into a table.",
        "The supporting package (ZIP) is embedded in this PDF and listed with matching counts; PDF author metadata added.",
        "OQ-06 (instructor template) closed as a constraint (CON-06); wide structural diagrams print rotated for larger text.",
        "Visual and interaction redesign: color-coded section banners and template checklists; diagrams re-colored; CLS-01 split into CLS-01 and CLS-02 and OBJ-01/CTX-01 re-laid out so every figure prints in portrait at a readable size; an interactive model explorer with hover-to-trace, element details linked to requirements, color-category highlighting and step-through playback.",
        "Report reorganized to follow the assignment's report template exactly: title and author lines, then Sections 1, 2, 2.1, 3, 4 and 5 in order; all supporting material moved to Appendices A to P.",
    ],
    "ai_log": [
        ("AI-01", "Problem ideation (ChatGPT, then Claude)", "Suggested 16 ideas including PBS billing review", "Revised", "Chose US solar interconnection so the instructor can verify the context from public sources."),
        ("AI-02", "Review of report v1 (Claude)", "Found that v1 cited a synthetic pack and executed checks that were not in the submission", "Accepted", "Confirmed by searching the submission folder; pack rebuilt and checks re-run."),
        ("AI-03", "Source verification (Claude with curl)", "Retrieved 8 public sources and the course guide; found FPL pre-approval step and Rule 25-6.065 text", "Accepted", "Rule quotes are checked against the retrieved text by EV-05."),
        ("AI-04", "Rule candidates", "A fixed 12 kW threshold and a single city checklist", "Rejected", "Tier 1 is 10 kW AC by gross power rating (W08, W03); the two city checklists conflict, so R-X1 stays inactive."),
        ("AI-05", "Synthetic data generator", "Generator, 24 project specifications, oracle", "Revised", "The validator caught lowercased prose values; review caught a rounded P23 rating (10.60 vs 10.5995). Both corrected."),
        ("AI-06", "Requirements drafting", "25 FRs, 18 NFRs, UR, AIR", "Revised", "Measurability test flagged six NFRs stated only in words; rewritten with numeric targets."),
        ("AI-07", "UML drafting", "19 PlantUML models", "Revised", "Consistency tests found missing components and a missing state transition; both added."),
        ("AI-08", "Report prose and layout", "This document", "Revised", "Claims limited to shipped artifacts and executed checks; the author remains responsible for final accuracy."),
        ("AI-09", "Compliance audit against the assignment brief", "Found four gaps: no single inputs/outputs/review/escalation statement, delay not quantified, information and control arrows not distinguished, no per-requirement build approach", "Accepted", "All four fixed (Section 2 scope table, Rule 25-6.065(7)(b)-(c) delay, ACT-01 arrow styles, Appendix I buildability table with an EV-04 test)."),
        ("AI-10", "Independent review of the submission PDF (reviewer supplied by the author)", "Five must-fix items: malformed risk table, ambiguous check total, title wording, interpretation rules set to Blocking, supporting package not attached", "Accepted", "All fixed in baseline 2.1 (CR-002); a new test enforces that interpretation rules never block."),
        ("AI-11", "Template conformance check against the assignment deliverable outline", "Report opened with an at-a-glance page, numbered 2.2-2.6 before 2.1, and added numbered Sections 6-13", "Accepted", "Main body now Sections 1-5 in template order; dashboard moved into Section 1; supporting material relabeled Appendices A-P; all cross-references remapped and re-checked."),
        ("AI-12", "Visual redesign and portrait-only diagrams", "Rotated pages for wide diagrams", "Rejected", "Author asked for portrait only; the class model was split (CLS-01, CLS-02) and two diagrams re-laid out instead, raising printed text from about 4 pt to 7-9 pt."),
        ("AI-13", "Rewrite of Section 2.1 from the author's account", "Positive framing of prior experience, conversations in Bangladesh, US outreach and a global scale-up path", "Revised", "Kept to what the author reported; no names, quotations or partners invented; Asia claims limited to verified Bangladesh sources (W11-W14)."),
        ("AI-14", "Grading-criteria review and discovery record", "Scored the report against the course grading criteria; proposed an alternatives table, a reading guide, a P12 end-to-end walkthrough and shorter appendices; drafted the discovery-call notes from the author's account", "Revised", "The author supplied the interviewee's role and the call; the notes are paraphrased, not quotations, and were checked by the author against the call. Walkthrough values are read from the P12 oracle; tests re-run after the rebuild."),
    ],
    "cr003": [
        "Discovery call with an Assistant General Manager (Member Service) of the Bangladesh Rural Electrification Board, a net-metering reviewer and trainer, recorded in Section 2.1; AS-01, OQ-01 and RISK-07 updated. No FR or NFR changed.",
        "Alternatives analysis and a one-project end-to-end walkthrough (P12) added to Section 2; reading guide added to the cover.",
        "Report shortened by removing duplicated material from the PDF: the model-card table (each figure keeps its card), sequence walkthrough table, CTO table, per-project data table (still in the interactive HTML) and outreach kit (docs/outreach); their sources stay in the repository and supporting package. Requirement metadata merged into the traceability table.",
    ],
    "discovery": [
        ("Walk me through a net-metering application, from the consumer's request to the connection. What do you inspect?",
         "The consumer, usually through a vendor, applies with the application form and supporting documents. The utility checks the consumer and account details, the sanctioned load, the proposed capacity and the panel and inverter specifications, then inspects the installation before the net meter is fitted and the connection is authorized. He reviews the file at each stage and signs off before authorization.",
         "The final review is a document check across several papers before an authorization step: the same shape as CP-FINAL.", "CP-FINAL; AS-06; FR-01, FR-04"),
        ("What most often causes a file to be returned or delayed?",
         "Incomplete files and values that do not agree between documents: capacity on the application differs from the equipment list or the installed system, module or inverter numbers and ratings differ, supporting papers or signatures are missing, or the capacity exceeds what the connection allows. Each return means another round with the vendor.",
         "Missing slots, arithmetic and cross-document conflicts are the failure types the rule pack targets.", "R-02, R-04, R-11, R-05; AS-01"),
        ("How do you check capacity and equipment values today?",
         "By hand: reading the forms and datasheets, recalculating the capacity and comparing it with the sanctioned load and the guideline. Experienced reviewers catch mismatches; new staff often miss them.",
         "Arithmetic and comparisons should be deterministic rules, not AI judgment.", "FR-10, FR-13"),
        ("When you find a problem, how is it communicated and tracked?",
         "A written note goes back to the consumer or vendor. The corrected document returns later, sometimes as a new copy with other changes, and keeping track of which version fixed what, and who still owes a document, is manual.",
         "Versions, owners, due dates and re-checking after every new version are needed.", "FR-06, FR-15, FR-16, FR-19"),
        ("As a net-metering trainer, what do trainees find hardest?",
         "Applying the guideline consistently: knowing which clause applies, checking every document against the others, and keeping up when the guideline is revised.",
         "Rules must cite their source and be versioned; a revision is a reviewed rule-pack change. Bangladesh revised its guideline in 2025 (W12).", "FR-11, FR-23; RP-1.0"),
        ("Would a tool that pre-checks the file before it reaches you help? What must it not do?",
         "Yes, if it shows where each value came from so the reviewer can verify it quickly. It must not approve or reject anything: the authorizing officer signs. Consumer information must stay protected.",
         "Source links, retained human authority and privacy are confirmed as the key qualities.", "FR-08, FR-17; NFR-01, NFR-03, NFR-05"),
        ("Is this problem specific to Bangladesh?",
         "No. Wherever net metering needs utility approval there is a document review step like this; the limits and forms differ by country and utility.",
         "Supports one engine with a rule pack per jurisdiction, and the scale-up path.", "FR-11; Section 2.1 roadmap"),
    ],
    "alternatives": [
        ("Manual checklist or spreadsheet (today)", "Cheap and familiar; no new software to trust.",
         "Depends on memory and eyesight; no link from a value to its page; versions tracked by file name; nobody visibly owns a gap.",
         "Runs the same checks every time, keeps the page link for every value, and gives every gap an owner and due date.", "FR-08, FR-13, FR-16"),
        ("FPL's online application portal (W01)", "The official channel; FPL reviews what is submitted.",
         "The review happens after submission, so gaps return as deficiency notices and a new correction cycle (W01 step 6, W08 (7)(b)).",
         "Moves the documentary checks before submission, on the installer's side. It never submits (CON-04).", "FR-12, FR-22"),
        ("SolarAPP+ (W07)", "Automates the permitting authority's code-compliance review.",
         "Serves the city at the permit stage; it does not cross-check the final package sent to the utility.",
         "Works at CP-FINAL, after the city has finished, and uses the city's result as evidence (R-08).", "FR-12; R-08"),
        ("Generic chatbot or \"upload PDFs and ask\" AI", "Reads varied layouts and answers fluently.",
         "Can state a value that is not in the document or say \"approved\"; no fixed rule version; no audit trail; may follow instructions hidden in a document.",
         "AI only proposes candidates that must match the page text; rules are deterministic and versioned; injected text is flagged; only a reviewer decides.", "FR-07, FR-08, FR-11, FR-17; R-03"),
        ("Installer project-management or CRM software", "Tracks tasks, files and dates.",
         "Stores documents but does not read the values or test them against the utility's rules.",
         "Adds source-linked extraction and rule checks with the same task and owner discipline.", "FR-07, FR-12, FR-16"),
    ],
    "e2e": [
        ("1", "human", "Register", "The coordinator creates project ECS-26-1477 (Boca Raton, FPL, Tier 1, no storage) and uploads the five version-1 PDFs. Each file is checked, hashed and versioned.",
         "FR-01, FR-03, FR-04", "SQ-01, SM-02", "TC-01 to TC-04 planned; file hashes executed (EV-01)"),
        ("2", "ai", "Extract", "The extractor proposes candidates with page and span: module count \"20\" on the equipment summary (EQS), \"22\" on the system sheet (SLD), stated size \"8.00 kW DC\". Each raw text is confirmed on its page; all start Unreviewed.",
         "FR-07, FR-08, FR-09", "SQ-02, OBJ-01", "Every gold value is on its page: executed (EV-01); TC-07, TC-08 planned"),
        ("3", "svc", "Check", "Rules compute 22 × 400 W = 8.8 kW against the stated 8.00 kW (R-04, Blocking) and compare 20 with 22 (R-11, Blocking). No value wins silently. Tier 1 is not in doubt: even 8.8 kW DC gives 7.48 kW AC, below 10 (R-05).",
         "FR-10, FR-12, FR-13", "COM-01, OBJ-01", "P12 conflict and arithmetic: executed (EV-01); TC-10, TC-13 planned"),
        ("4", "human", "Assign", "The coordinator assigns “Confirm installed module count” to the field crew lead with a due date. If the date passes, the task moves to the escalation queue.",
         "FR-16, FR-24", "ACT-02, CLS-02", "TC-16 planned"),
        ("5", "human", "Correct", "The crew confirms 20 modules and the coordinator uploads SLD version 2 (two strings of 10). The reviewer records the correction citing SLD v2, page 1; the old value and the reason are kept. Rules re-run and both flags close.",
         "FR-06, FR-14, FR-15, FR-19", "SQ-03, SQ-04, SM-02", "SLD v2 states 20: executed (EV-01); TC-06, TC-14, TC-15 planned"),
        ("6", "guard", "Decide", "The reviewer accepts internal readiness. In one transaction the guard confirms the current versions (SLD v2), rule pack RP-1.0, every required value reviewed and zero blockers (R-12). A stale acceptance is refused.",
         "FR-17", "SM-01, SQ-03, TIM-01", "TC-17 planned (including the race test)"),
        ("7", "ext", "Report and hand off", "SolarPath exports an immutable report of covered checks, exclusions and reviewed values with pages. The coordinator submits to FPL outside SolarPath and later records FPL's decision only with its source document.",
         "FR-18, FR-21, FR-22", "CTX-01, SM-01", "TC-18, TC-21, TC-22 planned"),
    ],
    "glossary": [
        ("AHJ", "Authority having jurisdiction: here the City of Boca Raton Building Department."),
        ("CP-FINAL", "The checkpoint studied: internal review of the final evidence package after installation and AHJ inspection, before the final net-metering submission to FPL (step 5). The FPL application itself begins earlier, at pre-approval (step 2)."),
        ("DC rating", "Module count x module watts / 1000, in kW."),
        ("Gross power rating (GPR)", "AC rating used for tiers: DC rating x 0.85 (Rule 25-6.065(2)(b))."),
        ("Tier 1", "GPR of 10 kW or less (Rule 25-6.065(4)(a))."),
        ("IA", "FPL Interconnection Agreement for Customer-Owned Renewable Generation."),
        ("PTO", "Permission to operate: FPL step 7, after the bi-directional meter is installed."),
        ("STS / ELE", "City inspection codes: solar attachment; electrical rough and final."),
        ("Candidate observation", "An extracted value with page and span that no person has reviewed yet."),
        ("Literal support", "The raw value text occurs on the cited page at the cited span."),
        ("Oracle", "The authored ground truth for each synthetic project; never readable by the application."),
        ("NeedsConfirmation", "Flag severity for a rule that rests on an interpretation FPL or the city has not confirmed; must be acknowledged, never blocks."),
        ("RP-1.0", "The versioned rule pack of covered documentary checks."),
    ],
    "questions": [
        "Can you walk me through the last net-metering package you prepared for FPL, from the final inspection to submission?",
        "Which step took extra time or had to be repeated, and why?",
        "What information was missing or inconsistent, and who had it?",
        "What do the FPL portal, your permitting software or a checklist already handle, and what is still manual?",
        "What result from a tool would make you trust it enough to use it before submitting?",
    ],
}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-pdf", action="store_true")
    main(pdf=not ap.parse_args().no_pdf)
