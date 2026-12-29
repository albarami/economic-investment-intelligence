"""Exact arithmetic of the business size card (C24, MTH-87), on invented counts."""

from __future__ import annotations

import importlib
import importlib.util
from decimal import Decimal as D
from fractions import Fraction as F
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st


def calc() -> Any:
    assert importlib.util.find_spec("eii_core.calc.size_reads") is not None, (
        "the size arithmetic is not there"
    )
    return importlib.import_module("eii_core.calc.size_reads")


def test_the_fixture_of_mth_87_is_reproduced() -> None:
    size = calc()
    establishments = [D(100), D(40), D(15), D(5)]
    employees = [D(200), D(260), D(330), D(1210)]
    assert size.total(establishments) == D(160)
    assert size.total(employees) == D(2000)
    assert [size.share_percent(part, D(2000)) for part in employees] == [
        D("10.0"),
        D("13.0"),
        D("16.5"),
        D("60.5"),
    ]
    assert size.per_establishment(D(2000), D(160)) == D("12.5")


def test_half_of_a_tenth_goes_up_once_from_the_exact_value() -> None:
    size = calc()
    # 49 / 400 = 12.25 percent exactly: half up is 12.3, half even would be 12.2.
    assert size.share_percent(D(49), D(400)) == D("12.3")
    # 1 / 2000 = 0.05 percent: half up is 0.1; a share rounded first would be 0.0.
    assert size.share_percent(D(1), D(2000)) == D("0.1")
    # 49 / 4 = 12.25 employees for each establishment: 12.3.
    assert size.per_establishment(D(49), D(4)) == D("12.3")
    # 3 / 20 = 0.15: a binary float holds 0.1499..., the exact value goes up.
    assert size.per_establishment(D(3), D(20)) == D("0.2")
    # Just under the half stays down.
    assert size.share_percent(D(1249), D(10000)) == D("12.5")
    assert size.share_percent(D(12249), D(100000)) == D("12.2")
    # One decimal is kept, also when it is nought.
    assert str(size.share_percent(D(1), D(4))) == "25.0"
    assert str(size.per_establishment(D(8), D(4))) == "2.0"


def test_a_total_of_nought_gives_no_share_and_no_ratio() -> None:
    size = calc()
    assert size.share_percent(D(0), D(0)) is None
    assert size.per_establishment(D(55), D(0)) is None
    assert size.per_establishment(D(0), D(0)) is None
    # Nought of a held total is a share of nought, not a missing one.
    assert size.share_percent(D(0), D(7)) == D("0.0")
    assert size.per_establishment(D(0), D(7)) == D("0.0")
    assert size.total([]) == D(0)


def test_employees_without_an_establishment_are_unhoused() -> None:
    size = calc()
    assert size.unhoused(D(0), D(1)) is True
    assert size.unhoused(D(0), D(0)) is False
    assert size.unhoused(D(1), D(0)) is False
    assert size.unhoused(D(1), D(1)) is False
    for establishments, employees in ((D("0.5"), D(1)), (D(0), D(-1)), (0, D(1))):
        with pytest.raises(ValueError) as caught:
            size.unhoused(establishments, employees)
        assert caught.value.args == ("count_invalid",)


@pytest.mark.parametrize(
    "value",
    [D(-1), D("1.5"), D("NaN"), D("Infinity"), 3, 3.0, "3", None, True, F(3)],
    ids=[
        "negative",
        "fraction",
        "nan",
        "inf",
        "int",
        "float",
        "text",
        "none",
        "bool",
        "ratio",
    ],
)
def test_only_a_whole_count_enters(value: object) -> None:
    size = calc()
    for call in (
        lambda: size.total([D(1), value]),
        lambda: size.share_percent(value, D(4)),
        lambda: size.share_percent(D(1), value),
        lambda: size.per_establishment(value, D(4)),
        lambda: size.per_establishment(D(1), value),
        lambda: size.bars([D(1), value]),
    ):
        with pytest.raises(ValueError) as caught:
            call()
        assert caught.value.args == ("count_invalid",)


def test_a_part_larger_than_its_total_is_refused() -> None:
    size = calc()
    with pytest.raises(ValueError) as caught:
        size.share_percent(D(5), D(4))
    assert caught.value.args == ("part_exceeds_total",)
    assert size.share_percent(D(4), D(4)) == D("100.0")


def test_bars_are_whole_lengths_on_one_scale() -> None:
    size = calc()
    assert size.bars([D(2000), D(86), D(2086), D(1043)]) == [959, 41, 1000, 500]
    assert size.bars([D(0), D(0)]) == [0, 0]
    assert size.bars([]) == []
    # 1 / 2000 of the scale is half a step: it goes up.
    assert size.bars([D(1), D(2000)]) == [1, 1000]


def _half_up(value: F, places: int) -> D:
    """The oracle of the test: integer arithmetic only."""
    scaled = value * 10**places
    whole = (2 * scaled.numerator + scaled.denominator) // (2 * scaled.denominator)
    return D(whole).scaleb(-places)


@given(st.lists(st.integers(0, 10**9), min_size=1, max_size=6))
def test_parts_add_up_and_each_share_is_the_exact_part_rounded(
    parts: list[int],
) -> None:
    size = calc()
    counts = [D(part) for part in parts]
    whole = size.total(counts)
    assert whole == D(sum(parts))
    shares = [size.share_percent(count, whole) for count in counts]
    if sum(parts) == 0:
        assert shares == [None] * len(parts)
        return
    for part, share in zip(parts, shares, strict=True):
        assert share == _half_up(F(part, sum(parts)) * 100, 1)
        assert D(0) <= share <= D(100)
        assert share.as_tuple().exponent == -1
    # Shares are each rounded on their own: together they stay near a hundred.
    assert abs(sum(shares) - D(100)) <= D("0.05") * len(parts)


@given(st.integers(0, 10**9), st.integers(1, 10**9))
def test_the_ratio_is_the_exact_quotient_rounded(employees: int, sites: int) -> None:
    size = calc()
    ratio = size.per_establishment(D(employees), D(sites))
    assert ratio == _half_up(F(employees, sites), 1)
    assert ratio.as_tuple().exponent == -1


@given(st.lists(st.integers(0, 10**9), min_size=1, max_size=8))
def test_bars_keep_the_order_of_the_exact_values(values: list[int]) -> None:
    size = calc()
    bars = size.bars([D(value) for value in values])
    assert all(type(bar) is int and 0 <= bar <= 1000 for bar in bars)
    if max(values) > 0:
        assert bars[values.index(max(values))] == 1000
    for left, left_bar in zip(values, bars, strict=True):
        for right, right_bar in zip(values, bars, strict=True):
            if left <= right:
                assert left_bar <= right_bar
            if left == right:
                assert left_bar == right_bar
