"""Power units (FR-10). Decimal only, no rounding; kWh is never accepted where power is required."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

GPR_FACTOR = Decimal("0.85")  # gross power rating = DC x 0.85 (FR-10)


class IncompatibleUnit(ValueError):
    pass


_NUM = r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
_POWER = re.compile(rf"^\s*{_NUM}\s*(kW|W)(?:\s*(?:dc|ac))?\s*$", re.I)
_ENERGY = re.compile(rf"^\s*{_NUM}\s*(kWh|MWh|Wh)\b", re.I)


def parse_power_kw(raw: str) -> Decimal:
    if _ENERGY.match(raw or ""):
        raise IncompatibleUnit(f"energy unit where power is required: {raw!r}")
    m = _POWER.match(raw or "")
    if not m:
        raise ValueError(f"not a power value: {raw!r}")
    try:
        n = Decimal(m.group(1).replace(",", ""))
    except InvalidOperation as e:  # pragma: no cover - the regex already guarantees digits
        raise ValueError(raw) from e
    return n / 1000 if m.group(2).lower() == "w" else n


def array_dc_kw(module_count: int, module_watts: int) -> Decimal:
    return Decimal(module_count) * Decimal(module_watts) / 1000


def gross_power_rating_kw(dc_kw: Decimal) -> Decimal:
    return dc_kw * GPR_FACTOR
