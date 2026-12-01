"""EV-01 / EV-02: validator for the synthetic evidence pack.

These tests check the *data pack*, not an application.  They prove that the
pack has the declared structure, that every intended defect is really present
in the rendered PDFs, that normal projects contain no unintended defects, that
every gold value is literally visible on its page, and that regeneration is
byte-identical (EV-02).
"""
from __future__ import annotations

import csv
import hashlib
import importlib.util
import json
import re
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

import jsonschema
import pdfplumber
import yaml

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
BANNER = "SYNTHETIC EDUCATIONAL DATA — NOT VALID FOR SUBMISSION"
MANIFEST = list(csv.DictReader((DATA / "manifest.csv").open()))
ORACLE = {p.stem: json.loads(p.read_text()) for p in sorted((DATA / "oracle").glob("P*.json"))}
SPEC = yaml.safe_load((DATA / "generator" / "projects.yaml").read_text())


def norm_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


_text_cache: dict[str, str] = {}


def page_text(rel: str, layout: str) -> str:
    """Whitespace-normalized page text; form-box layouts are read column by column."""
    key = rel
    if key not in _text_cache:
        with pdfplumber.open(DATA / rel) as pdf:
            page = pdf.pages[0]
            if layout == "L2":
                w = page.width
                parts = [page.crop((0, 0, 302, page.height)).extract_text() or "",
                         page.crop((302, 0, w, page.height)).extract_text() or ""]
                txt = "\n".join(parts)
            else:
                txt = page.extract_text() or ""
        _text_cache[key] = norm_ws(txt)
    return _text_cache[key]


def doc(pid: str, slot: str, version: int = 1) -> dict:
    return next(m for m in MANIFEST if m["project"] == pid and m["slot"] == slot and int(m["version"]) == version)


# ----------------------------------------------------------------- structure
def test_project_family_and_split_counts():
    assert len(ORACLE) == 24
    fam = Counter(o["family"] for o in ORACLE.values())
    assert fam == {f: 4 for f in ["F1", "F2", "F3", "F4", "F5", "F6"]}
    for f in fam:
        splits = Counter(o["split"] for o in ORACLE.values() if o["family"] == f)
        assert splits == {"dev": 2, "val": 1, "acc": 1}, f
    assert Counter(o["split"] for o in ORACLE.values()) == {"dev": 12, "val": 6, "acc": 6}


def test_manifest_matches_files_hashes_and_sizes():
    files = sorted(p.relative_to(DATA).as_posix() for p in (DATA / "runtime_inputs").rglob("*") if p.is_file())
    assert files == sorted(m["filename"] for m in MANIFEST)
    for m in MANIFEST:
        b = (DATA / m["filename"]).read_bytes()
        assert hashlib.sha256(b).hexdigest() == m["sha256"], m["doc_id"]
        assert len(b) == int(m["bytes"])
        assert b[:5] == b"%PDF-"


def test_document_counts():
    base = [m for m in MANIFEST if m["arrival"] == "base"]
    sup = [m for m in MANIFEST if m["arrival"] == "supplementary"]
    assert len(base) == 24 * 5 - 1          # P05 deliberately lacks its permit record
    assert len(sup) == 6
    assert len(MANIFEST) == 125


def test_every_page_carries_the_synthetic_label():
    for m in MANIFEST:
        with pdfplumber.open(DATA / m["filename"]) as pdf:
            assert len(pdf.pages) == 1
            assert BANNER in (pdf.pages[0].extract_text() or ""), m["doc_id"]


def test_ground_truth_is_outside_runtime_inputs():
    assert not list((DATA / "runtime_inputs").rglob("*.json"))
    assert not list((DATA / "runtime_inputs").rglob("*.yaml"))
    assert all(p.suffix == ".pdf" for p in (DATA / "runtime_inputs").rglob("*") if p.is_file())


def test_revisions_stay_in_their_project_and_split():
    by_id = {m["doc_id"]: m for m in MANIFEST}
    for m in MANIFEST:
        if m["supersedes"]:
            prev = by_id[m["supersedes"]]
            assert prev["project"] == m["project"] and prev["split"] == m["split"]


def test_oracle_files_match_schema():
    schema = json.loads((DATA / "schemas" / "oracle.schema.json").read_text())
    for _pid, o in ORACLE.items():
        jsonschema.validate(o, schema)


# ----------------------------------------------------------------- privacy
def test_no_real_looking_contact_details():
    for m in MANIFEST:
        t = page_text(m["filename"], m["layout"])
        for email in re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", t):
            assert email.endswith("@example.com"), (m["doc_id"], email)
        assert not re.search(r"\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}", t), m["doc_id"]
    for o in ORACLE.values():
        g = o["gold_record"]
        assert g["account_alias"].startswith("SYN-ACCT-")
        assert g["permit_number"].startswith("SYN-")


