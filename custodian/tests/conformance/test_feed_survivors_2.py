"""Row predicate, boundary and quarantine checks for S4-T01 survivors.

Direct predicate tests inspect row marks: reports intentionally omit row keys.
Partial records exercise helpers independently because _header_ok refuses a
missing CSV column before _semantics sees it in check_feed.
"""

from pathlib import Path

import pytest
from builders import CELL, GROUPS, LEGAL, MAIN_NUMBER, employment_row, person
from feed_builders import (
    catalogue,
    legal_entity,
    presence_row,
    residence_feed,
    residence_row,
)

from eii_custodian.conformance import feed
from eii_custodian.conformance.models import FeedDependencies, NationalityList
from eii_custodian.conformance.report import Entry
from eii_custodian.conformance.schema_check import load_schema
from eii_custodian.conformance.tally import Tally


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, True),
        (False, True),
        ("", True),
        ("XXXX", False),
        ("synthetic", False),
        (" SYNTHETIC ", True),
        ("invented", False),
    ],
)
def test_adapter_refusal_is_exact(value: object, expected: bool) -> None:
    assert feed._adapter_rejected(value) is expected


@pytest.mark.parametrize(
    ("date", "expected"),
    [
        ("2024-02-29", (2024, 2, 29)),
        ("2026-02-01", (2026, 2, 1)),
        ("2026-02-28", (2026, 2, 28)),
        ("2026-02-29", None),
        ("2026-00-01", None),
        ("2026-13-01", None),
        ("2026-01-00", None),
        ("2026-01-32", None),
    ],
)
def test_calendar_edges(date: str, expected: tuple[int, int, int] | None) -> None:
    assert feed._calendar_date(date) == expected


@pytest.mark.parametrize(
    ("contract", "tables", "period", "entries", "marks"),
    [
        (
            "residence.v1",
            {"residence": (residence_row(),)},
            "2026-02/2026-01",
            [Entry("DAT-05", "PERIOD_REVERSED", 1, "refuse")],
            set(),
        ),
        (
            "residence.v1",
            {"residence": (residence_row("2026-02-10"), residence_row("2026-02-11"))},
            "2026-01",
            [
                Entry("DAT-05", "PERIOD_OUTSIDE", 2, "refuse"),
                Entry("DAT-05", "AS_OF_NOT_MONTH_END", 2, "refuse"),
                Entry("DAT-05", "PERIOD_MONTH_MISSING", 1, "refuse"),
            ],
            {("residence", 0), ("residence", 1)},
        ),
        (
            "business_register.v1",
            {"legal_entity": (legal_entity("2024-02-29"),)},
            "2024-02",
            [],
            set(),
        ),
        (
            "residence.v1",
            {"residence": ({}, residence_row("2026-01-31"))},
            "2026-01",
            [],
            set(),
        ),
        (
            "residence.v1",
            {"residence": (residence_row("XXXX"), residence_row("2026-01-31"))},
            "2026-01",
            [],
            set(),
        ),
        (
            "business_register.v1",
            {"legal_entity": (legal_entity(),), "establishment": ()},
            "2026-01",
            [Entry("DAT-05", "PERIOD_MONTH_MISSING", 1, "refuse")],
            set(),
        ),
        (
            "wages.v1",
            {"salary_file": ({"salary_month": "2026-02"},)},
            "2026-01",
            [],
            set(),
        ),
    ],
)
def test_period_defects_and_row_marks(
    contract: str,
    tables: dict[str, tuple[dict[str, str], ...]],
    period: str,
    entries: list[Entry],
    marks: set[tuple[str, int]],
) -> None:
    tally = Tally()
    feed._periods(tally, contract, tables, period)
    assert tally.entries() == entries
    assert tally.quarantine == marks


def test_period_month_end_defect_alone_marks_the_row() -> None:
    # Keep the date inside the period so PERIOD_OUTSIDE cannot mark the row.
    tally = Tally()
    feed._periods(
        tally,
        "residence.v1",
        {"residence": (residence_row("2026-01-10"),)},
        "2026-01",
    )
    assert tally.entries() == [Entry("DAT-05", "AS_OF_NOT_MONTH_END", 1, "refuse")]
    assert tally.quarantine == {("residence", 0)}


