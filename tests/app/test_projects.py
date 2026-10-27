"""TC-01 (FR-01): project context and the Collecting rule."""
import pytest

from .conftest import FULL_CONTEXT


def test_full_context_is_kept_and_leaves_collecting(login):
    s = login("coord1")
    r = s.post("/projects", json={**FULL_CONTEXT, "members": ["rev1"]})
    assert r.status_code == 201
    body = s.get(f"/projects/{r.json()['id']}").json()
    for k, v in FULL_CONTEXT.items():
        assert body[k] == v
    assert sorted(body["members"]) == ["coord1", "rev1"]
    # SM-01: context complete leaves Collecting; with no evidence yet the rules (R-02) block it
    assert body["state"] == "Blocked"


@pytest.mark.parametrize("missing", ["jurisdiction", "utility", "checkpoint"])
def test_missing_context_stays_collecting(login, missing):
    s = login("coord1")
    ctx = {**FULL_CONTEXT, missing: ""}
    r = s.post("/projects", json=ctx)
    assert r.status_code == 201
    body = s.get(f"/projects/{r.json()['id']}").json()
    assert body["state"] == "Collecting"
    assert missing in body["missing_context"]


def test_boca_raton_mailing_address_is_not_jurisdiction(login):
    # P24 pattern: a Boca Raton mailing address must not be read as City jurisdiction.
    s = login("coord1")
    ctx = {**FULL_CONTEXT, "jurisdiction": "", "service_address": "5 Palm Rd, Boca Raton, FL 33496"}
    pid = s.post("/projects", json=ctx).json()["id"]
    body = s.get(f"/projects/{pid}").json()
    assert body["jurisdiction"] == ""
    assert body["state"] == "Collecting"


def test_completing_context_moves_to_processing_and_no_check_passes_before(login):
    s = login("coord1")
    pid = s.post("/projects", json={**FULL_CONTEXT, "utility": ""}).json()["id"]
    assert s.get(f"/projects/{pid}").json()["state"] == "Collecting"
    r = s.patch(f"/projects/{pid}", json={"utility": "Florida Power & Light (FPL)"})
    assert r.status_code == 200
    assert s.get(f"/projects/{pid}").json()["state"] == "Blocked"  # left Collecting; R-02 has nothing to pass


def test_unknown_member_rejected(login):
    r = login("coord1").post("/projects", json={**FULL_CONTEXT, "members": ["nobody"]})
    assert r.status_code == 422


def test_only_coordinator_creates_projects(login):
    assert login("rev1").post("/projects", json=FULL_CONTEXT).status_code == 403
