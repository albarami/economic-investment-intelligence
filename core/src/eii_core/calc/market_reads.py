"""Exact arithmetic for the country-question cards: headings, sums, bars."""

from collections.abc import Mapping, Sequence
from decimal import Decimal
from fractions import Fraction

from .public_series import rounded

HEADING_LEN = 4
MILLION = Decimal(1_000_000)
BAR_MAX = 1000
TOP_ORIGINS = 10
MONTHS_IN_YEAR = 12
OCCUPANCY_SCALE = Decimal(100)
WINDOW_MONTHS = 24
UNDATED = "UNDATED"


def heading_of(tariff_code: str) -> str:
    """A heading is the first four digits of the published tariff code."""
    if type(tariff_code) is not str or len(tariff_code) < HEADING_LEN:
        raise ValueError("tariff_heading_invalid")
    return tariff_code[:HEADING_LEN]


def in_headings(tariff_code: str, headings: Sequence[str]) -> bool:
    return heading_of(tariff_code) in set(headings)


def year_of(period: str) -> str:
    if type(period) is not str or len(period) < 4:
        raise ValueError("period_invalid")
    return period[:4]


def month_of(period: str) -> str:
    if type(period) is not str or len(period) != 7 or period[4] != "-":
        raise ValueError("period_invalid")
    return period


def add_exact(left: Decimal, right: Decimal) -> Decimal:
    if type(left) is not Decimal or type(right) is not Decimal:
        raise ValueError("finite Decimal required")
    return left + right


def million_half_up(value_qar: Decimal) -> Decimal:
    """Million riyals, one decimal, rounded once, half up."""
    if type(value_qar) is not Decimal:
        raise ValueError("finite Decimal required")
    return Decimal(rounded(value_qar / MILLION, 1))


def bar_length(value: Decimal, scale_end: Decimal) -> int:
    """Whole length from 0 to 1000. The largest value of the scale is 1000."""
    if type(value) is not Decimal or type(scale_end) is not Decimal:
        raise ValueError("finite Decimal required")
    if scale_end == 0:
        return 0
    length = int(Decimal(rounded(Fraction(value) / Fraction(scale_end) * BAR_MAX, 0)))
    if length < 0:
        return 0
    if length > BAR_MAX:
        return BAR_MAX
    return length


def origin_split(
    totals: Mapping[str, Decimal],
) -> tuple[tuple[tuple[str, Decimal], ...], Decimal]:
    """Ten largest origins by exact value, then by code; others is the rest."""
    ordered = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    top = tuple(ordered[:TOP_ORIGINS])
    rest = ordered[TOP_ORIGINS:]
    others = sum((value for _, value in rest), Decimal("0.00"))
    return top, others


def complete_years(months_by_year: Mapping[str, set[str]]) -> tuple[str, ...]:
    """A year is complete when all twelve months of the headings are present."""
    complete = []
    for year in sorted(months_by_year):
        expected = {f"{year}-{month:02d}" for month in range(1, MONTHS_IN_YEAR + 1)}
        if months_by_year[year] >= expected:
            complete.append(year)
    return tuple(complete)


def months_between(first: str, last: str) -> tuple[str, ...]:
    """Every month from first to last, inclusive, as YYYY-MM."""
    start_year, start_month = int(first[:4]), int(first[5:7])
    end_year, end_month = int(last[:4]), int(last[5:7])
    out: list[str] = []
    year, month = start_year, start_month
    while (year, month) <= (end_year, end_month):
        out.append(f"{year}-{month:02d}")
        month += 1
        if month == 13:
            month = 1
            year += 1
    return tuple(out)


def months_ending(last: str, count: int) -> tuple[str, ...]:
    """The `count` calendar months that end at `last`, oldest first."""
    if type(last) is not str or len(last) != 7 or last[4] != "-":
        raise ValueError("period_invalid")
    if type(count) is not int or count < 1:
        raise ValueError("period_invalid")
    year, month = int(last[:4]), int(last[5:7])
    month -= count - 1
    while month <= 0:
        month += MONTHS_IN_YEAR
        year -= 1
    return months_between(f"{year}-{month:02d}", last)


def dated_period(period: str) -> bool:
    """A published month is YYYY-MM; UNDATED belongs to no window."""
    return (
        type(period) is str
        and len(period) == 7
        and period[4] == "-"
        and period != UNDATED
    )


def newest_shared_period(periods_by_group: Sequence[set[str]]) -> str | None:
    """The newest period that every group holds; None when none is shared."""
    if not periods_by_group:
        return None
    shared = set.intersection(*periods_by_group) if periods_by_group else set()
    if not shared:
        return None
    return max(shared)
