"""Ill-formed amounts and counts end in a report; well-formed ones keep today's answers."""

from __future__ import annotations

import random
import sys
from collections import Counter
from pathlib import Path

import pytest
from builders import ESTABLISHMENT, write_bundle
from test_contract_plants import _check_wages, _wage_file, _wage_rows
from test_mobility_panel import _catalogue, _check, _presence

from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.conformance.rows_wages import WageRows
from eii_custodian.conformance.rules_wages import check_wages
from eii_custodian.conformance.schema_check import load_schema, value_defect
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]
AMOUNT_KINDS = {
    "not_a_number": "invented-amount",
    "nan": "NaN",
    "overflow": "1e999999999",
}
RECORD_AMOUNTS = (
    "net_salary",
    "basic_salary",
    "extra_hours",
    "extra_income",
    "deductions",
    "housing_allowance",
    "food_allowance",
    "transport_allowance",
    "overtime_allowance",
)
FILE_AMOUNTS = ("total_salaries",)
COUNT_TEXTS = {
    "superscript": "\u00b2",
    "arabic_indic": "\u0662",
    "too_long": "9" * 5000,
}
COUNT_FIELDS = (
    ("salary_file", "record_count"),
    ("salary_record", "working_days"),
    ("salary_record", "record_sequence"),
)
SEED = 1230
DEPENDENCIES = FeedDependencies(
    register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),)
)
COVERAGE = (("2026-01", "complete"),)
PERIOD = "2026-01/2026-01"


def _rule_ids(report: object) -> set[str]:
    return {entry.rule_id for entry in report.entries}  # type: ignore[attr-defined]


def _whole(files: tuple[Row, ...], records: tuple[Row, ...]) -> Tally:
    tally = Tally()
    check_wages(tally, files, records, DEPENDENCIES, COVERAGE, PERIOD)
    return tally


def _rows(files: tuple[Row, ...], records: tuple[Row, ...]) -> Tally:
    tally = Tally()
    with WageRows(DEPENDENCIES, COVERAGE, PERIOD) as judge:
        for index, row in enumerate(files):
            judge.row(tally, "salary_file", index, row)
        for index, row in enumerate(records):
            judge.row(tally, "salary_record", index, row)
        judge.end(tally)
    return tally


def _wage_tables(
    file_changes: dict[str, str] | None = None,
    record_changes: dict[str, str] | None = None,
) -> dict[str, list[Row]]:
    file_row = _wage_file(**(file_changes or {}))
    record = _wage_rows()
    record.update(record_changes or {})
    return {"salary_file": [file_row], "salary_record": [record]}


@pytest.mark.parametrize("kind", tuple(AMOUNT_KINDS))
@pytest.mark.parametrize("column", RECORD_AMOUNTS)
def test_t1_record_amount_ends_in_dat08(tmp_path: Path, kind: str, column: str) -> None:
    text = AMOUNT_KINDS[kind]
    tables = _wage_tables(record_changes={column: text})
    bundle = write_bundle(tmp_path / "feed", "wages.v1", tables)
    report = _check_wages(bundle, tmp_path)
    assert "DAT-08" in _rule_ids(report)
    files = tuple(tables["salary_file"])
    records = tuple(tables["salary_record"])
    whole, rows = _whole(files, records), _rows(files, records)
    assert whole.entries() == rows.entries()
    reasons = {(entry.rule_id, entry.reason) for entry in whole.entries()}
    if column == "basic_salary":
        assert ("DAT-43", "BASIC_NOT_POSITIVE") not in reasons


@pytest.mark.parametrize("kind", tuple(AMOUNT_KINDS))
@pytest.mark.parametrize("column", FILE_AMOUNTS)
def test_t1_file_total_ends_in_dat08(tmp_path: Path, kind: str, column: str) -> None:
    text = AMOUNT_KINDS[kind]
    tables = _wage_tables(file_changes={column: text})
    bundle = write_bundle(tmp_path / "feed", "wages.v1", tables)
    report = _check_wages(bundle, tmp_path)
    assert "DAT-08" in _rule_ids(report)
    files = tuple(tables["salary_file"])
    records = tuple(tables["salary_record"])
    whole, rows = _whole(files, records), _rows(files, records)
    assert whole.entries() == rows.entries()


