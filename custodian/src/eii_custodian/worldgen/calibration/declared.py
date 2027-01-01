"""Declared names and columns of the further calibration tables."""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal

from eii_custodian.worldgen.calibration.values import (
    CalibrationError,
    ColumnDecl,
    DeclaredFormat,
    TableDecl,
)
from eii_custodian.worldgen.employment.constants import FILE_STEM_MAX, SHA256_HEX_LENGTH

FILE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0," + str(FILE_STEM_MAX) + r"}\.csv")
ROLES = frozenset({"nationality_mix", "gender_mix", "salary_spread"})
KINDS = frozenset(
    {
        "activity",
        "occupation_group",
        "category",
        "whole",
        "share",
        "amount",
        "percentile",
        "period",
        "measure",
        "size",
    }
)
_OPTIONAL = frozenset({"sha256", "period", "population"})
_REQUIRED_TOP = frozenset({"min_companies", "min_employees", "salary_rounding_unit"})
_RESERVED_FILES = frozenset({"companies.csv", "workforce.csv", "declared_format.json"})
_SHA256 = re.compile(r"[0-9a-f]{" + str(SHA256_HEX_LENGTH) + r"}")
_PLAIN = re.compile(r"[0-9]+(?:\.[0-9]+)?")
_DUPLICATE = "duplicate_field"


def read_declaration(data: bytes) -> DeclaredFormat:
    """Read one declaration from the handed bytes; digest those same bytes."""
    parsed, fault = _parse_object(data)
    if fault is not None or parsed is None:
        raise CalibrationError("declared_format_shape")
    further_raw = parsed.get("further_tables", [])
    allowed = _REQUIRED_TOP | {"further_tables", "pay_declaration"}
    if not _REQUIRED_TOP <= set(parsed) or not set(parsed) <= allowed:
        raise CalibrationError("declared_format_shape")
    further, missing_sha, missing_meta, shape = _further_tables(further_raw)
    if shape:
        raise CalibrationError("declared_format_shape")
    min_companies = parsed["min_companies"]
    min_employees = parsed["min_employees"]
    if type(min_companies) is not int or min_companies < 1:
        raise CalibrationError("declared_format_minimum")
    if type(min_employees) is not int or min_employees < 1:
        raise CalibrationError("declared_format_minimum")
    unit_raw = parsed["salary_rounding_unit"]
    if not isinstance(unit_raw, str) or _PLAIN.fullmatch(unit_raw) is None:
        raise CalibrationError("declared_format_unit")
    unit = Decimal(unit_raw)
    if not unit.is_finite() or unit <= 0:
        raise CalibrationError("declared_format_unit")
    if missing_sha:
        raise CalibrationError("missing_sha256")
    if missing_meta:
        raise CalibrationError("missing_metadata")
    return DeclaredFormat(
        min_companies,
        min_employees,
        unit,
        hashlib.sha256(data).hexdigest(),
        further,
        _block_text(parsed),
    )


def _block_text(parsed: dict[str, object]) -> str | None:
    """Hand the pay block on as text, unjudged; absent and null stay apart."""
    if "pay_declaration" not in parsed:
        return None
    try:
        return json.dumps(parsed["pay_declaration"])
    except RecursionError:
        pass
    raise CalibrationError("declared_format_shape")


def _parse_object(data: bytes) -> tuple[dict[str, object] | None, str | None]:
    text: str | None = None
    parsed: object = None
    fault: str | None = None
    try:
        text = data.decode("utf-8-sig")
        parsed = json.loads(text, object_pairs_hook=_unique_object)
    except UnicodeDecodeError:
        fault = "declared_format_shape"
    except json.JSONDecodeError:
        fault = "declared_format_shape"
    except RecursionError:
        fault = "declared_format_shape"
    except ValueError:
        fault = "declared_format_shape"
    except OverflowError:
        fault = "declared_format_shape"
    if fault is not None:
        return None, fault
    if not isinstance(parsed, dict):
        return None, "declared_format_shape"
    return parsed, None


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    seen: set[str] = set()
    built: dict[str, object] = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError(_DUPLICATE)
        seen.add(key)
        built[key] = value
    return built


def _further_tables(
    raw: object,
) -> tuple[tuple[TableDecl, ...], bool, bool, bool]:
    if not isinstance(raw, list):
        return (), False, False, True
    from eii_custodian.worldgen.calibration.table import suggests_identity

    tables: list[TableDecl] = []
    roles: set[str] = set()
    files: set[str] = set()
    missing_sha = False
    missing_meta = False
    for item in raw:
        if not isinstance(item, dict):
            return (), False, False, True
        if not {"role", "file", "columns"} <= set(item):
            return (), False, False, True
        if not set(item) <= {"role", "file", "columns"} | _OPTIONAL:
            return (), False, False, True
        role = item["role"]
        file_name = item["file"]
        columns = item["columns"]
        if (
            not isinstance(role, str)
            or role not in ROLES
            or role in roles
            or not isinstance(file_name, str)
            or FILE_NAME.fullmatch(file_name) is None
            or file_name in _RESERVED_FILES
            or file_name in files
            or not isinstance(columns, list)
            or not columns
        ):
            return (), False, False, True
        roles.add(role)
        files.add(file_name)
        parsed_columns: list[ColumnDecl] = []
        names: set[str] = set()
        for column in columns:
            if not isinstance(column, dict) or set(column) != {"name", "kind"}:
                return (), False, False, True
            name = column["name"]
            kind = column["kind"]
            if (
                not isinstance(name, str)
                or not isinstance(kind, str)
                or not name
                or name in names
                or kind not in KINDS
                or suggests_identity(name)
            ):
                return (), False, False, True
            names.add(name)
            parsed_columns.append(ColumnDecl(name, kind))
        expected: str | None = None
        period: str | None = None
        population: str | None = None
        if "sha256" in item:
            value = item["sha256"]
            if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
                return (), False, False, True
            expected = value
        else:
            missing_sha = True
        if "period" in item:
            value = item["period"]
            if not isinstance(value, str) or not value.strip():
                return (), False, False, True
            period = value
        else:
            missing_meta = True
        if "population" in item:
            value = item["population"]
            if not isinstance(value, str) or not value.strip():
                return (), False, False, True
            population = value
        else:
            missing_meta = True
        tables.append(
            TableDecl(
                role, file_name, tuple(parsed_columns), expected, period, population
            )
        )
    return tuple(tables), missing_sha, missing_meta, False
