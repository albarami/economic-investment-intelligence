"""Decision 0298 item 1: people of the sector other stay home in working hours."""

from collections import Counter
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest
from custodian.tests.mobility_fixtures import (
    CELL_A,
    CELL_B,
    CELL_C,
    FLOW_A,
    FLOW_B,
    FLOW_C,
    MANIFEST,
    SCORECARD,
    ZONE_A,
    ZONE_B,
    ZONE_C,
    clear_commute,
    every_trip,
    frame_cell,
    one_zone_request,
    request_for,
    stock,
    two_zone_request,
    with_shapes,
    write_events,
)
from custodian.tests.test_mobility_joined import _fingerprints, fingerprint_case
from custodian.tests.test_mobility_nobody_lost import _refusal
from custodian.tests.test_mobility_second_half import _activity_totals
from custodian.tests.visitor_fixtures import bound_month_shape
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.mobility import cube, home_zone, inputs
from eii_custodian.mobility.feed import _factors
from eii_custodian.mobility.home_zone import home_zone_state, hour_balance
from eii_custodian.mobility.models import (
    ACTIVITY_SEGMENTS,
    EXACT,
    CellWeight,
    HomeZoneCount,
    LabourPlacement,
    MobilityRefusal,
    PresenceRequest,
)
from eii_custodian.mobility.visitors import load_scorecard, season_factors
from eii_custodian.worldgen.residence.people import PeopleTable, ResidentCount
from eii_custodian.worldgen.zone_stock import (
    StockError,
    StockInputs,
    WorkerCount,
    balances,
    zone_stock,
)

FAMILY, LABOUR, INST = HOMES = ("family_housing", "labour_accommodation", "institution")
OFFICE, SHIFT, OUTDOOR = WORK = ("office_worker", "shift_worker", "outdoor_worker")
ZONES = (ZONE_A, ZONE_B, ZONE_C)
HOME = {ZONE_A: CELL_A, ZONE_B: CELL_B, ZONE_C: CELL_C}
JOB = {ZONE_A: 201, ZONE_B: 202, ZONE_C: 203}
FLOW = {ZONE_A: FLOW_A, ZONE_B: FLOW_B, ZONE_C: FLOW_C}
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
HALF_HOURS = [(day, season, slot) for day, season in PROFILES for slot in range(48)]
WAY, NINE, TEN = 13, 18, 20  # 06:30 09:00 10:00
AFTER, EVENING = 29, 40  # 14:30 20:00


def _town(directory, stocks, labour=(), kept=(), **rates):
    """Each zone has one cell for homes and one for jobs. Evenings go to zone B.

    Every trip rate is a multiple of 0.15 and work has no decay, so each
    evening share and each gravity flow is exact.
    """
    path = directory / "events.json"
    write_events(
        path,
        {day: [CELL_B] for day in ("national_day", "match_day", "ramadan_day")},
    )
    zones = tuple(row.zone for row in stocks)
    frame = tuple(
        frame_cell(cells[zone], FLOW[zone], zone)
        for zone in zones
        for cells in (HOME, JOB)
    )
    request = request_for(
        stocks, frame, zones, ((CELL_B, "retail", "1"),), events_path=path
    )
    exact = {
        "trip_rate_office": "1.5",
        "trip_rate_shift": "3",
        "trip_rate_outdoor": "0.75",
        "trip_rate_resident": "0.6",
        "trip_rate_student": "1.8",
        "trip_rate_visitor": "2.4",
        "saturday_factor": "1.5",
        "work_beta": "0",
        **rates,
    }
    return replace(
        request,
        labour=labour,
        home_zone=kept,
        calibration=replace(
            request.calibration, **{k: Decimal(v) for k, v in exact.items()}
        ),
        cell_weights=tuple(
            CellWeight(zone, cells[zone], kind, Decimal(1))
            for zone in zones
            for cells, kind in (
                (HOME, "residence"),
                (HOME, "lodging"),
                (JOB, "workplace"),
            )
        ),
    )


