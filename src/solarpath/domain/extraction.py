"""Extraction pipeline pieces shared by every extractor: contract check, literal support, normalization.

An extractor only returns raw candidates. The checks here are applied identically to the
deterministic reader, the mock and any future provider (FR-07, FR-08, FR-09, FR-10; AIR-04).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path

from jsonschema import Draft202012Validator

from .reader import SLASH_DATE, date_status
from .units import IncompatibleUnit, parse_power_kw

SCHEMA = json.loads((Path(__file__).resolve().parents[1] / "schemas" / "candidate_observation.schema.json").read_text())
_VALIDATOR = Draft202012Validator(SCHEMA)


class ProviderTimeout(Exception):
    pass


class ProviderError(Exception):
    pass


def schema_errors(payload) -> list[str]:
    errs = _VALIDATOR.iter_errors(payload)
    return [f"{'/'.join(map(str, e.path)) or '<root>'}: {e.message}"[:200] for e in errs][:10]


def payload_sha(payload) -> str:
    import hashlib

    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


# ------------------------------------------------------------------ literal support (FR-08)
def _ws(s: str) -> str:
    return " ".join(s.split())


def _token_regex(raw: str) -> re.Pattern:
    return re.compile(r"(?<!\w)" + r"\s+".join(re.escape(t) for t in raw.split()) + r"(?!\w)")


@dataclass
class Support:
    ok: bool
    start: int | None = None
    end: int | None = None


def literal_support(texts: list[str], obs: dict, used: set[tuple[int, int, int]]) -> Support:
    """The raw text must occur on the cited page, at the cited span when one is given."""
    raw = obs["raw_text"]
    page = obs["source"]["page"]
    if raw is None or not raw.strip():
        return Support(True)
    if not 1 <= page <= len(texts):
        return Support(False)
    text = texts[page - 1]
    s, e = obs["source"].get("char_start"), obs["source"].get("char_end")
    if s is not None and e is not None:
        ok = 0 <= s < e <= len(text) and _ws(text[s:e]) == _ws(raw)
        return Support(ok, s if ok else None, e if ok else None)
    matches = list(_token_regex(raw).finditer(text))
    for m in matches:  # prefer an occurrence no other field has claimed yet
        if (page, m.start(), m.end()) not in used:
            used.add((page, m.start(), m.end()))
            return Support(True, m.start(), m.end())
    if matches:
        return Support(True, matches[0].start(), matches[0].end())
    return Support(False)


# ------------------------------------------------------------------ normalization (FR-09, FR-10)
POWER_FIELDS = {"dc_kw_stated", "inverter_ac_kw"}
INT_FIELDS = {"service_amps", "module_w", "module_count", "inverter_count", "annual_consumption_kwh",
              "est_annual_production_kwh"}
_MONTHS = ("%B %d, %Y", "%b %d, %Y", "%d %b %Y", "%d %B %Y", "%Y-%m-%d")


def _to_iso(raw: str) -> str | None:
    m = SLASH_DATE.match(raw)
    if m:
        mo, d, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        try:
            return date(y, mo, d).isoformat()
        except ValueError:
            return None
    for fmt in _MONTHS:
        try:
            return datetime.strptime(raw.strip(), fmt).date().isoformat()
        except ValueError:
            continue
    return None


def normalize(field: str, raw: str | None, status: str) -> tuple[str | None, str, str]:
    """Returns (normalized, unit_status, final value_status). Never turns an uncertain value into a number."""
    if raw is None or status in ("Missing", "Unreadable", "Unsupported"):
        return None, "Ok", status
    raw = _ws(raw)
    if field in POWER_FIELDS:
        try:
            return str(parse_power_kw(raw)), "Ok", status
        except IncompatibleUnit:
            return None, "IncompatibleUnit", status
        except ValueError:
            return None, "Unparseable", status
    if field in INT_FIELDS:
        m = re.match(r"^\s*(\d[\d,]*)\b", raw)
        return (m.group(1).replace(",", ""), "Ok", status) if m else (None, "Unparseable", status)
    if field.endswith("_date") or field in ("preapproval_date", "ia_signed_date"):
        if date_status(raw) == "Ambiguous":
            return None, "Ok", "Ambiguous"
        iso = _to_iso(raw)
        return (iso, "Ok", status) if iso else (None, "Unparseable", status)
    return raw, "Ok", status


@lru_cache(maxsize=1)
def known_fields() -> frozenset[str]:
    return frozenset(SCHEMA["properties"]["observations"]["items"]["properties"]["field"]["enum"])
