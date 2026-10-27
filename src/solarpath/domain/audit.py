"""Append-only audit trail (FR-21). Never pass secrets or document text into `reason`."""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..db import AuditEvent


def record(s: Session, now, actor: str, action: str, outcome: str, *, project_id=None,
           affected=None, versions=None, reason: str = "") -> AuditEvent:
    ev = AuditEvent(utc=now.isoformat(), actor=actor, action=action, outcome=outcome,
                    project_id=project_id, affected=affected or {}, versions=versions or {},
                    reason=reason[:200])
    s.add(ev)
    s.flush()
    return ev
