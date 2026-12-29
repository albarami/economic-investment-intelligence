"""Invented December pay references; no private calibration input."""

from decimal import Decimal
from fractions import Fraction

from eii_custodian.worldgen.calibration.values import DeclaredFormat, rounded_median


def test_wages_exact_median_repair_even_example():
    from eii_custodian.worldgen.wages.levels import repair_median

    declared = DeclaredFormat(1, 1, Decimal("100"), "a" * 64)
    repaired = repair_median(
        [Fraction(n) for n in (2600, 2800, 3200, 3400)],
        Decimal("3000"),
        Decimal("0.01"),
        declared,
    )
    assert repaired == list(map(Decimal, (2600, 3000, 3000, 3400)))
    assert rounded_median(repaired, declared) == Decimal("3000")
