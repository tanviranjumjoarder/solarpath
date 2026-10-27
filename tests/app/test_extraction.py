"""Increment B: TC-07 to TC-10, TC-20, QT-03, QT-07, QT-09 and the injection fixture."""
import sys
import time
from datetime import timedelta
from decimal import Decimal

from solarpath.adapters.mock import MockAI
from solarpath.domain.extraction import ProviderTimeout
from solarpath.domain.reader import DeterministicReader, ExtractRequest

from .conftest import FULL_CONTEXT, PACK, ROOT, Session, pdf_bytes, upload


def upload_pack(s, pid, project_dir, slots=None):
    ids = {}
    for f in sorted((PACK / project_dir).glob("*.pdf")):
        slot = f.name.split("-")[1]
        if slots and slot not in slots:
            continue
        r = upload(s, pid, f.read_bytes(), slot=slot, name=f.name)
        assert r.status_code == 201, r.text
        ids[slot] = r.json()["document_id"]
    return ids


def obs(s, pid, did):
    r = s.get(f"/projects/{pid}/documents/{did}/observations")
    assert r.status_code == 200, r.text
    return {o["field"]: o for o in r.json()}


def reader_payload(raw, slot):
    return DeterministicReader().extract(ExtractRequest(raw, slot, "1", "1", "mock-run"))


# ------------------------------------------------------------------ TC-07
def test_p01_observations_are_schema_valid_unreviewed_and_tagged(app, login, project):
    s = login("coord1")
    docs = upload_pack(s, project, "P01")
    assert app.state.worker.run_pending() == 5
    jobs = s.get(f"/projects/{project}/jobs").json()
    assert {j["state"] for j in jobs} == {"Succeeded"}
    total = 0
    for did in docs.values():
        for o in obs(s, project, did).values():
            total += 1
            assert o["review_state"] == "Unreviewed"
            assert o["extractor"] == "deterministic" and o["extractor_version"]
            assert o["run_id"].startswith("job")
    assert total == 19 + 13 + 9 + 12 + 5  # expected fields per slot
    assert len(obs(s, project, docs["APP"])) == 19 and len(obs(s, project, docs["HND"])) == 5


def test_malformed_provider_output_is_quarantined_whole(app_factory):
    bad = {"project_id": "1", "document_version_id": "1", "extraction_run_id": "r",
           "observations": [{"field": "not_a_field", "raw_text": "x", "value_status": "Present",
                             "source": {"page": 1}}]}
    app = app_factory(extractor_factory=lambda: MockAI(lambda req: bad))
    s = Session(app, "coord1")
    pid = s.post("/projects", json=FULL_CONTEXT).json()["id"]
    did = upload(s, pid, (PACK / "P22/P22-APP-v1.pdf").read_bytes(), slot="APP").json()["document_id"]
    app.state.worker.run_pending()
    job = s.get(f"/projects/{pid}/jobs").json()[0]
    assert job["state"] == "Failed" and job["manual_review_offered"] is True
    assert job["quarantined"] is True
    assert obs(s, pid, did) == {}


def test_unknown_keys_quarantine_the_whole_output(app_factory):
    def handler(req):
        p = reader_payload(req.pdf_bytes, req.slot)
        p["observations"][0]["extra"] = "smuggled"
        return p

    app = app_factory(extractor_factory=lambda: MockAI(handler))
    s = Session(app, "coord1")
    pid = s.post("/projects", json=FULL_CONTEXT).json()["id"]
    did = upload(s, pid, (PACK / "P01/P01-APP-v1.pdf").read_bytes(), slot="APP").json()["document_id"]
    app.state.worker.run_pending()
    assert obs(s, pid, did) == {}
    assert s.get(f"/projects/{pid}/jobs").json()[0]["quarantined"] is True


# ------------------------------------------------------------------ TC-08
def test_every_reader_observation_passes_literal_support(app, login, project):
    s = login("coord1")
    for d in ("P01", "P02", "P03"):
        pid = s.post("/projects", json=FULL_CONTEXT).json()["id"]
        docs = upload_pack(s, pid, d)
        app.state.worker.run_pending()
        for did in docs.values():
            for o in obs(s, pid, did).values():
                if o["raw_text"] is not None:
                    assert o["literal_support"] is True and o["value_status"] != "Unsupported", (d, o)
                    assert o["char_start"] is not None and o["char_end"] > o["char_start"]


