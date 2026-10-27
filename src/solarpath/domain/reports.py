"""Immutable internal-readiness report (FR-18). Built only from stored, reviewed data; no AI text unless approved."""
from __future__ import annotations

import hashlib
import io
import os
import textwrap

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings
from ..db import DocumentVersion, ExplanationDraft, Flag, Project, ReadinessDecision, ReportSnapshot, Task
from . import facts as fx
from . import review, rules

LABEL = "Internal review of covered checks only"
BANNER = "SYNTHETIC EDUCATIONAL DATA - NOT VALID FOR SUBMISSION"
BODY_PT = 10.5


class _Writer:
    def __init__(self, title: str):
        self.buf = io.BytesIO()
        self.c = canvas.Canvas(self.buf, pagesize=letter, invariant=1)
        self.c.setTitle(title)
        self.c.setAuthor("SolarPath")
        self.y = 0
        self._page()

    def _page(self):
        self.y = letter[1] - 54
        self.c.setFont("Helvetica-Bold", 9)
        self.c.drawString(54, letter[1] - 30, BANNER)
        self.c.setFont("Helvetica", BODY_PT)

    def line(self, text: str, bold=False, gap=0):
        for part in textwrap.wrap(text, 92) or [""]:
            if self.y < 60:
                self.c.showPage()
                self._page()
            self.c.setFont("Helvetica-Bold" if bold else "Helvetica", BODY_PT + (1.5 if bold else 0))
            self.c.drawString(54, self.y, part)
            self.y -= 14
        self.y -= gap

    def finish(self) -> bytes:
        self.c.save()
        return self.buf.getvalue()


def build_pdf(s: Session, settings: Settings, project_id: int, decision_id: int) -> bytes:
    p = s.get(Project, project_id)
    dec = s.get(ReadinessDecision, decision_id)
    facts = fx.build(s, project_id)
    docs = {d.id: d for d in s.scalars(select(DocumentVersion).where(DocumentVersion.project_id == project_id))}
    w = _Writer(f"SolarPath report {project_id}")
    w.line("SolarPath internal readiness report", bold=True)
    w.line(LABEL, bold=True, gap=6)
    w.line(f"Project {p.installer_project_id} ({p.property_alias}), {p.service_address}")
    w.line(f"Jurisdiction: {p.jurisdiction}; utility: {p.utility}; program: {p.program}; checkpoint: {p.checkpoint}",
           gap=6)
    w.line("Review", bold=True)
    w.line(f"Rule pack {dec.rule_pack}. Accepted by {dec.actor} at {dec.utc}. Reason: {dec.reason}", gap=6)
    w.line("Document versions", bold=True)
    for slot, did in sorted(dec.versions.items()):
        d = docs[did]
        w.line(f"{slot} v{d.version}: {d.filename}, {d.pages} page(s), sha256 {d.sha256}")
    w.line("", gap=2)
    w.line("Covered checks", bold=True)
    open_rules = {f.rule_id for f in review.open_flags(s, project_id)}
    for r in rules.RULEPACK["rules"]:
        state = "open item" if r["id"] in open_rules else "no open flag"
        w.line(f"{r['id']} {r['name']}: {state}")
    w.line("", gap=2)
    w.line("Exclusions", bold=True)
    for line in ("Not covered: city permit approval, FPL approval, permission to operate, engineering or structural "
                 "certification, code compliance, hosting-capacity conclusions.",
                 "Rule R-X1 (Notice of Commencement threshold) is not active: the two city checklists disagree.",
                 "Rules R-06 and R-14 rest on project interpretations and can only ask for confirmation."):
        w.line(line)
    w.line("", gap=2)
    w.line("Reviewed values", bold=True)
    for f in facts.all:
        if f.required:
            w.line(f"{f.slot} {f.field}: {f.raw or '(none)'} (page {f.page}, {f.review})")
    w.line("", gap=2)
    w.line("Open items", bold=True)
    acked = {u["flag_id"] for u in dec.unconfirmed}
    items = [f for f in review.open_flags(s, project_id) if f.severity in ("NeedsConfirmation", "Review")]
    for f in items:
        tag = "unconfirmed, acknowledged by reviewer" if f.id in acked else "open"
        w.line(f"{f.rule_id} {f.field} ({f.severity}, {tag}): {f.message}")
    if not items:
        w.line("None.")
    w.line("", gap=2)
    w.line("Next actions", bold=True)
    tasks = list(s.scalars(select(Task).where(Task.project_id == project_id, Task.state == "Open")))
    for t in tasks:
        w.line(f"{t.action} (owner {t.owner.username}, due {t.due})")
    if not tasks:
        w.line("None open.")
    w.line("", gap=2)
    w.line("External statuses (recorded separately, never changed by this review)", bold=True)
    names = {"city_final_inspection": "City permit", "fpl_application_status": "FPL approval",
             "bidirectional_meter": "Bi-directional meter", "permission_to_operate": "Permission to operate"}
    for m in review.milestones(s, project_id):
        w.line(f"{names[m['kind']]}: {m['value']}")
    approved = list(s.scalars(select(ExplanationDraft).where(ExplanationDraft.project_id == project_id,
                                                             ExplanationDraft.state == "Approved")))
    if approved:
        w.line("", gap=2)
        w.line("Approved explanations", bold=True)
        flags = {f.id: f for f in s.scalars(select(Flag).where(Flag.project_id == project_id))}
        for d in approved:
            w.line(f"Approved explanation, flag {flags[d.flag_id].rule_id} (approved by {d.approved_by}): {d.text}")
    return w.finish()


def snapshot_dir(settings: Settings, project_id: int):
    return settings.data_dir / "reports" / str(project_id)


def create_snapshot(s: Session, settings: Settings, project_id: int, dec: ReadinessDecision) -> ReportSnapshot:
    raw = build_pdf(s, settings, project_id, dec.id)  # all bytes exist before anything is stored
    snap = ReportSnapshot(project_id=project_id, decision_id=dec.id, sha256=hashlib.sha256(raw).hexdigest(),
                          size=len(raw), created_utc=settings.clock().isoformat(), complete=False)
    s.add(snap)
    s.flush()
    folder = snapshot_dir(settings, project_id)
    folder.mkdir(parents=True, exist_ok=True)
    tmp, final = folder / f".{snap.id}.part", folder / f"{snap.id}.pdf"
    tmp.write_bytes(raw)
    os.replace(tmp, final)
    final.chmod(0o444)
    snap.complete = True  # only after the complete file is in place
    return snap
