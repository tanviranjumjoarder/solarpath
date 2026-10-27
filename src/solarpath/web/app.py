"""HTTP layer. Every route that touches project content calls `authorize` first (FR-02)."""
from __future__ import annotations

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import Settings
from ..db import SLOTS, DocumentVersion, Job, Observation, Project, User, make_session_factory
from ..domain import audit, documents, pagetext, projects, users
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
            "state": d.state, "is_current": d.version == latest[d.slot]}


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
    factory = make_session_factory(settings.db_path)
    signer = SessionSigner(settings.secret_key)
    app = FastAPI(title="SolarPath", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.session_factory = factory
    app.state.settings = settings
    app.state.worker = Worker(factory, settings)
    if settings.run_worker:
        app.state.worker.start()
    else:
        app.state.worker.recover_expired()

    def db():
        with factory() as s:
            yield s

    def me(request: Request, s: Session = Depends(db)) -> User:
        data = signer.read(request.cookies.get(COOKIE))
        user = s.get(User, data["uid"]) if data else None
        if user is None:
            raise HTTPException(401, "login required")
        request.state.csrf = data["csrf"]
        return user

    def csrf(request: Request, user: User = Depends(me), s: Session = Depends(db)) -> User:
        if request.headers.get("X-CSRF-Token") != request.state.csrf:
            audit.record(s, settings.clock(), user.username, "csrf.check", "denied", reason=request.url.path[:100])
            s.commit()
            raise HTTPException(403, "forbidden")
        return user

    @app.exception_handler(Denied)
    async def _denied(request: Request, exc: Denied):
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
        r.set_cookie(COOKIE, token, httponly=True, samesite="strict", secure=False, path="/")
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

    @app.get("/projects/{project_id}/documents/{document_id}/observations")
    def list_observations(project_id: int, document_id: int, user: User = Depends(me), s: Session = Depends(db)):
        guard(s, user, project_id, "document.read")
        load_doc(s, project_id, document_id)
        rows = s.scalars(select(Observation).where(Observation.document_id == document_id)
                         .order_by(Observation.id))
        return [obs_json(o) for o in rows]

    @app.get("/projects/{project_id}/audit")
    def project_audit(project_id: int, user: User = Depends(me), s: Session = Depends(db)):
        guard(s, user, project_id, "audit.read")
        from ..db import AuditEvent

        rows = s.scalars(select(AuditEvent).where(AuditEvent.project_id == project_id).order_by(AuditEvent.id))
        return [{"id": e.id, "utc": e.utc, "actor": e.actor, "action": e.action, "outcome": e.outcome,
                 "affected": e.affected, "versions": e.versions, "reason": e.reason} for e in rows]

    return app