def _kept(*counts):
    """Rows for zone A family, labour, institution, then zone B and so on."""
    keys = [(zone, kind) for zone in ZONES for kind in HOMES]
    return tuple(
        HomeZoneCount(zone, kind, n)
        for (zone, kind), n in zip(keys, counts, strict=False)
    )


def test_rule_turns_work_and_travel_into_home(monkeypatch):
    schedule = inputs.load_schedule(MANIFEST)
    assert home_zone_state("weekday", "regular", TEN, schedule) == "home"
    assert "Decision 0298 item 1" in home_zone_state.__doc__
    seen = set()
    for day, season in PROFILES[:8]:
        for slot in range(48):
            office = cube.schedule_state(OFFICE, day, season, slot, schedule)
            seen.add(office)
            wanted = "home" if office in ("work", "travel") else office
            assert home_zone_state(day, season, slot, schedule) == wanted
    assert seen == {"home", "work", "travel"}

    # Any other state of the same schedule passes through unchanged.
    calls = []

    def other(*args):
        calls.append(args)
        return "elsewhere"

    monkeypatch.setattr(home_zone, "schedule_state", other)
    assert home_zone_state("friday", "summer", EVENING, schedule) == "elsewhere"
    assert calls == [(OFFICE, "friday", "summer", EVENING, schedule)]


def _by_zone(result, day, season, slot):
    zone_of = {cell: zone for cells in (HOME, JOB) for zone, cell in cells.items()}
    found = Counter()
    for row in result.half_hours:
        if (row.day_type, row.season, row.slot) == (day, season, slot):
            found[zone_of[row.cell]] += row.people
    return dict(found)


def test_t2_by_hand_at_home_and_no_work_trip(tmp_path):
    # Zone A: 200 of this group. Zone B: 100 of this group and 400 not working.
    request = _town(
        tmp_path,
        (
            stock(ZONE_A, "0", "0", "0", "0", "0"),
            stock(ZONE_B, "0", "400", "0", "0", "0"),
        ),
        kept=_kept(120, 60, 20, 40, 40, 20),
    )
    # Every place is busy from 19:00 to 22:00 alone, so the numbers stay round.
    busy = tuple(
        replace(row, weight=Decimal(int(19 <= row.hour < 22)))
        for row in request.calibration.shapes
    )
    request = with_shapes(request, busy)
    checked = inputs.admit_inputs(request)
    _, trips, every = every_trip(checked)
    # The only trips out are the evening ones, 19:00 to 22:00.
    assert {trip.slot for trip in trips} == set(range(38, 44))
    # With their ways back, the last at 22:00, these are all trips of a day
    # without an event: nobody has a way to work.
    ordinary = [t for t in every if t.day_type not in ("national_day", "match_day")]
    assert {trip.slot for trip in ordinary} == set(range(38, 45))

    result = cube.build_presence(request)
    assert not {row.cell for row in result.half_hours} & set(JOB.values())
    # One evening half hour: 1.5 / 6 = 1/4 of zone A's 200 leave for zone B,
    # times 1.2 on Friday and 1.3 in Ramadan.
    for day, season, left in (
        ("weekday", "regular", 50),
        ("friday", "regular", 60),
        ("weekday", "ramadan", 65),
    ):
        assert _by_zone(result, day, season, TEN) == {ZONE_A: 200, ZONE_B: 500}
        assert _by_zone(result, day, season, AFTER) == {ZONE_A: 200, ZONE_B: 500}
        assert _by_zone(result, day, season, EVENING) == {
            ZONE_A: 200 - left,
            ZONE_B: 500 + left,
        }
        evening = Counter()
        for trip in trips:
            if (trip.day_type, trip.season, trip.slot) == (day, season, EVENING):
                evening[trip.origin_zone] += trip.trips
        # Zone B: its 100 at the same share and a tenth of 400 at the same factor.
        assert evening == {
            ZONE_A: left,
            ZONE_B: Fraction(left, 2) + Fraction(left * 4, 5),
        }


