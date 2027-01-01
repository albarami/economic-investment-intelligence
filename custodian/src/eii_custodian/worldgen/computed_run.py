"""Run only checked declarations over handed, verified public bytes.

The one call form, with all three arguments positional, is::

    function(files, complete_years, reviewed) -> object
    files: tuple[tuple[Entry, PublicAnchor], ...]   in the order of source_keys
    complete_years: tuple[int, ...]                 empty when the row needs none
    reviewed: bytes | None                          the one reviewed list, or None

Reviewed lists are keyed by the declaration's computed_by name. The runner
opens nothing. All files and list bindings are checked before the first call.

Digest form: sealed.canonical JSON (sorted keys, ASCII, compact separators).
An exact number is [numerator, denominator], both base-ten strings in lowest
terms with a positive denominator. A number result is {"unit": unit,
"number": exact_number}; a shape is {"unit": unit, "index": index_name,
"members": [[member, exact_number], ...]} in closed-index order. Representation
choices, including decimal trailing zeros, do not change the digest. The unit,
index name, member names, order and values all belong to the digest.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import cast

from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.worldgen.calibration.computed import COMPUTED, ComputedRow
from eii_custodian.worldgen.calibration.manifest import Manifest, PublicAnchor
from eii_custodian.worldgen.calibration.values import _hidden
from eii_custodian.worldgen.computed_part import ComputedEntryRecord
from eii_custodian.worldgen.employment.constants import RECORD_PAIR
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.sealed import canonical, sha256

Number = int | Decimal | Fraction
Shape = tuple[tuple[str, Number], ...]
PublicFile = tuple[Entry, PublicAnchor]
_CODES = frozenset(
    {
        "COMPUTED_DECLARATION",
        "COMPUTED_FILE",
        "COMPUTED_DUPLICATE_FILE",
        "COMPUTED_MISSING_FILE",
        "COMPUTED_FOREIGN_FILE",
        "COMPUTED_REVIEWED",
        "COMPUTED_FUNCTION",
        "COMPUTED_NUMBER",
        "COMPUTED_SHAPE",
    }
)


class ComputedRunError(WorldRefusal):
    """A closed refusal, without the failing function's text or exception chain."""

    def __init__(self, code: str) -> None:
        super().__init__(code if code in _CODES else "COMPUTED_DECLARATION")


@dataclass(frozen=True, slots=True, repr=False)
class ComputedResult:
    value: Number | Shape
    record: ComputedEntryRecord

    def __repr__(self) -> str:
        return _hidden("ComputedResult")


def _declarations(
    manifest: Manifest, table: tuple[ComputedRow, ...]
) -> tuple[ComputedRow, ...]:
    rows = []
    for entry in sorted(manifest.computed_entries, key=lambda item: item.key):
        found = tuple(row for row in table if row.key == entry.key)
        if len(found) != 1:
            raise ComputedRunError("COMPUTED_DECLARATION")
        row = found[0]
        if (
            row.computed_by != entry.computed_by
            or row.version != entry.computed_version
            or row.source_keys != entry.source_keys
            or row.source_ids != entry.source_ids
            or row.unit != entry.unit
            or bool(entry.complete_years) != row.needs_complete_years
        ):
            raise ComputedRunError("COMPUTED_DECLARATION")
        rows.append(row)
    return tuple(rows)


def _files(files: tuple[PublicFile, ...], needed: set[str]) -> dict[str, PublicFile]:
    if type(files) is not tuple:
        raise ComputedRunError("COMPUTED_FILE")
    admitted: dict[str, PublicFile] = {}
    for pair in files:
        if (
            type(pair) is not tuple
            or len(pair) != RECORD_PAIR
            or type(pair[0]) is not Entry
            or type(pair[1]) is not PublicAnchor
        ):
            raise ComputedRunError("COMPUTED_FILE")
        entry, anchor = pair
        failed = False
        try:
            anchor.verify()
        except Exception:
            failed = True
        if failed or (entry.source_id, entry.publisher, entry.title_en) != (
            anchor.source_id,
            anchor.publisher,
            anchor.dataset,
        ):
            raise ComputedRunError("COMPUTED_FILE")
        if entry.key not in needed:
            raise ComputedRunError("COMPUTED_FOREIGN_FILE")
        if entry.key in admitted:
            raise ComputedRunError("COMPUTED_DUPLICATE_FILE")
        admitted[entry.key] = pair
    if needed - admitted.keys():
        raise ComputedRunError("COMPUTED_MISSING_FILE")
    return admitted


def _number(value: object) -> Number:
    if type(value) not in (int, Decimal, Fraction) or (
        isinstance(value, Decimal) and not value.is_finite()
    ):
        raise ComputedRunError("COMPUTED_NUMBER")
    # Exact types checked above; retain the function's original exact value.
    return cast(Number, value)


def _value(row: ComputedRow, value: object) -> Number | Shape:
    if row.result == "number":
        return _number(value)
    _, members = row.result
    if (
        type(value) is not tuple
        or any(
            type(pair) is not tuple
            or len(pair) != RECORD_PAIR
            or type(pair[0]) is not str
            for pair in value
        )
        or tuple(pair[0] for pair in value) != members
    ):
        raise ComputedRunError("COMPUTED_SHAPE")
    return tuple((member, _number(number)) for member, number in value)


def _exact(value: Number) -> list[str]:
    # Same unit as value; rational normalization introduces no scale or rounding.
    ratio = Fraction(value)
    # Decimal(int) is exact and avoids the process's int-to-text digit limit.
    return [str(Decimal(ratio.numerator)), str(Decimal(ratio.denominator))]


def _digest(row: ComputedRow, value: Number | Shape) -> str:
    if isinstance(value, tuple):
        form = {
            "unit": row.unit,
            "index": row.result[0],
            "members": [[member, _exact(number)] for member, number in value],
        }
    else:
        form = {"unit": row.unit, "number": _exact(value)}
    return sha256(canonical(form))


def run_computed(
    manifest: Manifest,
    files: tuple[PublicFile, ...],
    reviewed_lists: dict[str, bytes],
    computed_table: tuple[ComputedRow, ...] = COMPUTED,
) -> tuple[ComputedResult, ...]:
    """Return immutable results in key order, with verified source records."""
    rows = _declarations(manifest, computed_table)
    admitted = _files(files, {key for row in rows for key in row.source_keys})
    if type(reviewed_lists) is not dict or any(
        type(name) is not str
        or name not in {row.computed_by for row in rows}
        or type(body) is not bytes
        for name, body in reviewed_lists.items()
    ):
        raise ComputedRunError("COMPUTED_REVIEWED")
    entries = {entry.key: entry for entry in manifest.computed_entries}
    results = []
    for row in rows:
        selected = tuple(admitted[key] for key in row.source_keys)
        reviewed = reviewed_lists.get(row.computed_by)
        failed = False
        output: object = None
        try:
            output = row.function(selected, entries[row.key].complete_years, reviewed)
        except Exception:
            failed = True
        if failed:
            raise ComputedRunError("COMPUTED_FUNCTION")
        value = _value(row, output)
        record = ComputedEntryRecord(
            row.key,
            row.computed_by,
            row.version,
            row.unit,
            tuple(anchor for _, anchor in selected),
            "absent" if reviewed is None else sha256(reviewed),
            _digest(row, value),
        )
        results.append(ComputedResult(value, record))
    return tuple(results)