@pytest.mark.parametrize("start", ["", "invented"])
def test_period_loop_keeps_checking_after_an_absent_or_bad_field(start: str) -> None:
    # _semantics supplies contract-matched tables; call the helper directly to
    # reach its multi-field loop under a monthly contract.
    tally = Tally()
    feed._periods(
        tally,
        "residence.v1",
        {
            "presence_hourly": (
                {"observation_start": start, "observation_end": "2026-02-28"},
            )
        },
        "2026-01",
    )
    assert tally.entries() == [
        Entry("DAT-05", "PERIOD_OUTSIDE", 1, "refuse"),
        Entry("DAT-05", "PERIOD_MONTH_MISSING", 1, "refuse"),
    ]
    assert tally.quarantine == {("presence_hourly", 0)}


def test_non_snapshot_contract_does_not_require_month_end() -> None:
    # Public schemas never pair an employment contract with an as_of_date table.
    tally = Tally()
    feed._periods(
        tally,
        "employment.v1",
        {"legal_entity": (legal_entity("2026-01-10"),)},
        "2026-01",
    )
    assert tally.entries() == []
    assert tally.quarantine == set()


@pytest.mark.parametrize(
    ("name", "rows", "expected"),
    [
        (
            "legal_entity",
            (legal_entity(), legal_entity(), legal_entity()),
            [Entry("DAT-20", "DUPLICATE_GRAIN", 2, "refuse")],
        ),
        (
            "presence_hourly",
            (presence_row(), presence_row(), presence_row()),
            [Entry("DAT-61", "DUPLICATE_GRAIN", 2, "refuse")],
        ),
        (
            "legal_entity",
            ({"legal_entity_id": LEGAL}, {"legal_entity_id": LEGAL, "as_of_date": ""}),
            [Entry("DAT-20", "DUPLICATE_GRAIN", 1, "refuse")],
        ),
    ],
)
def test_grain_defect_and_marks(
    name: str, rows: tuple[dict[str, str], ...], expected: list[Entry]
) -> None:
    tally = Tally()
    feed._grain(tally, name, rows)
    assert tally.entries() == expected
    assert tally.quarantine == (
        {(name, 1), (name, 2)} if len(rows) == 3 else {(name, 1)}
    )


@pytest.mark.parametrize(
    ("defect", "reason"),
    [
        ("minimum:working_days", "WORKING_DAYS_RANGE"),
        ("maximum:working_days", "WORKING_DAYS_RANGE"),
        ("minimum:extra_hours", "EXTRA_HOURS_RANGE"),
        ("maximum:extra_hours", "EXTRA_HOURS_RANGE"),
        ("precision:extra_hours", "EXTRA_HOURS_RANGE"),
        ("minimum:net_salary", "VALUE_RANGE"),
        ("scale:net_salary", "DECIMAL_SCALE"),
        ("calendar:as_of_date", "IMPOSSIBLE_DATE"),
        ("type:person_id", "SCHEMA_REJECTED"),
        ("minimum:invented:extra_hours", "VALUE_RANGE"),
    ],
)
def test_schema_reason_mapping(defect: str, reason: str) -> None:
    # row_errors on pinned property names cannot produce a second colon.
    assert feed._schema_reason(defect) == reason


@pytest.mark.parametrize("value", ["0", "0.00", "-0.00"])
def test_numeric_omission_marks_the_row(value: str) -> None:
    tally = Tally()
    feed._omission(
        tally,
        load_schema("wages.v1", "salary_record"),
        "salary_record",
        3,
        {"housing_allowance": value},
    )
    assert tally.entries() == [Entry("DAT-07", "OMISSION_AS_ZERO", 1, "refuse")]
    assert tally.quarantine == {("salary_record", 3)}


