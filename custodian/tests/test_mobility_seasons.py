"""Visitor stocks by home zone, before the feed combines origins."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import (
    CELL_A,
    CELL_B,
    CELL_C,
    FLOW_A,
    FLOW_B,
    ZONE_A,
    bound_seasons,
    cell_weights,
    frame_cell,
    two_zone_request,
)
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.mobility.cube import (
    SlotKey,
    _group_flows,
    _half_hours,
    build_presence,
)
from eii_custodian.mobility.events import relocate
from eii_custodian.mobility.inputs import admit_inputs
from eii_custodian.mobility.models import (
    HALF_HOURS,
    BoundSeasons,
    EventNumbers,
    MobilityRefusal,
    PresenceRequest,
    ZoneStock,
)


def _totals(
    presence: dict[SlotKey, Decimal],
) -> dict[tuple[str, str, int, str, str], Fraction]:
    """Sum across cells without rounding away a lost fraction of a person."""
    totals: dict[tuple[str, str, int, str, str], Fraction] = {}
    for (day, season, slot, activity, _cell, zone), people in presence.items():
        assert people >= 0
        key = (day, season, slot, activity, zone)
        value = Fraction(people)
        totals[key] = totals[key] + value if key in totals else value
    return totals


def _nonvisitors(presence: dict[SlotKey, Decimal]) -> dict[SlotKey, Decimal]:
    return {key: value for key, value in presence.items() if key[3] != "visitor"}


@st.composite
def _seasons(draw: st.DrawFn) -> BoundSeasons:
    weight = Fraction(draw(st.integers(2, 100)))
    if draw(st.booleans()):
        return bound_seasons(summer=weight)
    return bound_seasons(regular=weight)


def _base(tmp_path: Path) -> PresenceRequest:
    request = two_zone_request(tmp_path)
    frame = (*request.frame, frame_cell(CELL_C, FLOW_A, ZONE_A))
    return replace(request, frame=frame, cell_weights=cell_weights(frame))


def _visitors(base: PresenceRequest, first: int, second: int) -> tuple[ZoneStock, ...]:
    return (
        replace(base.stocks[0], visitors=Decimal(first)),
        replace(base.stocks[1], visitors=Decimal(second)),
    )


def _expected(
    baseline: dict[tuple[str, str, int, str, str], Fraction],
    profiles: tuple[tuple[str, str], ...],
    stocks: tuple[ZoneStock, ...],
    bound: BoundSeasons,
) -> dict[tuple[str, str, int, str, str], Fraction]:
    """The control, with each origin's visitors times the factor of the season."""
    expected = {
        key: people for key, people in baseline.items() if (key[0], key[1]) in profiles
    }
    factors = {row.season: Fraction(row.factor) for row in bound}
    for day, season in profiles:
        for stock in stocks:
            count = Fraction(stock.visitors) * factors[season]
            if count:
                for slot in range(HALF_HOURS):
                    expected[day, season, slot, "visitor", stock.zone] = count
    return expected


def _same(
    totals: dict[tuple[str, str, int, str, str], Fraction],
    expected: dict[tuple[str, str, int, str, str], Fraction],
) -> None:
    assert totals.keys() == expected.keys()
    for key, people in expected.items():
        assert totals[key] == people, key


@pytest.mark.parametrize(
    ("first", "second", "regular", "summer"),
    [(4000, 2701, 1, 2), (0, 17, 3, 1), (56, 490, 1, 56)],
)
def test_an_admitted_season_conserves_the_scaled_visitors_by_origin(
    tmp_path: Path, first: int, second: int, regular: int, summer: int
) -> None:
    """The whole way, from the request with its files to the moved event days."""
    base = _base(tmp_path)
    flat = admit_inputs(base)
    ordinary, _, _ = _half_hours(flat, _group_flows(flat))
    control = _nonvisitors(ordinary)
    bound = bound_seasons(regular=Fraction(regular), summer=Fraction(summer))
    stocks = _visitors(base, first, second)
    scaled = admit_inputs(replace(base, stocks=stocks, visitor_seasons=bound))
    flows = _group_flows(scaled)
    placed, _, _ = _half_hours(scaled, flows)
    assert _nonvisitors(placed) == control
    expected = _expected(_totals(control), flat.profiles, stocks, bound)
    _same(_totals(placed), expected)
    _same(_totals(relocate(scaled, placed, flows)), expected)


# The drawn cases start from inputs that are admitted already: reading the files
# again for each draw is slow and asks nothing more. They stand beside files, so
# no draw has a limit of time.


def test_each_half_hour_conserves_the_scaled_visitors_by_origin(tmp_path: Path) -> None:
    base = _base(tmp_path)
    flat = admit_inputs(base)
    # Only visitor numbers vary. Keep the entire unscaled nonvisitor
    # placement as the control for every draw.
    ordinary, _, _ = _half_hours(flat, _group_flows(flat))
    control = _nonvisitors(ordinary)
    baseline = _totals(control)

    # One draw holds every fourth profile; the four parts together are all of them.
    @settings(deadline=None)
    @given(
        first=st.integers(0, 5000),
        second=st.integers(0, 5000),
        bound=_seasons(),
        part=st.integers(0, 3),
    )
    @example(first=4000, second=2701, bound=bound_seasons(summer=Fraction(2)), part=0)
    @example(first=4000, second=2701, bound=bound_seasons(summer=Fraction(2)), part=1)
    @example(first=4000, second=2701, bound=bound_seasons(summer=Fraction(2)), part=2)
    @example(first=4000, second=2701, bound=bound_seasons(summer=Fraction(2)), part=3)
    def check(first: int, second: int, bound: BoundSeasons, part: int) -> None:
        profiles = flat.profiles[part::4]
        stocks = _visitors(base, first, second)
        factors = {row.season: row.factor for row in bound}
        scaled = replace(
            flat, stocks=stocks, visitor_seasons=factors, profiles=profiles
        )
        placed, _, _ = _half_hours(scaled, _group_flows(scaled))
        # Event attendance can redistribute residents among cells. Before
        # that move every resident and worker must still be in the same cell.
        assert _nonvisitors(placed) == {
            key: people
            for key, people in control.items()
            if (key[0], key[1]) in profiles
        }
        _same(_totals(placed), _expected(baseline, profiles, stocks, bound))

    check()


