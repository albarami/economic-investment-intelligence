"""Exact arithmetic of the national pay card, on invented cells."""

from __future__ import annotations

import importlib
import importlib.util
from decimal import Decimal as D
from fractions import Fraction as F
from typing import Any

import pytest


def calc() -> Any:
    assert importlib.util.find_spec("eii_core.calc.pay_reads") is not None, (
        "the pay arithmetic is not there"
    )
    return importlib.import_module("eii_core.calc.pay_reads")


def test_mean_is_weighted_by_the_workers_and_keeps_its_fraction() -> None:
    pay = calc()
    # (1 x 1000 + 3 x 2000) / 4 = 1750, not the plain 1500.
    assert pay.pay_mean([(D(1), D(1000)), (D(3), D(2000))]) == (4, F(1750))
    assert pay.pay_mean([(D(1), D(3000)), (D(2), D(3001))]) == (3, F(9002, 3))
    assert pay.pay_mean([(D(2), D("10.5"))]) == (2, F(21, 2))


def test_cells_without_workers_do_not_count_and_none_gives_no_mean() -> None:
    pay = calc()
    assert pay.pay_mean([(D(0), D(99999)), (D(2), D(10))]) == (2, F(10))
    assert pay.pay_mean([(D(0), D(99999))]) is None
    assert pay.pay_mean([]) is None


@pytest.mark.parametrize(
    ("cell", "reason"),
    [
        ((D(-1), D(5)), "invalid group cell"),
        ((D("1.5"), D(5)), "invalid group cell"),
        ((D(1), D(-5)), "invalid group cell"),
        ((D("NaN"), D(5)), "finite Decimal required"),
        ((D(1), D("Infinity")), "finite Decimal required"),
        ((1, D(5)), "finite Decimal required"),
    ],
)
def test_an_invalid_cell_is_refused(cell: Any, reason: str) -> None:
    pay = calc()
    with pytest.raises(ValueError, match=reason):
        pay.pay_mean([cell, (D(1), D(1))])
    # The same refusal when no cell has a worker, and for a cell without one.
    if type(cell[0]) is D and cell[0] == D(1):
        with pytest.raises(ValueError, match=reason):
            pay.pay_mean([(D(0), cell[1])])
    with pytest.raises(ValueError, match=reason):
        pay.pay_mean([cell, (D(0), D(1))])


def test_a_cell_is_missing_without_its_count_or_without_its_pay() -> None:
    pay = calc()
    assert pay.held_cell(D(4), D(900)) == (D(4), D(900))
    assert pay.held_cell(D(0), None) == (D(0), D(0))
    assert pay.held_cell(D(0), D(900)) == (D(0), D(900))
    assert pay.held_cell(D(4), None) is None
    assert pay.held_cell(None, D(900)) is None
    assert pay.held_cell(None, None) is None


def test_whole_riyal_rounds_once_half_up() -> None:
    pay = calc()
    assert pay.whole_riyal(F(2001, 2)) == 1001
    assert pay.whole_riyal(F(2003, 2)) == 1002
    assert pay.whole_riyal(F(10004999, 10000)) == 1000
    assert pay.whole_riyal(F(0)) == 0
    assert type(pay.whole_riyal(F(7, 2))) is int


def test_order_is_by_the_exact_mean_then_by_the_key() -> None:
    pay = calc()
    means = {"b": F(5), "a": F(5), "c": F(11, 2), "d": F(49999, 10000)}
    assert pay.pay_order(means) == ("c", "a", "b", "d")
    assert pay.pay_order({}) == ()


def test_bar_runs_from_nought_to_a_thousand_on_one_scale() -> None:
    pay = calc()
    assert pay.scale_end([F(3), F(7, 2), F(1)]) == F(7, 2)
    assert pay.scale_end([]) == F(0)
    assert pay.pay_bar(F(1), F(3)) == 333
    assert pay.pay_bar(F(1), F(2)) == 500
    assert pay.pay_bar(F(1, 2000), F(1)) == 1
    assert pay.pay_bar(F(7, 2), F(7, 2)) == 1000
    assert pay.pay_bar(F(1), F(0)) == 0
    assert pay.pay_bar(F(9), F(3)) == 1000
    for mean, end in ((1, F(3)), (F(1), 3), (D(1), F(3)), (F(1), D(3))):
        with pytest.raises(ValueError, match="exact fraction required"):
            pay.pay_bar(mean, end)
