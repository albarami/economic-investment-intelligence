"""S4-T02 B2: invented input formats, residual cells and redacted checks."""

import csv
import hashlib
import json
import shutil
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root

from eii_custodian.worldgen.calibration.declared import read_declaration
from eii_custodian.worldgen.calibration.table import (
    CalibrationError,
    check_table,
    load_table,
    suggests_identity,
)
from eii_custodian.worldgen.calibration.values import rounded_median
from eii_custodian.worldgen.isic import IsicReference

ROOT = repository_root(Path(__file__))
REFERENCE = IsicReference(sections=("A", "B", "C"), section_of_division={}, classes={})
STANDIN = ROOT / "custodian/worldgen/calibration/standin"


def handed(folder: Path) -> tuple[bytes, bytes, bytes]:
    """Read the three files of a test folder and hand over their bytes."""
    return (
        (folder / "companies.csv").read_bytes(),
        (folder / "workforce.csv").read_bytes(),
        (folder / "declared_format.json").read_bytes(),
    )


@pytest.fixture
def table_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "sentinel-folder"
    shutil.copytree(STANDIN, folder)
    return folder


def load(folder: Path):
    companies, workforce, declared = handed(folder)
    return load_table(companies, workforce, declared, REFERENCE)


def edit(folder: Path, filename: str, column: str, value: str) -> None:
    path = folder / filename
    rows = list(csv.reader(path.read_text().splitlines()))
    rows[1][rows[0].index(column)] = value
    with path.open("w", newline="") as output:
        csv.writer(output).writerows(rows)


def test_widened_standin(table_folder: Path) -> None:
    table = load(table_folder)
    assert {c.area for c in table.companies} == {"national"}
    assert {c.size_band for c in table.companies} == {
        "no_payroll",
        "s01_09",
        "s10_49",
        "s50_plus",
    }
    assert {c.size_band for c in table.workforce} == {
        "*",
        "s01_09",
        "s10_49",
        "s50_plus",
    }
    assert all(
        c.activity == "*" or c.activity in REFERENCE.sections for c in table.workforce
    )
    assert (
        table.sha256["companies.csv"]
        == hashlib.sha256((table_folder / "companies.csv").read_bytes()).hexdigest()
    )


@pytest.mark.parametrize(
    "file,column,value,rule",
    [
        ("companies.csv", "area", "sentinel-town", "codes"),
        ("companies.csv", "activity", "Z", "codes"),
        ("companies.csv", "activity", "01", "codes"),
        ("companies.csv", "size_band", "sentinel-band", "codes"),
        ("companies.csv", "companies", "0", "minimums"),
        ("companies.csv", "companies", "1.5", "whole_numbers"),
        ("workforce.csv", "employees", "0", "minimums"),
        ("workforce.csv", "employees", "sentinel-number", "whole_numbers"),
        ("workforce.csv", "salary_level_qar", "sentinel-pay", "amounts"),
        ("workforce.csv", "salary_level_qar", "0", "amounts"),
        ("workforce.csv", "occupation_group", "10", "codes"),
        ("workforce.csv", "size_band", "*", "pooled_band_requires_pooled_activity"),
        ("workforce.csv", "size_band", "no_payroll", "workforce_no_payroll"),
    ],
)
def test_cell_plants(
    table_folder: Path, file: str, column: str, value: str, rule: str
) -> None:
    edit(table_folder, file, column, value)
    with pytest.raises(CalibrationError, match=rule) as caught:
        load(table_folder)
    assert "sentinel" not in str(caught.value)


@pytest.mark.parametrize(
    "change", ["extra", "missing", "repeat", "short", "invalid", "empty"]
)
def test_structure_plants(table_folder: Path, change: str) -> None:
    path = table_folder / "companies.csv"
    rows = list(csv.reader(path.read_text().splitlines()))
    if change == "extra":
        rows = [[*r, "sentinel_name"] for r in rows]
    if change == "missing":
        rows = [r[:-1] for r in rows]
    if change == "repeat":
        rows.append(rows[1])
    if change == "short":
        rows[1] = rows[1][:-1]
    if change == "empty":
        rows = []
    with path.open("w", newline="") as output:
        csv.writer(output).writerows(rows)
    if change == "invalid":
        path.write_bytes(b"\xff")
    with pytest.raises(CalibrationError):
        load(table_folder)


def test_residual_overlap(table_folder: Path) -> None:
    path = table_folder / "workforce.csv"
    with path.open("a") as output:
        output.write("1,*,s01_09,3,21\n")
    with pytest.raises(CalibrationError, match="one_row_per_cell"):
        load(table_folder)
    companies, workforce, declared = handed(table_folder)
    report = check_table(companies, workforce, declared, REFERENCE)
    failed = {
        rule.rule for file in report.files for rule in file.rules if not rule.passed
    }
    assert "overlapping_cells" in failed
    assert "one_row_per_cell" in failed


def test_residual_beside_named_row_is_admitted(table_folder: Path) -> None:
    path = table_folder / "workforce.csv"
    with path.open("a") as output:
        output.write("1,*,s01_09,3,14\n")
    table = load(table_folder)
    assert any(
        cell.activity == "*" and cell.salary_level_qar == 14 for cell in table.workforce
    )


@pytest.mark.parametrize("wildcard_first", [False, True])
def test_companies_wildcard_overlap_restored(
    table_folder: Path, wildcard_first: bool
) -> None:
    path = table_folder / "companies.csv"
    rows = list(csv.reader(path.read_text().splitlines()))
    wildcard = ["*", "national", "s01_09", "2"]
    rows = [rows[0], wildcard, *rows[1:]] if wildcard_first else [*rows, wildcard]
    with path.open("w", newline="") as output:
        csv.writer(output).writerows(rows)
    with pytest.raises(CalibrationError, match="overlapping_cells"):
        load(table_folder)


def test_private_format_controls_minimums_and_unit(table_folder: Path) -> None:
    path = table_folder / "declared_format.json"
    original = json.loads(path.read_text())
    for key, value, rule in [
        ("min_companies", 99, "minimums"),
        ("min_employees", 99, "minimums"),
        ("salary_rounding_unit", "11", "salary_rounding"),
    ]:
        path.write_text(json.dumps({**original, key: value}))
        with pytest.raises(CalibrationError, match=rule):
            load(table_folder)
    path.write_text(json.dumps(original))
    assert load(table_folder).workforce


def test_missing_classification_refuses(table_folder: Path) -> None:
    companies, workforce, declared = handed(table_folder)
    with pytest.raises(CalibrationError, match="missing_classification"):
        load_table(companies, workforce, declared, None)


def test_identity_suggesting_columns() -> None:
    for name in ("trade_name", "establishmentId", "ID", "street_address", "file"):
        assert suggests_identity(name)
    for name in ("activity", "area", "occupation_group", "salary_level_qar", "paid"):
        assert not suggests_identity(name)


def test_rounded_median_reads_format_and_ties(table_folder):
    from decimal import Decimal

    fmt = read_declaration((table_folder / "declared_format.json").read_bytes())
    assert rounded_median([Decimal("14"), Decimal("21")], fmt) == Decimal("14")
    assert rounded_median(
        [Decimal("14"), Decimal("21"), Decimal("28")], fmt
    ) == Decimal("21")
    assert rounded_median([Decimal("21"), Decimal("28")], fmt) == Decimal("28")
