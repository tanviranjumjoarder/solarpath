"""Current facts of a project: latest observation run of each slot's current version, with decisions applied."""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import SLOTS, DocumentVersion, DocumentWarning, Observation, ReviewDecision
from . import extraction

SLOT_ORDER = ("APP", "EQS", "SLD", "PMT", "HND")
# Fields some rule reads; a reviewer must decide each of them before readiness (R-12).
REQUIRED_FIELDS = frozenset({
    "project_id", "account_alias", "service_address", "service_amps", "annual_consumption_kwh",
    "est_annual_production_kwh", "preapproval_ref", "preapproval_date", "ia_signed_date", "permit_number",
    "dc_kw_stated", "module_make", "module_model", "module_w", "module_count", "inverter_model",
    "inverter_ul1741", "inverter_utility_interactive", "building_department", "work_description",
    "permit_issue_date", "inspection_sts_status", "inspection_ele_final_status", "inspection_ele_final_date",
})


@dataclass
class Fact:
    slot: str
    doc_id: int
    field: str
    obs_id: int
    status: str            # effective value status after decisions
    raw: str | None
    norm: str | None
    unit_status: str
    review: str            # Unreviewed Accepted Corrected Rejected Stale
    page: int
    required: bool
    candidate_raw: str | None
    decision_id: int | None = None

    @property
    def usable(self) -> bool:
        return self.status == "Present" and self.unit_status == "Ok"

    @property
    def value(self) -> str | None:
        return self.norm if self.norm is not None else (" ".join(self.raw.split()) if self.raw else None)


class Facts:
    def __init__(self, docs: dict[str, DocumentVersion], facts: list[Fact], warnings: list[DocumentWarning]):
        self.docs, self.all, self.warnings = docs, facts, warnings
        self._by = {(f.slot, f.field): f for f in facts}

    def get(self, slot: str, field: str) -> Fact | None:
        return self._by.get((slot, field))

    def has_doc(self, slot: str) -> bool:
        return slot in self.docs

    def unreadable(self, slot: str) -> bool:
        fs = [f for f in self.all if f.slot == slot]
        return bool(fs) and all(f.status == "Unreadable" for f in fs)

    def pending(self, slot: str) -> bool:
        """The document exists but extraction has not produced anything yet: no rule judges it now."""
        d = self.docs.get(slot)
        return d is not None and d.state not in ("Failed", "ManualReview") and \
            not any(f.slot == slot for f in self.all)

    def checkable(self, slot: str) -> bool:
        return self.has_doc(slot) and not self.unreadable(slot) and not self.pending(slot)


def current_docs(s: Session, project_id: int) -> dict[str, DocumentVersion]:
    out: dict[str, DocumentVersion] = {}
    for d in s.scalars(select(DocumentVersion).where(DocumentVersion.project_id == project_id)
                       .order_by(DocumentVersion.version)):
        out[d.slot] = d
    return out


def build(s: Session, project_id: int) -> Facts:
    docs = current_docs(s, project_id)
    ids = [d.id for d in docs.values()]
    latest_job = dict(s.execute(select(Observation.document_id, func.max(Observation.job_id))
                                .where(Observation.document_id.in_(ids)).group_by(Observation.document_id)).all()) \
        if ids else {}
    decisions: dict[tuple[int, str], ReviewDecision] = {}
    for dec in s.scalars(select(ReviewDecision).where(ReviewDecision.project_id == project_id)
                         .order_by(ReviewDecision.id)):
        decisions[(dec.document_id, dec.field)] = dec
    slot_of = {d.id: slot for slot, d in docs.items()}
    facts: list[Fact] = []
    for o in s.scalars(select(Observation).where(Observation.document_id.in_(ids)).order_by(Observation.id)) \
            if ids else []:
        if latest_job.get(o.document_id) != o.job_id:
            continue
        status, raw, norm, unit, review = o.value_status, o.raw_text, o.normalized, o.unit_status, "Unreviewed"
        dec = decisions.get((o.document_id, o.field))
        if dec is not None:
            if dec.action == "accept":
                review = "Accepted" if dec.raw_at_decision == o.raw_text else "Stale"
            elif dec.action == "reject":
                review, status, raw, norm, unit = "Rejected", "Missing", None, None, "Ok"
            else:  # correct / manual: the reviewer's value stands, with its source reference
                review, status, raw = "Corrected", "Present", dec.corrected_raw
                norm, unit, status = extraction.normalize(o.field, raw, "Present")
        facts.append(Fact(slot_of[o.document_id], o.document_id, o.field, o.id, status, raw, norm, unit, review,
                          o.page, o.field in REQUIRED_FIELDS, o.raw_text, dec.id if dec else None))
    warns = list(s.scalars(select(DocumentWarning).where(DocumentWarning.document_id.in_(ids)))) if ids else []
    return Facts(docs, facts, warns)


assert set(SLOT_ORDER) <= set(SLOTS)