def test_t2_no_margin_no_job_and_the_same_evening(tmp_path, monkeypatch):
    base = two_zone_request(tmp_path)
    asked = []
    real = cube.gravity

    def spy(origins, destinations, cost, beta):
        asked.append((dict(origins), dict(destinations)))
        return real(origins, destinations, cost, beta)

    monkeypatch.setattr(cube, "gravity", spy)
    before = cube._group_flows(inputs.admit_inputs(base))
    margins = list(asked)
    asked.clear()
    checked = inputs.admit_inputs(replace(base, home_zone=_kept(30, 20, 10)))
    after = cube._group_flows(checked)
    assert asked == margins
    assert after[: len(before)] == before
    assert [
        (f.activity, f.home_zone, f.job_zone, f.count) for f in after[len(before) :]
    ] == [
        (OFFICE, ZONE_A, ZONE_A, 30),
        (OFFICE, ZONE_A, ZONE_A, 10),
        (OFFICE, ZONE_A, ZONE_A, 20),
    ]
    assert checked.labour == base.labour

    # The same 40 people as placed office workers make the same free-time trips
    # in every half hour, where their bus may leave at 06:30. That way to work
    # is theirs alone. The published windows move it: see the large vehicles.
    stocks = (
        stock(ZONE_A, "0", "0", "0", "0", "0"),
        stock(ZONE_B, "0", "400", "0", "0", "0"),
    )
    evenings = []
    for request in (
        _town(tmp_path, stocks, kept=_kept(40)),
        _town(
            tmp_path,
            stocks,
            labour=(LabourPlacement(ZONE_A, ZONE_B, OFFICE, Decimal(40)),),
        ),
    ):
        checked = inputs.admit_inputs(clear_commute(request, tmp_path))
        _, _, trips = every_trip(checked)
        evenings.append(
            [
                t
                for t in trips
                if t.origin_zone == ZONE_A
                and t.season != "summer"
                and (t.day_type, t.season) != ("weekday", "ramadan")
                and t.slot != WAY
            ]
        )
        if request.home_zone:
            assert not [
                t
                for t in trips
                if t.origin_zone == ZONE_A
                and (t.day_type, t.season) == ("weekday", "regular")
                and WAY <= t.slot < 28
            ]
    assert evenings[0] and evenings[0] == evenings[1]
    # Saturday of Ramadan is compared too: nobody works then, so nothing differs.
    assert ("saturday", "ramadan") in {(t.day_type, t.season) for t in evenings[0]}


@pytest.mark.parametrize(
    ("day", "season", "clocks", "start", "end"),
    [
        ("weekday", "ramadan", {}, "09:00", "14:00"),
        ("weekday", "regular", {}, "07:00", "14:00"),
        ("weekday", "regular", {"afternoon_start": 13 * 60 + 30}, "07:00", "14:00"),
        ("weekday", "regular", {"morning_start": 8 * 60}, "07:00", "14:00"),
    ],
)
def test_nobody_leaves_home_in_government_hours(
    tmp_path, day, season, clocks, start, end
):
    """Document 05 section 12.5: 07:00 to 14:00, and 09:00 to 14:00 in Ramadan."""
    stocks = (
        stock(ZONE_A, "0", "0", "0", "0", "0"),
        stock(ZONE_B, "0", "400", "0", "0", "0"),
    )
    request = _town(tmp_path, stocks, kept=_kept(40))
    checked = inputs.admit_inputs(request)
    checked = replace(checked, schedule=replace(checked.schedule, **clocks))
    presence, _, trips = every_trip(checked)

    def slot(clock):
        hours, minutes = clock.split(":")
        return int(hours) * 2 + int(minutes) // 30

    closed = range(slot(start), slot(end))
    gone = Counter()
    for t in trips:
        if t.origin_zone == ZONE_A and (t.day_type, t.season) == (day, season):
            gone[t.slot] += t.trips
    assert not [s for s in closed if gone[s]]
    assert gone[slot(end)] > 0
    # The day keeps its whole budget; the evening of Ramadan adds its own trips.
    if season == "regular":
        assert sum(gone.values()) == 40 * Decimal("1.5")
    for s in closed:
        here = sum(
            people
            for (d, k, half, _, _, zone), people in presence.items()
            if (d, k, half, zone) == (day, season, s, ZONE_A)
        )
        assert here == 40


