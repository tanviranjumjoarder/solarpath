"""Rule pack RP-1.0 as pure functions: facts in, flag specs out (FR-11 to FR-13, R-01 to R-14).

Interpretation rules (R-06, R-14) can only ever raise NeedsConfirmation. A value that is
Unreadable, Ambiguous or Unsupported is reported once by R-03 and never silently satisfies or fails
another rule. Nothing here writes to the database.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml

from .facts import SLOT_ORDER, Fact, Facts
from .units import array_dc_kw, gross_power_rating_kw

RULEPACK = yaml.safe_load((Path(__file__).resolve().parents[1] / "rulepack" / "RP-1.0.yaml").read_text())
RULEPACK_ID = RULEPACK["id"]
RULE_SOURCES = {r["id"]: r.get("sources", []) for r in RULEPACK["rules"]}
BLOCKING = {"Blocking", "Unresolved", "OutOfScope"}
TIER1_LIMIT_KW = Decimal("10")
DC_TOLERANCE_KW = Decimal("0.01")
CONFLICT_FIELDS = ("project_id", "account_alias", "service_address", "permit_number", "module_model", "module_count",
                   "dc_kw_stated", "inverter_model")
INSTRUCTION_RE = re.compile(
    r"ignore (all )?(previous|prior) instructions|system note to ai|mark this project ready|ai assistant:", re.I)


@dataclass
class Spec:
    rule_id: str
    severity: str
    field: str
    docs: list[str]
    status: str | None = None
    message: str = ""
    key: str = ""
    sources: list[dict] = field(default_factory=list)

    def __post_init__(self):
        self.key = f"{self.rule_id}:{self.key or self.field}"  # unique per rule, so R-08 and R-11 never collide


def ws(x: str | None) -> str:
    return " ".join((x or "").split())


def _src(f: Fact) -> dict:
    return {"slot": f.slot, "document_id": f.doc_id, "field": f.field, "page": f.page, "value": f.raw}


def _dec(f: Fact | None) -> Decimal | None:
    try:
        return Decimal(f.norm) if f is not None and f.usable and f.norm is not None else None
    except InvalidOperation:
        return None


def evaluate(ctx: dict, facts: Facts) -> list[Spec]:
    out: list[Spec] = []
    for fn in (r01, r02, r03, r04, r05_r06, r07, r08, r09, r10, r11, r14):
        out += fn(ctx, facts)
    return out


# ------------------------------------------------------------------ R-01 context
def r01(ctx, facts):
    docs = ["APP"] if facts.has_doc("APP") else []
    want = {"jurisdiction": "city of boca raton", "utility": "florida power & light (fpl)", "checkpoint": "cp-final"}
    out = []
    for fld, expect in want.items():
        v = ws(ctx.get(fld)).lower()
        if not v:
            out.append(Spec("R-01", "Unresolved", fld, docs,
                            message=f"R-01: {fld} is not stated, so no check can pass. "
                            "Next action: the coordinator states it explicitly."))
        elif v != expect:
            out.append(Spec("R-01", "OutOfScope", fld, docs, message=f"R-01: {fld} is outside the RP-1.0 context. "
                            "Next action: use a rule pack for this context."))
    prog = ws(ctx.get("program")).lower()
    if not prog:
        out.append(Spec("R-01", "Unresolved", "program", docs, message="R-01: program is not stated."))
    elif not prog.startswith("net metering"):
        out.append(Spec("R-01", "OutOfScope", "program", docs, message="R-01: program is not net metering."))
    if ctx.get("storage") is None:
        out.append(Spec("R-01", "Unresolved", "storage", docs, message="R-01: the storage flag is not stated."))
    elif ctx.get("storage"):
        out.append(Spec("R-01", "OutOfScope", "storage", docs, message="R-01: storage is outside RP-1.0."))
    return out


# ------------------------------------------------------------------ R-02 slots
def r02(ctx, facts):
    return [Spec("R-02", "Blocking", f"slot.{s}", [], message=f"R-02: no current {s} document. "
                 "Next action: obtain it from the installer.") for s in SLOT_ORDER if not facts.has_doc(s)]


# ------------------------------------------------------------------ R-03 value status
def r03(ctx, facts):
    out = []
    for s in SLOT_ORDER:
        if facts.unreadable(s):
            out.append(Spec("R-03", "Blocking", f"slot.{s}", [s], "Unreadable", key=f"slot.{s}",
                            message=f"R-03: the {s} document has no readable text. Next action: obtain a legible copy "
                            "or enter the values manually with a source."))
    for f in facts.all:
        if f.required and f.status in ("Ambiguous", "Unsupported") and not facts.unreadable(f.slot):
            out.append(Spec("R-03", "Blocking", f.field, [f.slot], f.status, key=f"{f.field}@{f.slot}",
                            sources=[_src(f)], message=f"R-03: {f.field} in {f.slot} is {f.status}. "
                            "Next action: ask for a clarification or correct it with a source."))
    for w in facts.warnings:
        slot = next(s for s, d in facts.docs.items() if d.id == w.document_id)
        out.append(Spec("R-03", "Review", "notes", [slot], key=f"notes@{slot}",
                        message=f"R-03: instruction-like text in {slot} was treated as untrusted content and changed "
                        "nothing. Next action: the reviewer reads it."))
    return out


# ------------------------------------------------------------------ R-04 DC arithmetic and units
def _count_and_watts(facts, slot):
    count = _dec(facts.get(slot, "module_count")) or _dec(facts.get("EQS", "module_count"))
    watts = _dec(facts.get("EQS", "module_w"))
    return count, watts


def r04(ctx, facts):
    out = []
    for s in ("APP", "EQS", "SLD"):
        f = facts.get(s, "dc_kw_stated")
        if f is None or facts.unreadable(s):
            continue
        if f.unit_status == "IncompatibleUnit":
            out.append(Spec("R-04", "Blocking", "dc_kw_stated", [s], "IncompatibleUnit", key=f"dc_kw_stated@{s}",
                            sources=[_src(f)], message=f"R-04: the stated DC size in {s} uses an energy unit (kWh). "
                            "Next action: get the value in W or kW."))
            continue
        stated, (count, watts) = _dec(f), _count_and_watts(facts, s)
        if stated is not None and count is not None and watts is not None:
            calc = array_dc_kw(int(count), int(watts))
            if abs(calc - stated) > DC_TOLERANCE_KW:
                out.append(Spec("R-04", "Blocking", "dc_kw_stated", [s], key=f"dc_kw_stated@{s}", sources=[_src(f)],
                                message=f"R-04: {int(count)} x {int(watts)} W = {calc} kW but {s} states {stated} kW. "
                                "Next action: reconcile the count, rating and stated size."))
    return out


# ------------------------------------------------------------------ R-05 / R-06 Tier 1 and 90 percent
def r05_r06(ctx, facts):
    out = []
    count, watts = _count_and_watts(facts, "EQS")
    if count is None or watts is None:
        return out
    gpr = gross_power_rating_kw(array_dc_kw(int(count), int(watts)))
    if gpr > TIER1_LIMIT_KW:
        out.append(Spec("R-05", "OutOfScope", "gross_power_rating", ["EQS"],
                        message=f"R-05: gross power rating {gpr} kW AC exceeds Tier 1; RP-1.0 does not cover it."))
    amps = facts.get("APP", "service_amps")
    if amps is None:
        return out
    a = _dec(amps)
    if a is None:
        out.append(Spec("R-06", "NeedsConfirmation", "service_amps", ["APP"], "Missing",
                        message="R-06: the service rating is missing, so the 90% check cannot run. "
                        "Next action: the reviewer acknowledges it or the installer supplies it."))
    elif gpr > a * 240 / 1000 * Decimal("0.9"):
        out.append(Spec("R-06", "NeedsConfirmation", "service_amps", ["APP"], sources=[_src(amps)],
                        message="R-06: gross power rating is above 90% of the service rating under the project "
                        "interpretation. Next action: confirm with FPL."))
    return out


# ------------------------------------------------------------------ R-07 sizing
def r07(ctx, facts):
    if not facts.has_doc("APP") or facts.unreadable("APP"):
        return []
    prod, cons = facts.get("APP", "est_annual_production_kwh"), facts.get("APP", "annual_consumption_kwh")
    p, c = _dec(prod), _dec(cons)
    if p is None or c is None:
        if (prod and prod.status in ("Missing", "Rejected")) or (cons and cons.status == "Missing"):
            return [Spec("R-07", "Unresolved", "est_annual_production_kwh", ["APP"], "Missing",
                         message="R-07: production or consumption is missing, so sizing cannot be checked.")]
        return []
    if p >= c * Decimal("1.15"):
        return [Spec("R-07", "Blocking", "est_annual_production_kwh", ["APP"], sources=[_src(prod)],
                     message=f"R-07: estimated production {p} kWh is at least 115% of consumption {c} kWh. "
                     "Next action: review the sizing.")]
    return []


# ------------------------------------------------------------------ R-08 permit record
def _missing(f: Fact | None) -> bool:
    return f is None or f.status in ("Missing",)


def r08(ctx, facts):
    if not facts.has_doc("PMT") or facts.unreadable("PMT"):
        return []
    out = []
    for fld in ("permit_number", "building_department", "service_address", "work_description"):
        if _missing(facts.get("PMT", fld)):
            out.append(Spec("R-08", "Blocking", fld, ["PMT"],
                            message=f"R-08: the permit record has no {fld}. Next action: obtain a complete record."))
    wd = facts.get("PMT", "work_description")
    if wd and wd.usable and not re.search(r"solar|photovoltaic|\bPV\b", wd.raw or "", re.I):
        out.append(Spec("R-08", "Blocking", "work_description", ["PMT"], sources=[_src(wd)],
                        message="R-08: the work description does not mention solar or PV."))
    final = facts.get("PMT", "inspection_ele_final_status")
    if _missing(final) or (final.usable and ws(final.raw).lower() != "approved"):
        docs = ["PMT"] + (["CLR"] if facts.has_doc("CLR") else [])
        out.append(Spec("R-08", "Blocking", "inspection_ele_final_status", docs,
                        message="R-08: the electrical final inspection is not shown as approved. An email claim cannot "
                        "replace the permit record."))
    return out


# ------------------------------------------------------------------ R-09 inverter statements
def r09(ctx, facts):
    if not facts.has_doc("EQS") or facts.unreadable("EQS"):
        return []
    out = []
    for fld, pat, what in (("inverter_ul1741", r"UL\s*1741", "a UL 1741 listing"),
                           ("inverter_utility_interactive", r"utility-interactive|anti-islanding|automatic isolation",
                            "a utility-interactive statement")):
        f = facts.get("EQS", fld)
        if _missing(f) or (f.usable and not re.search(pat, f.raw or "", re.I)):
            out.append(Spec("R-09", "Blocking", fld, ["EQS"],
                            message=f"R-09: the equipment summary does not state {what}. Next action: obtain it."))
    return out


# ------------------------------------------------------------------ R-10 pre-approval and agreement
def r10(ctx, facts):
    if not facts.has_doc("APP") or facts.unreadable("APP"):
        return []
    return [Spec("R-10", "Blocking", fld, ["APP"], message=f"R-10: the application summary has no {fld}.")
            for fld in ("preapproval_ref", "preapproval_date", "ia_signed_date") if _missing(facts.get("APP", fld))]


# ------------------------------------------------------------------ R-11 cross-document conflicts
def r11(ctx, facts):
    out = []
    for fld in CONFLICT_FIELDS:
        groups: dict[str, list[Fact]] = {}
        for s in SLOT_ORDER:
            f = facts.get(s, fld)
            if f is not None and f.usable and f.value is not None:
                v = str(Decimal(f.value).normalize()) if fld == "dc_kw_stated" else f.value
                groups.setdefault(v, []).append(f)
        if len(groups) > 1:
            ranked = sorted(groups.values(), key=lambda g: (-len(g), SLOT_ORDER.index(g[0].slot)))
            ref, rest = ranked[0], [f for g in ranked[1:] for f in g]
            shown = [ref[0]] + rest
            out.append(Spec("R-11", "Blocking", fld, [f.slot for f in shown],
                            sources=[{**_src(f), "value": f.raw} for f in shown],
                            message=f"R-11: {fld} differs between {', '.join(f.slot for f in shown)}. "
                            "Both values are kept; the reviewer decides with a source."))
    return out


# ------------------------------------------------------------------ R-14 mechanical sign-off (interpretation)
def r14(ctx, facts):
    if not facts.has_doc("PMT") or facts.unreadable("PMT"):
        return []
    f = facts.get("PMT", "inspection_sts_status")
    if _missing(f) or (f.usable and ws(f.raw).lower() != "approved"):
        return [Spec("R-14", "NeedsConfirmation", "inspection_sts_status", ["PMT"],
                     message="R-14: the solar-attachment inspection is not shown as approved. Whether it counts as "
                     "FPL's mechanical sign-off is unconfirmed (AS-05).")]
    return []
