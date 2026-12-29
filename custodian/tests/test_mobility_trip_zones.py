"""Each trip row names the zone where it ends beside the zone where it starts."""

from collections import Counter
from dataclasses import fields, replace
from decimal import Decimal

import pytest
from custodian.tests.mobility_fixtures import ZONE_A, ZONE_B, every_trip, stock
from custodian.tests.test_mobility_home_zone import FLOW, _town

from eii_custodian.mobility import cube, inputs
from eii_custodian.mobility.feed import _factors, _flow_rows
from eii_custodian.mobility.models import LabourPlacement, TripStart

EVENING = range(38, 44)
WAY, HOME_AGAIN = 13, 28  # 06:30 14:00


def _checked(directory, *, one_flow_cell=False):
    """Two zones with office workers and people without work, and jobs in both."""
    directory.mkdir(exist_ok=True)
    request = _town(
        directory,
        (
            stock(ZONE_A, "200", "300", "0", "0", "400"),
            stock(ZONE_B, "300", "100", "0", "0", "100"),
        ),
    )
    # Every place is busy from 19:00 to 22:00 alone. The one place lies in zone B.
    busy = tuple(
        replace(row, weight=Decimal(int(19 <= row.hour < 22)))
        for row in request.calibration.shapes
    )
    request = replace(request, calibration=replace(request.calibration, shapes=busy))
    if one_flow_cell:
        request = replace(
            request,
            frame=tuple(replace(c, flow_cell=FLOW[ZONE_A]) for c in request.frame),
        )
    return inputs.admit_inputs(request)


def _trips(directory, *, one_flow_cell=False):
    """That town as it is checked, and every trip of it."""
    checked = _checked(directory, one_flow_cell=one_flow_cell)
    _, _, trips = every_trip(checked)
    return checked, trips


def _ends(trips, slots, *, home=False):
    """The people of an ordinary weekday by the two zones that a row names.

    With ``home`` also by the zone where the people live.
    """
    ends = Counter()
    for trip in trips:
        if (trip.day_type, trip.season) == (
            "weekday",
            "regular",
        ) and trip.slot in slots:
            key = (trip.origin_zone, trip.destination_zone)
            ends[(*key, trip.home_zone) if home else key] += trip.trips
    return ends


def _turned(ends):
    """The same people on their way back: where a row starts and ends, turned round."""
    return Counter({(end, start, *home): n for (start, end, *home), n in ends.items()})


def test_a_way_to_work_ends_in_the_zone_of_the_job(tmp_path):
    _, trips = _trips(tmp_path)
    ways = _ends(trips, {WAY})
    # Nothing decays with distance here, so each home zone sends 4 of 5 to A.
    total = sum(ways.values())
    assert total > 0
    assert {ends: count / total for ends, count in ways.items()} == {
        (ZONE_A, ZONE_A): Decimal("0.32"),
        (ZONE_A, ZONE_B): Decimal("0.08"),
        (ZONE_B, ZONE_A): Decimal("0.48"),
        (ZONE_B, ZONE_B): Decimal("0.12"),
    }
    # The way home, when work ends, holds the same people turned round.
    assert _ends(trips, {HOME_AGAIN}) == {
        (end, start): count for (start, end), count in ways.items()
    }
    # Nothing else starts outside the evening but its last way back, at 22:00:
    # the next test asks that half hour by itself.
    rest = set(range(48)) - set(EVENING) - {WAY, HOME_AGAIN, 44}
    assert _ends(trips, rest) == {}


