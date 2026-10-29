"""TC-11, TC-12, TC-13 (FR-11 to FR-13): rule pack RP-1.0 against the oracle's expected flags.

Only the dev and validation splits are used. The oracle supplies the expected flags; the rule
engine never sees it. Observations are accepted by the reviewer first, as the oracle assumes.
"""
import pytest
import yaml

from .conftest import (
    DEV_VAL,
    ORACLE,
    ROOT,
    flag_key,
    load_pack,
    new_project,
    open_flags,
    review_all,
)


def expected(proj):
    flags = ORACLE[proj]["expected_flags"]
    return sorted(((f["rule"], f["severity"], f["field"], sorted(f["docs"]), f.get("status")) for f in flags), key=str)


@pytest.mark.parametrize("proj", DEV_VAL)
def test_flags_equal_the_oracle_on_dev_and_validation(app, login, proj):
    s, pid = new_project(login)
    load_pack(app, s, pid, proj)
    review_all(login("rev1"), pid)
    got = sorted((flag_key(f) for f in open_flags(s, pid)), key=str)
    assert got == expected(proj)


@pytest.mark.parametrize("proj,state", [(p, ORACLE[p]["expected_readiness"]) for p in DEV_VAL])
def test_derived_state_matches_expected_readiness(app, login, proj, state):
    s, pid = new_project(login)
    load_pack(app, s, pid, proj)
    rev = login("rev1")
    review_all(rev, pid)
    got = rev.get(f"/projects/{pid}/readiness").json()["state"]
    want = {"EligibleAfterReview": {"Eligible"}, "EligibleAfterConfirmation": {"UnderReview"},
            "Blocked": {"Blocked"}, "OutOfScope": {"OutOfScope"}}[state]
    assert got in want, (proj, got, state)
    assert got != "Accepted"


def test_rule_pack_file_is_packaged_unchanged():
    a = (ROOT / "registers/rule_pack/RP-1.0.yaml").read_text()
    b = (ROOT / "src/solarpath/rulepack/RP-1.0.yaml").read_text()
    assert a == b
    assert yaml.safe_load(a)["id"] == "RP-1.0"


# ------------------------------------------------------------------ TC-11
def test_out_of_scope_and_unresolved_are_never_pass(app, login):
    s, pid = new_project(login, jurisdiction="Unincorporated Palm Beach County")
    load_pack(app, s, pid, "P01")
    rev = login("rev1")
    review_all(rev, pid)
    flags = open_flags(s, pid)
    assert [(f["rule_id"], f["severity"], f["field"]) for f in flags] == [("R-01", "OutOfScope", "jurisdiction")]
    assert rev.get(f"/projects/{pid}/readiness").json()["state"] == "OutOfScope"


def test_unknown_context_is_unresolved_and_collecting(app, login):
    s, pid = new_project(login, utility="")
    load_pack(app, s, pid, "P01")
    info = login("rev1").get(f"/projects/{pid}/readiness").json()
    assert info["state"] == "Collecting"
    assert any(f["rule_id"] == "R-01" and f["severity"] == "Unresolved" for f in s.get(f"/projects/{pid}/flags").json())


def test_storage_flag_true_is_out_of_scope(app, login):
    s, pid = new_project(login, storage=True)
    load_pack(app, s, pid, "P01")
    assert any(f["rule_id"] == "R-01" and f["severity"] == "OutOfScope" for f in open_flags(s, pid))


# ------------------------------------------------------------------ TC-12: interpretation rules never block
def test_r14_sts_not_approved_is_needs_confirmation_never_blocking(app, login):
    import sys

    sys.path.insert(0, str(ROOT / "data/generator"))
    import gen

    from .conftest import upload

    spec = {"family": "F1", "split": "dev", "layout": "L1", "inverter": "micro", "overrides": {}}
    rec, _ = gen.build_record("T92", spec, 6, 99002)
    rec["inspection_sts_status"] = "Pending"
    pdf = gen.render("PMT", rec, "L1", "T92-PMT-v1", 99002, "1.0.0", {"APP", "EQS", "SLD", "PMT"})
    s, pid = new_project(login)
    upload(s, pid, pdf, slot="PMT")
    app.state.worker.run_pending()
    review_all(login("rev1"), pid)
    r14 = [f for f in open_flags(s, pid) if f["rule_id"] == "R-14"]
    assert len(r14) == 1 and r14[0]["severity"] == "NeedsConfirmation"
    assert not any(f["rule_id"] in ("R-06", "R-14") and f["severity"] == "Blocking" for f in open_flags(s, pid))


