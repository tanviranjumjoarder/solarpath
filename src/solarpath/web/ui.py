"""Browser screens (server-rendered, no JavaScript framework, no CDN).

Every screen calls the same domain services and the same `authorize` check as the JSON API, so the
UI cannot do anything the API forbids. Forms carry the session's CSRF token; responses use
post-redirect-get so a refresh never repeats an action.
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlencode

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import (
    SLOTS,
    AuditEvent,
    DocumentVersion,
    ExplanationDraft,
    Flag,
    Job,
    Membership,
    Observation,
    Project,
    ReportSnapshot,
    RulePackVersion,
    Task,
    User,
)
from ..domain import (
    audit,
    deletion,
    documents,
    explain,
    lexicon,
    pagetext,
    projects,
    review,
    rulepacks,
    rules,
    states,
    users,
)
from ..domain import facts as fx
from ..domain.access import Denied, authorize

HERE = Path(__file__).resolve().parent
SLOT_TITLES = {"APP": "Application summary", "EQS": "Equipment summary", "SLD": "System information sheet",
               "PMT": "Permit and inspection record", "HND": "Handoff notes", "CLR": "Clarification correspondence"}
LABELS = {"installer_project_id": "Installer project ID", "property_alias": "Property alias",
          "service_address": "Service address", "jurisdiction": "Permitting jurisdiction (stated explicitly)",
          "utility": "Electric utility", "program": "Program", "system_type": "System type",
          "checkpoint": "Checkpoint"}
DEFAULTS = {"utility": "Florida Power & Light (FPL)", "program": "Net metering – new installation",
            "system_type": "Rooftop photovoltaic (PV)", "checkpoint": "CP-FINAL"}


def plain(reason: str) -> str:
    """The guard's machine-readable reason, said in plain words for the screen (the API keeps the codes)."""
    code, _, rest = reason.partition(": ")
    if code == "unreviewed_observations":
        return f"{rest} required value(s) still need a reviewer decision."
    if code == "open_flag":
        rule, field, sev = (rest.replace("(", "").replace(")", "").split(" ") + ["", "", ""])[:3]
        return f"Open {sev} flag {rule} on {field}: it closes only when the evidence satisfies the rule."
    if code == "unacknowledged_confirmation":
        rule, _, field = rest.partition(" ")
        return f"Flag {rule} on {field} needs a reviewer acknowledgement with a reason."
    if code == "stale_versions":
        return f"Documents changed since this page was loaded ({rest}). Reload the page and check again."
    if code == "context_incomplete":
        return f"The project context is incomplete: {rest}."
    if code == "rule_pack":
        return f"The active rule pack changed ({rest}). Reload the page."
    if code == "processing":
        return "Extraction is still running."
    return reason


class _Redirect(Exception):
    def __init__(self, url: str):
        self.url = url