@pytest.mark.parametrize("kind", tuple(COUNT_TEXTS))
@pytest.mark.parametrize("table,column", COUNT_FIELDS)
def test_t2_wage_count_ends_in_dat08(
    tmp_path: Path, kind: str, table: str, column: str
) -> None:
    text = COUNT_TEXTS[kind]
    changes = {column: text}
    tables = (
        _wage_tables(file_changes=changes)
        if table == "salary_file"
        else _wage_tables(record_changes=changes)
    )
    bundle = write_bundle(tmp_path / "feed", "wages.v1", tables)
    report = _check_wages(bundle, tmp_path)
    assert "DAT-08" in _rule_ids(report)
    files = tuple(tables["salary_file"])
    records = tuple(tables["salary_record"])
    whole, rows = _whole(files, records), _rows(files, records)
    assert whole.entries() == rows.entries()


@pytest.mark.parametrize(
    "count,days,told",
    [
        ("\u0661", "\u0662\u0660", False),  # one record and twenty days, in Arabic
        ("\u0662", "20", True),
        ("\u00b9", "20", True),  # a raised one is a digit and no number
    ],
)
def test_t2_digits_of_another_script_give_their_number_as_before(
    count: str, days: str, told: bool
) -> None:
    files = (_wage_file(record_count=count),)
    record = _wage_rows() | {"working_days": days, "basic_salary": "999"}
    whole, rows = _whole(files, (record,)), _rows(files, (record,))
    assert whole.entries() == rows.entries()
    found = {(entry.rule_id, entry.reason) for entry in whole.entries()}
    assert (("DAT-41", "RECORD_COUNT") in found) is told
    assert ("DAT-47", "QUALITY_SHARE_MISMATCH") in found  # a full month below the floor


@pytest.mark.parametrize("kind", tuple(COUNT_TEXTS))
def test_t2_panel_size_ends_in_dat08(tmp_path: Path, kind: str) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = write_bundle(
        tmp_path / "feed",
        "mobility.v1",
        {
            "presence_hourly": _presence(COUNT_TEXTS[kind]),
            "od_hourly": [],
            "presence_split_hourly": [],
            "od_split_hourly": [],
        },
    )
    report = _check(bundle, catalogue)
    assert "DAT-08" in _rule_ids(report)


def _cents(value: int) -> str:
    return f"{value // 100}.{value % 100:02d}"


def test_t5_drawn_well_formed_numbers_are_still_judged_as_numbers() -> None:
    """The expected answers come from the whole numbers drawn, never from a text."""
    rng = random.Random(SEED)
    seen: Counter[tuple[str, str]] = Counter()
    for _ in range(80):
        net, basic = rng.randrange(1, 900_000), rng.choice((0, 1, 250_000))
        gap, count = rng.choice((0, 100, 101, 5_000)), rng.choice((0, 1, 2))
        cut, code = rng.choice((0, 1)), rng.choice(("", "INVENTED"))
        files = (_wage_file(record_count=str(count), total_salaries=_cents(net + gap)),)
        record = _wage_rows() | {
            "net_salary": _cents(net),
            "basic_salary": _cents(basic),
            "deductions": _cents(cut),
            "deduction_reason_code": code,
        }
        whole, rows = _whole(files, (record,)), _rows(files, (record,))
        assert whole.entries() == rows.entries()
        found = {(entry.rule_id, entry.reason) for entry in whole.entries()}
        wanted = {
            ("DAT-41", "RECORD_COUNT"): count != 1,
            ("DAT-47", "WAGE_TOTAL"): gap > 100,
            ("DAT-43", "BASIC_NOT_POSITIVE"): basic == 0,
            ("DAT-43", "DEDUCTION_REASON"): bool(cut) and not code,
        }
        assert {name for name in wanted if name in found} == {
            name for name, due in wanted.items() if due
        }
        seen.update(name for name, due in wanted.items() if due)
    assert len(seen) == 4


