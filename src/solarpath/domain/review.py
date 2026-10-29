"""Review and coordination: decisions, flag sync, tasks, escalation, the readiness guard, milestones, queue.

Flag state is derived by `reevaluate` from the rule result alone. Closing a task, or a decision that
changes nothing the rules read, never closes a flag (FR-15).
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import (
    MILESTONES,
    DocumentVersion,
    DocumentWarning,
    ExternalMilestone,
    Flag,
    FlagAck,
    Job,
    Membership,
    Observation,
    Project,
    ReadinessDecision,
    ReviewDecision,
    RulePackVersion,
    Task,
    User,
)
from . import audit, pagetext, projects, rules
from . import facts as fx
from .documents import blob_path


class Refused(Exception):
    def __init__(self, reasons: list[str]):
        super().__init__("; ".join(reasons))
        self.reasons = reasons


class Invalid(Exception):
    pass


# ------------------------------------------------------------------ injection scan at ingest
def scan_document(s: Session, settings, doc: DocumentVersion) -> None:
    for w in s.scalars(select(DocumentWarning).where(DocumentWarning.document_id == doc.id)):
        s.delete(w)
    for pno, text in enumerate(pagetext.page_texts(blob_path(settings, doc.project_id, doc.sha256).read_bytes()), 1):
        if rules.INSTRUCTION_RE.search(text):
            s.add(DocumentWarning(project_id=doc.project_id, document_id=doc.id, page=pno))
    s.flush()


# ------------------------------------------------------------------ flag sync and derived state
def active_pack_id(s: Session) -> str:
    return s.scalar(select(RulePackVersion.id).where(RulePackVersion.status == "Active")) or rules.RULEPACK_ID


def _context(p: Project) -> dict:
    return {f: getattr(p, f) for f in projects.CONTEXT_FIELDS}


def reevaluate(s: Session, now, project_id: int) -> str:
    """Re-run RP-1.0 on the current facts, sync flags, and derive the project's readiness state."""
    p = s.get(Project, project_id)
    facts = fx.build(s, project_id)
    specs = {sp.key: sp for sp in rules.evaluate(_context(p), facts)}
    existing = {f.key: f for f in s.scalars(select(Flag).where(Flag.project_id == project_id))}
    stamp = now.isoformat()
    for key, sp in specs.items():
        fl = existing.get(key)
        if fl is None:
            fl = Flag(project_id=project_id, key=key, rule_id=sp.rule_id, field=sp.field, opened_utc=stamp)
            s.add(fl)
        elif fl.state == "Closed":
            fl.state, fl.closed_utc, fl.opened_utc = "Open", None, stamp
        fl.severity, fl.status, fl.docs, fl.sources = sp.severity, sp.status, sp.docs, sp.sources
        fl.message, fl.cited_sources = sp.message[:400], rules.RULE_SOURCES.get(sp.rule_id, [])
    for key, fl in existing.items():
        if key not in specs and fl.state == "Open":
            fl.state, fl.closed_utc = "Closed", stamp
    s.flush()
    p.rule_pack = active_pack_id(s)
    p.state = derive_state(s, p, facts)
    if p.state == "Stale":
        _open_rereview_task(s, now, p)
    return p.state


REREVIEW = "Re-review after a change to documents, context or rule pack"


def _open_rereview_task(s: Session, now, p: Project) -> None:
    if s.scalar(select(Task.id).where(Task.project_id == p.id, Task.flag_id.is_(None), Task.state == "Open")):
        return
    reviewer = s.scalar(select(User).join(Membership, Membership.user_id == User.id)
                        .where(Membership.project_id == p.id, Membership.role == "reviewer").order_by(User.id))
    if reviewer is not None:
        s.add(Task(project_id=p.id, flag_id=None, action=REREVIEW, owner_id=reviewer.id,
                   due=(now.date().isoformat()), created_utc=now.isoformat()))
        s.flush()


def open_flags(s: Session, project_id: int) -> list[Flag]:
    return list(s.scalars(select(Flag).where(Flag.project_id == project_id, Flag.state == "Open").order_by(Flag.id)))


