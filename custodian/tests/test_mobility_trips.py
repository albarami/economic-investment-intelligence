"""Every simulated trip has its way back. Towns, people and clocks are invented."""

import hashlib
from collections import Counter, defaultdict
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from functools import partial
from itertools import combinations
from math import comb

import pytest
from custodian.tests.mobility_fixtures import (
    MANIFEST,
    ZONE_A,
    ZONE_B,
    ZONE_C,
    clear_commute,
    frame_cell,
    sharp_request,
    stock,
    with_shapes,
    write_events,
)
from custodian.tests.test_mobility_home_zone import (
    FLOW,
    HOME,
    JOB,
    PROFILES,
    _kept,
    _town,
    _world,
)
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.mobility import cube, feed, home_zone, inputs
from eii_custodian.mobility.models import (
    SEASONS,
    CategoryLevel,
    CategoryWeight,
    EventNumbers,
    FlowCount,
    LabourPlacement,
    MobilityRefusal,
    ShapeWeight,
    TripStart,
)
from eii_custodian.mobility.trips import commute_trips, event_trips

D = Decimal
A, B, C = ZONE_A, ZONE_B, ZONE_C
WEEKDAY = ("weekday", "regular")
SLOTS = 48
# Two cells of zone C that hold no home, no job and no place to go out.
STADIUM = (301, 302)
EVENT_DAYS = ("national_day", "match_day")
# The six cells of the drawn towns, and three groups of places. Retail closes
# for the Friday prayer; the mosque and the park stay open.
CELLS = (*HOME.values(), *JOB.values())
PLACES = ("retail", "mosque", "park")
RATES = ("office", "shift", "outdoor", "resident", "student", "visitor")


def _handed(request, **clocks):
    """What the build hands to its closing step: inputs, presence and all trips."""
    seen = []

    def closing(checked, presence, trips, computed):
        seen.append((checked, dict(presence), list(trips)))
        return cube.CubeResult()

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(feed, "project_hourly", closing)
        # The stand-in gives no half hours back, so their balance has nothing to count.
        patch.setattr(home_zone, "require_hour_balance", lambda *_: None)
        if clocks:
            checked = inputs.admit_inputs(request)
            checked = replace(checked, schedule=replace(checked.schedule, **clocks))
            patch.setattr(cube, "admit_inputs", lambda _: checked)
        cube.build_presence(request)
    return seen[0]


def _busy(request, hours):
    """Every place is busy in the named hours alone, so the numbers stay round."""
    shapes = tuple(
        replace(row, weight=D(int(row.hour in hours)))
        for row in request.calibration.shapes
    )
    return with_shapes(request, shapes)


def _attend(request, national=0, match=0, **numbers):
    """The same request with the named people at each of the two events."""
    wanted = {"national_day": D(national), "match_day": D(match)}
    events = {
        day: replace(row, attendance=wanted[day], **numbers)
        for day, row in request.events.items()
    }
    return replace(request, events=events)


def _home(trip):
    """The zone where the people of a trip live, once a trip names it."""
    return getattr(trip, "home_zone", None)


def _rows(trips, profile=WEEKDAY):
    """The trips of one profile as slot, start, end, home, people and visitor."""
    return sorted(
        (
            trip.slot,
            trip.origin_zone,
            trip.destination_zone,
            _home(trip),
            trip.trips,
            trip.visitor,
        )
        for trip in trips
        if (trip.day_type, trip.season) == profile and trip.trips
    )


def _reason(action):
    """The reason of a refusal, or nothing when the action passes."""
    try:
        action()
    except MobilityRefusal as error:
        return error.reason
    return None


def _evening(home, place, people, visitor=False):
    """Free time at 20:00 and 20:30, and each way back a half hour later."""
    return [
        (40, home, place, home, D(people), visitor),
        (41, place, home, home, D(people), visitor),
        (41, home, place, home, D(people), visitor),
        (42, place, home, home, D(people), visitor),
    ]


def _one_home_one_work(directory):
    """Zone A is home. Zone B holds the ten jobs and the one place to go out."""
    return _attend(
        _busy(
            _town(
                directory,
                (
                    stock(A, "10", "0", "4", "6", "0"),
                    stock(B, "0", "0", "0", "0", "10"),
                ),
                kept=_kept(2),
                trip_rate_office="0.6",
                trip_rate_student="0.6",
                trip_rate_visitor="0.6",
            ),
            {20},
        )
    )


