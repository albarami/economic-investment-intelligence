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
    # The registry keys of the files the function reads, in its order. Left empty
    # where each source is one file whose key is its source_id (decision 0313).
    file_keys: tuple[str, ...] = ()

    def files(self) -> tuple[str, ...]:
        return self.file_keys or self.source_keys


COMPUTED: tuple[ComputedRow, ...] = ()
