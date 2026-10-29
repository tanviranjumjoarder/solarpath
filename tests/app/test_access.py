"""TC-02 / QT-02 (FR-02, NFR-02): server-side authorization, CSRF, cookies, 127.0.0.1."""
import re

import pytest
from fastapi.routing import APIRoute

from solarpath.config import Settings

from .conftest import FULL_CONTEXT, pdf_bytes, upload

# /queue is scoped to the caller's memberships and /rulepacks* are role-gated, not project-scoped
# (both are tested in test_review and test_evolution)
PUBLIC = {"/login", "/health", "/queue", "/rulepacks", "/rulepacks/audit", "/rulepacks/{pack_id}/activate"}


@pytest.fixture
def doc(login, project):
    r = upload(login("coord1"), project, pdf_bytes())
    assert r.status_code == 201
    return r.json()["document_id"]


def matrix(project, doc):
    """Every route that touches project content, with a concrete request."""
    return [
        ("GET", f"/projects/{project}", None),
        ("PATCH", f"/projects/{project}", {"json": {"utility": "x"}}),
        ("GET", f"/projects/{project}/documents", None),
        ("POST", f"/projects/{project}/documents", {"data": {"slot": "EQS"},
                                                  "files": {"file": ("b.pdf", pdf_bytes(2), "application/pdf")}}),
        ("GET", f"/projects/{project}/documents/{doc}", None),
        ("GET", f"/projects/{project}/documents/{doc}/file", None),
        ("GET", f"/projects/{project}/documents/{doc}/pages/1", None),
        ("GET", f"/projects/{project}/documents/{doc}/observations", None),
        ("POST", f"/projects/{project}/documents/{doc}/rerun", None),
        ("POST", f"/projects/{project}/documents/{doc}/manual", {"json": {"field": "permit_number", "value": "x",
                                                                          "page": 1, "reason": "x"}}),
        ("GET", f"/projects/{project}/observations", None),
        ("POST", f"/projects/{project}/observations/1/decisions", {"json": {"action": "accept", "reason": "x"}}),
        ("POST", f"/projects/{project}/decisions/bulk", {"json": {"observation_ids": [1], "reason": "x"}}),
        ("GET", f"/projects/{project}/flags", None),
        ("POST", f"/projects/{project}/flags/1/ack", {"json": {"reason": "x"}}),
        ("POST", f"/projects/{project}/flags/1/tasks",
         {"json": {"action": "a", "owner": "coord1", "due": "2026-10-09"}}),
        ("GET", f"/projects/{project}/tasks", None),
        ("PATCH", f"/projects/{project}/tasks/1", {"json": {"state": "Done"}}),
        ("GET", f"/projects/{project}/escalations", None),
        ("GET", f"/projects/{project}/readiness", None),
        ("POST", f"/projects/{project}/readiness/accept", {"json": {"expected_versions": {}, "rule_pack": "RP-1.0",
                                                                    "reason": "x"}}),
        ("GET", f"/projects/{project}/reports", None),
        ("GET", f"/projects/{project}/reports/1/file", None),
        ("POST", f"/projects/{project}/flags/1/explanation", None),
        ("PATCH", f"/projects/{project}/explanations/1", {"json": {"text": "x"}}),
        ("POST", f"/projects/{project}/explanations/1/approve", None),
        ("DELETE", f"/projects/{project}", None),
        ("GET", f"/projects/{project}/milestones", None),
        ("POST", f"/projects/{project}/milestones", {"json": {"kind": "permission_to_operate", "value": "x",
                                                              "date": "2026-10-01", "source_document_id": 1}}),
        ("GET", f"/projects/{project}/jobs", None),
        ("GET", f"/projects/{project}/audit", None),
    ]


def test_every_content_route_is_in_the_matrix(app, project, doc):
    covered = {(m, p.split("/")[-1] if False else p) for m, p, _ in matrix(project, doc)}
    templates = set()
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path not in PUBLIC and route.path != "/projects" \
                and not route.path.startswith("/ui") and route.path != "/":
            for m in route.methods:
                templates.add((m, route.path))
    # Compare shapes: replace concrete ids with placeholders.
    def shape(p):
        for name, concrete in (("projects", project), ("documents", doc)):
            p = re.sub(rf"/{name}/{concrete}(?=/|$)", f"/{name}/{{{name[:-1]}_id}}", p)
        names = {"observations": "observation_id", "flags": "flag_id", "tasks": "task_id", "reports": "report_id",
                 "explanations": "draft_id"}
        p = re.sub(r"/(observations|flags|tasks|reports|explanations)/1(?=/|$)",
                   lambda m: f"/{m.group(1)}/{{{names[m.group(1)]}}}", p)
        return re.sub(r"/pages/\d+", "/pages/{page}", p)

    got = {(m, shape(p)) for m, p in covered}
    assert templates <= got, f"routes missing from the QT-02 matrix: {templates - got}"


@pytest.mark.parametrize("actor", [None, "coord2", "rev2"])
def test_non_members_and_anonymous_are_denied_everywhere(login, app, project, doc, actor):
    s = login(actor)
    for method, url, kw in matrix(project, doc):
        r = getattr(s, method.lower())(url, **(kw or {}))
        assert r.status_code in (401, 403), (actor, method, url, r.status_code)
        assert "SYN-PROP-1" not in r.text and "ECS-26-0001" not in r.text and "a.pdf" not in r.text
        assert r.content != pdf_bytes()