def test_t1_every_trip_of_a_weekday_by_hand(tmp_path):
    _, _, trips = _handed(_one_home_one_work(tmp_path))
    assert _rows(trips) == sorted(
        [
            # Ten office workers: out at 06:30, home at 14:00 when work ends.
            (13, A, B, A, D(10), False),
            (28, B, A, A, D(10), False),
            # Four pupils, whose school lies in their own zone: 06:00 and 13:30.
            (12, A, A, A, D(4), False),
            (27, A, A, A, D(4), False),
            # Free time at 20:00 and 20:30, and each way back a half hour later.
            # Office workers: 10 x 0.6 = 6 trips a day, 3 in each half hour.
            (40, A, B, A, D(3), False),
            (41, B, A, A, D(3), False),
            (41, A, B, A, D(3), False),
            (42, B, A, A, D(3), False),
            # Pupils: 4 x 0.6 = 2.4 trips a day.
            (40, A, B, A, D("1.2"), False),
            (41, B, A, A, D("1.2"), False),
            (41, A, B, A, D("1.2"), False),
            (42, B, A, A, D("1.2"), False),
            # Visitors: 6 x 0.6 = 3.6 trips a day.
            (40, A, B, A, D("1.8"), True),
            (41, B, A, A, D("1.8"), True),
            (41, A, B, A, D("1.8"), True),
            (42, B, A, A, D("1.8"), True),
            # Two people whose working place is not known: 2 x 0.6 = 1.2 trips
            # a day in free time, and no way to work.
            (40, A, B, A, D("0.6"), False),
            (41, B, A, A, D("0.6"), False),
            (41, A, B, A, D("0.6"), False),
            (42, B, A, A, D("0.6"), False),
        ]
    )


def _outdoor(directory):
    """Ten outdoor workers of zone A with jobs in zone B, and no free time."""
    return _attend(
        _town(
            directory,
            (
                replace(stock(A, "0", "0", "0", "0", "0"), family_outdoor=D(10)),
                replace(stock(B, "0", "0", "0", "0", "0"), jobs_outdoor=D(10)),
            ),
            trip_rate_outdoor="0",
        )
    )


def test_t2_the_summer_break_of_outdoor_work_by_hand(tmp_path):
    # Work from 07:00 to 17:00. The ban sends them home from 10:00 to 15:30.
    _, _, trips = _handed(_outdoor(tmp_path), afternoon_start=17 * 60)
    # A tenth of the family residents is away in summer: nine of ten travel.
    assert _rows(trips, ("weekday", "summer")) == [
        (13, A, B, A, D(9), False),
        (20, B, A, A, D(9), False),
        (31, A, B, A, D(9), False),
        (34, B, A, A, D(9), False),
    ]
    # Without the ban the same working day has its two trips.
    assert _rows(trips, WEEKDAY) == [
        (13, A, B, A, D(10), False),
        (34, B, A, A, D(10), False),
    ]


def test_t2_a_break_at_the_end_of_the_working_time_by_hand(tmp_path):
    # Work ends at 14:00, inside the ban: nobody goes back to work after it.
    _, _, trips = _handed(_outdoor(tmp_path))
    assert _rows(trips, ("weekday", "summer")) == [
        (13, A, B, A, D(9), False),
        (20, B, A, A, D(9), False),
    ]


def _drawn_town(directory, people, rates, places, busy, event):
    """Every group of the world, with drawn rates, places, hours and event."""
    people = [
        # Whole hundreds, which the gravity step returns without rounding.
        *(100 * (count % 9) for count in people[:3]),
        *people[3:],
    ]
    request = _world(directory, people)
    kinds = sorted({kind for _, kind in places})
    calibration = replace(
        request.calibration,
        attraction=tuple(
            CategoryWeight(cell, kind, D(weight))
            for (cell, kind), weight in sorted(places.items())
        ),
        shapes=tuple(
            ShapeWeight(kind, day, hour, D(busy[hour]))
            for kind in kinds
            for day in ("weekday", "friday", "saturday")
            for hour in range(24)
        ),
        category_levels=tuple(CategoryLevel(kind, D(1)) for kind in kinds),
        **{
            f"trip_rate_{name}": D(rate)
            for name, rate in zip(RATES, rates, strict=True)
        },
    )
    start, length, arrival, departure, third = event
    # Not more people than the residents who may go: thirds of them, or none.
    crowd = D(people[3] + people[4]) * third / 3
    numbers = EventNumbers(crowd, start, start + length, arrival, departure)
    request = with_shapes(replace(request, calibration=calibration), calibration.shapes)
    return replace(request, events=dict.fromkeys(EVENT_DAYS, numbers))


def _clocks(marks, school):
    """Four rising clocks of the working day and the two of school, in minutes.

    The one closed window lies behind every end of work in WORK, so that a bus
    sets out when a car does. The published windows have tests of their own.
    """
    morning, afternoon, evening, late = (30 * mark for mark in sorted(marks))
    first, last = (30 * mark for mark in sorted(school))
    return {
        "morning_start": morning,
        "afternoon_start": afternoon,
        "evening_start": evening,
        "late_start": late,
        "school_start": first,
        "school_end": last,
        "large_vehicle_windows": ((1410, 1440),),
    }