def acked_ids(s: Session, project_id: int) -> set[int]:
    return set(s.scalars(select(FlagAck.flag_id).join(Flag).where(Flag.project_id == project_id)))


def unreviewed_count(facts: fx.Facts) -> int:
    return sum(1 for f in facts.all if f.required and f.review in ("Unreviewed", "Stale"))


def current_versions(facts: fx.Facts) -> dict[str, int]:
    return {slot: d.id for slot, d in facts.docs.items()}


def last_acceptance(s: Session, project_id: int) -> ReadinessDecision | None:
    return s.scalar(select(ReadinessDecision).where(ReadinessDecision.project_id == project_id,
                                                    ReadinessDecision.outcome == "accepted")
                    .order_by(ReadinessDecision.id.desc()).limit(1))


def derive_state(s: Session, p: Project, facts: fx.Facts) -> str:
    if projects.missing_context(p):
        return "Collecting"
    if s.scalar(select(Job.id).where(Job.project_id == p.id, Job.state.in_(("Queued", "Processing", "Recoverable")))
                .limit(1)):
        return "Processing"
    acc = last_acceptance(s, p.id)
    if acc is not None:
        same = dict(acc.versions) == current_versions(facts) and acc.context == _context(p)
        return "Accepted" if same and acc.rule_pack == active_pack_id(s) else "Stale"
    flags = open_flags(s, p.id)
    if any(f.severity == "OutOfScope" for f in flags):
        return "OutOfScope"
    if any(f.severity in ("Blocking", "Unresolved") for f in flags):
        return "Blocked"
    pending = [f for f in flags if f.severity == "NeedsConfirmation" and f.id not in acked_ids(s, p.id)]
    return "Eligible" if not pending and unreviewed_count(facts) == 0 else "UnderReview"


# ------------------------------------------------------------------ decisions (FR-14)
def decide(s: Session, now, user: User, p: Project, obs: Observation, action: str, reason: str,
           corrected_raw: str | None = None, source_document_id: int | None = None, source_page: int | None = None):
    if action not in ("accept", "reject", "correct", "manual"):
        raise Invalid("unknown action")
    if not reason.strip():
        raise Invalid("a reason is required")
    if action in ("correct", "manual"):
        if not (corrected_raw or "").strip():
            raise Invalid("a corrected value is required")
        src = s.get(DocumentVersion, source_document_id) if source_document_id else None
        if src is None or src.project_id != p.id or not source_page or not 1 <= source_page <= src.pages:
            raise Invalid("a source document and page in this project are required")
    dec = ReviewDecision(project_id=p.id, observation_id=obs.id, document_id=obs.document_id, field=obs.field,
                         action=action, actor=user.username, utc=now.isoformat(), reason=reason.strip()[:300],
                         raw_at_decision=obs.raw_text,
                         corrected_raw=corrected_raw.strip()[:500] if corrected_raw else None,
                         source_document_id=source_document_id, source_page=source_page)
    s.add(dec)
    s.flush()
    audit.record(s, now, user.username, "review.decision", "ok", project_id=p.id,
                 affected={"observation_id": obs.id, "field": obs.field, "decision": action},
                 reason=reason)
    return dec


# ------------------------------------------------------------------ acknowledgements and tasks (FR-15, FR-16)
def acknowledge(s: Session, now, user: User, p: Project, flag: Flag, reason: str) -> FlagAck:
    if not reason.strip():
        raise Invalid("a reason is required")
    if flag.severity not in ("NeedsConfirmation", "Review"):
        raise Invalid("only NeedsConfirmation or Review flags are acknowledged; Blocking flags close by evidence")
    ack = FlagAck(flag_id=flag.id, actor=user.username, utc=now.isoformat(), reason=reason.strip()[:300])
    s.add(ack)
    s.flush()
    audit.record(s, now, user.username, "flag.acknowledge", "ok", project_id=p.id,
                 affected={"flag_id": flag.id, "rule": flag.rule_id}, reason=reason)
    return ack