def test_an_event_day_conserves_the_scaled_visitors_by_origin(tmp_path: Path) -> None:
    """Only the two event days move people, so the drawn cases hold these alone."""
    base = _base(tmp_path)
    admitted = admit_inputs(base)
    events = tuple(
        item for item in admitted.profiles if item[0] in {"national_day", "match_day"}
    )
    assert len(events) == 2
    flat = replace(admitted, profiles=events)
    ordinary, _, _ = _half_hours(flat, _group_flows(flat))
    baseline = _totals(_nonvisitors(ordinary))

    @settings(deadline=None)
    @given(first=st.integers(0, 5000), second=st.integers(0, 5000), bound=_seasons())
    def check(first: int, second: int, bound: BoundSeasons) -> None:
        stocks = _visitors(base, first, second)
        factors = {row.season: row.factor for row in bound}
        scaled = replace(flat, stocks=stocks, visitor_seasons=factors)
        flows = _group_flows(scaled)
        placed, _, _ = _half_hours(scaled, flows)
        _same(
            _totals(relocate(scaled, placed, flows)),
            _expected(baseline, events, stocks, bound),
        )

    check()


def test_event_attendance_is_limited_by_the_regular_stock(tmp_path: Path) -> None:
    """Only visitors can move here. They lodge in A and attend in B."""
    request = two_zone_request(tmp_path)
    stocks = tuple(
        replace(
            stock,
            family_not_working=Decimal(0),
            family_student=Decimal(0),
            visitors=Decimal(100 if stock.zone == ZONE_A else 0),
        )
        for stock in request.stocks
    )
    event = EventNumbers(Decimal(125), 10, 14, 0, 0)
    base = replace(
        request, stocks=stocks, events={**request.events, "national_day": event}
    )
    with pytest.raises(MobilityRefusal, match=r"^impossible_margin$"):
        build_presence(base)
    bound = bound_seasons(regular=Fraction(92), summer=Fraction(19))
    larger = replace(base, visitor_seasons=bound)
    result = build_presence(larger)
    visitors = {
        (row.slot, row.cell): row.people
        for row in result.half_hours
        if row.day_type == "national_day" and row.activity == "visitor"
    }
    for slot in range(event.start_slot - 1, event.end_slot + 1):
        attending = event.start_slot <= slot < event.end_slot
        # Daytime free-time presence precedes the unchanged whole-step event move.
        expected = (
            {
                CELL_A: Decimal("2.2499846289256E-13"),
                CELL_B: Decimal("124.99999999999977500153710744"),
            }
            if attending
            else {
                CELL_A: Decimal("124.58140143708722499846289256"),
                CELL_B: Decimal("0.41859856291277500153710744"),
            }
        )
        assert sum(map(Fraction, expected.values())) == 125
        assert {
            cell: people for (at, cell), people in visitors.items() if at == slot
        } == expected
    excess = replace(event, attendance=event.attendance + 1)
    with pytest.raises(MobilityRefusal, match=r"^impossible_margin$"):
        build_presence(
            replace(larger, events={**larger.events, "national_day": excess})
        )


@pytest.mark.parametrize("weight", [Decimal(0), Decimal("1E-60")])
def test_scaled_visitor_remainders_stay_nonnegative(
    tmp_path: Path, weight: Decimal
) -> None:
    request = two_zone_request(tmp_path)
    first, last = request.calibration.attraction
    calibration = replace(
        request.calibration, attraction=(first, replace(last, weight=weight))
    )
    inputs = admit_inputs(
        replace(
            request,
            calibration=calibration,
            visitor_seasons=bound_seasons(regular=Fraction(3)),
        )
    )
    flat = admit_inputs(replace(request, calibration=calibration))
    if not weight:
        # The open group has a level but no attractive cell during Friday closure.
        for checked in (flat, inputs):
            with pytest.raises(MobilityRefusal, match=r"^impossible_margin$"):
                _half_hours(checked, _group_flows(checked))
        return
    ordinary, _, _ = _half_hours(flat, _group_flows(flat))
    flows = _group_flows(inputs)
    whole, _, _ = _half_hours(inputs, flows)
    assert _nonvisitors(whole) == _nonvisitors(ordinary)
    visitors = tuple(flow for flow in flows if flow.activity == "visitor")
    placed, trips, _ = _half_hours(inputs, visitors)
    assert placed == {k: v for k, v in whole.items() if k[3] == "visitor"}
    assert all(people >= 0 for people in placed.values())
    assert any(trip.visitor and trip.trips > 0 for trip in trips)
    to_last = [
        trip.trips for trip in trips if trip.visitor and trip.destination_flow == FLOW_B
    ]
    assert all(amount >= 0 for amount in to_last)
