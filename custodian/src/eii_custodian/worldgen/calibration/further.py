"""Read the further calibration tables inside a supplied sandbox grant."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from eii_custodian.worldgen.calibration.selection import SourceChain

from eii_core.calc.exact import positive_amount, unit_share
from eii_custodian.worldgen.calibration.declared import ColumnDecl, TableDecl
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant, require_grant
from eii_custodian.worldgen.calibration.table import (
    CalibrationError,
    DeclaredFormat,
    FileReport,
    RuleResult,
    _parse,
    suggests_identity,
)
from eii_custodian.worldgen.isic import IsicReference

REQUIRED = ("nationality_mix", "salary_spread")
GENDER = "gender_mix"
KEY_KINDS = frozenset(
    {
        "activity",
        "occupation_group",
        "category",
        "percentile",
        "period",
        "measure",
        "size",
    }
)
MEASURES = frozenset(
    {
        "monthly",
        "annual",
        "basic",
        "net",
        "mean",
        "establishments",
        "employees",
    }
)
RULES = (
    "readable",
    "columns_known",
    "columns_present",
    "no_identifying_column",
    "rows_complete",
    "whole_numbers",
    "amounts",
    "shares",
    "codes",
    "one_row_per_cell",
)
_WHOLE = re.compile(r"[0-9]+")
_AMOUNT = re.compile(r"[0-9]+(?:\.[0-9]+)?")
_CATEGORY = re.compile(r"[a-z][a-z0-9_]{0,32}")
_PERCENTILE = re.compile(r"p[0-9]{2}")
_PERIOD = re.compile(r"[0-9]{4}(?:-[0-9]{2})?")


@dataclass(frozen=True, slots=True)
class FurtherTable:
    """One further table that passed every declared rule, with its SHA-256."""

    role: str
    file_name: str
    sha256: str
    columns: tuple[ColumnDecl, ...]
    rows: tuple[Mapping[str, str], ...]
    period: str | None = None
    population: str | None = None


@dataclass(frozen=True, slots=True)
class GenderState:
    """Private gender draw. Absent input is not drawn; it is not a substitute."""

    status: str
    table: FurtherTable | None
    chain: tuple[SourceChain, ...] = ()


@dataclass(frozen=True, slots=True)
class FurtherInputs:
    """Nationality and salary are required. Gender may be not drawn."""

    nationality: FurtherTable
    salary: FurtherTable
    gender: GenderState
    reports: tuple[FileReport, ...]


def _valid(kind: str, value: str, isic: IsicReference) -> bool:
    if kind == "activity":
        return value == "*" or value in isic.sections
    if kind == "occupation_group":
        return re.fullmatch(r"[0-9]", value) is not None
    if kind == "category":
        return _CATEGORY.fullmatch(value) is not None
    if kind == "whole":
        return _WHOLE.fullmatch(value) is not None
    if kind == "amount":
        return _AMOUNT.fullmatch(value) is not None and positive_amount(Decimal(value))
    if kind == "share":
        return _AMOUNT.fullmatch(value) is not None and unit_share(Decimal(value))
    if kind == "size":
        return _CATEGORY.fullmatch(value) is not None
    if kind == "percentile":
        return _PERCENTILE.fullmatch(value) is not None
    if kind == "period":
        return _PERIOD.fullmatch(value) is not None
    if kind == "measure":
        return value in MEASURES
    return False


def _result(rule: str, found: list[tuple[str, str]]) -> RuleResult:
    places = tuple(dict.fromkeys(place for place, _problem in found if place))
    problems = tuple(problem for _place, problem in found)
    return RuleResult(rule=rule, passed=not found, places=places, problems=problems)


def _failed(rules: tuple[RuleResult, ...]) -> str:
    return ";".join(sorted({rule.rule for rule in rules if not rule.passed}))


def _load_one(
    folder: Path, spec: TableDecl, isic: IsicReference
) -> tuple[FileReport, FurtherTable | None]:
    path = folder / spec.file_name
    names = tuple(column.name for column in spec.columns)
    kinds = {column.name: column.kind for column in spec.columns}
    if not path.is_file():
        report = FileReport(
            spec.file_name,
            False,
            None,
            None,
            None,
            (),
            (_result("readable", [("", f"{spec.file_name}: missing")]),),
        )
        return report, None
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if spec.expected_sha256 is not None and digest != spec.expected_sha256:
        report = FileReport(
            spec.file_name,
            True,
            digest,
            None,
            None,
            (),
            (_result("digest", [("", "digest_mismatch")]),),
        )
        return report, None
    parsed = _parse(data)
    if parsed is None:
        report = FileReport(
            spec.file_name,
            True,
            digest,
            None,
            None,
            (),
            (_result("readable", [("", f"{spec.file_name}: unreadable")]),),
        )
        return report, None
    header, rows = parsed
    index: dict[str, int] = {}
    unknown: list[tuple[str, str]] = []
    identifying: list[tuple[str, str]] = []
    for position, column in enumerate(header, 1):
        if suggests_identity(column):
            identifying.append((f"column {position}", f"column {position}: identity"))
        if column in kinds and column not in index:
            index[column] = position - 1
        else:
            unknown.append((f"column {position}", f"column {position}: unknown"))
    missing = [
        (column, f"column {column}: missing") for column in names if column not in index
    ]
    complete: list[tuple[int, list[str]]] = []
    incomplete: list[tuple[str, str]] = []
    for number, row in enumerate(rows, 1):
        if len(row) == len(header):
            complete.append((number, row))
        else:
            incomplete.append((f"row {number}", f"row {number}: incomplete"))
    whole: list[tuple[str, str]] = []
    amounts: list[tuple[str, str]] = []
    shares: list[tuple[str, str]] = []
    codes: list[tuple[str, str]] = []
    for column, kind in kinds.items():
        if column not in index:
            continue
        for number, row in complete:
            value = row[index[column]]
            if _valid(kind, value, isic):
                continue
            place = (column, f"column {column}, row {number}: invalid")
            if kind == "whole":
                whole.append(place)
            elif kind == "amount":
                amounts.append(place)
            elif kind == "share":
                shares.append(place)
            else:
                codes.append(place)
    repeated: list[tuple[str, str]] = []
    key = tuple(column.name for column in spec.columns if column.kind in KEY_KINDS)
    if key and all(column in index for column in key):
        seen: dict[tuple[str, ...], int] = {}
        for number, row in complete:
            token = tuple(row[index[column]] for column in key)
            if token in seen:
                repeated.append(("key", f"row {number}: repeat"))
            seen.setdefault(token, number)
    found = {
        "readable": [],
        "columns_known": unknown,
        "columns_present": missing,
        "no_identifying_column": identifying,
        "rows_complete": incomplete,
        "whole_numbers": whole,
        "amounts": amounts,
        "shares": shares,
        "codes": codes,
        "one_row_per_cell": repeated,
    }
    rules = tuple(_result(rule, found[rule]) for rule in RULES)
    shown = tuple(
        column if column in kinds else f"<unknown column {position}>"
        for position, column in enumerate(header, 1)
    )
    report = FileReport(
        spec.file_name, True, digest, len(rows), len(header), shown, rules
    )
    if not report.passed:
        return report, None
    loaded = tuple(
        {column: row[index[column]] for column in names} for _number, row in complete
    )
    table = FurtherTable(
        spec.role,
        spec.file_name,
        digest,
        spec.columns,
        loaded,
        spec.period,
        spec.population,
    )
    return report, table


def _require(
    folder: Path, spec: TableDecl, isic: IsicReference, log: list[str] | None
) -> tuple[FileReport, FurtherTable]:
    report, table = _load_one(folder, spec, isic)
    if log is not None:
        log.append(spec.role)
    if table is None:
        raise CalibrationError(_failed(report.rules))
    return report, table


def load_further(
    folder: Path,
    declared: DeclaredFormat,
    isic: IsicReference,
    grant: SandboxGrant | None,
    *,
    needed_mounts: frozenset[str],
    needed_role: str,
    log: list[str] | None = None,
) -> FurtherInputs:
    """Load nationality and salary, and the gender draw when its file is present."""
    require_grant(grant, needed_mounts=needed_mounts, needed_role=needed_role)
    if log is not None:
        log.append("further_load")
    by_role = {item.role: item for item in declared.further}
    if any(role not in by_role for role in REQUIRED):
        raise CalibrationError("missing_further_entry")
    reports: list[FileReport] = []
    gender_decl = by_role.get(GENDER)
    if gender_decl is None or not (folder / gender_decl.file_name).is_file():
        gender = GenderState("not_drawn", None)
        if log is not None:
            log.append(GENDER)
    else:
        report, table = _require(folder, gender_decl, isic, log)
        reports.append(report)
        from eii_custodian.worldgen.calibration.private_detail import (
            _private_chain,
            _source_period,
        )

        period = _source_period(table, [])
        gender = GenderState("drawn", table, (_private_chain(table, period or ""),))
    nationality_report, nationality = _require(
        folder, by_role["nationality_mix"], isic, log
    )
    salary_report, salary = _require(folder, by_role["salary_spread"], isic, log)
    reports.extend((nationality_report, salary_report))
    return FurtherInputs(nationality, salary, gender, tuple(reports))
