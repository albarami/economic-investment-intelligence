"""SYN-49, S26. The employers' buses keep the hours closed to large vehicles."""

from dataclasses import replace
from decimal import Decimal

import pytest
import yaml
from custodian.tests.mobility_fixtures import (
    MANIFEST,
    ZONE_A,
    ZONE_B,
    ZONE_C,
    clear_commute,
    stock,
    two_zone_request,
)
from custodian.tests.test_mobility_home_zone import (
    EXAMPLE,
    HALF_HOURS,
    HOME,
    JOB,
    OFFICE,
    OUTDOOR,
    SHIFT,
    _town,
    _world,
)
from hypothesis import example, given
from hypothesis import strategies as st

from eii_custodian.mobility import cube, inputs, trips
from eii_custodian.mobility import published_rules as rules
from eii_custodian.mobility.home_zone import hour_balance
from eii_custodian.mobility.models import LabourPlacement, MobilityRefusal

WINDOWS = ((360, 480), (720, 900), (1020, 1200))
KEYS = ("doha_morning", "doha_midday", "doha_evening")
PEOPLE = Decimal(40)


def _manifest(directory, **changed):
    """The settings file with other windows, or with one of them taken out."""
    document = yaml.safe_load(MANIFEST.read_text())
    for name, value in changed.items():
        if value is None:
            del document["sched." + name]
        else:
            document["sched." + name]["value"] = value
    path = directory / "schedule.yaml"
    path.write_text(yaml.safe_dump(document))
    return path


def test_t1_the_cube_and_the_rules_read_the_same_windows():
    schedule = inputs.load_schedule(MANIFEST)
    assert schedule.large_vehicle_windows == WINDOWS
    assert rules.load_published_rules(MANIFEST).doha_bars == WINDOWS


@pytest.mark.parametrize("name", KEYS)
@pytest.mark.parametrize(
    ("value", "reason"),
    [
        (None, "missing_calibration"),
        ("08:00 to 08:00", "invalid_window"),
        ("06:15 to 08:00", "invalid_clock"),
        ("06:00", "input_shape"),
    ],
)
def test_t1_the_cube_does_not_start_without_a_window(tmp_path, name, value, reason):
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        inputs.load_schedule(_manifest(tmp_path, **{name: value}))


def test_t1_windows_out_of_order_are_refused(tmp_path):
    path = _manifest(tmp_path, doha_midday="07:30 to 15:00")
    with pytest.raises(MobilityRefusal, match=r"^invalid_window$"):
        inputs.load_schedule(path)


def test_t2_a_bus_goes_out_before_six_and_back_outside_the_windows():
    schedule = inputs.load_schedule(MANIFEST)
    for season, end in (("regular", 840), ("ramadan", 780)):
        work = cube.work_window(SHIFT, "weekday", season, schedule)
        assert work == (420, end)
        assert cube.employer_bus_slots(WINDOWS, work) == (11, 30)
    # Work from 08:30 would let a bus run at 08:00. The rule still says before 06:00.
    assert cube.employer_bus_slots(WINDOWS, (510, 690)) == (11, 23)
    # Work ends at 17:00, when the evening window begins, or at 16:29 before it.
    assert cube.employer_bus_slots(WINDOWS, (420, 1020)) == (11, 40)
    assert cube.employer_bus_slots(WINDOWS, (420, 989)) == (11, 33)
    # Work ends at 20:01: the half hour that began at 20:00 is no longer whole.
    assert cube.employer_bus_slots(WINDOWS, (420, 1201)) == (11, 41)


@st.composite
def _days(draw):
    cuts = sorted(draw(st.sets(st.integers(0, 47), min_size=6, max_size=6)))
    windows = tuple(
        (a * 30, b * 30) for a, b in zip(cuts[::2], cuts[1::2], strict=True)
    )
    start = draw(st.integers(0, 1438))
    return windows, (start, draw(st.integers(start + 1, 1439)))


