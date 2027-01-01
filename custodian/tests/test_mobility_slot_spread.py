"""Invented daily free-time budgets, exact slot allocation and single production."""

from dataclasses import astuple, replace
from decimal import Decimal
from fractions import Fraction
from functools import reduce
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import (
    CELL_A,
    FLOW_A,
    ZONE_A,
    cell_weights,
    frame_cell,
    one_zone_request,
)
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.mobility import cube, models
from eii_custodian.mobility.inputs import GroupFlow, admit_inputs
from eii_custodian.mobility.trips import commute_trips, ways_back

D = Decimal
PROFILES = (
    ("weekday", "regular"),
    ("weekday", "summer"),
    ("friday", "regular"),
    ("friday", "summer"),
    ("saturday", "regular"),
    ("saturday", "summer"),
    ("weekday", "ramadan"),
    ("saturday", "ramadan"),
    ("national_day", "regular"),
    ("match_day", "regular"),
)


def _inputs(tmp_path: Path):
    request = one_zone_request(tmp_path)
    calibration = request.calibration
    level_type = getattr(models, "CategoryLevel", None)
    if level_type is not None:
        calibration = replace(
            calibration,
            category_levels=(level_type("retail", D(1)), level_type("mosque", D(1))),
        )
    inputs = admit_inputs(replace(request, calibration=calibration))
    shapes = {
        (category, day, hour): D(
            int(
                hour in {1, 5, 12, 19, 23} and not (category == "mosque" and hour == 12)
            )
        )
        for category in ("retail", "mosque")
        for day in ("weekday", "friday", "saturday")
        for hour in range(24)
    }
    return replace(inputs, shapes=shapes, trip_rates={"visitor": D("1.8")})


def _parts(inputs, day="weekday", season="regular", people=10):
    flow = GroupFlow("visitor", ZONE_A, ZONE_A, D(people), False)
    _, trips, _ = cube._half_hours(replace(inputs, profiles=((day, season),)), (flow,))
    return tuple(
        sum((row.trips for row in trips if row.slot == slot), D(0))
        for slot in range(48)
    )


@pytest.mark.parametrize(
    ("day", "expected"),
    (
        (
            "weekday",
            {
                2: "2",
                3: "2",
                10: "2",
                11: "2",
                24: "1",
                25: "1",
                38: "2",
                39: "2",
                46: "2",
                47: "2",
            },
        ),
        (
            "friday",
            {
                2: "2.7",
                3: "2.7",
                10: "2.7",
                11: "2.7",
                38: "2.7",
                39: "2.7",
                46: "2.7",
                47: "2.7",
            },
        ),
        (
            "saturday",
            {
                2: "2.2",
                3: "2.2",
                10: "2.2",
                11: "2.2",
                24: "1.1",
                25: "1.1",
                38: "2.2",
                39: "2.2",
                46: "2.2",
                47: "2.2",
            },
        ),
        (
            "national_day",
            {
                2: "4.05",
                3: "4.05",
                10: "4.05",
                11: "4.05",
                38: "4.05",
                39: "4.05",
                46: "4.05",
                47: "4.05",
            },
        ),
    ),
)
def test_t1_hand_written_slots(
    tmp_path: Path, day: str, expected: dict[int, str]
) -> None:
    """Two levels, sparse hours, numeric ties, Friday closure and event base day."""
    actual = _parts(_inputs(tmp_path), day)
    assert actual == tuple(D(expected.get(slot, "0")) for slot in range(48))


def test_t4_ramadan_changes_only_evening(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path)
    plain = _parts(
        replace(
            inputs, calibration=replace(inputs.calibration, ramadan_evening_factor=D(1))
        ),
        season="ramadan",
    )
    raised = _parts(inputs, season="ramadan")
    assert plain[2] == raised[2] == D(2)
    assert plain[24] == raised[24] == D(1)
    assert plain[46] == raised[46] == D(2)
    assert raised[38] == raised[39] == D("2.6")
    assert sum(raised) == sum(plain) + D("1.2")


