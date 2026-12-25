"""Invented monthly-rate ordering and ambiguity plants."""

from datetime import datetime
from decimal import Decimal

import pytest

from eii_custodian.linkage.refusals import LinkageRefusal
from eii_custodian.linkage.wages import Money, sum_month


def _money(basic: str) -> Money:
    return Money(Decimal("2.25"), Decimal(basic), Decimal("0.10"), Decimal("0.05"), 10)


@pytest.mark.parametrize("reverse", [False, True])
def test_conflicting_latest_basic_refused(reverse: bool) -> None:
    records = [("B", _money("3.00")), ("B", _money("4.00"))]
    if reverse:
        records.reverse()
    instant = datetime.fromisoformat("2026-01-31T00:00:00Z")
    with pytest.raises(LinkageRefusal, match=r"^AMBIGUOUS_BASIC_RATE$"):
        sum_month(records, (instant, instant))


def test_equal_latest_rates_are_unambiguous() -> None:
    instant = datetime.fromisoformat("2026-01-31T00:00:00Z")
    total, combined = sum_month(
        (("B", _money("3.00")), ("B", _money("3.00"))), (instant, instant)
    )
    assert total == Money(
        Decimal("4.50"), Decimal("3.00"), Decimal("0.20"), Decimal("0.10"), 20
    )
    assert combined == 2


def test_earlier_tie_does_not_override_unique_latest() -> None:
    early = datetime.fromisoformat("2026-01-15T00:00:00Z")
    late = datetime.fromisoformat("2026-01-31T00:00:00Z")
    total, _ = sum_month(
        (("B", _money("3.00")), ("B", _money("4.00")), ("B", _money("2.00"))),
        (early, early, late),
    )
    assert total.basic_salary == Decimal("2.00")
    assert total.net_salary == Decimal("6.75")


def test_empty_month_keeps_zero_totals() -> None:
    total, combined = sum_month((), ())
    assert total == Money(Decimal(0), Decimal(0), Decimal(0), Decimal(0), 0)
    assert combined == 0


@pytest.mark.parametrize("extra_time", [False, True])
def test_ordering_requires_one_timestamp_per_record(extra_time: bool) -> None:
    instant = datetime.fromisoformat("2026-01-31T00:00:00Z")
    times = (instant, instant) if extra_time else ()
    with pytest.raises(ValueError, match="zip"):
        sum_month((("B", _money("3.00")),), times)
