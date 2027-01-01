"""Closed declarations of build computations; no production method is declared yet."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

NO_SHAPE = "no_shape"


@dataclass(frozen=True, slots=True)
class CountedShapes:
    index: str
    members: tuple[str, ...]
    parts_index: str
    parts: tuple[str, ...]
    counted: str
    least: int


@dataclass(frozen=True, slots=True)
class ComputedRow:
    key: str
    computed_by: str
    version: str
    function: Callable[..., object]
    source_keys: tuple[str, ...]
    source_ids: tuple[str, ...]
    unit: str
    result: Literal["number"] | tuple[str, tuple[str, ...]] | CountedShapes
    needs_complete_years: bool


COMPUTED: tuple[ComputedRow, ...] = ()