@settings(max_examples=25, deadline=None)
@example(units=1, digits=2, people=1, retail=1, mosque=1, weights=[0] * 23 + [1])
@given(
    units=st.integers(min_value=1, max_value=99),
    digits=st.integers(min_value=2, max_value=8),
    people=st.integers(min_value=1, max_value=100),
    retail=st.integers(min_value=1, max_value=10),
    mosque=st.integers(min_value=1, max_value=10),
    weights=st.lists(
        st.integers(min_value=0, max_value=5), min_size=24, max_size=24
    ).filter(any),
)
def test_t2_exact_drawn_spread(
    tmp_path_factory: pytest.TempPathFactory,
    units: int,
    digits: int,
    people: int,
    retail: int,
    mosque: int,
    weights: list[int],
) -> None:
    inputs = _inputs(tmp_path_factory.mktemp("slot-spread"))
    rate = D(units).scaleb(-digits)
    shapes = {
        (category, day, hour): D(
            weights[hour] if category == "retail" else weights[23 - hour]
        )
        for category, day, hour in inputs.shapes
    }
    if hasattr(models, "CategoryLevel"):
        inputs = replace(
            inputs,
            calibration=replace(
                inputs.calibration,
                category_levels=(
                    models.CategoryLevel("retail", D(retail)),
                    models.CategoryLevel("mosque", D(mosque)),
                ),
            ),
        )
    inputs = replace(inputs, shapes=shapes, trip_rates={"visitor": rate})
    parts = _parts(inputs, people=D(people))
    assert reduce(models.EXACT.add, parts, D(0)) == models.EXACT.multiply(
        D(people), rate
    )
    assert all(
        part == 0
        for slot, part in enumerate(parts)
        if weights[slot // 2] == weights[23 - slot // 2] == 0
    )
    assert repr(parts).encode() == repr(_parts(inputs, people=D(people))).encode()
    reordered = replace(
        inputs,
        shapes=dict(reversed(tuple(shapes.items()))),
        attraction={
            cell: tuple(reversed(rows))
            for cell, rows in reversed(tuple(inputs.attraction.items()))
        },
    )
    if hasattr(models, "CategoryLevel"):
        reordered = replace(
            reordered,
            calibration=replace(
                reordered.calibration,
                category_levels=tuple(reversed(reordered.calibration.category_levels)),
            ),
        )
    assert repr(parts).encode() == repr(_parts(reordered, people=D(people))).encode()


def test_t2_numeric_ties(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path)
    shapes = {key: D(int(key[2] in {1, 5})) for key in inputs.shapes}
    parts = _parts(replace(inputs, shapes=shapes, trip_rates={"visitor": D("0.001")}))
    assert parts[2] == D("0.01")
    assert sum(parts) == D("0.01")
    assert parts[3] == parts[10] == parts[11] == 0


@pytest.mark.parametrize(
    "kind",
    (
        "duplicate",
        "negative",
        "nan",
        "infinity",
        "missing",
        "zero",
        "unknown",
        "subclass",
    ),
)
def test_t5_levels_refused_at_door(tmp_path: Path, kind: str) -> None:
    request = one_zone_request(tmp_path)
    assert hasattr(models, "CategoryLevel"), (
        "independent typed group levels are missing"
    )
    level_type = models.CategoryLevel
    levels = (level_type("retail", D(1)), level_type("mosque", D(1)))
    reason = "invalid_probability"
    if kind == "duplicate":
        levels = (*levels, levels[0])
        reason = "repeated_row"
    elif kind == "missing":
        levels = levels[1:]
        reason = "missing_calibration"
    elif kind == "unknown":
        levels = (*levels, level_type("unknown", D(1)))
        reason = "unknown_enum"
    elif kind == "subclass":

        class ExtraLevel(level_type):
            pass

        levels = (ExtraLevel("retail", D(1)), levels[1])
        reason = "person_row"
    else:
        value = {"negative": "-1", "nan": "NaN", "infinity": "Infinity", "zero": "0"}[
            kind
        ]
        levels = (level_type("retail", D(value)), levels[1])
        if kind in {"nan", "infinity"}:
            reason = "negative_count"
    with pytest.raises(models.MobilityRefusal, match=f"^{reason}$"):
        admit_inputs(
            replace(
                request,
                calibration=replace(request.calibration, category_levels=levels),
            )
        )


def test_t5_cell_weights_do_not_set_time(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path)
    before = _parts(inputs)
    attraction = {CELL_A: (("retail", D(60)), ("mosque", D(7)))}
    assert _parts(replace(inputs, attraction=attraction)) == before


def test_t5_more_places_change_where_not_when(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path)
    flow = GroupFlow("visitor", ZONE_A, ZONE_A, D(10), False)
    first = replace(inputs, profiles=(("weekday", "regular"),))
    before, _, _ = cube._half_hours(first, (flow,))
    frames = tuple(frame_cell(CELL_A + index, FLOW_A, ZONE_A) for index in range(10))
    changed = replace(
        first,
        _frame=frames,
        cell_weights=cell_weights(frames),
        attraction={row.cell: (("retail", D(12)), ("mosque", D(7))) for row in frames},
    )
    after, _, _ = cube._half_hours(changed, (flow,))
    assert _parts(changed) == _parts(first)
    assert {key[4] for key in before} == {CELL_A}
    assert {key[4] for key in after} == {row.cell for row in frames}


def test_t5_levels_control_time(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path)
    assert hasattr(models, "CategoryLevel")
    inputs = replace(
        inputs,
        calibration=replace(
            inputs.calibration,
            category_levels=(
                models.CategoryLevel("retail", D(2)),
                models.CategoryLevel("mosque", D(1)),
            ),
        ),
    )
    expected = {
        2: "1.93",
        3: "1.93",
        10: "1.93",
        11: "1.93",
        24: "1.28",
        25: "1.28",
        38: "1.93",
        39: "1.93",
        46: "1.93",
        47: "1.93",
    }
    assert _parts(inputs) == tuple(D(expected.get(slot, "0")) for slot in range(48))


def test_t2_product_and_placement_beyond_context_precision(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path)
    assert hasattr(cube, "discretionary_budget")
    tiny = D("1E-400")
    inputs = replace(
        inputs,
        trip_rates={"visitor": tiny},
        profiles=(("friday", "summer"),),
        calibration=replace(
            inputs.calibration, friday_factor=tiny, summer_discretionary_proxy=tiny
        ),
    )
    assert cube.discretionary_budget(
        "visitor", "friday", "summer", D(1), inputs, apply_national=False
    ) == D("1E-1200")
    flow = GroupFlow("visitor", ZONE_A, ZONE_A, D(1), False)
    # Different cells expose a rounded home remainder that a same-cell sum can hide.
    destination = CELL_A + 1
    inputs = replace(
        inputs,
        _frame=(*inputs._frame, frame_cell(destination, FLOW_A, ZONE_A)),
        attraction={destination: inputs.attraction[CELL_A]},
    )
    placed, trips, _ = cube._half_hours(inputs, (flow,))
    assert sum((Fraction(row.trips) for row in trips), Fraction(0)) == Fraction(
        D("1E-1200")
    )
    for slot in range(48):
        assert (
            sum(
                (Fraction(people) for key, people in placed.items() if key[2] == slot),
                Fraction(0),
            )
            == 1
        )


@pytest.mark.parametrize("fault", ("ramadan", "shape", "event"))
def test_t6_plain_function_guards(tmp_path: Path, fault: str) -> None:
    inputs = _inputs(tmp_path)
    assert hasattr(cube, "discretionary_slots")
    if fault == "ramadan":
        inputs = replace(
            inputs,
            calibration=replace(inputs.calibration, ramadan_evening_factor=D("0.9")),
        )
        with pytest.raises(models.MobilityRefusal, match=r"^invalid_probability$"):
            _parts(inputs, season="ramadan")
    elif fault == "shape":
        inputs = replace(
            inputs,
            shapes={
                key: value
                for key, value in inputs.shapes.items()
                if key != ("retail", "weekday", 0)
            },
        )
        with pytest.raises(models.MobilityRefusal, match=r"^missing_shape$"):
            _parts(inputs)
    else:
        inputs = replace(
            inputs,
            calibration=replace(inputs.calibration, national_day_trip_factor=None),
        )
        with pytest.raises(models.MobilityRefusal, match=r"^event_numeric_unwritten$"):
            _parts(inputs, day="national_day")


@pytest.mark.parametrize(
    "fault", ("no_slot", "over_capacity", "no_destination", "ramadan_below_one")
)
def test_t6_refusal_reasons(tmp_path: Path, fault: str) -> None:
    inputs = _inputs(tmp_path)
    reason = "invalid_probability"
    if fault == "no_slot":
        inputs = replace(inputs, shapes={key: D(0) for key in inputs.shapes})
        reason = "discretionary_no_eligible_slot"
    elif fault == "over_capacity":
        inputs = replace(inputs, trip_rates={"visitor": D(100)})
    elif fault == "no_destination":
        inputs = replace(
            inputs, attraction={CELL_A: (("retail", D(0)), ("mosque", D(0)))}
        )
        reason = "impossible_margin"
    else:
        request = one_zone_request(tmp_path)
        with pytest.raises(models.MobilityRefusal, match=r"^invalid_probability$"):
            admit_inputs(
                replace(
                    request,
                    calibration=replace(
                        request.calibration, ramadan_evening_factor=D("0.9")
                    ),
                )
            )
        return
    with pytest.raises(models.MobilityRefusal, match=f"^{reason}$"):
        _parts(inputs)


def test_t6_plain_zeros(tmp_path: Path) -> None:
    inputs = _inputs(tmp_path)
    inputs = replace(
        inputs,
        shapes={key: D(0) for key in inputs.shapes},
        trip_rates={"visitor": D(0)},
    )
    assert _parts(inputs) == (D(0),) * 48
    flow = GroupFlow("visitor", ZONE_A, ZONE_A, D(0), False)
    _, trips, _ = cube._half_hours(inputs, (flow,))
    assert trips == []


@pytest.mark.parametrize("activity", models.ACTIVITY_SEGMENTS)
@pytest.mark.parametrize(
    "profile",
    (
        ("weekday", "regular"),
        ("weekday", "summer"),
        ("weekday", "ramadan"),
        ("friday", "regular"),
        ("friday", "summer"),
        ("saturday", "regular"),
        ("saturday", "summer"),
        ("saturday", "ramadan"),
        ("national_day", "regular"),
        ("match_day", "regular"),
    ),
)
def test_t3_trips_at_closing_are_daily_budget(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    activity: str,
    profile: tuple[str, str],
) -> None:
    request = one_zone_request(tmp_path)
    inputs = admit_inputs(request)
    # The ten people placed below are the ten handed in, and nobody else is.
    field = {"resident_not_working": "family_not_working", "visitor": "visitors"}.get(
        activity, "family_" + activity.removesuffix("_worker")
    )
    handed = replace(
        inputs.stocks[0],
        family_office=D(0),
        family_shift=D(0),
        family_outdoor=D(0),
        family_not_working=D(0),
        family_student=D(0),
        visitors=D(0),
    )
    inputs = replace(
        inputs,
        stocks=(replace(handed, **{field: D(10)}),),
        visitor_seasons={"regular": D("0.7"), "summer": D("1.4"), "ramadan": D("0.7")},
        profiles=(profile,),
        event_numbers={
            day: replace(numbers, attendance=D(0))
            for day, numbers in inputs.event_numbers.items()
        },
    )
    flow = GroupFlow(activity, ZONE_A, ZONE_A, D(10), activity != "visitor")
    day, season = profile
    count = D(10)
    if activity == "visitor":
        count *= inputs.visitor_seasons[season]
    elif season == "summer":
        count *= D("0.9")
    rate = inputs.trip_rates[activity]
    day_factor = {
        "weekday": D(1),
        "friday": D("1.2"),
        "saturday": D("1.1"),
        "national_day": D("1.8"),
        "match_day": D(1),
    }[day]
    budget = count * rate * day_factor * (D("0.8") if season == "summer" else D(1))
    from eii_custodian.mobility import feed, home_zone

    trips = []
    out = []
    placing = cube._half_hours

    def placed_once(checked, flows):
        result = placing(checked, flows)
        out.extend(result[1])
        return result

    def closing(checked, placed, handed_trips, coverage):
        trips.extend(handed_trips)
        assert placed
        assert coverage
        return cube.CubeResult()

    monkeypatch.setattr(feed, "project_hourly", closing)
    # The stand-in gives no half hours back, so their balance has nothing to count.
    monkeypatch.setattr(home_zone, "require_hour_balance", lambda *_: None)
    monkeypatch.setattr(cube, "admit_inputs", lambda _: inputs)
    monkeypatch.setattr(cube, "_group_flows", lambda _: (flow,))
    monkeypatch.setattr(cube, "_half_hours", placed_once)
    cube.build_presence(request)
    # The free-time trips out are the records of the placement. The half hour
    # no longer tells them apart: a way back also starts while people are home.
    made = {id(row) for row in out}
    free_time = [row for row in trips if id(row) in made]
    # Everything else at closing is a way to work or school, or a way back.
    others = [row for row in trips if id(row) not in made]
    assert sorted(others, key=astuple) == sorted(
        [*commute_trips(inputs, (flow,)), *ways_back(out)], key=astuple
    )
    total = reduce(models.EXACT.add, (row.trips for row in free_time), D(0))
    if season == "ramadan":
        plain_inputs = replace(
            inputs, calibration=replace(inputs.calibration, ramadan_evening_factor=D(1))
        )
        _, plain_trips, _ = placing(plain_inputs, (flow,))
        evening = reduce(
            models.EXACT.add,
            (
                row.trips
                for row in plain_trips
                if inputs.schedule.evening_start
                <= row.slot * 30
                < inputs.schedule.late_start
            ),
            D(0),
        )
        assert total == models.EXACT.add(
            budget, models.EXACT.multiply(evening, D("0.3"))
        )
    else:
        assert total == budget
    assert len(free_time) == len(
        {(row.slot, row.destination_flow) for row in free_time}
    )


@pytest.mark.parametrize("activity", models.ACTIVITY_SEGMENTS)
@pytest.mark.parametrize(
    ("profile", "ends"),
    [
        # Work until 14:00, the clock of the fixture.
        *((profile, 28) for profile in PROFILES),
        # Work until 17:00: the summer ban is a break, and work starts again.
        (("weekday", "summer"), 34),
        (("saturday", "summer"), 34),
    ],
)
def test_t7_t8_conservation_and_eligibility(
    tmp_path: Path, activity: str, profile: tuple[str, str], ends: int
) -> None:
    inputs = _inputs(tmp_path)
    rates = {activity: D("0.48")}
    day, season = profile
    inputs = replace(
        inputs,
        profiles=(profile,),
        trip_rates=rates,
        shapes={key: D(1) for key in inputs.shapes},
        schedule=replace(inputs.schedule, afternoon_start=30 * ends),
    )
    flow = GroupFlow(activity, ZONE_A, ZONE_A, D(10), False)
    presence, trips, _ = cube._half_hours(inputs, (flow,))
    ways = commute_trips(inputs, (flow,))
    for slot in range(48):
        assert reduce(
            models.EXACT.add,
            (count for key, count in presence.items() if key[2] == slot),
            D(0),
        ) == D(10)
        free_time = sum(row.trips for row in trips if row.slot == slot)
        set_out = sum(row.trips for row in ways if row.slot == slot)
        # Independent fixture clocks, so a broken schedule cannot be its own oracle.
        # The workers come from an accommodation. Their bus leaves at 05:30 and may
        # run back from 15:00, or from 20:00 when work ends at 17:00.
        busy = (
            range(13, 27)
            if activity == "student"
            else range(12, 40 if ends == 34 else 30)
        )
        travel = 12 if activity == "student" else 11
        state = "home"
        base_day = {"national_day": "friday", "match_day": "weekday"}.get(day, day)
        working_day = base_day == "weekday" or (
            base_day == "saturday" and activity in {"shift_worker", "outdoor_worker"}
        )
        if working_day and (
            activity in models.WORKER_ACTIVITIES or activity == "student"
        ):
            if slot in busy:
                state = "work"
            elif slot == travel:
                state = "travel"
        if activity == "outdoor_worker" and season == "summer" and 20 <= slot < 31:
            state = "home"
        if state == "work":
            # Nobody goes out, and nobody sets out in the middle of the working
            # day. After the summer break alone all ten set out again, at 15:30.
            again = activity == "outdoor_worker" and season == "summer" and slot == 31
            assert (free_time, set_out) == (0, D(10) if again else 0)
        elif state == "travel":
            # Nobody goes out. All ten set out for work, and the pupils for school.
            assert (free_time, set_out) == (0, D(10))
        else:
            assert free_time > 0
    if activity == "visitor":
        assert len({row.slot for row in trips}) == 48
