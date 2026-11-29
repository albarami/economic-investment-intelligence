"""Uniform source-checkable figure draw; no stored values in review metadata."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from random import Random
from typing import TypedDict, overload


@dataclass(frozen=True)
class Figure:
    figure_id: str
    source_id: str
    url: str
    filter: str
    value: str
    kind: str
    provenance: str = "Public"


class Sheet(TypedDict):
    seed: int
    figures: list[dict[str, str]]


def validate_figure(figure: Figure) -> None:
    """Eligible figures have finite stored values and complete source links."""
    if (
        figure.provenance != "Public"
        or figure.kind not in {"count", "money", "ratio", "number"}
        or not all(
            isinstance(value, str) and value.strip()
            for value in (
                figure.figure_id,
                figure.source_id,
                figure.url,
                figure.filter,
                figure.value,
            )
        )
        or not figure.url.startswith("https://")
    ):
        raise ValueError("figure_invalid")
    try:
        valid = Decimal(figure.value).is_finite()
    except InvalidOperation:
        valid = False
    if not valid:
        raise ValueError("figure_invalid")


_SKIP_KINDS = frozenset({"administrative_count", "hash", "key"})


class EligibleFigures(Sequence[Figure]):
    """Eligible figures with one shared lineage string for the whole table.

    A Figure is built for a direct lookup, or for the ids sample has chosen.
    Validation uses the shared lineage string, which is already non-empty.
    """

    def __init__(self, table: str, inputs: str) -> None:
        self.table = table
        self.inputs = inputs
        self.ids: list[str] = []
        self.values: list[str] = []
        self.kinds: list[str] = []
        self.slots: list[int] = []
        self.receipts: list[tuple[str, str, str]] = []

    def add_receipt(self, source_id: str, url: str, snapshot: str) -> int:
        self.receipts.append((source_id, url, snapshot))
        return len(self.receipts) - 1

    def add(self, figure_id: str, value: str, kind: str, slot: int) -> None:
        self.ids.append(figure_id)
        self.values.append(value)
        self.kinds.append(kind)
        self.slots.append(slot)

    def __len__(self) -> int:
        return len(self.ids)

    def ephemeral(self, index: int) -> Figure:
        source_id, url, _snapshot = self.receipts[self.slots[index]]
        return Figure(
            self.ids[index],
            source_id,
            url,
            self.inputs,
            self.values[index],
            self.kinds[index],
        )

    def materialize(self, index: int) -> Figure:
        if index < 0:
            index += len(self.ids)
        if index < 0 or index >= len(self.ids):
            raise IndexError(index)
        source_id, url, snapshot = self.receipts[self.slots[index]]
        figure_id = self.ids[index]
        _table, row, field = figure_id.split(":", 2)
        return Figure(
            figure_id,
            source_id,
            url,
            "snapshot="
            + snapshot
            + ";table="
            + self.table
            + ";row="
            + row
            + ";field="
            + field
            + ";inputs="
            + self.inputs,
            self.values[index],
            self.kinds[index],
        )

    @overload
    def __getitem__(self, index: int) -> Figure: ...

    @overload
    def __getitem__(self, index: slice) -> Sequence[Figure]: ...

    def __getitem__(self, index: int | slice) -> Figure | Sequence[Figure]:
        if isinstance(index, slice):
            return [self.materialize(item) for item in range(*index.indices(len(self)))]
        return self.materialize(index)

    def materialize_selected(self, wanted: set[str]) -> dict[str, Figure]:
        found: dict[str, Figure] = {}
        for index, figure_id in enumerate(self.ids):
            if figure_id in wanted:
                found[figure_id] = _keep_figure(
                    found.get(figure_id), self.materialize(index)
                )
        return found

    def __eq__(self, other: object) -> bool:
        if isinstance(other, EligibleFigures):
            return len(self) == len(other) and all(
                self.materialize(index) == other.materialize(index)
                for index in range(len(self))
            )
        if not isinstance(other, list):
            return NotImplemented
        return len(self) == len(other) and all(
            self.materialize(index) == other[index] for index in range(len(self))
        )


def _keep_figure(current: Figure | None, candidate: Figure) -> Figure:
    """A skipped kind never replaces the accepted figure of the same identity."""
    if current is None or candidate.kind not in _SKIP_KINDS:
        return candidate
    return current


def _accept(figure: Figure, seen: set[str]) -> bool:
    """Validate one eligible figure. Skipped kinds stay out of the universe."""
    if figure.kind in _SKIP_KINDS:
        return False
    validate_figure(figure)
    if figure.figure_id in seen:
        raise ValueError("figure_identity_duplicate")
    seen.add(figure.figure_id)
    return True


def sample(figure_index: Sequence[str], seed: int) -> list[str]:
    """Unweighted sampling without replacement; stable across reader order."""
    if type(seed) is not int:
        raise ValueError("figure_seed_invalid")
    if len(set(figure_index)) != len(figure_index):
        raise ValueError("figure_identity_duplicate")
    if len(figure_index) < 20:
        raise ValueError("figure_review_insufficient")
    return Random(seed).sample(sorted(figure_index), 20)


def _flush(path: Path, log: dict[str, object]) -> None:
    with path.open("w", encoding="utf-8") as stream:
        json.dump(log, stream, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())


def draw(
    tables: Mapping[str, Callable[[], Sequence[Figure]]], seed: int, log_path: Path
) -> list[Figure]:
    """Durably record seed before invoking even the first table reader.

    Readers enumerate stored Public numeric fields; administrative counts,
    hashes and keys are explicitly excluded. An inaccessible table refuses the
    whole draw instead of silently reducing its eligible universe. Full values
    stay with the caller under its documented data directory, never in this log.
    """
    if type(seed) is not int:
        raise ValueError("figure_seed_invalid")
    loaded = (
        json.loads(log_path.read_text(encoding="utf-8")) if log_path.exists() else {}
    )
    if not isinstance(loaded, dict):
        raise ValueError("figure_log_invalid")
    log: dict[str, object] = dict(loaded)
    # A failed repeat must not retain the previous draw as if it succeeded.
    log.pop("figure_ids", None)
    log["figure_seed"] = seed
    _flush(log_path, log)
    retained: dict[str, Figure] = {}
    deferred: list[EligibleFigures] = []
    accepted_ids: list[str] = []
    seen: set[str] = set()
    for table in sorted(tables):
        try:
            rows = tables[table]()
        except OSError:
            raise ValueError("figure_table_unreachable:" + table) from None
        if isinstance(rows, EligibleFigures):
            for index in range(len(rows)):
                if _accept(rows.ephemeral(index), seen):
                    accepted_ids.append(rows.ids[index])
            deferred.append(rows)
        else:
            for figure in rows:
                if _accept(figure, seen):
                    retained[figure.figure_id] = figure
    ids = [*retained, *accepted_ids]
    del accepted_ids
    del seen
    selected = sample(ids, seed)
    log["figure_ids"] = selected
    _flush(log_path, log)
    if deferred:
        wanted = set(selected)
        for batch in deferred:
            for figure_id, figure in batch.materialize_selected(wanted).items():
                retained[figure_id] = _keep_figure(retained.get(figure_id), figure)
    return [retained[key] for key in selected]


def reviewer_sheet(seed: int, figures: Sequence[Figure]) -> Sheet:
    """Commit-safe identifiers and links only, regardless of source licence."""
    for figure in figures:
        validate_figure(figure)
    return {
        "seed": seed,
        "figures": [
            {
                "figure_id": f.figure_id,
                "source_id": f.source_id,
                "url": f.url,
                "filter": f.filter,
            }
            for f in figures
        ],
    }
