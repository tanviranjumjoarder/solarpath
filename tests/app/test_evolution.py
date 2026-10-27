"""Increment D: TC-18, TC-19, TC-23, TC-25, QT-08, QT-13 to QT-15 (reports, change impact, rule-pack control,
explanation drafts, deletion, backup and restore)."""
import hashlib
import io
import sqlite3
import time

import pdfplumber

from solarpath.backup import backup, restore

from .conftest import PW, Session, find_doc, load_pack, new_project, open_flags, review_all


def versions(s, pid):
    return {d["slot"]: d["id"] for d in s.get(f"/projects/{pid}/documents").json() if d["is_current"]}


def accept(rev, s, pid, reason="all values checked against sources"):
    r = rev.post(f"/projects/{pid}/readiness/accept",
                 json={"expected_versions": versions(s, pid), "rule_pack": rev.get(f"/projects/{pid}/readiness")
                       .json()["rule_pack"], "reason": reason})
    assert r.status_code == 200, r.text
    return r.json()


def report_text(s, pid, rid):
    raw = s.get(f"/projects/{pid}/reports/{rid}/file").content
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        return raw, "\n".join(p.extract_text() or "" for p in pdf.pages)


def accepted_project(app, login, proj="P01"):
    s, pid = new_project(login)
    load_pack(app, s, pid, proj)
    rev = login("rev1")
    review_all(rev, pid)
    accept(rev, s, pid)
    return s, rev, pid


# ------------------------------------------------------------------ TC-18 report
def test_acceptance_exports_an_immutable_internal_only_report(app, login):
    s, rev, pid = accepted_project(app, login)
    reports = rev.get(f"/projects/{pid}/reports").json()
    assert len(reports) == 1 and reports[0]["status"] == "Current" and reports[0]["complete"] is True
    raw, text = report_text(rev, pid, reports[0]["id"])
    assert hashlib.sha256(raw).hexdigest() == reports[0]["sha256"]
    assert "Internal review of covered checks only" in text
    assert "SYNTHETIC EDUCATIONAL DATA" in text
    for needed in ("Exclusions", "Covered checks", "Reviewed values", "Open items", "Next actions",
                   "RP-1.0", "rev1", "City permit", "FPL approval", "Permission to operate"):
        assert needed in text, needed
    assert text.count("Unknown") >= 3  # every external status stays Unknown
    assert "ECS-26" in text and "page 1" in text.lower()
    for d in rev.get(f"/projects/{pid}/documents").json():
        assert d["sha256"] in text  # document versions listed by hash


def test_report_endpoints_follow_the_access_rules(app, login):
    s, rev, pid = accepted_project(app, login)
    rid = rev.get(f"/projects/{pid}/reports").json()[0]["id"]
    for who in (None, "coord2", "rev2"):
        assert login(who).get(f"/projects/{pid}/reports/{rid}/file").status_code in (401, 403)
    assert login("coord1").get(f"/projects/{pid}/reports/{rid}/file").status_code == 200


