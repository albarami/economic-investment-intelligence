"""Invented records for the explicit-null zone partition and its named counts."""

from __future__ import annotations

import pytest

from eii_custodian.publicdata.accidents import AccidentRefusal

COLUMNS = frozenset({"accident_year", "zone", "total"})


def _records() -> list[dict[str, object]]:
    return [
        {"accident_year": "2031", "zone": 51, "total": 2},
        {"accident_year": "2031", "zone": None, "total": 7},
        {"accident_year": "2032", "zone": 52, "total": 4},
        {"accident_year": "2032", "zone": None, "total": 8},
    ]


def test_split_zone_missing_preserves_zoned_records_and_counts_nulls() -> None:
    from eii_custodian.publicdata.accidents import split_zone_missing

    records = _records()
    passed, counts = split_zone_missing(records, COLUMNS)
    assert passed == [records[0], records[2]]
    assert counts == {"2031": 1, "2032": 1}


def test_zone_missing_report_reconciles_each_selected_year() -> None:
    from eii_custodian.publicdata.accidents import (
        split_zone_missing,
        zone_missing_report,
    )

    records = _records()
    passed, counts = split_zone_missing(records, COLUMNS)
    assert zone_missing_report(records, passed, counts, ["2030", "2031", "2032"]) == {
        "2030": {"read": 0, "passed": 0, "null": 0},
        "2031": {"read": 2, "passed": 1, "null": 1},
        "2032": {"read": 2, "passed": 1, "null": 1},
    }


def test_split_zone_missing_still_refuses_a_non_record() -> None:
    from eii_custodian.publicdata.accidents import split_zone_missing

    with pytest.raises(AccidentRefusal, match=r"^accident_record_invalid$"):
        split_zone_missing([*_records(), "INVENTED-not-a-record"], COLUMNS)


def test_zone_missing_report_refuses_a_changed_year_count() -> None:
    from eii_custodian.publicdata.accidents import (
        split_zone_missing,
        zone_missing_report,
    )

    records = _records()
    passed, counts = split_zone_missing(records, COLUMNS)
    counts["2031"] = 0
    with pytest.raises(AccidentRefusal, match=r"^accident_zone_reconciliation$"):
        zone_missing_report(records, passed, counts, ["2031", "2032"])


def test_zone_missing_report_refuses_a_year_outside_read_and_selection() -> None:
    from eii_custodian.publicdata.accidents import (
        split_zone_missing,
        zone_missing_report,
    )

    records = _records()
    passed, counts = split_zone_missing(records, COLUMNS)
    counts["2030"] = 1
    with pytest.raises(AccidentRefusal, match=r"^accident_zone_reconciliation$"):
        zone_missing_report(records, passed, counts, ["2031", "2032"])
