"""Cost cap and provenance for GenAI calls (NFR-12, AIR-08, AIR-09). Adapters report; this module records."""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import AiCall

SCHEMA_VERSION = "candidate_observation.schema.json@1"


def spent_today(s: Session, project_id: int, now) -> Decimal:
    day = now.date().isoformat()
    rows = s.scalars(select(AiCall.cost_usd).where(AiCall.project_id == project_id, AiCall.utc.like(f"{day}%")))
    return sum((Decimal(c) for c in rows), Decimal("0"))


def cap_reached(s: Session, project_id: int, now, cap: str) -> bool:
    """The batch is one project's calls in one UTC day; at the cap no new call starts."""
    return spent_today(s, project_id, now) >= Decimal(cap)


def record(s: Session, now, project_id: int, call, rule_pack: str, *, document_id=None, flag_id=None,
           document_sha256=None, attempt: int = 1) -> AiCall | None:
    if call is None:
        return None
    row = AiCall(project_id=project_id, document_id=document_id, flag_id=flag_id, utc=now.isoformat(),
                 capability=call.capability, model=call.model, served_by=call.served_by or "",
                 prompt_version=call.prompt_version, schema_version=SCHEMA_VERSION, rule_pack=rule_pack,
                 document_sha256=document_sha256, attempt=attempt, input_tokens=call.input_tokens,
                 output_tokens=call.output_tokens, cost_usd=str(call.cost_usd), outcome=call.outcome)
    s.add(row)
    s.flush()
    return row