def assign_task(s: Session, now, user: User, p: Project, flag: Flag, action: str, owner: str, due: str) -> Task:
    member = s.scalar(select(User).join(Membership, Membership.user_id == User.id)
                      .where(Membership.project_id == p.id, User.username == owner))
    try:
        date.fromisoformat(due)
    except ValueError:
        raise Invalid("due must be an ISO date") from None
    if member is None or not action.strip():
        raise Invalid("an action and an owner who is a project member are required")
    t = Task(project_id=p.id, flag_id=flag.id, action=action.strip()[:300], owner_id=member.id, due=due,
             created_utc=now.isoformat())
    s.add(t)
    s.flush()
    audit.record(s, now, user.username, "task.assign", "ok", project_id=p.id,
                 affected={"task_id": t.id, "flag_id": flag.id, "owner": owner})
    return t


def escalations(s: Session, now, project_id: int) -> list[dict]:
    today = now.date().isoformat()
    tasks = list(s.scalars(select(Task).where(Task.project_id == project_id)))
    out = []
    for f in open_flags(s, project_id):
        if f.severity in ("Blocking", "Unresolved") and not any(t.flag_id == f.id and t.state == "Open" for t in tasks):
            out.append({"kind": "Unassigned", "flag_id": f.id, "task_id": None, "rule_id": f.rule_id, "field": f.field})
    for t in tasks:
        if t.state == "Open" and t.due < today:
            out.append({"kind": "Overdue", "flag_id": t.flag_id, "task_id": t.id, "due": t.due,
                        "owner": t.owner.username})
    return out


def worklist(s: Session, now, user: User, *, owner: str | None = None, project: str | None = None) -> dict:
    """Open tasks across the user's projects, soonest due first, plus warnings (FR-16, FR-24 data, read-only).

    Warnings never raise: overdue tasks, one owner with several tasks due the same day, and Blocking or
    Unresolved flags that nobody owns yet (the last only when no owner filter is given).
    """
    today = now.date().isoformat()
    rows, warnings = [], []
    for p in s.scalars(select(Project).join(Membership).where(Membership.user_id == user.id).order_by(Project.id)):
        if project and p.installer_project_id != project:
            continue
        for t in s.scalars(select(Task).where(Task.project_id == p.id, Task.state == "Open")):
            if owner and t.owner.username != owner:
                continue
            rows.append({"task_id": t.id, "project": p.installer_project_id, "due": t.due,
                         "owner": t.owner.username, "action": t.action, "overdue": t.due < today})
        if owner is None:
            warnings += [f"{p.installer_project_id}: {e['rule_id']} {e['field']} has no open task"
                         for e in escalations(s, now, p.id) if e["kind"] == "Unassigned"]
    rows.sort(key=lambda r: (r["due"], r["project"], r["task_id"]))
    warnings += [f"Overdue since {r['due']}: {r['project']} task {r['task_id']} ({r['owner']})"
                 for r in rows if r["overdue"]]
    same_day: dict[tuple, list] = {}
    for r in rows:
        same_day.setdefault((r["owner"], r["due"]), []).append(r)
    warnings += [f"{who} has {len(group)} tasks due {due}: " + ", ".join(f"{g['project']}#{g['task_id']}"
                                                                         for g in group)
                 for (who, due), group in sorted(same_day.items()) if len(group) > 1]
    return {"tasks": rows, "warnings": warnings}


# ------------------------------------------------------------------ readiness guard (FR-17)
def guard_reasons(s: Session, p: Project, expected: dict[str, int] | None, rule_pack: str) -> list[str]:
    facts = fx.build(s, p.id)
    reasons: list[str] = []
    if projects.missing_context(p):
        reasons.append("context_incomplete: " + ", ".join(projects.missing_context(p)))
    current = current_versions(facts)
    exp = {k: int(v) for k, v in (expected or {}).items()}
    stale = sorted(k for k in set(current) | set(exp) if current.get(k) != exp.get(k))
    if stale:
        reasons.append("stale_versions: " + ", ".join(stale))
    if rule_pack != active_pack_id(s):
        reasons.append(f"rule_pack: expected {rule_pack}, current {active_pack_id(s)}")
    if s.scalar(select(Job.id).where(Job.project_id == p.id, Job.state.in_(("Queued", "Processing", "Recoverable")))
                .limit(1)):
        reasons.append("processing: extraction jobs are still running")
    n = unreviewed_count(facts)
    if n:
        reasons.append(f"unreviewed_observations: {n}")
    acks = acked_ids(s, p.id)
    for f in open_flags(s, p.id):
        if f.severity in rules.BLOCKING:
            reasons.append(f"open_flag: {f.rule_id} {f.field} ({f.severity})")
        elif f.severity == "NeedsConfirmation" and f.id not in acks:
            reasons.append(f"unacknowledged_confirmation: {f.rule_id} {f.field}")
    return reasons