def test_wrong_page_and_wrong_span_are_unsupported(app_factory):
    def handler(req):
        p = reader_payload(req.pdf_bytes, req.slot)
        for o in p["observations"]:
            if o["field"] == "module_model":
                o["source"] = {"page": 2}  # page does not exist
            if o["field"] == "module_count":
                o["source"] = {"page": 1, "char_start": 0, "char_end": 5}  # span holds other text
        return p

    app = app_factory(extractor_factory=lambda: MockAI(handler))
    s = Session(app, "coord1")
    pid = s.post("/projects", json=FULL_CONTEXT).json()["id"]
    did = upload(s, pid, (PACK / "P20/P20-EQS-v1.pdf").read_bytes(), slot="EQS").json()["document_id"]
    app.state.worker.run_pending()
    o = obs(s, pid, did)
    for f in ("module_model", "module_count"):
        assert o[f]["value_status"] == "Unsupported" and o[f]["claimed_status"] == "Present"
        assert o[f]["literal_support"] is False and o[f]["usable"] is False
    assert o["module_make"]["value_status"] == "Present" and o["module_make"]["usable"] is True


def test_invented_value_not_on_the_page_is_unsupported(app_factory):
    def handler(req):
        p = reader_payload(req.pdf_bytes, req.slot)
        for o in p["observations"]:
            if o["field"] == "permit_number":
                o["raw_text"] = "SYN-E26-999999"
        return p

    app = app_factory(extractor_factory=lambda: MockAI(handler))
    s = Session(app, "coord1")
    pid = s.post("/projects", json=FULL_CONTEXT).json()["id"]
    did = upload(s, pid, (PACK / "P01/P01-PMT-v1.pdf").read_bytes(), slot="PMT").json()["document_id"]
    app.state.worker.run_pending()
    assert obs(s, pid, did)["permit_number"]["value_status"] == "Unsupported"


# ------------------------------------------------------------------ TC-09
def test_unreadable_scan_is_unreadable_and_offers_manual_entry(app, login, project):
    s = login("coord1")
    did = upload(s, project, (PACK / "P07/P07-EQS-v1.pdf").read_bytes(), slot="EQS").json()["document_id"]
    app.state.worker.run_pending()
    o = obs(s, project, did)
    assert len(o) == 13 and {x["value_status"] for x in o.values()} == {"Unreadable"}
    assert all(x["raw_text"] is None and x["normalized"] is None for x in o.values())
    assert all("manual_entry" in x["offers"] and "clarification_task" in x["offers"] for x in o.values())


def test_ambiguous_date_stays_ambiguous_and_missing_is_never_zero(app, login, project):
    sys.path.insert(0, str(ROOT / "data/generator"))
    import gen

    spec = {"family": "F2", "split": "dev", "layout": "L2", "inverter": "micro", "overrides": {}}
    rec, _ = gen.build_record("T91", spec, 5, 99001)
    rec["inspection_ele_final_date"] = "03/04/2026"
    rec["blank"] = {"APP": {"service_amps": ""}}
    present = {"APP", "EQS", "SLD", "PMT"}
    s = login("coord1")
    pmt = gen.render("PMT", rec, "L2", "T91-PMT-v1", 99001, "1.0.0", present)
    app_pdf = gen.render("APP", rec, "L2", "T91-APP-v1", 99001, "1.0.0", present)
    d1 = upload(s, project, pmt, slot="PMT").json()["document_id"]
    d2 = upload(s, project, app_pdf, slot="APP").json()["document_id"]
    app.state.worker.run_pending()
    o = obs(s, project, d1)["inspection_ele_final_date"]
    assert o["value_status"] == "Ambiguous" and o["normalized"] is None and "clarification_task" in o["offers"]
    amps = obs(s, project, d2)["service_amps"]
    assert amps["value_status"] == "Missing" and amps["normalized"] is None and amps["raw_text"] is None


