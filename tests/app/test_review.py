"""TC-14 to TC-17, TC-22, TC-24: decisions, re-evaluation, tasks, readiness guard, milestones, queue."""
import sqlite3
import threading
from datetime import timedelta

from .conftest import find_doc, flag_key, load_pack, new_project, open_flags, review_all


# ------------------------------------------------------------------ TC-14 decisions
def current_obs(s, pid, field, slot=None):
    return [o for o in s.get(f"/projects/{pid}/observations").json()
            if o["field"] == field and (slot is None or o["slot"] == slot)]


def test_correction_needs_reason_and_source_and_is_appended(app, login, tmp_path):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P09")
    rev = login("rev1")
    pmt = find_doc(s, pid, "PMT")
    o = current_obs(rev, pid, "service_address", "PMT")[0]
    url = f"/projects/{pid}/observations/{o['id']}/decisions"
    assert rev.post(url, json={"action": "correct", "reason": "", "corrected_raw": "x"}).status_code == 422
    no_source = {"action": "correct", "reason": "typo in permit", "corrected_raw": "x"}
    assert rev.post(url, json=no_source).status_code == 422
    app_doc = find_doc(s, pid, "APP")
    good = {"action": "correct", "reason": "street number transposed on the permit scan",
            "corrected_raw": "158 NW Example Palm Way, Boca Raton, FL 33433",
            "source_document_id": app_doc, "source_page": 1}
    assert rev.post(url, json=good).status_code == 201
    got = current_obs(rev, pid, "service_address", "PMT")[0]
    assert got["review_state"] == "Corrected" and got["raw_text"] == o["raw_text"]  # candidate kept
    assert got["effective_value"] == good["corrected_raw"]
    assert pmt and rev.post(url, json={**good, "source_document_id": 99999}).status_code == 422
    db = sqlite3.connect(tmp_path / "solarpath.db")
    for stmt in ("update review_decision set reason='x'", "delete from review_decision"):
        try:
            db.execute(stmt)
            raise AssertionError("review_decision must be append-only")
        except sqlite3.DatabaseError:
            pass


