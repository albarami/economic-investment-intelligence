"""Read the further calibration tables, handed as bytes, inside a sandbox grant."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from eii_custodian.worldgen.calibration.selection import SourceChain

from eii_core.calc.exact import unit_share
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant, require_grant
from eii_custodian.worldgen.calibration.table import (
    FileReport,
    RuleResult,
    _amount_ok,
    _parse,
    _result,
    _whole_ok,
    suggests_identity,
)
from eii_custodian.worldgen.calibration.values import (
    CalibrationError,
    ColumnDecl,
    DeclaredFormat,
    TableDecl,
    _hidden,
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
_CATEGORY = re.compile(r"[a-z][a-z0-9_]{0,32}")
_PERCENTILE = re.compile(r"p[0-9]{2}")
_PERIOD = re.compile(r"[0-9]{4}(?:-[0-9]{2})?")


@dataclass(frozen=True, slots=True, repr=False)
class FurtherTable:
    """One further table that passed every declared rule, with its SHA-256."""

    role: str
    file_name: str
    sha256: str
    columns: tuple[ColumnDecl, ...]
    rows: tuple[Mapping[str, str], ...]
    period: str | None = None
    population: str | None = None

    def __repr__(self) -> str:
        return _hidden("FurtherTable")

    def __str__(self) -> str:
        return _hidden("FurtherTable")


@dataclass(frozen=True, slots=True, repr=False)
class GenderState:
    """Private gender draw. Absent input is not drawn; it is not a substitute."""

    status: str
    table: FurtherTable | None
    chain: tuple[SourceChain, ...] = ()

    def __repr__(self) -> str:
        return _hidden("GenderState")

    def __str__(self) -> str:
        return _hidden("GenderState")


@dataclass(frozen=True, slots=True, repr=False)
class FurtherInputs:
    """Nationality and salary are required. Gender may be not drawn."""

    nationality: FurtherTable
    salary: FurtherTable
    gender: GenderState
    reports: tuple[FileReport, ...]

    def __repr__(self) -> str:
        return _hidden("FurtherInputs")

    def __str__(self) -> str:
        return _hidden("FurtherInputs")


def _share_ok(value: str) -> bool:
    """A share has the form and the digit limits of an amount; it lies from 0 to 1.

    The amount rule refuses zero, which a share may be. Its form and limits are
    therefore read from the same text with a one in the place of every nought.
    """
    return _amount_ok(value.replace("0", "1")) and unit_share(Decimal(value))


def _valid(kind: str, value: str, isic: IsicReference) -> bool:
    if kind == "activity":
        return value == "*" or value in isic.sections
    if kind == "occupation_group":
        return re.fullmatch(r"[0-9]", value) is not None
    if kind == "category":
        return _CATEGORY.fullmatch(value) is not None
    if kind == "whole":
        return _whole_ok(value)
    if kind == "amount":
        return _amount_ok(value)
    if kind == "share":
        return _share_ok(value)
    if kind == "size":
        return _CATEGORY.fullmatch(value) is not None
    if kind == "percentile":
        return _PERCENTILE.fullmatch(value) is not None
    if kind == "period":
        return _PERIOD.fullmatch(value) is not None
    if kind == "measure":
        return value in MEASURES
    return False


def _failed(rules: tuple[RuleResult, ...]) -> str:
    return ";".join(sorted({rule.rule for rule in rules if not rule.passed}))


def _load_one(
    data: bytes | None, spec: TableDecl, isic: IsicReference
) -> tuple[FileReport, FurtherTable | None]:
    """Check the handed bytes of one table; only plain bytes count as handed."""
    names = tuple(column.name for column in spec.columns)
    kinds = {column.name: column.kind for column in spec.columns}
    if not isinstance(data, bytes):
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
    digest = hashlib.sha256(data).hexdigest()
    if digest != spec.expected_sha256:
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
    data: bytes | None, spec: TableDecl, isic: IsicReference, log: list[str] | None
) -> tuple[FileReport, FurtherTable]:
    report, table = _load_one(data, spec, isic)
    if log is not None:
        log.append(spec.role)
    if table is None:
        raise CalibrationError(_failed(report.rules))
    return report, table


def load_further(
    tables: Mapping[str, bytes],
    declared: DeclaredFormat,
    isic: IsicReference,
    grant: SandboxGrant | None,
    *,
    needed_mounts: frozenset[str],
    needed_role: str,
    log: list[str] | None = None,
) -> FurtherInputs:
    """Load nationality and salary, and the gender draw when its table is handed.

    `tables` maps a declared role to the bytes of its table. Nothing is opened
    here, and no entry of `tables` is looked up before the grant is checked.
    """
    require_grant(grant, needed_mounts=needed_mounts, needed_role=needed_role)
    if log is not None:
        log.append("further_load")
    by_role = {item.role: item for item in declared.further}
    if any(role not in by_role for role in REQUIRED):
        raise CalibrationError("missing_further_entry")
    if any(role not in by_role for role in tables):
        raise CalibrationError("undeclared_table")
    reports: list[FileReport] = []
    if GENDER not in tables:
        gender = GenderState("not_drawn", None)
        if log is not None:
            log.append(GENDER)
    else:
        report, table = _require(tables[GENDER], by_role[GENDER], isic, log)
        reports.append(report)
        from eii_custodian.worldgen.calibration.private_detail import (
            _private_chain,
            _source_period,
        )

        period = _source_period(table, [])
        gender = GenderState("drawn", table, (_private_chain(table, period or ""),))
    nationality_report, nationality = _require(
        tables.get("nationality_mix"), by_role["nationality_mix"], isic, log
    )
    salary_report, salary = _require(
        tables.get("salary_spread"), by_role["salary_spread"], isic, log
    )
    reports.extend((nationality_report, salary_report))
    return FurtherInputs(nationality, salary, gender, tuple(reports))
