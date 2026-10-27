"""Server-side authorization (FR-02): membership in the project AND a role permitted for the action."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Membership, User

PERMITTED: dict[str, set[str]] = {
    "project.read": {"coordinator", "reviewer"},
    "project.update": {"coordinator"},
    "document.read": {"coordinator", "reviewer"},
    "document.upload": {"coordinator"},
    "audit.read": {"coordinator", "reviewer"},
    "job.read": {"coordinator", "reviewer"},
    "flag.read": {"coordinator", "reviewer"},
    "flag.ack": {"reviewer"},
    "decision.write": {"reviewer"},
    "task.write": {"coordinator"},
    "readiness.read": {"coordinator", "reviewer"},
    "readiness.accept": {"reviewer"},
    "milestone.write": {"coordinator"},
}


class Denied(Exception):
    pass


def authorize(s: Session, user: User, project_id: int, action: str) -> Membership:
    m = s.scalar(select(Membership).where(Membership.project_id == project_id, Membership.user_id == user.id))
    if m is None or m.role not in PERMITTED[action] or user.role not in PERMITTED[action]:
        raise Denied(action)
    return m