# Visitor factors (regular, summer) that end in a few decimals: 2025 has 258
# regular and 107 summer days, and the factors weigh to one over the year.
SEASONS = {"high": ("0.572", "2.032"), "low": ("1.2675", "0.355")}


def _seasons(name):
    regular, summer = map(Fraction, SEASONS[name])
    shares = [Fraction(0)] * 12
    shares[0], shares[6] = 258 * regular / 365, 107 * summer / 365
    shape = bound_month_shape(shares, MANIFEST)
    return season_factors(shape, MANIFEST, load_scorecard(SCORECARD)).decimal_factors


def _world(directory, n, absence="0.1", seasons="high"):
    """Every group. Each gravity activity has one origin and one destination."""
    office, shift, outdoor, rest, pupils, guests, *more = n
    fixed, kept = more[:3], more[3:]
    stocks = (
        replace(
            stock(ZONE_A, str(office), str(rest), "0", "0", "0"),
            jobs_outdoor=Decimal(outdoor),
        ),
        replace(
            stock(ZONE_B, "0", "0", str(pupils), "0", str(office)),
            family_shift=Decimal(shift),
        ),
        replace(
            stock(ZONE_C, "0", "0", "0", str(guests), "0"),
            family_outdoor=Decimal(outdoor),
            jobs_shift=Decimal(shift),
        ),
    )
    labour = tuple(
        LabourPlacement(home, job, activity, Decimal(count))
        for (home, job, activity), count in zip(
            (
                (ZONE_B, ZONE_C, OFFICE),
                (ZONE_C, ZONE_A, SHIFT),
                (ZONE_A, ZONE_B, OUTDOOR),
            ),
            fixed,
            strict=True,
        )
    )
    request = _town(
        directory, stocks, labour, _kept(*kept), summer_resident_absence=absence
    )
    return replace(request, visitor_seasons=_seasons(seasons))


def _handed(request, season, seasons):
    """The test's own count of each handed group in one season."""
    here = 1 - Fraction(request.calibration.summer_resident_absence)
    if season != "summer":
        here = Fraction(1)
    regular, summer = map(Fraction, SEASONS[seasons])
    factor = summer if season == "summer" else regular
    groups = Counter()
    for row in request.stocks:
        groups["gravity", OFFICE] += here * Fraction(row.family_office)
        groups["gravity", SHIFT] += here * Fraction(row.family_shift)
        groups["gravity", OUTDOOR] += here * Fraction(row.family_outdoor)
        groups["stock", "resident_not_working"] += here * Fraction(
            row.family_not_working
        )
        groups["stock", "student"] += here * Fraction(row.family_student)
        groups["stock", "visitor"] += factor * Fraction(row.visitors)
    for row in request.labour:
        groups["placed", row.activity] += Fraction(row.count)
    for row in request.home_zone:
        share = 1 if row.housing == "labour_accommodation" else here
        groups["home", row.home_zone] += share * row.people
    return groups


# Where each working group of _world stands at 09:00 on a weekday.
AT_NINE = {
    ("gravity", OFFICE): (JOB[ZONE_B], OFFICE),
    ("gravity", SHIFT): (JOB[ZONE_C], SHIFT),
    ("gravity", OUTDOOR): (JOB[ZONE_A], OUTDOOR),
    ("placed", OFFICE): (JOB[ZONE_C], OFFICE),
    ("placed", SHIFT): (JOB[ZONE_A], SHIFT),
    ("placed", OUTDOOR): (JOB[ZONE_B], OUTDOOR),
    **{("home", zone): (HOME[zone], OFFICE) for zone in ZONES},
}


