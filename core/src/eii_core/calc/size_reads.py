"""Exact arithmetic of the business size card (C24, MTH-87).

Every value is a whole count of one table, one activity and one year:
establishments, which are sites, or employees. A share is percent of the
pair's own total of that year, employees for each establishment is a ratio,
and a bar is a whole length from 0 to 1000 without a unit. A share and a
ratio stay exact fractions until their single rounding, half up, to one
decimal.
"""

from collections.abc import Sequence
from decimal import Decimal

from eii_core.calc.market_reads import add_exact, bar_length

from .public_series import ratio, rounded

PERCENT = 100
PLACES = 1


def whole_count(value: Decimal) -> Decimal:
    """A published count: a finite whole number of nought or more."""
    if (
        type(value) is not Decimal
        or not value.is_finite()
        or value < 0
        or value != value.to_integral_value()
    ):
        raise ValueError("count_invalid")
    return value


def total(parts: Sequence[Decimal]) -> Decimal:
    """The exact sum of the counts of one indicator over the bands of a year."""
    whole = Decimal(0)
    for part in parts:
        whole = add_exact(whole, whole_count(part))
    return whole


def share_percent(part: Decimal, whole: Decimal) -> Decimal | None:
    """Count over the total of the same count, times a hundred; one decimal.

    A total of nought has no share. A part is never more than its total.
    """
    if whole_count(part) > whole_count(whole):
        raise ValueError("part_exceeds_total")
    if whole == 0:
        return None
    return Decimal(rounded(ratio(part, whole) * PERCENT, PLACES))


def per_establishment(employees: Decimal, establishments: Decimal) -> Decimal | None:
    """Employees over establishments; one decimal. None without establishments."""
    if whole_count(establishments) == 0:
        whole_count(employees)
        return None
    return Decimal(rounded(ratio(whole_count(employees), establishments), PLACES))


def unhoused(establishments: Decimal, employees: Decimal) -> bool:
    """Whether employees are published where no establishment is."""
    return whole_count(establishments) == 0 and whole_count(employees) > 0


def bars(values: Sequence[Decimal]) -> list[int]:
    """Whole lengths from 0 to 1000 on the one scale that ends at the largest."""
    end = max((whole_count(value) for value in values), default=Decimal(0))
    return [bar_length(value, end) for value in values]