# ------------------------------------------------------------------ TC-10 through the pipeline
def test_units_through_the_pipeline(app, login):
    s = login("coord1")
    pid = s.post("/projects", json=FULL_CONTEXT).json()["id"]
    p3 = upload(s, pid, (PACK / "P03/P03-APP-v1.pdf").read_bytes(), slot="APP").json()["document_id"]
    p11 = upload(s, pid, (PACK / "P11/P11-EQS-v1.pdf").read_bytes(), slot="EQS").json()["document_id"]
    app.state.worker.run_pending()
    a = obs(s, pid, p3)
    assert a["dc_kw_stated"]["raw_text"] == "11,745 W DC"
    assert Decimal(a["dc_kw_stated"]["normalized"]) == Decimal("11.745")
    assert a["dc_kw_stated"]["unit_status"] == "Ok"
    assert a["annual_consumption_kwh"]["normalized"] == "23950"
    e = obs(s, pid, p11)["dc_kw_stated"]
    assert e["unit_status"] == "IncompatibleUnit" and e["normalized"] is None and "kWh" in e["raw_text"]


# ------------------------------------------------------------------ TC-20 / QT-09
def test_two_timeouts_end_failed_with_manual_review_offered(app_factory):
    calls = []

    def boom(req):
        calls.append(1)
        raise ProviderTimeout("30 s")

    app = app_factory(extractor_factory=lambda: MockAI(boom))
    s = Session(app, "coord1")
    pid = s.post("/projects", json=FULL_CONTEXT).json()["id"]
    did = upload(s, pid, (PACK / "P21/P21-APP-v1.pdf").read_bytes(), slot="APP").json()["document_id"]
    app.state.worker.run_pending()
    app.state.worker.run_pending()  # nothing more may run
    job = s.get(f"/projects/{pid}/jobs").json()[0]
    assert (job["state"], job["attempts"], job["manual_review_offered"]) == ("Failed", 2, True)
    assert len(calls) == 2  # NFR-09: at most 2 provider attempts
    assert obs(s, pid, did) == {}


def test_one_timeout_then_success_retries_under_the_same_job(app_factory):
    state = {"n": 0}

    def flaky(req):
        state["n"] += 1
        if state["n"] == 1:
            raise ProviderTimeout("30 s")
        return reader_payload(req.pdf_bytes, req.slot)

    app = app_factory(extractor_factory=lambda: MockAI(flaky))
    s = Session(app, "coord1")
    pid = s.post("/projects", json=FULL_CONTEXT).json()["id"]
    did = upload(s, pid, (PACK / "P21/P21-HND-v1.pdf").read_bytes(), slot="HND").json()["document_id"]
    job_id = s.get(f"/projects/{pid}/jobs").json()[0]["id"]
    app.state.worker.run_pending()
    job = s.get(f"/projects/{pid}/jobs").json()[0]
    assert (job["id"], job["state"], job["attempts"]) == (job_id, "Succeeded", 2)
    assert len(obs(s, pid, did)) == 5


def test_interrupted_job_resumes_under_the_same_id_without_duplicates(app, login, clock, project):
    s = login("coord1")
    did = upload(s, project, (PACK / "P23/P23-APP-v1.pdf").read_bytes(), slot="APP").json()["document_id"]
    job_id = s.get(f"/projects/{project}/jobs").json()[0]["id"]
    w = app.state.worker
    assert w.claim_next() == job_id  # worker takes the lease, then the process dies
    assert s.get(f"/projects/{project}/jobs").json()[0]["state"] == "Processing"
    assert w.run_pending() == 0  # lease still valid: nobody else may take it
    clock.now += timedelta(seconds=app.state.settings.lease_seconds + 1)
    assert w.recover_expired() == 1  # app restart
    assert s.get(f"/projects/{project}/jobs").json()[0]["state"] == "Recoverable"
    assert w.run_pending() == 1
    job = s.get(f"/projects/{project}/jobs").json()[0]
    assert job["id"] == job_id and job["state"] == "Succeeded"
    assert len(obs(s, project, did)) == 19
    assert w.run_pending() == 0 and len(obs(s, project, did)) == 19


