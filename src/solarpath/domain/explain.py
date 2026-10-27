"""Explanation drafts for flags (FR-25). Built only from the rule text and the cited values."""
from __future__ import annotations

import re

from sqlalchemy.orm import Session

from ..db import ExplanationDraft, Flag, Project, User
from . import aicalls, audit

NUM = re.compile(r"\d[\d,.]*\d|\d")


def _inputs(flag: Flag) -> dict:
    return {"rule_id": flag.rule_id, "message": flag.message,
            "sources": [{"slot": x["slot"], "page": x["page"], "field": x["field"], "value": x["value"]}
                        for x in flag.sources]}


def _template(inputs: dict) -> str:
    cites = "; ".join(f"{x['slot']} page {x['page']}, {x['field']} = {x['value']}" for x in inputs["sources"])
    return inputs["message"] + (f" Cited values: {cites}." if cites else "")


def _allowed_numbers(inputs: dict) -> set[str]:
    blob = inputs["message"] + " " + inputs["rule_id"] + " " + " ".join(
        f"{x['page']} {x['value'] or ''}" for x in inputs["sources"])
    return set(NUM.findall(blob))


def draft(s: Session, now, user: User, p: Project, flag: Flag, explainer, cap: str = "2.00") -> ExplanationDraft:
    inputs = _inputs(flag)
    kind, text = "template", _template(inputs)
    if explainer is not None and getattr(explainer, "uses_ai", False) and aicalls.cap_reached(s, p.id, now, cap):
        audit.record(s, now, user.username, "explanation.draft", "capped", project_id=p.id,
                     affected={"flag_id": flag.id}, reason="cost cap reached; template used")
        explainer = None
    if explainer is not None:
        try:
            candidate = str(explainer(inputs))[:1200]
            if set(NUM.findall(candidate)) <= _allowed_numbers(inputs):
                kind, text = "ai", candidate
            else:  # it quoted something the rule and sources do not contain
                audit.record(s, now, user.username, "explanation.draft", "rejected", project_id=p.id,
                             affected={"flag_id": flag.id}, reason="draft cited values not in the sources")
        except Exception:
            audit.record(s, now, user.username, "explanation.draft", "failed", project_id=p.id,
                         affected={"flag_id": flag.id})
        from .review import active_pack_id

        aicalls.record(s, now, p.id, getattr(explainer, "last_call", None), active_pack_id(s), flag_id=flag.id)
    d = ExplanationDraft(project_id=p.id, flag_id=flag.id, kind=kind, text=text, author=user.username)
    s.add(d)
    s.flush()
    audit.record(s, now, user.username, "explanation.draft", "ok", project_id=p.id,
                 affected={"flag_id": flag.id, "draft_id": d.id, "kind": kind})
    return d


def label(d: ExplanationDraft) -> str:
    base = "AI draft" if d.kind == "ai" else "Template explanation"
    return base + (" (edited)" if d.edited else "")
