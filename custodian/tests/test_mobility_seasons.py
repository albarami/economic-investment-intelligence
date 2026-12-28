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
from hypothesis import example, given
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


def test_each_half_hour_conserves_the_scaled_visitors_by_origin(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    frame = (*request.frame, frame_cell(CELL_C, FLOW_A, ZONE_A))
    base = replace(request, frame=frame, cell_weights=cell_weights(frame))
    flat = admit_inputs(base)
    # Only visitor numbers vary. Keep the entire unscaled nonvisitor
    # placement as the control for every draw.
    ordinary, _, _ = _half_hours(flat, _group_flows(flat))
    control = _nonvisitors(ordinary)
    baseline = _totals(control)

    @given(first=st.integers(0, 5000), second=st.integers(0, 5000), bound=_seasons())
    @example(first=4000, second=2701, bound=bound_seasons(summer=Fraction(2)))
    @example(first=0, second=17, bound=bound_seasons(regular=Fraction(3)))
    @example(first=56, second=490, bound=bound_seasons(summer=Fraction(56)))
    def check(first: int, second: int, bound: BoundSeasons) -> None:
        stocks = (
            replace(base.stocks[0], visitors=Decimal(first)),
            replace(base.stocks[1], visitors=Decimal(second)),
        )
        scaled = admit_inputs(replace(base, stocks=stocks, visitor_seasons=bound))
        flows = _group_flows(scaled)
        placed, _, _ = _half_hours(scaled, flows)
        # Event attendance can redistribute residents among cells. Before
        # that move every resident and worker must still be in the same cell.
        assert _nonvisitors(placed) == control
        expected = baseline.copy()
        factors = {row.season: Fraction(row.factor) for row in bound}
        for day, season in flat.profiles:
            for stock in stocks:
                count = Fraction(stock.visitors) * factors[season]
                if count:
                    for slot in range(HALF_HOURS):
                        expected[day, season, slot, "visitor", stock.zone] = count
        for totals in (_totals(placed), _totals(relocate(scaled, placed, flows))):
            assert totals.keys() == expected.keys()
            for key, people in expected.items():
                assert totals[key] == people, key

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
        assert visitors[slot, CELL_B if attending else CELL_A] == event.attendance
        assert (slot, CELL_A if attending else CELL_B) not in visitors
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
    if not weight:
        assert all(amount == 0 for amount in to_last)
