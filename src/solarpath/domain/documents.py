"""Evidence intake (FR-03 to FR-06): validate, hash, deduplicate, append versions. Bytes are write-once."""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import Settings
from ..db import SLOTS, DocumentVersion, Job, User
from . import audit, pdfcheck


class Rejected(Exception):
    def __init__(self, reason: str, status: int = 422):
        super().__init__(reason)
        self.reason, self.status = reason, status


@dataclass
class Intake:
    doc: DocumentVersion
    job: Job
    duplicate: bool


def blob_path(settings: Settings, project_id: int, sha256: str) -> Path:
    return settings.blob_dir / str(project_id) / f"{sha256}.pdf"


def _reject(s, now, user, project_id, slot, reason, status=422):
    # The audit row is committed by the caller even though the upload fails (FR-21).
    audit.record(s, now, user.username, "document.upload", "rejected", project_id=project_id,
                 affected={"slot": slot}, reason=reason)
    raise Rejected(reason, status)


def current_version(s: Session, project_id: int, slot: str) -> DocumentVersion | None:
    return s.scalar(select(DocumentVersion).where(DocumentVersion.project_id == project_id,
                                                  DocumentVersion.slot == slot)
                    .order_by(DocumentVersion.version.desc()).limit(1))


ACTIVE_JOB_STATES = ("Queued", "Processing", "Recoverable")


def request_rerun(s: Session, now, user: User, doc: DocumentVersion) -> tuple[Job, bool]:
    """Queue a fresh extraction of the current version (FR-20). Returns (job, created).

    A superseded version is refused. If a job is already queued or running, that job is returned and
    nothing new is queued, so a double click or a repeated API call is harmless.
    """
    current = current_version(s, doc.project_id, doc.slot)
    if current is None or current.id != doc.id:
        raise Rejected("Only the current document version can be re-extracted.", 409)
    active = s.scalar(select(Job).where(Job.document_id == doc.id, Job.state.in_(ACTIVE_JOB_STATES))
                      .order_by(Job.id.desc()).limit(1))
    if active is not None:
        return active, False
    job = Job(project_id=doc.project_id, document_id=doc.id, state="Queued")
    s.add(job)
    audit.record(s, now, user.username, "document.rerun", "ok", project_id=doc.project_id,
                 affected={"document_id": doc.id})
    s.flush()
    return job, True


def upload(s: Session, settings: Settings, user: User, project_id: int, slot: str, filename: str,
           data: bytes, supersedes_id: int | None) -> Intake:
    now = settings.clock()
    if slot not in SLOTS:
        _reject(s, now, user, project_id, slot[:8], f"Unknown evidence slot; use one of {', '.join(SLOTS)}.")
    info, reason = pdfcheck.check(data, max_bytes=settings.max_bytes, max_pages=settings.max_pages)
    if info is None:
        _reject(s, now, user, project_id, slot, reason)

    sha = hashlib.sha256(data).hexdigest()
    existing = s.scalar(select(DocumentVersion).where(DocumentVersion.project_id == project_id,
                                                      DocumentVersion.sha256 == sha))
    if existing is not None:  # FR-05: idempotent, filename ignored
        job = s.scalar(select(Job).where(Job.document_id == existing.id))
        audit.record(s, now, user.username, "document.upload", "duplicate", project_id=project_id,
                     affected={"document_id": existing.id}, versions={"version": existing.version})
        return Intake(existing, job, True)

    latest = current_version(s, project_id, slot)
    if supersedes_id is None and latest is not None:
        _reject(s, now, user, project_id, slot,
                f"Slot {slot} already has version {latest.version}; upload as an explicit revision.", 409)
    if supersedes_id is not None:
        target = s.get(DocumentVersion, supersedes_id)
        if target is None or target.project_id != project_id or target.slot != slot:
            _reject(s, now, user, project_id, slot, "Revision target is not a version of this slot.")
        if latest is None or latest.id != target.id:
            _reject(s, now, user, project_id, slot,
                    "Revision target is no longer the current version; reload and retry.", 409)

    doc = DocumentVersion(project_id=project_id, slot=slot, version=(latest.version + 1) if latest else 1,
                          supersedes_id=supersedes_id, filename=os.path.basename(filename)[:255],
                          uploader_id=user.id, received_utc=now.isoformat(), sha256=sha, size=len(data),
                          pages=info.pages, state="Queued")
    s.add(doc)
    s.flush()
    job = Job(project_id=project_id, document_id=doc.id, state="Queued")
    s.add(job)
    path = blob_path(settings, project_id, sha)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_bytes(data)
        path.chmod(0o444)  # write-once
    s.flush()
    audit.record(s, now, user.username, "document.upload", "ok", project_id=project_id,
                 affected={"document_id": doc.id, "slot": slot},
                 versions={"version": doc.version, "supersedes": supersedes_id} if supersedes_id
                 else {"version": doc.version})
    return Intake(doc, job, False)


def max_version(s: Session, project_id: int, slot: str) -> int:
    return s.scalar(select(func.max(DocumentVersion.version)).where(
        DocumentVersion.project_id == project_id, DocumentVersion.slot == slot)) or 0
