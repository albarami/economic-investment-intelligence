"""Exact arithmetic of the national pay card: one mean, one rounding, one scale.

A mean is the pay bill of its cells over their paid workers (riyals a month).
It stays an exact fraction until the single rounding to the whole riyal.
"""

from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal
from fractions import Fraction

from .public_series import Group, rounded, weighted_mean

BAR_MAX = 1000


def held_cell(workers: Decimal | None, pay: Decimal | None) -> Group | None:
    """The cell as it enters a mean, or None when the cell is missing.

    A count without its pay and a pay without its count are both missing. Only
    a cell of nought workers may lack its pay: it enters with no weight.
    """
    if workers is None:
        return None
    if pay is None:
        return (workers, Decimal(0)) if workers == 0 else None
    return workers, pay


def pay_mean(cells: Sequence[Group]) -> tuple[int, Fraction] | None:
    """Paid workers and their mean pay over the cells, weighted by the workers.

    Each cell is (paid workers, mean monthly pay). A cell with nought workers
    does not count. No worker at all gives no mean.
    """
    held = {f"{index:04d}": cell for index, cell in enumerate(cells)}
    # One worker at nought pay more: every cell is checked, also when none counts.
    weighted_mean({**held, "check": (Decimal(1), Decimal(0))})
    if all(count == 0 for count, _ in held.values()):
        return None
    workers, mean = weighted_mean(held)
    return int(workers), mean


def whole_riyal(mean: Fraction) -> int:
    """The exact mean rounded once, half up, to the whole riyal."""
    return int(rounded(mean, 0))


def pay_order(means: Mapping[str, Fraction]) -> tuple[str, ...]:
    """Keys by the exact mean, highest first, then by the key."""
    return tuple(sorted(means, key=lambda key: (-means[key], key)))


def scale_end(means: Iterable[Fraction]) -> Fraction:
    """The end of the one scale of an answer: its largest exact mean."""
    return max(means, default=Fraction(0))


def pay_bar(mean: Fraction, end: Fraction) -> int:
    """Whole length from 0 to 1000 of an exact mean on the scale that ends at `end`."""
    if type(mean) is not Fraction or type(end) is not Fraction:
        raise ValueError("exact fraction required")
    if end <= 0 or mean <= 0:
        return 0
    return min(BAR_MAX, int(rounded(mean / end * BAR_MAX, 0)))
