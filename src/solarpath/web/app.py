"""HTTP layer. Every route that touches project content calls `authorize` first (FR-02)."""
from __future__ import annotations

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import Settings
from ..db import (
    SLOTS,
    DocumentVersion,
    ExplanationDraft,
    Flag,
    Job,
    Observation,
    Project,
    ReportSnapshot,
    RulePackVersion,
    Task,
    User,
    make_session_factory,
)
from ..domain import (
    audit,
    deletion,
    documents,
    explain,
    pagetext,
    projects,
    reports,
    review,
    rulepacks,
    users,
)
from ..domain import facts as fx
from ..domain.access import Denied, authorize
from ..domain.worker import Worker
from ..security import SessionSigner

COOKIE = "sp_session"


class ProjectIn(BaseModel):
    installer_project_id: str = ""
    property_alias: str = ""
    service_address: str = ""
    jurisdiction: str = ""
    utility: str = ""
    program: str = ""
    system_type: str = ""
    storage: bool | None = None
    checkpoint: str = ""
    members: list[str] = []


class DecisionIn(BaseModel):
    action: str
    reason: str = ""
    corrected_raw: str | None = None
    source_document_id: int | None = None
    source_page: int | None = None


class ManualIn(BaseModel):
    field: str
    value: str = ""
    page: int = 1
    reason: str = ""


class BulkDecisionIn(BaseModel):
    observation_ids: list[int]
    action: str = "accept"
    reason: str = ""


class AckIn(BaseModel):
    reason: str = ""


class TaskIn(BaseModel):
    action: str
    owner: str
    due: str


class TaskPatch(BaseModel):
    state: str


class AcceptIn(BaseModel):
    expected_versions: dict[str, int] | None = None
    rule_pack: str = ""
    reason: str = ""


class MilestoneIn(BaseModel):
    kind: str
    value: str = ""
    date: str | None = None
    source_document_id: int | None = None


class RuleIn(BaseModel):
    id: str
    source: str = ""
    applicability: str = ""
    reason: str = ""


class ProposalIn(BaseModel):
    version: str
    change_reason: str = ""
    rules: list[RuleIn] = []


class TextIn(BaseModel):
    text: str


class ProjectPatch(BaseModel):
    installer_project_id: str | None = None
    property_alias: str | None = None
    service_address: str | None = None
    jurisdiction: str | None = None
    utility: str | None = None
    program: str | None = None
    system_type: str | None = None
    storage: bool | None = None
    checkpoint: str | None = None


def project_json(p: Project) -> dict:
    d = {f: getattr(p, f) for f in ("id", "state", *projects.CONTEXT_FIELDS)}
    d["members"] = sorted(m.user.username for m in p.members)
    d["missing_context"] = projects.missing_context(p)
    return d


def doc_json(d: DocumentVersion, latest: dict[str, int]) -> dict:
    return {"id": d.id, "project_id": d.project_id, "slot": d.slot, "version": d.version,
            "supersedes_id": d.supersedes_id, "filename": d.filename, "uploader": d.uploader.username,
            "received_utc": d.received_utc, "sha256": d.sha256, "size": d.size, "pages": d.pages,
            "state": d.state, "is_current": d.version == latest[d.slot], "suggested_slot": d.suggested_slot,
            "suggested_by": d.suggested_by}


def obs_json(o: Observation) -> dict:
    uncertain = o.value_status != "Present"
    return {"id": o.id, "field": o.field, "raw_text": o.raw_text, "claimed_status": o.claimed_status,
            "value_status": o.value_status, "page": o.page, "char_start": o.char_start, "char_end": o.char_end,
            "literal_support": o.literal_support, "normalized": o.normalized, "unit_status": o.unit_status,
            "review_state": o.review_state, "extractor": o.extractor, "extractor_version": o.extractor_version,
            "run_id": o.run_id, "explanation": o.explanation,
            "usable": o.value_status == "Present" and o.unit_status == "Ok",
            "offers": ["manual_entry", "clarification_task"] if uncertain or o.unit_status != "Ok" else []}


