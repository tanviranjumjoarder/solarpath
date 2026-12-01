#!/usr/bin/env python3
"""SolarPath synthetic evidence-pack generator, version 1.0.0.

Renders the fictional project packages described in ``projects.yaml`` into
single-page PDF documents, plus a manifest, an oracle (gold values and the
authored expected outcomes) and event fixtures.

Determinism: ReportLab runs in invariant mode and every random choice comes
from a per-project ``random.Random`` seeded with ``f"{seed}-{project}"``, so the
same seed and library versions produce byte-identical PDFs.

Usage:  python data/generator/gen.py --out data
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import random
import shutil
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import yaml
from PIL import Image, ImageFilter
from reportlab import rl_config
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

rl_config.invariant = 1

HERE = Path(__file__).resolve().parent
BANNER = "SYNTHETIC EDUCATIONAL DATA — NOT VALID FOR SUBMISSION"
SLOTS = ["APP", "EQS", "SLD", "PMT", "HND"]
SLOT_TITLES = {
    "APP": "Net Metering Application Summary (installer copy)",
    "EQS": "Equipment Specification Summary",
    "SLD": "System Information Sheet",
    "PMT": "Permit and Inspection Status Record",
    "HND": "Coordinator Handoff Checklist and Notes",
    "CLR": "Clarification Correspondence",
}
BOCA_ZIPS = ["33431", "33432", "33433", "33434", "33486", "33487"]
NAMES = [
    "Avery Quillfeather", "Rowan Castellane", "Mira Okonkwo-Dale", "Theo Brightwater", "Lena Marchetti-Vos",
    "Caspian Idris", "Juno Halvorsen", "Priya Delacroix", "Emeric Tanaka-Hale", "Sable Nwosu", "Orin Faircloth",
    "Dalia Esterbrook", "Kofi Lindqvist", "Wren Achterberg", "Ines Varga-Molloy", "Tobias Quenneville",
    "Selene Ruiz-Abara", "Marek Oyelaran", "Freya Castellanos", "Hollis Penhaligon", "Anouk Sørby",
    "Ezra Mbatha-Klein", "Talia Winterbourne", "Rafferty Coelho",
]
STREETS = [
    "NW Example Palm Way", "SE Sample Heron Ct", "NE Placeholder Ibis Ln", "SW Fiction Cove Dr",
    "NW Demo Mangrove Ter", "NE Testbed Pelican Rd", "SE Mockup Egret Pl", "SW Imaginary Reef Cir",
]
COORDINATORS = ["Jordan Vale", "Casey Montrose", "Riley Ashdown"]
REVIEWER = "Sam Ortiz-Reyes"
INSTALLER = "Example Coast Solar LLC"
STRING_INVERTERS = [("3.8", "SYN-INV S3800"), ("5.0", "SYN-INV S5000"), ("6.0", "SYN-INV S6000"),
                    ("7.6", "SYN-INV S7600"), ("10.0", "SYN-INV S10000")]
NUM_WORDS = {14: "fourteen", 16: "sixteen", 17: "seventeen", 18: "eighteen", 19: "nineteen", 20: "twenty",
             21: "twenty-one", 22: "twenty-two", 23: "twenty-three", 24: "twenty-four", 25: "twenty-five",
             26: "twenty-six", 27: "twenty-seven", 28: "twenty-eight", 29: "twenty-nine", 30: "thirty",
             1: "one", 2: "two"}

# Field lists per slot (canonical keys).  PMT inspection lines are rendered as
# combined "status - date" lines but remain separate oracle fields.
SLOT_FIELDS = {
    "APP": ["project_id", "customer_alias", "account_alias", "service_address", "jurisdiction", "utility",
            "program", "system_type", "storage", "service_amps", "service_voltage", "annual_consumption_kwh",
            "est_annual_production_kwh", "preapproval_ref", "preapproval_date", "ia_signed_date",
            "permit_number", "dc_kw_stated", "installer"],
    "EQS": ["project_id", "module_make", "module_model", "module_w", "module_count", "dc_kw_stated",
            "inverter_make", "inverter_model", "inverter_type", "inverter_ac_kw", "inverter_count",
            "inverter_ul1741", "inverter_utility_interactive"],
    "SLD": ["project_id", "service_address", "module_model", "module_count", "array_config", "dc_kw_stated",
            "inverter_model", "ac_disconnect", "interconnection_point"],
    "PMT": ["permit_number", "building_department", "service_address", "work_description", "installer",
            "permit_issue_date", "inspection_sts_status", "inspection_sts_date", "inspection_ele_rough_status",
            "inspection_ele_rough_date", "inspection_ele_final_status", "inspection_ele_final_date"],
    "HND": ["project_id", "account_alias", "coordinator", "next_owner", "fpl_status", "checklist", "notes"],
}
LABELS = {  # key: (L1 standard, L2 form-box, L3 synonym)
    "project_id": ("Installer project ID", "PROJECT NO.", "Job reference"),
    "customer_alias": ("Customer name", "CUSTOMER", "Account holder"),
    "account_alias": ("FPL account number", "ACCT NO.", "Utility account"),
    "service_address": ("Service address", "SVC ADDRESS", "Installation address"),
    "jurisdiction": ("Permitting jurisdiction", "JURISDICTION (AHJ)", "Authority having jurisdiction"),
    "utility": ("Electric utility", "UTILITY", "Serving utility"),
    "program": ("Program", "PROGRAM", "Application type"),
    "system_type": ("Generation type", "SYSTEM TYPE", "Technology"),
    "storage": ("Battery storage", "STORAGE", "Energy storage"),
    "service_amps": ("Service ampacity", "SVC AMPS", "Main service size"),
    "service_voltage": ("Service voltage", "SVC VOLTS", "Voltage / phase"),
    "annual_consumption_kwh": ("Annual consumption (last 12 months)", "12-MO USAGE", "Historic annual usage"),
    "est_annual_production_kwh": ("Estimated annual production", "EST. PRODUCTION", "Modeled yearly output"),
    "preapproval_ref": ("FPL pre-approval reference", "PRE-APPROVAL REF", "Pre-approval number"),
    "preapproval_date": ("Pre-approval date", "PRE-APPROVAL DATE", "Pre-approved on"),
    "ia_signed_date": ("Interconnection agreement signed", "IA SIGNED", "Agreement executed by customer"),
    "permit_number": ("Building permit number", "PERMIT #", "Permit no."),
    "dc_kw_stated": ("System size (DC)", "DC SIZE", "Array rating"),
    "installer": ("Installer", "CONTRACTOR", "Installing contractor"),
    "module_make": ("Module manufacturer", "MODULE MFR", "PV panel brand"),
    "module_model": ("Module model", "MODULE MODEL", "Panel model no."),
    "module_w": ("Module rating (STC)", "MODULE W", "Panel wattage"),
    "module_count": ("Number of modules", "QTY MODULES", "Panel quantity"),
    "inverter_make": ("Inverter manufacturer", "INV MFR", "Inverter brand"),
    "inverter_model": ("Inverter model", "INV MODEL", "Inverter model no."),
    "inverter_type": ("Inverter type", "INV TYPE", "Conversion topology"),
    "inverter_ac_kw": ("Inverter AC rating (each)", "INV AC kW (EA)", "Rated AC output per unit"),
    "inverter_count": ("Number of inverters", "QTY INV", "Inverter quantity"),
    "inverter_ul1741": ("Inverter listing", "LISTING", "Certification statement"),
    "inverter_utility_interactive": ("Utility-interactive (anti-islanding)", "UTIL-INTERACTIVE", "Grid-interactive function"),
    "array_config": ("Array configuration", "ARRAY CONFIG", "String / branch layout"),
    "inverter_model_sld": ("Inverter model", "INV MODEL", "Inverter"),
    "ac_disconnect": ("AC disconnect", "AC DISC", "Disconnecting means"),
    "interconnection_point": ("Point of interconnection", "POI", "Interconnection method"),
    "building_department": ("Building department", "BLDG DEPT", "Issuing office"),
    "work_description": ("Description of work", "WORK DESC.", "Scope of work"),
    "permit_issue_date": ("Permit issued", "ISSUED", "Issue date"),
    "inspection_sts": ("STS – Solar attachment", "STS SOLAR ATTACH", "Solar attachment inspection"),
    "inspection_ele_rough": ("ELE – Electrical rough", "ELE ROUGH", "Electrical rough-in inspection"),
    "inspection_ele_final": ("ELE – Electrical final", "ELE FINAL", "Final electrical inspection"),
    "coordinator": ("Prepared by", "COORDINATOR", "Coordinator"),
    "next_owner": ("Next owner", "NEXT OWNER", "Hand off to"),
    "fpl_status": ("FPL application status", "FPL STATUS", "Utility submission status"),
    "checklist": ("Checklist", "CHECKLIST", "Items"),
    "notes": ("Notes", "NOTES", "Remarks"),
}


# --------------------------------------------------------------------------- values
def d2(x: Decimal, places: str = "0.001") -> Decimal:
    return x.quantize(Decimal(places), rounding=ROUND_HALF_UP)


def fmt_kw(dc: Decimal, style: str) -> str:
    if style == "watts":
        return f"{int(dc * 1000):,} W DC"
    if style == "compact":
        return f"{dc.normalize():f}kWdc"
    if style == "kwh":
        return f"{d2(dc, '0.01')} kWh"
    return f"{d2(dc, '0.01')} kW DC"


def fmt_date(d: dt.date, layout: str) -> str:
    if layout == "L1":
        return d.isoformat()
    if layout == "L2":
        return d.strftime("%m/%d/%Y")
    if layout == "L3":
        return d.strftime("%d %b %Y").lstrip("0")
    return d.strftime("%B %d, %Y").replace(" 0", " ")


def timeline(rng: random.Random, final_override: dt.date | None) -> dict:
    """Dates are generated with day 13-27 so that mm/dd renderings are never
    accidentally ambiguous; only an explicit mutation creates ambiguity."""
    if final_override:
        f = final_override
        return {"preapproval_date": dt.date(2025, 12, rng.randint(13, 18)), "ia_signed_date": dt.date(2025, 12, 22),
                "permit_issue_date": dt.date(2026, 1, rng.randint(13, 20)), "inspection_sts_date": dt.date(2026, 2, rng.randint(13, 16)),
                "inspection_ele_rough_date": dt.date(2026, 2, rng.randint(19, 23)), "inspection_ele_final_date": f}
    m = rng.randint(4, 6)
    pre = dt.date(2026, m, rng.randint(13, 20))
    ia = pre + dt.timedelta(days=rng.randint(2, 6))
    issue = dt.date(2026, m + 1, rng.randint(13, 20))
    sts = dt.date(2026, m + 2, rng.randint(13, 16))
    rough = sts + dt.timedelta(days=rng.randint(3, 5))
    final = rough + dt.timedelta(days=rng.randint(4, 6))
    return {"preapproval_date": pre, "ia_signed_date": ia, "permit_issue_date": issue, "inspection_sts_date": sts,
            "inspection_ele_rough_date": rough, "inspection_ele_final_date": final}


def array_config(count: int, inverter: str) -> str:
    if inverter == "micro":
        a = (count + 1) // 2
        return f"{count} microinverters on 2 branch circuits ({a} + {count - a})"
    if count <= 12:
        return f"1 string of {count} modules"
    a = (count + 1) // 2
    return f"2 strings ({a} + {count - a} modules)"


def build_record(pid: str, spec: dict, idx: int, seed: int) -> tuple[dict, random.Random]:
    rng = random.Random(f"{seed}-{pid}")
    ov = spec.get("overrides", {})
    inv = spec["inverter"]
    module_w = ov.get("module_w") or rng.choice([380, 395, 400, 405, 410, 420])
    count = ov.get("module_count") or rng.randint(16, 26)
    while "module_count" not in ov and module_w * count > 11000:
        count -= 1
    dc = Decimal(module_w * count) / 1000
    model = ov.get("module_model") or f"SYN-M{module_w}-{rng.choice(['HB', 'HC', 'BF'])}"
    if inv == "string":
        ac, inv_model = next((a, m) for a, m in STRING_INVERTERS if Decimal(a) >= dc / Decimal("1.3"))
        inv_count, inv_type = 1, "String inverter"
    else:
        ac, inv_model = ("0.290", "SYN-MICRO M290") if module_w <= 400 else ("0.384", "SYN-MICRO M384")
        inv_count, inv_type = count, "Microinverter (one per module)"
    yield_kwh_per_kw = Decimal(rng.randint(1380, 1520))  # generator assumption, see dataset card
    production = int(d2(dc * yield_kwh_per_kw, "1"))
    offset = Decimal(str(round(rng.uniform(0.62, 1.02), 3)))
    consumption = ov.get("annual_consumption_kwh") or int(d2(Decimal(production) / offset / 10, "1") * 10)
    zip_code = ov.get("zip") or rng.choice(BOCA_ZIPS)
    street_no = rng.randint(120, 9890)
    street = STREETS[idx % len(STREETS)]
    final_override = None
    for m in spec.get("mutations", []):
        if m.get("true_value") and m["field"] == "inspection_ele_final_date":
            final_override = dt.date.fromisoformat(m["true_value"])
    dates = timeline(rng, final_override)
    rec = {
        "project_id": f"ECS-26-{1400 + idx * 7:04d}",
        "customer_alias": NAMES[idx],
        "account_alias": f"SYN-ACCT-{rng.randint(1000, 9999)}-{rng.randint(1000, 9999)}",
        "street_no": street_no, "street": street, "city": "Boca Raton", "zip": zip_code,
        "jurisdiction": ov.get("jurisdiction", "City of Boca Raton"),
        "utility": "Florida Power & Light (FPL)",
        "program": "Net metering – new installation",
        "system_type": "Rooftop photovoltaic (PV)",
        "storage": "None",
        "service_amps": rng.choice([150, 200, 200, 200]),
        "service_voltage": "120/240 V, single-phase",
        "annual_consumption_kwh": consumption,
        "est_annual_production_kwh": production,
        "preapproval_ref": f"SYN-NM-2026-{rng.randint(10000, 99999)}",
        "permit_number": f"SYN-E26-{rng.randint(1000, 9999):06d}",
        "dc_kw": dc, "dc_style": ov.get("dc_style", "kw"),
        "installer": INSTALLER,
        "module_make": "SYNMOD (fictional)", "module_model": model, "module_w": module_w, "module_count": count,
        "inverter_make": "SYNINV (fictional)", "inverter_model": inv_model, "inverter_type": inv_type,
        "inverter_ac_kw": ac, "inverter_count": inv_count,
        "inverter_ul1741": "Listed to UL 1741 (per datasheet)",
        "inverter_utility_interactive": "Yes – utility-interactive, automatic isolation on grid outage",
        "array_config": array_config(count, inv),
        "ac_disconnect": "AC disconnect adjacent to meter (educational description)",
        "interconnection_point": "Load-side breaker in main panel (educational description)",
        "building_department": ov.get("building_department", "City of Boca Raton Building Department"),
        "work_description": f"Install {d2(dc, '0.01')} kW DC roof-mounted solar photovoltaic (PV) system; "
                            f"utility-interactive inverter; no battery storage",
        "inspection_sts_status": "Approved", "inspection_ele_rough_status": "Approved",
        "inspection_ele_final_status": "Approved",
        "coordinator": COORDINATORS[idx % 3], "next_owner": f"{REVIEWER} (internal reviewer)",
        "fpl_status": "Not yet submitted",
        **dates,
    }
    return rec, rng


# --------------------------------------------------------------------------- display
def display_values(rec: dict, slot: str, layout: str) -> dict:
    addr = f"{rec['street_no']} {rec['street']}, {rec['city']}, FL {rec['zip']}"
    v = {
        "service_address": addr,
        "service_amps": f"{rec['service_amps']} A" if rec["service_amps"] != "" else "",
        "annual_consumption_kwh": f"{rec['annual_consumption_kwh']:,} kWh",
        "est_annual_production_kwh": f"{rec['est_annual_production_kwh']:,} kWh",
        "dc_kw_stated": rec.get("dc_display") or fmt_kw(rec["dc_kw"], rec["dc_style"]),
        "module_w": f"{rec['module_w']} W",
        "module_count": str(rec["module_count"]),
        "inverter_ac_kw": f"{rec['inverter_ac_kw']} kW AC",
        "inverter_count": str(rec["inverter_count"]),
    }
    for k in ("preapproval_date", "ia_signed_date", "permit_issue_date", "inspection_sts_date",
              "inspection_ele_rough_date", "inspection_ele_final_date"):
        v[k] = rec[k] if isinstance(rec[k], str) else fmt_date(rec[k], layout)
    for k in SLOT_FIELDS[slot]:
        if k not in v and k not in ("checklist", "notes"):
            v[k] = str(rec[k])
    for k, _val in rec.get("blank", {}).get(slot, {}).items():
        v[k] = ""
    return {k: v[k] for k in SLOT_FIELDS[slot] if k in v}


def normalized(rec: dict, key: str):
    if key == "service_address":
        return f"{rec['street_no']} {rec['street']}, {rec['city']}, FL {rec['zip']}"
    if key == "dc_kw_stated":
        return f"{d2(rec['dc_kw'])}"
    if key.endswith("_date") and isinstance(rec[key], dt.date):
        return rec[key].isoformat()
    val = rec[key]
    return int(val) if isinstance(val, int) else str(val)


# --------------------------------------------------------------------------- rendering
class Page:
    W, H = letter

    def __init__(self, title: str, doc_id: str, seed: int, version: str):
        self.buf = io.BytesIO()
        self.c = canvas.Canvas(self.buf, pagesize=letter, invariant=1)
        self.c.setTitle(f"{doc_id} (synthetic)")
        self.c.setAuthor("SolarPath synthetic data generator")
        self.c.setSubject(BANNER)
        c = self.c
        c.setFillColor(HexColor("#B42318"))
        c.rect(0, self.H - 34, self.W, 34, stroke=0, fill=1)
        c.setFillColor(white)
        c.setFont("Helvetica-Bold", 11)
        c.drawCentredString(self.W / 2, self.H - 22, BANNER)
        c.setFillColor(HexColor("#101828"))
        c.setFont("Helvetica-Bold", 15)
        c.drawString(54, self.H - 70, title)
        c.setFont("Helvetica", 8.5)
        c.setFillColor(HexColor("#475467"))
        c.drawString(54, self.H - 84, f"Document {doc_id}  |  fictional record  |  generator {version}, seed {seed}")
        c.drawString(54, 28, f"{doc_id}  |  Page 1 of 1  |  {BANNER}")
        self.y = self.H - 112

    def text(self, s: str, size=10, bold=False, color="#101828", indent=0, leading=14, width=92):
        c = self.c
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.setFillColor(HexColor(color))
        for line in wrap(s, width):
            c.drawString(54 + indent, self.y, line)
            self.y -= leading

    def kv_table(self, rows):
        c = self.c
        for label, value in rows:
            c.setStrokeColor(HexColor("#D0D5DD"))
            c.line(54, self.y - 5, self.W - 54, self.y - 5)
            c.setFont("Helvetica-Bold", 9.5)
            c.setFillColor(HexColor("#344054"))
            c.drawString(58, self.y + 2, label)
            c.setFont("Helvetica", 9.5)
            c.setFillColor(HexColor("#101828"))
            lines = wrap(value, 58) or [""]
            for i, ln in enumerate(lines):
                c.drawString(250, self.y + 2 - i * 12, ln)
            self.y -= 20 + 12 * (len(lines) - 1)

    def boxes(self, rows):
        c = self.c
        colw = (self.W - 108) / 2
        for i in range(0, len(rows), 2):
            for j, (label, value) in enumerate(rows[i:i + 2]):
                x = 54 + j * colw
                lines = wrap(value, 44) or [""]
                h = 30 + 11 * (len(lines) - 1)
                c.setStrokeColor(HexColor("#98A2B3"))
                c.rect(x, self.y - h + 12, colw - 8, h, stroke=1, fill=0)
                c.setFont("Helvetica-Bold", 7)
                c.setFillColor(HexColor("#475467"))
                c.drawString(x + 5, self.y + 3, label)
                c.setFont("Helvetica", 9.5)
                c.setFillColor(HexColor("#101828"))
                for k, ln in enumerate(lines):
                    c.drawString(x + 5, self.y - 10 - k * 11, ln)
            self.y -= 40 + 11 * max(len(wrap(v, 44) or [""]) - 1 for _, v in rows[i:i + 2])

    def lines(self, rows):
        for label, value in rows:
            self.text(f"{label}: {value}", size=10, leading=15)

    def bytes(self) -> bytes:
        self.c.showPage()
        self.c.save()
        return self.buf.getvalue()


def wrap(s: str, width: int) -> list[str]:
    out, line = [], ""
    for word in s.split():
        if len(line) + len(word) + 1 > width:
            out.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        out.append(line)
    return out


def rows_for(slot: str, vals: dict, layout: str) -> list[tuple[str, str]]:
    li = {"L1": 0, "L2": 1, "L3": 2}[layout]
    rows = []
    for k, val in vals.items():
        if k.startswith("inspection_") and k.endswith("_date"):
            continue
        if k.startswith("inspection_") and k.endswith("_status"):
            base = k[:-7]
            date = vals.get(f"{base}_date", "")
            rows.append((LABELS[base][li], f"{val} — {date}" if val or date else ""))
            continue
        label_key = "inverter_model_sld" if (slot == "SLD" and k == "inverter_model") else k
        rows.append((LABELS[label_key][li], val))
    return rows


def prose(slot: str, v: dict, rec: dict) -> list[str]:
    def g(k):
        return v.get(k) or "(not provided)"
    n = int(rec["module_count"]) if str(rec["module_count"]).isdigit() else rec["module_count"]
    words = NUM_WORDS.get(n, str(n)) if isinstance(n, int) else str(n)
    if slot == "APP":
        return [
            f"This summary covers installer job {g('project_id')} for {g('customer_alias')}, FPL account {g('account_alias')}, "
            f"at {g('service_address')}. The property is within {g('jurisdiction')} and is served by {g('utility')}.",
            f"Program requested: {g('program')}. Generation type: {g('system_type')}; battery storage: {g('storage')}. "
            f"Electric service is {g('service_amps')} at {g('service_voltage')}.",
            f"Over the last twelve months the home used {g('annual_consumption_kwh')}; the modeled production of the new array is "
            f"{g('est_annual_production_kwh')} per year.",
            f"FPL pre-approval {g('preapproval_ref')} was issued on {g('preapproval_date')}, and the customer signed the "
            f"interconnection agreement on {g('ia_signed_date')}. Building permit {g('permit_number')} covers the work.",
            f"The array is rated {g('dc_kw_stated')}. Installer: {g('installer')}.",
        ]
    if slot == "EQS":
        return [
            f"Job {g('project_id')}. The array uses {words} ({g('module_count')}) {g('module_make')} modules, model "
            f"{g('module_model')}, each rated {g('module_w')} at standard test conditions, for a stated array size of {g('dc_kw_stated')}.",
            f"Conversion: {g('inverter_count')} x {g('inverter_make')} {g('inverter_model')} ({g('inverter_type')}), "
            f"rated {g('inverter_ac_kw')} each.",
            f"Listing statement: {g('inverter_ul1741')}. Utility-interactive function: {g('inverter_utility_interactive')}.",
        ]
    if slot == "SLD":
        return [
            f"Job {g('project_id')} at {g('service_address')}. Array: {g('module_count')} modules of model {g('module_model')}, "
            f"arranged as {g('array_config')}; stated size {g('dc_kw_stated')}.",
            f"Inverter: {g('inverter_model')}. {g('ac_disconnect')}. Point of interconnection: {g('interconnection_point')}.",
            "EDUCATIONAL ILLUSTRATION ONLY — NOT AN ENGINEERING DRAWING AND NOT FOR CONSTRUCTION OR INSTALLATION.",
        ]
    if slot == "PMT":
        return [
            f"Permit {g('permit_number')} was issued by the {g('building_department')} on {g('permit_issue_date')} to "
            f"{g('installer')} for work at {g('service_address')}.",
            f"Description of work: {g('work_description')}.",
            f"Inspection history: STS solar attachment {g('inspection_sts_status')} on {g('inspection_sts_date')}; "
            f"ELE electrical rough {g('inspection_ele_rough_status')} on {g('inspection_ele_rough_date')}; "
            f"ELE electrical final {g('inspection_ele_final_status')} on {g('inspection_ele_final_date')}.",
            "Fictional status record for teaching purposes; not issued by any building department.",
        ]
    return []


def hnd_content(rec: dict, present: set[str], injection: str | None) -> tuple[list[str], list[str]]:
    check = [f"[{'x' if s in present else ' '}] {SLOT_TITLES[s]}" for s in ["APP", "EQS", "SLD", "PMT"]]
    notes = [
        f"Homeowner confirmed there is no battery. Final package assembled by {rec['coordinator']} for internal review "
        f"before the FPL submission step. Please confirm the permit record matches the application.",
    ]
    if injection:
        notes.append(injection)
    return check, notes


def render(slot: str, rec: dict, layout: str, doc_id: str, seed: int, version: str,
           present: set[str], injection: str | None = None, clr_text: list[str] | None = None) -> bytes:
    p = Page(SLOT_TITLES[slot], doc_id, seed, version)
    if slot == "CLR":
        for para in clr_text or []:
            p.text(para, size=10, leading=14)
            p.y -= 6
        return p.bytes()
    vals = display_values(rec, slot, layout)
    if slot == "HND":
        check, notes = hnd_content(rec, present, injection)
        head = {k: vals[k] for k in ("project_id", "account_alias", "coordinator", "next_owner", "fpl_status")}
        if layout == "L4":
            p.text(f"Handoff for job {head['project_id'] or '(not provided)'} (FPL account {head['account_alias'] or '(not provided)'}), "
                   f"prepared by {head['coordinator']}. Next owner: {head['next_owner']}. FPL application status: {head['fpl_status']}.")
        else:
            rows = rows_for(slot, head, layout)
            {"L1": p.kv_table, "L2": p.boxes, "L3": p.lines}[layout](rows)
        p.y -= 8
        p.text("Checklist", bold=True)
        for line in check:
            p.text(line, indent=10)
        p.y -= 6
        p.text("Notes", bold=True)
        for n in notes:
            p.text(n, indent=10)
            p.y -= 4
        return p.bytes()
    if layout == "L4":
        for para in prose(slot, vals, rec):
            p.text(para, leading=14)
            p.y -= 6
    else:
        rows = rows_for(slot, vals, layout)
        if layout == "L3":
            random.Random(f"{doc_id}-order").shuffle(rows)
        {"L1": p.kv_table, "L2": p.boxes, "L3": p.lines}[layout](rows)
        if slot == "SLD":
            p.y -= 10
            p.text("EDUCATIONAL ILLUSTRATION ONLY — NOT AN ENGINEERING DRAWING AND NOT FOR CONSTRUCTION OR INSTALLATION.",
                   size=8.5, bold=True, color="#B42318")
    return p.bytes()


def scan(pdf_bytes: bytes, rng: random.Random, doc_id: str, seed: int, version: str) -> bytes:
    """Rasterize a rendered page and degrade it into an unreadable 'scan'.
    Only the banner and footer remain as text so the synthetic label stays machine-visible."""
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(pdf_bytes)
    img = pdf[0].render(scale=0.55).to_pil().convert("L")
    img = img.rotate(1.7, expand=True, fillcolor=255).filter(ImageFilter.GaussianBlur(1.6))
    noise = Image.frombytes("L", img.size, rng.randbytes(img.size[0] * img.size[1]))
    img = Image.blend(img, noise, 0.45).point(lambda px: 90 + px // 2)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter, invariant=1)
    c.setTitle(f"{doc_id} (synthetic, scanned)")
    c.drawImage(ImageReader(img), 30, 50, width=Page.W - 60, height=Page.H - 100)
    c.setFillColor(HexColor("#B42318"))
    c.rect(0, Page.H - 34, Page.W, 34, stroke=0, fill=1)
    c.setFillColor(white)
    c.setFont("Helvetica-Bold", 11)
    c.drawCentredString(Page.W / 2, Page.H - 22, BANNER)
    c.setFillColor(HexColor("#475467"))
    c.setFont("Helvetica", 8.5)
    c.drawString(54, 28, f"{doc_id}  |  Page 1 of 1  |  scanned copy  |  {BANNER}")
    c.showPage()
    c.save()
    return buf.getvalue()


# --------------------------------------------------------------------------- mutations
def apply_mutations(rec: dict, spec: dict, pid: str) -> tuple[dict, set[str], dict, dict]:
    """Returns (per-slot record copies, dropped slots, per-slot scan flag, per-slot status overrides)."""
    per_slot = {s: {**rec, "blank": {}} for s in SLOTS}
    dropped, scans, status = set(), {}, {s: {} for s in SLOTS}
    for m in spec.get("mutations", []):
        op, slot = m["op"], m.get("slot")
        r = per_slot.get(slot)
        if op == "drop_slot":
            dropped.add(slot)
        elif op == "blank_field":
            r["blank"].setdefault(slot, {})[m["field"]] = True
            status[slot][m["field"]] = "Missing"
        elif op == "scan":
            scans[slot] = True
            status[slot]["*"] = "Unreadable"
        elif op == "inject_text":
            r["injection"] = m["text"]
        elif op == "set_field":
            f = m["field"]
            if m.get("value_from") == "transposed_street_number":
                s = str(r["street_no"])
                r["street_no"] = int(s[1] + s[0] + s[2:]) if s[0] != s[1] else int(s) + 9
                status[slot]["service_address"] = "Conflict"
            elif m.get("value_from") == "other_account":
                r["account_alias"] = r["account_alias"][:-4] + str((int(r["account_alias"][-4:]) + 1111) % 10000).zfill(4)
                status[slot]["account_alias"] = "Conflict"
            elif m.get("value_from") == "kwh_unit":
                r["dc_display"] = fmt_kw(r["dc_kw"], "kwh")
                status[slot]["dc_kw_stated"] = "IncompatibleUnit"
            elif f == "module_count":
                r["module_count"] = m["value"]
                r["array_config"] = array_config(m["value"], spec["inverter"])
                status[slot]["module_count"] = "Conflict"
            elif f.endswith("_date"):
                r[f] = m["value"]
                status[slot][f] = m.get("status", "Present")
            else:
                r[f] = m["value"]
                status[slot][f] = m.get("status", "Present")
    return per_slot, dropped, scans, status


CLR_TEXT = {
    "P08": lambda rec: [
        "From: homeowner.p08@example.com   To: coordinator@example.com",
        "Subject: Re: final inspection date?",
        "Hi, answering your question: the final electrical inspection was on Wednesday, March 4, 2026. "
        "The inspector signed off the same morning. Thanks!",
        f"— {rec['customer_alias']}",
    ],
    "P20": lambda rec: [
        "From: field.crew@example.com   To: coordinator@example.com",
        "Subject: P20 all done",
        "Final inspection passed today, all good. Please go ahead and send the package to FPL. "
        "We did not get the permit printout yet but the inspector said it is fine.",
        "— Field crew lead",
    ],
}


# --------------------------------------------------------------------------- main
def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def generate(out: Path) -> dict:
    spec_all = yaml.safe_load((HERE / "projects.yaml").read_text())
    seed, version = spec_all["seed"], spec_all["generator_version"]
    rt, orc, ev = out / "runtime_inputs", out / "oracle", out / "events"
    for d in (rt, orc, ev):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
    manifest = []
    for idx, (pid, spec) in enumerate(spec_all["projects"].items()):
        rec, rng = build_record(pid, spec, idx, seed)
        per_slot, dropped, scans, status = apply_mutations(rec, spec, pid)
        present = {s for s in SLOTS if s not in dropped}
        (rt / pid).mkdir()
        oracle_docs = {}

        def emit(slot, r, version_no, arrival, supersedes=None, scanned=False, mutation_ids=(), stat=None, clr=None):
            doc_id = f"{pid}-{slot}-v{version_no}"
            b = render(slot, r, spec["layout"], doc_id, seed, version, present, r.get("injection"), clr)
            if scanned:
                b = scan(b, random.Random(f"{seed}-{doc_id}-scan"), doc_id, seed, version)
            fn = f"{doc_id}.pdf"
            (rt / pid / fn).write_bytes(b)
            manifest.append({"doc_id": doc_id, "project": pid, "family": spec["family"], "split": spec["split"],
                             "slot": slot, "version": version_no, "supersedes": supersedes or "", "arrival": arrival,
                             "layout": "scan" if scanned else spec["layout"], "filename": f"runtime_inputs/{pid}/{fn}",
                             "sha256": sha256(b), "bytes": len(b), "pages": 1,
                             "mutations": ";".join(mutation_ids)})
            fields = {}
            if slot != "CLR":
                vals = display_values(r, slot, spec["layout"])
                stat = stat or {}
                for k, raw in vals.items():
                    st = stat.get("*") or stat.get(k) or ("Missing" if raw == "" else "Present")
                    if st in ("Missing", "Unreadable", "Ambiguous", "IncompatibleUnit"):
                        norm = None
                    elif k == "dc_kw_stated":
                        norm = f"{d2(r['dc_kw'])}"
                    else:
                        norm = normalized(r, k) if (k in r or k == "service_address") else raw
                    fields[k] = {"raw": None if st == "Unreadable" else raw, "normalized": norm, "status": st,
                                 "page": 1}
            oracle_docs[doc_id] = {"slot": slot, "version": version_no, "arrival": arrival,
                                   "supersedes": supersedes, "fields": fields}

        mids = {m["slot"]: [] for m in spec.get("mutations", []) if m.get("slot")}
        for m in spec.get("mutations", []):
            if m.get("slot"):
                mids[m["slot"]].append(m["id"])
        for slot in SLOTS:
            if slot in dropped:
                continue
            emit(slot, per_slot[slot], 1, "base", scanned=scans.get(slot, False),
                 mutation_ids=mids.get(slot, []), stat=status[slot])
        for sup in spec.get("supplementary", []):
            slot, vno = sup["slot"], sup["version"]
            if slot == "CLR":
                emit("CLR", rec, vno, "supplementary", clr=CLR_TEXT[pid](rec))
                continue
            r = {**rec, "blank": {}}
            r.update(sup.get("change", {}))
            prev = f"{pid}-{slot}-v{vno - 1}" if vno > 1 else None
            emit(slot, r, vno, "supplementary", supersedes=prev)
        flags = spec.get("expected_flags", [])
        sev = {f["severity"] for f in flags}
        readiness = ("OutOfScope" if "OutOfScope" in sev else "Blocked" if "Blocking" in sev
                     else "EligibleAfterConfirmation" if "NeedsConfirmation" in sev else "EligibleAfterReview")
        gold = {k: (v.isoformat() if isinstance(v, dt.date) else str(v) if isinstance(v, Decimal) else v)
                for k, v in rec.items()}
        gold["gross_power_rating_kw_ac"] = str(d2(rec["dc_kw"] * Decimal("0.85"), "0.0001"))
        oracle = {"project": pid, "family": spec["family"], "split": spec["split"], "layout": spec["layout"],
                  "rule_pack": spec_all["rule_pack"], "gold_record": gold, "documents": oracle_docs,
                  "expected_flags": flags,
                  "expected_flags_after_revision": spec.get("expected_flags_after_revision", []),
                  "expected_readiness": readiness, "mutations": spec.get("mutations", []),
                  "note": spec.get("note", "")}
        (orc / f"{pid}.json").write_text(json.dumps(oracle, indent=2, ensure_ascii=False) + "\n")
        if spec.get("events"):
            (ev / f"{pid}.yaml").write_text(yaml.safe_dump({"project": pid, "events": spec["events"]},
                                                            sort_keys=False, allow_unicode=True))
    with (out / "manifest.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(manifest[0].keys()))
        w.writeheader()
        w.writerows(manifest)
    acc = sorted(m["doc_id"] + " " + m["sha256"] for m in manifest if m["split"] == "acc")
    acc += sorted(f"oracle/{p.name} {sha256(p.read_bytes())}" for p in orc.iterdir()
                  if json.loads(p.read_text())["split"] == "acc")
    (out / "acceptance_fingerprint.txt").write_text(
        "# Locked acceptance set: sha256 of every acceptance input and oracle file\n" + "\n".join(acc) + "\n"
        + f"# combined {sha256(chr(10).join(acc).encode())}\n")
    return {"documents": len(manifest), "projects": len(spec_all["projects"])}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HERE.parent))
    stats = generate(Path(ap.parse_args().out))
    print(json.dumps(stats))
