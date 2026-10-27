"""Project context (FR-01). Jurisdiction is only ever what the coordinator states explicitly."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Membership, Project, User
from . import audit

CONTEXT_FIELDS = ("installer_project_id", "property_alias", "service_address", "jurisdiction",
                  "utility", "program", "system_type", "storage", "checkpoint")
REQUIRED_FOR_REVIEW = ("jurisdiction", "utility", "checkpoint")  # SM-01 Collecting -> Processing


def missing_context(p: Project) -> list[str]:
    return [f for f in REQUIRED_FOR_REVIEW if not (getattr(p, f) or "").strip()]


def refresh_state(p: Project) -> None:
    if p.state == "Collecting" and not missing_context(p):
        p.state = "Processing"
    elif p.state == "Processing" and missing_context(p):
        p.state = "Collecting"


class UnknownMember(Exception):
    pass


def create_project(s: Session, now, creator: User, data: dict, members: list[str]) -> Project:
    p = Project(state="Collecting", **{k: data.get(k) for k in CONTEXT_FIELDS if k in data})
    refresh_state(p)
    s.add(p)
    s.flush()
    s.add(Membership(project_id=p.id, user_id=creator.id, role=creator.role))
    for name in dict.fromkeys(members):
        u = s.scalar(select(User).where(User.username == name))
        if u is None:
            raise UnknownMember(name)
        if u.id != creator.id:
            s.add(Membership(project_id=p.id, user_id=u.id, role=u.role))
    audit.record(s, now, creator.username, "project.create", "ok", project_id=p.id)
    return p


def update_context(s: Session, now, actor: User, p: Project, changes: dict) -> Project:
    for k, v in changes.items():
        if k in CONTEXT_FIELDS:
            setattr(p, k, v)
    refresh_state(p)
    audit.record(s, now, actor.username, "project.update", "ok", project_id=p.id,
                 affected={"fields": sorted(k for k in changes if k in CONTEXT_FIELDS)})
    return p
