"""Exact arithmetic of the public-transport card: whole sums, one change, bars.

A figure is the monthly users of one mode as the publisher counts them (users
a month, a whole count). A sum over modes or over months stays a whole count
of the same unit. The change of one month against another is users a month
over users a month, less one, in percent: the one rounded figure. A bar is a
dimensionless thousandth of the largest value of its own scale.
"""

import re
from collections.abc import Iterable, Sequence
from decimal import Decimal

from eii_core.calc.market_reads import add_exact, bar_length

from .public_series import growth, rounded

MONTH = re.compile(r"[1-9][0-9]{3}-(?:0[1-9]|1[0-2])")


def month(period: object) -> str:
    """A published month, a year and one of its twelve months, as YYYY-MM."""
    if type(period) is not str or MONTH.fullmatch(period) is None:
        raise ValueError("period_invalid")
    return period


def users(value: object) -> Decimal:
    """One published count of users: a whole number, nought or more."""
    if type(value) is not int or value < 0:
        raise ValueError("count_invalid")
    return Decimal(value)


def total(values: Iterable[Decimal]) -> Decimal:
    """The exact sum of whole counts of users."""
    out = Decimal(0)
    for value in values:
        out = add_exact(out, value)
    return out


def year_before(period: str) -> str:
    """The same month one year before `period`, never the month before it."""
    return f"{int(month(period)[:4]) - 1:04d}{period[4:]}"


def change_percent(earlier: Decimal, last: Decimal) -> int | None:
    """The change from the earlier month to the last, in whole percent.

    Rounded once, half up, from the exact counts. Nought in the earlier month
    gives no change.
    """
    if type(earlier) is not Decimal or type(last) is not Decimal:
        raise ValueError("finite Decimal required")
    if earlier == 0:
        return None
    return int(rounded(growth(earlier, last), 0))


def bars(values: Sequence[Decimal]) -> tuple[int, ...]:
    """Whole lengths from 0 to 1000 on one scale: its largest value is its end."""
    end = max(values, default=Decimal(0))
    return tuple(bar_length(value, end) for value in values)