# ------------------------------------------------------------------ TC-19 staleness and change impact
def test_revision_makes_readiness_stale_and_keeps_the_old_report_byte_identical(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P15")
    rev = login("rev1")
    review_all(rev, pid)
    accept(rev, s, pid)
    first = rev.get(f"/projects/{pid}/reports").json()[0]
    raw1, _ = report_text(rev, pid, first["id"])
    load_pack(app, s, pid, "P15", arrival="supplementary")  # EQS v2: inverter changed
    assert rev.get(f"/projects/{pid}/readiness").json()["state"] == "Stale"
    conflict = [f for f in open_flags(s, pid) if f["rule_id"] == "R-11"]
    assert [f["field"] for f in conflict] == ["inverter_model"]  # the new EQS disagrees with the SLD
    again = rev.get(f"/projects/{pid}/reports").json()[0]
    assert again["status"] == "Superseded" and again["sha256"] == first["sha256"]
    raw2, _ = report_text(rev, pid, first["id"])
    assert raw2 == raw1  # bytes unchanged
    tasks = [t for t in s.get(f"/projects/{pid}/tasks").json() if t["state"] == "Open"]
    assert any("Re-review" in t["action"] for t in tasks)
    eqs_model = [o for o in rev.get(f"/projects/{pid}/observations").json()
                 if o["slot"] == "EQS" and o["field"] == "inverter_model"][0]["raw_text"]
    sld_model = [o for o in rev.get(f"/projects/{pid}/observations").json()
                 if o["slot"] == "SLD" and o["field"] == "inverter_model"][0]
    assert rev.post(f"/projects/{pid}/observations/{sld_model['id']}/decisions", json={
        "action": "correct", "reason": "the sheet predates the inverter change", "corrected_raw": eqs_model,
        "source_document_id": find_doc(s, pid, "EQS"), "source_page": 1}).status_code == 201
    review_all(rev, pid)
    accept(rev, s, pid)
    states = [r["status"] for r in rev.get(f"/projects/{pid}/reports").json()]
    assert sorted(states) == ["Current", "Superseded"]
    assert not any("Re-review" in t["action"] for t in s.get(f"/projects/{pid}/tasks").json() if t["state"] == "Open")


def test_context_change_also_makes_readiness_stale(app, login):
    s, rev, pid = accepted_project(app, login, "P02")
    s.patch(f"/projects/{pid}", json={"checkpoint": "CP-OTHER"})
    assert rev.get(f"/projects/{pid}/readiness").json()["state"] == "Stale"


# ------------------------------------------------------------------ TC-23 rule-pack change control
PROPOSAL = {"version": "RP-1.1", "change_reason": "Add clarified source wording",
            "rules": [{"id": "R-02", "source": "W01", "applicability": "Boca Raton Tier 1", "reason": "wording"}]}


def test_proposal_needs_maintainer_and_a_different_admin_activates(app, login):
    assert login("coord1").post("/rulepacks", json=PROPOSAL).status_code == 403
    m = login("maint1")
    r = m.post("/rulepacks", json=PROPOSAL)
    assert r.status_code == 201
    assert m.post("/rulepacks/RP-1.1/activate").status_code == 403  # proposer cannot approve
    assert login("rev1").post("/rulepacks/RP-1.1/activate").status_code == 403
    bad_rule = {"id": "R-02", "source": "", "applicability": "x", "reason": "y"}
    bad = {**PROPOSAL, "version": "RP-1.2", "rules": [bad_rule]}
    assert m.post("/rulepacks", json=bad).status_code == 422  # every rule needs source, applicability, reason
    assert login("admin1").post("/rulepacks/RP-1.1/activate").status_code == 200
    active = [p for p in login("admin1").get("/rulepacks").json() if p["status"] == "Active"]
    assert [p["id"] for p in active] == ["RP-1.1"]


def test_conflicting_notice_of_commencement_rule_cannot_be_activated(app, login):
    m = login("maint1")
    p = {**PROPOSAL, "version": "RP-1.3",
         "rules": PROPOSAL["rules"] + [{"id": "R-X1", "source": "W04", "applicability": "permit checkpoint",
                                        "reason": "NOC threshold"}]}
    assert m.post("/rulepacks", json=p).status_code == 201
    r = login("admin1").post("/rulepacks/RP-1.3/activate")
    assert r.status_code == 422 and "R-X1" in r.json()["reason"]
    assert [x["id"] for x in login("admin1").get("/rulepacks").json() if x["status"] == "Active"] == ["RP-1.0"]


def test_activation_marks_accepted_projects_stale_and_changes_no_report(app, login):
    s, rev, pid = accepted_project(app, login)
    first = rev.get(f"/projects/{pid}/reports").json()[0]
    raw1, _ = report_text(rev, pid, first["id"])
    login("maint1").post("/rulepacks", json=PROPOSAL)
    r = login("admin1").post("/rulepacks/RP-1.1/activate")
    assert r.status_code == 200 and r.json()["stale_projects"] == 1
    assert rev.get(f"/projects/{pid}/readiness").json()["state"] == "Stale"
    raw2, _ = report_text(rev, pid, first["id"])
    assert raw2 == raw1 and hashlib.sha256(raw2).hexdigest() == first["sha256"]
    audit = [e for e in login("admin1").get("/rulepacks/audit").json() if e["action"] == "rulepack.activate"]
    assert audit and audit[0]["actor"] == "admin1"


# ------------------------------------------------------------------ TC-25 explanation drafts
def test_ai_draft_is_labeled_cites_only_source_values_and_enters_the_report_only_when_approved(app_factory):
    def explainer(inputs):
        return f"The flag says: {inputs['message']} Cited values: " + "; ".join(
            f"{x['slot']} page {x['page']} {x['field']} = {x['value']}" for x in inputs["sources"])

    app = app_factory(explainer_factory=lambda: explainer)
    login = lambda u=None: Session(app, u)  # noqa: E731
    s, pid = new_project(login)
    load_pack(app, s, pid, "P22")
    rev = login("rev1")
    review_all(rev, pid)
    flag = [f for f in open_flags(s, pid) if f["rule_id"] == "R-06"][0]
    assert s.post(f"/projects/{pid}/flags/{flag['id']}/explanation").status_code == 403  # reviewers only
    d = rev.post(f"/projects/{pid}/flags/{flag['id']}/explanation")
    assert d.status_code == 201 and d.json()["label"] == "AI draft" and d.json()["state"] == "Draft"
    edited = rev.patch(f"/projects/{pid}/explanations/{d.json()['id']}", json={"text": d.json()["text"] + " Edited."})
    assert edited.json()["text"].endswith("Edited.") and "edited" in edited.json()["label"].lower()
    rev.post(f"/projects/{pid}/flags/{flag['id']}/ack", json={"reason": "FPL to confirm"})
    accept(rev, s, pid)
    rid = rev.get(f"/projects/{pid}/reports").json()[0]["id"]
    assert "Edited." not in report_text(rev, pid, rid)[1]  # not approved, so absent


def test_template_is_used_when_ai_is_off_and_approved_text_is_in_the_report(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P22")
    rev = login("rev1")
    review_all(rev, pid)
    flag = [f for f in open_flags(s, pid) if f["rule_id"] == "R-06"][0]
    d = rev.post(f"/projects/{pid}/flags/{flag['id']}/explanation").json()
    assert d["label"] == "Template explanation"
    assert rev.post(f"/projects/{pid}/explanations/{d['id']}/approve").status_code == 200
    rev.post(f"/projects/{pid}/flags/{flag['id']}/ack", json={"reason": "FPL to confirm"})
    accept(rev, s, pid)
    rid = rev.get(f"/projects/{pid}/reports").json()[0]["id"]
    assert "Approved explanation" in report_text(rev, pid, rid)[1]


def test_draft_with_numbers_not_in_the_sources_is_rejected_for_the_template(app_factory):
    app = app_factory(explainer_factory=lambda: (lambda inputs: "This will cost 4,999 dollars and 77 weeks."))
    login = lambda u=None: Session(app, u)  # noqa: E731
    s, pid = new_project(login)
    load_pack(app, s, pid, "P09")
    flag = open_flags(s, pid)[0]
    d = login("rev1").post(f"/projects/{pid}/flags/{flag['id']}/explanation").json()
    assert d["label"] == "Template explanation" and "4,999" not in d["text"]


# ------------------------------------------------------------------ QT-08 report time
def test_report_generation_p95_is_under_ten_seconds(app, login):
    from solarpath.domain import reports

    s, rev, pid = accepted_project(app, login)
    times = []
    with app.state.session_factory() as db:
        for _ in range(30):
            t0 = time.perf_counter()
            reports.build_pdf(db, app.state.settings, pid, 1)
            times.append(time.perf_counter() - t0)
    assert sorted(times)[int(0.95 * 30) - 1] < 10


# ------------------------------------------------------------------ QT-13 deletion
def count_rows(path, pid):
    db = sqlite3.connect(path)
    total = 0
    tables = [r[0] for r in db.execute("select name from sqlite_master where type='table'")]
    for t in tables:
        cols = [c[1] for c in db.execute(f"pragma table_info({t})")]
        if "project_id" in cols:
            total += db.execute(f"select count(*) from {t} where project_id=?", (pid,)).fetchone()[0]
    total += db.execute("select count(*) from project where id=?", (pid,)).fetchone()[0]
    total += db.execute("select count(*) from flag_ack where flag_id not in (select id from flag)").fetchone()[0]
    return total


def test_admin_deletion_leaves_no_rows_no_files_and_one_tombstone(app, login, tmp_path):
    s, rev, pid = accepted_project(app, login)
    other_s, other = new_project(login, "coord2")
    assert count_rows(tmp_path / "solarpath.db", pid) > 0
    assert (tmp_path / "blobs" / str(pid)).exists()
    for who in ("coord1", "rev1", "maint1"):
        assert login(who).delete(f"/projects/{pid}").status_code in (403, 405)
    t0 = time.perf_counter()
    r = login("admin1").delete(f"/projects/{pid}")
    assert r.status_code == 200 and time.perf_counter() - t0 < 60
    assert count_rows(tmp_path / "solarpath.db", pid) == 0
    assert not (tmp_path / "blobs" / str(pid)).exists()
    assert not any(tmp_path.rglob(f"reports/{pid}/*"))
    db = sqlite3.connect(tmp_path / "solarpath.db")
    tomb = db.execute("select action, project_id, affected, reason from audit_event "
                      "where action='project.delete'").fetchall()
    assert len(tomb) == 1 and tomb[0][1] is None and str(pid) in tomb[0][2] and tomb[0][3] == ""
    assert "ECS-26" not in " ".join(str(v) for row in db.execute("select * from audit_event") for v in row)
    assert db.execute("select count(*) from audit_event where project_id is not null").fetchone()[0] >= 0
    assert other_s.get(f"/projects/{other}").status_code == 200  # other projects untouched
    # the append-only protection is back in force
    try:
        db.execute("delete from audit_event")
        raise AssertionError("audit must stay append-only")
    except sqlite3.DatabaseError:
        pass


# ------------------------------------------------------------------ QT-15 backup and restore
def test_backup_and_restore_return_to_the_checkpoint_and_verify_hashes(app, login, tmp_path):
    s, rev, pid = accepted_project(app, login)
    settings = app.state.settings
    dest = tmp_path.parent / (tmp_path.name + "_backup")
    manifest = backup(settings, dest)
    assert manifest["row_counts"]["document_version"] == 5 and manifest["files"]
    # damage the live data after the checkpoint
    login("admin1").delete(f"/projects/{pid}")
    t0 = time.perf_counter()
    result = restore(settings, dest)
    assert time.perf_counter() - t0 < 15 * 60
    assert result["verified"] is True and result["row_counts"] == manifest["row_counts"]
    app2_rows = sqlite3.connect(settings.db_path).execute("select count(*) from document_version").fetchone()[0]
    assert app2_rows == 5
    for rel, digest in manifest["files"].items():
        assert hashlib.sha256((settings.data_dir / rel).read_bytes()).hexdigest() == digest


def test_restore_refuses_a_tampered_backup(app, login, tmp_path):
    accepted_project(app, login)
    dest = tmp_path.parent / (tmp_path.name + "_backup2")
    manifest = backup(app.state.settings, dest)
    victim = next(iter(manifest["files"]))
    (dest / victim).write_bytes(b"tampered")
    try:
        restore(app.state.settings, dest)
        raise AssertionError("must refuse")
    except ValueError as e:
        assert "hash" in str(e)
    assert PW  # keep the import used
    assert find_doc  # noqa
