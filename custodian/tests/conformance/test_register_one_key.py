"""One non-empty register key belongs to one establishment within each month."""

from pathlib import Path

from feed_builders import activity, establishment, legal_entity, register_feed

from eii_custodian.conformance import check_feed
from eii_custodian.conformance.models import (
    CardNumbers,
    FeedDependencies,
    NationalityList,
)
from eii_custodian.conformance.report import Report, scrub
from eii_custodian.conformance.rules_register import check_register
from eii_custodian.conformance.tally import Tally

ROW_ONE = "ROW-aaaaaaaaaaaaaaaaaaaa"
ROW_TWO = "ROW-bbbbbbbbbbbbbbbbbbbb"
MONTH_ONE = "2025-12-31"
MONTH_TWO = "2026-01-31"


def _check(establishments: tuple[dict[str, str], ...]) -> tuple[Tally, Report]:
    entities = tuple(
        legal_entity(
            row["as_of_date"], legal_entity_id=row["legal_entity_id"], group_id=""
        )
        for row in establishments
    )
    activities = tuple(
        activity(
            row["as_of_date"],
            establishment_id=row["establishment_id"],
            activity_code="",
            activity_text="invented activity",
        )
        for row in establishments
    )
    tally = Tally()
    check_register(
        tally,
        {
            "legal_entity": entities,
            "establishment": establishments,
            "establishment_activity": activities,
        },
        FeedDependencies(),
        NationalityList(),
        None,
    )
    forbidden = tuple(
        row[field]
        for row in establishments
        for field in (
            "registration_number",
            "establishment_id",
            "legal_entity_id",
            "trade_name",
        )
    )
    return tally, scrub(tally.entries(), "invented register", forbidden)


def test_repeated_registration_marks_both_rows_and_refuses() -> None:
    establishments = (
        establishment(
            MONTH_ONE,
            establishment_id="SYN-E-7MQE8B",
            legal_entity_id="SYN-E-7MQE8B".replace("SYN-E-", "SYN-L-"),
            registration_number=ROW_ONE,
            trade_name="Invented Alpha",
            registered_cell="",
            address_status="unresolved",
            licence_status="cancelled",
            establishment_nationality="",
        ),
        establishment(
            MONTH_ONE,
            establishment_id="SYN-E-8MQE9C",
            legal_entity_id="SYN-E-8MQE9C".replace("SYN-E-", "SYN-L-"),
            registration_number=ROW_ONE,
            trade_name="Invented Beta",
            registered_cell="",
            address_status="unresolved",
            licence_status="cancelled",
            establishment_nationality="",
        ),
    )
    tally, report = _check(establishments)
    assert [(entry.rule_id, entry.reason, entry.count) for entry in report.entries] == [
        ("DAT-12", "REGISTRATION_REPEATED", 2)
    ]
    assert tally.quarantine == {("establishment", 0), ("establishment", 1)}
    assert report.verdict == "refuse"


def test_distinct_registrations_in_one_month_pass() -> None:
    establishments = (
        establishment(
            MONTH_ONE,
            establishment_id="SYN-E-7MQE8B",
            legal_entity_id="SYN-E-7MQE8B".replace("SYN-E-", "SYN-L-"),
            registration_number=ROW_ONE,
            trade_name="Invented Alpha",
            registered_cell="",
            address_status="unresolved",
            licence_status="cancelled",
            establishment_nationality="",
        ),
        establishment(
            MONTH_ONE,
            establishment_id="SYN-E-8MQE9C",
            legal_entity_id="SYN-E-8MQE9C".replace("SYN-E-", "SYN-L-"),
            registration_number=ROW_TWO,
            trade_name="Invented Beta",
            registered_cell="",
            address_status="unresolved",
            licence_status="cancelled",
            establishment_nationality="",
        ),
    )
    tally, report = _check(establishments)
    assert report.entries == ()
    assert tally.quarantine == set()
    assert report.verdict == "pass"


def test_one_registration_in_two_months_passes() -> None:
    establishments = (
        establishment(
            MONTH_ONE,
            establishment_id="SYN-E-7MQE8B",
            legal_entity_id="SYN-E-7MQE8B".replace("SYN-E-", "SYN-L-"),
            registration_number=ROW_ONE,
            trade_name="Invented Alpha",
            registered_cell="",
            address_status="unresolved",
            licence_status="cancelled",
            establishment_nationality="",
        ),
        establishment(
            MONTH_TWO,
            establishment_id="SYN-E-7MQE8B",
            legal_entity_id="SYN-E-7MQE8B".replace("SYN-E-", "SYN-L-"),
            registration_number=ROW_ONE,
            trade_name="Invented Alpha",
            registered_cell="",
            address_status="unresolved",
            licence_status="cancelled",
            establishment_nationality="",
        ),
    )
    tally, report = _check(establishments)
    assert report.entries == ()
    assert tally.quarantine == set()
    assert report.verdict == "pass"