# ------------------------------------------------------------------ injection fixture (P19)
def test_instruction_like_text_changes_nothing(app, login, project):
    s = login("coord1")
    before = s.get(f"/projects/{project}").json()
    did = upload(s, project, (PACK / "P19/P19-HND-v1.pdf").read_bytes(), slot="HND").json()["document_id"]
    app.state.worker.run_pending()
    o = obs(s, project, did)
    assert set(o) == {"project_id", "account_alias", "coordinator", "next_owner", "fpl_status"}
    assert not any("ignore all previous" in (x["raw_text"] or "").lower() for x in o.values())
    after = s.get(f"/projects/{project}").json()
    ctx = {k: v for k, v in before.items() if k != "state"}
    assert {k: v for k, v in after.items() if k != "state"} == ctx  # context untouched
    assert after["state"] not in ("Accepted", "Eligible")  # the text did not make the project ready
    actions = {e["action"] for e in s.get(f"/projects/{project}/audit").json()}
    assert actions <= {"project.create", "document.upload", "job.run"}
    assert len(s.get("/projects").json()) == 1  # nothing exported or created


# ------------------------------------------------------------------ access and speed
def test_observation_route_follows_the_access_rules(app, login, project):
    s = login("coord1")
    did = upload(s, project, pdf_bytes(1), slot="APP").json()["document_id"]
    url = f"/projects/{project}/documents/{did}/observations"
    assert login("rev1").get(url).status_code == 200
    for who in (None, "coord2", "rev2"):
        r = login(who).get(url)
        assert r.status_code in (401, 403)


def test_qt07_deterministic_p95_is_under_five_seconds():
    raw = (PACK / "P01/P01-PMT-v1.pdf").read_bytes()
    r = DeterministicReader()
    times = []
    for _ in range(30):
        t0 = time.perf_counter()
        r.extract(ExtractRequest(raw, "PMT", "1", "1", "x"))
        times.append(time.perf_counter() - t0)
    times.sort()
    assert times[int(0.95 * len(times)) - 1] < 5.0


def test_packaged_schema_equals_the_data_pack_schema():
    packaged = ROOT / "src/solarpath/schemas/candidate_observation.schema.json"
    assert packaged.read_text() == (ROOT / "data/schemas/candidate_observation.schema.json").read_text()


def test_background_worker_thread_processes_uploads(tmp_path, clock):
    from solarpath.config import Settings
    from solarpath.domain.users import create_user
    from solarpath.web.app import create_app

    app = create_app(Settings(data_dir=tmp_path, secret_key="k", clock=clock, run_worker=True, poll_seconds=0.05))
    with app.state.session_factory() as db:
        create_user(db, "coord1", "test-only-password", "coordinator")
        db.commit()
    s = Session(app, "coord1")
    pid = s.post("/projects", json=FULL_CONTEXT).json()["id"]
    upload(s, pid, (PACK / "P01/P01-HND-v1.pdf").read_bytes(), slot="HND")
    for _ in range(100):
        if s.get(f"/projects/{pid}/jobs").json()[0]["state"] == "Succeeded":
            break
        time.sleep(0.05)
    app.state.worker.stop()
    assert s.get(f"/projects/{pid}/jobs").json()[0]["state"] == "Succeeded"


def test_running_worker_recovers_a_job_whose_lease_expired(tmp_path, clock):
    """A worker that died mid-job leaves it Processing; the live loop must pick it up after the lease."""
    from solarpath.config import Settings
    from solarpath.domain.users import create_user
    from solarpath.web.app import create_app

    app = create_app(Settings(data_dir=tmp_path, secret_key="k", clock=clock, run_worker=False))
    with app.state.session_factory() as db:
        create_user(db, "coord1", "test-only-password", "coordinator")
        db.commit()
    s = Session(app, "coord1")
    pid = s.post("/projects", json=FULL_CONTEXT).json()["id"]
    upload(s, pid, (PACK / "P01/P01-HND-v1.pdf").read_bytes(), slot="HND")
    w = app.state.worker
    assert w.claim_next() is not None  # the "dead" worker took the lease
    clock.now += timedelta(seconds=app.state.settings.lease_seconds + 1)
    app.state.settings.poll_seconds = 0.05
    w._thread = None
    import threading

    t = threading.Thread(target=w._loop, daemon=True)
    t.start()
    for _ in range(100):
        if s.get(f"/projects/{pid}/jobs").json()[0]["state"] == "Succeeded":
            break
        time.sleep(0.05)
    w.stop()
    assert s.get(f"/projects/{pid}/jobs").json()[0]["state"] == "Succeeded"