# Every working day of the drawn tests: four rising clocks, in half hours. In
# Ramadan work lasts six hours. The bus back needs a whole half hour after them
# and before midnight that no window closes, so work begins at 17:00 at the
# latest. A later day is refused, which has a test of its own.
LAST_START = 34
WORK = tuple(marks for marks in combinations(range(48), 4) if marks[0] <= LAST_START)
# Every school day of the drawn tests: its first and its last clock, in half hours.
# A day that ends before midnight leaves the pupils the last half hour at home,
# in an hour that T4 never keeps quiet. One that ends at midnight begins at
# 02:00 or later: the three half hours before the way to school lie in two
# hours, and T4 keeps one hour quiet.
SCHOOL = tuple(
    (first, last)
    for last in range(1, 49)
    for first in range(last)
    if last < 48 or first >= 4
)
DRAWN = {
    "people": st.lists(st.integers(0, 40), min_size=18, max_size=18),
    "rates": st.lists(st.sampled_from(("0", "0.15", "0.3")), min_size=6, max_size=6),
    "places": st.dictionaries(
        st.tuples(st.sampled_from(CELLS), st.sampled_from(PLACES)),
        st.integers(1, 3),
        min_size=1,
        max_size=5,
    ),
    "busy": st.lists(st.integers(1, 3), min_size=24, max_size=24),
    "marks": st.sampled_from(WORK),
    "school": st.sampled_from(SCHOOL),
    # Start, length, arrival and departure in half hours, and thirds of the crowd.
    "event": st.tuples(
        st.integers(4, 30),
        st.integers(1, 10),
        st.integers(0, 3),
        st.integers(0, 3),
        st.integers(0, 3),
    ),
}
# Work until 17:00, so that the summer ban is a break; a third at the event.
BREAK = {
    "people": [3, 2, 1, 31, 17, 23, 5, 4, 3, 7, 6, 2, 1, 8, 5, 0, 4, 9],
    "rates": ["0.3", "0.15", "0.3", "0.3", "0.15", "0.3"],
    "places": {(HOME[B], "retail"): 2, (JOB[C], "mosque"): 1, (HOME[A], "park"): 3},
    "busy": [1, 2, 3] * 8,
    "marks": {14, 34, 38, 44},
    "school": {13, 27},
    "event": (36, 6, 3, 3, 1),
}
# Work begins at midnight and school ends at midnight: no half hour of travel.
MIDNIGHT = {**BREAK, "marks": {0, 20, 38, 44}, "school": {30, 48}}
# School from 02:00 to midnight and work from 01:00. T4 keeps the first hour
# quiet: the pupils have the one half hour at 01:00 for their free time.
TIGHT = {**BREAK, "marks": {2, 34, 38, 44}, "school": {4, 48}}
# School from 00:30 to midnight, after the way there at midnight: the 17 pupils
# have no half hour at home, so the placement refuses their free time.
NO_HOME = {**BREAK, "school": {1, 48}, "event": (4, 1, 0, 0, 0)}
# School from 01:00 and from 01:30 to midnight: the pupils are at home in the
# first hour alone. T4 keeps that hour quiet when work starts at 00:30 or at
# 01:00, so the draw leaves these two days out. With work from 07:00 they are
# days of both tests.
EARLY = tuple({**BREAK, "school": {first, 48}} for first in (2, 3))
# Two towns with work from 20:30: in Ramadan it would end at 02:30, and the
# people of the accommodations would have no bus back on that day.
LATE = tuple(
    {
        "people": [0, 0, 38, 0, *others, *[0] * 11],
        "rates": ["0"] * 6,
        "places": {(HOME[A], "retail"): 1},
        "busy": [1] * 24,
        "marks": {41, 42, 44, 46},
        "school": (0, 1),
        "event": (4, 1, 0, 0, 0),
    }
    for others in ((0, 0, 0), (15, 33, 24))
)


def _balanced(trips):
    """As many people go from one place to another as come back from it."""
    for ends in ("zone", "flow"):
        going = defaultdict(Fraction)
        for trip in trips:
            pair = (
                getattr(trip, f"origin_{ends}"),
                getattr(trip, f"destination_{ends}"),
            )
            key = (trip.day_type, trip.season, _home(trip), trip.visitor)
            going[(*key, *pair)] += Fraction(trip.trips)
        for (*key, start, end), people in sorted(going.items()):
            assert people == going.get((*key, end, start), 0), (key, start, end)


