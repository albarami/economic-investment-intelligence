"""Exact calibration reports and boundary plants, using invented inputs only."""

import hashlib
import json
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.test_calibration import REFERENCE, edit, handed
from custodian.tests.test_calibration import table_folder as table_fixture

from eii_custodian.worldgen.calibration import table as t
from eii_custodian.worldgen.calibration.declared import read_declaration
from eii_custodian.worldgen.calibration.values import rounded_median

# Reuse the existing stand-in fixture without creating a second fixture builder.
table_folder = table_fixture


def exact_error(call: Callable[[], object], message: str) -> t.CalibrationError:
    with pytest.raises(t.CalibrationError) as caught:
        call()
    assert str(caught.value) == message
    return caught.value


def report(folder: Path) -> t.TableReport:
    companies, workforce, declared = handed(folder)
    return t.check_table(companies, workforce, declared, REFERENCE)


def rule(folder: Path, filename: str, name: str) -> t.RuleResult:
    return next(
        result
        for file in report(folder).files
        if file.file == filename
        for result in file.rules
        if result.rule == name
    )


@pytest.mark.parametrize("data", [b'"SYN-unclosed', b'"SYN"tail\n'])
def test_strict_csv(table_folder: Path, data: bytes) -> None:
    (table_folder / "companies.csv").write_bytes(data)
    file = report(table_folder).files[0]
    assert file == t.FileReport(
        "companies.csv",
        True,
        hashlib.sha256(data).hexdigest(),
        None,
        None,
        (),
        (
            t.RuleResult(
                "readable",
                False,
                (),
                ("companies.csv: not a UTF-8 CSV file with a header row",),
            ),
        ),
    )


@pytest.mark.parametrize(
    "data,expected",
    [
        (b'"SYN\r\nheader"\r\n"SYN\rvalue"\r\n', (["SYN\r\nheader"], [["SYN\rvalue"]])),
        (b"SYN-header\rSYN-value\r", (["SYN-header"], [["SYN-value"]])),
    ],
)
def test_csv_newlines(data: bytes, expected: tuple[list[str], list[list[str]]]) -> None:
    # Public reports redact unknown headers and invalid code values; the parser
    # boundary is needed to observe preservation of embedded line endings.
    assert t._parse(data) == expected


def test_header_report(table_folder: Path) -> None:
    (table_folder / "companies.csv").write_text(
        "activity,area,size_band,companies,SYN_name,companies\n"
        "A,national,s01_09,2,SYN,2\n"
    )
    file = report(table_folder).files[0]
    assert file.rows == 1
    assert file.columns == 6
    assert file.column_names == (
        "activity",
        "area",
        "size_band",
        "companies",
        "<unknown column 5>",
        "companies",
    )
    assert rule(table_folder, "companies.csv", "columns_known") == t.RuleResult(
        "columns_known",
        False,
        ("column 5", "column 6"),
        (
            "companies.csv, column 5: not a column of the table",
            "companies.csv, column 6: not a column of the table",
        ),
    )
    assert rule(table_folder, "companies.csv", "no_identifying_column") == t.RuleResult(
        "no_identifying_column",
        False,
        ("column 5",),
        (
            "companies.csv, column 5: its name suggests a name, identifier, address or file",
        ),
    )


def test_row_report(table_folder: Path) -> None:
    (table_folder / "companies.csv").write_text(
        "activity,area,size_band,companies\nA,national,s01_09\nA,national,s01_09,SYN\n"
    )
    assert rule(table_folder, "companies.csv", "rows_complete") == t.RuleResult(
        "rows_complete",
        False,
        ("row 1",),
        ("companies.csv, row 1: its cells do not match the columns",),
    )
    assert rule(table_folder, "companies.csv", "whole_numbers") == t.RuleResult(
        "whole_numbers",
        False,
        ("companies",),
        ("companies.csv, column companies, row 2: not a whole number",),
    )
    companies, workforce, declared = handed(table_folder)
    exact_error(
        lambda: t.load_table(companies, workforce, declared, REFERENCE),
        "rows_complete",
    )


def test_repeated_cell_report(table_folder: Path) -> None:
    (table_folder / "companies.csv").write_text(
        "activity,area,size_band,companies\n"
        "A,national,s01_09,2\nA,national,s01_09,2\nA,national,s01_09,2\n"
    )
    assert rule(table_folder, "companies.csv", "one_row_per_cell") == t.RuleResult(
        "one_row_per_cell",
        False,
        ("activity, area, size_band",),
        (
            "companies.csv, columns activity, area, size_band, row 2: repeats row 1",
            "companies.csv, columns activity, area, size_band, row 3: repeats row 1",
        ),
    )
    assert rule(table_folder, "companies.csv", "overlapping_cells") == t.RuleResult(
        "overlapping_cells",
        False,
        ("activity",),
        ("overlapping_cells", "overlapping_cells"),
    )