def test_a_free_time_trip_ends_in_the_zone_of_the_place(tmp_path):
    _, out, trips = every_trip(_checked(tmp_path))
    # The ways out of the placement start where the people live and end in zone B.
    assert set(_ends(out, EVENING, home=True)) == {
        (ZONE_A, ZONE_B, ZONE_A),
        (ZONE_B, ZONE_B, ZONE_B),
    }
    # Each half hour of the evening holds its own ways out and the ways out of
    # the half hour before, turned round: a way back ends where the people live.
    # A trip inside zone B stands there twice, once out and once back.
    for slot in EVENING:
        back = _turned(_ends(out, {slot - 1}, home=True))
        own = _ends(out, {slot}, home=True)
        assert dict(_ends(trips, {slot}, home=True)) == dict(own + back), slot
    # The last way back, at 22:00, stands alone: the people who went out at 21:30.
    last = _turned(_ends(out, {EVENING[-1]}, home=True))
    assert set(last) == {(ZONE_B, ZONE_A, ZONE_A), (ZONE_B, ZONE_B, ZONE_B)}
    assert dict(_ends(trips, {EVENING[-1] + 1}, home=True)) == dict(last)


def _one_group(directory, group, one_flow_cell):
    """Fifty people of one group live in zone A. Every job of theirs is in zone B."""
    at_home = dict.fromkeys(("family_shift", "family_outdoor"), Decimal(0))
    jobs = dict.fromkeys(("jobs_shift", "jobs_outdoor"), Decimal(0))
    labour, visitors = (), "0"
    if group == "visitor":
        visitors = "50"
    elif group == "placed":
        labour = (LabourPlacement(ZONE_A, ZONE_B, "outdoor_worker", Decimal(50)),)
    else:
        at_home["family_" + group] = jobs["jobs_" + group] = Decimal(50)
    request = _town(
        directory,
        (
            replace(stock(ZONE_A, "0", "0", "0", visitors, "0"), **at_home),
            replace(stock(ZONE_B, "0", "0", "0", "0", "0"), **jobs),
        ),
        labour,
    )
    if one_flow_cell:
        request = replace(
            request,
            frame=tuple(replace(c, flow_cell=FLOW[ZONE_A]) for c in request.frame),
        )
    checked = inputs.admit_inputs(request)
    return cube._half_hours(checked, cube._group_flows(checked))[1]


@pytest.mark.parametrize("one_flow_cell", [False, True])
@pytest.mark.parametrize("group", ["shift", "outdoor", "placed", "visitor"])
def test_every_group_names_its_own_end(tmp_path, group, one_flow_cell):
    # The jobs and the one place for free time lie in zone B, nobody lives there.
    trips = _one_group(tmp_path, group, one_flow_cell)
    assert trips
    assert {(t.origin_zone, t.destination_zone) for t in trips} == {(ZONE_A, ZONE_B)}
    assert {t.visitor for t in trips} == {group == "visitor"}


@pytest.mark.parametrize("one_flow_cell", [False, True])
def test_no_row_leaves_its_end_open(tmp_path, one_flow_cell):
    checked, trips = _trips(tmp_path, one_flow_cell=one_flow_cell)
    assert trips
    for trip in trips:
        assert checked.flow_of(trip.destination_zone) == trip.destination_flow
        assert checked.flow_of(trip.origin_zone) == trip.origin_flow


def test_two_zones_in_one_flow_cell_stay_apart(tmp_path):
    # The flow cell alone cannot tell where a trip ends. The row can.
    _, apart = _trips(tmp_path / "apart")
    _, shared = _trips(tmp_path / "shared", one_flow_cell=True)
    assert {(t.origin_flow, t.destination_flow) for t in shared} == {
        (FLOW[ZONE_A], FLOW[ZONE_A])
    }
    ends = _ends(shared, range(48))
    assert {zone for _, zone in ends} == {ZONE_A, ZONE_B}
    assert ends == _ends(apart, range(48))


def test_the_feed_does_not_carry_the_new_name(tmp_path):
    # Its rows stay on flow cells: with and without the zone they are the same.
    checked, trips = _trips(tmp_path)
    factors, _ = _factors(checked)
    without = [replace(trip, destination_zone="") for trip in trips]
    assert _flow_rows(checked, trips, factors) == _flow_rows(checked, without, factors)


def test_a_row_made_by_hand_may_leave_it_empty():
    # The writer of an exchanged movement feed has rows without this zone.
    assert {f.name: f.default for f in fields(TripStart)}["destination_zone"] == ""
