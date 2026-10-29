"""Browser screens: every page renders, every form works end to end, and the UI enforces the same rules."""
import re
from datetime import timedelta

from fastapi.testclient import TestClient

from .conftest import FULL_CONTEXT, PACK, PW, load_pack, new_project, pdf_bytes

CSRF = re.compile(r'name="csrf_token" value="([^"]+)"')


class Browser:
    def __init__(self, app, user=None):
        self.c = TestClient(app, base_url="http://testserver", follow_redirects=True)
        if user:
            r = self.c.post("/ui/login", data={"username": user, "password": PW})
            assert r.status_code == 200 and "Sign in" not in r.text.split("<main")[1][:200], r.text[:300]

    def get(self, url):
        return self.c.get(url)

    def form(self, page_url, action, data=None, files=None):
        token = CSRF.search(self.c.get(page_url).text).group(1)
        return self.c.post(action, data={"csrf_token": token, **(data or {})}, files=files)


def test_login_page_and_wrong_password(app):
    b = Browser(app)
    assert "Sign in" in b.get("/ui").text  # redirected to login
    r = b.c.post("/ui/login", data={"username": "coord1", "password": "nope"})
    assert "Wrong username or password." in r.text


def test_queue_new_project_upload_and_project_page(app):
    b = Browser(app, "coord1")
    assert "Project queue" in b.get("/ui").text
    r = b.form("/ui/projects/new", "/ui/projects", {**{k: v for k, v in FULL_CONTEXT.items() if k != "storage"},
                                                   "storage": "no", "members": "rev1"})
    assert "Project created" in r.text
    pid = int(re.search(r"/ui/projects/(\d+)/upload", r.text).group(1))
    r = b.form(f"/ui/projects/{pid}", f"/ui/projects/{pid}/upload", {"slot": "APP"},
               files={"file": ("a.pdf", (PACK / "P01/P01-APP-v1.pdf").read_bytes(), "application/pdf")})
    assert "APP v1 stored" in r.text
    r = b.form(f"/ui/projects/{pid}", f"/ui/projects/{pid}/upload", {"slot": "APP"},
               files={"file": ("b.pdf", pdf_bytes(2), "application/pdf")})
    assert "replaces the current version" in r.text  # occupied slot needs an explicit revision
    r = b.form(f"/ui/projects/{pid}", f"/ui/projects/{pid}/upload", {"slot": "EQS"},
               files={"file": ("bad.pdf", b"GIF89a", "application/pdf")})
    assert "Upload refused" in r.text and "signature" in r.text
    app.state.worker.run_pending()
    page = b.get(f"/ui/projects/{pid}").text
    for needed in ("Internal readiness", "Flags", "Evidence documents", "Extracted values", "External milestones",
                   "Reports", "R-02"):
        assert needed in page, needed
    assert "Accept internal readiness" not in page  # coordinators do not see the accept form


