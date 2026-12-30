"""No path of a person arises inside the movement generator (S4-T08).

A path needs a row that goes on from one visited place to another, a mark that
ties rows together, or an order of rows. The generator makes none of the three,
in any profile, so in any situation of the dial.
"""

from collections import Counter
from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from decimal import Decimal

import pytest
from custodian.tests.mobility_fixtures import every_trip, sharp_request

from eii_custodian.mobility import cube, feed
from eii_custodian.mobility.cube import build_presence
from eii_custodian.mobility.dated import BoundEvents
from eii_custodian.mobility.finalize import EVENT_SOURCES
from eii_custodian.mobility.inputs import admit_inputs
from eii_custodian.mobility.models import (
    DIAL,
    ORDINARY_DAYS,
    FlowCount,
    HalfHourPresence,
    HourlyAggregates,
    PresenceCount,
    SituationValue,
    SplitCount,
    TripStart,
)

EVENT_PROFILES = {label: (day, season) for day, season, label in EVENT_SOURCES}
PROFILES = {(day, season) for day in ORDINARY_DAYS for season in ("regular", "summer")}
PROFILES |= {*EVENT_PROFILES.values(), ("saturday", "ramadan")}
# The whole of one trip row: two ends, a half hour, a count, and where its
# people live. A person, a number of a trip or a next place has no field.
TRIP_FIELDS = {
    "origin_flow",
    "destination_flow",
    "day_type",
    "season",
    "slot",
    "trips",
    "visitor",
    "origin_zone",
    "destination_zone",
    "home_zone",
}
COUNTS = {PresenceCount, FlowCount, SplitCount, SituationValue, HalfHourPresence}


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory):
    """The invented world of three zones, admitted, with all its trips."""
    request = sharp_request(tmp_path_factory.mktemp("world"))
    checked = admit_inputs(request)
    presence, outward, trips = every_trip(checked)
    return request, checked, presence, trips, outward


def test_the_profiles_hold_every_situation_of_the_dial(world) -> None:
    """Each profile has trips out in free time; all but the Friday have others."""
    _, checked, _, trips, outward = world
    assert set(checked.profiles) == PROFILES
    # A free-time trip out and its way back are two rows of the whole list.
    free = Counter((row.day_type, row.season) for row in outward)
    every = Counter((row.day_type, row.season) for row in trips)
    assert set(free) == PROFILES
    # On a Friday nobody works or learns, so only those trips remain. National
    # Day follows the Friday, with the trips to its event besides.
    only_free = {profile for profile in PROFILES if every[profile] == 2 * free[profile]}
    assert only_free == {("friday", "regular"), ("friday", "summer")}
    for _, day, summer, _ in DIAL:
        season = "summer" if summer else "regular"
        assert EVENT_PROFILES.get(day, (day, season)) in PROFILES


@pytest.mark.parametrize("profile", sorted(PROFILES))
def test_every_trip_leaves_home_or_comes_home(world, profile) -> None:
    """No row goes on from one visited place to another."""
    rows = [row for row in world[3] if (row.day_type, row.season) == profile]
    away = [row for row in rows if row.origin_zone != row.destination_zone]
    assert away
    for row in rows:
        assert row.home_zone
        assert row.home_zone in (row.origin_zone, row.destination_zone)


def test_a_trip_row_has_no_field_for_a_person_or_a_next_place(world) -> None:
    assert {field.name for field in fields(TripStart)} == TRIP_FIELDS
    for row in world[3]:
        assert set(vars(row)) == TRIP_FIELDS
        assert type(row.trips) is Decimal


def people(hourly: HourlyAggregates) -> dict[tuple[object, ...], Decimal]:
    """The people behind each flow by kind and home zone."""
    return {
        (*flow, kind, zone): count
        for flow, kinds_of in hourly.flow_people.items()
        for kind, zones in kinds_of.items()
        for zone, count in zones.items()
    }


def test_the_order_of_the_trips_says_nothing(world) -> None:
    """Turned round, the same rows give the same counts: order is not read."""
    _, checked, presence, trips, _ = world
    turned = trips[::-1]
    assert turned != trips
    first = feed.aggregate_hourly(checked, presence, trips)
    second = feed.aggregate_hourly(checked, presence, turned)
    assert first.flows
    assert first.flows == second.flows
    # The sums before the draw may round their last of 28 digits another way.
    before, after = people(first), people(second)
    assert before.keys() == after.keys()
    for key, count in before.items():
        assert abs(count - after[key]) <= count * Decimal("1e-24")


def kinds(value: object) -> set[type]:
    """Every kind of record inside VALUE, at any depth."""
    if is_dataclass(value) and not isinstance(value, type):
        inside = [getattr(value, field.name) for field in fields(value)]
        return {type(value)}.union(*map(kinds, inside))
    if isinstance(value, Mapping):
        return set().union(*map(kinds, [*value.keys(), *value.values()]))
    if isinstance(value, (tuple, list, set, frozenset)):
        return set().union(*map(kinds, value))
    return {type(value)}


def test_the_generator_hands_on_counts_and_no_trip(world) -> None:
    result = build_presence(world[0])
    assert set(vars(result)) == set(vars(cube.CubeResult()))
    found = kinds({k: v for k, v in vars(result).items() if k != "dated_events"})
    assert found <= COUNTS | {str, int, bool, Decimal, type(None)}
    assert {PresenceCount, FlowCount, SplitCount} <= found
    assert type(result.dated_events) is BoundEvents