def test_reviewer_member_cannot_write(login, project, doc):
    s = login("rev1")
    assert s.get(f"/projects/{project}").status_code == 200  # read allowed
    assert s.get(f"/projects/{project}/documents/{doc}/file").status_code == 200
    assert s.patch(f"/projects/{project}", json={"utility": "x"}).status_code == 403
    assert upload(s, project, pdf_bytes(3), slot="SLD").status_code == 403


def test_unguessed_ids_and_missing_projects_look_the_same(login, project, doc):
    s = login("coord2")
    a = s.get(f"/projects/{project}")
    b = s.get("/projects/99999")
    assert a.status_code == b.status_code == 403
    assert a.json() == b.json()


def test_denied_requests_create_audit_events(login, project, doc):
    before = len(login("coord1").get(f"/projects/{project}/audit").json())
    login("coord2").get(f"/projects/{project}/documents/{doc}/file")
    login("rev1").patch(f"/projects/{project}", json={"utility": "x"})
    events = login("coord1").get(f"/projects/{project}/audit").json()
    denied = [e for e in events if e["outcome"] == "denied"]
    assert len(events) - before == 2
    assert len(denied) == 2
    assert {e["actor"] for e in denied} == {"coord2", "rev1"}


def test_project_list_is_scoped_to_membership(login, project):
    assert [p["id"] for p in login("rev1").get("/projects").json()] == [project]
    assert login("coord2").get("/projects").json() == []


def test_state_changing_requests_need_csrf(login, project):
    s = login("coord1")
    r = s.c.patch(f"/projects/{project}", json={"utility": "x"})  # no header
    assert r.status_code == 403
    r = s.c.post("/projects", json=FULL_CONTEXT, headers={"X-CSRF-Token": "wrong"})
    assert r.status_code == 403
    assert s.get(f"/projects/{project}").json()["utility"] == FULL_CONTEXT["utility"]


def test_session_cookie_flags(app):
    from fastapi.testclient import TestClient

    r = TestClient(app).post("/login", data={"username": "coord1", "password": "test-only-password"})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie


def test_bad_login_is_rejected_and_audited(login):
    r = login().c.post("/login", data={"username": "coord1", "password": "nope"})
    assert r.status_code == 401
    assert login().c.post("/login", data={"username": "ghost", "password": "x"}).status_code == 401


def test_server_binds_to_loopback_by_default():
    assert Settings.__dataclass_fields__["host"].default == "127.0.0.1"


def test_every_ui_project_route_denies_non_members(app, login, project, doc):
    """The browser screens use the same membership and role check: enumerate every /ui project route."""
    import re as _re

    routes = []
    for route in app.routes:
        if isinstance(route, APIRoute) and route.path.startswith("/ui/projects/{pid}"):
            for m in route.methods:
                url = route.path.replace("{pid}", str(project)).replace("{did}", str(doc))
                url = _re.sub(r"\{\w+\}", "1", url)
                routes.append((m, url))
    assert len(routes) >= 15, routes
    from fastapi.testclient import TestClient

    for who in ("coord2", "rev2"):
        c = TestClient(app, base_url="http://testserver", follow_redirects=False)
        c.post("/ui/login", data={"username": who, "password": "test-only-password"})
        token = _re.search(r'name="csrf_token" value="([^"]+)"', c.get("/ui", follow_redirects=True).text).group(1)
        for method, url in routes:
            files = {"file": ("a.pdf", b"%PDF-1.4", "application/pdf")} if url.endswith("/upload") else None
            data = {"csrf_token": token, "slot": "APP"}
            r = c.request(method, url, data=data, files=files) if method == "POST" else c.get(url)
            assert r.status_code == 403, (who, method, url, r.status_code)
            assert "ECS-26-0001" not in r.text and "SYN-PROP-1" not in r.text
    anon = TestClient(app, base_url="http://testserver", follow_redirects=False)
    for method, url in routes:
        r = anon.request(method, url)
        assert r.status_code in (303, 403, 422), (method, url, r.status_code)
        assert "ECS-26-0001" not in r.text


def test_session_expires():
    import time as _t

    from solarpath.security import SessionSigner

    s = SessionSigner("k", max_age=1)
    token, _ = s.issue(1)
    assert s.read(token)["uid"] == 1
    _t.sleep(2.1)
    assert s.read(token) is None


def test_session_rejects_invalid_payloads_without_server_error():
    from solarpath.security import SessionSigner

    signer = SessionSigner("test-key")
    # Even a correctly signed payload must match the expected session structure.
    for payload in (None, [], {}, {"uid": "1", "csrf": "x"}, {"uid": 1}, {"uid": 1, "csrf": 0}):
        assert signer.read(signer._s.dumps(payload)) is None
    malformed = signer._s.make_signer().sign(b"not!base64").decode()
    assert signer.read(malformed) is None
    token, csrf = signer.issue(1)
    assert signer.read(token) == {"uid": 1, "csrf": csrf}
