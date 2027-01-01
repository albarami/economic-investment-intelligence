"""Independently reviewed activity sections; only mapped rows reach the JSON map."""

from __future__ import annotations

import csv
import json
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from eii_custodian.publicdata.frame.crosswalk import _record_lines
from eii_custodian.publicdata.review.activity_names import (
    _MAKER,
    NamesError,
    _require_date,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.isic import IsicReference
from eii_custodian.worldgen.register.reader import _activity_map
from eii_custodian.worldgen.register.words import fold_word

COLUMNS = (
    "activity_text",
    "section",
    "decision",
    "basis",
    "source_id",
    "written_by_maker",
    "read_by_maker",
    "read_on",
)
_BASES = {
    "mapped": ("text_and_code", "two_texts"),
    "unmapped": ("doubtful", "makers_differ"),
}


@dataclass(frozen=True, repr=False)
class ActivitySection:
    """One reviewed vocabulary row, never a company observation."""

    activity_text: str
    section: str
    decision: str
    basis: str
    source_id: str
    written_by_maker: str
    read_by_maker: str
    read_on: str


@dataclass(frozen=True)
class SectionCounts:
    """Counts in reviewed rows; separate from companies' unmapped_activity."""

    mapped: int
    unmapped_by_basis: dict[str, int]


def read_activity_sections(
    path: Path, isic: IsicReference
) -> tuple[ActivitySection, ...]:
    """Read strict, ordered columns with record-boundary comments and closed errors."""
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.reader(_record_lines(handle), strict=True)
            if tuple(next(reader, ())) != COLUMNS:
                raise WorldRefusal("activity_sections_header")
            rows = tuple(_row(raw, isic) for raw in reader)
    except (OSError, UnicodeError, csv.Error):
        raise WorldRefusal("activity_sections_file") from None
    words = [fold_word(row.activity_text) for row in rows]
    if len(words) != len(set(words)):
        raise WorldRefusal("activity_sections_duplicate")
    return rows


def _row(raw: list[str], isic: IsicReference) -> ActivitySection:
    if len(raw) != len(COLUMNS):
        raise WorldRefusal("activity_sections_cells")
    if any(
        unicodedata.category(char).startswith(("C", "Z"))
        and char not in (" ", "\u00a0")
        for cell in raw
        for char in cell
    ):
        raise WorldRefusal("activity_sections_invisible")
    row = ActivitySection(*raw)
    if not row.activity_text.strip():
        raise WorldRefusal("activity_sections_text")
    if row.decision not in _BASES:
        raise WorldRefusal("activity_sections_decision")
    if (
        row.decision == "mapped"
        and (len(row.section) != 1 or row.section not in isic.sections)
    ) or (row.decision == "unmapped" and row.section != ""):
        raise WorldRefusal("activity_sections_section")
    if row.basis not in _BASES.get(row.decision, ()):
        raise WorldRefusal("activity_sections_basis")
    if row.source_id != "lic_active":
        raise WorldRefusal("activity_sections_source")
    if _MAKER.fullmatch(row.written_by_maker) is None:
        raise WorldRefusal("activity_sections_writer")
    if _MAKER.fullmatch(row.read_by_maker) is None:
        raise WorldRefusal("activity_sections_reader")
    if row.written_by_maker.casefold() == row.read_by_maker.casefold():
        raise WorldRefusal("activity_sections_same_maker")
    try:
        _require_date(row.read_on)
    except NamesError:
        raise WorldRefusal("activity_sections_date") from None
    return row


def count_activity_sections(rows: Sequence[ActivitySection]) -> SectionCounts:
    """Count reviewed rows, once each, without any company count."""
    return SectionCounts(
        mapped=sum(row.decision == "mapped" for row in rows),
        unmapped_by_basis={
            basis: sum(
                row.decision == "unmapped" and row.basis == basis for row in rows
            )
            for basis in _BASES["unmapped"]
        },
    )


def section_mapping(rows: Sequence[ActivitySection]) -> dict[str, str]:
    """Derive folded section assignments from reviewed, mapped rows only."""
    return {
        fold_word(row.activity_text): row.section
        for row in rows
        if row.decision == "mapped"
    }


def write_section_map(source: Path, target: Path, isic: IsicReference) -> Path:
    """Write a new canonical map; verify it through the register's own reader."""
    mapping = section_mapping(read_activity_sections(source, isic))
    if not mapping:
        raise WorldRefusal("activity_sections_no_mapped")
    body = (json.dumps(mapping, ensure_ascii=False, sort_keys=True) + "\n").encode()
    try:
        handle = target.open("xb")
    except FileExistsError:
        raise WorldRefusal("activity_sections_target_exists") from None
    except OSError:
        raise WorldRefusal("activity_sections_output") from None
    reason = "activity_sections_output"
    try:
        with handle:
            handle.write(body)
        reason = "activity_sections_roundtrip"
        actual, _digest = _activity_map(target)
        if actual != mapping:
            raise WorldRefusal(reason)
    except (OSError, WorldRefusal):
        target.unlink()
        raise WorldRefusal(reason) from None
    return target
