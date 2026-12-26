"""Value classes and StockResult hide cell, key, weight and row values."""

from decimal import Decimal
from fractions import Fraction
from types import MappingProxyType

from eii_custodian.worldgen.calibration.table import FileReport, RuleResult, TableReport
from eii_custodian.worldgen.calibration.values import (
    CalibrationTable,
    ColumnDecl,
    CompanyCell,
    DeclaredFormat,
    TableDecl,
    WorkerGroups,
    WorkforceCell,
)
from eii_custodian.worldgen.employment.stock import StockResult

PLANTED = (
    "SYN-activity",
    "SYN-area",
    "s01_09",
    "17",
    "SYN-occ",
    "23",
    "syn_secret",
    "SYN-person",
    "SYN-key",
)


def _shown(value: object) -> str:
    return f"{value!s}\n{value!r}"


def _assert_hidden(value: object) -> None:
    text = _shown(value)
    for planted in PLANTED:
        assert planted not in text


def test_company_cell_text_hides_values() -> None:
    _assert_hidden(CompanyCell("SYN-activity", "SYN-area", "s01_09", 17, 3))


def test_workforce_cell_text_hides_values() -> None:
    _assert_hidden(
        WorkforceCell("SYN-occ", "SYN-activity", "s01_09", 17, Decimal(23), 4)
    )


def test_declared_format_text_hides_values() -> None:
    _assert_hidden(DeclaredFormat(17, 17, Decimal(23), "a" * 64))


def test_calibration_table_text_hides_values() -> None:
    table = CalibrationTable(
        (CompanyCell("SYN-activity", "SYN-area", "s01_09", 17, 3),),
        (WorkforceCell("SYN-occ", "SYN-activity", "s01_09", 17, Decimal(23), 4),),
        {"companies.csv": "b" * 64},
        DeclaredFormat(1, 1, Decimal(7), "c" * 64),
        ("SYN-activity",),
    )
    _assert_hidden(table)


def test_worker_groups_text_hides_values() -> None:
    _assert_hidden(WorkerGroups(("syn_secret",), (Fraction(1),), "d" * 64))


def test_column_decl_text_hides_values() -> None:
    _assert_hidden(ColumnDecl("SYN-activity", "activity"))


def test_table_decl_text_hides_values() -> None:
    _assert_hidden(
        TableDecl(
            "nationality_mix",
            "SYN-activity.csv",
            (ColumnDecl("SYN-activity", "activity"),),
            "a" * 64,
            "SYN-area",
            "SYN-key",
        )
    )


def test_rule_result_text_hides_values() -> None:
    _assert_hidden(RuleResult("codes", False, ("SYN-activity",), ("17",)))


def test_file_report_text_hides_values() -> None:
    _assert_hidden(
        FileReport(
            "SYN-activity",
            True,
            "b" * 64,
            17,
            1,
            ("SYN-area",),
            (RuleResult("codes", True),),
        )
    )


def test_table_report_text_hides_values() -> None:
    _assert_hidden(
        TableReport(
            (
                FileReport(
                    "SYN-activity",
                    True,
                    "b" * 64,
                    17,
                    1,
                    ("SYN-area",),
                    (RuleResult("codes", True),),
                ),
            )
        )
    )


def test_stock_result_text_hides_values() -> None:
    result = StockResult(
        (
            MappingProxyType(
                {"person_id": "SYN-person", "registration_number": "SYN-key"}
            ),
        ),
        (MappingProxyType({"person_id": "SYN-person", "salary_target_qar": "23"}),),
        MappingProxyType({"counts": {"with_jobs": 17}}),
    )
    _assert_hidden(result)