def _adds_up(request: PresenceRequest, seasons: str) -> None:
    result = cube.build_presence(request)
    placed, cells = {}, {}
    for row in result.half_hours:
        key = (row.day_type, row.season, row.slot, row.activity)
        placed[key] = placed.get(key, 0) + Fraction(row.people)
        if row.slot == NINE and row.activity in WORK:
            cells[row.day_type, row.season, row.cell, row.activity] = Fraction(
                row.people
            )
    assert {(day, season, slot) for day, season, slot, _ in placed} == set(HALF_HOURS)

    totals = {}
    for day, season in PROFILES:
        groups = _handed(request, season, seasons)
        totals[day, season] = sum(groups.values())
        wanted = Counter()
        for (kind, name), people in groups.items():
            wanted[OFFICE if kind == "home" else name] += people
        for slot in range(48):
            for activity in ACTIVITY_SEGMENTS:
                assert placed.get((day, season, slot, activity), 0) == wanted[activity]
        if day in ("weekday", "match_day"):
            seen = {
                (c, a): p
                for (d, s, c, a), p in cells.items()
                if (d, s) == (day, season)
            }
            assert seen == {
                AT_NINE[g]: p for g, p in groups.items() if g in AT_NINE and p
            }

    pairs = hour_balance(inputs.admit_inputs(request), result.half_hours)
    assert [(p.day_type, p.season, p.slot) for p in pairs] == HALF_HOURS
    for pair in pairs:
        assert (
            Fraction(pair.placed)
            == Fraction(pair.handed)
            == totals[pair.day_type, pair.season]
        )


EXAMPLE = (300, 200, 100, 150, 120, 90, 50, 40, 30, 70, 60, 20, 10, 80, 5, 0, 15, 25)


def test_t3_every_half_hour_adds_up(tmp_path):
    @settings(deadline=None, max_examples=4)
    @given(
        n=st.lists(st.integers(0, 500), min_size=18, max_size=18),
        absence=st.sampled_from(("0", "0.1", "0.25")),
        seasons=st.sampled_from(sorted(SEASONS)),
    )
    @example(n=list(EXAMPLE), absence="0.1", seasons="high")
    @example(n=list(EXAMPLE), absence="0.25", seasons="low")
    def check(n, absence, seasons):
        n = [
            # Whole hundreds, which the gravity step returns without rounding.
            *(100 * (1 + count % 8) for count in n[:3]),
            # Enough people for the events, and some of this group in each home.
            *(count + 60 for count in n[3:6]),
            *n[6:9],
            *(count + 1 for count in n[9:]),
        ]
        _adds_up(_world(tmp_path, n, absence, seasons), seasons)

    check()


def _crowd(directory):
    """4000 gravity office workers: one person is inside their 0.1% allowance."""
    request = one_zone_request(directory)
    return replace(
        request,
        stocks=(
            replace(
                request.stocks[0],
                family_office=Decimal(4000),
                jobs_office=Decimal(4000),
            ),
        ),
        labour=(LabourPlacement(ZONE_A, ZONE_A, OFFICE, Decimal(100)),),
        home_zone=_kept(10, 10, 10),
    )


def _shift_people(monkeypatch, source, target=None):
    """Take one person from one office flow, and perhaps give it to another."""
    make = cube._group_flows

    def altered(checked):
        rows = list(make(checked))
        for (family, bound), change in (
            ((source, -1), (target, 1)) if target else ((source, -1),)
        ):
            found = [
                i
                for i, row in enumerate(rows)
                if (row.activity, row.family, getattr(row, "home_bound", False))
                == (OFFICE, family, bound)
            ]
            assert found, "no such office flow"
            index = found[0]
            rows[index] = replace(rows[index], count=rows[index].count + change)
        return tuple(rows)

    monkeypatch.setattr(cube, "_group_flows", altered)


GRAVITY, PLACED, HOME_FAMILY, HOME_LABOUR = (
    (True, False),
    (False, False),
    (True, True),
    (False, True),
)


@pytest.mark.parametrize(
    ("source", "target"),
    [
        (HOME_FAMILY, None),
        (HOME_LABOUR, None),
        (HOME_FAMILY, GRAVITY),
        (GRAVITY, HOME_FAMILY),
        (HOME_LABOUR, PLACED),
        (PLACED, HOME_LABOUR),
    ],
)
def test_one_person_lost_is_refused(tmp_path, monkeypatch, source, target):
    request = _crowd(tmp_path)
    checked = inputs.admit_inputs(request)
    cube._check_people(checked, cube._group_flows(checked))
    _shift_people(monkeypatch, source, target)
    with pytest.raises(MobilityRefusal, match=r"^people_lost$"):
        cube._check_people(checked, cube._group_flows(checked))