def test_tier1_boundary_gross_power_rating_is_not_rounded(app, login):
    # P03: 11,745 W DC -> GPR 9.98325 kW (<= 10): in scope. P23: 29 x 430 W -> 10.5995 kW: out of scope.
    s, pid = new_project(login)
    load_pack(app, s, pid, "P03")
    review_all(login("rev1"), pid)
    assert not any(f["rule_id"] == "R-05" for f in open_flags(s, pid))


# ------------------------------------------------------------------ TC-13
@pytest.mark.parametrize("proj", ["P01", "P02", "P03"])
def test_complete_packages_have_no_conflicts(app, login, proj):
    s, pid = new_project(login)
    load_pack(app, s, pid, proj)
    review_all(login("rev1"), pid)
    assert [f for f in open_flags(s, pid) if f["rule_id"] == "R-11"] == []


@pytest.mark.parametrize("proj,field,docs", [("P09", "service_address", ["APP", "PMT"]),
                                              ("P10", "account_alias", ["APP", "HND"])])
def test_conflict_flag_links_both_sources_and_picks_no_winner(app, login, proj, field, docs):
    s, pid = new_project(login)
    load_pack(app, s, pid, proj)
    review_all(login("rev1"), pid)
    conflicts = [f for f in open_flags(s, pid) if f["rule_id"] == "R-11"]
    assert len(conflicts) == 1 and conflicts[0]["field"] == field and sorted(conflicts[0]["docs"]) == docs
    assert "winner" not in conflicts[0] and len(conflicts[0]["sources"]) >= 2
    values = {x["value"] for x in conflicts[0]["sources"]}
    assert len(values) == 2  # both values are kept, side by side



def test_no_value_flags_while_documents_are_still_being_read(app, login):
    """BUG-16 regression: value-based flags used to appear before extraction finished."""
    from .conftest import MANIFEST, upload

    s, pid = new_project(login)
    for row in MANIFEST:
        if row["project"] == "P09" and row["arrival"] == "base" and row["slot"] != "CLR":
            upload(s, pid, (ROOT / "data" / row["filename"]).read_bytes(), slot=row["slot"],
                   name=row["filename"].split("/")[-1])
    assert open_flags(s, pid) == []  # jobs queued, worker not run yet
    assert s.get(f"/projects/{pid}/readiness").json()["state"] == "Processing"
    app.state.worker.run_pending()
    review_all(login("rev1"), pid)
    assert [f["rule_id"] for f in open_flags(s, pid)] == ["R-11"]


@pytest.mark.parametrize("stated,flagged", [("8.000", False), ("8.010", False), ("8.011", True), ("8.500", True),
                                            ("7.989", True)])
def test_r04_tolerance_boundary_is_0_01_kw(stated, flagged):
    """Found by tools/planted_bugs.py (PB-04): no pack project sits near the 0.01 kW boundary."""
    from types import SimpleNamespace

    from solarpath.domain import rules
    from solarpath.domain.facts import Fact, Facts

    def fact(slot, field, norm):
        return Fact(slot, 1, field, 1, "Present", norm, norm, "Ok", "Accepted", 1, True, norm)

    docs = {s: SimpleNamespace(id=1, state="Succeeded") for s in ("APP", "EQS")}
    facts = Facts(docs, [fact("EQS", "module_count", "20"), fact("EQS", "module_w", "400"),
                         fact("APP", "dc_kw_stated", stated)], [])
    hits = [x for x in rules.r04({}, facts) if x.rule_id == "R-04"]
    assert bool(hits) is flagged