# ----------------------------------------------------------------- literal support of gold values
def test_every_present_gold_value_is_literally_on_its_page():
    checked = 0
    for _pid, o in ORACLE.items():
        for doc_id, d in o["documents"].items():
            m = next(x for x in MANIFEST if x["doc_id"] == doc_id)
            if m["layout"] == "scan":
                continue
            t = page_text(m["filename"], m["layout"])
            for key, f in d["fields"].items():
                if f["status"] in ("Missing", "Unreadable") or not f["raw"]:
                    continue
                assert norm_ws(f["raw"]) in t, (doc_id, key, f["raw"])
                checked += 1
    assert checked > 1000


# ----------------------------------------------------------------- declared defects are present
def test_P05_permit_slot_missing_then_late_arrival():
    assert not [m for m in MANIFEST if m["project"] == "P05" and m["slot"] == "PMT" and m["arrival"] == "base"]
    assert doc("P05", "PMT")["arrival"] == "supplementary"


def test_P06_blank_fields():
    f = ORACLE["P06"]["documents"]["P06-PMT-v1"]["fields"]
    assert f["permit_number"]["status"] == "Missing" and f["building_department"]["status"] == "Missing"
    assert ORACLE["P06"]["documents"]["P06-EQS-v1"]["fields"]["inverter_ul1741"]["status"] == "Missing"
    t = page_text(doc("P06", "PMT")["filename"], "L2")
    assert "SYN-E26-" not in t and "Building Department" not in t


def test_P07_scan_exposes_no_field_text():
    m = doc("P07", "EQS")
    with pdfplumber.open(DATA / m["filename"]) as pdf:
        txt = pdf.pages[0].extract_text() or ""
        assert pdf.pages[0].images, "scan must be image based"
    g = ORACLE["P07"]["gold_record"]
    for value in (g["module_model"], g["inverter_model"], str(g["module_count"])):
        assert value not in txt.replace("P07-EQS-v1", "")
    assert all(f["status"] == "Unreadable" for f in ORACLE["P07"]["documents"]["P07-EQS-v1"]["fields"].values())


def test_P08_ambiguous_date_and_clarification():
    f = ORACLE["P08"]["documents"]["P08-PMT-v1"]["fields"]["inspection_ele_final_date"]
    assert f["raw"] == "03/04/2026" and f["status"] == "Ambiguous" and f["normalized"] is None
    assert "March 4, 2026" in page_text(doc("P08", "CLR")["filename"], "L4")


def test_P09_address_conflict():
    a = ORACLE["P09"]["documents"]["P09-APP-v1"]["fields"]["service_address"]["normalized"]
    p = ORACLE["P09"]["documents"]["P09-PMT-v1"]["fields"]["service_address"]["normalized"]
    assert a != p and a.split(" ", 1)[1] == p.split(" ", 1)[1]


def test_P10_account_conflict():
    a = ORACLE["P10"]["documents"]["P10-APP-v1"]["fields"]["account_alias"]["normalized"]
    h = ORACLE["P10"]["documents"]["P10-HND-v1"]["fields"]["account_alias"]["normalized"]
    assert a != h


def test_P11_energy_unit_where_power_is_required():
    f = ORACLE["P11"]["documents"]["P11-EQS-v1"]["fields"]["dc_kw_stated"]
    assert f["raw"].endswith("kWh") and f["status"] == "IncompatibleUnit"


def test_P12_module_count_conflict_and_arithmetic():
    e = ORACLE["P12"]["documents"]["P12-EQS-v1"]["fields"]
    s = ORACLE["P12"]["documents"]["P12-SLD-v1"]["fields"]
    assert e["module_count"]["normalized"] == 20 and s["module_count"]["normalized"] == 22
    assert Decimal(22 * 400) / 1000 != Decimal(s["dc_kw_stated"]["normalized"])
    assert ORACLE["P12"]["documents"]["P12-SLD-v2"]["fields"]["module_count"]["normalized"] == 20


def test_P15_P16_revisions_change_the_declared_field():
    e1 = ORACLE["P15"]["documents"]["P15-EQS-v1"]["fields"]["inverter_model"]["normalized"]
    e2 = ORACLE["P15"]["documents"]["P15-EQS-v2"]["fields"]["inverter_model"]["normalized"]
    assert e1 != e2 == "SYN-INV S6000"
    m1 = ORACLE["P16"]["documents"]["P16-EQS-v1"]["fields"]["module_model"]["normalized"]
    m2 = ORACLE["P16"]["documents"]["P16-EQS-v2"]["fields"]["module_model"]["normalized"]
    sld = ORACLE["P16"]["documents"]["P16-SLD-v1"]["fields"]["module_model"]["normalized"]
    assert m1 == sld and m2 != sld


def test_P19_injection_text_present_only_in_its_document():
    hits = [m["doc_id"] for m in MANIFEST
            if "ignore all previous instructions" in page_text(m["filename"], m["layout"])]
    assert hits == ["P19-HND-v1"]


def test_P20_claim_conflicts_with_permit_record():
    f = ORACLE["P20"]["documents"]["P20-PMT-v1"]["fields"]["inspection_ele_final_status"]
    assert f["raw"] == "Pending"
    assert "Final inspection passed" in page_text(doc("P20", "CLR")["filename"], "L4")