@given(_days())
@example((WINDOWS, (0, 600)))
def test_t2_no_nearer_half_hour_is_open(day):
    windows, (start, end) = day
    shut = {slot for a, b in windows for slot in range(a // 30, b // 30)}
    out = [s for s in range(min(shut)) if (s + 1) * 30 <= start]
    back = [s for s in range(48) if s not in shut and s * 30 >= end]
    if start == 0:
        # Work that begins with the day: nobody sets out in it, by car or by bus.
        out = [-1]
    if out and back:
        assert cube.employer_bus_slots(windows, (start, end)) == (max(out), min(back))
    else:
        with pytest.raises(MobilityRefusal, match=r"^invalid_window$"):
            cube.employer_bus_slots(windows, (start, end))


@pytest.mark.parametrize("work", [(29, 840), (420, 1411)])
def test_t2_no_half_hour_is_left_for_the_bus(work):
    with pytest.raises(MobilityRefusal, match=r"^invalid_window$"):
        cube.employer_bus_slots(WINDOWS, work)


def _commuters(directory, activity, rate="0"):
    """Forty of a family home and forty of an accommodation, all from A to B."""
    field = activity.removesuffix("_worker")
    none = ("0", "0", "0", "0", "0")
    request = _town(
        directory,
        (
            replace(stock(ZONE_A, *none), **{"family_" + field: PEOPLE}),
            replace(stock(ZONE_B, *none), **{"jobs_" + field: PEOPLE}),
        ),
        labour=(LabourPlacement(ZONE_A, ZONE_B, activity, PEOPLE),),
        **{"trip_rate_" + field: rate},
    )
    checked = inputs.admit_inputs(request)
    family, placed = cube._group_flows(checked)
    assert family.family and not placed.family
    return checked, family, placed


def _day(checked, flow, day, season):
    """Where the people stand, and their ways to work and back."""
    one = replace(checked, profiles=((day, season),))
    presence, _, _ = cube._half_hours(one, (flow,))
    ways = [
        (t.slot, t.origin_zone, t.destination_zone, t.trips)
        for t in trips.commute_trips(one, (flow,))
    ]
    return {(slot, cell): n for (_, _, slot, _, cell, _), n in presence.items()}, ways


def _works(activity, day):
    return day in {"weekday", "match_day"} or (day == "saturday" and activity != OFFICE)


@pytest.mark.parametrize("activity", [OFFICE, SHIFT, OUTDOOR])
def test_t3_people_of_an_accommodation_wait_at_work(tmp_path, activity):
    checked, _, placed = _commuters(tmp_path, activity)
    for day, season in checked.profiles:
        rows, ways = _day(checked, placed, day, season)
        works = _works(activity, day)
        # From 10:00 the summer ban sends outdoor workers home, and 10:00 is open.
        back = 20 if activity == OUTDOOR and season == "summer" else 30
        assert ways == (
            [(11, ZONE_A, ZONE_B, PEOPLE), (back, ZONE_B, ZONE_A, PEOPLE)]
            if works
            else []
        )
        assert rows == {
            (s, JOB[ZONE_B] if works and 12 <= s < back else HOME[ZONE_A]): PEOPLE
            for s in range(48)
        }


def test_t3_people_of_a_family_home_come_as_before(tmp_path):
    checked, family, _ = _commuters(tmp_path, SHIFT)
    for day, season in checked.profiles:
        rows, ways = _day(checked, family, day, season)
        works = _works(SHIFT, day)
        people = Decimal(36) if season == "summer" else PEOPLE
        end = 26 if season == "ramadan" else 28
        assert ways == (
            [(13, ZONE_A, ZONE_B, people), (end, ZONE_B, ZONE_A, people)]
            if works
            else []
        )
        assert rows == {
            (s, JOB[ZONE_B] if works and 14 <= s < end else HOME[ZONE_A]): people
            for s in range(48)
        }


def test_t3_nobody_who_waits_makes_a_free_time_trip(tmp_path):
    checked, _, placed = _commuters(tmp_path, OUTDOOR, rate="1")
    for season in ("summer", "regular", "ramadan"):
        one = replace(checked, profiles=(("weekday", season),))
        _, outward, _ = cube._half_hours(one, (placed,))
        back = 20 if season == "summer" else 30
        assert {t.slot for t in outward} == {*range(11), *range(back, 48)}


def test_t4_every_bus_of_a_town_keeps_the_published_hours(tmp_path):
    """The rule of the published table judges the ways that the cube makes."""
    hours = rules.load_published_rules(MANIFEST)
    request = two_zone_request(tmp_path)
    judged = []
    for asked in (request, clear_commute(request, tmp_path)):
        checked = inputs.admit_inputs(asked)
        buses = tuple(f for f in cube._group_flows(checked) if cube.comes_by_bus(f))
        assert buses
        judged.append(
            {
                rules.employer_bus_allowed(
                    way.slot, hours, returning=way.origin_zone != way.home_zone
                )
                for way in trips.commute_trips(checked, buses)
                if way.origin_zone != way.destination_zone
            }
        )
    # With windows clear of the ways the same people would break the rule.
    assert judged[0] == {True} and False in judged[1]


def test_t4_every_half_hour_holds_everybody(tmp_path):
    request = _world(tmp_path, EXAMPLE)
    checked = inputs.admit_inputs(request)
    rows = cube.build_presence(request).half_hours
    pairs = hour_balance(checked, rows)
    assert [(p.day_type, p.season, p.slot) for p in pairs] == HALF_HOURS
    assert all(p.placed == p.handed for p in pairs)
    # At 06:00 the three groups of the accommodations are there, no family yet.
    assert {
        (r.activity, r.cell): r.people
        for r in rows
        if (r.day_type, r.season, r.slot) == ("weekday", "regular", 12)
        and r.cell in JOB.values()
    } == {
        (OFFICE, JOB[ZONE_C]): 50,
        (SHIFT, JOB[ZONE_A]): 40,
        (OUTDOOR, JOB[ZONE_B]): 30,
    }


def test_t5_other_windows_move_the_bus(tmp_path):
    checked, _, placed = _commuters(tmp_path, SHIFT)
    path = _manifest(
        tmp_path, doha_morning="05:30 to 08:00", doha_midday="08:00 to 15:30"
    )
    changed = replace(checked, schedule=inputs.load_schedule(path))
    rows, ways = _day(changed, placed, "weekday", "regular")
    assert ways == [(10, ZONE_A, ZONE_B, PEOPLE), (31, ZONE_B, ZONE_A, PEOPLE)]
    assert rows[30, JOB[ZONE_B]] == rows[31, HOME[ZONE_A]] == PEOPLE