def test_text_omission_marks_the_row() -> None:
    tally = Tally()
    feed._omission(
        tally,
        load_schema("employment.v1", "employment_spell"),
        "employment_spell",
        2,
        {"occupation_text": "0"},
    )
    assert tally.entries() == [Entry("DAT-07", "OMISSION_AS_ZERO", 1, "refuse")]
    assert tally.quarantine == {("employment_spell", 2)}


@pytest.mark.parametrize(
    ("row", "main", "centre", "expected", "marks"),
    [
        (
            {"person_id": "N/A"},
            frozenset(),
            frozenset(),
            [Entry("DAT-02", "PLACEHOLDER", 1, "refuse")],
            {("residence", 4)},
        ),
        (
            {"person_id": "invented"},
            frozenset(),
            frozenset(),
            [Entry("DAT-12", "IDENTIFIER_KIND", 1, "refuse")],
            {("residence", 4)},
        ),
        (
            {"registration_number": MAIN_NUMBER},
            None,
            frozenset(),
            [Entry("DAT-12", "MISSING_REGISTER_FILE", 1, "refuse")],
            set(),
        ),
        (
            {"registration_number": MAIN_NUMBER},
            frozenset(),
            None,
            [Entry("DAT-12", "MISSING_REGISTER_FILE", 1, "refuse")],
            set(),
        ),
        (
            {"registration_number": "N/A"},
            frozenset(),
            frozenset(),
            [Entry("DAT-02", "PLACEHOLDER", 1, "refuse")],
            {("residence", 4)},
        ),
        (
            {"registration_number": MAIN_NUMBER},
            frozenset(),
            frozenset(),
            [Entry("DAT-12", "REGISTRATION_ABSENT", 1, "refuse")],
            {("residence", 4)},
        ),
    ],
)
def test_identifier_defect_and_marks(
    row: dict[str, str],
    main: frozenset[str] | None,
    centre: frozenset[str] | None,
    expected: list[Entry],
    marks: set[tuple[str, int]],
) -> None:
    tally = Tally()
    feed._identifiers(tally, "residence", 4, row, main, centre)
    assert tally.entries() == expected
    assert tally.quarantine == marks


def test_registration_normalisation_writes_back_to_the_same_key() -> None:
    row = {"registration_number": " main - reg - token "}
    tally = Tally()
    feed._identifiers(
        tally, "establishment", 2, row, frozenset({MAIN_NUMBER}), frozenset()
    )
    assert row == {"registration_number": "MAIN-REG-TOKEN"}
    assert tally.entries() == []
    assert tally.quarantine == set()


@pytest.mark.parametrize(
    ("contract", "table", "header", "expected"),
    [
        (
            "residence.v1",
            "residence",
            ("age",),
            [Entry("DAT-141", "SEX_OR_GENDER_COLUMN", 1, "refuse")],
        ),
        (
            "residence.v1",
            "residence",
            ("citizenship",),
            [Entry("DAT-141", "NATIONALITY_COLUMN", 1, "refuse")],
        ),
        (
            "wages.v1",
            "salary_record",
            ("worker_bank",),
            [Entry("DAT-40", "WAGE_DENY_COLUMN", 1, "refuse")],
        ),
        (
            "residence.v1",
            "residence",
            ("street",),
            [Entry("DAT-50", "ADDRESS_COLUMN", 1, "refuse")],
        ),
        (
            "mobility.v1",
            "presence_hourly",
            ("person_id",),
            [Entry("DAT-61", "MOVEMENT_IDENTIFIER", 1, "refuse")],
        ),
        (
            "employment.v1",
            "employment_spell",
            ("worksite_cell",),
            [Entry("DAT-33", "WORKSITE_COLUMN", 1, "refuse")],
        ),
        (
            "mobility.v1",
            "presence_hourly",
            ("invented_share",),
            [Entry("DAT-169", "STORED_SHARE", 1, "refuse")],
        ),
        (
            "employment.v1",
            "employment_spell",
            ("worksite_basis", "nationality_group"),
            [],
        ),
        ("residence.v1", "residence", ("person_id",), []),
    ],
)
def test_column_refusals_are_exact(
    contract: str, table: str, header: tuple[str, ...], expected: list[Entry]
) -> None:
    tally = Tally()
    feed._columns(contract, table, header, "synthetic", tally)
    assert tally.entries() == expected
    assert tally.quarantine == set()