def accept_readiness(s: Session, now, settings, user: User, p: Project, expected: dict[str, int] | None,
                     rule_pack: str, reason: str) -> tuple[ReadinessDecision, bool]:
    """Runs inside a BEGIN IMMEDIATE transaction. Returns (decision, created)."""
    if not reason.strip():
        raise Invalid("a reason is required")
    reevaluate(s, now, p.id)
    facts = fx.build(s, p.id)
    prior = last_acceptance(s, p.id)
    if prior is not None and prior.versions == current_versions(facts) and prior.rule_pack == rule_pack \
            and prior.context == _context(p) and {k: int(v) for k, v in (expected or {}).items()} == prior.versions:
        return prior, False  # same request again: idempotent
    reasons = guard_reasons(s, p, expected, rule_pack)
    if reasons:
        audit.record(s, now, user.username, "readiness.accept", "refused", project_id=p.id, reason=reasons[0])
        s.commit()
        raise Refused(reasons)
    acks = acked_ids(s, p.id)
    unconfirmed = [{"flag_id": f.id, "rule_id": f.rule_id, "field": f.field} for f in open_flags(s, p.id)
                   if f.severity == "NeedsConfirmation" and f.id in acks]
    dec = ReadinessDecision(project_id=p.id, actor=user.username, utc=now.isoformat(), outcome="accepted",
                            versions=current_versions(facts), rule_pack=rule_pack, reason=reason.strip()[:300],
                            unconfirmed=unconfirmed, context=_context(p))
    s.add(dec)
    s.flush()
    from . import reports  # imported here: reports reads this module

    reports.create_snapshot(s, settings, p.id, dec)
    for t in s.scalars(select(Task).where(Task.project_id == p.id, Task.flag_id.is_(None), Task.state == "Open")):
        t.state, t.closed_utc = "Done", now.isoformat()
    audit.record(s, now, user.username, "readiness.accept", "ok", project_id=p.id,
                 versions={k: v for k, v in dec.versions.items()})
    p.state = "Accepted"
    return dec, True


# ------------------------------------------------------------------ external milestones (FR-22)
def record_milestone(s: Session, now, user: User, p: Project, kind: str, value: str, when: str | None,
                     source_document_id: int | None) -> ExternalMilestone:
    src = s.get(DocumentVersion, source_document_id) if source_document_id else None
    try:
        date.fromisoformat(when or "")
    except ValueError:
        raise Invalid("a date is required") from None
    if kind not in MILESTONES or not value.strip() or src is None or src.project_id != p.id:
        raise Invalid("a known kind, a value and a source document in this project are required")
    m = ExternalMilestone(project_id=p.id, kind=kind, value=value.strip()[:100], date=when,
                          source_document_id=src.id, actor=user.username, utc=now.isoformat())
    s.add(m)
    s.flush()
    audit.record(s, now, user.username, "milestone.record", "ok", project_id=p.id,
                 affected={"kind": kind, "source_document_id": src.id})
    return m


def milestones(s: Session, project_id: int) -> list[dict]:
    latest = {}
    for m in s.scalars(select(ExternalMilestone).where(ExternalMilestone.project_id == project_id)
                       .order_by(ExternalMilestone.id)):
        latest[m.kind] = m
    return [{"kind": k, "value": latest[k].value if k in latest else "Unknown",
             "date": latest[k].date if k in latest else None,
             "source_document_id": latest[k].source_document_id if k in latest else None} for k in MILESTONES]


