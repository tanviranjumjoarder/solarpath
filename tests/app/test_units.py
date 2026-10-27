"""TC-10 (FR-10): power units, DC vs AC vs gross power rating, exact Decimal arithmetic."""
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from solarpath.domain.units import IncompatibleUnit, array_dc_kw, gross_power_rating_kw, parse_power_kw


@pytest.mark.parametrize("raw,kw", [
    ("7.29 kW DC", "7.29"),
    ("11,745 W DC", "11.745"),   # P03 pattern
    ("7.29kWdc", "7.29"),
    ("0.384 kW AC", "0.384"),
    ("6.0 kW", "6.0"),
    ("8000 W", "8"),
])
def test_power_parses_to_kw_without_rounding(raw, kw):
    assert parse_power_kw(raw) == Decimal(kw)


@pytest.mark.parametrize("raw", ["8.80 kWh", "8.8 kwh DC", "10,250 kWh", "12 MWh"])
def test_energy_units_are_rejected_where_power_is_required(raw):
    with pytest.raises(IncompatibleUnit):
        parse_power_kw(raw)


@pytest.mark.parametrize("raw", ["", "eight", "8 amps", "kW 8"])
def test_unparseable_power_is_rejected_not_guessed(raw):
    with pytest.raises(ValueError):
        parse_power_kw(raw)


def test_p12_style_arithmetic_is_exact():
    dc = array_dc_kw(20, 400)
    assert dc == Decimal("8") and str(dc.quantize(Decimal("0.001"))) == "8.000"
    gpr = gross_power_rating_kw(dc)
    assert gpr == Decimal("6.8") and str(gpr.quantize(Decimal("0.0001"))) == "6.8000"
    assert array_dc_kw(22, 400) == Decimal("8.8")  # the conflicting sheet from the P12 story


def test_dc_ac_and_gross_power_rating_stay_separate():
    # 30 modules of 405 W: DC 12.15 kW, GPR 10.3275 kW (not 12.15, not the inverter AC rating).
    dc = array_dc_kw(30, 405)
    assert dc == Decimal("12.15")
    assert gross_power_rating_kw(dc) == Decimal("10.3275")
    assert parse_power_kw("10 kW AC") != gross_power_rating_kw(dc)


@given(st.integers(min_value=1, max_value=60), st.integers(min_value=100, max_value=700))
def test_property_dc_equals_count_times_watts_over_1000(count, watts):
    dc = array_dc_kw(count, watts)
    assert dc * 1000 == count * watts
    assert gross_power_rating_kw(dc) == dc * Decimal("0.85")


@given(st.integers(min_value=1, max_value=30000))
def test_property_w_and_kw_agree(watts):
    assert parse_power_kw(f"{watts:,} W DC") == parse_power_kw(f"{Decimal(watts) / 1000} kW DC")
