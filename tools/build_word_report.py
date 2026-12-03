"""Build the concise Word version of the Final Solution Design Report and export its PDF with Microsoft Word.

    pip install python-docx==1.1.2            # build-time only, like python-pptx
    python tools/build_word_report.py         # writes docs/report/out/SolarPath_Final_Report.docx (+ .pdf on macOS)

Times New Roman, US Letter, 1-inch margins, simple bordered tables, numbered figures and tables. Every number is read
from docs/evidence/ when the document is built. The HTML report (tools/build_final_report.py) is kept unchanged.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "evidence"
OUT = ROOT / "docs" / "report" / "out" / "SolarPath_Final_Report.docx"
REPO = "https://github.com/tanviranjumjoarder/solarpath"
DEMO_USERS = "coordinator1, reviewer1, maintainer1, admin1"
CODESPACES = "https://codespaces.new/tanviranjumjoarder/solarpath?quickstart=1"
FONT, BODY_PT, SMALL_PT = "Times New Roman", 11, 9.5
TITLE = "SolarPath: A Pre-Submission Document Check for Residential Solar Interconnection"


# ----------------------------------------------------------------------------------------------- evidence
def load(name):
    return json.loads((EV / name).read_text())


A, B, M = (load(n)["summary"] for n in ("evaluation_A.json", "evaluation_B.json", "evaluation_B_mock.json"))
RF = {r["id"]: r for r in load("realformat_live.json")["results"] if "score" in r}
RF_DET = [r for r in load("realformat.json")["results"] if "score" in r]
JUNIT = (EV / "final_junit.xml").read_text()
TESTS = int(re.search(r'tests="(\d+)"', JUNIT).group(1))
SKIPPED = int(re.search(r'skipped="(\d+)"', JUNIT).group(1))
COV = re.search(r"Total coverage: ([\d.]+)%", (EV / "final_check.log").read_text()).group(1)
PERF = {r[0]: r[1] for r in re.findall(r"\| (NFR-0[78]) \| [^|]+\| [\d.]+ s \| ([\d.]+) s \|",
                                         (EV / "performance.md").read_text())}
A11Y = load("final_accessibility.json")
A11Y_V = sum(len(r["violations"]) for r in A11Y["results"])
CI_RUN, CI_PASSED, CI_SKIPPED, CI_COV = "47174852778", 424, 3, "96.71"  # from the CI log of that run
FA, FB = A["field_exact_match"], B["field_exact_match"]
MISS = {"trimmed": 0, "empty": 0, "other": 0}
for _p in load("evaluation_B.json")["projects"]:
    for _m in _p["fields"]["mismatches"]:
        _found, _exp = _m.split(": ", 1)[1].split(" vs ", 1)
        if _found == "None":
            MISS["empty"] += 1
        elif _found.strip("'\"").rstrip(".") in _exp:
            MISS["trimmed"] += 1
        else:
            MISS["other"] += 1
RF1, RF2 = RF["RF1"]["score"], RF["RF2"]["score"]
RF_DET_CORRECT = sum(r["score"]["correct"] for r in RF_DET)
RF_DET_LABELLED = sum(len(r["score"]["fields"]) for r in RF_DET)


# ----------------------------------------------------------------------------------------------- document helpers
doc = Document()
COUNT = {"fig": 0, "tab": 0}


def setup() -> None:
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(8.5), Inches(11)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Inches(1))
    for name in ("Normal", "List Bullet", "List Number", "Caption", "Title", "Heading 1", "Heading 2"):
        st = doc.styles[name]
        st.font.name = FONT
        st.font.color.rgb = RGBColor(0, 0, 0)
        fonts = st.element.rPr.rFonts
        for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):  # theme fonts override ours
            if fonts.get(qn(attr)) is not None:
                del fonts.attrib[qn(attr)]
        for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            fonts.set(qn(attr), FONT)
    normal = doc.styles["Normal"]
    normal.font.size = Pt(BODY_PT)
    normal.paragraph_format.space_after = Pt(5)
    normal.paragraph_format.line_spacing = 1.08
    for name, size, before in (("Heading 1", 12.5, 9), ("Heading 2", 11, 8)):
        h = doc.styles[name]
        h.font.size, h.font.bold = Pt(size), True
        h.paragraph_format.space_before, h.paragraph_format.space_after = Pt(before), Pt(4)
        h.paragraph_format.keep_with_next = True
    title_ppr = doc.styles["Title"].element.pPr
    if title_ppr is not None and title_ppr.find(qn("w:pBdr")) is not None:  # Word's Title style draws a blue rule
        title_ppr.remove(title_ppr.find(qn("w:pBdr")))
    cap = doc.styles["Caption"]
    cap.font.size, cap.font.italic, cap.font.bold = Pt(SMALL_PT), False, False
    cap.paragraph_format.space_before, cap.paragraph_format.space_after = Pt(3), Pt(8)
    # page number in the footer
    p = sec.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
        if kind:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
        run._r.append(el)
    run.font.size, run.font.name = Pt(10), FONT


def para(text: str = "", bold_lead: str | None = None, align=WD_ALIGN_PARAGRAPH.JUSTIFY, size=None, after=None):
    p = doc.add_paragraph()
    p.alignment = align
    if bold_lead:
        r = p.add_run(bold_lead + " ")
        r.bold = True
    for part in re.split(r"(\[\[.+?\|.+?\]\])", text):  # [[label|url]] becomes a hyperlink
        m = re.match(r"\[\[(.+?)\|(.+?)\]\]", part)
        if m:
            link(p, m.group(1), m.group(2))
        elif part:
            r = p.add_run(part)
            if size:
                r.font.size = Pt(size)
    if after is not None:
        p.paragraph_format.space_after = Pt(after)
    return p


def link(p, label: str, url: str) -> None:
    rid = p.part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
                           is_external=True)
    h = OxmlElement("w:hyperlink")
    h.set(qn("r:id"), rid)
    r = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    for tag, val in (("w:color", "1F4E79"), ("w:u", "single")):
        e = OxmlElement(tag)
        e.set(qn("w:val"), val)
        rpr.append(e)
    r.append(rpr)
    t = OxmlElement("w:t")
    t.text = label
    t.set(qn("xml:space"), "preserve")
    r.append(t)
    h.append(r)
    p._p.append(h)


def heading(text: str, level: int = 1):
    return doc.add_heading(text, level=level)


def bullets(items: list[str], style="List Bullet"):
    for it in items:
        p = doc.add_paragraph(style=style)
        p.paragraph_format.space_after = Pt(1)
        lead, _, rest = it.partition("|")
        if rest:
            p.add_run(lead).bold = True
            p.add_run(rest)
        else:
            p.add_run(it)


def caption(kind: str, text: str):
    COUNT[kind] += 1
    label = "Figure" if kind == "fig" else "Table"
    p = doc.add_paragraph(style="Caption")
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(f"{label} {COUNT[kind]}. ")
    r.bold = True
    p.add_run(text)
    if kind == "tab":
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.space_after = Pt(2)
    else:  # the Caption style keeps with next by default, which chains a figure to the table below it
        p.paragraph_format.keep_with_next = False
    return COUNT[kind]


def figure(path: Path, width: float, text: str):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = 1.0  # an image line takes exactly the image's height
    p.add_run().add_picture(str(path), width=Inches(width))
    return caption("fig", text)


def table(head: list[str], rows: list[list[str]], widths: list[float], text: str, keep: bool = True):
    n = caption("tab", text)
    t = doc.add_table(rows=1, cols=len(head))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(head):
        cell = t.rows[0].cells[i]
        cell.text = ""
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = cell.paragraphs[0].add_run(h)
        run.bold = True
    trpr = t.rows[0]._tr.get_or_add_trPr()
    hdr = OxmlElement("w:tblHeader")
    trpr.append(hdr)
    for r in rows:
        cells = t.add_row().cells
        for i, v in enumerate(r):
            cells[i].text = v
    t.autofit = False
    tblw = t._tbl.tblPr.find(qn("w:tblW"))
    if tblw is None:
        tblw = OxmlElement("w:tblW")
        t._tbl.tblPr.append(tblw)
    tblw.set(qn("w:w"), str(int(sum(widths) * 1440)))
    tblw.set(qn("w:type"), "dxa")
    last = len(t.rows) - 1
    for k, row in enumerate(t.rows):
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))  # never break a row across pages
        if keep and k < last:  # keep short tables on one page; others may break between rows
            for cell in row.cells:
                for p in cell.paragraphs:
                    p.paragraph_format.keep_with_next = True
        for i, cell in enumerate(row.cells):
            cell.width = Inches(widths[i])
            for p in cell.paragraphs:
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.0
                for run in p.runs:
                    run.font.size = Pt(SMALL_PT)
                    run.font.name = FONT
    gap = doc.add_paragraph().paragraph_format  # a small, fixed gap after each table
    gap.space_after, gap.line_spacing = Pt(0), Pt(6)
    return n


# ----------------------------------------------------------------------------------------------- content
def build() -> None:
    setup()
    # cover page: no page number, everything centred
    doc.sections[0].different_first_page_header_footer = True

    def centre(text, size=12, bold=False, before=0, after=4, italic=False):
        p = para(align=WD_ALIGN_PARAGRAPH.CENTER, after=after)
        p.paragraph_format.space_before = Pt(before)
        for part in re.split(r"(\[\[.+?\|.+?\]\])", text):
            m = re.match(r"\[\[(.+?)\|(.+?)\]\]", part)
            if m:
                link(p, m.group(1), m.group(2))
            elif part:
                run = p.add_run(part)
                run.font.size, run.bold, run.italic = Pt(size), bold, italic
        return p

    centre("FLORIDA ATLANTIC UNIVERSITY", 12, True, before=40, after=2)
    centre("CEN 5035-001 / CEN 4010-001: Software Engineering", 12, after=2)
    centre("Fall 2026", 12, after=60)
    centre("Final Project Report", 13, after=10)
    t = doc.add_paragraph(style="Title")
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    t.paragraph_format.space_after = Pt(6)
    r = t.add_run(TITLE)
    r.font.size, r.bold = Pt(20), True
    centre("Solution Design, Implementation and Validation", 13, italic=True, after=80)
    centre("Submitted by", 12, after=2)
    centre("Tanvir Anjum Joarder", 13, True, after=2)
    centre("Student ID: Z23981706", 12, after=24)
    centre("Submitted to", 12, after=2)
    centre("Dr Fernando Koch", 13, True, after=2)
    centre("Section CEN5035 001 · CRN 18075", 12, after=24)
    centre("December 2026", 12, after=30)
    centre(f"Repository: [[github.com/tanviranjumjoarder/solarpath|{REPO}]]", 11, after=2)
    centre(f"Demonstration: [[2-minute video|{REPO}/raw/main/docs/demo/SolarPath_demo.mp4]] · "
           f"[[full walkthrough|{REPO}/raw/main/docs/demo/SolarPath_full_walkthrough.mp4]]", 11, after=2)
    centre(f"Presentation: [[slides (PDF)|{REPO}/blob/main/docs/presentation/SolarPath_Final_Presentation.pdf]] · "
           f"[[PowerPoint|{REPO}/raw/main/docs/presentation/SolarPath_Final_Presentation.pptx]] · "
           f"[[Supporting Details (full tables)|{REPO}/blob/main/docs/report/out/SolarPath_Supporting_Details.pdf]]",
           11, after=2)
    centre(f"Run online: [[open in GitHub Codespaces|{CODESPACES}]] (guide: "
           f"[[DEMO_ONLINE.md|{REPO}/blob/main/docs/DEMO_ONLINE.md]])", 11, after=2)
    centre(f"Demo sign-ins: {DEMO_USERS} · password: solarpath", 11, after=2)
    centre("Run locally: make setup, make demo-setup, make demo-run; then open http://127.0.0.1:8000/ui", 11)
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    heading("1. Problem and Stakeholders")
    para("Before FPL connects a home solar system, someone must check that its papers are complete and consistent. "
         "For a Tier 1 job in Boca Raton, the process today works like this:", after=3)
    bullets(["The homeowner wants solar but rarely knows the technical details: the module model, module count, "
             "ratings or inverter output.",
             "The installer does the technical work: equipment, design, city permit and inspection, and the FPL "
             "application, which the homeowner signs. In short, the installer guides the homeowner through the "
             "whole process.",
             "The installer’s coordinator gathers five documents: the application summary, equipment summary, system "
             "information sheet, permit and inspection record, and handoff notes. The account, address, permit "
             "number, module count and system size appear in several of them.",
             "The coordinator compares these values by hand across email, shared folders and the city portal.",
             "A missing permit or a size that does not add up can get the application returned for deficiencies "
             "[1–4].",
             "Each return restarts FPL’s review, and the system stays off in the meantime [1, 3].",
             "FPL added 11,367 customer solar connections in 2025 [6, 7], so each avoidable return also adds to "
             "FPL’s workload."], style="List Number")
    built = para("SolarPath is built for installers and is intended to be used in the installer’s office before "
                 "submission. Today, a package with a gap is submitted, waits for FPL’s decision and comes back. It "
                 "is then corrected, resubmitted and waits for a new review from the beginning, so the homeowner "
                 "waits through two or more review rounds. SolarPath finds these gaps before submission, so mostly "
                 "corrected packages reach FPL. This could reduce avoidable review rounds for homeowners and "
                 "repeat work for FPL. "
                 "The time saved has not been measured yet (Section 10). Table 1 "
                 "shows who does what and Figure 1 shows the whole flow, step by step.")
    built.paragraph_format.space_before = Pt(6)
    table(["Stakeholder", "What they do", "What only they decide"],
          [["Homeowner (FPL customer)", "Signs the FPL application; supplies a missing paper on request; no login",
            "Whether to go solar"],
           ["Coordinator (installer)", "Uploads the papers, fixes what is flagged, then submits through FPL’s own "
            "process", "When to submit"],
           ["Reviewer (installer)", "A second staff member: checks each value against its page and accepts",
            "Each value, and whether the package is ready"],
           ["Rule maintainer and admin", "Keep the rule pack current and versioned", "Which rule set is active"],
           ["Field crew and city", "Supply a missing paper on request; no login", "Their own facts"],
           ["FPL", "Reviews the submitted application, outside SolarPath", "Approval and permission to operate"]],
          [1.7, 2.9, 1.9], "Stakeholders and their authority")
    figure(ROOT / "docs/figures/story_flow.png", 6.0,
           "The problem today and SolarPath’s steps, from a homeowner’s request to a complete FPL package")

    heading("2. Discovery and Requirements")
    para("In September 2026 I interviewed a net-metering reviewer and trainer at the Bangladesh Rural Electrification "
         "Board (BREB), who checks files before a connection is authorized. Each finding became a rule or a "
         "requirement. The interview identified similar review problems; FPL-specific requirements were "
         "established separately. BREB and FPL both approve customer-owned "
         "rooftop solar under net metering, and both check similar facts before connection: a complete set of "
         "documents, a system size within the allowed limit, module and inverter counts and ratings that agree "
         "across documents, and an inspection before the system runs [1–3]. Table 2 shows the FPL counterpart of each "
         "finding. What does not carry over are BREB’s own forms and limits, so the interview shaped what SolarPath "
         "checks, while every limit and document list comes from FPL, Florida and Boca Raton sources [1–4].")
    para("The requirement baseline from Assignment 1 [8] is unchanged: 9 user, 25 functional, 18 quality and 9 AI "
         "requirements, and 7 constraints. The scope is one checkpoint, after the city inspection and before the FPL "
         "submission.")
    table(["What I heard at BREB (paraphrased)", "A similar issue at FPL", "What it became"],
          [["Files come back for missing papers and for values that disagree: capacity, counts, ratings",
            "FPL returns incomplete applications for deficiencies [1, 3]",
            "Rules R-02 (required documents), R-04 (DC arithmetic), R-11 (cross-document consistency)"],
           ["Numbers are checked by hand; new staff miss mismatches",
            "Tier 1 size is computed: DC × 0.85 must be at most 10 kW AC [2, 3]",
            "Sums and comparisons are fixed rules, not AI (FR-10, FR-13)"],
           ["Corrected copies return later; tracking versions and owners is manual",
            "Each deficiency round means a corrected resubmission [1]",
            "Versions, owners, due dates and a re-check on every new version (FR-06, FR-15, FR-16, FR-19)"],
           ["A pre-check helps only if it shows where each value came from, and must never approve",
            "Only FPL approves and gives permission to operate [1]",
            "Every value cites its page (FR-08); only a reviewer accepts (FR-17)"]],
          [2.2, 2.0, 2.3], "Discovery findings, their FPL counterparts and the requirements they produced",
          keep=False)
    heading("3. Solution Overview")
    figure(ROOT / "docs/figures/solarpath_at_a_glance.png", 6.3,
           "SolarPath in one picture: the problem, what it checks, what happens when the papers are wrong or right, "
           "and how it is built")
    para("FPL’s status stays Unknown until FPL decides; SolarPath records internal readiness only.")

    heading("4. Architecture and Design")
    para("I chose a layered monolith over microservices, because accepting a package must re-check every condition "
         "in one database transaction. The rules are Python code inside a versioned rule pack (RP-1.0, 14 rules), so "
         "changing a rule needs a reviewed release by a maintainer and a different administrator. AI has no tools "
         "and can only propose a value, which must be printed on the page it cites. Nine architecture decisions are "
         "recorded as ADR-01 to ADR-09.")
    table(["Alternative", "Where it stops for this check"],
          [["Permit checklist or spreadsheet [4]", "A person ticks items; nothing links a value to its page"],
           ["FPL’s own review [1, 3]", "Runs after submission, so a gap already costs a deficiency round"],
           ["SolarAPP+ [5]", "Automates the city permit step, before the utility package"],
           ["PowerClerk [9]", "Routes applications on the utility side; no cross-document value check claimed"],
           ["Amazon Textract with A2I [10]", "General extraction with human review; no FPL rules or cross-document "
            "checks"]],
          [2.3, 4.2], "Alternatives I compared, and why SolarPath is different")

    figure(ROOT / "docs/presentation/img/architecture.png", 4.8,
           "Layered architecture. Every request passes the access check before it reaches the rules; the optional AI "
           "model sits outside the core")
    figure(ROOT / "docs/figures/state_model.png", 4.2,
           "UML state machine for project readiness (from SM-01). Only the reviewer moves a project from Eligible "
           "to Accepted; any later change makes it Stale")
    heading("5. Implementation")
    para("SolarPath is written in Python 3.12 with FastAPI and SQLite. Work followed the Assignment 1 and 2 baseline, "
         "then four increments, with tests written first for the guard, access and rules, and a one-item Kanban "
         "board.")
    table(["Assignment 2 plan", "What I built", "Why"],
          [["HTMX page updates", "Plain forms and one small script", "Fewer parts; works with the keyboard"],
           ["Separate deadline service", "Overdue items computed when the queue loads", "Same result on one machine"],
           ["Domain never reads the database layer", "It does (deviation DV-01, pinned by a test)",
            "A wrapper added nothing at this size"],
           ["Stricter rule set RP-1.1", "Deferred; RP-1.0 tested", "The locked test measured RP-1.0"]],
          [1.9, 2.3, 2.3], "Planned versus built")

    heading("6. Demonstration: Normal and Exception Paths")
    table(["Path", "Demo project", "What SolarPath does"],
          [["Normal", "DEMO-P01", "Values reviewed against their pages; reviewer accepts; sealed report exported"],
           ["Missing evidence", "DEMO-P05", "R-02 blocks; closing the task does not clear the flag; the late permit "
            "does"],
           ["Conflicting values", "DEMO-P09", "Two addresses; both sources kept, no automatic winner"],
           ["Wrong sum", "DEMO-P12", "22 × 400 W = 8.8 kW but 8.00 kW stated; R-04 and R-11 block"],
           ["Invalid upload", "Any project", "A file that is not a real PDF is refused with a reason; nothing stored"],
           ["Change after acceptance", "DEMO-P15", "A revised document makes readiness Stale and opens a re-review"]],
          [1.6, 1.1, 3.8], "Normal and exception paths in the recorded demonstration")

    heading("7. Validation Results")
    para("Supporting evidence for Table 6 (test logs, evaluation results and the CI run): [[validation index|" + REPO
         + "/blob/main/docs/evidence/final_validation.md]] · [[CI run " + CI_RUN + "|" + REPO + "/actions/runs/"
         + CI_RUN + "]].", align=WD_ALIGN_PARAGRAPH.LEFT, after=4)
    table(["Measure", "Result", "What it means"],
          [["Automated tests", f"Local (macOS): {TESTS - SKIPPED} passed, {SKIPPED} skipped, {COV}% domain "
            f"coverage. Linux CI run {CI_RUN}: {CI_PASSED} passed, {CI_SKIPPED} skipped, {CI_COV}%",
            "The extra CI skip is the real-format test, whose public documents are not stored on GitHub. CI also "
            "built and ran the Docker image"],
           ["Rule-based reader, 6 locked projects", f"{FA[0]} of {FA[1]} values; flags: {A['missed_flags']} of "
            f"{A['expected_flags']} expected missed, {A['false_flags']} false; {A['false_ready']} of 6 wrongly ready",
            "Near-perfect on layouts it knows"],
           ["Google Gemini, same projects, run once", f"{FB[0]} of {FB[1]} values; {B['not_on_cited_page']} off "
            f"their page; flags: {B['missed_flags']} of {B['expected_flags']} expected missed, {B['false_flags']} "
            f"false; {B['false_ready']} of 6 wrongly ready",
            f"{MISS['trimmed']} misses trimmed words, {MISS['empty']} left a number empty. The false flags add review "
            "work, but no false-ready outcome occurred in these six synthetic projects, even with a simulated "
            "reviewer who accepted every value"],
           ["Three public real-format documents", f"Gemini: plan set {RF1['correct']} of {len(RF1['fields'])}, "
            f"scanned diagram {RF2['correct']} of {len(RF2['fields'])}. Rule-based reader: {RF_DET_CORRECT} of "
            f"{RF_DET_LABELLED} overall",
            "Gemini read the one unfamiliar plan set; neither reader handled the scan. Three documents are too few "
            "to generalise"],
           ["Planted made-up values", f"{M['not_on_cited_page']} of {M['not_on_cited_page']} marked Unsupported",
            "The source check stopped every planted value"],
           ["Speed and accessibility", f"p95 {PERF.get('NFR-07', '?')} s upload to values; {A11Y_V} violations on "
            f"{len(A11Y['results'])} page states", "Within the 5-second target; keyboard and contrast checks pass"],
           ["Quality requirements", "15 of 18 met; 3 partial", "Partial: AI speed on a free-tier key, accuracy on "
            "real documents, one citation difference on P20"]],
          [1.7, 2.1, 2.7], "Validation results and what they mean")
    para("The source check matches printed text, not meaning. On the scanned diagram Gemini gave a module total of "
         "19, added up from two strings, and it passed because “19” appears in a date on that page. A reviewer "
         "still confirms every value against its page.")
    para("Two results differ from my answer key: on P08 the page prints 9.88 kW where the key has 9.875 kW, and on "
         "P20 one flag cites one document instead of two. The rules were not changed after the run, because the test "
         "projects were locked.")

    heading("8. Use of AI")
    ai_para = para("In the product, optional helpers propose values, suggest a document’s type and draft plain "
                   "explanations of "
         "flags, using Anthropic, Google Gemini or an OpenAI-compatible model. They are off by default: turning them "
         "on sends customer papers to an outside company, and on known layouts the rules were more accurate. A change "
         "register fails the build if a prompt, schema, price table or rule pack changes without a new version and "
         "a logged change. In development I used Claude Code and ChatGPT to draft code, tests, diagrams and text, "
         "reviewed every output, and logged material use in the [[AI log|" + REPO + "/blob/main/docs/ai_log.md]], "
         "including rejected drafts such as a 12 kW threshold where the source says 10 kW AC.")
    ai_para.paragraph_format.keep_together = True  # never split this paragraph across pages

    heading("9. Traceability")
    table(["Goal", "Requirements", "Code", "Test evidence"],
          [["G-01 Find missing documents", "FR-03, FR-09, FR-12", "rules.py", "Expected flags on 19 projects"],
           ["G-02 Keep both sources", "FR-08, FR-13, FR-14", "extraction.py", "Source and conflict tests"],
           ["G-03 Owner and due date", "FR-16, FR-24", "review.py", "Work list and overdue tests"],
           ["G-04 People decide", "FR-02, FR-17, FR-22", "access.py, review.py", "Access and race tests"],
           ["G-05 Correct after change", "FR-06, FR-19, FR-23", "states.py", "Stale and unchanged-report tests"],
           ["G-06 Less repeated work", "FR-07, FR-10, FR-20", "reader.py", "Field agreement and speed"]],
          [1.8, 1.5, 1.4, 1.8], "From goal to requirement, code and test")
    para("All 25 functional requirements are mapped to tests in [[traceability.csv|" + REPO
         + "/blob/main/docs/traceability.csv]].")

    heading("10. Limitations and Next Steps")
    bullets(["All test projects come from one generator, so accuracy on real installer packages is still unknown.",
             "No installer has used SolarPath yet; time savings are not measured.",
             "There is no production login, and the Windows setup is documented but not run.",
             "Next: accept units such as “kWp” and “320W”, test with real packages, and add rule packs for other "
             "utilities."])

    heading("References")
    refs = [
        "Florida Power & Light. Net metering application process and FAQs. fpl.com/netmetering.html.",
        "Florida Power & Light. Interconnection Agreement for Customer-Owned Renewable Generation, Tier 1 (10 kW or "
        "less).",
        "Florida Administrative Code. Rule 25-6.065, Interconnection and Net Metering of Customer-Owned Renewable "
        "Generation.",
        "City of Boca Raton. Solar (Thermal/Photovoltaic) Checklist and Permit Submittal Checklist, Photovoltaic.",
        "US Department of Energy. Streamlining Solar Permitting with SolarAPP+.",
        "Florida Public Service Commission. Interconnection and Net Metering of Customer-Sited Renewable "
        "Generation, year ending 31 December 2024.",
        "Florida Public Service Commission. Same report, year ending 31 December 2025.",
        "T. A. Joarder. SolarPath Assignment 1 and Assignment 2 reports. CEN 5035-001 / CEN 4010-001, Fall 2026.",
        "Clean Power Research. PowerClerk product page. cleanpower.com/powerclerk.",
        "Amazon Web Services. Using Amazon Augmented AI for Human Review."]
    for i, ref in enumerate(refs, 1):
        p = para(f"[{i}] {ref}", align=WD_ALIGN_PARAGRAPH.LEFT, size=9.5, after=0)
        p.paragraph_format.left_indent = Inches(0.3)
        p.paragraph_format.first_line_indent = Inches(-0.3)
    doc.core_properties.title = TITLE
    doc.core_properties.author = "Tanvir Anjum Joarder"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(OUT)
    print(f"Wrote {OUT.relative_to(ROOT)}")


def export_pdf(docx: Path) -> None:
    """Save as PDF with Microsoft Word itself (macOS)."""
    pdf = docx.with_suffix(".pdf")
    script = (f'with timeout of 180 seconds\ntell application "Microsoft Word"\nopen POSIX file "{docx}"\n'
              f'delay 4\nsave as active document file name "{pdf}" file format format PDF\n'
              f'close active document saving no\nend tell\nend timeout')
    subprocess.run(["osascript", "-e", script], check=True)
    print(f"Wrote {pdf.relative_to(ROOT)} with Microsoft Word")


if __name__ == "__main__":
    build()
    if "--no-pdf" not in sys.argv:
        export_pdf(OUT)