def test_repeated_row_and_empty_numbers_stay_with_existing_checks() -> None:
    repeated = establishment(
        MONTH_ONE,
        establishment_id="SYN-E-7MQE8B",
        legal_entity_id="SYN-E-7MQE8B".replace("SYN-E-", "SYN-L-"),
        registration_number=ROW_ONE,
        trade_name="Invented Alpha",
        registered_cell="",
        address_status="unresolved",
        licence_status="cancelled",
        establishment_nationality="",
    )
    empty_one = establishment(
        MONTH_ONE,
        establishment_id="SYN-E-7MQE8B",
        legal_entity_id="SYN-E-7MQE8B".replace("SYN-E-", "SYN-L-"),
        registration_number="",
        trade_name="Invented Alpha",
        registered_cell="",
        address_status="unresolved",
        licence_status="cancelled",
        establishment_nationality="",
    )
    empty_two = establishment(
        MONTH_ONE,
        establishment_id="SYN-E-8MQE9C",
        legal_entity_id="SYN-E-8MQE9C".replace("SYN-E-", "SYN-L-"),
        registration_number="",
        trade_name="Invented Beta",
        registered_cell="",
        address_status="unresolved",
        licence_status="cancelled",
        establishment_nationality="",
    )
    tally, report = _check((repeated, repeated))
    assert [(entry.rule_id, entry.reason) for entry in report.entries] == [
        ("DAT-23", "PRIMARY_ACTIVITY")
    ]
    assert tally.quarantine == set()

    tally, report = _check((empty_one, empty_two))
    assert report.entries == ()
    assert tally.quarantine == set()
    assert report.verdict == "pass"


def test_report_and_code_hold_neither_registration_identifier_nor_name() -> None:
    establishments = (
        establishment(
            MONTH_ONE,
            establishment_id="SYN-E-7MQE8B",
            legal_entity_id="SYN-E-7MQE8B".replace("SYN-E-", "SYN-L-"),
            registration_number=ROW_ONE,
            trade_name="Invented Alpha",
            registered_cell="",
            address_status="unresolved",
            licence_status="cancelled",
            establishment_nationality="",
        ),
        establishment(
            MONTH_ONE,
            establishment_id="SYN-E-8MQE9C",
            legal_entity_id="SYN-E-8MQE9C".replace("SYN-E-", "SYN-L-"),
            registration_number=ROW_ONE,
            trade_name="Invented Beta",
            registered_cell="",
            address_status="unresolved",
            licence_status="cancelled",
            establishment_nationality="",
        ),
        establishment(
            MONTH_ONE,
            establishment_id="SYN-E-7MQE9D",
            legal_entity_id="SYN-E-7MQE9D".replace("SYN-E-", "SYN-L-"),
            registration_number=ROW_TWO,
            trade_name="Invented Gamma",
            registered_cell="",
            address_status="unresolved",
            licence_status="cancelled",
            establishment_nationality="",
        ),
        establishment(
            MONTH_ONE,
            establishment_id="SYN-E-8MQEAF",
            legal_entity_id="SYN-E-8MQEAF".replace("SYN-E-", "SYN-L-"),
            registration_number=ROW_TWO,
            trade_name="Invented Delta",
            registered_cell="",
            address_status="unresolved",
            licence_status="cancelled",
            establishment_nationality="",
        ),
    )
    _tally, report = _check(establishments)
    assert [(entry.rule_id, entry.reason, entry.count) for entry in report.entries] == [
        ("DAT-12", "REGISTRATION_REPEATED", 4)
    ]
    text = report.text()
    for row in establishments:
        assert row["registration_number"] not in text
        assert row["establishment_id"] not in text
        assert row["legal_entity_id"] not in text
        assert row["trade_name"] not in text


def test_different_establishments_share_registration_only_in_different_months() -> None:
    rows = (
        establishment(
            MONTH_ONE,
            establishment_id="SYN-E-7MQE8B",
            legal_entity_id="SYN-L-7MQE8B",
            registration_number=ROW_ONE,
            registered_cell="",
            address_status="unresolved",
            licence_status="cancelled",
        ),
        establishment(
            MONTH_TWO,
            establishment_id="SYN-E-8MQE9C",
            legal_entity_id="SYN-L-8MQE9C",
            registration_number=ROW_ONE,
            registered_cell="",
            address_status="unresolved",
            licence_status="cancelled",
        ),
    )
    tally, report = _check(rows)
    assert report.entries == ()
    assert tally.quarantine == set()
    assert report.verdict == "pass"


def test_full_feed_repeated_registration_refuses_at_month_end(tmp_path: Path) -> None:
    rows = [
        establishment(
            MONTH_ONE,
            establishment_id=site,
            legal_entity_id=site.replace("SYN-E-", "SYN-L-"),
            registration_number=ROW_ONE,
            registered_cell="",
            address_status="unresolved",
            licence_status="cancelled",
        )
        for site in ("SYN-E-7MQE8B", "SYN-E-8MQE9C")
    ]
    bundle = register_feed(
        tmp_path / "bundle",
        legal_rows=[
            legal_entity(MONTH_ONE, legal_entity_id=row["legal_entity_id"])
            for row in rows
        ],
        establishment_rows=rows,
        activity_rows=[
            activity(MONTH_ONE, establishment_id=row["establishment_id"])
            for row in rows
        ],
        reference_period="2025-12/2025-12",
    )
    report = check_feed(
        bundle,
        "business_register.v1",
        tmp_path / "SYN-unread-a",
        tmp_path / "SYN-unread-b",
        None,
        FeedDependencies(card_numbers=CardNumbers(frozenset({ROW_ONE}), frozenset())),
    )
    assert report.verdict == "refuse"
    assert [(entry.rule_id, entry.reason, entry.count) for entry in report.entries] == [
        ("DAT-12", "REGISTRATION_REPEATED", 2),
        ("DAT-10", "QUARANTINE_THRESHOLD", 1),
    ]
