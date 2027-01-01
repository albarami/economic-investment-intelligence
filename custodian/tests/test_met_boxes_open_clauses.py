"""Remaining behavioral demands of S4-T03, using invented inputs only."""

from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import pytest
from custodian.tests.test_wages_mean_grain import _two_groups
from custodian.tests.worldgen.test_stock_key_pair import (
    ESTABLISHMENT_ONE,
    ESTABLISHMENT_TWO,
    ROW_ONE,
    _row,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.stock import validate_stock
from eii_custodian.worldgen.wages.levels import spread_series

# One place of the body of an invented registration, and another character there.
CHANGES = st.tuples(
    st.integers(min_value=4, max_value=len(ROW_ONE) - 1),
    st.sampled_from(tuple("Abcdefghijklmnopqrstuvwxyz")),
)
PERSON = "SYN-P-7WVJ2T3C"


def _changed(place: int, character: str) -> str:
    return ROW_ONE[:place] + character + ROW_ONE[place + 1 :]


@pytest.mark.parametrize("basis", ["basic", "net"])
@pytest.mark.parametrize("percentile", ["p10", "p50", "p90"])
def test_missing_percentile_refuses_even_with_another_complete_cell(
    tmp_path: Path, basis: str, percentile: str
) -> None:
    inputs = _two_groups(tmp_path)
    table, spec = inputs["further"].salary, inputs["pay_format"]
    first, second = ("1", "A", "micro"), ("2", "A", "micro")
    needed = {first, second}
    series = spread_series(table, spec, needed)
    # QAR/month: the cells deliberately have different basic upper endpoints.
    assert series[first, "basic"][-1][1] == Fraction(3200)
    assert series[second, "basic"][-1][1] == Fraction(3100)
    left = tuple(
        row
        for row in table.rows
        if (row["occ"], row["basis"], row["pct"]) != ("1", basis, percentile)
    )
    assert len(left) == len(table.rows) - 1
    missing = replace(table, rows=left)
    with pytest.raises(WorldRefusal, match=r"^PAY_SPREAD_INVALID$"):
        spread_series(missing, spec, needed)


@settings(derandomize=True)
@given(change=CHANGES)
def test_registration_membership_requires_every_character(
    change: tuple[int, str],
) -> None:
    keys = {ESTABLISHMENT_ONE: ROW_ONE}
    row = _row(PERSON, ESTABLISHMENT_ONE, ROW_ONE)
    validate_stock((row,), keys)
    changed = {**row, "registration_number": _changed(*change)}
    with pytest.raises(WorldRefusal, match=r"^registration_unknown$"):
        validate_stock((changed,), keys)


@settings(derandomize=True)
@given(change=CHANGES)
def test_registration_ownership_requires_every_character(
    change: tuple[int, str],
) -> None:
    other = _changed(*change)
    keys = {ESTABLISHMENT_ONE: ROW_ONE, ESTABLISHMENT_TWO: other}
    row = _row(PERSON, ESTABLISHMENT_ONE, ROW_ONE)
    validate_stock((row,), keys)
    changed = {**row, "registration_number": other}
    with pytest.raises(WorldRefusal, match=r"^registration_other_company$"):
        validate_stock((changed,), keys)
