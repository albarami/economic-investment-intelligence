"""Explicit private calibration inputs and value-free validation (S4-T02 B2)."""

from __future__ import annotations

import csv
import hashlib
import io
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from decimal import Decimal
from fractions import Fraction

from eii_custodian.worldgen.calibration.declared import read_declaration
from eii_custodian.worldgen.calibration.values import (
    CalibrationError,
    CalibrationTable,
    CompanyCell,
    DeclaredFormat,
    WorkforceCell,
)
from eii_custodian.worldgen.calibration.values import rounded_median as rounded_median
from eii_custodian.worldgen.employment.constants import (
    AMOUNT_FRACTION_DIGITS,
    AMOUNT_INTEGER_DIGITS,
    WHOLE_NUMBER_DIGITS,
)
from eii_custodian.worldgen.isic import IsicReference

COMPANIES_FILE = "companies.csv"
WORKFORCE_FILE = "workforce.csv"
COMPANIES_COLUMNS = ("activity", "area", "size_band", "companies")
WORKFORCE_COLUMNS = (
    "occupation_group",
    "activity",
    "size_band",
    "employees",
    "salary_level_qar",
)
SIZE_BANDS = ("no_payroll", "s01_09", "s10_49", "s50_plus")
RULES = (
    "readable",
    "columns_known",
    "columns_present",
    "no_identifying_column",
    "rows_complete",
    "whole_numbers",
    "amounts",
    "minimums",
    "codes",
    "one_row_per_cell",
    "pooled_band_requires_pooled_activity",
    "workforce_no_payroll",
    "overlapping_cells",
    "salary_rounding",
)
_IDENTIFYING_WORDS = frozenset(
    {"id", "ids", "name", "names", "identifier", "identifiers", "address", "addresses"}
    | {"file", "files", "filename", "filenames", "path", "paths"}
)

_IDENTIFYING_PARTS = ("name", "identif", "address", "file", "path")
_WHOLE = re.compile(r"[0-9]+")
_AMOUNT = re.compile(r"[0-9]+(?:\.[0-9]+)?")


def _hidden(name: str) -> str:
    return f"{name}()"


@dataclass(frozen=True, slots=True, repr=False)
class RuleResult:
    """One rule over one file; `places` are column names, positions or rows only."""

    rule: str
    passed: bool
    places: tuple[str, ...] = ()
    problems: tuple[str, ...] = ()

    def __repr__(self) -> str:
        return _hidden("RuleResult")

    def __str__(self) -> str:
        return _hidden("RuleResult")


@dataclass(frozen=True, slots=True, repr=False)
class FileReport:
    """What the check reports for one file: never a cell value."""

    file: str
    present: bool
    sha256: str | None
    rows: int | None
    columns: int | None
    column_names: tuple[str, ...]
    rules: tuple[RuleResult, ...]

    @property
    def passed(self) -> bool:
        return self.present and all(rule.passed for rule in self.rules)

    def __repr__(self) -> str:
        return _hidden("FileReport")

    def __str__(self) -> str:
        return _hidden("FileReport")


@dataclass(frozen=True, slots=True, repr=False)
class TableReport:
    """The check of both files."""

    files: tuple[FileReport, ...]

    @property
    def passed(self) -> bool:
        return all(report.passed for report in self.files)

    @property
    def problems(self) -> tuple[str, ...]:
        return tuple(
            problem
            for report in self.files
            for rule in report.rules
            for problem in rule.problems
        )

    def __repr__(self) -> str:
        return _hidden("TableReport")

    def __str__(self) -> str:
        return _hidden("TableReport")


@dataclass(frozen=True, slots=True)
class _FileSpec:
    name: str
    columns: tuple[str, ...]
    key: tuple[str, ...]
    whole: tuple[str, ...]
    amounts: tuple[str, ...]
    minimums: tuple[tuple[str, int], ...]
    codes: tuple[str, ...]
    rules: tuple[str, ...] = field(default=RULES)


