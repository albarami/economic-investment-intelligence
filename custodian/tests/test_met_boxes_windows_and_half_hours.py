"""Direct window, trip-hour and silent-reader proofs, with invented inputs only."""

import logging
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import (
    CELL_A,
    FLOW_A,
    FLOW_B,
    ZONE_A,
    ZONE_B,
    two_zone_request,
)
from custodian.tests.test_calibration import REFERENCE, handed
from custodian.tests.test_calibration import table_folder as table_fixture
from custodian.tests.test_mobility_feeds import _presence

from eii_custodian.mobility import feed
from eii_custodian.mobility.finalize import _situations
from eii_custodian.mobility.inputs import admit_inputs
from eii_custodian.mobility.models import DIAL, SituationValue, TripStart
from eii_custodian.worldgen.calibration import table

# Reuse the neighbouring tests' invented calibration builder.
table_folder = table_fixture


def test_dial_rows_state_the_contract_windows() -> None:
    # Document 03, "Situation windows": inclusive hours, expanded by summer value.
    assert set(DIAL) == {
        ("weekday_lunch", "weekday", False, (12, 13)),
        ("weekday_lunch", "weekday", True, (12, 13)),
        ("weekday_evening", "weekday", False, (19, 20, 21)),
        ("weekday_evening", "weekday", True, (19, 20, 21)),
        ("friday_evening", "friday", False, (19, 20, 21)),
        ("friday_evening", "friday", True, (19, 20, 21)),
        ("ramadan_iftar", "ramadan_day", False, (17, 18, 19)),
    }
    assert len(DIAL) == 7


def test_summer_evening_means_just_its_three_hours() -> None:
    # SYN-70: hourly counts are people at a time. Mean, never a sum.
    # Every hour differs, including both neighbours. (30 + 60 + 150) / 3 = 80.
    counts = (
        "1",
        "2",
        "3",
        "4",
        "5",
        "6",
        "8",
        "9",
        "10",
        "11",
        "12",
        "13",
        "14",
        "15",
        "16",
        "17",
        "18",
        "19",
        "7",
        "30",
        "60",
        "150",
        "500",
        "900",
    )
    rows = tuple(
        replace(_presence(CELL_A, 30), summer=True, hour=hour, expanded=Decimal(count))
        for hour, count in enumerate(counts)
    )
    evening = tuple(row for row in _situations(rows) if row.name == "weekday_evening")
    assert evening == (
        SituationValue(
            "weekday_evening", CELL_A, "weekday", True, "resident", Decimal("80")
        ),
    )


@pytest.mark.parametrize(
    "hour,slots,counts,expected,visitors,visitors_expected",
    [
        (0, (0, 1), ("30", "50"), "80", ("3", "8"), "11"),
        (12, (24, 25), ("70", "110"), "180", ("5", "14"), "19"),
        (23, (46, 47), ("130", "170"), "300", ("9", "4"), "13"),
    ],
)
def test_flow_hour_sums_both_half_hours(
    tmp_path: Path,
    hour: int,
    slots: tuple[int, int],
    counts: tuple[str, str],
    expected: str,
    visitors: tuple[str, str],
    visitors_expected: str,
) -> None:
    # SYN-70: events starting in the hour, so 30+50=80, 70+110=180, 130+170=300.
    # The visitors are summed apart from the residents: 3+8=11, 5+14=19, 9+4=13.
    inputs = admit_inputs(two_zone_request(tmp_path))
    trips = [
        TripStart(
            FLOW_A,
            FLOW_B,
            "weekday",
            "regular",
            slot,
            Decimal(count),
            origin_zone=ZONE_A,
            destination_zone=ZONE_B,
            home_zone=ZONE_A,
            visitor=visitor,
        )
        for visitor, half_hours in ((False, counts), (True, visitors))
        for slot, count in zip(slots, half_hours, strict=True)
    ]
    rows, withheld, people = feed._flow_rows(
        inputs,
        trips,
        {ZONE_A: {"resident": Decimal("10"), "visitor": Decimal("10")}},
    )
    # Inspect the exact pre-panel count, so a random panel draw cannot hide a fault.
    assert people == {
        (FLOW_A, FLOW_B, "weekday", False, hour): {
            "resident": {ZONE_A: Decimal(expected)},
            "visitor": {ZONE_A: Decimal(visitors_expected)},
        },
    }
    assert withheld == 0
    assert [
        (row.origin_cell, row.destination_cell, row.day_type, row.summer, row.hour)
        for row in rows
    ] == [(FLOW_A, FLOW_B, "weekday", False, hour)]


@pytest.mark.parametrize("filename", ["companies.csv", "workforce.csv"])
@pytest.mark.parametrize(
    "bad_table",
    [
        pytest.param(b"SYN-unreadable-word\xff", id="invalid-utf8"),
        pytest.param(b'"SYN-unreadable-word', id="unclosed-quote"),
        pytest.param(b'"SYN-unreadable-word"tail\n', id="quote-tail"),
    ],
)
def test_unreadable_table_refuses_without_output_or_exception_chain(
    table_folder: Path,
    filename: str,
    bad_table: bytes,
    capfd: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Decision 0036 item 6 and table.load_table: a rule name only leaves the reader.
    companies, workforce, declared = handed(table_folder)
    if filename == "companies.csv":
        companies = bad_table
    else:
        workforce = bad_table
    with caplog.at_level(logging.DEBUG), pytest.raises(Exception) as caught:
        table.load_table(companies, workforce, declared, REFERENCE)
    assert type(caught.value) is table.CalibrationError
    assert caught.value.args == ("readable",)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    captured = capfd.readouterr()
    assert captured.out == ""
    assert captured.err == ""
    assert caplog.records == []
