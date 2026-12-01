"""EV-03 model consistency, EV-04 requirements consistency, EV-05 rule-source quotes.

These are analysis checks on the specification artifacts; they do not test an
application (none exists in Assignment 1).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
REQ = yaml.safe_load((ROOT / "registers/requirements.yaml").read_text())
RP = yaml.safe_load((ROOT / "registers/rule_pack/RP-1.0.yaml").read_text())
SRC = yaml.safe_load((ROOT / "registers/source_register.yaml").read_text())
DIA = yaml.safe_load((ROOT / "models/diagrams.yaml").read_text())
ORACLE = {p.stem: json.loads(p.read_text()) for p in (ROOT / "data/oracle").glob("P*.json")}
FR = {r["id"]: r for r in REQ["functional"]}
NFR = {r["id"]: r for r in REQ["nonfunctional"]}
DIAG = {d["id"]: d for d in DIA["diagrams"]}
UC = {u["id"]: u for u in REQ["use_cases"]}
RULES = {r["id"]: r for r in RP["rules"]} | {r["id"]: r for r in RP["inactive"]}


# ------------------------------------------------------------------ EV-04 requirements
def test_ids_are_unique_and_sequential():
    ids = [r["id"] for sec in ("functional", "nonfunctional", "user_requirements", "ai_requirements",
                               "constraints", "assumptions", "open_questions", "risks", "scenarios", "goals")
           for r in REQ[sec]]
    assert len(ids) == len(set(ids))
    assert list(FR) == [f"FR-{i:02d}" for i in range(1, 26)]
    assert list(NFR) == [f"NFR-{i:02d}" for i in range(1, 19)]


def test_every_fr_is_complete_and_traceable():
    goals = {g["id"] for g in REQ["goals"]}
    scen = {s["id"] for s in REQ["scenarios"]}
    for rid, r in FR.items():
        n = rid.split("-")[1]
        assert r["statement"].strip() and r["question"].strip().endswith("?"), rid
        assert r["evidence"].startswith(f"TC-{n}:"), rid
        assert r["priority"] in ("Must", "Should", "Could"), rid
        assert r["source"].strip(), rid
        assert r["goal"] in goals and r["uc"] in UC, rid
        assert r["increment"] in "ABCD", rid
        assert set(r["scenario"]) <= scen, rid
        for m in r["models"]:
            assert m in DIAG, (rid, m)


def test_every_nfr_is_measurable_and_categorized():
    for rid, r in NFR.items():
        assert r["category"].split(" > ")[0] in ("Product", "Organizational", "External"), rid
        assert r["test"] == f"QT-{rid.split('-')[1]}", rid
        assert re.search(r"\d", r["requirement"]), f"{rid} has no measurable quantity"


def test_nfr_covers_assignment_quality_list():
    text = " ".join(r["category"] + " " + r["requirement"] for r in NFR.values()).lower()
    for term in ["privacy", "security", "traceab", "review", "readab", "time", "genai", "human authority"]:
        assert term in text, term


def test_every_must_fr_is_built_in_an_increment_and_tested():
    done = " ".join(i["done"] for i in REQ["increments"])
    for rid in FR:
        n = rid.split("-")[1]
        assert f"TC-{n}" in done or f"TC-{int(n) - 1:02d} to" in done or _in_range(rid, done), rid


def _in_range(rid: str, done: str) -> bool:
    n = int(rid.split("-")[1])
    for a, b in re.findall(r"TC-(\d+) to TC-(\d+)", done):
        if int(a) <= n <= int(b):
            return True
    return False


def test_user_and_ai_requirements_reference_real_frs():
    for u in REQ["user_requirements"]:
        assert set(u["frs"]) <= set(FR), u["id"]
    covered = {f for u in REQ["user_requirements"] for f in u["frs"]}
    assert len(covered) >= 20
    assert len(REQ["ai_requirements"]) >= 8
    scopes = " ".join(a["scope"] for a in REQ["ai_requirements"]).lower()
    for s in ["context", "capabilit", "control", "change"]:
        assert s in scopes


def test_scenario_tests_exist():
    tcs = {f"TC-{rid.split('-')[1]}" for rid in FR}
    for s in REQ["scenarios"]:
        assert set(s["tests"]) <= tcs, s["id"]


def test_rule_references_in_requirements_exist():
    text = yaml.safe_dump(REQ)
    for rid in set(re.findall(r"\bR-(?:\d{2}|X1)\b", text)):
        assert rid in RULES, rid


def test_fixture_claims_match_the_oracle():
    """FR-11/FR-12/FR-13 name specific fixtures and rules; the oracle must agree."""
    def rules(pid):
        return {f["rule"] for f in ORACLE[pid]["expected_flags"]}
    assert "R-02" in rules("P05")
    assert rules("P06") == {"R-08", "R-09"}
    assert "R-08" in rules("P20") and "R-07" in rules("P21")
    assert "R-01" in rules("P24") and "R-05" in rules("P23") and "R-06" in rules("P22")
    for pid in ("P09", "P10", "P12"):
        assert "R-11" in rules(pid)
    for pid in ("P01", "P02", "P03", "P04"):
        assert not ORACLE[pid]["expected_flags"]
    assert ORACLE["P12"]["gold_record"]["gross_power_rating_kw_ac"] == "6.8000"
    assert ORACLE["P23"]["gold_record"]["gross_power_rating_kw_ac"] == "10.5995"


def test_sources_cited_by_rules_are_registered():
    reg = {s["id"] for s in SRC["sources"]}
    for r in RULES.values():
        for s in r.get("sources", []):
            assert s in reg, (r["id"], s)


# ------------------------------------------------------------------ EV-05 quotes
def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("’", "'")).strip().lower()


CACHE = ROOT / "sources_cache" / "md"
MD = {"W01": "W01_fpl_netmetering.md", "W02": "W02_fpl_guidelines.md", "W03": "W03_fpl_tier1.md",
      "W04": "W04_boca_solar_checklist.md", "W05": "W05_boca_pv_checklist.md", "W08": "W08_rule_text.md"}


@pytest.mark.skipif(not CACHE.exists(), reason="retrieved sources are not redistributed; run tools/fetch_sources.sh")
def test_every_rule_quote_occurs_in_its_retrieved_source():
    quotes = [r["quote"] for r in RP["rules"] if "quote" in r] + [q for r in RP["inactive"] for q in r["quotes"]]
    assert len(quotes) >= 9
    for q in quotes:
        text = _norm((CACHE / MD[q["source"]]).read_text())
        assert _norm(q["text"]) in text, q


@pytest.mark.skipif(not (ROOT / "sources_cache").exists(), reason="retrieved sources not present")
def test_source_hashes_match_retrieved_files():
    import hashlib
    for s in SRC["sources"]:
        if "cache" in s and "sha256" in s:
            b = (ROOT / s["cache"]).read_bytes()
            assert hashlib.sha256(b).hexdigest() == s["sha256"], s["id"]


# ------------------------------------------------------------------ EV-03 models
MODELS = ROOT / "models"


def test_every_registered_diagram_has_source_and_rendered_svg():
    for d in DIA["diagrams"]:
        src = MODELS / d["file"]
        assert src.exists(), d["id"]
        assert f"@startuml {d['id']}" in src.read_text(), d["id"]
        svg = MODELS / "exports" / f"{d['id']}.svg"
        assert svg.exists(), d["id"]
        assert "Syntax Error" not in svg.read_text(errors="ignore"), d["id"]


def test_twelve_uml_types_plus_context():
    types = {d["type"].split(" (")[0] for d in DIA["diagrams"]}
    uml = types - {"Context view"}
    assert len(uml) == 12, uml
    for t in ["Use case", "Class", "Object", "Component", "Deployment", "Sequence", "Activity", "State machine"]:
        assert t in uml, t


def _participants(text: str) -> list[str]:
    kinds = r"(?:actor|participant|database|control|boundary|entity)"
    return re.findall(rf'^\s*{kinds}\s+"?([^"<]+?)"?\s+(?:as\s+\w+\s*)?(?:<<\w+>>)?\s*$',
                      text, re.M)


def test_sequences_have_at_most_five_lifelines_and_map_to_components():
    cmp_text = (MODELS / "CMP-01_components.puml").read_text()
    uc_text = (MODELS / "UC-01_use_cases.puml").read_text()
    for d in DIA["diagrams"]:
        if d["type"] != "Sequence":
            continue
        parts = _participants((MODELS / d["file"]).read_text())
        assert 3 <= len(parts) <= 5, (d["id"], parts)
        for p in parts:
            key = p.strip().replace("\n", "\\n")
            assert key in DIA["lifelines"], (d["id"], key)
            target = DIA["lifelines"][key]
            if "actor" in target:
                assert f"actor {target['actor']}" in uc_text
            else:
                comps = target["component"] if isinstance(target["component"], list) else [target["component"]]
                for c in comps:
                    assert c in cmp_text, (d["id"], c)


def test_states_implied_by_sequences_exist_in_state_machines():
    sm = (MODELS / "SM-01_project_readiness.puml").read_text() + (MODELS / "SM-02_document_version.puml").read_text()
    for d in DIA["diagrams"]:
        for s in d.get("implies_states", []):
            assert re.search(rf"\b{s}\b", sm), (d["id"], s)


def test_object_diagram_instances_exist_in_class_model():
    cls = (MODELS / "CLS-01_domain.puml").read_text() + (MODELS / "CLS-02_domain_coordination.puml").read_text()
    obj = (MODELS / "OBJ-01_p12_snapshot.puml").read_text()
    for cname in set(re.findall(r'object "\w+ : (\w+)"', obj)):
        assert re.search(rf"class {cname}\b", cls), cname


def test_object_diagram_values_match_oracle():
    obj = (MODELS / "OBJ-01_p12_snapshot.puml").read_text()
    g = ORACLE["P12"]["gold_record"]
    assert g["project_id"] in obj
    assert "normalized = 20" in obj and "normalized = 22" in obj


def test_every_diagram_requirement_exists():
    all_ids = set(FR) | set(NFR)
    for d in DIA["diagrams"]:
        assert set(d["requirements"]) <= all_ids, d["id"]


def test_every_fr_has_a_build_approach_on_a_modeled_component():
    """Buildability: each FR names how it will be built, on components that exist in CMP-01."""
    cmp_text = (MODELS / "CMP-01_components.puml").read_text()
    for rid, r in FR.items():
        assert r.get("build_how") and r.get("build_risk"), rid
        for comp in r["build_component"].split("; "):
            assert comp in cmp_text, (rid, comp)
        assert not r["build_risk"].startswith("High"), rid


def test_every_nfr_has_a_validation_question():
    """Exercise 3 practice: each NFR carries the question that validates it."""
    for rid, r in NFR.items():
        assert r.get("question", "").strip().endswith("?") or "(Already answered" in r.get("question", ""), rid


def test_baseline_version_is_consistent():
    """The file header, the metadata and the report builder must state the same baseline."""
    first = (ROOT / "registers/requirements.yaml").read_text().splitlines()[0]
    v = REQ["meta"]["baseline"]
    assert f"baseline {v} " in first, first
    assert f'"baseline": "{v}"' in (ROOT / "docs/report/build_report.py").read_text()