def test_reviewer_flow_accept_values_then_readiness_then_report(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P01")
    b = Browser(app, "rev1")
    page = b.get(f"/ui/projects/{pid}").text
    ids = re.findall(r'name="ids" value="(\d+)"', page)
    assert len(ids) == 58
    for slot in ("APP", "EQS", "SLD", "PMT", "HND"):
        form_ids = re.findall(rf'form="bulk-{slot}" name="ids" value="(\d+)"', page)
        r = b.form(f"/ui/projects/{pid}", f"/ui/projects/{pid}/accept-values",
                   {"ids": form_ids, "reason": "checked each value against its page"})
        assert "value(s) accepted" in r.text
    page = b.get(f"/ui/projects/{pid}").text
    versions = dict(re.findall(r'name="(v_[A-Z]+)" value="(\d+)"', page))
    r = b.form(f"/ui/projects/{pid}", f"/ui/projects/{pid}/accept",
               {**versions, "rule_pack": "RP-1.0", "reason": "every required value checked"})
    assert "Internal readiness accepted" in r.text and "Report #" in r.text


def test_refused_acceptance_shows_reasons(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P05")
    b = Browser(app, "rev1")
    page = b.get(f"/ui/projects/{pid}").text
    versions = dict(re.findall(r'name="(v_[A-Z]+)" value="(\d+)"', page))
    r = b.form(f"/ui/projects/{pid}", f"/ui/projects/{pid}/accept", {**versions, "rule_pack": "RP-1.0",
                                                                      "reason": "try"})
    assert "Refused:" in r.text and "Open Blocking flag R-02 on slot.PMT" in r.text


def test_correct_a_value_and_view_its_source(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P09")
    b = Browser(app, "rev1")
    page = b.get(f"/ui/projects/{pid}").text
    oid = re.search(r'/ui/projects/\d+/observations/(\d+)/decide', page).group(1)
    doc = re.search(r'name="source_document_id"><option value="">—</option><option value="(\d+)"', page).group(1)
    r = b.form(f"/ui/projects/{pid}", f"/ui/projects/{pid}/observations/{oid}/decide",
               {"action": "correct", "reason": "typo", "corrected_raw": "ECS-26-9999", "source_document_id": doc,
                "source_page": "1"})
    assert "Decision recorded" in r.text and "ECS-26-9999" in r.text
    link = re.search(r'href="(/ui/projects/\d+/documents/\d+\?page=1&amp;obs=\d+)"', r.text).group(1)
    viewer = b.get(link.replace("&amp;", "&")).text
    assert "<mark>" in viewer and "Literal support" in viewer


def test_manual_entry_after_failed_extraction(app_factory):
    from solarpath.adapters.mock import MockAI
    from solarpath.domain.extraction import ProviderTimeout

    def boom(req):
        raise ProviderTimeout("30 s")

    app = app_factory(extractor_factory=lambda: MockAI(boom))
    b = Browser(app, "coord1")
    r = b.form("/ui/projects/new", "/ui/projects", {**{k: v for k, v in FULL_CONTEXT.items() if k != "storage"},
                                                   "storage": "no", "members": "rev1"})
    pid = int(re.search(r"/ui/projects/(\d+)/upload", r.text).group(1))
    b.form(f"/ui/projects/{pid}", f"/ui/projects/{pid}/upload", {"slot": "HND"},
           files={"file": ("h.pdf", (PACK / "P01/P01-HND-v1.pdf").read_bytes(), "application/pdf")})
    app.state.worker.run_pending()
    rb = Browser(app, "rev1")
    page = rb.get(f"/ui/projects/{pid}").text
    assert "Extraction failed; values can be entered by hand" in page
    did = re.search(r"/ui/projects/\d+/documents/(\d+)/manual", page).group(1)
    r = rb.form(f"/ui/projects/{pid}", f"/ui/projects/{pid}/documents/{did}/manual",
                {"field": "fpl_status", "value": "Not yet submitted", "page": "1", "reason": "read the page"})
    assert "Value entered by hand" in r.text and "Not yet submitted" in r.text
    import sqlite3

    db = sqlite3.connect(app.state.settings.db_path)
    assert db.execute("select state from document_version where id=?", (did,)).fetchone()[0] == "ManualReview"
    assert db.execute("select literal_support from observation where field='fpl_status'").fetchone()[0] is None


def test_tasks_acknowledgement_and_milestones_from_the_ui(app, login, clock):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P22")
    rev = Browser(app, "rev1")
    page = rev.get(f"/ui/projects/{pid}").text
    fid = re.search(r"/ui/projects/\d+/flags/(\d+)/ack", page).group(1)
    r = rev.form(f"/ui/projects/{pid}", f"/ui/projects/{pid}/flags/{fid}/ack", {"reason": "FPL to confirm"})
    assert "Acknowledged" in r.text
    r = rev.form(f"/ui/projects/{pid}", f"/ui/projects/{pid}/flags/{fid}/explain")
    assert "Template explanation" in r.text
    coord = Browser(app, "coord1")
    r = coord.form(f"/ui/projects/{pid}", f"/ui/projects/{pid}/milestones",
                   {"kind": "city_final_inspection", "value": "Approved", "date": "2026-07-23",
                    "source_document_id": re.search(r'id="ms" name="source_document_id" required><option value="(\d+)"',
                                                    coord.get(f"/ui/projects/{pid}").text).group(1)})
    assert "Milestone recorded" in r.text

    s2, p5 = new_project(login)
    load_pack(app, s2, p5, "P05")
    page = coord.get(f"/ui/projects/{p5}").text
    fid = re.search(r"/ui/projects/\d+/flags/(\d+)/task", page).group(1)
    r = coord.form(f"/ui/projects/{p5}", f"/ui/projects/{p5}/flags/{fid}/task",
                   {"action": "Get the permit record", "owner": "coord1", "due": "2026-10-03"})
    assert "Next action assigned" in r.text
    clock.now += timedelta(days=5)
    assert "Overdue" in coord.get(f"/ui/projects/{p5}").text
    tid = re.search(r"/ui/projects/\d+/tasks/(\d+)/done", coord.get(f"/ui/projects/{p5}").text).group(1)
    r = coord.form(f"/ui/projects/{p5}", f"/ui/projects/{p5}/tasks/{tid}/done")
    assert "Flags close only when the evidence satisfies the rule" in r.text and "R-02" in r.text


def test_ui_denies_non_members_and_missing_csrf(app, login):
    s, pid = new_project(login)
    other = Browser(app, "coord2")
    r = other.get(f"/ui/projects/{pid}")
    assert r.status_code == 403 and "Not allowed" in r.text and "ECS-26-0001" not in r.text
    me = Browser(app, "coord1")
    r = me.c.post(f"/ui/projects/{pid}/context", data={"utility": "x"})  # no token
    assert r.status_code == 403
    assert "Florida Power" in me.get(f"/ui/projects/{pid}").text


def test_audit_page_and_logout(app, login):
    s, pid = new_project(login)
    b = Browser(app, "coord1")
    assert "project.create" in b.get(f"/ui/projects/{pid}/audit").text
    r = b.form("/ui", "/ui/logout")
    assert "Signed out." in r.text
    assert "Sign in" in b.get("/ui").text


def test_rule_pack_screens_and_admin_delete(app, login):
    s, pid = new_project(login)
    m = Browser(app, "maint1")
    r = m.form("/ui/admin/rulepacks", "/ui/admin/rulepacks",
               {"version": "RP-1.1", "change_reason": "wording", "rules": "R-02 | W01 | Boca Raton Tier 1 | wording"})
    assert "Proposed" in r.text
    a = Browser(app, "admin1")
    r = a.form("/ui/admin/rulepacks", "/ui/admin/rulepacks/RP-1.1/activate")
    assert "RP-1.1 is active" in r.text
    page = a.get("/ui/admin/settings").text
    assert "no automatic backups" in page and f"#{pid}" in page and "ECS-26" not in page
    r = a.form("/ui/admin/settings", f"/ui/admin/projects/{pid}/delete", {"confirm": "wrong"})
    assert "Type the project number exactly" in r.text
    r = a.form("/ui/admin/settings", f"/ui/admin/projects/{pid}/delete", {"confirm": str(pid)})
    assert f"Project {pid} deleted" in r.text
    assert Browser(app, "coord1").get(f"/ui/projects/{pid}").status_code == 403


def test_pages_have_basic_accessibility_structure(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P01")
    for user, url in (("coord1", "/ui"), ("coord1", f"/ui/projects/{pid}"), ("rev1", f"/ui/projects/{pid}"),
                      ("coord1", "/ui/projects/new")):
        html = Browser(app, user).get(url).text
        assert '<html lang="en">' in html and 'href="#main"' in html and '<main id="main"' in html
        ids = set(re.findall(r'<(?:input|select|textarea)[^>]*\bid="([^"]+)"', html))
        labelled = set(re.findall(r'<label for="([^"]+)"', html))
        hidden_or_labelled = ids - labelled
        assert not hidden_or_labelled, f"{url}: form controls without a label: {sorted(hidden_or_labelled)[:5]}"


def _lum(hex_):
    rgb = [int(hex_[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _ratio(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_colour_pairs_meet_wcag_aa_contrast():
    """NFR-06: 4.5:1 for normal text. Checks every text/background token pair the stylesheet uses."""
    from pathlib import Path

    css = (Path(__file__).resolve().parents[2] / "src/solarpath/web/static/app.css").read_text()
    light = css.split("@media (prefers-color-scheme: dark)")[0]
    dark = css.split("@media (prefers-color-scheme: dark)")[1].split("\n}\n")[0]
    pairs = [("ink", "bg"), ("ink", "panel"), ("muted", "panel"), ("muted", "bg"), ("muted", "panel-2"),
             ("brand", "panel"), ("brand-ink", "brand"), ("ok-ink", "ok-bg"), ("warn-ink", "warn-bg"),
             ("bad-ink", "bad-bg"), ("info-ink", "info-bg"), ("human", "panel"), ("ai", "panel"), ("rule", "panel"),
             ("side-ink", "side"), ("side-muted", "side")]
    for name, block in (("light", light), ("dark", dark)):
        tok = dict(re.findall(r"--([\w-]+):\s*(#[0-9a-fA-F]{6})", block))
        for fg, bg in pairs:
            r = _ratio(tok[fg], tok[bg])
            assert r >= 4.5, (name, fg, bg, round(r, 2))
    assert _ratio("#ffffff", "#8f1d14") >= 4.5  # banner
    assert _ratio("#ffffff", "#b42318") >= 4.5  # danger button


def test_malformed_form_values_show_errors_instead_of_crashing(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P01")
    b = Browser(app, "rev1")
    for action, data, message in (
        ("accept-values", {"ids": "invalid", "reason": "checked"}, "Select valid values"),
        ("accept", {"v_APP": "invalid", "reason": "checked"}, "Invalid document versions"),
    ):
        response = b.form(f"/ui/projects/{pid}", f"/ui/projects/{pid}/{action}", data)
        assert response.status_code == 200 and message in response.text
    coord = Browser(app, "coord1")
    response = coord.form(f"/ui/projects/{pid}", f"/ui/projects/{pid}/milestones",
                          {"source_document_id": "invalid"})
    assert response.status_code == 200
    did = s.get(f"/projects/{pid}/documents").json()[0]["id"]
    assert b.get(f"/ui/projects/{pid}/documents/{did}?page=invalid").status_code == 400


def test_new_project_keeps_entries_after_unknown_member(app):
    b = Browser(app, "coord1")
    response = b.form("/ui/projects/new", "/ui/projects",
                      {"installer_project_id": "KEEP-ME", "storage": "yes", "members": "unknown-user"})
    assert response.status_code == 422
    assert 'value="KEEP-ME"' in response.text and 'value="unknown-user"' in response.text
    assert 'value="yes" selected' in response.text


def test_search_and_storage_context_edit(app, login):
    _, pid = new_project(login)
    b = Browser(app, "coord1")
    assert "No projects match" in b.get("/ui?q=does-not-exist").text
    assert "No projects match" not in b.get(f"/ui?q={pid}").text
    response = b.form(f"/ui/projects/{pid}", f"/ui/projects/{pid}/context", {"storage": "yes"})
    assert response.status_code == 200 and 'value="yes" selected' in response.text


def test_rerun_is_idempotent_while_job_is_pending(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P01")
    did = s.get(f"/projects/{pid}/documents").json()[0]["id"]
    b = Browser(app, "coord1")
    action = f"/ui/projects/{pid}/documents/{did}/rerun"
    assert "Extraction queued again" in b.form(f"/ui/projects/{pid}", action).text
    assert "already queued or running" in b.form(f"/ui/projects/{pid}", action).text