def test_activities_without_people_knows_them(tmp_path):
    request = _town(
        tmp_path,
        (
            stock(ZONE_A, "0", "200", "0", "0", "0"),
            stock(ZONE_B, "0", "0", "0", "0", "0"),
        ),
    )
    empty = inputs.admit_inputs(replace(request, home_zone=_kept(0)))
    assert OFFICE in cube.activities_without_people(empty)
    request = replace(request, home_zone=_kept(0, 7))
    assert OFFICE not in cube.activities_without_people(inputs.admit_inputs(request))
    # The only office workers of the request are computed on the event days too.
    result = cube.build_presence(request)
    assert result.event_grid["match_day", OFFICE, TEN] == 7


def test_result_names_the_whole_number_once(tmp_path):
    result = cube.build_presence(_world(tmp_path, EXAMPLE))
    assert type(result.home_zone_people) is int
    assert result.home_zone_people == 285
    # The default printed form holds the type and an address only.
    assert repr(result) == str(result) == object.__repr__(result)
    assert [k for k, v in vars(result).items() if v == 285] == ["home_zone_people"]


def test_order_of_rows_changes_nothing(tmp_path):
    request = _world(tmp_path, EXAMPLE)
    turned = replace(request, home_zone=request.home_zone[::-1])
    one, two = inputs.admit_inputs(request), inputs.admit_inputs(turned)
    assert one.home_zone == two.home_zone
    assert cube._half_hours(one, cube._group_flows(one)) == cube._half_hours(
        two, cube._group_flows(two)
    )


@pytest.mark.parametrize("published", [False, True])
def test_t4_stored_digests_hold_without_these_people(tmp_path, published):
    request, expected = fingerprint_case(tmp_path, "fixture-seed", "A", published)
    assert _fingerprints(request, tmp_path) == expected


GOOD = HomeZoneCount(ZONE_A, FAMILY, 4321)


@pytest.mark.parametrize(
    ("rows", "reason"),
    [
        pytest.param((replace(GOOD, people=-4321),), "negative_count", id="negative"),
        pytest.param(
            (replace(GOOD, home_zone="zone-hidden"),), "outside_frame", id="zone"
        ),
        pytest.param(
            (replace(GOOD, housing="hidden-home"),), "unknown_enum", id="kind"
        ),
        pytest.param((GOOD, replace(GOOD, people=8765)), "repeated_row", id="twice"),
        pytest.param((replace(GOOD, people=10**12),), "negative_count", id="limit"),
        pytest.param(
            (replace(GOOD, people=Decimal(4321)),), "input_shape", id="decimal"
        ),
        pytest.param((replace(GOOD, people=True),), "input_shape", id="truth"),
        pytest.param([GOOD], "input_shape", id="list"),
        pytest.param(((ZONE_A, FAMILY, 4321),), "person_row", id="row"),
    ],
)
def test_t5_refusal_names_no_input(tmp_path, rows, reason):
    request = one_zone_request(tmp_path)
    assert inputs.admit_inputs(replace(request, home_zone=(GOOD,))).home_zone == (GOOD,)
    with pytest.raises(MobilityRefusal) as caught:
        inputs.admit_inputs(replace(request, home_zone=rows))
    error = caught.value
    shown = " ".join(
        map(
            str,
            (
                error,
                repr(error),
                error.args,
                vars(error),
                error.__cause__,
                error.__context__,
                getattr(error, "__notes__", ""),
            ),
        )
    )
    for hidden in (ZONE_A, FAMILY, "hidden", "4321", "8765", str(10**12)):
        assert hidden not in shown
    _refusal(replace(request, home_zone=rows), reason, door=True)


def _table(*rows):
    return PeopleTable(
        tuple(
            ResidentCount(zone, kind, "employed", code, sector, n)
            if sector
            else ResidentCount(zone, kind, "not_employed_or_student", None, None, n)
            for zone, kind, code, sector, n in rows
        ),
        None,
    )