_COMPANIES = _FileSpec(
    name=COMPANIES_FILE,
    columns=COMPANIES_COLUMNS,
    key=("activity", "area", "size_band"),
    whole=("companies",),
    amounts=(),
    minimums=(),
    codes=("activity", "area", "size_band"),
    rules=tuple(rule for rule in RULES if rule != "amounts"),
)
_WORKFORCE = _FileSpec(
    name=WORKFORCE_FILE,
    columns=WORKFORCE_COLUMNS,
    key=("occupation_group", "activity", "size_band", "salary_level_qar"),
    whole=("employees",),
    amounts=("salary_level_qar",),
    minimums=(),
    codes=("occupation_group", "activity", "size_band"),
)


def suggests_identity(column: str) -> bool:
    """Whether a column name suggests a name, an identifier, an address or a file."""
    words = re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|[0-9]+", column)
    lowered = column.casefold()
    return any(word.casefold() in _IDENTIFYING_WORDS for word in words) or any(
        part in lowered for part in _IDENTIFYING_PARTS
    )


def _parse(data: bytes) -> tuple[list[str], list[list[str]]] | None:
    """Header and data rows of a UTF-8 CSV file; None when it is not one."""
    try:
        text = data.decode("utf-8-sig")
        rows = [
            row for row in csv.reader(io.StringIO(text, newline=""), strict=True) if row
        ]
    except (UnicodeDecodeError, csv.Error):
        return None
    if not rows:
        return None
    return rows[0], rows[1:]


def _code_check(column: str, isic: IsicReference) -> Callable[[str], bool]:
    if column == "activity":
        return lambda value: value == "*" or value in isic.sections
    if column == "area":
        return lambda value: value == "national"
    if column == "size_band":
        return lambda value: value in SIZE_BANDS or value == "*"
    return lambda value: re.fullmatch(r"[0-9]", value) is not None


def _result(rule: str, found: list[tuple[str, str]]) -> RuleResult:
    places = tuple(dict.fromkeys(place for place, _problem in found if place))
    problems = tuple(problem for _place, problem in found)
    return RuleResult(rule=rule, passed=not found, places=places, problems=problems)


def _whole_ok(value: str) -> bool:
    return _WHOLE.fullmatch(value) is not None and len(value) <= WHOLE_NUMBER_DIGITS


def _amount_ok(value: str) -> bool:
    if _AMOUNT.fullmatch(value) is None:
        return False
    whole, _dot, fraction = value.partition(".")
    if len(whole) > AMOUNT_INTEGER_DIGITS or len(fraction) > AMOUNT_FRACTION_DIGITS:
        return False
    return Decimal(value) > 0


def _remainder_nonzero(amount: str, unit: Decimal) -> bool:
    return Fraction(Decimal(amount)) % Fraction(unit) != 0


def _workforce_overlap(
    activity: str,
    key: tuple[str, ...],
    named: set[tuple[str, ...]],
    pooled: set[tuple[str, ...]],
) -> bool:
    if activity != "*":
        reduced = key[: len(key) - 1]
        found = reduced in named
        named.add(reduced)
        return found
    found = key in pooled
    pooled.add(key)
    return found


