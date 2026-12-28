"""Exact arithmetic of the visits card: one year, one order, one scale, one change.

Every figure is a whole count of visits as the publisher printed it. A year of
a monthly series is the exact sum of its twelve months and nothing less: a
month without a figure is missing, never nought. A change is a percentage of
the year directly before, rounded once, half up, from the exact counts.
"""

from collections.abc import Iterable, Mapping
from decimal import Decimal
from fractions import Fraction

from eii_core.calc.market_reads import add_exact, bar_length

from .public_series import rounded

MONTHS_IN_YEAR = 12
HUNDRED = 100


def _whole(value: object) -> int:
    """A published count: a whole number of nought or more."""
    if type(value) is not int or value < 0:
        raise ValueError("whole_count_required")
    return value


def _year(text: object) -> int:
    if type(text) is not str or len(text) != 4 or not text.isascii():
        raise ValueError("period_invalid")
    if not text.isdigit() or text[0] == "0":
        raise ValueError("period_invalid")
    return int(text)


def months_of(year: str) -> tuple[str, ...]:
    """The twelve calendar months of one year as YYYY-MM, oldest first."""
    _year(year)
    return tuple(f"{year}-{month:02d}" for month in range(1, MONTHS_IN_YEAR + 1))


def year_before(year: str) -> str:
    """The calendar year directly before `year`."""
    return f"{_year(year) - 1:04d}"


def years_between(first: str, last: str) -> tuple[str, ...]:
    """Every calendar year from `first` to `last`, both included, oldest first."""
    return tuple(f"{year:04d}" for year in range(_year(first), _year(last) + 1))


def last_years(periods: Iterable[str], count: int) -> tuple[str, ...]:
    """The newest `count` calendar years that hold a period, oldest first."""
    if type(count) is not int or count < 1:
        raise ValueError("period_invalid")
    held = sorted({period[:4] for period in periods})
    for year in held:
        _year(year)
    return tuple(held[-count:])


def year_sum(months: Mapping[str, int], year: str) -> int | None:
    """The exact sum of the twelve months of `year`; None when one is missing."""
    total = Decimal(0)
    for month in months_of(year):
        if month not in months:
            return None
        total = add_exact(total, Decimal(_whole(months[month])))
    return int(total)


def newest_complete_year(months_by_venue: Mapping[str, Iterable[str]]) -> str | None:
    """The newest calendar year in which at least one venue holds all twelve
    months; None when no venue holds a whole year."""
    complete: set[str] = set()
    for months in months_by_venue.values():
        held = set(months)
        for year in {month[:4] for month in held}:
            if held.issuperset(months_of(year)):
                complete.add(year)
    return max(complete, default=None)


def visit_order(
    values: Mapping[str, int | None], numbers: Mapping[str, int]
) -> tuple[str, ...]:
    """Keys by the exact count, highest first, then by the number of the key;
    after them the keys without a count, by the number of the key. Two keys of
    one number stand in the order of their text."""
    counted = [key for key, value in values.items() if value is not None]
    without = [key for key, value in values.items() if value is None]
    counted.sort(key=lambda key: (-_whole(values[key]), numbers[key], key))
    without.sort(key=lambda key: (numbers[key], key))
    return (*counted, *without)


def scale_end(values: Iterable[int]) -> int:
    """The end of one scale: its largest exact count, or nought without one."""
    return max((_whole(value) for value in values), default=0)


def visit_bar(value: int, end: int) -> int:
    """Whole length from 0 to 1000 of an exact count on the scale that ends at `end`."""
    return bar_length(Decimal(_whole(value)), Decimal(_whole(end)))


def change_percent(last: int, before: int) -> int | None:
    """The change of `last` against `before` in whole percent, rounded once,
    half up, from the exact counts; None when the earlier count is nought."""
    if _whole(before) == 0:
        return None
    return int(rounded(Fraction(_whole(last) - before, before) * HUNDRED, 0))
