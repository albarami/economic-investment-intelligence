"""No text form, error, argument, cause or context shows a planted sentinel."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.test_calibration import REFERENCE, handed

from eii_custodian.worldgen.calibration.declared import read_declaration
from eii_custodian.worldgen.calibration.table import (
    FileReport,
    RuleResult,
    TableReport,
    check_table,
    load_table,
)
from eii_custodian.worldgen.calibration.values import (
    CalibrationError,
    ColumnDecl,
    DeclaredFormat,
    TableDecl,
)

ROOT = repository_root(Path(__file__))
STANDIN = ROOT / "custodian/worldgen/calibration/standin"
SENTINEL = "sentinel-leak-token"


def _shown(value: object) -> str:
    return f"{value!s}\n{value!r}\n{getattr(value, 'args', ())!s}"


def _assert_no_sentinel(value: object) -> None:
    text = _shown(value)
    assert SENTINEL not in text
    cause = getattr(value, "__cause__", None)
    context = getattr(value, "__context__", None)
    if cause is not None:
        assert SENTINEL not in _shown(cause)
    if context is not None:
        assert SENTINEL not in _shown(context)


def test_value_text_forms_hide_sentinel() -> None:
    column = ColumnDecl(SENTINEL, "activity")
    table = TableDecl(
        "nationality_mix",
        SENTINEL + ".csv",
        (column,),
        "a" * 64,
        SENTINEL,
        SENTINEL,
    )
    declared = DeclaredFormat(2, 3, Decimal(7), "b" * 64, (table,))
    result = RuleResult("codes", False, (SENTINEL,), (SENTINEL,))
    report = FileReport(SENTINEL, True, "c" * 64, 1, 1, (SENTINEL,), (result,))
    both = TableReport((report,))
    for value in (column, table, declared, result, report, both):
        _assert_no_sentinel(value)


def test_declaration_error_hides_sentinel(capsys: pytest.CaptureFixture[str]) -> None:
    raw = {
        "min_companies": 2,
        "min_employees": 3,
        "salary_rounding_unit": "7",
        SENTINEL: 1,
    }
    with pytest.raises(CalibrationError) as caught:
        read_declaration(json.dumps(raw).encode())
    _assert_no_sentinel(caught.value)
    assert capsys.readouterr() == ("", "")


def test_table_error_hides_sentinel_in_each_place(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "handed"
    folder.mkdir()
    for name in ("companies.csv", "workforce.csv", "declared_format.json"):
        (folder / name).write_bytes((STANDIN / name).read_bytes())
    companies = (
        (folder / "companies.csv")
        .read_text()
        .replace("A,national", f"{SENTINEL},national", 1)
    )
    (folder / "companies.csv").write_text(companies)
    with pytest.raises(CalibrationError) as caught:
        load_table(*handed(folder), REFERENCE)
    _assert_no_sentinel(caught.value)
    report = check_table(*handed(folder), REFERENCE)
    _assert_no_sentinel(report)
    for file in report.files:
        _assert_no_sentinel(file)
        for rule in file.rules:
            _assert_no_sentinel(rule)
    header = (
        (folder / "workforce.csv").read_text().replace("occupation_group", SENTINEL, 1)
    )
    (folder / "workforce.csv").write_text(header)
    with pytest.raises(CalibrationError) as caught_header:
        load_table(*handed(folder), REFERENCE)
    _assert_no_sentinel(caught_header.value)
    declared = json.loads((folder / "declared_format.json").read_text())
    declared[SENTINEL] = 1
    (folder / "declared_format.json").write_text(json.dumps(declared))
    with pytest.raises(CalibrationError) as caught_field:
        read_declaration((folder / "declared_format.json").read_bytes())
    _assert_no_sentinel(caught_field.value)
    named = tmp_path / SENTINEL
    named.mkdir()
    for name in ("companies.csv", "workforce.csv", "declared_format.json"):
        (named / name).write_bytes((STANDIN / name).read_bytes())
    loaded = load_table(*handed(named), REFERENCE)
    _assert_no_sentinel(loaded)
    _assert_no_sentinel(loaded.declared_format)
    assert capsys.readouterr() == ("", "")