def mount(app: FastAPI, factory, settings, signer, cookie: str) -> None:
    templates = Jinja2Templates(directory=str(HERE / "templates"))
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")

    # ------------------------------------------------------------ helpers
    def current(request: Request) -> tuple[User | None, str | None]:
        data = signer.read(request.cookies.get(cookie))
        if not data:
            return None, None
        with factory() as s0:
            user = s0.get(User, data["uid"])
        return user, data["csrf"]

    def page(request: Request, name: str, user, csrf, status=200, **ctx) -> HTMLResponse:
        ctx.update(user=user, csrf=csrf, msg=request.query_params.get("msg"), err=request.query_params.get("err"))
        return templates.TemplateResponse(request, name, ctx, status_code=status)

    def go(url: str, **params) -> RedirectResponse:
        q = {k: v for k, v in params.items() if v}
        return RedirectResponse(url + (("?" + urlencode(q)) if q else ""), status_code=303)

    def need_user(request: Request):
        user, csrf = current(request)
        if user is None:
            raise _Redirect("/ui/login")
        return user, csrf

    def check_csrf(user: User, csrf: str, token: str) -> None:
        if token != csrf:
            with factory() as s0:
                audit.record(s0, settings.clock(), user.username, "csrf.check", "denied", reason="ui form")
                s0.commit()
            raise Denied("csrf")

    def allow(s: Session, user: User, pid: int, action: str) -> None:
        try:
            authorize(s, user, pid, action)
        except Denied:
            s.rollback()
            audit.record(s, settings.clock(), user.username, action, "denied",
                         project_id=pid if s.get(Project, pid) else None)
            s.commit()
            raise

    @app.exception_handler(_Redirect)
    async def _redir(request: Request, exc: _Redirect):
        return RedirectResponse(exc.url, status_code=303)

    # ------------------------------------------------------------ sign in / out
    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/ui", status_code=303)

    @app.get("/ui/login", response_class=HTMLResponse)
    def login_page(request: Request):
        return page(request, "login.html", None, None)

    @app.post("/ui/login")
    def login_form(username: str = Form(), password: str = Form()):
        with factory() as s:
            user = users.authenticate(s, username, password)
            now = settings.clock()
            if user is None:
                audit.record(s, now, username[:64], "login", "denied")
                s.commit()
                return go("/ui/login", err="Wrong username or password.")
            token, _ = signer.issue(user.id)
            audit.record(s, now, user.username, "login", "ok")
            s.commit()
        r = go("/ui")
        r.set_cookie(cookie, token, httponly=True, samesite="strict", secure=False, path="/",
                     max_age=signer.max_age)
        return r

    @app.post("/ui/logout")
    def logout(request: Request, csrf_token: str = Form("")):
        user, csrf = need_user(request)
        check_csrf(user, csrf, csrf_token)
        r = go("/ui/login", msg="Signed out.")
        r.delete_cookie(cookie, path="/")
        return r

    # ------------------------------------------------------------ queue
    @app.get("/ui", response_class=HTMLResponse)
    def queue_page(request: Request, status: str = "", owner: str = "", flag_type: str = "", due_before: str = "",
                   processing: str = "", q: str = ""):
        user, csrf = need_user(request)
        if user.role == "admin":
            return go("/ui/admin/settings")
        if user.role == "maintainer":
            return go("/ui/admin/rulepacks")
        with factory() as s:
            for pid in s.scalars(select(Membership.project_id).where(Membership.user_id == user.id)):
                review.reevaluate(s, settings.clock(), pid)
            s.commit()
            rows = review.queue(s, user, status=status or None, owner=owner or None, flag_type=flag_type or None,
                                due_before=due_before or None, processing=processing or None, q=q or None)
        f = {"status": status, "owner": owner, "flag_type": flag_type, "due_before": due_before,
             "processing": processing, "q": q}
        return page(request, "queue.html", user, csrf, rows=rows, f=f, states=sorted(states.PROJECT_STATES),
                    rule_ids=[r["id"] for r in rules.RULEPACK["rules"]])

    # ------------------------------------------------------------ new project
    @app.get("/ui/projects/new", response_class=HTMLResponse)
    def new_project_page(request: Request):
        user, csrf = need_user(request)
        if user.role != "coordinator":
            raise Denied("project.create")
        fields = [(k, v, DEFAULTS.get(k, "")) for k, v in LABELS.items()]
        return page(request, "new_project.html", user, csrf, fields=fields)

    def _storage(v: str):
        return {"yes": True, "no": False}.get(v)

    @app.post("/ui/projects")
    async def create_project_form(request: Request):
        user, csrf = need_user(request)
        form = await request.form()
        check_csrf(user, csrf, form.get("csrf_token", ""))
        if user.role != "coordinator":
            raise Denied("project.create")
        data = {k: (form.get(k) or "").strip() for k in LABELS}
        data["storage"] = _storage(form.get("storage", ""))
        members = [m.strip() for m in (form.get("members") or "").split(",") if m.strip()]
        with factory() as s:
            try:
                p = projects.create_project(s, settings.clock(), user, data, members)
            except projects.UnknownMember as e:
                s.rollback()
                fields = [(k, v, data.get(k, "")) for k, v in LABELS.items()]
                response = templates.TemplateResponse(request, "new_project.html", {
                    "user": user, "csrf": csrf, "fields": fields, "msg": None,
                    "err": f"Unknown user: {e}. Your entries have been kept.",
                    "members_value": form.get("members", ""), "storage_value": form.get("storage", ""),
                }, status_code=422)
                return response
            review.reevaluate(s, settings.clock(), p.id)
            s.commit()
            return go(f"/ui/projects/{p.id}", msg="Project created. Upload the evidence documents next.")

    # ------------------------------------------------------------ project page
    @app.get("/ui/projects/{pid}", response_class=HTMLResponse)
    def project_page(request: Request, pid: int):
        user, csrf = need_user(request)
        with factory() as s:
            allow(s, user, pid, "project.read")
            review.reevaluate(s, settings.clock(), pid)
            s.commit()
            p = s.get(Project, pid)
            facts = fx.build(s, pid)
            latest = {slot: documents.max_version(s, pid, slot) for slot in SLOTS}
            jobs = {}
            for j in s.scalars(select(Job).where(Job.project_id == pid).order_by(Job.id)):
                jobs[j.document_id] = j
            docs = []
            for d in s.scalars(select(DocumentVersion).where(DocumentVersion.project_id == pid)
                               .order_by(DocumentVersion.slot, DocumentVersion.version)):
                docs.append({"id": d.id, "slot": d.slot, "version": d.version, "filename": d.filename,
                             "pages": d.pages, "received_utc": d.received_utc, "state": d.state, "sha256": d.sha256,
                             "is_current": d.version == latest[d.slot], "job": jobs.get(d.id),
                             "fields": [f for f in lexicon.SLOT_FIELDS.get(d.slot, [])
                                        if f not in ("checklist", "notes")]})
            acked = review.acked_ids(s, pid)
            tasks = [{"id": t.id, "flag_id": t.flag_id, "action": t.action, "owner": t.owner.username, "due": t.due,
                      "state": t.state} for t in s.scalars(select(Task).where(Task.project_id == pid)
                                                           .order_by(Task.id))]
            drafts = list(s.scalars(select(ExplanationDraft).where(ExplanationDraft.project_id == pid)))
            flags = []
            for f in s.scalars(select(Flag).where(Flag.project_id == pid).order_by(Flag.state.desc(), Flag.id)):
                flags.append({"id": f.id, "rule_id": f.rule_id, "severity": f.severity, "field": f.field,
                              "status": f.status, "docs": f.docs, "sources": f.sources, "message": f.message,
                              "cited_sources": f.cited_sources, "state": f.state, "acknowledged": f.id in acked,
                              "tasks": [t for t in tasks if t["flag_id"] == f.id],
                              "drafts": [{"id": d.id, "kind": d.kind, "label": explain.label(d), "text": d.text,
                                          "state": d.state} for d in drafts if d.flag_id == f.id]})
            obs = []
            for fct in facts.all:
                o = s.get(Observation, fct.obs_id)
                obs.append({"id": o.id, "field": o.field, "raw_text": o.raw_text, "normalized": fct.norm,
                            "unit_status": fct.unit_status, "page": o.page, "document_id": o.document_id,
                            "extractor": o.extractor, "extractor_version": o.extractor_version,
                            "review_state": fct.review, "effective_value": fct.raw, "effective_status": fct.status,
                            "required": fct.required, "slot": fct.slot})
            by_slot = [(slot, [o for o in obs if o["slot"] == slot]) for slot in fx.SLOT_ORDER
                       if any(o["slot"] == slot for o in obs)]
            m = authorize(s, user, pid, "project.read")
            members = sorted(mm.user.username for mm in p.members)
            acc = review.last_acceptance(s, pid)
            snaps = []
            for r in s.scalars(select(ReportSnapshot).where(ReportSnapshot.project_id == pid)
                               .order_by(ReportSnapshot.id.desc())):
                cur = p.state == "Accepted" and acc is not None and acc.id == r.decision_id
                snaps.append({"id": r.id, "sha256": r.sha256, "created_utc": r.created_utc,
                              "status": "Current" if cur else "Superseded"})
            versions = review.current_versions(facts)
            ctx = dict(
                p=p, state=p.state, rule_pack=review.active_pack_id(s), docs=docs, flags=flags,
                open_flags=[f for f in flags if f["state"] == "Open"], obs_by_slot=by_slot,
                unreviewed=review.unreviewed_count(facts),
                required_total=sum(f.required for f in facts.all),
                slot_titles=SLOT_TITLES, max_bytes=settings.max_bytes, max_pages=settings.max_pages,
                reasons=[plain(r) for r in review.guard_reasons(s, p, versions, review.active_pack_id(s))],
                versions=versions, escalations=review.escalations(s, settings.clock(), pid), tasks=tasks,
                milestones=review.milestones(s, pid), reports=snaps, members=members,
                is_coord=m.role == "coordinator", is_rev=m.role == "reviewer",
                processing=any(d["is_current"] and d["job"] and
                               d["job"].state in ("Queued", "Processing", "Recoverable") for d in docs),
                accepted_by=acc.actor if acc else None, accepted_utc=acc.utc if acc else None,
                slots=[(sl, SLOT_TITLES[sl]) for sl in SLOTS],
                context_fields=[(k, v, getattr(p, k)) for k, v in LABELS.items()])
        return page(request, "project.html", user, csrf, **ctx)

    # ------------------------------------------------------------ source viewer
    @app.get("/ui/projects/{pid}/documents/{did}", response_class=HTMLResponse)
    def viewer(request: Request, pid: int, did: int, page_no: int = 1, obs: int | None = None):
        user, csrf = need_user(request)
        try:
            page_no = int(request.query_params.get("page", page_no))
        except ValueError:
            return page(request, "error.html", user, csrf, 400, title="Invalid page",
                        detail="Enter a whole page number starting at 1.")
        with factory() as s:
            allow(s, user, pid, "document.read")
            d = s.get(DocumentVersion, did)
            if d is None or d.project_id != pid or not 1 <= page_no <= d.pages:
                return page(request, "error.html", user, csrf, 404, title="Not found", detail="No such page.")
            text = pagetext.page_texts(documents.blob_path(settings, pid, d.sha256).read_bytes())[page_no - 1]
            o = s.get(Observation, obs) if obs else None
            if o is not None and (o.document_id != did or o.page != page_no):
                o = None
            a, b = (o.char_start, o.char_end) if o is not None and o.char_start is not None and o.page == page_no \
                else (None, None)
            parts = (text[:a], text[a:b], text[b:]) if a is not None else (text, "", "")
            return page(request, "viewer.html", user, csrf, pid=pid, doc=d, page=page_no, obs=o,
                        before=parts[0], marked=parts[1], after=parts[2])

    # ------------------------------------------------------------ write actions
    async def _form(request: Request, pid: int, action: str):
        user, csrf = need_user(request)
        form = await request.form()
        check_csrf(user, csrf, form.get("csrf_token", ""))
        return user, form

    def back(pid: int, **kw):
        return go(f"/ui/projects/{pid}", **kw)

    @app.post("/ui/projects/{pid}/upload")
    async def upload_form(request: Request, pid: int, file: UploadFile = File(), slot: str = Form(),
                          revision: str = Form(""), csrf_token: str = Form("")):
        user, csrf = need_user(request)
        check_csrf(user, csrf, csrf_token)
        data = await file.read(settings.max_bytes + 2)
        with factory() as s:
            allow(s, user, pid, "document.upload")
            sup = documents.current_version(s, pid, slot) if revision else None
            try:
                res = documents.upload(s, settings, user, pid, slot, file.filename or "upload.pdf", data,
                                       sup.id if sup else None)
            except documents.Rejected as e:
                s.commit()
                hint = " Tick “This replaces the current version” to upload a revision." if e.status == 409 else ""
                return back(pid, err=f"Upload refused: {e.reason}{hint}")
            review.reevaluate(s, settings.clock(), pid)
            s.commit()
            note = "That file was already uploaded; nothing new was stored." if res.duplicate else \
                f"{slot} v{res.doc.version} stored. Extraction has started."
            return back(pid, msg=note)

    @app.post("/ui/projects/{pid}/documents/{did}/rerun")
    async def rerun_form(request: Request, pid: int, did: int):
        user, _ = await _form(request, pid, "document.upload")
        with factory() as s:
            allow(s, user, pid, "document.upload")
            d = s.get(DocumentVersion, did)
            if d is None or d.project_id != pid:
                return back(pid, err="No such document.")
            try:
                _, created = documents.request_rerun(s, settings.clock(), user, d)
            except documents.Rejected as e:
                return back(pid, err=e.reason)
            if not created:
                return back(pid, msg="Extraction is already queued or running for this document.")
            review.reevaluate(s, settings.clock(), pid)
            s.commit()
        return back(pid, msg="Extraction queued again. Earlier decisions are kept.")

    @app.post("/ui/projects/{pid}/context")
    async def context_form(request: Request, pid: int):
        user, form = await _form(request, pid, "project.update")
        with factory() as s:
            allow(s, user, pid, "project.update")
            changes = {k: (form.get(k) or "").strip() for k in LABELS if k in form}
            if "storage" in form:
                changes["storage"] = _storage(form.get("storage", ""))
            projects.update_context(s, settings.clock(), user, s.get(Project, pid), changes)
            review.reevaluate(s, settings.clock(), pid)
            s.commit()
        return back(pid, msg="Context saved and checks re-run.")

    def _decide(s, user, pid, oid, action, reason, corrected=None, src=None, page_=None):
        o = s.get(Observation, oid)
        if o is None or o.project_id != pid:
            raise review.Invalid("no such value")
        return review.decide(s, settings.clock(), user, s.get(Project, pid), o, action, reason, corrected, src, page_)

    @app.post("/ui/projects/{pid}/observations/{oid}/decide")
    async def decide_form(request: Request, pid: int, oid: int):
        user, form = await _form(request, pid, "decision.write")
        with factory() as s:
            allow(s, user, pid, "decision.write")
            try:
                src = int(form.get("source_document_id") or 0) or None
                pg = int(form.get("source_page") or 0) or None
                _decide(s, user, pid, oid, form.get("action", ""), form.get("reason", ""),
                        form.get("corrected_raw") or None, src, pg)
            except (review.Invalid, ValueError) as e:
                s.rollback()
                return back(pid, err=f"Decision not recorded: {e}")
            review.reevaluate(s, settings.clock(), pid)
            s.commit()
        return back(pid, msg="Decision recorded and checks re-run.")

    @app.post("/ui/projects/{pid}/documents/{did}/manual")
    async def manual_form(request: Request, pid: int, did: int):
        user, form = await _form(request, pid, "decision.write")
        with factory() as s:
            allow(s, user, pid, "decision.write")
            d = s.get(DocumentVersion, did)
            if d is None or d.project_id != pid:
                return back(pid, err="No such document.")
            try:
                review.manual_entry(s, settings.clock(), user, s.get(Project, pid), d, form.get("field", ""),
                                    form.get("value", ""), int(form.get("page") or 0), form.get("reason", ""))
            except (review.Invalid, ValueError) as e:
                s.rollback()
                return back(pid, err=f"Not recorded: {e}")
            review.reevaluate(s, settings.clock(), pid)
            s.commit()
        return back(pid, msg="Value entered by hand, with its page, and checks re-run.")

    @app.post("/ui/projects/{pid}/accept-values")
    async def accept_values_form(request: Request, pid: int):
        user, form = await _form(request, pid, "decision.write")
        with factory() as s:
            allow(s, user, pid, "decision.write")
            try:
                ids = list(dict.fromkeys(int(x) for x in form.getlist("ids")))
            except ValueError:
                return back(pid, err="Select valid values from the current page.")
            if not ids:
                return back(pid, err="Select at least one value.")
            try:
                for oid in ids:
                    _decide(s, user, pid, oid, "accept", form.get("reason", ""))
            except review.Invalid as e:
                s.rollback()
                return back(pid, err=f"Not recorded: {e}")
            review.reevaluate(s, settings.clock(), pid)
            s.commit()
        return back(pid, msg=f"{len(ids)} value(s) accepted.")

    def _flag(s, pid, fid):
        f = s.get(Flag, fid)
        if f is None or f.project_id != pid:
            raise review.Invalid("no such flag")
        return f

    @app.post("/ui/projects/{pid}/flags/{fid}/ack")
    async def ack_form(request: Request, pid: int, fid: int):
        user, form = await _form(request, pid, "flag.ack")
        with factory() as s:
            allow(s, user, pid, "flag.ack")
            try:
                review.acknowledge(s, settings.clock(), user, s.get(Project, pid), _flag(s, pid, fid),
                                   form.get("reason", ""))
            except review.Invalid as e:
                s.rollback()
                return back(pid, err=str(e))
            review.reevaluate(s, settings.clock(), pid)
            s.commit()
        return back(pid, msg="Acknowledged. It will be listed as unconfirmed in the report.")

    @app.post("/ui/projects/{pid}/flags/{fid}/task")
    async def task_form(request: Request, pid: int, fid: int):
        user, form = await _form(request, pid, "task.write")
        with factory() as s:
            allow(s, user, pid, "task.write")
            try:
                review.assign_task(s, settings.clock(), user, s.get(Project, pid), _flag(s, pid, fid),
                                   form.get("action", ""), form.get("owner", ""), form.get("due", ""))
            except review.Invalid as e:
                s.rollback()
                return back(pid, err=str(e))
            s.commit()
        return back(pid, msg="Next action assigned.")

    @app.post("/ui/projects/{pid}/tasks/{tid}/done")
    async def task_done_form(request: Request, pid: int, tid: int):
        user, _ = await _form(request, pid, "task.write")
        with factory() as s:
            allow(s, user, pid, "task.write")
            t = s.get(Task, tid)
            if t is None or t.project_id != pid:
                return back(pid, err="No such task.")
            t.state, t.closed_utc = "Done", settings.clock().isoformat()
            audit.record(s, settings.clock(), user.username, "task.update", "ok", project_id=pid,
                         affected={"task_id": tid, "state": "Done"})
            s.commit()
        return back(pid, msg="Task closed. Flags close only when the evidence satisfies the rule.")

    @app.post("/ui/projects/{pid}/flags/{fid}/explain")
    async def explain_form(request: Request, pid: int, fid: int):
        user, _ = await _form(request, pid, "flag.ack")
        with factory() as s:
            allow(s, user, pid, "flag.ack")
            explainer = settings.explainer_factory() if settings.explainer_factory else None
            try:
                explain.draft(s, settings.clock(), user, s.get(Project, pid), _flag(s, pid, fid), explainer,
                              settings.ai_batch_cap_usd)
            except review.Invalid as e:
                return back(pid, err=str(e))
            s.commit()
        return back(pid, msg="Draft created. It enters the report only after you approve it.")

    @app.post("/ui/projects/{pid}/explanations/{did}/{op}")
    async def explanation_form(request: Request, pid: int, did: int, op: str):
        user, form = await _form(request, pid, "flag.ack")
        with factory() as s:
            allow(s, user, pid, "flag.ack")
            d = s.get(ExplanationDraft, did)
            if d is None or d.project_id != pid or d.state != "Draft" or op not in ("edit", "approve"):
                return back(pid, err="No such draft.")
            if op == "edit":
                text = (form.get("text") or "").strip()
                if not text:
                    return back(pid, err="The text cannot be empty.")
                d.text, d.edited = text[:1200], True
            else:
                d.state, d.approved_by = "Approved", user.username
                audit.record(s, settings.clock(), user.username, "explanation.approve", "ok", project_id=pid,
                             affected={"draft_id": did})
            s.commit()
        return back(pid, msg="Saved." if op == "edit" else "Approved for the report.")

    @app.post("/ui/projects/{pid}/accept")
    async def accept_form(request: Request, pid: int):
        user, form = await _form(request, pid, "readiness.accept")
        with factory() as s:
            allow(s, user, pid, "readiness.accept")
            try:
                expected = {k[2:]: int(v) for k, v in form.items() if k.startswith("v_")}
            except ValueError:
                return back(pid, err="Invalid document versions. Reload the project and try again.")
            try:
                review.accept_readiness(s, settings.clock(), settings, user, s.get(Project, pid), expected,
                                        form.get("rule_pack", ""), form.get("reason", ""))
            except review.Refused as e:
                return back(pid, err="Refused: " + " ".join(plain(r) for r in e.reasons))
            except review.Invalid as e:
                s.rollback()
                return back(pid, err=str(e))
            s.commit()
        return back(pid, msg="Internal readiness accepted and the report exported.")

    @app.post("/ui/projects/{pid}/milestones")
    async def milestone_form(request: Request, pid: int):
        user, form = await _form(request, pid, "milestone.write")
        with factory() as s:
            allow(s, user, pid, "milestone.write")
            try:
                review.record_milestone(s, settings.clock(), user, s.get(Project, pid), form.get("kind", ""),
                                        form.get("value", ""), form.get("date"),
                                        int(form.get("source_document_id") or 0) or None)
            except (review.Invalid, ValueError) as e:
                s.rollback()
                return back(pid, err=str(e))
            s.commit()
        return back(pid, msg="Milestone recorded with its source.")

    @app.get("/ui/projects/{pid}/audit", response_class=HTMLResponse)
    def audit_page(request: Request, pid: int):
        user, csrf = need_user(request)
        with factory() as s:
            allow(s, user, pid, "audit.read")
            events = list(s.scalars(select(AuditEvent).where(AuditEvent.project_id == pid).order_by(AuditEvent.id)))
            return page(request, "audit.html", user, csrf, pid=pid, events=events)

    # ------------------------------------------------------------ administration
    @app.get("/ui/admin/rulepacks", response_class=HTMLResponse)
    def packs_page(request: Request):
        user, csrf = need_user(request)
        if user.role not in ("maintainer", "admin"):
            raise Denied("rulepack.read")
        with factory() as s:
            packs = list(s.scalars(select(RulePackVersion).order_by(RulePackVersion.created_utc, RulePackVersion.id)))
            return page(request, "rulepacks.html", user, csrf, packs=packs)

    @app.post("/ui/admin/rulepacks")
    async def propose_form(request: Request):
        user, form = await _form(request, 0, "rulepack.propose")
        if user.role != "maintainer":
            raise Denied("rulepack.propose")
        rule_list = []
        for line in (form.get("rules") or "").splitlines():
            if line.strip():
                bits = [b.strip() for b in line.split("|")] + ["", "", "", ""]
                rule_list.append({"id": bits[0], "source": bits[1], "applicability": bits[2], "reason": bits[3]})
        with factory() as s:
            try:
                rulepacks.propose(s, settings.clock(), user, (form.get("version") or "").strip(),
                                  form.get("change_reason", ""), rule_list)
            except rulepacks.Invalid as e:
                s.rollback()
                return go("/ui/admin/rulepacks", err=str(e))
            s.commit()
        return go("/ui/admin/rulepacks", msg="Proposed. An administrator must activate it.")

    @app.post("/ui/admin/rulepacks/{pack_id}/activate")
    async def activate_form(request: Request, pack_id: str):
        user, _ = await _form(request, 0, "rulepack.activate")
        if user.role != "admin":
            raise Denied("rulepack.activate")
        with factory() as s:
            try:
                stale = rulepacks.activate(s, settings.clock(), user, pack_id)
            except rulepacks.Invalid as e:
                s.rollback()
                return go("/ui/admin/rulepacks", err=str(e))
            s.commit()
        return go("/ui/admin/rulepacks", msg=f"{pack_id} is active. {stale} accepted project(s) are now Stale.")

    @app.get("/ui/admin/settings", response_class=HTMLResponse)
    def settings_page(request: Request):
        user, csrf = need_user(request)
        if user.role != "admin":
            raise Denied("settings.read")
        with factory() as s:
            plist = [{"id": p.id, "state": p.state} for p in s.scalars(select(Project).order_by(Project.id))]
        return page(request, "settings.html", user, csrf, projects=plist, ai_on=settings.ai_enabled,
                    ai_model=settings.ai_model, cap=settings.ai_batch_cap_usd)

    @app.post("/ui/admin/projects/{pid}/delete")
    async def delete_form(request: Request, pid: int):
        user, form = await _form(request, pid, "project.delete")
        with factory() as s:
            if user.role != "admin":
                audit.record(s, settings.clock(), user.username, "project.delete", "denied")
                s.commit()
                raise Denied("project.delete")
            if s.get(Project, pid) is None or form.get("confirm", "").strip() != str(pid):
                return go("/ui/admin/settings", err="Type the project number exactly to confirm.")
            deletion.delete_project(s, settings, user, pid)
        return go("/ui/admin/settings", msg=f"Project {pid} deleted. One tombstone event was kept.")

    def denied_page(request: Request) -> Response:
        user, csrf = current(request)
        return page(request, "error.html", user, csrf, 403, title="Not allowed",
                    detail="You are not a member of this project or your role cannot do this. The attempt was logged.")

    app.state.ui_denied = denied_page