def create_app(settings: Settings) -> FastAPI:
    if not settings.secret_key:
        raise RuntimeError("SOLARPATH_SECRET_KEY is not set (see .env.example)")
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    if settings.ai_enabled:  # GenAI agents only with a key AND SOLARPATH_AI=on (AIR-08)
        from ..adapters.providers import selected

        _, _, _, (extractor, slot_checker, explainer) = selected(settings.ai_provider)
        model = settings.ai_model or None
        settings.extractor_factory = settings.extractor_factory or (lambda: extractor(model=model))
        settings.explainer_factory = settings.explainer_factory or (lambda: explainer(model=model))
        settings.slot_checker_factory = settings.slot_checker_factory or (lambda: slot_checker(model=model))
    factory = make_session_factory(settings.db_path)
    signer = SessionSigner(settings.secret_key)
    app = FastAPI(title="SolarPath", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.session_factory = factory
    app.state.settings = settings
    with factory() as s0:
        rulepacks.seed(s0, settings.clock())
    app.state.worker = Worker(factory, settings)
    if settings.run_worker:
        app.state.worker.start()
    else:
        app.state.worker.recover_expired()

    def db():
        with factory() as s:
            yield s

    def me(request: Request) -> User:
        """Short transaction of its own, so the route's session is the only one holding the write lock."""
        data = signer.read(request.cookies.get(COOKIE))
        with factory() as s0:
            user = s0.get(User, data["uid"]) if data else None
        if user is None:
            raise HTTPException(401, "login required")
        request.state.csrf = data["csrf"]
        return user

    def csrf(request: Request, user: User = Depends(me)) -> User:
        if request.headers.get("X-CSRF-Token") != request.state.csrf:
            with factory() as s0:
                audit.record(s0, settings.clock(), user.username, "csrf.check", "denied",
                             reason=request.url.path[:100])
                s0.commit()
            raise HTTPException(403, "forbidden")
        return user

    @app.exception_handler(Denied)
    async def _denied(request: Request, exc: Denied):
        if request.url.path.startswith("/ui"):
            return app.state.ui_denied(request)
        return JSONResponse({"detail": "forbidden"}, status_code=403)

    def guard(s: Session, user: User, pid: int, action: str):
        """authorize + audit the denial in its own transaction (no project data in the answer)."""
        try:
            return authorize(s, user, pid, action)
        except Denied:
            s.rollback()
            audit.record(s, settings.clock(), user.username, action, "denied",
                         project_id=pid if s.get(Project, pid) else None)
            s.commit()
            raise

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.post("/login")
    def login(username: str = Form(), password: str = Form(), s: Session = Depends(db)):
        user = users.authenticate(s, username, password)
        now = settings.clock()
        if user is None:
            audit.record(s, now, username[:64], "login", "denied")
            s.commit()
            return JSONResponse({"detail": "invalid credentials"}, status_code=401)
        token, token_csrf = signer.issue(user.id)
        audit.record(s, now, user.username, "login", "ok")
        s.commit()
        r = JSONResponse({"csrf_token": token_csrf, "username": user.username, "role": user.role})
        r.set_cookie(COOKIE, token, httponly=True, samesite="strict", secure=False, path="/",
                     max_age=signer.max_age)
        return r

    @app.post("/projects", status_code=201)
    def create_project(body: ProjectIn, user: User = Depends(csrf), s: Session = Depends(db)):
        if user.role != "coordinator":
            audit.record(s, settings.clock(), user.username, "project.create", "denied")
            s.commit()
            raise Denied("project.create")
        data = body.model_dump()
        try:
            p = projects.create_project(s, settings.clock(), user, data, data.pop("members"))
        except projects.UnknownMember as e:
            s.rollback()
            raise HTTPException(422, f"unknown member {e}") from None
        review.reevaluate(s, settings.clock(), p.id)
        s.commit()
        return {"id": p.id, "state": p.state}

    @app.get("/projects")
    def list_projects(user: User = Depends(me), s: Session = Depends(db)):
        rows = s.scalars(select(Project).join(Project.members).where(
            Project.members.any(user_id=user.id)).order_by(Project.id)).unique()
        return [project_json(p) for p in rows]

    @app.get("/projects/{project_id}")
    def get_project(project_id: int, user: User = Depends(me), s: Session = Depends(db)):
        guard(s, user, project_id, "project.read")
        return project_json(s.get(Project, project_id))

    @app.patch("/projects/{project_id}")
    def patch_project(project_id: int, body: ProjectPatch, user: User = Depends(csrf), s: Session = Depends(db)):
        guard(s, user, project_id, "project.update")
        p = projects.update_context(s, settings.clock(), user, s.get(Project, project_id),
                                    body.model_dump(exclude_unset=True))
        review.reevaluate(s, settings.clock(), project_id)
        s.commit()
        return project_json(p)

    @app.post("/projects/{project_id}/documents", status_code=201)
    def upload_document(project_id: int, slot: str = Form(), supersedes: int | None = Form(None),
                        file: UploadFile = File(), user: User = Depends(csrf), s: Session = Depends(db)):
        guard(s, user, project_id, "document.upload")
        data = file.file.read(settings.max_bytes + 2)
        try:
            res = documents.upload(s, settings, user, project_id, slot, file.filename or "upload.pdf",
                                   data, supersedes)
        except documents.Rejected as e:
            s.commit()  # keep the audit row, nothing else was added
            return JSONResponse({"reason": e.reason}, status_code=e.status)
        except IntegrityError:
            # A concurrent upload won the unique (project, hash) or (project, slot, version) race.
            s.rollback()
            return JSONResponse({"reason": "A concurrent upload changed this slot; reload and retry."},
                                status_code=409)
        review.reevaluate(s, settings.clock(), project_id)
        s.commit()
        body = {"document_id": res.doc.id, "job_id": res.job.id, "version": res.doc.version,
                "sha256": res.doc.sha256, "duplicate": res.duplicate}
        return JSONResponse(body, status_code=200 if res.duplicate else 201)

    def latest_map(s: Session, pid: int) -> dict[str, int]:
        return {slot: documents.max_version(s, pid, slot) for slot in SLOTS}

    @app.get("/projects/{project_id}/documents")
    def list_documents(project_id: int, user: User = Depends(me), s: Session = Depends(db)):
        guard(s, user, project_id, "document.read")
        latest = latest_map(s, project_id)
        rows = s.scalars(select(DocumentVersion).where(DocumentVersion.project_id == project_id)
                         .order_by(DocumentVersion.id))
        return [doc_json(d, latest) for d in rows]

    def load_doc(s: Session, pid: int, did: int) -> DocumentVersion:
        d = s.get(DocumentVersion, did)
        if d is None or d.project_id != pid:
            raise HTTPException(404, "not found")
        return d

    @app.get("/projects/{project_id}/documents/{document_id}")
    def get_document(project_id: int, document_id: int, user: User = Depends(me), s: Session = Depends(db)):
        guard(s, user, project_id, "document.read")
        return doc_json(load_doc(s, project_id, document_id), latest_map(s, project_id))

    @app.get("/projects/{project_id}/documents/{document_id}/file")
    def get_file(project_id: int, document_id: int, user: User = Depends(me), s: Session = Depends(db)):
        guard(s, user, project_id, "document.read")
        d = load_doc(s, project_id, document_id)
        return Response(documents.blob_path(settings, project_id, d.sha256).read_bytes(),
                        media_type="application/pdf",
                        headers={"Content-Disposition": "attachment; filename=document.pdf",
                                 "X-Content-Type-Options": "nosniff"})

    @app.get("/projects/{project_id}/documents/{document_id}/pages/{page}")
    def get_page(project_id: int, document_id: int, page: int, user: User = Depends(me),
                 s: Session = Depends(db)):
        """Source viewer: the page text a reviewer checks an observation against."""
        guard(s, user, project_id, "document.read")
        d = load_doc(s, project_id, document_id)
        if not 1 <= page <= d.pages:
            raise HTTPException(404, "not found")
        raw = documents.blob_path(settings, project_id, d.sha256).read_bytes()
        text = pagetext.page_texts(raw)[page - 1]
        return {"document_id": d.id, "page": page, "sha256": d.sha256, "text": text}

    @app.get("/projects/{project_id}/jobs")
    def list_jobs(project_id: int, user: User = Depends(me), s: Session = Depends(db)):
        guard(s, user, project_id, "job.read")
        rows = s.scalars(select(Job).where(Job.project_id == project_id).order_by(Job.id))
        return [{"id": j.id, "document_id": j.document_id, "state": j.state, "attempts": j.attempts,
                 "quarantined": j.quarantined, "error": j.error,
                 "manual_review_offered": j.state == "Failed"} for j in rows]

    def flag_json(f: Flag, acked: set[int]) -> dict:
        return {"id": f.id, "rule_id": f.rule_id, "severity": f.severity, "field": f.field, "status": f.status,
                "docs": f.docs, "sources": f.sources, "message": f.message, "cited_sources": f.cited_sources,
                "state": f.state, "opened_utc": f.opened_utc, "closed_utc": f.closed_utc,
                "acknowledged": f.id in acked}

    def view(s: Session, pid: int, doc_id: int | None = None) -> list[dict]:
        facts = fx.build(s, pid)
        out = []
        for f in facts.all:
            if doc_id is not None and f.doc_id != doc_id:
                continue
            o = s.get(Observation, f.obs_id)
            d = obs_json(o)
            d.update({"slot": f.slot, "required": f.required, "review_state": f.review, "document_id": f.doc_id,
                      "effective_value": f.raw, "effective_status": f.status})
            out.append(d)
        return out

    @app.get("/projects/{project_id}/documents/{document_id}/observations")
    def list_observations(project_id: int, document_id: int, user: User = Depends(me), s: Session = Depends(db)):
        guard(s, user, project_id, "document.read")
        load_doc(s, project_id, document_id)
        return view(s, project_id, document_id)

    @app.get("/projects/{project_id}/observations")
    def project_observations(project_id: int, user: User = Depends(me), s: Session = Depends(db)):
        guard(s, user, project_id, "document.read")
        return view(s, project_id)

    def load_obs(s: Session, pid: int, oid: int) -> Observation:
        o = s.get(Observation, oid)
        if o is None or o.project_id != pid:
            raise HTTPException(404, "not found")
        return o

    def invalid(e: Exception):
        return JSONResponse({"reason": str(e)}, status_code=422)

    @app.post("/projects/{project_id}/observations/{observation_id}/decisions", status_code=201)
    def decide(project_id: int, observation_id: int, body: DecisionIn, user: User = Depends(csrf),
               s: Session = Depends(db)):
        guard(s, user, project_id, "decision.write")
        o = load_obs(s, project_id, observation_id)
        try:
            dec = review.decide(s, settings.clock(), user, s.get(Project, project_id), o, body.action, body.reason,
                                body.corrected_raw, body.source_document_id, body.source_page)
        except review.Invalid as e:
            s.rollback()
            return invalid(e)
        review.reevaluate(s, settings.clock(), project_id)
        s.commit()
        return {"id": dec.id}

    @app.post("/projects/{project_id}/documents/{document_id}/manual", status_code=201)
    def manual_value(project_id: int, document_id: int, body: ManualIn, user: User = Depends(csrf),
                     s: Session = Depends(db)):
        guard(s, user, project_id, "decision.write")
        doc = load_doc(s, project_id, document_id)
        try:
            dec = review.manual_entry(s, settings.clock(), user, s.get(Project, project_id), doc, body.field,
                                      body.value, body.page, body.reason)
        except review.Invalid as e:
            s.rollback()
            return invalid(e)
        review.reevaluate(s, settings.clock(), project_id)
        s.commit()
        return {"id": dec.id}

    @app.post("/projects/{project_id}/decisions/bulk")
    def decide_bulk(project_id: int, body: BulkDecisionIn, user: User = Depends(csrf), s: Session = Depends(db)):
        guard(s, user, project_id, "decision.write")
        ids = []
        try:
            for oid in body.observation_ids:
                ids.append(review.decide(s, settings.clock(), user, s.get(Project, project_id),
                                         load_obs(s, project_id, oid), body.action, body.reason).id)
        except review.Invalid as e:
            s.rollback()
            return invalid(e)
        review.reevaluate(s, settings.clock(), project_id)
        s.commit()
        return {"decisions": ids}

    @app.get("/projects/{project_id}/flags")
    def list_flags(project_id: int, user: User = Depends(me), s: Session = Depends(db)):
        guard(s, user, project_id, "flag.read")
        acked = review.acked_ids(s, project_id)
        return [flag_json(f, acked) for f in s.scalars(select(Flag).where(Flag.project_id == project_id)
                                                       .order_by(Flag.id))]

    def load_flag(s: Session, pid: int, fid: int) -> Flag:
        f = s.get(Flag, fid)
        if f is None or f.project_id != pid:
            raise HTTPException(404, "not found")
        return f

    @app.post("/projects/{project_id}/flags/{flag_id}/ack", status_code=201)
    def ack_flag(project_id: int, flag_id: int, body: AckIn, user: User = Depends(csrf), s: Session = Depends(db)):
        guard(s, user, project_id, "flag.ack")
        try:
            a = review.acknowledge(s, settings.clock(), user, s.get(Project, project_id),
                                   load_flag(s, project_id, flag_id), body.reason)
        except review.Invalid as e:
            s.rollback()
            return invalid(e)
        review.reevaluate(s, settings.clock(), project_id)
        s.commit()
        return {"id": a.id}

    @app.post("/projects/{project_id}/flags/{flag_id}/tasks", status_code=201)
    def create_task(project_id: int, flag_id: int, body: TaskIn, user: User = Depends(csrf),
                    s: Session = Depends(db)):
        guard(s, user, project_id, "task.write")
        try:
            t = review.assign_task(s, settings.clock(), user, s.get(Project, project_id),
                                   load_flag(s, project_id, flag_id), body.action, body.owner, body.due)
        except review.Invalid as e:
            s.rollback()
            return invalid(e)
        s.commit()
        return {"id": t.id}

    @app.patch("/projects/{project_id}/tasks/{task_id}")
    def patch_task(project_id: int, task_id: int, body: TaskPatch, user: User = Depends(csrf),
                   s: Session = Depends(db)):
        guard(s, user, project_id, "task.write")
        t = s.get(Task, task_id)
        if t is None or t.project_id != project_id or body.state not in ("Open", "Done"):
            raise HTTPException(404, "not found")
        t.state = body.state
        t.closed_utc = settings.clock().isoformat() if body.state == "Done" else None
        audit.record(s, settings.clock(), user.username, "task.update", "ok", project_id=project_id,
                     affected={"task_id": t.id, "state": t.state})
        s.commit()  # a task never changes a flag (FR-15)
        return {"id": t.id, "state": t.state}

    @app.get("/projects/{project_id}/tasks")
    def list_tasks(project_id: int, user: User = Depends(me), s: Session = Depends(db)):
        guard(s, user, project_id, "flag.read")
        return [{"id": t.id, "flag_id": t.flag_id, "action": t.action, "owner": t.owner.username, "due": t.due,
                 "state": t.state} for t in s.scalars(select(Task).where(Task.project_id == project_id)
                                                      .order_by(Task.id))]

    @app.get("/projects/{project_id}/escalations")
    def list_escalations(project_id: int, user: User = Depends(me), s: Session = Depends(db)):
        guard(s, user, project_id, "flag.read")
        return review.escalations(s, settings.clock(), project_id)

    @app.post("/projects/{project_id}/documents/{document_id}/rerun", status_code=202)
    def rerun(project_id: int, document_id: int, user: User = Depends(csrf), s: Session = Depends(db)):
        guard(s, user, project_id, "document.upload")
        doc = load_doc(s, project_id, document_id)
        try:
            j, created = documents.request_rerun(s, settings.clock(), user, doc)
        except documents.Rejected as e:
            raise HTTPException(e.status, e.reason) from None
        if created:
            review.reevaluate(s, settings.clock(), project_id)
            s.commit()
        return {"job_id": j.id, "queued": created}

    @app.get("/projects/{project_id}/readiness")
    def get_readiness(project_id: int, user: User = Depends(me), s: Session = Depends(db)):
        guard(s, user, project_id, "readiness.read")
        p = s.get(Project, project_id)
        review.reevaluate(s, settings.clock(), project_id)
        s.commit()
        facts = fx.build(s, project_id)
        acc = review.last_acceptance(s, project_id)
        acked = review.acked_ids(s, project_id)
        return {"state": p.state, "rule_pack": review.active_pack_id(s),
                "current_versions": review.current_versions(facts),
                "unreviewed": review.unreviewed_count(facts),
                "reasons": review.guard_reasons(s, p, review.current_versions(facts), review.active_pack_id(s)),
                "unconfirmed": [{"flag_id": f.id, "rule_id": f.rule_id, "field": f.field}
                                for f in review.open_flags(s, project_id)
                                if f.severity == "NeedsConfirmation" and f.id in acked]
                if acc is not None else [],
                "accepted_by": acc.actor if acc else None, "accepted_utc": acc.utc if acc else None}

    @app.post("/projects/{project_id}/readiness/accept")
    def accept_readiness(project_id: int, body: AcceptIn, user: User = Depends(csrf), s: Session = Depends(db)):
        guard(s, user, project_id, "readiness.accept")  # the whole request is one BEGIN IMMEDIATE transaction
        try:
            dec, created = review.accept_readiness(s, settings.clock(), settings, user, s.get(Project, project_id),
                                                   body.expected_versions, body.rule_pack, body.reason)
        except review.Refused as e:
            return JSONResponse({"reasons": e.reasons}, status_code=409)
        except review.Invalid as e:
            s.rollback()
            return invalid(e)
        s.commit()
        return {"id": dec.id, "state": "Accepted", "created": created}

    @app.get("/projects/{project_id}/milestones")
    def get_milestones(project_id: int, user: User = Depends(me), s: Session = Depends(db)):
        guard(s, user, project_id, "readiness.read")
        return review.milestones(s, project_id)

    @app.post("/projects/{project_id}/milestones", status_code=201)
    def post_milestone(project_id: int, body: MilestoneIn, user: User = Depends(csrf), s: Session = Depends(db)):
        guard(s, user, project_id, "milestone.write")
        try:
            m = review.record_milestone(s, settings.clock(), user, s.get(Project, project_id), body.kind, body.value,
                                        body.date, body.source_document_id)
        except review.Invalid as e:
            s.rollback()
            return invalid(e)
        s.commit()
        return {"id": m.id}

    @app.get("/queue")
    def get_queue(status: str | None = None, owner: str | None = None, flag_type: str | None = None,
                  due_before: str | None = None, processing: str | None = None, q: str | None = None,
                  user: User = Depends(me), s: Session = Depends(db)):
        return review.queue(s, user, status=status, owner=owner, flag_type=flag_type, due_before=due_before,
                            processing=processing, q=q)

    # ------------------------------------------------------------ reports (FR-18, FR-19)
    def snapshot_json(s: Session, snap: ReportSnapshot) -> dict:
        p = s.get(Project, snap.project_id)
        last = review.last_acceptance(s, snap.project_id)
        current = p.state == "Accepted" and last is not None and last.id == snap.decision_id
        return {"id": snap.id, "decision_id": snap.decision_id, "sha256": snap.sha256, "size": snap.size,
                "created_utc": snap.created_utc, "complete": snap.complete,
                "status": "Current" if current else "Superseded"}

    @app.get("/projects/{project_id}/reports")
    def list_reports(project_id: int, user: User = Depends(me), s: Session = Depends(db)):
        guard(s, user, project_id, "readiness.read")
        review.reevaluate(s, settings.clock(), project_id)
        s.commit()
        return [snapshot_json(s, r) for r in s.scalars(select(ReportSnapshot)
                                                       .where(ReportSnapshot.project_id == project_id)
                                                       .order_by(ReportSnapshot.id))]

    @app.get("/projects/{project_id}/reports/{report_id}/file")
    def report_file(project_id: int, report_id: int, user: User = Depends(me), s: Session = Depends(db)):
        guard(s, user, project_id, "readiness.read")
        snap = s.get(ReportSnapshot, report_id)
        if snap is None or snap.project_id != project_id or not snap.complete:
            raise HTTPException(404, "not found")
        raw = (reports.snapshot_dir(settings, project_id) / f"{snap.id}.pdf").read_bytes()
        return Response(raw, media_type="application/pdf",
                        headers={"X-Content-Type-Options": "nosniff",
                                 "Content-Disposition": "attachment; filename=report.pdf"})

    # ------------------------------------------------------------ explanation drafts (FR-25)
    def draft_json(d: ExplanationDraft) -> dict:
        return {"id": d.id, "flag_id": d.flag_id, "label": explain.label(d), "text": d.text, "state": d.state,
                "author": d.author, "approved_by": d.approved_by}

    def load_draft(s: Session, pid: int, did: int) -> ExplanationDraft:
        d = s.get(ExplanationDraft, did)
        if d is None or d.project_id != pid:
            raise HTTPException(404, "not found")
        return d

    @app.post("/projects/{project_id}/flags/{flag_id}/explanation", status_code=201)
    def make_explanation(project_id: int, flag_id: int, user: User = Depends(csrf), s: Session = Depends(db)):
        guard(s, user, project_id, "flag.ack")
        explainer = settings.explainer_factory() if settings.explainer_factory else None
        d = explain.draft(s, settings.clock(), user, s.get(Project, project_id), load_flag(s, project_id, flag_id),
                          explainer, settings.ai_batch_cap_usd)
        s.commit()
        return draft_json(d)

    @app.patch("/projects/{project_id}/explanations/{draft_id}")
    def edit_explanation(project_id: int, draft_id: int, body: TextIn, user: User = Depends(csrf),
                         s: Session = Depends(db)):
        guard(s, user, project_id, "flag.ack")
        d = load_draft(s, project_id, draft_id)
        if d.state != "Draft" or not body.text.strip():
            return invalid(ValueError("only a non-empty draft can be edited"))
        d.text, d.edited = body.text.strip()[:1200], True
        s.commit()
        return draft_json(d)

    @app.post("/projects/{project_id}/explanations/{draft_id}/approve")
    def approve_explanation(project_id: int, draft_id: int, user: User = Depends(csrf), s: Session = Depends(db)):
        guard(s, user, project_id, "flag.ack")
        d = load_draft(s, project_id, draft_id)
        d.state, d.approved_by = "Approved", user.username
        audit.record(s, settings.clock(), user.username, "explanation.approve", "ok", project_id=project_id,
                     affected={"draft_id": d.id})
        s.commit()
        return draft_json(d)

    # ------------------------------------------------------------ deletion (NFR-13)
    @app.delete("/projects/{project_id}")
    def delete_project(project_id: int, user: User = Depends(csrf), s: Session = Depends(db)):
        if user.role != "admin":
            audit.record(s, settings.clock(), user.username, "project.delete", "denied",
                         project_id=project_id if s.get(Project, project_id) else None)
            s.commit()
            raise Denied("project.delete")
        if s.get(Project, project_id) is None:
            raise HTTPException(404, "not found")
        deletion.delete_project(s, settings, user, project_id)
        return {"deleted": project_id}

    # ------------------------------------------------------------ rule-pack change control (FR-23)
    def require_role(user: User, role: str, action: str, s: Session):
        if user.role != role:
            audit.record(s, settings.clock(), user.username, action, "denied")
            s.commit()
            raise Denied(action)

    @app.post("/rulepacks", status_code=201)
    def propose_pack(body: ProposalIn, user: User = Depends(csrf), s: Session = Depends(db)):
        require_role(user, "maintainer", "rulepack.propose", s)
        try:
            rulepacks.propose(s, settings.clock(), user, body.version, body.change_reason,
                              [r.model_dump() for r in body.rules])
        except rulepacks.Invalid as e:
            s.rollback()
            return invalid(e)
        s.commit()
        return {"id": body.version, "status": "Proposed"}

    @app.get("/rulepacks")
    def list_packs(user: User = Depends(me), s: Session = Depends(db)):
        if user.role not in ("maintainer", "admin"):
            raise Denied("rulepack.read")
        return [{"id": r.id, "status": r.status, "proposed_by": r.proposed_by, "approved_by": r.approved_by,
                 "change_reason": r.change_reason, "rules": r.rules}
                for r in s.scalars(select(RulePackVersion).order_by(RulePackVersion.created_utc, RulePackVersion.id))]

    @app.get("/rulepacks/audit")
    def pack_audit(user: User = Depends(me), s: Session = Depends(db)):
        if user.role not in ("maintainer", "admin"):
            raise Denied("rulepack.read")
        from ..db import AuditEvent

        rows = s.scalars(select(AuditEvent).where(AuditEvent.action.like("rulepack.%")).order_by(AuditEvent.id))
        return [{"id": e.id, "utc": e.utc, "actor": e.actor, "action": e.action, "outcome": e.outcome,
                 "affected": e.affected} for e in rows]

    @app.post("/rulepacks/{pack_id}/activate")
    def activate_pack(pack_id: str, user: User = Depends(csrf), s: Session = Depends(db)):
        require_role(user, "admin", "rulepack.activate", s)
        try:
            stale = rulepacks.activate(s, settings.clock(), user, pack_id)
        except rulepacks.Invalid as e:
            s.rollback()
            return invalid(e)
        s.commit()
        return {"id": pack_id, "status": "Active", "stale_projects": stale}

    @app.get("/projects/{project_id}/audit")
    def project_audit(project_id: int, user: User = Depends(me), s: Session = Depends(db)):
        guard(s, user, project_id, "audit.read")
        from ..db import AuditEvent

        rows = s.scalars(select(AuditEvent).where(AuditEvent.project_id == project_id).order_by(AuditEvent.id))
        return [{"id": e.id, "utc": e.utc, "actor": e.actor, "action": e.action, "outcome": e.outcome,
                 "affected": e.affected, "versions": e.versions, "reason": e.reason} for e in rows]

    from .ui import mount

    mount(app, factory, settings, signer, COOKIE)
    return app