def _check_rows(
    spec: _FileSpec,
    header: list[str],
    rows: list[list[str]],
    isic: IsicReference,
    declared: DeclaredFormat,
) -> list[RuleResult]:
    name = spec.name
    index: dict[str, int] = {}
    unknown: list[tuple[str, str]] = []
    for position, column in enumerate(header, 1):
        if column in spec.columns and column not in index:
            index[column] = position - 1
        else:
            unknown.append(
                (
                    f"column {position}",
                    f"{name}, column {position}: not a column of the table",
                )
            )
    missing = [
        (c, f"{name}, column {c}: missing") for c in spec.columns if c not in index
    ]
    identifying = [
        (
            f"column {position}",
            f"{name}, column {position}: its name suggests a name, identifier, "
            "address or file",
        )
        for position, column in enumerate(header, 1)
        if suggests_identity(column)
    ]
    complete: list[tuple[int, list[str]]] = []
    incomplete: list[tuple[str, str]] = []
    for number, row in enumerate(rows, 1):
        if len(row) == len(header):
            complete.append((number, row))
        else:
            incomplete.append(
                (
                    f"row {number}",
                    f"{name}, row {number}: its cells do not match the columns",
                )
            )

    def cells(column: str) -> list[tuple[int, str]]:
        if column not in index:
            return []
        return [(number, row[index[column]]) for number, row in complete]

    whole = [
        (c, f"{name}, column {c}, row {n}: not a whole number")
        for c in spec.whole
        for n, value in cells(c)
        if not _whole_ok(value)
    ]
    amounts = [
        (c, f"{name}, column {c}, row {n}: not a positive amount")
        for c in spec.amounts
        for n, value in cells(c)
        if not _amount_ok(value)
    ]
    minimums = [
        (c, f"{name}, column {c}, row {n}: below its minimum")
        for c, least in spec.minimums
        for n, value in cells(c)
        if _whole_ok(value) and int(value) < least
    ]
    codes = [
        (c, f"{name}, column {c}, row {n}: not a valid code")
        for c in spec.codes
        for n, value in cells(c)
        if not _code_check(c, isic)(value)
    ]
    repeated: list[tuple[str, str]] = []
    if all(c in index for c in spec.key):
        seen: dict[tuple[str, ...], int] = {}
        for number, row in complete:
            key = tuple(row[index[c]] for c in spec.key)
            if key in seen:
                place = ", ".join(spec.key)
                repeated.append(
                    (
                        place,
                        f"{name}, columns {place}, row {number}: repeats row {seen[key]}",
                    )
                )
            seen.setdefault(key, number)
    band_plants: list[tuple[str, str]] = []
    no_payroll: list[tuple[str, str]] = []
    overlaps: list[tuple[str, str]] = []
    rounding: list[tuple[str, str]] = []
    if all(c in index for c in spec.columns):
        company_keys: list[tuple[str, ...]] = []
        named: set[tuple[str, ...]] = set()
        pooled: set[tuple[str, ...]] = set()
        for _number, row in complete:
            activity, band = row[index["activity"]], row[index["size_band"]]
            if band == "*" and (spec.name != WORKFORCE_FILE or activity != "*"):
                band_plants.append(
                    ("size_band", "pooled_band_requires_pooled_activity")
                )
            if spec.name == WORKFORCE_FILE and band == "no_payroll":
                no_payroll.append(("size_band", "workforce_no_payroll"))
            key = tuple(row[index[c]] for c in spec.key)
            if spec.name == COMPANIES_FILE:
                overlap = any(
                    all(
                        a == b or a == "*" or b == "*"
                        for a, b in zip(key, prior, strict=True)
                    )
                    for prior in company_keys
                )
                company_keys.append(key)
            else:
                overlap = _workforce_overlap(activity, key, named, pooled)
            if overlap:
                overlaps.append(("activity", "overlapping_cells"))
            if spec.name == WORKFORCE_FILE:
                amount = row[index["salary_level_qar"]]
                if _amount_ok(amount) and _remainder_nonzero(
                    amount, declared.salary_rounding_unit
                ):
                    rounding.append(("salary_level_qar", "salary_rounding"))
    found: dict[str, list[tuple[str, str]]] = {
        "readable": [],
        "columns_known": unknown,
        "columns_present": missing,
        "no_identifying_column": identifying,
        "rows_complete": incomplete,
        "whole_numbers": whole,
        "amounts": amounts,
        "minimums": minimums,
        "codes": codes,
        "one_row_per_cell": repeated,
        "pooled_band_requires_pooled_activity": band_plants,
        "workforce_no_payroll": no_payroll,
        "overlapping_cells": overlaps,
        "salary_rounding": rounding,
    }
    return [_result(rule, found[rule]) for rule in spec.rules]


