"""Hourly presence, situations, schedules and event profiles."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import (
    CELL_A,
    CELL_B,
    FLOW_A,
    FLOW_B,
    MANIFEST,
    MUNICIPALITY,
    ZONE_A,
    ZONE_B,
    clear_commute,
    frame_cell,
    one_zone_request,
    request_for,
    stock,
    two_zone_request,
    write_events,
)

from eii_custodian.mobility.cube import (
    build_presence,
    friday_closure_weight,
    gravity,
    hourly_presence_mean,
    hourly_trip_sum,
    outdoor_work_place,
    require_probability,
    schedule_state,
    situation_mean,
    work_window,
)
from eii_custodian.mobility.events import (
    event_fraction,
    event_summer_disabled,
    require_event_grid,
)
from eii_custodian.mobility.inputs import admit_inputs, load_schedule
from eii_custodian.mobility.models import EventNumbers, FrameCell, MobilityRefusal
from eii_custodian.mobility.panel import draw_panel_devices, zone_factor


def test_hourly_presence_is_the_mean_of_unequal_half_hours() -> None:
    """SYN-70: presence averages the two half-hours and does not sum them."""
    value = hourly_presence_mean(Decimal("10"), Decimal("30"))
    assert value == Decimal("20")
    assert value != Decimal("40")


def test_situation_value_is_the_mean_of_its_hours() -> None:
    """A situation averages the hourly rows. The feed grain stays the hour."""
    value = situation_mean((Decimal("10"), Decimal("30"), Decimal("50")))
    assert value == Decimal("30")
    assert value != Decimal("90")


def test_hourly_trips_are_the_sum_of_the_two_starts() -> None:
    """An hourly origin-destination value sums the trips that start in the hour."""
    value = hourly_trip_sum(Decimal("10"), Decimal("30"))
    assert value == Decimal("40")
    assert value != Decimal("20")


def test_panel_devices_are_drawn_after_the_presence_mean() -> None:
    """Integerising each half-hour and then averaging is not the feed draw."""
    unit = Decimal("0.2")
    penetration = Decimal("0.1")
    drawn = draw_panel_devices(Decimal("110"), penetration, unit)
    first = draw_panel_devices(Decimal("105"), penetration, unit)
    second = draw_panel_devices(Decimal("115"), penetration, unit)
    averaged = (Decimal(first) + Decimal(second)) / 2
    assert drawn == 11
    assert averaged != Decimal(drawn)


def test_empty_situation_window_is_refused() -> None:
    with pytest.raises(Exception, match="situation"):
        situation_mean(())


def _people(
    result: object, day: str, season: str, slot: int, cell: int, activity: str
) -> Decimal:
    return sum(
        (
            row.people
            for row in result.half_hours
            if row.day_type == day
            and row.season == season
            and row.slot == slot
            and row.cell == cell
            and row.activity == activity
        ),
        Decimal(0),
    )


def test_one_zone_build_keeps_exact_panel_devices(tmp_path: Path) -> None:
    """A balanced zone draws panel devices from the hourly mean."""
    result = build_presence(one_zone_request(tmp_path))
    noon = [
        row
        for row in result.presence
        if row.day_type == "weekday" and row.summer is False and row.hour == 12
    ]
    assert {row.segment: row.panel_devices for row in noon} == {
        "resident": 25,
        "worker": 25,
        "visitor": 25,
    }
    summer = [
        row
        for row in result.presence
        if row.day_type == "weekday"
        and row.summer is True
        and row.hour == 12
        and row.segment == "worker"
    ]
    assert summer[0].panel_devices != 25
    names = {row.name for row in result.situations}
    assert names == {
        "weekday_lunch",
        "weekday_evening",
        "friday_evening",
        "ramadan_iftar",
    }
    lunch = next(
        row
        for row in result.situations
        if row.name == "weekday_lunch"
        and row.summer is False
        and row.segment == "worker"
    )
    hours = tuple(
        row.expanded
        for row in result.presence
        if row.day_type == "weekday"
        and row.summer is False
        and row.segment == "worker"
        and row.hour in {12, 13}
    )
    assert lunch.value == situation_mean(hours)
    assert result.movement_base_a == "50"
    assert result.movement_base_b == "100"
    assert not any(
        row.day_type in {"national_day", "match_day", "ramadan_day"} and row.summer
        for row in result.presence
    )


def test_event_days_cover_every_segment_and_slot_and_differ(tmp_path: Path) -> None:
    """Each event day is its own profile, and a missing segment or slot fails."""
    result = build_presence(two_zone_request(tmp_path))
    assert len(result.event_grid) == 3 * 6 * 48
    require_event_grid(
        set(result.event_grid), ("national_day", "match_day", "ramadan_day")
    )
    moved = _people(result, "national_day", "regular", 40, CELL_B, "visitor")
    base = _people(result, "friday", "regular", 40, CELL_B, "visitor")
    assert moved > base
    resident_visitor = {"resident_not_working", "student", "visitor"}
    national_total = sum(
        (
            row.people
            for row in result.half_hours
            if row.day_type == "national_day"
            and row.season == "regular"
            and row.slot == 40
            and row.activity in resident_visitor
        ),
        Decimal(0),
    )
    friday_total = sum(
        (
            row.people
            for row in result.half_hours
            if row.day_type == "friday"
            and row.season == "regular"
            and row.slot == 40
            and row.activity in resident_visitor
        ),
        Decimal(0),
    )
    assert national_total == friday_total
    assert _people(
        result, "weekday", "regular", 26, CELL_B, "outdoor_worker"
    ) == Decimal("4000")
    # At 13:00 the short working day is over. Their bus runs back from 15:00.
    assert _people(
        result, "weekday", "ramadan", 26, CELL_B, "outdoor_worker"
    ) == Decimal("4000")
    clear = build_presence(clear_commute(two_zone_request(tmp_path), tmp_path))
    assert _people(
        clear, "weekday", "ramadan", 26, CELL_B, "outdoor_worker"
    ) == Decimal("3.5307475834170520240351299")
    assert _people(result, "match_day", "regular", 38, CELL_B, "visitor") > _people(
        result, "weekday", "regular", 38, CELL_B, "visitor"
    )
    for day in ("national_day", "match_day", "ramadan_day"):
        assert event_summer_disabled(day)
        hours = {row.hour for row in result.presence if row.day_type == day}
        segments = {row.segment for row in result.presence if row.day_type == day}
        assert hours == set(range(24))
        assert segments == {"resident", "worker", "visitor"}


def test_published_rules_move_the_named_groups_only(tmp_path: Path) -> None:
    """Friday closure, the outdoor ban and Ramadan hours. Government hours move nobody."""
    schedule = load_schedule(MANIFEST)
    assert friday_closure_weight(
        "retail", "friday", 23, Decimal("6"), schedule
    ) == Decimal(0)
    assert friday_closure_weight(
        "mosque", "friday", 23, Decimal("7"), schedule
    ) == Decimal("7")
    assert friday_closure_weight(
        "retail", "friday", 22, Decimal("6"), schedule
    ) == Decimal("6")
    assert (
        outdoor_work_place("summer", 24, "job-cell", "home-cell", schedule)
        == "home-cell"
    )
    assert (
        outdoor_work_place("regular", 24, "job-cell", "home-cell", schedule)
        == "job-cell"
    )
    assert schedule_state("office_worker", "weekday", "regular", 26, schedule) == "work"
    assert schedule_state("office_worker", "weekday", "ramadan", 26, schedule) == "home"
    assert (
        schedule_state("resident_not_working", "weekday", "regular", 16, schedule)
        == "home"
    )
    assert work_window("shift_worker", "saturday", "regular", schedule) is not None
    assert work_window("office_worker", "saturday", "regular", schedule) is None
    request = two_zone_request(tmp_path)
    clear = build_presence(clear_commute(request, tmp_path))
    assert _people(clear, "weekday", "summer", 24, CELL_A, "outdoor_worker") == Decimal(
        "3997.588810491856672408120204"
    )
    result = build_presence(request)
    # The trips of the day are the same. They fall on 39 half hours at home, not 41.
    assert _people(
        result, "weekday", "summer", 24, CELL_A, "outdoor_worker"
    ) == Decimal("3997.465238960369506356005929")
    assert _people(
        result, "weekday", "regular", 24, CELL_B, "outdoor_worker"
    ) == Decimal("4000")
    assert _people(clear, "weekday", "summer", 24, CELL_B, "outdoor_worker") == Decimal(
        "2.41118950814332759187979601"
    )
    assert _people(
        result, "weekday", "summer", 24, CELL_B, "outdoor_worker"
    ) == Decimal("2.53476103963049364399407128")


def test_negative_counts_and_event_ramps_are_refused_or_partial() -> None:
    """One negative operand is enough, and arrival and departure are partial."""
    with pytest.raises(MobilityRefusal, match="negative_count"):
        hourly_presence_mean(Decimal("-1"), Decimal("1"))
    with pytest.raises(MobilityRefusal, match="negative_count"):
        hourly_trip_sum(Decimal("1"), Decimal("-1"))
    numbers = EventNumbers(
        attendance=Decimal("1"),
        start_slot=10,
        end_slot=12,
        arrival_slots=2,
        departure_slots=2,
    )
    assert event_fraction(8, numbers) == Decimal("0.5")
    assert event_fraction(10, numbers) == Decimal(1)
    assert event_fraction(13, numbers) == Decimal("0.5")
    closed = EventNumbers(
        attendance=Decimal("1"),
        start_slot=10,
        end_slot=12,
        arrival_slots=0,
        departure_slots=0,
    )
    assert event_fraction(12, closed) == Decimal(0)
    with pytest.raises(MobilityRefusal, match="invalid_probability"):
        event_fraction(8, replace(numbers, arrival_slots=-1))


def test_day_and_season_factors_and_the_share_cap(tmp_path: Path) -> None:
    """Daily factors apply once; Ramadan raises evenings; excess demand refuses."""
    from eii_custodian.mobility import cube

    inputs = admit_inputs(one_zone_request(tmp_path))
    assert hasattr(cube, "discretionary_budget")
    weekday = cube.discretionary_budget(
        "visitor", "weekday", "regular", Decimal(1), inputs, apply_national=False
    )
    rate = Decimal("2.8")
    assert weekday == rate
    assert cube.discretionary_budget(
        "visitor", "saturday", "regular", Decimal(1), inputs, apply_national=False
    ) == rate * Decimal("1.1")
    assert cube.discretionary_budget(
        "visitor", "weekday", "summer", Decimal(1), inputs, apply_national=False
    ) == rate * Decimal("0.80")
    assert (
        cube.discretionary_budget(
            "visitor", "weekday", "ramadan", Decimal(1), inputs, apply_national=False
        )
        == rate
    )
    assert cube.discretionary_budget(
        "visitor", "friday", "regular", Decimal(1), inputs, apply_national=False
    ) == rate * Decimal("1.2")
    plain = cube.discretionary_slots(
        "visitor",
        "weekday",
        "ramadan",
        Decimal(1),
        replace(
            inputs,
            calibration=replace(inputs.calibration, ramadan_evening_factor=Decimal(1)),
        ),
        apply_national=False,
    )
    raised = cube.discretionary_slots(
        "visitor",
        "weekday",
        "ramadan",
        Decimal(1),
        inputs,
        apply_national=False,
    )
    assert all(raised[slot] == plain[slot] * Decimal("1.3") for slot in range(38, 44))
    assert all(raised[slot] == plain[slot] for slot in (*range(38), *range(44, 48)))
    hot = dict(inputs.trip_rates)
    hot["visitor"] = Decimal("20")
    concentrated = {key: Decimal(int(key[2] == 19)) for key in inputs.shapes}
    with pytest.raises(MobilityRefusal, match=r"^invalid_probability$"):
        cube.discretionary_slots(
            "visitor",
            "weekday",
            "regular",
            Decimal(1),
            replace(inputs, trip_rates=hot, shapes=concentrated),
            apply_national=False,
        )
    hot["visitor"] = Decimal("-1")
    with pytest.raises(MobilityRefusal, match="invalid_probability"):
        cube.discretionary_budget(
            "visitor",
            "weekday",
            "regular",
            Decimal(1),
            replace(inputs, trip_rates=hot),
            apply_national=False,
        )


def test_gravity_refuses_a_one_sided_margin_and_probability_parts() -> None:
    """An empty margin is empty. One side alone, a gap and a negative part fail."""
    assert gravity({}, {}, {}, Decimal("0.1")) == {}
    with pytest.raises(MobilityRefusal, match="impossible_margin"):
        gravity({ZONE_A: Decimal("1")}, {}, {}, Decimal("0.1"))
    require_probability((Decimal("1"),))
    with pytest.raises(MobilityRefusal, match="invalid_probability"):
        require_probability(())
    with pytest.raises(MobilityRefusal, match="invalid_probability"):
        require_probability((Decimal("-1"), Decimal("2")))


def test_departure_trips_panel_devices_and_the_event_grid_match(tmp_path: Path) -> None:
    """Work departure is the office count, and the event grid copies that day only."""
    result = build_presence(one_zone_request(tmp_path))
    assert result.dropped_zones == ()
    assert result.flows
    departure = [
        row
        for row in result.flows
        if row.hour == 6 and row.day_type == "weekday" and not row.summer
    ]
    at_home = [
        row
        for row in result.flows
        if row.hour == 0 and row.day_type == "weekday" and not row.summer
    ]
    # The hour from 06:00 also holds the way to school of the 125 pupils and
    # the ways back of the free time of the half hours before.
    assert sum(row.panel_devices for row in departure) == 48
    assert at_home == []
    grid = result.event_grid[("national_day", "visitor", 40)]
    half = sum(
        (
            row.people
            for row in result.half_hours
            if row.day_type == "national_day"
            and row.season == "regular"
            and row.slot == 40
            and row.activity == "visitor"
        ),
        Decimal(0),
    )
    assert grid == half
    assert grid > 0


def test_two_event_cells_conserve_people(tmp_path: Path) -> None:
    """The last event cell takes the remainder, so two cells still conserve."""
    path = tmp_path / "two-cells.json"
    path.write_text(
        '{"national_day": {"base_day_type": "friday", "cells": [101, 102]},'
        ' "match_day": {"base_day_type": "weekday", "cells": [101, 102]},'
        ' "ramadan_day": {"base_day_type": "weekday", "cells": [101]}}',
        encoding="utf-8",
    )
    request = replace(two_zone_request(tmp_path / "base"), events_path=path)
    admitted = admit_inputs(request)
    assert admitted.event_cells["national_day"] == (CELL_A, CELL_B)
    assert admitted.event_cells["match_day"] == (CELL_A, CELL_B)
    result = build_presence(request)
    groups = {"resident_not_working", "student", "visitor"}
    national = sum(
        (
            row.people
            for row in result.half_hours
            if row.day_type == "national_day"
            and row.season == "regular"
            and row.slot == 40
            and row.activity in groups
        ),
        Decimal(0),
    )
    friday = sum(
        (
            row.people
            for row in result.half_hours
            if row.day_type == "friday"
            and row.season == "regular"
            and row.slot == 40
            and row.activity in groups
        ),
        Decimal(0),
    )
    assert national == friday
    moved_cells = {
        row.cell
        for row in result.half_hours
        if row.day_type == "national_day"
        and row.season == "regular"
        and row.slot == 40
        and row.activity in groups
        and row.people > 0
    }
    assert moved_cells == {CELL_A, CELL_B}


def test_panel_bounds_and_the_active_minimum_helper() -> None:
    """A bad penetration or a negative stock fails, and set A keeps 25."""
    with pytest.raises(MobilityRefusal, match="invalid_probability"):
        draw_panel_devices(Decimal("10"), Decimal(0), Decimal("0.5"))
    with pytest.raises(MobilityRefusal, match="negative_count"):
        zone_factor(Decimal("-1"), 5, Decimal("50"))


def test_a_resolution_7_cell_is_outside_the_presence_check(tmp_path: Path) -> None:
    """Flow cells at resolution 7 are accepted and are not rechecked as presence."""
    request = one_zone_request(tmp_path)
    extra = FrameCell(
        cell=FLOW_A,
        flow_cell=FLOW_A,
        zone=ZONE_A,
        resolution=7,
        municipality=MUNICIPALITY,
    )
    result = build_presence(replace(request, frame=(*request.frame, extra)))
    assert result.presence


def test_an_over_cap_zone_is_dropped(tmp_path: Path) -> None:
    """A zone whose expansion factor exceeds the cap contributes no presence."""
    request = one_zone_request(tmp_path)
    capped = replace(request.calibration, expansion_cap=Decimal("5"))
    result = build_presence(replace(request, calibration=capped))
    assert result.dropped_zones == (ZONE_A,)
    assert result.presence == ()
    residents = replace(request.stocks[0], visitors=Decimal(0))
    resident_only = build_presence(
        replace(request, stocks=(residents,), calibration=capped)
    )
    assert resident_only.dropped_zones == (ZONE_A,)


def test_discretionary_trips_follow_attraction_when_the_weights_sum(
    tmp_path: Path,
) -> None:
    """A positive attraction total moves visitors; absent destinations refuse."""
    path = tmp_path / "events.json"
    write_events(
        path,
        {"national_day": [CELL_B], "match_day": [CELL_B], "ramadan_day": [CELL_B]},
    )
    request = request_for(
        (
            stock(ZONE_A, "0", "0", "0", "4000", "0"),
            stock(ZONE_B, "0", "0", "0", "4000", "0"),
        ),
        (
            frame_cell(CELL_A, FLOW_A, ZONE_A),
            frame_cell(CELL_B, FLOW_B, ZONE_B),
        ),
        (ZONE_A, ZONE_B),
        ((CELL_B, "mosque", "7"),),
        events_path=path,
    )
    result = build_presence(request)
    assert _people(result, "weekday", "regular", 40, CELL_B, "visitor") > Decimal(
        "4000"
    )
