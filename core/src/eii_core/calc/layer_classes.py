"""MTH-126 equal-count layer classes. Exact values; no IO or rounding."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import TypeGuard

from eii_core.calc.firms_per_tower import CLASS_KEYS

CLASS_COUNT = 5


class ClassInputError(ValueError):
    """A closed input refusal, never a value-bearing message."""


@dataclass(frozen=True)
class ClassBreak:
    class_key: str
    low: Decimal | int
    high: Decimal | int
    boundary_key: str


@dataclass(frozen=True)
class LayerClasses:
    breaks: tuple[ClassBreak, ...]
    classes: Mapping[str, str]

    def position(self, value: Decimal | int) -> str:
        """Locate a limit on this unchanged scale, whose upper edges are inclusive."""
        if value < self.breaks[0].low:
            return "below"
        for band in self.breaks:
            if value <= band.high:
                return band.class_key
        return "above"


def positive_count(value: object) -> TypeGuard[int]:
    """Accept only a positive integer count, excluding booleans."""
    return type(value) is int and value > 0


def equal_count_classes(pairs: Sequence[tuple[str, Decimal | int]]) -> LayerClasses:
    """Sort value/key; move each fifth to the nearest change of value, upward if tied."""
    if not pairs:
        raise ClassInputError("class_input_empty")
    seen: set[str] = set()
    for key, value in pairs:
        if key in seen:
            raise ClassInputError("class_key_duplicate")
        seen.add(key)
        if type(value) not in (Decimal, int):
            raise ClassInputError("class_value_type")
        if isinstance(value, Decimal) and not value.is_finite():
            raise ClassInputError("class_value_nonfinite")
    ordered = sorted(pairs, key=lambda item: (item[1], item[0]))
    count = len(ordered)
    edges = [at for at in range(1, count) if ordered[at - 1][1] != ordered[at][1]]
    cuts: set[int] = set()
    for index in range(1, CLASS_COUNT if edges else 1):
        target = index * count // CLASS_COUNT
        cuts.add(min(edges, key=lambda at: (abs(at - target), -at)))
    marks = sorted(cuts)
    merged = [
        ordered[low:high]
        for low, high in zip([0, *marks], [*marks, count], strict=True)
    ]
    bands = []
    classes: dict[str, str] = {}
    for index, group in enumerate(merged):
        class_key = CLASS_KEYS[index]
        bands.append(ClassBreak(class_key, group[0][1], group[-1][1], group[-1][0]))
        for key, _value in group:
            classes[key] = class_key
    return LayerClasses(tuple(bands), classes)