def _stocked(table, workers=()):
    return zone_stock(
        StockInputs(
            zones=(ZONE_A, ZONE_B),
            table=table,
            workers=workers,
            visitors={ZONE_A: 0, ZONE_B: 50},
            activities={("1", "J"): OFFICE},
        )
    )


def test_t6_hand_over_counts_each_person_once(tmp_path):
    table = _table(
        (ZONE_A, FAMILY, "0", "other", 60),
        (ZONE_A, FAMILY, "2", "other", 40),
        (ZONE_A, LABOUR, "8", "other", 30),
        (ZONE_B, INST, "1", "other", 50),
        (ZONE_B, FAMILY, "0", "other", 0),
        (ZONE_B, FAMILY, "1", "private", 220),
        (ZONE_A, FAMILY, None, None, 200),
    )
    stocked = _stocked(table, (WorkerCount(ZONE_B, FAMILY, ZONE_A, "1", "J", 200),))
    assert [(r.zone, r.housing, r.reason, r.people) for r in stocked.remainder] == [
        (ZONE_B, FAMILY, "private_without_record", 20)
    ]
    assert stocked.home_zone == (
        HomeZoneCount(ZONE_A, FAMILY, 100),
        HomeZoneCount(ZONE_A, LABOUR, 30),
        HomeZoneCount(ZONE_B, INST, 50),
    )
    pairs = balances(stocked, table)
    assert len(pairs) == 6 and all(p.observed == p.expected for p in pairs)
    lost = balances(replace(stocked, home_zone=()), table)
    assert sum(p.expected - p.observed for p in lost) == 180

    request = _town(tmp_path, stocked.stocks, stocked.labour, stocked.home_zone)
    result = cube.build_presence(request)
    assert result.home_zone_people == 180
    totals = _activity_totals(result)
    for day, season, slot in HALF_HOURS:
        # 200 private office workers, 150 in homes with absence, 30 without.
        wanted = Fraction(350 * 9, 10) + 30 if season == "summer" else 380
        assert totals[day, season, slot, OFFICE] == wanted
    at_ten = {
        row.cell: row.people
        for row in result.half_hours
        if (row.day_type, row.season, row.slot, row.activity)
        == ("weekday", "regular", TEN, OFFICE)
    }
    assert at_ten == {JOB[ZONE_A]: 200, CELL_A: 130, CELL_B: 50}


def test_t6_hand_over_keeps_the_storage_bound():
    table = _table((ZONE_A, FAMILY, "0", "other", 10**12))
    with pytest.raises(StockError, match=r"^stock_limit$"):
        _stocked(table)


@pytest.mark.parametrize("change", [-1, 1])
@pytest.mark.parametrize(
    "where", [("weekday", "summer", TEN), ("match_day", "regular", EVENING)]
)
def test_t7_balance_sees_one_person(tmp_path, change, where):
    request = _world(tmp_path, EXAMPLE)
    checked = inputs.admit_inputs(request)
    rows = list(cube.build_presence(request).half_hours)
    whole = hour_balance(checked, tuple(rows))
    assert len(whole) == 480
    assert all(pair.placed == pair.handed for pair in whole)
    index = next(
        i for i, r in enumerate(rows) if (r.day_type, r.season, r.slot) == where
    )
    rows[index] = replace(rows[index], people=rows[index].people + change)
    moved = [
        (pair.day_type, pair.season, pair.slot, pair.placed - pair.handed)
        for pair in hour_balance(checked, tuple(rows))
        if pair.placed != pair.handed
    ]
    assert moved == [(*where, change)]


def _half_hours_changed(monkeypatch, change):
    """The whole build runs; only its finished half hours are changed."""
    projected = cube._project

    def changed(*given):
        result = projected(*given)
        result.half_hours = tuple(change(list(result.half_hours)))
        return result

    monkeypatch.setattr(cube, "_project", changed)


def _last(rows, season, activity):
    return max(
        i
        for i, row in enumerate(rows)
        if (row.season, row.slot, row.activity) == (season, 47, activity)
    )