@pytest.mark.parametrize(
    "column,value,name,place",
    [
        ("size_band", "*", "pooled_band_requires_pooled_activity", "size_band"),
        ("size_band", "no_payroll", "workforce_no_payroll", "size_band"),
        ("salary_level_qar", "1", "salary_rounding", "salary_level_qar"),
    ],
)
def test_named_report(
    table_folder: Path, column: str, value: str, name: str, place: str
) -> None:
    edit(table_folder, "workforce.csv", column, value)
    assert rule(table_folder, "workforce.csv", name) == t.RuleResult(
        name,
        False,
        (place,),
        (name,),
    )


def test_positive_fraction_and_loaded_rows(table_folder: Path) -> None:
    (table_folder / "declared_format.json").write_text(
        '{"min_companies":1,"min_employees":1,"salary_rounding_unit":"0.5"}'
    )
    (table_folder / "companies.csv").write_text(
        "companies,size_band,area,activity\n1,s01_09,national,A\n2,s10_49,national,B\n"
    )
    (table_folder / "workforce.csv").write_text(
        "salary_level_qar,employees,size_band,activity,occupation_group\n"
        "0.5,1,s01_09,A,1\n1,2,s10_49,B,2\n"
    )
    companies, workforce, declared = handed(table_folder)
    loaded = t.load_table(companies, workforce, declared, REFERENCE)
    assert loaded.companies == (
        t.CompanyCell("A", "national", "s01_09", 1, 1),
        t.CompanyCell("B", "national", "s10_49", 2, 2),
    )
    assert loaded.workforce == (
        t.WorkforceCell("1", "A", "s01_09", 1, Decimal("0.5"), 1),
        t.WorkforceCell("2", "B", "s10_49", 2, Decimal("1"), 2),
    )
    assert loaded.sections == ("A", "B", "C")
    assert (
        loaded.declared_format.sha256
        == hashlib.sha256(
            (table_folder / "declared_format.json").read_bytes()
        ).hexdigest()
    )


@pytest.mark.parametrize(
    "raw,code",
    [
        ([], "declared_format_shape"),
        ({}, "declared_format_shape"),
        (
            {
                "SYN_extra": 1,
                "min_companies": 1,
                "min_employees": 1,
                "salary_rounding_unit": "1",
            },
            "declared_format_shape",
        ),
        (
            {"min_companies": True, "min_employees": 1, "salary_rounding_unit": "1"},
            "declared_format_minimum",
        ),
        (
            {"min_companies": 0, "min_employees": 1, "salary_rounding_unit": "1"},
            "declared_format_minimum",
        ),
        (
            {"min_companies": 1, "min_employees": 0, "salary_rounding_unit": "1"},
            "declared_format_minimum",
        ),
        (
            {"min_companies": 1, "min_employees": 1, "salary_rounding_unit": 1},
            "declared_format_unit",
        ),
        (
            {"min_companies": 1, "min_employees": 1, "salary_rounding_unit": "0"},
            "declared_format_unit",
        ),
        (
            {"min_companies": 1, "min_employees": 1, "salary_rounding_unit": "-1"},
            "declared_format_unit",
        ),
        (
            {
                "min_companies": 1,
                "min_employees": 1,
                "salary_rounding_unit": "Infinity",
            },
            "declared_format_unit",
        ),
        (
            {"min_companies": 1, "min_employees": 1, "salary_rounding_unit": "NaN"},
            "declared_format_unit",
        ),
    ],
)
def test_format_refusals(raw: object, code: str) -> None:
    exact_error(lambda: read_declaration(json.dumps(raw).encode()), code)


def test_missing_inputs(table_folder: Path) -> None:
    companies, workforce, declared = handed(table_folder)
    exact_error(
        lambda: t.check_table(companies, workforce, declared, None),
        "missing_classification",
    )


@pytest.mark.parametrize("values", [[], ["NaN"], ["Infinity"], ["-Infinity"]])
def test_median_refusals(values: list[str]) -> None:
    fmt = t.DeclaredFormat(1, 1, Decimal("0.5"), "SYN-digest")
    exact_error(
        lambda: rounded_median([Decimal(v) for v in values], fmt), "median_values"
    )


@pytest.mark.parametrize(
    "raw,message",
    [
        ({}, "declared_format_shape"),
        (
            {"min_companies": False, "min_employees": 1, "salary_rounding_unit": "1"},
            "declared_format_minimum",
        ),
        (
            {"min_companies": 1, "min_employees": 1, "salary_rounding_unit": 1},
            "declared_format_unit",
        ),
        (
            {"min_companies": 1, "min_employees": 1, "salary_rounding_unit": "0"},
            "declared_format_unit",
        ),
    ],
)
def test_format_retained_context(raw: object, message: str) -> None:
    caught = exact_error(lambda: read_declaration(json.dumps(raw).encode()), message)
    assert caught.__cause__ is None
    assert caught.__context__ is None


def test_format_parse_retained_context() -> None:
    caught = exact_error(lambda: read_declaration(b"{"), "declared_format_shape")
    assert caught.__cause__ is None
    assert caught.__context__ is None
