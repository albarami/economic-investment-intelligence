"""Known arithmetic for summing source categories into existing groups."""

from decimal import Decimal

import pytest

from eii_core.calc.public_series import aggregate_counts


def test_aggregate_counts_sums_mapped_sources_only() -> None:
    totals, unmapped = aggregate_counts(
        {
            "sentinel_alpha": Decimal(3),
            "sentinel_beta": Decimal(5),
            "sentinel_gamma": Decimal(7),
        },
        {"sentinel_alpha": "g1", "sentinel_beta": "g1"},
        frozenset({"g1", "g2"}),
    )
    assert totals == {"g1": Decimal(8)}
    assert "g2" not in totals
    assert unmapped == ("sentinel_gamma",)


def test_aggregate_counts_does_not_split_a_source_across_groups() -> None:
    totals, unmapped = aggregate_counts(
        {"q_bucket": Decimal(2), "n_bucket": Decimal(8)},
        {"q_bucket": "g_q", "n_bucket": "g_n"},
        frozenset({"g_q", "g_n", "g_a", "g_b"}),
    )
    assert totals == {"g_q": Decimal(2), "g_n": Decimal(8)}
    assert unmapped == ()
    assert "g_a" not in totals
    assert "g_b" not in totals


def test_aggregate_counts_leaves_an_outside_target_unmapped() -> None:
    totals, unmapped = aggregate_counts(
        {"q_bucket": Decimal(2), "n_bucket": Decimal(8)},
        {"q_bucket": "g_q", "n_bucket": "g_n"},
        frozenset({"g_q", "g_a", "g_b"}),
    )
    assert totals == {"g_q": Decimal(2)}
    assert unmapped == ("n_bucket",)
    assert Decimal(4) not in totals.values()


def test_aggregate_counts_rejects_a_non_decimal_count() -> None:
    with pytest.raises(ValueError, match="count"):
        aggregate_counts({"sentinel_alpha": "3"}, {}, frozenset({"g1"}))


def test_aggregate_counts_rejects_a_non_finite_count() -> None:
    with pytest.raises(ValueError, match="count"):
        aggregate_counts({"sentinel_alpha": Decimal("NaN")}, {}, frozenset({"g1"}))


def test_aggregate_counts_rejects_a_negative_count() -> None:
    with pytest.raises(ValueError, match="count"):
        aggregate_counts({"sentinel_alpha": Decimal("-1")}, {}, frozenset({"g1"}))


def test_aggregate_counts_stays_exact_when_the_context_is_reduced() -> None:
    from decimal import Context, Inexact, Rounded, localcontext

    big = Decimal("1" + "0" * 30)
    with localcontext(Context(prec=6)):
        totals, unmapped = aggregate_counts(
            {"left": big, "right": Decimal(1)},
            {"left": "g", "right": "g"},
            frozenset({"g"}),
        )
    assert unmapped == ()
    with localcontext(Context(prec=80, traps=[Inexact, Rounded])):
        assert totals["g"] == big + Decimal(1)
