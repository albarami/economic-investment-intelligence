"""SYN-87 through the generator: invented cache, weather and aggregate people."""

import json
from dataclasses import fields, replace
from decimal import Decimal
from fractions import Fraction

import pytest
from custodian.tests.cache_admission_fixtures import (
    busyness_cache,
    dump,
    put,
    weather_cache,
)
from custodian.tests.mobility_fixtures import (
    CELL_A,
    CELL_B,
    FLOW_A,
    ZONE_A,
    frame_cell,
    request_for,
    stock,
    write_events,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.mobility import cube
from eii_custodian.mobility.cache_admission import (
    admit_public_cache,
    bind_hourly_calibration,
)
from eii_custodian.mobility.inputs import admit_inputs
from eii_custodian.mobility.models import MobilityRefusal


def _world(
    root,
    *,
    threshold="35",
    reduction="0.5",
    hours=(1,) * 24,
    indoor="mosque",
    regular_hot=False,
    hot_hours=range(6, 18),
):
    """Twelve hot summer hours, twelve cool; regular hours all cool."""
    from eii_custodian.publicdata.fetch.snapshots import publish_snapshot

    busy = busyness_cache(
        root, categories=("park", indoor) if indoor else ("park",), hours=hours
    )
    weather = weather_cache(root)
    body = json.loads((root / weather.snapshot.name).read_bytes())
    for i, stamp in enumerate(body["hourly"]["time"]):
        summer = "06-01" <= stamp[5:10] <= "09-15"
        hot = int(stamp[11:13]) in hot_hours
        body["hourly"]["temperature_2m"][i] = (
            35 if (summer or regular_hot) and hot else 25
        )
    receipt = json.loads((root / weather.receipt.name).read_bytes())
    receipt.pop("sha256")
    receipt.pop("bytes")
    snapshot = publish_snapshot(
        root / "cache/weather_openmeteo/2024-2025/point", "json", dump(body), receipt
    )
    key = "weather_openmeteo/2024-2025/point"

    def entry(path):
        return put(root, path.relative_to(root).as_posix(), path.read_bytes())

    config = (root / weather.configuration.name).read_text()
    config = config.replace('value: "35"', f'value: "{threshold}"')
    config = config.replace('value: "0.5"', f'value: "{reduction}"')
    weather = replace(
        weather,
        snapshot=entry(snapshot.path),
        receipt=entry(snapshot.receipt_path),
        index=entry(root / f"cache/{key}/index/{snapshot.sha256}.json"),
        selection=put(root, weather.selection.name, dump({key: snapshot.sha256})),
        configuration=put(root, weather.configuration.name, config.encode()),
    )
    entries = {getattr(s, f.name) for s in (busy, weather) for f in fields(s)}
    members = tuple(e for e in entries if e.name.startswith("cache/"))
    dependencies = tuple(e for e in entries if e.name.startswith("repo/"))
    cache = admit_public_cache(
        root / "cache",
        root / "repo",
        members,
        dependencies,
        required_members=tuple(e.name for e in members),
        required_dependencies=tuple(e.name for e in dependencies),
    )
    binding = bind_hourly_calibration(cache, busy, weather, minimum_venues=3)
    events = root / "events.json"
    write_events(
        events,
        {"national_day": [CELL_B], "match_day": [CELL_B], "ramadan_day": [CELL_B]},
    )
    request = request_for(
        (stock(ZONE_A, "0", "1440", "0", "0", "0"),),
        (frame_cell(CELL_A, FLOW_A, ZONE_A), frame_cell(CELL_B, FLOW_A, ZONE_A)),
        (ZONE_A,),
        ((CELL_A, "park", "1"), (CELL_B, indoor, "1"))
        if indoor
        else ((CELL_A, "park", "1"),),
        events_path=events,
    )
    return replace(
        request,
        public_cache=cache,
        calibration=replace(
            request.calibration,
            shapes=tuple(binding),
            shape_binding=binding,
            trip_rate_resident=Decimal(1),
            summer_resident_absence=Decimal(0),
            summer_discretionary_proxy=Decimal(1),
            ramadan_evening_factor=Decimal(1),
        ),
    )


def _off(request):
    old = request.calibration.shape_binding
    binding = bind_hourly_calibration(
        request.public_cache, old.busyness_spec, "off", minimum_venues=3
    )
    return replace(
        request,
        calibration=replace(
            request.calibration, shapes=tuple(binding), shape_binding=binding
        ),
    )


def test_counterexample_timing_and_cell_choice(tmp_path):
    # With 1440 trips/day and 48 slots, baseline is 30 per slot: 15 per cell.
    # Park factor is 4/3 cool and 2/3 hot; indoor stays 1. Total weights
    # are 7/3 and 5/3, so 35 or 25 trips start per slot. Park gets 20 or 10,
    # and indoor gets 15 throughout. These are exact, before any rounding.
    request = _world(tmp_path)
    warm = admit_inputs(request)
    cool = admit_inputs(_off(request))
    _, hot_trips, _ = cube._half_hours(warm, cube._group_flows(warm))
    _, off_trips, _ = cube._half_hours(cool, cube._group_flows(cool))

    def started(rows, slot):
        return sum(
            (
                r.trips
                for r in rows
                if r.day_type == "weekday" and r.season == "summer" and r.slot == slot
            ),
            Decimal(0),
        )

    assert started(hot_trips, 28) == 25
    assert started(hot_trips, 4) == 35
    assert started(off_trips, 28) == started(off_trips, 4) == 30


def _shape(inputs, category, day, season):
    return tuple(
        cube._discretionary_shape(inputs, category, day, season, h) for h in range(24)
    )


def test_day_fixture_exact_fractions(tmp_path):
    inputs = admit_inputs(_world(tmp_path))
    # SYN-87's four-hour fixture repeated six times in a 24-hour day.
    expected = (Fraction(4, 3),) * 6 + (Fraction(2, 3),) * 12 + (Fraction(4, 3),) * 6
    assert _shape(inputs, "park", "weekday", "summer") == expected
    assert sum(expected) == 24
    assert _shape(inputs, "mosque", "weekday", "summer") == (Decimal(1),) * 24


@pytest.mark.parametrize("threshold", ["30", "35", "40"])
@pytest.mark.parametrize("reduction", ["0", "0.5", "0.8"])
def test_sweep_keeps_exact_shape_and_daily_trips(tmp_path, threshold, reduction):
    request = _world(
        tmp_path,
        threshold=threshold,
        reduction=reduction,
        hours=(2,) * 6 + (1,) * 18,
    )
    inputs = admit_inputs(request)
    off = admit_inputs(_off(request))
    for category in ("park", "mosque"):
        for day in ("weekday", "friday", "saturday"):
            for season in ("regular", "summer", "ramadan"):
                assert sum(map(Fraction, _shape(inputs, category, day, season))) == sum(
                    map(Fraction, _shape(off, category, day, season))
                )
    for day in ("weekday", "friday", "saturday"):
        for season in ("regular", "summer", "ramadan"):
            args = ("resident_not_working", day, season, Decimal(1440))
            moved = cube.discretionary_slots(*args, inputs, apply_national=False)
            plain = cube.discretionary_slots(*args, off, apply_national=False)
            assert sum(moved) == sum(plain)


def test_zero_reduction_all_tables_equal(tmp_path):
    request = _world(tmp_path, reduction="0")
    assert vars(cube.build_presence(request)) == vars(
        cube.build_presence(_off(request))
    )


def test_cell_counterexample_and_indoor_unchanged(tmp_path):
    request = _world(tmp_path)
    warm = admit_inputs(request)
    off = admit_inputs(_off(request))
    from collections import defaultdict

    # Isolate discretionary presence from the home occupants of the same cell.
    flow = cube._group_flows(warm)[0]
    for slot in range(48):
        hot_presence = defaultdict(Decimal)
        off_presence = defaultdict(Decimal)
        hot_count = Decimal(25 if 12 <= slot < 36 else 35)
        cube._send_discretionary(
            warm,
            hot_presence,
            [],
            flow,
            hot_count,
            "weekday",
            "summer",
            slot,
            "weekday",
        )
        cube._send_discretionary(
            off,
            off_presence,
            [],
            flow,
            Decimal(30),
            "weekday",
            "summer",
            slot,
            "weekday",
        )
        key = ("weekday", "summer", slot, "resident_not_working", CELL_B, ZONE_A)
        assert hot_presence[key] == off_presence[key] == 15
        park = ("weekday", "summer", slot, "resident_not_working", CELL_A, ZONE_A)
        assert hot_presence[park] == (10 if 12 <= slot < 36 else 20)
        assert off_presence[park] == 15
    # The destination weights determine the park's exact shares, independently
    # of timing. Check ratios as fractions, not rounded destination weights.
    hot = cube._attractions(warm, ZONE_A, 28, "weekday", "summer")
    cool = cube._attractions(warm, ZONE_A, 4, "weekday", "summer")
    assert Fraction(hot[CELL_A]) / Fraction(hot[CELL_B]) == Fraction(2, 3)
    assert Fraction(cool[CELL_A]) / Fraction(cool[CELL_B]) == Fraction(4, 3)


@pytest.mark.parametrize(
    "day,season",
    [("weekday", "ramadan"), ("national_day", "regular"), ("match_day", "regular")],
)
def test_special_days_use_regular_weather(tmp_path, day, season):
    request = _world(tmp_path)
    inputs = admit_inputs(request)
    off = admit_inputs(_off(request))
    schedule_day = inputs.schedule_day(day)
    assert _shape(inputs, "park", schedule_day, season) == (Decimal(1),) * 24

    def facts(result):
        return tuple(
            r for r in result.half_hours if r.day_type == day and r.season == season
        )

    heated = cube.build_presence(request)
    plain = cube.build_presence(_off(request))
    assert facts(heated)  # Never accept an empty comparison.
    assert facts(heated) == facts(plain)
    for name in ("presence", "flows", "presence_splits", "flow_splits", "situations"):

        def rows(result, name=name):
            return tuple(
                row
                for row in getattr(result, name)
                if row.day_type == ("ramadan_day" if season == "ramadan" else day)
                and not row.summer
            )

        assert rows(heated) == rows(plain)

    def trip_facts(checked):
        _, trips, _ = cube._half_hours(checked, cube._group_flows(checked))
        return tuple(
            row for row in trips if row.day_type == day and row.season == season
        )

    assert trip_facts(inputs)
    assert trip_facts(inputs) == trip_facts(off)

    assert cube.discretionary_slots(
        "resident_not_working",
        schedule_day,
        season,
        Decimal(1440),
        inputs,
        apply_national=day == "national_day",
    ) == cube.discretionary_slots(
        "resident_not_working",
        schedule_day,
        season,
        Decimal(1440),
        off,
        apply_national=day == "national_day",
    )


@pytest.mark.parametrize("threshold", ["30", "35", "40"])
def test_manifest_threshold_and_boundary(tmp_path, threshold):
    request = _world(tmp_path, threshold=threshold)
    inputs = admit_inputs(request)
    shape = _shape(inputs, "park", "weekday", "summer")
    assert shape[14] == (Fraction(1) if threshold == "40" else Fraction(2, 3))
    assert shape[2] == (Fraction(1) if threshold == "40" else Fraction(4, 3))


def test_off_is_named_and_weather_is_replayed(tmp_path):
    request = _world(tmp_path)
    assert admit_inputs(request).weather_status == "used"
    assert admit_inputs(_off(request)).weather_status == "off"
    binding = _off(request).calibration.shape_binding
    assert binding.weather_status == "off"
    assert binding.weather is None
    assert binding.weather_constants is None


@pytest.mark.parametrize("fault", ["handed", "changed", "constants", "other_cache"])
def test_weather_exchange_refused(tmp_path, fault):
    request = _world(tmp_path / "one")
    other = _world(tmp_path / "two", reduction="0.8")
    binding = request.calibration.shape_binding
    if fault == "handed":
        binding.weather = "invented hand weather"
    elif fault == "changed":
        binding.weather = replace(binding.weather, heat_reduction=Decimal("0.8"))
    elif fault == "constants":
        binding.weather_constants = replace(
            binding.weather_constants, heat_threshold=Decimal(40)
        )
    else:
        binding.weather = other.calibration.shape_binding.weather
        binding.weather_constants = other.calibration.shape_binding.weather_constants
    with pytest.raises(MobilityRefusal, match=r"^hourly_binding_weather$"):
        admit_inputs(request)


def test_weather_leaves_people_and_outdoor_ban_unchanged(tmp_path):
    from eii_custodian.mobility.inputs import group_count

    request = _world(tmp_path)
    people = replace(
        request.stocks[0],
        family_office=Decimal(400),
        jobs_office=Decimal(400),
        family_outdoor=Decimal(100),
        jobs_outdoor=Decimal(100),
        visitors=Decimal(240),
    )
    request = replace(
        request,
        stocks=(people,),
        calibration=replace(
            request.calibration, summer_resident_absence=Decimal("0.1")
        ),
    )
    warm, off = admit_inputs(request), admit_inputs(_off(request))
    flows = cube._group_flows(warm)
    assert {flow.activity for flow in flows} >= {
        "outdoor_worker",
        "visitor",
        "office_worker",
    }
    assert flows == cube._group_flows(off)
    for flow in flows:
        for season in ("regular", "summer", "ramadan"):
            assert group_count(warm, flow, season) == group_count(off, flow, season)
            for slot in range(48):
                assert cube.flow_state(
                    warm, flow, "weekday", season, slot
                ) == cube.flow_state(off, flow, "weekday", season, slot)
    assert (
        cube.schedule_state("outdoor_worker", "weekday", "summer", 24, warm.schedule)
        == "home"
    )
    assert (
        group_count(
            warm, next(f for f in flows if f.activity == "office_worker"), "summer"
        )
        == 360
    )
    assert (
        group_count(warm, next(f for f in flows if f.activity == "visitor"), "summer")
        == 240
    )


def test_day_shapes_are_distinct_and_friday_closes_last(tmp_path):
    days = {
        (category, day): ((2,) * 6 + (1,) * 18 if day == "friday" else (1,) * 24)
        for category in ("park", "retail")
        for day in ("monday", "friday", "saturday")
    }
    inputs = admit_inputs(_world(tmp_path, hours=days, indoor="retail"))
    # The Friday shape has mean one: 1.6 for six hours, 0.8 otherwise.
    # Heat covers twelve of the low-weight hours: weighted mean raw is 0.8.
    assert _shape(inputs, "park", "friday", "summer")[0] == 2
    assert _shape(inputs, "park", "weekday", "summer")[0] == Fraction(4, 3)
    for slot in range(48):
        start = inputs.schedule.friday_prayer_start
        if start <= slot * 30 < start + inputs.schedule.friday_closure_minutes:
            weights = cube._attractions(inputs, ZONE_A, slot, "friday", "summer")
            assert weights[CELL_A] == Fraction(1, 2)
            assert weights[CELL_B] == 0


def test_saturday_has_its_own_heat_and_both_halves_of_an_hour_move(tmp_path):
    days = {
        (category, day): ((5,) * 6 + (1,) * 18 if day == "saturday" else (1,) * 24)
        for category in ("park", "retail")
        for day in ("monday", "friday", "saturday")
    }
    inputs = admit_inputs(_world(tmp_path, hours=days, indoor="retail"))
    # The Saturday shape has mean one: 2.5 for six hours, 0.5 otherwise. The
    # hot hours hold 6 of 24 and lose half: the mean raw factor is 21/24 = 7/8,
    # so a cool hour gets 8/7 and a hot hour 4/7 of its own weight.
    assert _shape(inputs, "park", "saturday", "summer") == (
        (Fraction(20, 7),) * 6 + (Fraction(2, 7),) * 12 + (Fraction(4, 7),) * 6
    )
    # A flat weekday: 1440 trips, park 4/3 or 2/3 beside retail 1, so that every
    # half hour starts 35 trips when cool and 25 when hot: 24 * 35 + 24 * 25 = 1440.
    parts = cube.discretionary_slots(
        "resident_not_working",
        "weekday",
        "summer",
        Decimal(1440),
        inputs,
        apply_national=False,
    )
    assert parts == (Decimal(35),) * 12 + (Decimal(25),) * 24 + (Decimal(35),) * 12


@settings(max_examples=12, deadline=None)
@given(
    hours=st.lists(st.integers(min_value=1, max_value=20), min_size=24, max_size=24),
    threshold=st.sampled_from(["30", "35", "40"]),
    reduction=st.sampled_from(["0", "0.5", "0.8"]),
)
def test_generated_profiles_preserve_exact_total(
    tmp_path_factory, hours, threshold, reduction
):
    request = _world(
        tmp_path_factory.mktemp("generated-weather"),
        hours=tuple(hours),
        threshold=threshold,
        reduction=reduction,
    )
    inputs, off = admit_inputs(request), admit_inputs(_off(request))
    for day in ("weekday", "friday", "saturday"):
        assert sum(map(Fraction, _shape(inputs, "park", day, "summer"))) == sum(
            map(Fraction, _shape(off, "park", day, "summer"))
        )


def test_manifest_reduction_changes_result(tmp_path):
    request = _world(tmp_path, reduction="0.8")
    inputs = admit_inputs(request)
    shape = _shape(inputs, "park", "weekday", "summer")
    assert shape[14] == Fraction(1, 3)
    assert shape[2] == Fraction(5, 3)
    assert cube._timing_attraction(inputs, "weekday", 28, "summer") == Fraction(4, 3)


def test_missing_shape_refuses_by_name(tmp_path):
    inputs = admit_inputs(_off(_world(tmp_path)))
    inputs = replace(
        inputs,
        shapes={
            key: value
            for key, value in inputs.shapes.items()
            if key != ("park", "weekday", 0)
        },
    )
    with pytest.raises(MobilityRefusal, match=r"^missing_shape$"):
        cube._discretionary_shape(inputs, "park", "weekday", "regular", 0)


def test_weather_spec_of_another_cache_refused(tmp_path):
    request = _world(tmp_path / "one")
    other = _world(tmp_path / "two", reduction="0.8")
    request.calibration.shape_binding.weather_spec = (
        other.calibration.shape_binding.weather_spec
    )
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        admit_inputs(request)


def test_ramadan_daily_total_survives_heat_with_declared_evening_factor(tmp_path):
    request = _world(tmp_path, regular_hot=True)
    request = replace(
        request,
        calibration=replace(request.calibration, ramadan_evening_factor=Decimal("1.3")),
    )
    heated, off = admit_inputs(request), admit_inputs(_off(request))
    # A valid regular typical profile can contain hot hours. Ramadan takes
    # that profile, and the manifest's ordinary evening factor remains 1.3.
    # Exact shape mass is preserved even in the counterexample below.
    assert sum(map(Fraction, _shape(heated, "park", "weekday", "ramadan"))) == 24
    args = ("resident_not_working", "weekday", "ramadan", Decimal(1440))
    moved = cube.discretionary_slots(*args, heated, apply_national=False)
    plain = cube.discretionary_slots(*args, off, apply_national=False)
    assert sum(moved) == sum(plain)


@pytest.fixture(scope="module", params=["0", "0.5", "0.8"])
def ramadan_world(request, tmp_path_factory):
    return _world(
        tmp_path_factory.mktemp("ramadan"),
        reduction=request.param,
        regular_hot=True,
        hot_hours={12, 13, 14, 19, 20},
        hours=(2,) * 6 + (1,) * 18,
    )


def _factor(inputs, factor):
    return replace(
        inputs,
        calibration=replace(inputs.calibration, ramadan_evening_factor=Decimal(factor)),
    )


def test_ramadan_counterexample_has_hand_worked_total(tmp_path):
    request = _world(tmp_path, regular_hot=True)
    for selected in (request, _off(request)):
        parts = cube.discretionary_slots(
            "resident_not_working",
            "weekday",
            "ramadan",
            Decimal(1440),
            _factor(admit_inputs(selected), "1.3"),
            apply_national=False,
        )
        # Flat regular allocation: six evening slots of 30 trips, plus 30%.
        assert sum(parts) == Decimal(1494)


@pytest.mark.parametrize(
    "hot_hours",
    [{12, 13, 14}, {19, 20, 21}, {19}, set(range(24)), set()],
    ids=["noon", "evening", "part-evening", "all-day", "never"],
)
@pytest.mark.parametrize("reduction", ["0", "0.5", "0.8"])
def test_ramadan_sweep_total(tmp_path, hot_hours, reduction):
    request = _world(
        tmp_path,
        regular_hot=True,
        hot_hours=hot_hours,
        reduction=reduction,
        hours=(2,) * 6 + (1,) * 18,
        indoor="retail",
    )
    heated, off = admit_inputs(request), admit_inputs(_off(request))
    for factor in ("1.0", "1.3", "1.8"):
        for activity in (
            "resident_not_working",
            "student",
            "office_worker",
            "visitor",
            "shift_worker",
            "outdoor_worker",
        ):
            for day in ("weekday", "friday", "saturday"):
                for closed in (frozenset(), frozenset({0, 12, 24, 38, 43})):
                    for by_bus in (
                        (False, True)
                        if activity in cube.WORKER_ACTIVITIES
                        else (False,)
                    ):
                        args = (activity, day, "ramadan", Decimal(1440))
                        options = dict(
                            apply_national=False, closed=closed, by_bus=by_bus
                        )
                        moved = cube.discretionary_slots(
                            *args, _factor(heated, factor), **options
                        )
                        plain = cube.discretionary_slots(
                            *args, _factor(off, factor), **options
                        )
                        assert sum(moved) == sum(plain), (
                            factor,
                            activity,
                            day,
                            closed,
                            by_bus,
                        )
                        assert all(moved[slot] == 0 for slot in closed)


def test_ramadan_built_cube_flow_totals(ramadan_world):
    from eii_custodian.mobility.inputs import GroupFlow

    heated = admit_inputs(ramadan_world)
    off = admit_inputs(_off(ramadan_world))
    # One aggregate flow at a time keeps each activity and bus group observable.
    for factor in ("1.0", "1.3", "1.8"):
        for activity in (
            "resident_not_working",
            "student",
            "office_worker",
            "visitor",
            "shift_worker",
            "outdoor_worker",
        ):
            for family in (
                (False, True) if activity in cube.WORKER_ACTIVITIES else (True,)
            ):
                flow = GroupFlow(activity, ZONE_A, ZONE_A, Decimal(1440), family)
                totals = []
                for inputs in (heated, off):
                    inputs = replace(
                        _factor(inputs, factor), profiles=(("weekday", "ramadan"),)
                    )
                    presence, trips, _ = cube._half_hours(inputs, (flow,))
                    assert presence and trips
                    totals.append(
                        sum((Fraction(row.trips) for row in trips), Fraction(0))
                    )
                assert totals[0] == totals[1], (factor, activity, family)


def test_surplus_follows_moved_evening_weights_only(ramadan_world):
    from eii_custodian.mobility.splits import allocate

    heated = admit_inputs(ramadan_world)
    off = admit_inputs(_off(ramadan_world))
    args = ("resident_not_working", "weekday", "ramadan", Decimal(1440))
    base = cube.discretionary_slots(*args, _factor(heated, "1"), apply_national=False)
    raised = cube.discretionary_slots(
        *args, _factor(heated, "1.3"), apply_national=False
    )
    regular = cube.discretionary_slots(*args, _factor(off, "1"), apply_national=False)
    # Declared clock: 19:00 inclusive to 22:00 exclusive, all six half hours.
    evening = range(38, 44)
    surplus = sum(regular[slot] for slot in evening) * Decimal("0.3")
    quantum = Decimal(1).scaleb(min(-2, surplus.normalize().as_tuple().exponent))
    weights = tuple(
        (str(slot), cube._timing_attraction(heated, "weekday", slot, "ramadan"))
        for slot in evening
    )
    expected = dict(allocate(surplus, weights, quantum))
    for slot in range(48):
        assert raised[slot] - base[slot] == expected.get(str(slot), 0)
    assert sum(raised) - sum(base) == surplus


@pytest.mark.parametrize("rate,expected", [("0.23", "0.266"), ("0.17", "0.203")])
def test_surplus_keeps_sub_budget_quantum_remainder(tmp_path, rate, expected):
    inputs = admit_inputs(_world(tmp_path, regular_hot=True))
    inputs = replace(
        inputs,
        trip_rates={**inputs.trip_rates, "resident_not_working": Decimal(rate)},
    )
    args = ("resident_not_working", "weekday", "ramadan", Decimal(1))
    # Eleven eligible slots. With .23 trips: .03 at 0, .02 at the other ten;
    # six evening slots owe .036. With .17: .02 at the first six eligible
    # slots, .01 at the other five; evening owes .033. Both need .001 quanta;
    # the budget's .01 quantum would round one up and lose the other's rest.
    closed = frozenset(range(1, 38))
    off = replace(inputs, weather_shapes={})
    plain = cube.discretionary_slots(
        *args, _factor(off, "1.3"), apply_national=False, closed=closed
    )
    moved = cube.discretionary_slots(
        *args, _factor(inputs, "1.3"), apply_national=False, closed=closed
    )
    assert sum(plain) == Decimal(expected)
    assert sum(moved) == Decimal(expected)


def test_surplus_refuses_without_evening_room_and_neighbor_passes(tmp_path):
    inputs = _factor(
        admit_inputs(_world(tmp_path, regular_hot=True, indoor=None)), "1.3"
    )
    # Fault injection after admission: with admitted reductions below one,
    # positive shape support cannot disappear. Change only weather_shapes.
    absent = {
        key: Fraction(0) if 19 <= key[2] < 22 else value
        for key, value in inputs.weather_shapes.items()
    }
    args = ("resident_not_working", "weekday", "ramadan", Decimal(1440))
    with pytest.raises(MobilityRefusal, match=r"^discretionary_no_eligible_slot$"):
        cube.discretionary_slots(
            *args, replace(inputs, weather_shapes=absent), apply_national=False
        )
    adjacent = dict(absent)
    adjacent["weekday", "regular", 21] = Fraction(1)
    parts = cube.discretionary_slots(
        *args, replace(inputs, weather_shapes=adjacent), apply_national=False
    )
    assert sum(parts) == 1494
    # Zero surplus owes no evening room.
    assert (
        sum(
            cube.discretionary_slots(
                *args,
                _factor(replace(inputs, weather_shapes=absent), "1"),
                apply_national=False,
            )
        )
        == 1440
    )


def test_final_surplus_capacity_guard(tmp_path):
    inputs = _factor(admit_inputs(_world(tmp_path, regular_hot=True)), "1.8")
    # Leave a single evening half hour: base 0.5, plus 0.8*0.5, fits.
    closed = frozenset(set(range(48)) - {0, 43})
    args = ("resident_not_working", "weekday", "ramadan", Decimal(1))
    good = cube.discretionary_slots(*args, inputs, apply_national=False, closed=closed)
    assert good[43] <= 1
    # Only the trip rate changes; moved baseline alone still fits, final does not.
    bad = replace(
        inputs, trip_rates={**inputs.trip_rates, "resident_not_working": Decimal("1.3")}
    )
    with pytest.raises(MobilityRefusal, match=r"^invalid_probability$"):
        cube.discretionary_slots(*args, bad, apply_national=False, closed=closed)


def test_weather_off_ramadan_hand_values(tmp_path):
    inputs = _factor(admit_inputs(_off(_world(tmp_path))), "1.3")
    parts = cube.discretionary_slots(
        "resident_not_working",
        "weekday",
        "ramadan",
        Decimal(1440),
        inputs,
        apply_national=False,
    )
    expected = tuple(
        Decimal("39.000") if 38 <= slot < 44 else Decimal("30.00") for slot in range(48)
    )
    assert repr(parts).encode() == repr(expected).encode()
    assert sum(parts) == 1494


def test_non_ramadan_path_unchanged(ramadan_world):
    for selected in (ramadan_world, _off(ramadan_world)):
        inputs = admit_inputs(selected)
        for day in ("weekday", "friday", "saturday", "national_day", "match_day"):
            schedule_day = inputs.schedule_day(day)
            for season in ("regular", "summer"):
                args = ("resident_not_working", schedule_day, season, Decimal(1440))
                options = dict(apply_national=day == "national_day")
                first = cube.discretionary_slots(*args, _factor(inputs, "1"), **options)
                raised = cube.discretionary_slots(
                    *args, _factor(inputs, "1.8"), **options
                )
                assert repr(first).encode() == repr(raised).encode()


@pytest.mark.parametrize("kind", ["off", "zero", "cool", "all-hot"])
def test_unmoved_ramadan_keeps_every_bit(tmp_path, kind):
    request = _world(
        tmp_path,
        regular_hot=kind != "cool",
        reduction="0" if kind == "zero" else "0.5",
        hot_hours=range(24) if kind == "all-hot" else range(6, 18),
    )
    inputs = admit_inputs(_off(request) if kind == "off" else request)
    off = admit_inputs(_off(request))
    for factor in ("1.0", "1.3", "1.8"):
        args = ("resident_not_working", "weekday", "ramadan", Decimal("1.23"))
        first = cube.discretionary_slots(
            *args, _factor(inputs, factor), apply_national=False
        )
        plain = cube.discretionary_slots(
            *args, _factor(off, factor), apply_national=False
        )
        assert repr(first).encode() == repr(plain).encode()
        # 123 cents over 48 slots: .03 in the first 27 slots, .02 elsewhere.
        # The old evening multiply keeps the trailing zero for factor 1.0.
        evening_part = {"1.0": "0.020", "1.3": "0.026", "1.8": "0.036"}[factor]
        expected = tuple(
            Decimal(
                evening_part if 38 <= slot < 44 else "0.03" if slot < 27 else "0.02"
            )
            for slot in range(48)
        )
        assert repr(first).encode() == repr(expected).encode()


def test_exactly_half_hot_evening_total(ramadan_world):
    heated = admit_inputs(ramadan_world)
    off = admit_inputs(_off(ramadan_world))
    # The admitted late-boundary range includes 23:00. In this four-hour
    # evening, 19 and 20 are hot, 21 and 22 cool: exactly half is hot.
    heated = replace(heated, schedule=replace(heated.schedule, late_start=23 * 60))
    off = replace(off, schedule=replace(off.schedule, late_start=23 * 60))
    for factor in ("1.0", "1.3", "1.8"):
        for activity in (
            "resident_not_working",
            "student",
            "office_worker",
            "visitor",
            "shift_worker",
            "outdoor_worker",
        ):
            args = (activity, "weekday", "ramadan", Decimal(1440))
            for closed in (frozenset(), frozenset({39, 44})):
                options = dict(
                    apply_national=False,
                    closed=closed,
                    by_bus=activity in cube.WORKER_ACTIVITIES,
                )
                moved = cube.discretionary_slots(
                    *args, _factor(heated, factor), **options
                )
                plain = cube.discretionary_slots(*args, _factor(off, factor), **options)
                assert sum(moved) == sum(plain)