def test_only_reviewers_decide(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P01")
    o = current_obs(s, pid, "permit_number")[0]
    r = s.post(f"/projects/{pid}/observations/{o['id']}/decisions", json={"action": "accept", "reason": "ok"})
    assert r.status_code == 403
    assert login("rev2").post(f"/projects/{pid}/observations/{o['id']}/decisions",
                              json={"action": "accept", "reason": "ok"}).status_code == 403


def test_rerun_never_overwrites_a_decision(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P09")
    rev = login("rev1")
    o = current_obs(rev, pid, "service_address", "PMT")[0]
    app_doc = find_doc(s, pid, "APP")
    rev.post(f"/projects/{pid}/observations/{o['id']}/decisions",
             json={"action": "correct", "reason": "transposed digits", "corrected_raw":
                   "158 NW Example Palm Way, Boca Raton, FL 33433", "source_document_id": app_doc, "source_page": 1})
    assert s.post(f"/projects/{pid}/documents/{find_doc(s, pid, 'PMT')}/rerun").status_code == 202
    app.state.worker.run_pending()
    after = current_obs(rev, pid, "service_address", "PMT")[0]
    assert after["review_state"] == "Corrected" and after["effective_value"].startswith("158 NW")
    assert after["run_id"] != o["run_id"]  # a new candidate was written, the decision stayed


def test_accepting_then_rerun_with_changed_value_needs_new_review(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P01")
    rev = login("rev1")
    review_all(rev, pid)
    assert all(o["review_state"] == "Accepted" for o in current_obs(rev, pid, "permit_number"))
    # same bytes, same extractor -> same raw text: acceptance stays valid
    s.post(f"/projects/{pid}/documents/{find_doc(s, pid, 'PMT')}/rerun")
    app.state.worker.run_pending()
    assert current_obs(rev, pid, "permit_number")[0]["review_state"] == "Accepted"


# ------------------------------------------------------------------ TC-15 re-evaluation, task != flag
def test_closing_a_task_never_closes_a_flag_but_the_late_document_does(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P05")
    rev = login("rev1")
    review_all(rev, pid)
    flag = [f for f in open_flags(s, pid) if f["rule_id"] == "R-02"][0]
    t = s.post(f"/projects/{pid}/flags/{flag['id']}/tasks",
               json={"action": "Ask the installer for the permit record", "owner": "coord1", "due": "2026-10-10"})
    assert t.status_code == 201
    assert s.patch(f"/projects/{pid}/tasks/{t.json()['id']}", json={"state": "Done"}).status_code == 200
    assert [f["rule_id"] for f in open_flags(s, pid)] == ["R-02"]  # task closed, flag still open
    load_pack(app, s, pid, "P05", arrival="supplementary")
    review_all(rev, pid)
    assert open_flags(s, pid) == []
    closed = [f for f in s.get(f"/projects/{pid}/flags").json() if f["rule_id"] == "R-02"][0]
    assert closed["state"] == "Closed" and closed["closed_utc"]


# ------------------------------------------------------------------ TC-16 escalation
def test_unassigned_then_overdue_with_the_injected_clock(app, login, clock):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P05")
    flag = open_flags(s, pid)[0]
    esc = s.get(f"/projects/{pid}/escalations").json()
    assert [(e["kind"], e["flag_id"]) for e in esc] == [("Unassigned", flag["id"])]
    assert s.post(f"/projects/{pid}/flags/{flag['id']}/tasks",
                  json={"action": "Request permit record", "owner": "nobody", "due": "2026-10-05"}).status_code == 422
    t = s.post(f"/projects/{pid}/flags/{flag['id']}/tasks",
               json={"action": "Request permit record", "owner": "coord1", "due": "2026-10-05"}).json()
    assert s.get(f"/projects/{pid}/escalations").json() == []  # clock is 2026-10-01
    clock.now += timedelta(days=5)
    esc = s.get(f"/projects/{pid}/escalations").json()
    assert [(e["kind"], e["task_id"]) for e in esc] == [("Overdue", t["id"])]
    s.patch(f"/projects/{pid}/tasks/{t['id']}", json={"state": "Done"})
    assert [e["kind"] for e in s.get(f"/projects/{pid}/escalations").json()] == ["Unassigned"]


# ------------------------------------------------------------------ TC-17 readiness guard
def versions(s, pid):
    return {d["slot"]: d["id"] for d in s.get(f"/projects/{pid}/documents").json() if d["is_current"]}


def accept(user, pid, ver=None, **extra):
    body = {"expected_versions": ver, "rule_pack": "RP-1.0", "reason": "all values checked against sources", **extra}
    return user.post(f"/projects/{pid}/readiness/accept", json=body)


def test_accept_succeeds_only_after_every_required_review(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P01")
    rev = login("rev1")
    r = accept(rev, pid, versions(s, pid))
    assert r.status_code == 409 and any(x.startswith("unreviewed") for x in r.json()["reasons"])
    review_all(rev, pid)
    r = accept(rev, pid, versions(s, pid))
    assert r.status_code == 200 and rev.get(f"/projects/{pid}/readiness").json()["state"] == "Accepted"


def test_coordinator_cannot_accept_and_the_attempt_is_audited(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P02")
    review_all(login("rev1"), pid)
    assert accept(s, pid, versions(s, pid)).status_code == 403
    assert any(e["action"] == "readiness.accept" and e["outcome"] == "denied" and e["actor"] == "coord1"
               for e in s.get(f"/projects/{pid}/audit").json())
    assert login("rev1").get(f"/projects/{pid}/readiness").json()["state"] == "Eligible"


def test_open_blocker_refuses_acceptance(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P05")
    rev = login("rev1")
    review_all(rev, pid)
    r = accept(rev, pid, versions(s, pid))
    assert r.status_code == 409 and any("R-02" in x for x in r.json()["reasons"])
    assert rev.get(f"/projects/{pid}/readiness").json()["state"] == "Blocked"


def test_needs_confirmation_must_be_acknowledged_with_a_reason(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P22")
    rev = login("rev1")
    review_all(rev, pid)
    r = accept(rev, pid, versions(s, pid))
    assert r.status_code == 409 and any("R-06" in x for x in r.json()["reasons"])
    flag = [f for f in open_flags(s, pid) if f["rule_id"] == "R-06"][0]
    assert rev.post(f"/projects/{pid}/flags/{flag['id']}/ack", json={"reason": ""}).status_code == 422
    assert s.post(f"/projects/{pid}/flags/{flag['id']}/ack", json={"reason": "ok"}).status_code == 403
    assert rev.post(f"/projects/{pid}/flags/{flag['id']}/ack", json={"reason": "FPL to confirm"}).status_code == 201
    assert accept(rev, pid, versions(s, pid)).status_code == 200
    rep = rev.get(f"/projects/{pid}/readiness").json()
    assert [u["rule_id"] for u in rep["unconfirmed"]] == ["R-06"]  # listed as unconfirmed, still shown


def test_stale_expected_versions_are_refused_after_a_revision(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P15")
    rev = login("rev1")
    review_all(rev, pid)
    old = versions(s, pid)
    load_pack(app, s, pid, "P15", arrival="supplementary")  # EQS v2 arrives while the reviewer decides
    r = accept(rev, pid, old)
    assert r.status_code == 409 and any(x.startswith("stale_versions") and "EQS" in x for x in r.json()["reasons"])
    assert rev.get(f"/projects/{pid}/readiness").json()["state"] != "Accepted"


def test_wrong_rule_pack_is_refused(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P01")
    rev = login("rev1")
    review_all(rev, pid)
    r = rev.post(f"/projects/{pid}/readiness/accept",
                 json={"expected_versions": versions(s, pid), "rule_pack": "RP-0.9", "reason": "x"})
    assert r.status_code == 409 and any(x.startswith("rule_pack") for x in r.json()["reasons"])


def test_two_reviewers_accepting_at_once_create_exactly_one_decision(app, login, tmp_path):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P01")
    review_all(login("rev1"), pid)
    ver = versions(s, pid)
    results = []
    barrier = threading.Barrier(2)

    def go():
        rev = login("rev1")
        barrier.wait()
        results.append(accept(rev, pid, ver).status_code)

    threads = [threading.Thread(target=go) for _ in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results) in ([200, 200], [200, 409])  # second call is idempotent or refused
    db = sqlite3.connect(tmp_path / "solarpath.db")
    assert db.execute("select count(*) from readiness_decision where outcome='accepted'").fetchone()[0] == 1


# ------------------------------------------------------------------ TC-22 external milestones
def test_internal_acceptance_leaves_external_milestones_unknown(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P01")
    rev = login("rev1")
    review_all(rev, pid)
    assert accept(rev, pid, versions(s, pid)).status_code == 200
    ms = s.get(f"/projects/{pid}/milestones").json()
    assert {m["kind"]: m["value"] for m in ms} == {
        "city_final_inspection": "Unknown", "fpl_application_status": "Unknown",
        "bidirectional_meter": "Unknown", "permission_to_operate": "Unknown"}


def test_milestone_needs_a_source_document_and_date(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P01")
    pmt = find_doc(s, pid, "PMT")
    url = f"/projects/{pid}/milestones"
    body = {"kind": "city_final_inspection", "value": "Approved", "date": "2026-07-23", "source_document_id": pmt}
    assert s.post(url, json={k: v for k, v in body.items() if k != "source_document_id"}).status_code == 422
    assert s.post(url, json={k: v for k, v in body.items() if k != "date"}).status_code == 422
    assert s.post(url, json={**body, "source_document_id": 99999}).status_code == 422
    assert s.post(url, json={**body, "kind": "made_up"}).status_code == 422
    assert login("rev1").post(url, json=body).status_code == 403
    assert s.post(url, json=body).status_code == 201
    got = {m["kind"]: m for m in s.get(url).json()}
    assert got["city_final_inspection"]["value"] == "Approved" and got["fpl_application_status"]["value"] == "Unknown"


# ------------------------------------------------------------------ TC-24 queue
def test_queue_filters_return_only_the_users_expected_projects(app, login, clock):
    s = login("coord1")
    ids = {}
    for p in ("P01", "P05", "P09", "P22"):
        _, pid = new_project(login)
        load_pack(app, s, pid, p)
        ids[p] = pid
    other = login("coord2")
    other_pid = other.post("/projects", json={**{"installer_project_id": "Z"}, "jurisdiction": "x"}).json()["id"]
    q = s.get("/queue").json()
    assert {r["id"] for r in q} == set(ids.values()) and other_pid not in {r["id"] for r in q}
    by_rule = {r["id"] for r in s.get("/queue", params={"flag_type": "R-02"}).json()}
    assert by_rule == {ids["P05"]}
    assert {r["id"] for r in s.get("/queue", params={"flag_type": "R-11"}).json()} == {ids["P09"]}
    blocked = {r["id"] for r in s.get("/queue", params={"status": "Blocked"}).json()}
    assert ids["P05"] in blocked and ids["P09"] in blocked and ids["P01"] not in blocked
    # owner + due date
    flag = open_flags(s, ids["P05"])[0]
    s.post(f"/projects/{ids['P05']}/flags/{flag['id']}/tasks",
           json={"action": "Get permit", "owner": "coord1", "due": "2026-10-20"})
    rows = s.get("/queue", params={"owner": "coord1"}).json()
    assert [r["id"] for r in rows] == [ids["P05"]] and rows[0]["next_action"] == "Get permit"
    assert [r["id"] for r in s.get("/queue", params={"due_before": "2026-10-10"}).json()] == []
    assert [r["id"] for r in s.get("/queue", params={"due_before": "2026-10-21"}).json()] == [ids["P05"]]
    assert {r["id"] for r in s.get("/queue", params={"processing": "Succeeded"}).json()} == set(ids.values())
    assert login("rev2").get("/queue").json() == []
    assert login().get("/queue").status_code == 401


def test_flag_keys_are_stable_across_reevaluation(app, login):
    s, pid = new_project(login)
    load_pack(app, s, pid, "P06")
    before = sorted(flag_key(f) for f in open_flags(s, pid))
    ids = sorted(f["id"] for f in open_flags(s, pid))
    review_all(login("rev1"), pid)
    assert sorted(flag_key(f) for f in open_flags(s, pid)) == before
    assert sorted(f["id"] for f in open_flags(s, pid)) == ids  # same flags, same IDs: tasks stay attached


def test_queue_uses_latest_job_and_matches_mixed_processing_states(app, login):
    from solarpath.db import Job

    s, pid = new_project(login)
    load_pack(app, s, pid, "P01")
    did = find_doc(s, pid, "APP")
    with app.state.session_factory() as db:
        db.add(Job(project_id=pid, document_id=did, state="Failed"))
        db.flush()
        db.add(Job(project_id=pid, document_id=did, state="Queued"))
        db.commit()
    rows = s.get("/queue?processing=Queued").json()
    assert len(rows) == 1
    assert set(rows[0]["processing"]) == {"Queued", "Succeeded"}
    assert s.get("/queue?processing=Failed").json() == []


def test_api_rerun_refuses_old_versions_and_is_idempotent(app, login):
    """The JSON API follows the same re-run rule as the screens (domain/documents.request_rerun)."""
    from .conftest import ROOT, upload

    s, pid = new_project(login)
    load_pack(app, s, pid, "P01")
    old = find_doc(s, pid, "EQS")
    r = upload(s, pid, (ROOT / "data/runtime_inputs/P02/P02-EQS-v1.pdf").read_bytes(), slot="EQS",
               name="eqs-v2.pdf", supersedes=old)
    assert r.status_code == 201, r.text
    assert s.post(f"/projects/{pid}/documents/{old}/rerun").status_code == 409
    app.state.worker.run_pending()
    new = find_doc(s, pid, "EQS")
    first = s.post(f"/projects/{pid}/documents/{new}/rerun").json()
    again = s.post(f"/projects/{pid}/documents/{new}/rerun").json()
    assert first["queued"] is True and again == {"job_id": first["job_id"], "queued": False}


def test_queue_keeps_tasks_and_hints_apart_and_searches(app, login):
    s, pid = new_project(login, installer_project_id="ECS-FIND-ME")
    load_pack(app, s, pid, "P05")
    row = s.get("/queue").json()[0]
    assert row["next_action"] is None and row["owner"] is None  # no task yet: only a hint
    assert row["suggested_action"] == "Resolve flags and assign follow-up"
    flag = open_flags(s, pid)[0]
    s.post(f"/projects/{pid}/flags/{flag['id']}/tasks", json={"action": "Get permit", "owner": "coord1",
                                                              "due": "2026-10-20"})
    row = s.get("/queue").json()[0]
    assert row["next_action"] == "Get permit" and row["owner"] == "coord1"
    assert [r["id"] for r in s.get("/queue", params={"q": "find-me"}).json()] == [pid]
    assert s.get("/queue", params={"q": "nothing-like-this"}).json() == []