def _check_file(
    data: bytes, spec: _FileSpec, isic: IsicReference, declared: DeclaredFormat
) -> tuple[FileReport, list[str], list[list[str]]]:
    digest = hashlib.sha256(data).hexdigest()
    parsed = _parse(data)
    if parsed is None:
        problem = f"{spec.name}: not a UTF-8 CSV file with a header row"
        unreadable = _result("readable", [("", problem)])
        return (
            FileReport(spec.name, True, digest, None, None, (), (unreadable,)),
            [],
            [],
        )
    header, rows = parsed
    names = tuple(
        column if column in spec.columns else f"<unknown column {position}>"
        for position, column in enumerate(header, 1)
    )
    rules = tuple(_check_rows(spec, header, rows, isic, declared))
    report = FileReport(spec.name, True, digest, len(rows), len(header), names, rules)
    return report, header, rows


def _require_classification(isic: IsicReference | None) -> IsicReference:
    if isic is None:
        raise CalibrationError("missing_classification")
    return isic


def _checked(
    companies: bytes,
    workforce: bytes,
    declared_bytes: bytes,
    isic: IsicReference,
) -> tuple[DeclaredFormat, list[tuple[FileReport, list[str], list[list[str]]]]]:
    declared = read_declaration(declared_bytes)
    specs = (
        replace(_COMPANIES, minimums=(("companies", declared.min_companies),)),
        replace(_WORKFORCE, minimums=(("employees", declared.min_employees),)),
    )
    payloads = (companies, workforce)
    checked = [
        _check_file(data, spec, isic, declared)
        for data, spec in zip(payloads, specs, strict=True)
    ]
    return declared, checked


def check_table(
    companies: bytes,
    workforce: bytes,
    declared: bytes,
    isic: IsicReference | None,
) -> TableReport:
    """Check explicit inputs; never fall back to a stand-in."""
    _declared, checked = _checked(
        companies, workforce, declared, _require_classification(isic)
    )
    return TableReport(tuple(item[0] for item in checked))


def _first_failed(report: TableReport) -> str | None:
    failed = {
        rule.rule for file in report.files for rule in file.rules if not rule.passed
    }
    for name in RULES:
        if name in failed:
            return name
    return None


def load_table(
    companies: bytes,
    workforce: bytes,
    declared: bytes,
    isic: IsicReference | None,
) -> CalibrationTable:
    """Load a validated table; errors contain rule names only."""
    isic = _require_classification(isic)
    declared_format, checked = _checked(companies, workforce, declared, isic)
    report = TableReport(tuple(item[0] for item in checked))
    failed = _first_failed(report)
    if failed is not None:
        raise CalibrationError(failed)
    (_c, c_header, c_rows), (_w, w_header, w_rows) = checked
    ci = {column: c_header.index(column) for column in COMPANIES_COLUMNS}
    wi = {column: w_header.index(column) for column in WORKFORCE_COLUMNS}
    company_cells = tuple(
        CompanyCell(
            activity=row[ci["activity"]],
            area=row[ci["area"]],
            size_band=row[ci["size_band"]],
            companies=int(row[ci["companies"]]),
            row=number,
        )
        for number, row in enumerate(c_rows, 1)
    )
    workforce_cells = tuple(
        WorkforceCell(
            occupation_group=row[wi["occupation_group"]],
            activity=row[wi["activity"]],
            size_band=row[wi["size_band"]],
            employees=int(row[wi["employees"]]),
            salary_level_qar=Decimal(row[wi["salary_level_qar"]]),
            row=number,
        )
        for number, row in enumerate(w_rows, 1)
    )
    sha256 = {
        done.file: done.sha256 for done in report.files if done.sha256 is not None
    }
    return CalibrationTable(
        companies=company_cells,
        workforce=workforce_cells,
        sha256=sha256,
        declared_format=declared_format,
        sections=isic.sections,
    )