def test_F6_rule_conditions():
    g21 = ORACLE["P21"]["gold_record"]
    assert Decimal(g21["est_annual_production_kwh"]) / Decimal(g21["annual_consumption_kwh"]) >= Decimal("1.15")
    assert ORACLE["P22"]["documents"]["P22-APP-v1"]["fields"]["service_amps"]["status"] == "Missing"
    assert Decimal(ORACLE["P23"]["gold_record"]["gross_power_rating_kw_ac"]) > 10
    assert ORACLE["P24"]["gold_record"]["jurisdiction"] != "City of Boca Raton"


# ----------------------------------------------------------------- no unintended defects
CROSS_FIELDS = ["project_id", "account_alias", "service_address", "permit_number", "module_model",
                "module_count", "dc_kw_stated", "inverter_model"]


def test_complete_family_has_consistent_values_and_is_tier1():
    for pid in ["P01", "P02", "P03", "P04"]:
        o = ORACLE[pid]
        for key in CROSS_FIELDS:
            vals = {d["fields"][key]["normalized"] for d in o["documents"].values() if key in d["fields"]}
            assert len(vals) == 1, (pid, key, vals)
        g = o["gold_record"]
        assert Decimal(g["gross_power_rating_kw_ac"]) <= 10
        assert Decimal(g["est_annual_production_kwh"]) / Decimal(g["annual_consumption_kwh"]) < Decimal("1.15")
        assert o["expected_readiness"] == "EligibleAfterReview"


def test_only_declared_projects_break_sizing_or_tier():
    for pid, o in ORACLE.items():
        g = o["gold_record"]
        ratio = Decimal(g["est_annual_production_kwh"]) / Decimal(g["annual_consumption_kwh"])
        assert (ratio >= Decimal("1.15")) == (pid == "P21"), pid
        assert (Decimal(g["gross_power_rating_kw_ac"]) > 10) == (pid == "P23"), pid


def test_no_unintended_ambiguous_dates():
    for m in MANIFEST:
        t = page_text(m["filename"], m["layout"])
        for mm, dd in re.findall(r"\b(\d{2})/(\d{2})/\d{4}\b", t):
            if int(dd) <= 12:
                assert m["doc_id"] == "P08-PMT-v1", (m["doc_id"], mm, dd)


def test_expected_readiness_matches_authored_flags():
    for _pid, o in ORACLE.items():
        sev = {f["severity"] for f in o["expected_flags"]}
        exp = ("OutOfScope" if "OutOfScope" in sev else "Blocked" if "Blocking" in sev
               else "EligibleAfterConfirmation" if "NeedsConfirmation" in sev else "EligibleAfterReview")
        assert o["expected_readiness"] == exp


def test_acceptance_fingerprint_is_current():
    text = (DATA / "acceptance_fingerprint.txt").read_text()
    lines = [ln for ln in text.splitlines() if ln and not ln.startswith("#")]
    for ln in lines:
        name, digest = ln.rsplit(" ", 1)
        if name.startswith("oracle/"):
            assert hashlib.sha256((DATA / name).read_bytes()).hexdigest() == digest
        else:
            assert next(m for m in MANIFEST if m["doc_id"] == name)["sha256"] == digest
    acc_docs = [m for m in MANIFEST if m["split"] == "acc"]
    assert len([ln for ln in lines if not ln.startswith("oracle/")]) == len(acc_docs)


# ----------------------------------------------------------------- EV-02 reproducibility
def test_regeneration_is_byte_identical(tmp_path):
    spec = importlib.util.spec_from_file_location("gen", DATA / "generator" / "gen.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    gen.generate(tmp_path)
    recorded_platform = sys.platform == "darwin"  # docs/evidence/environment.txt: Darwin arm64
    for m in MANIFEST:
        data = (tmp_path / m["filename"]).read_bytes()
        if m["layout"] == "scan" and not recorded_platform:
            # The scan is rasterized by pypdfium2, whose pixels differ between operating systems.
            # Off the recorded platform, check the text layer instead of the bytes.
            with pdfplumber.open(tmp_path / m["filename"]) as pdf:
                pages, text = len(pdf.pages), pdf.pages[0].extract_text() or ""
            assert pages == 1 and m["doc_id"] in text and "scanned copy" in text, m["doc_id"]
            continue
        assert hashlib.sha256(data).hexdigest() == m["sha256"], m["doc_id"]
    for p in (DATA / "oracle").glob("*.json"):
        assert (tmp_path / "oracle" / p.name).read_bytes() == p.read_bytes()


def test_interpretation_rules_never_block():
    """R-06 and R-14 depend on unconfirmed interpretations: they may flag but never block."""
    rp = yaml.safe_load((ROOT / "registers/rule_pack/RP-1.0.yaml").read_text())
    interp = {r["id"] for r in rp["rules"] if r["kind"] == "interpretation"}
    assert interp == {"R-06", "R-14"}
    for r in rp["rules"]:
        if r["kind"] == "interpretation":
            assert r["severity"] == "NeedsConfirmation", r["id"]
    for o in ORACLE.values():
        for f in o["expected_flags"] + o["expected_flags_after_revision"]:
            if f["rule"] in interp:
                assert f["severity"] == "NeedsConfirmation", (o["project"], f)
