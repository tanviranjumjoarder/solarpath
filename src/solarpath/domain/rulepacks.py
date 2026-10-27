"""Rule-pack versions and change control (FR-23, NFR-14).

A proposal records each rule's source, applicability and reason. A different person (an administrator)
activates it. Activation records the impact and leaves existing report files untouched. The rule LOGIC is
code (domain/rules.py): a new version changes what is cited and recorded, and a logic change ships as a
code release. That limit is stated in docs/decisions.md.
"""
from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Project, RulePackVersion
from . import audit, review, rules

INACTIVE = {r["id"] for r in rules.RULEPACK["inactive"]}  # source conflicts (R-X1)


class Invalid(Exception):
    pass


def seed(s: Session, now) -> None:
    if s.get(RulePackVersion, rules.RULEPACK["id"]) is None:
        s.add(RulePackVersion(id=rules.RULEPACK["id"], status="Active", proposed_by="baseline", approved_by="baseline",
                              change_reason="Assignment 1 baseline", created_utc=now.isoformat(),
                              rules=[{"id": r["id"], "source": ",".join(r.get("sources", [])),
                                      "applicability": "RP-1.0 context", "reason": "baseline"}
                                     for r in rules.RULEPACK["rules"]]))
        s.commit()


def active_id(s: Session) -> str:
    return s.scalar(select(RulePackVersion.id).where(RulePackVersion.status == "Active")) or rules.RULEPACK_ID


def propose(s: Session, now, user, version: str, reason: str, rule_list: list[dict]) -> RulePackVersion:
    if not re.fullmatch(r"RP-\d+\.\d+", version) or s.get(RulePackVersion, version):
        raise Invalid("version must be new and look like RP-1.1")
    if not reason.strip() or not rule_list:
        raise Invalid("a change reason and at least one rule are required")
    for r in rule_list:
        if not all((r.get(k) or "").strip() for k in ("id", "source", "applicability", "reason")):
            raise Invalid(f"rule {r.get('id', '?')}: source, applicability and reason are required")
    pack = RulePackVersion(id=version, status="Proposed", proposed_by=user.username, change_reason=reason.strip()[:300],
                           rules=rule_list, created_utc=now.isoformat())
    s.add(pack)
    audit.record(s, now, user.username, "rulepack.propose", "ok", affected={"pack": version})
    return pack


def activate(s: Session, now, user, version: str) -> int:
    pack = s.get(RulePackVersion, version)
    if pack is None or pack.status != "Proposed":
        raise Invalid("only a proposed version can be activated")
    if pack.proposed_by == user.username:
        raise Invalid("the person who proposed a version cannot activate it")
    blocked = sorted(r["id"] for r in pack.rules if r["id"] in INACTIVE)
    if blocked:
        raise Invalid(f"{', '.join(blocked)}: source conflict, cannot be activated until the issuer clarifies")
    for old in s.scalars(select(RulePackVersion).where(RulePackVersion.status == "Active")):
        old.status = "Retired"
    pack.status, pack.approved_by, pack.activated_utc = "Active", user.username, now.isoformat()
    s.flush()
    stale = 0
    for p in s.scalars(select(Project)):
        before = p.state
        p.rule_pack = version
        if review.reevaluate(s, now, p.id) == "Stale" and before != "Stale":
            stale += 1
    audit.record(s, now, user.username, "rulepack.activate", "ok", affected={"pack": version, "stale_projects": stale})
    return stale