def test_t3_as_many_people_go_as_come_back(tmp_path):
    @settings(deadline=None, max_examples=5)
    @given(**DRAWN)
    @example(**BREAK)
    @example(**MIDNIGHT)
    @example(**TIGHT)
    @example(**EARLY[0])
    @example(**EARLY[1])
    def check(people, rates, places, busy, marks, school, event):
        request = _drawn_town(tmp_path, people, rates, places, busy, event)
        _, _, trips = _handed(request, **_clocks(marks, school))
        assert {(trip.day_type, trip.season) for trip in trips} <= set(PROFILES)
        # A way back from the last half hour starts in the first, not after it.
        assert {trip.slot for trip in trips} <= set(range(SLOTS))
        _balanced(trips)

    check()


def _agree(request, presence, trips, way):
    """Each zone holds the people of the half hour before and those who moved.

    The places come from the finished presence alone. ``way`` is the half hour
    in which the workers set out: a trip that leaves the home zone in it is a
    way to work and arrives one half hour later. Every other trip arrives in
    the half hour in which it starts. The last half hour is followed by the first.
    """
    zone_of = {cell.cell: cell.zone for cell in request.frame}
    here = defaultdict(Fraction)
    for (day, season, slot, activity, cell, home), people in presence.items():
        key = (day, season, home, activity == "visitor", zone_of[cell])
        here[(*key, slot)] += Fraction(people)
    moved = defaultdict(Fraction)
    for trip in trips:
        leaves_home = trip.origin_zone == _home(trip) != trip.destination_zone
        slot = (trip.slot + (trip.slot == way and leaves_home)) % SLOTS
        key = (trip.day_type, trip.season, _home(trip), trip.visitor)
        moved[(*key, trip.destination_zone, slot)] += Fraction(trip.trips)
        moved[(*key, trip.origin_zone, slot)] -= Fraction(trip.trips)
    keys = {key[:-1] for key in (*here, *moved) if key[0] not in EVENT_DAYS}
    # A drawn town may be empty. Then nobody is present and nobody travels.
    assert keys or not presence
    for key in sorted(keys, key=repr):
        for slot in range(SLOTS):
            before = here[(*key, (slot - 1) % SLOTS)]
            assert here[(*key, slot)] == before + moved[(*key, slot)], (key, slot)


