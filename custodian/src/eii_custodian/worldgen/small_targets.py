"""Exact whole-person targets; decision 0326 items 4 and 5, with no callers yet."""

from collections.abc import Mapping, Sequence
from fractions import Fraction
from typing import Literal, NoReturn

from eii_custodian.worldgen.employment.constants import HALVING_DIVISOR
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.input_record import scale_text


def _refuse(
    code: Literal["RECORD_SCALE", "SMALL_SHAPE", "SMALL_EMPTY", "SMALL_CAPACITY"],
) -> NoReturn:
    """Clear even an exception active in the caller before a bare re-raise."""
    try:
        raise WorldRefusal(code)
    except WorldRefusal as error:
        error.__cause__ = None
        error.__context__ = None
        raise


def _whole(value: int) -> None:
    if type(value) is not int or value < 0:
        _refuse("SMALL_SHAPE")


def _exact(value: int | Fraction) -> Fraction:
    if type(value) not in (int, Fraction) or value < 0:
        _refuse("SMALL_SHAPE")
    return Fraction(value)


def small_total(full: int, factor: Fraction, *, required: bool) -> int:
    """Scale a person count by a dimensionless fraction, rounding halves upwards."""
    _whole(full)
    if type(required) is not bool:
        _refuse("SMALL_SHAPE")
    if type(factor) is not Fraction:
        _refuse("RECORD_SCALE")
    failed = False
    text = ""
    try:
        text = scale_text(factor)
    except WorldRefusal:
        failed = True
    if failed:
        _refuse("RECORD_SCALE")
    # Units: persons * {1} = exact persons; rounding happens only here.
    exact = full * Fraction(text)
    count = (HALVING_DIVISOR * exact.numerator + exact.denominator) // (
        HALVING_DIVISOR * exact.denominator
    )
    if required and count == 0:
        _refuse("SMALL_EMPTY")
    return count


def _weights(
    weights: Mapping[str, int | Fraction], order: Sequence[str] | None
) -> dict[str, Fraction]:
    if not isinstance(weights, Mapping) or any(type(key) is not str for key in weights):
        _refuse("SMALL_SHAPE")
    if order is None:
        keys = tuple(sorted(weights))
    else:
        if not isinstance(order, Sequence) or isinstance(order, str):
            _refuse("SMALL_SHAPE")
        keys = tuple(order)
        if (
            any(type(key) is not str for key in keys)
            or len(keys) != len(weights)
            or set(keys) != set(weights)
        ):
            _refuse("SMALL_SHAPE")
    return {key: _exact(weights[key]) for key in keys}


def _shares(total: int, weights: Mapping[str, Fraction]) -> dict[str, Fraction]:
    denominator = sum(weights.values(), Fraction(0))
    if total > 0 and denominator == 0:
        _refuse("SMALL_SHAPE")
    # Weights carry only relative mass. Normalisation gives dimensionless shares.
    return {
        key: Fraction(total) * weight / denominator if total else Fraction(0)
        for key, weight in weights.items()
    }


def _apportion(total: int, weights: Mapping[str, Fraction]) -> dict[str, int]:
    exact = _shares(total, weights)
    counts = {key: value.numerator // value.denominator for key, value in exact.items()}
    # The validated mapping already has the declared (else sorted) key order;
    # stable sorting preserves it at equal remainders.
    ranked = sorted(exact, key=lambda key: -(exact[key] - counts[key]))
    for key in ranked[: total - sum(counts.values())]:
        counts[key] += 1
    return counts


def split_whole(
    total: int, weights: Mapping[str, int | Fraction], order: Sequence[str] | None
) -> dict[str, int]:
    """Largest remainders in whole persons, with an explicit or sorted tie order."""
    _whole(total)
    return _apportion(total, _weights(weights, order))


def _limits(
    limits: Mapping[str, int | Fraction], weights: Mapping[str, Fraction]
) -> dict[str, Fraction]:
    if not isinstance(limits, Mapping) or set(limits) != set(weights):
        _refuse("SMALL_SHAPE")
    return {key: _exact(limits[key]) for key in weights}


def split_cells(
    total: int,
    weights: Mapping[str, int | Fraction],
    minimum: Mapping[str, int | Fraction] | None,
    *,
    upper: Mapping[str, int | Fraction] | None,
    order: Sequence[str] | None,
) -> tuple[dict[str, int], tuple[str, ...]]:
    """Remove all initially thin cells together, then apportion once or refuse."""
    _whole(total)
    checked = _weights(weights, order)
    lower = (
        dict.fromkeys(checked, Fraction(0))
        if minimum is None
        else _limits(minimum, checked)
    )
    bounds = None if upper is None else _limits(upper, checked)
    exact = _shares(total, checked)
    removed = tuple(key for key in checked if 0 < exact[key] < lower[key])
    remaining = {key: value for key, value in checked.items() if key not in removed}
    if total > 0 and not any(remaining.values()):
        _refuse("SMALL_CAPACITY")
    # Retaining the weights renormalises in proportion to their own exact shares.
    counts = dict.fromkeys(checked, 0)
    counts.update(_apportion(total, remaining))
    if any(exact[key] > 0 and counts[key] < lower[key] for key in remaining):
        _refuse("SMALL_CAPACITY")
    if bounds is not None and any(counts[key] > bounds[key] for key in checked):
        _refuse("SMALL_CAPACITY")
    return counts, removed
