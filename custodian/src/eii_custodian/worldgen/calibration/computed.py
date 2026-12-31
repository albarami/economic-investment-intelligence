"""Closed declarations of build computations; no production method is declared yet."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class ComputedRow:
    key: str
    computed_by: str
    version: str
    function: Callable[..., object]
    source_keys: tuple[str, ...]
    source_ids: tuple[str, ...]
    unit: str
    result: Literal["number"] | tuple[str, tuple[str, ...]]
    needs_complete_years: bool


COMPUTED: tuple[ComputedRow, ...] = ()
