"""Exact arithmetic of the public-transport card, on invented counts."""

from __future__ import annotations

from decimal import Decimal as D
from fractions import Fraction as F
from itertools import combinations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from eii_core.calc import transit_reads as transit


def test_a_month_is_a_year_a_dash_and_one_of_twelve_months() -> None:
    assert transit.month("2024-01") == "2024-01"
    assert transit.month("2025-12") == "2025-12"


@pytest.mark.parametrize(
    "period",
    [
        "2025",
        "2025-13",
        "2025-00",
        "2025-1",
        "25-01",
        "2025/01",
        "2025-01-01",
        " 2025-01",
        "2025-01\n",
        "0999-01",
        "abcd-ef",
        # A month written in Arabic-Indic digits.
        "\u0662\u0660\u0662\u0665-\u0660\u0661",
        "",
        None,
        202501,
    ],
)
def test_a_period_of_another_form_is_refused(period: object) -> None:
    with pytest.raises(ValueError, match=r"^period_invalid$"):
        transit.month(period)


def test_a_count_of_users_is_a_whole_number_from_nought() -> None:
    assert transit.users(0) == D(0)
    assert transit.users(7375) == D(7375)
    assert type(transit.users(12)) is D


@pytest.mark.parametrize(
    "value", [-1, D("10.5"), D(10), 10.5, 10.0, "10", None, True, float("nan")]
)
def test_a_count_below_nought_or_not_whole_is_refused(value: object) -> None:
    with pytest.raises(ValueError, match=r"^count_invalid$"):
        transit.users(value)


def test_a_total_is_the_exact_sum_of_its_counts() -> None:
    assert transit.total([D(1000), D(5000), D(200)]) == D(6200)
    assert transit.total([]) == D(0)
    # The largest count that a store column holds, thirty-six times over: every
    # digit of the sum stands, and no float stands between the counts and it.
    large = D(2**63 - 1)
    assert transit.total([large] * 36) == D(36 * (2**63 - 1))
    assert transit.total([large, D(1)]) == D(2**63)
    with pytest.raises(ValueError, match=r"^finite Decimal required$"):
        transit.total([D(1), 2])  # type: ignore[list-item]


def test_the_earlier_month_is_the_same_month_one_year_before() -> None:
    assert transit.year_before("2026-02") == "2025-02"
    assert transit.year_before("2025-01") == "2024-01"
    assert transit.year_before("2024-12") == "2023-12"
    # Never the month before.
    assert transit.year_before("2026-02") != "2026-01"
    with pytest.raises(ValueError, match=r"^period_invalid$"):
        transit.year_before("2026")


def test_the_change_is_rounded_once_half_up_to_the_whole_percent() -> None:
    # 225 / 200 - 1 = +12.5 percent exactly: half up gives 13, half even 12.
    assert transit.change_percent(D(200), D(225)) == 13
    # 229 / 200 - 1 = +14.5 percent exactly: half up gives 15, half even 14.
    assert transit.change_percent(D(200), D(229)) == 15
    # 875 / 1000 - 1 = -12.5 percent exactly: half up is away from nought.
    assert transit.change_percent(D(1000), D(875)) == -13
    # 7500 / 6300 - 1 = +19.047... percent.
    assert transit.change_percent(D(6300), D(7500)) == 19
    # 8600 / 7500 - 1 = +14.666... percent.
    assert transit.change_percent(D(7500), D(8600)) == 15
    # 4 / 3 - 1 = +33.333... percent; 8 / 7 - 1 = +14.285... percent.
    assert transit.change_percent(D(3), D(4)) == 33
    assert transit.change_percent(D(7), D(8)) == 14
    assert transit.change_percent(D(1000), D(1005)) == 1
    assert transit.change_percent(D(1000), D(1004)) == 0
    assert transit.change_percent(D(1000), D(1000)) == 0
    assert transit.change_percent(D(5), D(0)) == -100
    assert type(transit.change_percent(D(200), D(225))) is int


def test_a_small_fall_rounds_to_nought_without_a_sign() -> None:
    change = transit.change_percent(D(1000), D(996))
    assert change == 0
    assert str(change) == "0"


def test_nought_in_the_earlier_month_gives_no_change() -> None:
    assert transit.change_percent(D(0), D(5)) is None
    assert transit.change_percent(D(0), D(0)) is None


@pytest.mark.parametrize(
    "pair",
    [
        (200, D(225)),
        (D(200), 225),
        (200.0, D(225)),
        # A nought that is not an exact count is refused too, never "no change".
        (0, D(225)),
        (0.0, D(225)),
        (False, D(225)),
    ],
)
def test_a_change_takes_exact_counts_alone(pair: tuple[object, object]) -> None:
    with pytest.raises(ValueError, match=r"^finite Decimal required$"):
        transit.change_percent(*pair)  # type: ignore[arg-type]


def test_bars_share_one_scale_that_ends_at_the_largest_value() -> None:
    # 875 / 7500 x 1000 = 116.67; 225 / 7500 x 1000 = 30 exactly.
    assert transit.bars([D(875), D(7500), D(225)]) == (117, 1000, 30)
    # 1 / 2000 x 1000 = 0.5 exactly: half up.
    assert transit.bars([D(1), D(2000)]) == (1, 1000)
    assert transit.bars([D(5)]) == (1000,)
    assert transit.bars([D(0), D(0)]) == (0, 0)
    assert transit.bars([]) == ()


@given(st.lists(st.integers(0, 10**9), min_size=1, max_size=40))
def test_bars_keep_the_order_of_the_exact_values(values: list[int]) -> None:
    bars = transit.bars([D(value) for value in values])
    assert len(bars) == len(values)
    assert all(type(bar) is int and 0 <= bar <= 1000 for bar in bars)
    if max(values) > 0:
        assert bars[values.index(max(values))] == 1000
    for (left, left_bar), (right, right_bar) in combinations(
        zip(values, bars, strict=True), 2
    ):
        if left <= right:
            assert left_bar <= right_bar
        if left >= right:
            assert left_bar >= right_bar


@given(st.integers(1, 10**9), st.integers(0, 10**9))
def test_a_change_is_the_exact_change_rounded_half_up(earlier: int, last: int) -> None:
    exact = F(last - earlier, earlier) * 100
    # The oracle works in whole numbers: half a percent goes away from nought.
    size = (2 * abs(exact.numerator) + exact.denominator) // (2 * exact.denominator)
    change = transit.change_percent(D(earlier), D(last))
    assert change == (-size if exact < 0 else size)
    assert abs(F(change) - exact) <= F(1, 2)


@given(st.lists(st.integers(0, 10**12), max_size=40))
def test_a_total_is_the_sum_of_whole_numbers(values: list[int]) -> None:
    assert transit.total([transit.users(value) for value in values]) == sum(values)