@pytest.mark.parametrize("season", ["regular", "summer", "ramadan"])
@pytest.mark.parametrize("activity", [OFFICE, "student", "visitor"])
@pytest.mark.parametrize("delta", ["-1", "1", "1E-15"])
def test_t8_nobody_is_lost_between_the_flows_and_the_half_hours(
    tmp_path, monkeypatch, season, activity, delta
):
    """4,000 gravity workers have a tolerance before the placement, not in it."""

    def one(rows):
        i = _last(rows, season, activity)
        rows[i] = replace(rows[i], people=EXACT.add(rows[i].people, Decimal(delta)))
        return rows

    _half_hours_changed(monkeypatch, one)
    with pytest.raises(MobilityRefusal, match=r"^half_hour_people_lost$"):
        cube.build_presence(_crowd(tmp_path))


def test_t8_a_person_who_changes_the_group_is_lost(tmp_path, monkeypatch):
    def moved(rows):
        for activity, step in (("student", -1), (OFFICE, 1)):
            i = _last(rows, "regular", activity)
            rows[i] = replace(rows[i], people=rows[i].people + step)
        return rows

    _half_hours_changed(monkeypatch, moved)
    with pytest.raises(MobilityRefusal, match=r"^half_hour_people_lost$"):
        cube.build_presence(_crowd(tmp_path))


@pytest.mark.parametrize(
    "other", [{"slot": 48}, {"season": "spring"}, {"activity": "tourist"}]
)
def test_t8_a_half_hour_that_nobody_asked_for_refuses(tmp_path, monkeypatch, other):
    _half_hours_changed(monkeypatch, lambda rows: [*rows, replace(rows[0], **other)])
    with pytest.raises(MobilityRefusal, match=r"^half_hour_people_lost$"):
        cube.build_presence(_crowd(tmp_path))


def _thirds(directory):
    """200 students live in three equal cells, so a share has no last digit."""
    request = _town(
        directory,
        (
            stock(ZONE_A, "0", "0", "200", "0", "0"),
            stock(ZONE_B, "0", "0", "0", "0", "0"),
        ),
    )
    third = JOB[ZONE_C]
    return replace(
        request,
        frame=(*request.frame, frame_cell(third, FLOW_A, ZONE_A)),
        cell_weights=(
            *request.cell_weights,
            CellWeight(ZONE_A, JOB[ZONE_A], "residence", Decimal(1)),
            CellWeight(ZONE_A, third, "residence", Decimal(1)),
        ),
    )


def test_t8_a_right_build_that_rounds_is_taken(tmp_path, monkeypatch):
    """The difference is there, it is rounding, and a thousand times it is not."""
    request = _thirds(tmp_path)
    pairs = hour_balance(
        inputs.admit_inputs(request), cube.build_presence(request).half_hours
    )
    worst = max(abs(EXACT.subtract(p.placed, p.handed)) for p in pairs)
    assert 0 < worst < Decimal("1E-24")

    def more(rows):
        i = _last(rows, "regular", "student")
        rows[i] = replace(rows[i], people=EXACT.add(rows[i].people, 1000 * worst))
        return rows

    _half_hours_changed(monkeypatch, more)
    with pytest.raises(MobilityRefusal, match=r"^half_hour_people_lost$"):
        cube.build_presence(request)


def test_feed_counts_them_among_the_residents_of_their_zone(tmp_path):
    # Nobody else lives in zone A, and its people still reach the feed.
    stocks = (
        stock(ZONE_A, "0", "0", "0", "0", "0"),
        stock(ZONE_B, "0", "2000", "0", "0", "0"),
    )
    request = _town(tmp_path, stocks, kept=_kept(3000, 1000))
    twin = _town(tmp_path, (stock(ZONE_A, "0", "4000", "0", "0", "0"), stocks[1]))
    assert _factors(inputs.admit_inputs(request)) == _factors(inputs.admit_inputs(twin))
    result = cube.build_presence(request)
    assert any(
        row.cell == CELL_A and row.segment == "worker" for row in result.presence
    )