@pytest.mark.parametrize("missing", [False, True])
def test_semantics_preserves_schema_and_period_row_marks(missing: bool) -> None:
    row = residence_row(as_of_date="")
    if missing:
        del row["as_of_date"]
    tally = Tally()
    feed._semantics(
        "residence.v1",
        "synthetic",
        {"residence": (row,)},
        {},
        FeedDependencies(),
        NationalityList(values=GROUPS),
        {CELL: ("9", "true")},
        frozenset(),
        frozenset(),
        (),
        "2026-01",
        tally,
    )
    assert tally.entries() == [
        Entry("DAT-08", "SCHEMA_REJECTED", 1 if missing else 2, "refuse"),
        Entry("DAT-05", "NO_REFERENCE_PERIOD", 1, "refuse"),
        Entry("DAT-05", "PERIOD_MONTH_MISSING", 1, "refuse"),
    ]
    assert tally.quarantine == {("residence", 0)}


def test_semantics_checks_its_header_even_when_tables_are_empty() -> None:
    # Public _tables checks this header and refuses it before _semantics.
    tally = Tally()
    feed._semantics(
        "residence.v1",
        "synthetic",
        {"residence": ()},
        {"residence": ("street",)},
        FeedDependencies(),
        NationalityList(values=GROUPS),
        None,
        frozenset(),
        frozenset(),
        (),
        "2026-01",
        tally,
    )
    assert tally.entries() == [
        Entry("DAT-50", "ADDRESS_COLUMN", 1, "refuse"),
        Entry("DAT-05", "PERIOD_MONTH_MISSING", 1, "refuse"),
    ]


def test_semantics_passes_omission_table_and_index() -> None:
    # The free-text occupation value is schema-valid; omission is its sole
    # row-level defect. Missing auxiliary files add no row marks.
    row = employment_row(occupation_text="0")
    tally = Tally()
    feed._semantics(
        "employment.v1",
        "synthetic",
        {"employment_spell": (row,)},
        {},
        FeedDependencies(),
        NationalityList(values=GROUPS),
        None,
        frozenset(),
        frozenset(),
        (),
        "2026-01",
        tally,
    )
    assert tally.entries() == [
        Entry("DAT-07", "OMISSION_AS_ZERO", 1, "refuse"),
        Entry("DAT-30", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
    ]
    assert tally.quarantine == {("employment_spell", 0)}


@pytest.mark.parametrize("count", [100, 99])
def test_public_quarantine_boundary_with_exact_defects(
    tmp_path: Path, count: int
) -> None:
    rows = [residence_row(person_id=person(index)) for index in range(count)]
    rows[-1]["person_id"] = "N/A"
    bundle = residence_feed(tmp_path / "feed", rows)
    cells = catalogue(tmp_path / "cells")
    report = feed.check_feed(
        bundle,
        "residence.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        cells,
        nationality_groups=GROUPS,
    )
    expected = [Entry("DAT-02", "PLACEHOLDER", 1, "refuse")]
    if count == 99:
        expected.append(Entry("DAT-10", "QUARANTINE_THRESHOLD", 1, "refuse"))
    assert report.entries == tuple(expected)
    assert report.verdict == "refuse"
    assert report.evidence_class == "feed"


def test_row_marks_for_omission_alone_cross_the_threshold() -> None:
    # Schema errors would already mark the same row; use an unconstrained
    # nullable text field so this test isolates omission-to-quarantine wiring.
    tally = Tally()
    feed._omission(
        tally,
        {"properties": {"invented": {"type": ["string", "null"]}}},
        "residence",
        0,
        {"invented": "0"},
    )
    feed._quarantine({"residence": (residence_row(),)}, tally)
    assert tally.entries() == [
        Entry("DAT-07", "OMISSION_AS_ZERO", 1, "refuse"),
        Entry("DAT-10", "QUARANTINE_THRESHOLD", 1, "refuse"),
    ]