@pytest.mark.parametrize("text", tuple(AMOUNT_KINDS.values()))
@pytest.mark.parametrize("place", (0, 1, 2))
def test_t5_a_part_of_a_sum_is_not_held_against_the_total(
    text: str, place: int
) -> None:
    """One cell that cannot be added: no word on the total, and the count stays."""
    files = (_wage_file(record_count="2", total_salaries="5.00"),)
    nets = ["1000.00", "2000.00"]
    nets.insert(place, text)
    records = tuple(
        _wage_rows() | {"net_salary": net, "record_sequence": str(at)}
        for at, net in enumerate(nets, 1)
    )
    whole, rows = _whole(files, records), _rows(files, records)
    assert whole.entries() == rows.entries()
    found = {(entry.rule_id, entry.reason) for entry in whole.entries()}
    assert ("DAT-47", "WAGE_TOTAL") not in found
    assert ("DAT-41", "RECORD_COUNT") in found


@pytest.mark.parametrize("total,told", [("3000.00", False), ("5.00", True)])
@pytest.mark.parametrize("place", (0, 1, 2))
def test_t5_an_empty_cell_adds_nothing_and_the_total_is_still_judged(
    total: str, told: bool, place: int
) -> None:
    files = (_wage_file(record_count="3", total_salaries=total),)
    nets = ["1000.00", "2000.00"]
    nets.insert(place, "")
    records = tuple(
        _wage_rows() | {"net_salary": net, "record_sequence": str(at)}
        for at, net in enumerate(nets, 1)
    )
    whole, rows = _whole(files, records), _rows(files, records)
    assert whole.entries() == rows.entries()
    found = {(entry.rule_id, entry.reason) for entry in whole.entries()}
    assert (("DAT-47", "WAGE_TOTAL") in found) is told


def test_t5_a_sum_beyond_every_number_is_not_held_against_the_total() -> None:
    files = (_wage_file(record_count="3", total_salaries="5.00"),)
    records = tuple(
        _wage_rows() | {"net_salary": net, "record_sequence": str(at)}
        for at, net in enumerate(("9e999999", "9e999999", "1.00"), 1)
    )
    whole, rows = _whole(files, records), _rows(files, records)
    assert whole.entries() == rows.entries()
    assert ("DAT-47", "WAGE_TOTAL") not in {
        (entry.rule_id, entry.reason) for entry in whole.entries()
    }


def test_t5_a_number_with_an_exponent_is_added_as_its_value() -> None:
    record = _wage_rows() | {"net_salary": "2E+3", "basic_salary": "2E+3"}
    for total, told in (("2000.00", False), ("0.00", True)):
        files = (_wage_file(record_count="1", total_salaries=total),)
        whole, rows = _whole(files, (record,)), _rows(files, (record,))
        assert whole.entries() == rows.entries()
        found = {(entry.rule_id, entry.reason) for entry in whole.entries()}
        assert (("DAT-47", "WAGE_TOTAL") in found) is told


def test_t5_drawn_ill_formed_never_raises() -> None:
    rng = random.Random(SEED)
    ill = ("invented-amount", "NaN", "1e999999999", "\u00b2", "\u0662", "9" * 5000)
    for _ in range(24):
        files = (
            _wage_file(
                record_count=rng.choice(ill),
                total_salaries=rng.choice(ill),
            ),
        )
        records = (
            {
                **_wage_rows(),
                "net_salary": rng.choice(ill),
                "basic_salary": rng.choice(ill),
                "deductions": rng.choice(ill),
                "working_days": rng.choice(ill),
                "record_sequence": rng.choice(ill),
            },
        )
        whole = _whole(files, records)
        rows = _rows(files, records)
        assert whole.entries() == rows.entries()


def test_t2_schema_integer_too_long_is_a_defect() -> None:
    schema = load_schema("wages.v1", "salary_file")["properties"]["record_count"]
    defect = value_defect(schema, "9" * 5000)
    assert defect in {"maximum", "type", "precision"}
    limit = sys.get_int_max_str_digits()
    assert limit == 0 or 5000 > limit
