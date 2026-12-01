"""tools/evaluate_realformat.py: scoring, label integrity, spending guard, and the end-to-end run when the public
documents are downloaded (they are not redistributed, so that test skips without them, like the source cache)."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import evaluate_realformat as rf  # noqa: E402

from solarpath.domain.lexicon import SLOT_FIELDS  # noqa: E402


def obs(field, raw, status="Present", page=1):
    return {"field": field, "raw_text": raw, "value_status": status, "source": {"page": page}}


def test_score_counts_correct_wrong_missing_and_lists_unlabelled_values():
    labels = [{"field": "module_count", "raw": "28", "page": 7}, {"field": "module_model", "raw": "60M-320", "page": 7},
              {"field": "dc_kw_stated", "raw": "7.84 kW", "page": 1}]
    found = [obs("module_count", "28"), obs("module_model", "60M-300"), obs("dc_kw_stated", None, "Missing"),
             obs("inverter_model", "M250", page=3)]
    sc = rf.score(found, labels)
    assert (sc["correct"], sc["wrong"], sc["missing"]) == (1, 1, 1)
    assert sc["unlabelled_values"] == [{"field": "inverter_model", "found": "M250", "page": 3}]


def test_values_compare_after_normalising_units():
    assert rf.same_value("dc_kw_stated", "7.84  kW", "7.84 kW")
    assert not rf.same_value("dc_kw_stated", "7.80 kW", "7.84 kW")


def test_labels_are_complete_and_use_fields_of_their_slot():
    spec = json.loads(rf.LABELS.read_text())
    assert [d["id"] for d in spec["documents"]] == ["RF1", "RF2", "RF3"]
    for d in spec["documents"]:
        assert d["url"].startswith("https://") and len(d["sha256"]) == 64
        allowed = set(SLOT_FIELDS[d["slot"]])
        assert {lab["field"] for lab in d["labels"]} <= allowed
        assert {e["field"] for e in d.get("reviewer_entry", [])} <= allowed


def test_live_needs_a_key(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(SystemExit):
        rf.main(["--live", "--out", str(tmp_path)])
    assert not list(tmp_path.iterdir())


@pytest.mark.skipif(not (rf.CACHE / "RF1").exists(),
                    reason="public documents not downloaded (tools/fetch_realformat.sh)")
def test_real_plan_set_reviewer_entry_raises_the_dc_arithmetic_flag(tmp_path):
    assert rf.main(["--out", str(tmp_path)]) == 0
    res = {r["id"]: r for r in json.loads((tmp_path / "realformat.json").read_text())["results"]}
    assert all(not r["score"]["unlabelled_values"] for r in res.values())  # nothing invented
    flags = [f["message"] for f in res["RF1"]["reviewer_entry"]["open_flags"] if f["rule"] == "R-04"]
    assert flags and "28 x 320 W = 8.96 kW" in flags[0] and "7.84 kW" in flags[0]
