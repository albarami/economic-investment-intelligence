"""Confirm handed worker groups before a draw (decision 0241 item 3).

The public word list is a separate reviewed input. A build without it refuses.
No file is opened here, and no calibration value belongs in a text form or log.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from fractions import Fraction

from eii_custodian.worldgen.calibration.declared import read_declaration
from eii_custodian.worldgen.calibration.further import _CATEGORY, FurtherTable
from eii_custodian.worldgen.calibration.private_detail import _metadata
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant, require_grant
from eii_custodian.worldgen.calibration.selection import CoverageGap, SelectionRequest
from eii_custodian.worldgen.calibration.table import _parse
from eii_custodian.worldgen.calibration.values import (
    CalibrationError,
    CalibrationTable,
    _hidden,
)
from eii_custodian.worldgen.employment.constants import GROUP_FIT_MAX_TOLERANCE

_WORD_COLUMNS = frozenset(
    {
        "code",
        "kind",
        "name_en",
        "name_ar",
        "qatari",
        "overlaps",
        "source",
        "reviewed_on",
    }
)


@dataclass(frozen=True, slots=True, repr=False)
class GroupWord:
    """One public entry, with overlaps closed in both directions."""

    code: str
    kind: str
    name_en: str
    name_ar: str
    qatari: bool
    overlaps: frozenset[str]
    source: str
    reviewed_on: str

    def __repr__(self) -> str:
        return _hidden("GroupWord")

    def __str__(self) -> str:
        return _hidden("GroupWord")


@dataclass(frozen=True, slots=True, repr=False)
class GroupWords:
    """Unchangeable words, bound to the bytes that were handed."""

    entries: tuple[GroupWord, ...]
    sha256: str

    def __repr__(self) -> str:
        return _hidden("GroupWords")

    def __str__(self) -> str:
        return _hidden("GroupWords")


@dataclass(frozen=True, slots=True, repr=False)
class ConfirmedGroups:
    """Private confirmation for the signed input record, never display text."""

    codes: tuple[str, ...]
    qatari_code: str
    activities: tuple[str, ...]
    declaration_sha256: str
    mix_sha256: str
    words_sha256: str

    def __repr__(self) -> str:
        return _hidden("ConfirmedGroups")

    def __str__(self) -> str:
        return _hidden("ConfirmedGroups")


def _word_rows(data: bytes | None) -> dict[str, dict[str, str]]:
    parsed = _parse(data) if isinstance(data, bytes) else None
    if parsed is None:
        raise CalibrationError("unmapped_category")
    header, rows = parsed
    if set(header) != _WORD_COLUMNS or len(header) != len(_WORD_COLUMNS) or not rows:
        raise CalibrationError("unmapped_category")
    found: dict[str, dict[str, str]] = {}
    for cells in rows:
        if len(cells) != len(header):
            raise CalibrationError("unmapped_category")
        row = dict(zip(header, cells, strict=True))
        code = row["code"]
        if (
            _CATEGORY.fullmatch(code) is None
            or code in found
            or code in {"other", "international_visitors"}
            or code.startswith("invented_")
            or row["kind"] not in {"group", "rest"}
            or row["qatari"] not in {"yes", ""}
            or any(
                not row[key].strip()
                for key in ("name_en", "name_ar", "source", "reviewed_on")
            )
        ):
            raise CalibrationError("unmapped_category")
        found[code] = row
    return found


def _word_overlaps(rows: dict[str, dict[str, str]]) -> dict[str, set[str]]:
    if sum(row["qatari"] == "yes" for row in rows.values()) != 1:
        raise CalibrationError("unmapped_category")
    overlaps: dict[str, set[str]] = {code: set() for code in rows}
    for code, row in rows.items():
        rest = row["kind"] == "rest"
        if rest != (code == "other_nationalities") or (rest and row["qatari"] == "yes"):
            raise CalibrationError("unmapped_category")
        for other in row["overlaps"].split(";") if row["overlaps"] else ():
            if (
                other not in rows
                or other == code
                or code == "other_nationalities"
                or other == "other_nationalities"
            ):
                raise CalibrationError("unmapped_category")
            overlaps[code].add(other)
            overlaps[other].add(code)
    return overlaps


def read_group_words(data: bytes | None) -> GroupWords:
    """Read only explicit CSV bytes; absent or invalid words fail closed."""
    rows = _word_rows(data)
    overlaps = _word_overlaps(rows)
    entries = tuple(
        GroupWord(
            code,
            row["kind"],
            row["name_en"],
            row["name_ar"],
            row["qatari"] == "yes",
            frozenset(overlaps[code]),
            row["source"],
            row["reviewed_on"],
        )
        for code, row in sorted(rows.items())
    )
    assert isinstance(data, bytes)
    return GroupWords(entries, hashlib.sha256(data).hexdigest())


def _mix_columns(mix: FurtherTable) -> dict[str, str]:
    names: dict[str, str] = {}
    for column in mix.columns:
        if (
            column.kind not in {"activity", "category", "whole", "period"}
            or column.kind in names
        ):
            raise CalibrationError("unmapped_category")
        names[column.kind] = column.name
    if not {"activity", "category", "whole"} <= names.keys():
        raise CalibrationError("unmapped_category")
    return names


def _bound_declaration(
    mix: FurtherTable, first: CalibrationTable, declaration: bytes
) -> str:
    digest = hashlib.sha256(declaration).hexdigest()
    if digest != first.declared_format.sha256:
        raise CalibrationError("digest")
    declared = read_declaration(declaration)
    spec = next(
        (item for item in declared.further if item.role == "nationality_mix"), None
    )
    if (
        spec is None
        or mix.role != spec.role
        or mix.file_name != spec.file_name
        or mix.columns != spec.columns
        or mix.sha256 != spec.expected_sha256
        or mix.period != spec.period
        or mix.population != spec.population
    ):
        raise CalibrationError("digest")
    return digest


def _categories(
    mix: FurtherTable, names: dict[str, str], words: GroupWords
) -> tuple[tuple[str, ...], str, dict[str, int]]:
    by_code = {word.code: word for word in words.entries}
    marked = next(word.code for word in words.entries if word.qatari)
    seen: set[str] = set()
    cells: set[tuple[str, str]] = set()
    totals: dict[str, int] = {}
    for row in mix.rows:
        code = row[names["category"]]
        activity = row[names["activity"]]
        if code not in by_code or by_code[code].overlaps & seen:
            raise CalibrationError("unmapped_category")
        key = (activity, code)
        if key in cells:
            raise CalibrationError("one_row_per_cell")
        cells.add(key)
        seen.add(code)
        # Unit: employees, the same whole-person unit as first.workforce.
        totals[activity] = totals.get(activity, 0) + int(row[names["whole"]])
    if marked not in seen:
        raise CalibrationError("unmapped_category")
    return tuple(sorted(seen)), marked, totals


def _confirm(
    mix: FurtherTable,
    first_table: CalibrationTable,
    declaration: bytes,
    words: bytes | None,
    tolerance: Fraction | None,
    *,
    period: str,
    population: str,
) -> ConfirmedGroups:
    names = _mix_columns(mix)
    gaps: list[CoverageGap] = []
    request = SelectionRequest(population, period, "employees", frozenset())
    if _metadata(mix, request, gaps) is None:
        raise CalibrationError(gaps[0].reason)
    declaration_sha256 = _bound_declaration(mix, first_table, declaration)
    word_list = read_group_words(words)
    if type(tolerance) is not Fraction or not 0 <= tolerance <= GROUP_FIT_MAX_TOLERANCE:
        raise CalibrationError("MISSING_TOLERANCE")
    codes, marked, totals = _categories(mix, names, word_list)
    wholes: dict[str, int] = {}
    for cell in first_table.workforce:
        if cell.activity != "*":
            wholes[cell.activity] = wholes.get(cell.activity, 0) + cell.employees
    for activity, total in totals.items():
        whole = wholes.get(activity, 0)
        # Employees versus employees times a dimensionless exact fraction.
        if abs(total - whole) > whole * tolerance:
            raise CalibrationError("FIT_OUT_OF_TOLERANCE")
    return ConfirmedGroups(
        codes,
        marked,
        tuple(sorted(totals)),
        declaration_sha256,
        mix.sha256,
        word_list.sha256,
    )


def confirm_groups(
    mix: FurtherTable,
    first_table: CalibrationTable,
    declaration: bytes,
    words: bytes | None,
    tolerance: Fraction | None,
    grant: SandboxGrant | None,
    *,
    period: str,
    population: str,
    needed_mounts: frozenset[str],
    needed_role: str,
) -> ConfirmedGroups:
    """Confirm only handed loaded tables, after checking the sandbox grant."""
    require_grant(grant, needed_mounts=needed_mounts, needed_role=needed_role)
    failure: str | None = None
    try:
        return _confirm(
            mix,
            first_table,
            declaration,
            words,
            tolerance,
            period=period,
            population=population,
        )
    except CalibrationError as error:
        failure = str(error)
    # Raise outside the handler: neither cause nor hidden exception context
    # can retain a parser's private bytes or a nested calibration value.
    raise CalibrationError(failure)
