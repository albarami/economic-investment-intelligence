"""One non-empty register key belongs to one establishment within each month."""

from eii_custodian.conformance.models import FeedDependencies, NationalityList
from eii_custodian.conformance.report import Report, scrub
from eii_custodian.conformance.rules_register import check_register
from eii_custodian.conformance.tally import Tally

ROW_ONE = "ROW-aaaaaaaaaaaaaaaaaaaa"
ROW_TWO = "ROW-bbbbbbbbbbbbbbbbbbbb"
MONTH_ONE = "2025-12-01"
MONTH_TWO = "2026-01-01"


def _establishment(
    establishment: str,
    registration: str,
    month: str,
    name: str,
) -> dict[str, str]:
    return {
        "as_of_date": month,
        "establishment_id": establishment,
        "legal_entity_id": establishment.replace("SYN-E-", "SYN-L-"),
        "registration_number": registration,
        "trade_name": name,
        "registered_cell": "",
        "address_status": "unresolved",
        "licence_status": "inactive",
        "establishment_nationality": "",
    }


def _check(establishments: tuple[dict[str, str], ...]) -> tuple[Tally, Report]:
    entities = tuple(
        {
            "as_of_date": row["as_of_date"],
            "legal_entity_id": row["legal_entity_id"],
            "group_id": "",
        }
        for row in establishments
    )
    activities = tuple(
        {
            "as_of_date": row["as_of_date"],
            "establishment_id": row["establishment_id"],
            "activity_code": "",
            "activity_text": "invented activity",
            "is_primary": "true",
        }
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
        _establishment("SYN-E-7MQE8B", ROW_ONE, MONTH_ONE, "Invented Alpha"),
        _establishment("SYN-E-8MQE9C", ROW_ONE, MONTH_ONE, "Invented Beta"),
    )
    tally, report = _check(establishments)
    assert [(entry.rule_id, entry.reason, entry.count) for entry in report.entries] == [
        ("DAT-12", "REGISTRATION_REPEATED", 2)
    ]
    assert tally.quarantine == {("establishment", 0), ("establishment", 1)}
    assert report.verdict == "refuse"


def test_distinct_registrations_in_one_month_pass() -> None:
    establishments = (
        _establishment("SYN-E-7MQE8B", ROW_ONE, MONTH_ONE, "Invented Alpha"),
        _establishment("SYN-E-8MQE9C", ROW_TWO, MONTH_ONE, "Invented Beta"),
    )
    tally, report = _check(establishments)
    assert report.entries == ()
    assert tally.quarantine == set()
    assert report.verdict == "pass"


def test_one_registration_in_two_months_passes() -> None:
    establishments = (
        _establishment("SYN-E-7MQE8B", ROW_ONE, MONTH_ONE, "Invented Alpha"),
        _establishment("SYN-E-7MQE8B", ROW_ONE, MONTH_TWO, "Invented Alpha"),
    )
    tally, report = _check(establishments)
    assert report.entries == ()
    assert tally.quarantine == set()
    assert report.verdict == "pass"


def test_repeated_row_and_empty_numbers_stay_with_existing_checks() -> None:
    repeated = _establishment("SYN-E-7MQE8B", ROW_ONE, MONTH_ONE, "Invented Alpha")
    empty_one = _establishment("SYN-E-7MQE8B", "", MONTH_ONE, "Invented Alpha")
    empty_two = _establishment("SYN-E-8MQE9C", "", MONTH_ONE, "Invented Beta")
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
        _establishment("SYN-E-7MQE8B", ROW_ONE, MONTH_ONE, "Invented Alpha"),
        _establishment("SYN-E-8MQE9C", ROW_ONE, MONTH_ONE, "Invented Beta"),
        _establishment("SYN-E-7MQE9D", ROW_TWO, MONTH_ONE, "Invented Gamma"),
        _establishment("SYN-E-8MQEAF", ROW_TWO, MONTH_ONE, "Invented Delta"),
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
