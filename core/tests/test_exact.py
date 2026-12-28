"""Known arithmetic for exact sums and calibration predicates."""

from decimal import Context, Decimal, Inexact, Rounded, localcontext

import pytest

from eii_core.calc.exact import (
    exact_add,
    positive_amount,
    sum_mapped_cells,
    unit_share,
    worker_weight,
)


def test_exact_add_ignores_a_reduced_context() -> None:
    big = Decimal("1" + "0" * 30)
    with localcontext(Context(prec=6)):
        total = exact_add(big, Decimal(1))
    with localcontext(Context(prec=80, traps=[Inexact, Rounded])):
        assert total == big + Decimal(1)


def test_sum_mapped_cells_folds_activities_and_a_repeated_category() -> None:
    rows = (
        ("src_a", "cat_q", Decimal(2)),
        ("src_b", "cat_q", Decimal(3)),
        ("src_a", "cat_q", Decimal(1)),
        ("src_a", "cat_n", Decimal(4)),
    )
    totals, unmapped = sum_mapped_cells(
        rows,
        {"src_a": "target", "src_b": "target"},
        {"cat_q": "g_q", "cat_n": "g_n"},
        frozenset({"g_q", "g_n"}),
    )
    assert unmapped == ()
    assert totals == {("target", "g_q"): Decimal(6), ("target", "g_n"): Decimal(4)}


def test_sum_mapped_cells_lists_an_unmapped_activity() -> None:
    totals, unmapped = sum_mapped_cells(
        (("src_a", "cat_q", Decimal(2)),),
        {},
        {"cat_q": "g_q"},
        frozenset({"g_q"}),
    )
    assert totals == {}
    assert unmapped == ("src_a",)


def test_worker_weight_skips_zero_and_refuses_a_bad_count() -> None:
    assert worker_weight(Decimal(4)) == Decimal(4)
    assert worker_weight(Decimal(0)) is None
    with pytest.raises(ValueError, match="count"):
        worker_weight(Decimal("-1"))


def test_amount_and_share_predicates() -> None:
    assert positive_amount(Decimal("1.5")) is True
    assert positive_amount(Decimal(0)) is False
    assert unit_share(Decimal("0.5")) is True
    assert unit_share(Decimal(0)) is True
    assert unit_share(Decimal(1)) is True
    assert unit_share(Decimal("1.5")) is False
