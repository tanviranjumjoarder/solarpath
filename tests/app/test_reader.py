"""DeterministicReader against the oracle on the dev and validation splits only.

The six locked acceptance projects (P04 P08 P12 P16 P20 P24) are NOT opened here: master prompt
rule 7 forbids tuning on them. Layout L4 exists only in that split, so the prose parser is tested
on fresh records rendered by the generator with an unused project ID and seed (see test_l4_*).
"""
import csv
import json
import random
import sys

import pytest

from solarpath.domain.reader import DeterministicReader, ExtractRequest

from .conftest import ROOT

ACCEPTANCE = {"P04", "P08", "P12", "P16", "P20", "P24"}
MANIFEST = [r for r in csv.DictReader((ROOT / "data/manifest.csv").open())
            if r["project"] not in ACCEPTANCE and r["slot"] != "CLR"]
ORACLE = {p.stem: json.loads(p.read_text()) for p in (ROOT / "data/oracle").glob("P*.json")}
reader = DeterministicReader()


def ws(s):
    return " ".join((s or "").split())


def run(raw_bytes, slot):
    return reader.extract(ExtractRequest(raw_bytes, slot, "1", "1", "run-1"))


def expected_status(oracle_status):
    return {"Conflict": "Present", "IncompatibleUnit": "Present"}.get(oracle_status, oracle_status)


def compare(obs_list, oracle_fields):
    got = {o["field"]: o for o in obs_list["observations"]}
    bad = []
    for field, want in oracle_fields.items():
        o = got.get(field)
        if o is None:
            bad.append((field, "no observation"))
            continue
        if o["value_status"] != expected_status(want["status"]):
            bad.append((field, f"status {o['value_status']} != {want['status']}"))
        elif want["status"] in ("Present", "Conflict", "IncompatibleUnit") and ws(o["raw_text"]) != ws(want["raw"]):
            bad.append((field, f"raw {o['raw_text']!r} != {want['raw']!r}"))
    return bad


def test_manifest_covers_dev_and_validation_only():
    assert {r["split"] for r in MANIFEST} == {"dev", "val"}
    assert len(MANIFEST) > 80


@pytest.mark.parametrize("row", MANIFEST, ids=[r["doc_id"] for r in MANIFEST])
def test_reader_matches_oracle_on_dev_and_validation_documents(row):
    oracle_fields = ORACLE[row["project"]]["documents"][row["doc_id"]]["fields"]
    result = run((ROOT / "data" / row["filename"]).read_bytes(), row["slot"])
    assert compare(result, oracle_fields) == []


def test_reader_has_no_access_to_the_oracle():
    import solarpath.domain.reader as mod
    assert "oracle" not in open(mod.__file__).read().lower()


# ------------------------------------------------------------------ layout L4 on fresh records
def _render_l4(slot, overrides=None, blank=None):
    sys.path.insert(0, str(ROOT / "data/generator"))
    import gen  # the data pack's own generator (test-time only)

    spec = {"family": "F1", "split": "dev", "layout": "L4", "inverter": "micro", "overrides": overrides or {}}
    rec, _ = gen.build_record("T90", spec, 3, 424242)  # project ID and seed not used by the pack
    rec = dict(rec, coordinator="Jordan Vale", street_no=4321)
    if blank:
        rec["blank"] = {slot: {k: "" for k in blank}}
    present = {"APP", "EQS", "SLD", "PMT"}
    pdf = gen.render(slot, rec, "L4", f"T90-{slot}-v1", 424242, "1.0.0", present)
    vals = gen.display_values(rec, slot, "L4")
    return pdf, vals


@pytest.mark.parametrize("slot", ["APP", "EQS", "SLD", "PMT", "HND"])
def test_l4_prose_is_parsed_on_fresh_records(slot):
    pdf, vals = _render_l4(slot)
    got = {o["field"]: o for o in run(pdf, slot)["observations"]}
    for k, v in vals.items():
        if k in ("checklist", "notes"):
            continue
        if k.startswith("inspection_") and k.endswith("_date"):
            assert ws(got[k]["raw_text"]) == ws(v), k
        else:
            assert ws(got[k]["raw_text"]) == ws(v) and got[k]["value_status"] == "Present", k


def test_l4_not_provided_is_missing():
    pdf, vals = _render_l4("PMT", blank=["permit_number"])
    got = {o["field"]: o for o in run(pdf, "PMT")["observations"]}
    assert got["permit_number"]["value_status"] == "Missing" and got["permit_number"]["raw_text"] is None


def test_garbage_page_gives_missing_never_a_guess():
    from .conftest import pdf_bytes

    res = run(pdf_bytes(1), "APP")  # blank page: no text at all => Unreadable image-like page
    assert {o["value_status"] for o in res["observations"]} == {"Unreadable"}


def test_slash_date_with_both_parts_up_to_12_is_ambiguous():
    from solarpath.domain.reader import date_status

    assert date_status("03/04/2026") == "Ambiguous"
    assert date_status("06/20/2026") == "Present"
    assert date_status("2026-03-04") == "Present"
    assert date_status("March 4, 2026") == "Present"
    assert date_status("03/03/2026") == "Present"  # same either way
    random.seed(0)
