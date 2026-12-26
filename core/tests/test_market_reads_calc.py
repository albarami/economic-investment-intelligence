"""Exact import sums, million rounding, bars and heading membership."""

from decimal import Decimal

from eii_core.calc.market_reads import (
    bar_length,
    heading_of,
    million_half_up,
    origin_split,
)


def test_heading_is_the_first_four_digits() -> None:
    assert heading_of("901811110") == "9018"
    assert heading_of("901800000001") == "9018"
    assert heading_of("9017") == "9017"


def test_million_rounds_once_half_up() -> None:
    assert million_half_up(Decimal("186000000.50")) == Decimal("186.0")
    assert million_half_up(Decimal("1250000.00")) == Decimal("1.3")
    assert million_half_up(Decimal("1249999.99")) == Decimal("1.2")


def test_bar_is_zero_to_thousand_and_keeps_order() -> None:
    scale = Decimal("200.00")
    assert bar_length(Decimal("200.00"), scale) == 1000
    assert bar_length(Decimal("100.00"), scale) == 500
    assert bar_length(Decimal("0.00"), scale) == 0
    assert bar_length(Decimal("50.00"), Decimal("0.00")) == 0


def test_ten_origins_and_others_equal_the_year() -> None:
    totals = {f"O{index:02d}": Decimal(20 - index) for index in range(12)}
    year = sum(totals.values(), Decimal("0"))
    top, others = origin_split(totals)
    assert len(top) == 10
    assert [code for code, _ in top] == [f"O{index:02d}" for index in range(10)]
    assert sum((value for _, value in top), Decimal("0")) + others == year
