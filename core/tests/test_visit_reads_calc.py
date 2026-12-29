"""Exact arithmetic of the visits card, on invented counts."""

from __future__ import annotations

import importlib
import importlib.util
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st


def calc() -> Any:
    assert importlib.util.find_spec("eii_core.calc.visit_reads") is not None, (
        "the visits arithmetic is not there"
    )
    return importlib.import_module("eii_core.calc.visit_reads")


def year(value: int | None, *, without: int | None = None) -> dict[str, int]:
    return {
        f"2024-{month:02d}": value
        for month in range(1, 13)
        if value is not None and month != without
    }


def test_a_year_is_the_exact_sum_of_its_twelve_months_and_nothing_less() -> None:
    visits = calc()
    assert visits.months_of("2024")[0] == "2024-01"
    assert visits.months_of("2024")[-1] == "2024-12"
    assert len(visits.months_of("2024")) == 12
    assert visits.year_sum(year(7), "2024") == 84
    # A published nought counts; a month without a figure is not nought.
    assert visits.year_sum({**year(7), "2024-03": 0}, "2024") == 77
    assert visits.year_sum(year(7, without=3), "2024") is None
    assert visits.year_sum(year(7), "2023") is None
    assert visits.year_sum({}, "2024") is None
    big = 9_007_199_254_740_993  # no float holds it
    assert visits.year_sum(year(big), "2024") == 12 * big


@pytest.mark.parametrize("value", [-1, 1.0, "7", True, None])
def test_a_count_that_is_no_whole_number_of_nought_or_more_is_refused(
    value: Any,
) -> None:
    visits = calc()
    with pytest.raises(ValueError, match=r"^whole_count_required$"):
        visits.year_sum({**year(7), "2024-03": value}, "2024")
    with pytest.raises(ValueError, match=r"^whole_count_required$"):
        visits.visit_bar(value, 10)
    with pytest.raises(ValueError, match=r"^whole_count_required$"):
        visits.change_percent(value, 10)
    with pytest.raises(ValueError, match=r"^whole_count_required$"):
        visits.change_percent(10, value)
    if value is not None:  # in an order, None is a key without a count
        with pytest.raises(ValueError, match=r"^whole_count_required$"):
            visits.visit_order({"a": value, "b": 1}, {"a": 1, "b": 2})


@pytest.mark.parametrize("text", ["24", "02024", "2024-01", "0999", "20x4", 2024, ""])
def test_a_year_of_another_form_is_refused(text: Any) -> None:
    visits = calc()
    with pytest.raises(ValueError, match=r"^period_invalid$"):
        visits.months_of(text)
    with pytest.raises(ValueError, match=r"^period_invalid$"):
        visits.year_before(text)
    with pytest.raises(ValueError, match=r"^period_invalid$"):
        visits.years_between(text, "2024")


def test_the_years_and_the_year_directly_before() -> None:
    visits = calc()
    assert visits.year_before("2024") == "2023"
    assert visits.year_before("2000") == "1999"
    assert visits.years_between("2020", "2023") == ("2020", "2021", "2022", "2023")
    assert visits.years_between("2024", "2024") == ("2024",)
    assert visits.years_between("2024", "2023") == ()
    held = ["2015-03", "2017-01", "2017-02", "2018-12", "2021-06"]
    assert visits.last_years(held, 3) == ("2017", "2018", "2021")
    assert visits.last_years(held, 9) == ("2015", "2017", "2018", "2021")
    assert visits.last_years([], 3) == ()
    with pytest.raises(ValueError, match=r"^period_invalid$"):
        visits.last_years(held, 0)


def test_the_newest_year_in_which_one_venue_holds_twelve_months() -> None:
    visits = calc()
    whole_2023 = [f"2023-{m:02d}" for m in range(1, 13)]
    whole_2024 = [f"2024-{m:02d}" for m in range(1, 13)]
    assert visits.newest_complete_year({"a": whole_2023, "b": whole_2023}) == "2023"
    # One venue with its twelve months is enough for the newer year.
    assert (
        visits.newest_complete_year(
            {"a": [*whole_2023, *whole_2024], "b": [*whole_2023, *whole_2024[:11]]}
        )
        == "2024"
    )
    assert (
        visits.newest_complete_year({"a": whole_2024[1:], "b": whole_2023[:11]}) is None
    )
    assert visits.newest_complete_year({}) is None


def test_the_order_stands_on_the_exact_counts_then_on_the_number_of_the_key() -> None:
    visits = calc()
    numbers = {"k10": 10, "k2": 2, "k3": 3, "k7": 7, "k1": 1}
    values = {"k10": 201, "k2": 201, "k3": 202, "k7": None, "k1": None}
    # 202 first; the two of 201 by the number, 2 before 10, not by the text;
    # then those without a count, by the number.
    assert visits.visit_order(values, numbers) == ("k3", "k2", "k10", "k1", "k7")
    assert visits.visit_order({}, {}) == ()
    # Two keys of one number stand in the order of their text.
    same = {"b:1": 5, "a:1": 5, "d:1": None, "c:1": None}
    assert visits.visit_order(same, dict.fromkeys(same, 1)) == (
        "a:1",
        "b:1",
        "c:1",
        "d:1",
    )


def test_the_bar_and_the_end_of_its_scale() -> None:
    visits = calc()
    assert visits.scale_end([3, 2000, 7]) == 2000
    assert visits.scale_end([]) == 0
    assert visits.visit_bar(2000, 2000) == 1000
    assert visits.visit_bar(201, 2000) == 101  # 100.5, half up
    assert visits.visit_bar(200, 2000) == 100
    assert visits.visit_bar(0, 2000) == 0
    # A scale of noughts has no end: every bar is nought.
    assert visits.visit_bar(0, 0) == 0


def test_the_change_is_rounded_once_half_up_from_the_exact_counts() -> None:
    visits = calc()
    assert visits.change_percent(201, 200) == 1  # 0.5 exactly
    assert visits.change_percent(1001, 1000) == 0  # 0.1
    assert visits.change_percent(2013, 2000) == 1  # 0.65
    assert visits.change_percent(199, 200) == -1  # -0.5 exactly, half away
    assert visits.change_percent(1560, 1560) == 0
    assert visits.change_percent(780, 1560) == -50
    assert visits.change_percent(0, 7) == -100
    assert visits.change_percent(2000, 1300) == 54  # 53.8
    # Nought in the earlier year: no percentage of nought.
    assert visits.change_percent(5, 0) is None
    assert visits.change_percent(0, 0) is None


@given(st.integers(0, 10**12), st.integers(1, 10**12))
def test_any_change_is_the_nearest_whole_percent(last: int, before: int) -> None:
    visits = calc()
    percent = visits.change_percent(last, before)
    # |100 (last - before) / before - percent| <= 1/2, in whole numbers.
    assert abs(200 * (last - before) - 2 * percent * before) <= before
    assert (percent > 0) == (200 * (last - before) >= before)


@given(st.lists(st.integers(0, 10**9), min_size=1, max_size=8))
def test_any_bar_keeps_the_order_of_the_counts(values: list[int]) -> None:
    visits = calc()
    end = visits.scale_end(values)
    bars = [visits.visit_bar(value, end) for value in sorted(values, reverse=True)]
    assert bars == sorted(bars, reverse=True)
    assert all(0 <= bar <= 1000 for bar in bars)
    assert bars[0] == (1000 if end else 0)
