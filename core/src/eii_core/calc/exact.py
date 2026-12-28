"""Exact decimal sums. The ambient decimal context never rounds them."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Context, Decimal, Inexact, Rounded, localcontext


def _parts(value: Decimal) -> tuple[int, int]:
    sign, digits, exponent = value.as_tuple()
    if not isinstance(exponent, int):
        raise ValueError("count")
    coefficient = 0
    for digit in digits:
        coefficient = coefficient * 10 + digit
    if sign:
        coefficient = -coefficient
    return coefficient, exponent


def _from_parts(coefficient: int, exponent: int) -> Decimal:
    sign = 1 if coefficient < 0 else 0
    text = str(abs(coefficient))
    digits = tuple(int(char) for char in text)
    context = Context(prec=max(len(digits), 1), traps=[Inexact, Rounded])
    with localcontext(context):
        value = Decimal((sign, digits, exponent))
        checked = value + Decimal(0)
    if not checked.is_finite():
        raise ValueError("count")
    return checked


def exact_add(left: Decimal, right: Decimal) -> Decimal:
    """Add two finite Decimals without the ambient precision."""
    if type(left) is not Decimal or type(right) is not Decimal:
        raise ValueError("count")
    if not left.is_finite() or not right.is_finite():
        raise ValueError("count")
    left_coeff, left_exp = _parts(left)
    right_coeff, right_exp = _parts(right)
    exponent = min(left_exp, right_exp)
    total = left_coeff * 10 ** (left_exp - exponent)
    total += right_coeff * 10 ** (right_exp - exponent)
    return _from_parts(total, exponent)


def require_number(value: object) -> Decimal:
    """Accept an int or a finite Decimal. Refuse every other value."""
    if type(value) is int:
        number = Decimal(value)
    elif type(value) is Decimal:
        number = value
    else:
        raise ValueError("count")
    if not number.is_finite():
        raise ValueError("count")
    return number


def worker_weight(count: object) -> Decimal | None:
    """Return a positive worker count. Zero selects nothing."""
    number = require_number(count)
    if number < 0:
        raise ValueError("count")
    if number == 0:
        return None
    return number


def positive_amount(value: Decimal) -> bool:
    """Whether a finite Decimal amount is strictly positive."""
    if type(value) is not Decimal or not value.is_finite():
        return False
    return value > 0


def unit_share(value: Decimal) -> bool:
    """Whether a finite Decimal share lies on the closed unit interval."""
    if type(value) is not Decimal or not value.is_finite():
        return False
    zero = Decimal(0)
    return zero <= value <= Decimal(1)


def sum_mapped_cells(
    rows: Sequence[tuple[str, str, Decimal]],
    activity_map: Mapping[str, str],
    category_map: Mapping[str, str],
    groups: frozenset[str],
) -> tuple[dict[tuple[str, str], Decimal], tuple[str, ...]]:
    """Exact-sum source activities and repeated categories into one target.

    Several source activities may share a target. A repeated category is
    added once per row. An unmapped activity or category is listed and is
    not split.
    """
    totals: dict[tuple[str, str], Decimal] = {}
    unmapped: list[str] = []
    zero = Decimal(0)
    for activity, category, count in rows:
        if type(count) is not Decimal or not count.is_finite() or count < zero:
            raise ValueError("count")
        target_activity = activity_map.get(activity)
        target_group = category_map.get(category)
        if (
            target_activity is None
            or target_group is None
            or target_group not in groups
        ):
            unmapped.append(activity if target_activity is None else category)
            continue
        key = (target_activity, target_group)
        totals[key] = exact_add(totals.get(key, zero), count)
    return totals, tuple(unmapped)