def _quiet(busy, morning):
    """The half hour in which the workers set out, and the busy hours of T4.

    Nobody goes out in free time in the hour in which the workers set out.
    """
    way = (morning - 1) // 30
    return way, [0 if hour == way // 2 else level for hour, level in enumerate(busy)]


def test_t4_trips_and_presence_agree(tmp_path):
    @settings(deadline=None, max_examples=5)
    @given(**DRAWN)
    @example(**BREAK)
    @example(**MIDNIGHT)
    @example(**TIGHT)
    @example(**EARLY[0])
    @example(**EARLY[1])
    def check(people, rates, places, busy, marks, school, event):
        clocks = _clocks(marks, school)
        way, quiet = _quiet(busy, clocks["morning_start"])
        request = _drawn_town(tmp_path, people, rates, places, quiet, event)
        _, presence, trips = _handed(request, **clocks)
        _agree(request, presence, trips, way)

    check()


def test_t3_t4_each_school_day_of_the_draw_leaves_a_half_hour_of_free_time():
    # Both tests draw their school day from this list and from nowhere else.
    assert getattr(DRAWN["school"], "elements", None) == SCHOOL
    schedule = inputs.load_schedule(MANIFEST)
    busy, marks = BREAK["busy"], BREAK["marks"]
    # The first of four rising clocks is 44 half hours at most, and the draw
    # stops before that. Work from midnight keeps no hour quiet: that is the day
    # of T3 as well.
    days = {tuple(_quiet(busy, 30 * first)[1]) for first in range(45)}
    assert tuple(busy) in days
    assert {day.index(0) for day in days if 0 in day} == set(range(22))
    stuck = []
    for window in SCHOOL:
        clocks = replace(schedule, **_clocks(marks, window))
        at_home = {
            slot // 2
            for slot in range(SLOTS)
            if cube.schedule_state("student", "weekday", "regular", slot, clocks)
            == "home"
        }
        stuck += [window for day in days if not any(day[hour] for hour in at_home)]
    # Each school day leaves the pupils a half hour at home in a busy hour,
    # whichever hour is quiet: the placement has a half hour for their free time.
    assert stuck == []


def test_t3_t4_a_school_day_without_a_half_hour_at_home_is_refused(tmp_path):
    def built(**changed):
        people, rates, places, busy, marks, school, event = {
            **NO_HOME,
            **changed,
        }.values()
        request = _drawn_town(tmp_path, people, rates, places, busy, event)
        return _reason(lambda: _handed(request, **_clocks(marks, school)))

    assert built() == "discretionary_no_eligible_slot"
    # One clock changes: school from 02:00 leaves three half hours at home.
    assert built(school={4, 48}) is None


def test_t3_t4_each_working_day_of_the_draw_leaves_a_bus_back():
    # Both tests draw their working day from this list and from nowhere else.
    assert getattr(DRAWN["marks"], "elements", None) == WORK
    published = inputs.load_schedule(MANIFEST)

    def refusals(marks):
        """Which seasons leave the people of an accommodation no bus."""
        clocks = replace(published, **_clocks(marks, (0, 1)))
        bars = clocks.large_vehicle_windows
        return {
            (season, reason)
            for season in SEASONS
            for worker in ("office_worker", "shift_worker", "outdoor_worker")
            for work in [cube.work_window(worker, "weekday", season, clocks)]
            if (reason := _reason(partial(cube.employer_bus_slots, bars, work)))
        }

    # Work has two clocks: the first two of the four that rise.
    pairs = {marks[:2] for marks in combinations(range(48), 4)}
    refused = {pair: found for pair in pairs if (found := refusals((*pair, 47, 48)))}
    assert set(map(frozenset, refused.values())) == {
        frozenset({("ramadan", "invalid_window")})
    }
    # The draw leaves out what the program refuses, and nothing else: 715 of
    # the 194,580 working days with four rising clocks.
    kept = [m for m in combinations(range(48), 4) if m[:2] not in refused]
    assert tuple(kept) == WORK
    assert (comb(48, 4), len(WORK)) == (194580, 194580 - 715)


@pytest.mark.parametrize("town", LATE)
def test_t3_t4_a_working_day_without_a_bus_back_is_refused(tmp_path, town):
    def built(first):
        people, rates, places, busy, marks, school, event = town.values()
        request = _drawn_town(tmp_path, people, rates, places, busy, event)
        marks = {first, *sorted(marks)[1:]}
        return _reason(lambda: _handed(request, **_clocks(marks, school)))

    assert built(41) == "invalid_window"
    # Work from 17:30 ends at 23:30, when the last half hour is closed. Work
    # from 17:00 leaves the half hour at 23:00.
    assert built(LAST_START + 1) == "invalid_window"
    assert built(LAST_START) is None


def _stadium(directory, stocks, numbers, **rates):
    """The town with two event cells in zone C, where nobody lives or goes out."""
    request = _town(directory, (*stocks, stock(C, "0", "0", "0", "0", "0")), **rates)
    path = directory / "stadium.json"
    write_events(path, {day: list(STADIUM) for day in (*EVENT_DAYS, "ramadan_day")})
    frame = (*request.frame, *(frame_cell(cell, FLOW[C], C) for cell in STADIUM))
    events = {
        day: EventNumbers(D(crowd), start, end, arrival, departure)
        for day, (crowd, start, end, arrival, departure) in numbers.items()
    }
    return replace(request, frame=frame, events_path=path, events=events)


def test_t5_an_event_that_does_not_divide_evenly_by_hand(tmp_path):
    # Thirty people without work, who make no other trip. Ten go to the match,
    # which lasts from 18:00 to 21:00; they come and go in three half hours.
    request = _stadium(
        tmp_path,
        (stock(A, "0", "30", "0", "0", "0"), stock(B, "0", "0", "0", "0", "0")),
        {"national_day": (0, 40, 44, 2, 2), "match_day": (10, 36, 42, 3, 3)},
        trip_rate_resident="0",
    )
    _, _, trips = _handed(request)
    # A third and two thirds of ten people in whole steps of 10^-12 of a person.
    assert _rows(trips, ("match_day", "regular")) == [
        (33, A, C, A, D("3.333333333333"), False),
        (34, A, C, A, D("3.333333333333"), False),
        (35, A, C, A, D("3.333333333334"), False),
        (43, C, A, A, D("3.333333333334"), False),
        (44, C, A, A, D("3.333333333333"), False),
        (45, C, A, A, D("3.333333333333"), False),
    ]
    assert _rows(trips, ("national_day", "regular")) == []


def _at_the_event(presence, trips):
    """People at the event cells beside arrivals less departures, so far.

    Zone C holds nothing but the event cells, so a trip that ends there is an
    arrival and one that starts there is a departure.
    """
    there = defaultdict(Fraction)
    for (day, _, slot, activity, cell, home), people in presence.items():
        if cell in STADIUM:
            there[day, home, activity == "visitor", slot] += Fraction(people)
    change = defaultdict(Fraction)
    for trip in trips:
        key = (trip.day_type, _home(trip), trip.visitor, trip.slot)
        if trip.destination_zone == C:
            assert trip.origin_zone == _home(trip)
            change[key] += Fraction(trip.trips)
        if trip.origin_zone == C:
            assert trip.destination_zone == _home(trip)
            change[key] -= Fraction(trip.trips)
    assert {key[0] for key in (*there, *change)} <= set(EVENT_DAYS)
    for day, home, visitor in sorted({key[:-1] for key in (*there, *change)}):
        so_far = Fraction(0)
        for slot in range(SLOTS):
            so_far += change[day, home, visitor, slot]
            assert there[day, home, visitor, slot] == so_far, (day, home, slot)
    return there


def test_t5_the_people_at_the_event_came_and_did_not_leave(tmp_path):
    @settings(deadline=None, max_examples=12)
    @given(
        people=st.lists(st.integers(0, 60), min_size=4, max_size=4),
        crowd=st.integers(1, 3000),
        start=st.integers(4, 30),
        length=st.integers(1, 10),
        arrival=st.integers(0, 3),
        departure=st.integers(0, 3),
    )
    @example(
        people=[30, 7, 20, 5], crowd=1000, start=36, length=6, arrival=3, departure=3
    )
    @example(people=[1, 0, 0, 0], crowd=3000, start=4, length=1, arrival=0, departure=0)
    def check(people, crowd, start, length, arrival, departure):
        # Zone A: people without work and visitors. Zone B: pupils and visitors.
        # So a home zone and the visitor mark of a trip name one activity.
        rest, guests_a, pupils, guests_b = people
        total = rest + guests_a + pupils + guests_b
        # Thousandths of the people who may go, which seldom divide evenly.
        load = D(total) * crowd / 3000
        request = _stadium(
            tmp_path,
            (
                stock(A, "0", str(rest), "0", str(guests_a), "0"),
                stock(B, "0", "0", str(pupils), str(guests_b), "0"),
            ),
            dict.fromkeys(
                EVENT_DAYS, (load, start, start + length, arrival, departure)
            ),
            trip_rate_resident="0.15",
            trip_rate_student="0.15",
            trip_rate_visitor="0.15",
        )
        _, presence, trips = _handed(request)
        there = _at_the_event(presence, trips)
        assert bool(there) is bool(total)

    check()


def _free_time_out(checked):
    """The free-time trips out, flow by flow, as the placement makes them."""
    records = []
    for flow in cube._group_flows(checked):
        _, made, _ = cube._half_hours(checked, (flow,))
        for trip in made:
            state = cube.schedule_state(
                flow.activity,
                checked.schedule_day(trip.day_type),
                trip.season,
                trip.slot,
                checked.schedule,
            )
            # Before the job the placement also made the way to work.
            if flow.home_bound or state != "travel":
                records.append(trip)
    return records


def _digest(records):
    """One digest of the records as the job found them: no home zone yet."""
    lines = sorted(
        repr(
            (
                trip.origin_flow,
                trip.destination_flow,
                trip.day_type,
                trip.season,
                trip.slot,
                str(trip.trips),
                trip.visitor,
                trip.origin_zone,
                trip.destination_zone,
            )
        )
        for trip in records
    )
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


# The free-time trips out of the three-zone world, taken before the job. They
# hold while no closed window stands in the way of an employers' bus.
OUT_RECORDS = 29388
OUT_DIGEST = "0092532635c52340b75ff067e68b99638d55f08d82d26b37f699756359ce9be4"


def test_t6_each_free_time_trip_out_is_the_same_record_and_stands_once(tmp_path):
    made = []
    real = cube._half_hours

    def placing(checked, flows):
        result = real(checked, flows)
        made.append(result[1])
        return result

    (tmp_path / "sharp").mkdir()
    published = sharp_request(tmp_path / "sharp")
    for request in (published, clear_commute(published, tmp_path)):
        made.clear()
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(cube, "_half_hours", placing)
            checked, _, handed = _handed(request)
        (placed,) = made
        times = Counter(id(trip) for trip in handed)
        assert placed
        assert {times[id(trip)] for trip in placed} == {1}
    records = _free_time_out(checked)
    assert (len(records), _digest(records)) == (OUT_RECORDS, OUT_DIGEST)

    # By hand: the eight trips out of the first town, each of them once.
    (tmp_path / "hand").mkdir()
    _, _, trips = _handed(_one_home_one_work(tmp_path / "hand"))
    out = sorted(
        (trip.slot, trip.trips, trip.visitor)
        for trip in trips
        if (trip.day_type, trip.season) == WEEKDAY
        and (trip.origin_zone, trip.destination_zone) == (A, B)
        and trip.slot in (40, 41)
    )
    assert out == sorted(
        (slot, D(people), visitor)
        for slot in (40, 41)
        for people, visitor in (
            ("3", False),
            ("1.2", False),
            ("1.8", True),
            ("0.6", False),
        )
    )


def test_t9_the_feed_counts_a_way_back_with_the_factor_of_the_home_zone(tmp_path):
    request = _attend(
        _town(
            tmp_path,
            (
                stock(A, "100", "0", "0", "0", "0"),
                stock(B, "0", "0", "0", "0", "100"),
            ),
            trip_rate_office="0",
        )
    )
    checked, _, trips = _handed(request)
    back = [
        trip
        for trip in trips
        if (trip.day_type, trip.season, trip.slot) == (*WEEKDAY, 28)
    ]
    # The way home at 14:00 starts in zone B. Its hundred people live in zone A.
    assert [(t.origin_zone, t.destination_zone, t.trips) for t in back] == [
        (B, A, D(100))
    ]
    factors = {
        A: {"resident": D(2), "visitor": None},
        B: {"resident": D(5), "visitor": None},
    }
    rows, withheld, people = feed._flow_rows(checked, back, factors)
    # A tenth of the hundred is in the panel: 10 devices. Each stands for 2
    # people of zone A, which makes 20 trips. The 5 of zone B would make 50.
    assert rows == [FlowCount(FLOW[B], FLOW[A], "weekday", False, 14, 10, D(20))]
    assert withheld == 0
    assert people == {
        (FLOW[B], FLOW[A], "weekday", False, 14): {
            "resident": {A: D(100)},
            "visitor": {},
        }
    }


def _every_group(directory):
    """Two zones with every group that travels. The one place lies in zone B."""
    return _attend(
        _busy(
            _town(
                directory,
                (
                    replace(
                        stock(A, "10", "0", "0", "6", "0"),
                        family_outdoor=D(6),
                        jobs_shift=D(8),
                    ),
                    replace(
                        stock(B, "0", "5", "0", "0", "10"),
                        family_shift=D(8),
                        jobs_outdoor=D(6),
                    ),
                ),
                labour=(LabourPlacement(B, A, "outdoor_worker", D(4)),),
                trip_rate_office="0.6",
                trip_rate_shift="0.3",
                trip_rate_outdoor="0.15",
                trip_rate_resident="0.6",
                trip_rate_visitor="0.6",
            ),
            {20},
        )
    )


@pytest.mark.parametrize("one_flow_cell", [False, True])
def test_t10_every_group_that_travels_by_hand(tmp_path, one_flow_cell):
    request = _every_group(tmp_path)
    if one_flow_cell:
        request = replace(
            request,
            frame=tuple(replace(cell, flow_cell=FLOW[A]) for cell in request.frame),
        )
    _, _, trips = _handed(request)
    assert _rows(trips) == sorted(
        [
            # Office workers of zone A with jobs in zone B: 06:30 and 14:00.
            (13, A, B, A, D(10), False),
            (28, B, A, A, D(10), False),
            # 10 x 0.6 = 6 trips a day in free time, 3 in each half hour.
            *_evening(A, B, "3"),
            # Shift workers of zone B with jobs in zone A.
            (13, B, A, B, D(8), False),
            (28, A, B, B, D(8), False),
            # 8 x 0.3 = 2.4 trips a day. The place lies in their own zone.
            *_evening(B, B, "1.2"),
            # Outdoor workers of zone A with jobs in zone B.
            (13, A, B, A, D(6), False),
            (28, B, A, A, D(6), False),
            # 6 x 0.15 = 0.9 trips a day.
            *_evening(A, B, "0.45"),
            # People of a labour accommodation in zone B who work in zone A.
            # Their bus leaves at 05:30 and may run back from 15:00.
            (11, B, A, B, D(4), False),
            (30, A, B, B, D(4), False),
            # 4 x 0.15 = 0.6 trips a day.
            *_evening(B, B, "0.3"),
            # People without work in zone B: 5 x 0.6 = 3 trips a day.
            *_evening(B, B, "1.5"),
            # Visitors who stay in zone A: 6 x 0.6 = 3.6 trips a day.
            *_evening(A, B, "1.8", visitor=True),
        ]
    )
    flows = {(trip.origin_flow, trip.destination_flow) for trip in trips if trip.trips}
    if one_flow_cell:
        assert flows == {(FLOW[A], FLOW[A])}
    else:
        # Nobody of zone A stays in it: no trip starts and ends there.
        assert flows == {(FLOW[A], FLOW[B]), (FLOW[B], FLOW[A]), (FLOW[B], FLOW[B])}
        for trip in trips:
            assert trip.origin_flow == FLOW[trip.origin_zone]
            assert trip.destination_flow == FLOW[trip.destination_zone]


def _thirty(directory, national, match):
    """Thirty people without work in zone A and the two events in zone C."""
    return _stadium(
        directory,
        (stock(A, "0", "30", "0", "0", "0"), stock(B, "0", "0", "0", "0", "0")),
        {"national_day": national, "match_day": match},
    )


@pytest.mark.parametrize("day", EVENT_DAYS)
@pytest.mark.parametrize(
    ("end", "departure", "reason"),
    [
        # At 23:30 the people are still at the event: they have no way back.
        (48, 2, "impossible_margin"),
        (48, 0, "impossible_margin"),
        (46, 2, "impossible_margin"),
        # The last of them leave at 23:30 at the latest.
        (47, 0, None),
        (46, 1, None),
        (45, 2, None),
    ],
)
def test_t7_an_event_that_holds_its_people_at_midnight_is_refused(
    tmp_path, day, end, departure, reason
):
    numbers = dict.fromkeys(EVENT_DAYS, (10, 36, 42, 2, 2))
    numbers[day] = (10, 36, end, 2, departure)
    request = _thirty(tmp_path, numbers["national_day"], numbers["match_day"])
    assert _reason(lambda: cube.build_presence(request)) == reason


def test_t7_a_trip_to_an_event_needs_the_one_flow_cell_of_its_zone(tmp_path):
    numbers = (10, 36, 42, 2, 2)
    request = _thirty(tmp_path, numbers, numbers)
    assert _reason(lambda: cube.build_presence(request)) is None
    # One of the two event cells of zone C now lies in the flow cell of zone A.
    frame = tuple(
        replace(cell, flow_cell=FLOW[A]) if cell.cell == STADIUM[1] else cell
        for cell in request.frame
    )
    apart = replace(request, frame=frame)
    assert _reason(lambda: cube.build_presence(apart)) == "outside_frame"


def test_t7_the_feed_refuses_a_trip_without_its_home_zone(tmp_path):
    quiet = (0, 36, 42, 2, 2)
    checked = inputs.admit_inputs(_thirty(tmp_path, quiet, quiet))
    factors = {A: {"resident": D(2), "visitor": None}}
    named = TripStart(
        FLOW[A],
        FLOW[A],
        "weekday",
        "regular",
        13,
        D(100),
        origin_zone=A,
        destination_zone=A,
    )
    refused = _reason(lambda: feed._flow_rows(checked, [named], factors))
    assert refused == "outside_frame"
    # One name changes at a time: with both zones the same row passes.
    whole = replace(named, home_zone=A)
    assert _reason(lambda: feed._flow_rows(checked, [whole], factors)) is None
    nowhere = replace(whole, origin_zone="")
    refused = _reason(lambda: feed._flow_rows(checked, [nowhere], factors))
    assert refused == "outside_frame"


def test_t7_no_people_make_no_trip(tmp_path):
    # Nobody at the events. National Day is a Friday: free time and its way
    # back alone. The match day is a weekday: work and school as well.
    _, _, trips = _handed(_one_home_one_work(tmp_path))
    free, work = {40, 41, 42}, {12, 13, 27, 28}
    assert {row[0] for row in _rows(trips, ("national_day", "regular"))} == free
    assert {row[0] for row in _rows(trips, ("match_day", "regular"))} == free | work
    # No row stands without people.
    assert all(trip.trips for trip in trips)
    # A town where nobody lives has no trip at all.
    (tmp_path / "empty").mkdir()
    empty = _attend(
        _town(
            tmp_path / "empty",
            (stock(A, "0", "0", "0", "0", "0"), stock(B, "0", "0", "0", "0", "0")),
        )
    )
    assert _handed(empty)[2] == []


def test_t7_people_who_are_all_away_make_no_trip(tmp_path):
    # Every family resident is away in summer: the ten workers of zone A make
    # no trip in a summer profile, and not one row stands there without people.
    request = _attend(
        _town(
            tmp_path,
            (stock(A, "10", "0", "0", "0", "0"), stock(B, "0", "0", "0", "0", "10")),
            trip_rate_office="0",
            summer_resident_absence="1",
        )
    )
    _, _, trips = _handed(request)
    assert [trip for trip in trips if trip.season == "summer"] == []
    # The same ten people set out for work on a weekday of the regular season.
    assert _rows(trips)[0][:3] == (13, A, B)


def test_t7_a_group_without_people_hides_no_later_group(tmp_path):
    # The groups stand in one row. One that has nobody makes no trip, and every
    # group behind it goes to work and to school as before.
    checked, _, _ = _handed(_one_home_one_work(tmp_path))
    flows = cube._group_flows(checked)
    whole = commute_trips(checked, flows)
    assert whole
    for place, flow in enumerate(flows):
        nobody = replace(flow, count=D(0))
        row = (*flows[:place], nobody, *flows[place:])
        assert commute_trips(checked, row) == whole


def test_t5_one_whole_step_comes_and_goes_as_any_number_does(tmp_path):
    # The smallest part of a person that the event move takes: out to the
    # event in the one half hour and home in the next.
    checked, _, _ = _handed(
        _stadium(
            tmp_path,
            (stock(A, "0", "30", "0", "0", "0"), stock(B, "0", "0", "0", "0", "0")),
            {"national_day": (0, 40, 44, 2, 2), "match_day": (0, 36, 42, 3, 3)},
        )
    )
    step = D("0.000000000001")
    held = {("match_day", 36, "resident", A, STADIUM[0]): 1}
    assert _rows(event_trips(checked, held), ("match_day", "regular")) == [
        (36, A, C, A, step, False),
        (37, C, A, A, step, False),
    ]
