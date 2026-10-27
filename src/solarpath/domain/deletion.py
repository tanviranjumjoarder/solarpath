"""Administrator deletion of a project (NFR-13): every row and file goes, one tombstone event stays."""
from __future__ import annotations

import shutil

from sqlalchemy import delete, select, text, update
from sqlalchemy.orm import Session

from ..config import Settings
from ..db import (
    AuditEvent,
    DocumentVersion,
    DocumentWarning,
    ExplanationDraft,
    ExternalMilestone,
    Flag,
    FlagAck,
    Job,
    Membership,
    Observation,
    Project,
    Quarantine,
    ReadinessDecision,
    ReportSnapshot,
    ReviewDecision,
    Task,
)
from . import audit

# (table, trigger name) pairs of the append-only protection
_GUARDED = (("audit_event", "audit_no_delete"), ("review_decision", "review_decision_no_delete"),
            ("flag_ack", "flag_ack_no_delete"), ("readiness_decision", "readiness_decision_no_delete"))


def delete_project(s: Session, settings: Settings, admin, project_id: int) -> None:
    flag_ids = list(s.scalars(select(Flag.id).where(Flag.project_id == project_id)))
    job_ids = list(s.scalars(select(Job.id).where(Job.project_id == project_id)))
    for _, trg in _GUARDED:  # the append-only triggers are lifted for this one transaction, then restored
        s.execute(text(f"DROP TRIGGER IF EXISTS {trg}"))
    s.execute(delete(FlagAck).where(FlagAck.flag_id.in_(flag_ids)))
    s.execute(delete(Quarantine).where(Quarantine.job_id.in_(job_ids)))
    for model in (ExternalMilestone, ExplanationDraft, Task, ReportSnapshot, ReviewDecision, ReadinessDecision, Flag,
                  DocumentWarning, Observation, Job, AuditEvent):
        s.execute(delete(model).where(model.project_id == project_id))
    s.execute(update(DocumentVersion).where(DocumentVersion.project_id == project_id).values(supersedes_id=None))
    s.execute(delete(DocumentVersion).where(DocumentVersion.project_id == project_id))
    s.execute(delete(Membership).where(Membership.project_id == project_id))
    s.execute(delete(Project).where(Project.id == project_id))
    for tbl, trg in _GUARDED:
        s.execute(text(f"CREATE TRIGGER IF NOT EXISTS {trg} BEFORE DELETE ON {tbl} "
                       f"BEGIN SELECT RAISE(ABORT, '{tbl} is append-only'); END"))
    audit.record(s, settings.clock(), admin.username, "project.delete", "ok",
                 affected={"deleted_project_id": project_id})
    s.commit()
    for folder in (settings.blob_dir / str(project_id), settings.data_dir / "reports" / str(project_id)):
        shutil.rmtree(folder, ignore_errors=True)
