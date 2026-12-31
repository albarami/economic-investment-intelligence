"""Invented presence for every dial situation, the summer switch and event days."""

import csv
from collections import defaultdict
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import (
    CELL_B,
    GROUPS,
    feed_support,
    two_zone_request,
)

from eii_custodian.mobility.cube import (
    CubeResult,
    _group_flows,
    _half_hours,
    build_presence,
)
from eii_custodian.mobility.feed import write_feed
from eii_custodian.mobility.inputs import admit_inputs
from eii_custodian.mobility.models import PresenceRequest

# Written by hand, not read from the generator's own tables.
TYPICAL_DAYS = ("weekday", "friday", "saturday")
EVENT_DAYS = ("national_day", "match_day", "ramadan_day")
REQUIRED_PAIRS = tuple(
    (day, summer) for day in TYPICAL_DAYS for summer in ("false", "true")
) + tuple((day, "false") for day in EVENT_DAYS)
SOURCES = {
    **{(day, "false"): (day, "regular") for day in TYPICAL_DAYS},
    **{(day, "true"): (day, "summer") for day in TYPICAL_DAYS},
    ("national_day", "false"): ("national_day", "regular"),
    ("match_day", "false"): ("match_day", "regular"),
    ("ramadan_day", "false"): ("weekday", "ramadan"),
}
SEGMENTS = {
    "resident_not_working": "resident",
    "student": "resident",
    "office_worker": "worker",
    "shift_worker": "worker",
    "outdoor_worker": "worker",
    "visitor": "visitor",
}
# People. A written count is drawn zone by zone in whole devices of ten people
# here, so with two home zones it may lie a little off the people themselves.
TOLERANCE = Decimal(30)
Hours = dict[tuple[int, str, int], Decimal]


def _request(directory: Path) -> PresenceRequest:
    """A world in which the days lie far apart.

    Nobody at leisure lives in the second zone, so an event there draws people
    from the first; a thousand office workers go there on office days only. They
    live with their families and come by car: an employers' bus waits for the end
    of the closed hours, which would hide the shorter working day of Ramadan.
    """
    base = two_zone_request(directory)
    first, second = base.stocks
    empty = replace(
        second,
        family_not_working=Decimal(0),
        family_student=Decimal(0),
        visitors=Decimal(0),
        jobs_office=second.jobs_office + 1000,
    )
    first = replace(first, jobs_office=first.jobs_office - 1000)
    return replace(
        base,
        stocks=(first, empty),
        events={
            "national_day": replace(
                base.events["national_day"], attendance=Decimal(2000)
            ),
            "match_day": replace(base.events["match_day"], attendance=Decimal(1500)),
        },
    )


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, CubeResult]:
    directory = tmp_path_factory.mktemp("days")
    request = _request(directory)
    result = build_presence(request)
    bundle = directory / "bundle"
    report = write_feed(
        result, bundle, request.metadata, *feed_support(directory), GROUPS
    )
    assert report.verdict == "pass"
    return bundle, result


def _written(bundle: Path) -> tuple[dict[str, str], ...]:
    with (bundle / "presence_hourly.csv").open(encoding="utf-8", newline="") as stream:
        return tuple(csv.DictReader(stream))


def test_written_presence_holds_every_hour_of_all_nine_pairs(built) -> None:
    """Each day and season has people of every segment in each of the 24 hours."""
    bundle, _ = built
    rows = _written(bundle)
    assert {(row["day_type"], row["summer"]) for row in rows} == set(REQUIRED_PAIRS)
    present = {
        (row["day_type"], row["summer"], row["segment"], int(row["hour"]))
        for row in rows
        if Decimal(row["expanded_presence"]) > 0
    }
    missing = {
        (day, summer, segment, hour)
        for day, summer in REQUIRED_PAIRS
        for segment in ("resident", "worker", "visitor")
        for hour in range(24)
    } - present
    assert missing == set()


def _true_hours(result: CubeResult) -> dict[tuple[str, str], Hours]:
    """The people of each hour before the panel draw: the mean of its two halves."""
    found: dict[tuple[str, str], Hours] = {}
    for pair, source in SOURCES.items():
        hours: Hours = defaultdict(Decimal)
        for row in result.half_hours:
            if (row.day_type, row.season) == source:
                segment = SEGMENTS[row.activity]
                hours[row.cell, segment, row.slot // 2] += row.people / 2
        found[pair] = dict(hours)
    return found


def test_each_day_and_season_shows_its_own_hours(built) -> None:
    """Written counts carry the draw of a panel, so two copies of one day differ.

    Hence each written hour is held against the people of its own day, within a
    tolerance, and every two days have an hour, written for both, in which their
    people lie further apart than twice that tolerance.
    """
    bundle, result = built
    true = _true_hours(result)
    written: dict[tuple[str, str], Hours] = defaultdict(dict)
    for row in _written(bundle):
        pair = row["day_type"], row["summer"]
        key = int(row["cell"]), row["segment"], int(row["hour"])
        written[pair][key] = Decimal(row["expanded_presence"])
        assert abs(written[pair][key] - true[pair][key]) < TOLERANCE, row
    alike = [
        (first, second)
        for index, first in enumerate(REQUIRED_PAIRS)
        for second in REQUIRED_PAIRS[index + 1 :]
        if not any(
            abs(true[first][key] - true[second][key]) > 2 * TOLERANCE
            for key in written[first].keys() & written[second].keys()
        )
    ]
    assert alike == []


@pytest.mark.parametrize("day", ["national_day", "match_day"])
def test_an_event_fills_its_cell_in_the_half_hours_of_its_own_day(
    tmp_path: Path, day: str
) -> None:
    """Set beside the same day with a tiny event, only the event's hours gain."""
    request = _request(tmp_path)
    numbers = request.events[day]
    small = replace(numbers, attendance=Decimal("0.001"))
    quiet = replace(request, events={**request.events, day: small})

    def at_event(result: CubeResult) -> dict[int, Decimal]:
        people = dict.fromkeys(range(48), Decimal(0))
        for row in result.half_hours:
            if (row.day_type, row.season, row.cell) == (day, "regular", CELL_B):
                people[row.slot] += row.people
        return people

    with_event = at_event(build_presence(request))
    without = at_event(build_presence(quiet))
    window = range(
        numbers.start_slot - numbers.arrival_slots,
        numbers.end_slot + numbers.departure_slots,
    )
    for slot in range(48):
        if slot in window:
            assert with_event[slot] - without[slot] > 100, slot
        else:
            assert with_event[slot] == without[slot], slot


def test_national_day_has_its_factor_of_free_time_trips(tmp_path: Path) -> None:
    """Free-time trips out alone, before the event and before the panel draw."""
    checked = admit_inputs(_request(tmp_path))
    _, outward, _ = _half_hours(checked, _group_flows(checked))
    trips = {
        day: sum(
            (
                row.trips
                for row in outward
                if (row.day_type, row.season) == (day, "regular")
            ),
            Decimal(0),
        )
        for day in ("friday", "national_day")
    }
    factor = checked.calibration.national_day_trip_factor
    assert factor == Decimal("1.5")
    assert trips["friday"] > 0
    # The sums carry 28 digits, so they agree but for their last ones.
    assert abs(trips["national_day"] - factor * trips["friday"]) < Decimal("1e-15")