# ------------------------------------------------------------------ queue (FR-24)
SUGGESTED_ACTION = {
    "Collecting": "Complete context and upload evidence", "Processing": "Check extraction progress",
    "Blocked": "Resolve flags and assign follow-up", "OutOfScope": "Review project scope",
    "UnderReview": "Review values and confirmations", "Stale": "Re-review changed evidence",
    "Eligible": "Reviewer can accept readiness", "Accepted": "View the accepted report",
}


def queue(s: Session, user: User, *, status=None, owner=None, flag_type=None, due_before=None,
          processing=None, q=None) -> list[dict]:
    """`next_action` is the soonest open task (with owner and due); `suggested_action` is a hint from the state."""
    rows = []
    needle = (q or "").strip().casefold()
    for p in s.scalars(select(Project).join(Membership).where(Membership.user_id == user.id).order_by(Project.id)):
        if needle and needle not in f"{p.installer_project_id or ''} {p.id}".casefold():
            continue
        flags = open_flags(s, p.id)
        tasks = [t for t in s.scalars(select(Task).where(Task.project_id == p.id, Task.state == "Open"))]
        current_ids = {d.id for d in fx.current_docs(s, p.id).values()}
        latest_jobs = {}
        for job in s.scalars(select(Job).where(Job.document_id.in_(current_ids)).order_by(Job.id)):
            latest_jobs[job.document_id] = job.state
        jobs = list(latest_jobs.values())
        if status and p.state != status:
            continue
        if flag_type and not any(f.rule_id == flag_type for f in flags):
            continue
        if owner and not any(t.owner.username == owner for t in tasks):
            continue
        if due_before and not any(t.due <= due_before for t in tasks):
            continue
        if processing and processing not in jobs:
            continue
        nxt = min(tasks, key=lambda t: (t.due, t.id)) if tasks else None
        rows.append({"id": p.id, "installer_project_id": p.installer_project_id, "state": p.state,
                     "open_flags": sorted({f.rule_id for f in flags}), "next_action": nxt.action if nxt else None,
                     "suggested_action": SUGGESTED_ACTION.get(p.state, "Open project"),
                     "owner": nxt.owner.username if nxt else None, "due": nxt.due if nxt else None,
                     "processing": sorted(set(jobs))})
    return rows


# ------------------------------------------------------------------ manual entry (FR-09, FR-14, UR-09)
def manual_entry(s: Session, now, user: User, p: Project, doc: DocumentVersion, field: str, raw: str, page: int,
                 reason: str) -> ReviewDecision:
    """A reviewer enters a value by hand, citing the page. Works when extraction failed or found nothing."""
    from .lexicon import SLOT_FIELDS

    allowed = [f for f in SLOT_FIELDS.get(doc.slot, []) if f not in ("checklist", "notes")]
    if field not in allowed:
        raise Invalid(f"{field} is not a field of the {doc.slot} document")
    if not (1 <= (page or 0) <= doc.pages):
        raise Invalid("the page must exist in the document")
    latest = s.scalar(select(Observation.job_id).where(Observation.document_id == doc.id)
                      .order_by(Observation.job_id.desc()).limit(1))
    obs = s.scalar(select(Observation).where(Observation.job_id == latest, Observation.field == field)) \
        if latest else None
    if obs is None:
        if latest is None:  # nothing was ever extracted: a manual run holds the hand-entered values
            job = Job(project_id=p.id, document_id=doc.id, state="Succeeded", error="manual entry")
            s.add(job)
            s.flush()
            latest = job.id
        obs = Observation(project_id=p.id, document_id=doc.id, job_id=latest, run_id="manual", extractor="manual",
                          extractor_version="-", field=field, raw_text=None, claimed_status="Missing",
                          value_status="Missing", page=page, explanation="Entered by hand")
        s.add(obs)
        s.flush()
    if doc.state == "Failed":
        doc.state = "ManualReview"  # SM-02: Failed -> ManualReview
    return decide(s, now, user, p, obs, "manual", reason, raw, doc.id, page)
