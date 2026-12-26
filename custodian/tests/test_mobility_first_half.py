"""First-half cases on admission, the event move, the splits and the anchors."""

from __future__ import annotations

import re
import traceback
from dataclasses import replace
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal
from itertools import combinations
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import (
    CELL_A,
    CELL_B,
    FLOW_A,
    FLOW_B,
    MUNICIPALITY,
    ZONE_A,
    ZONE_B,
    ages,
    chain,
    frame_cell,
    genders,
    nationality,
    one_zone_request,
    request_for,
    stock,
    two_zone_request,
    write_events,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.mobility import events
from eii_custodian.mobility.events import (
    _allocate,
    _transfer,
    relocate,
    require_event_grid,
)
from eii_custodian.mobility.inputs import (
    ANCHOR_ROLE,
    ARRIVALS_ROLE,
    GroupFlow,
    admit_anchor,
    admit_inputs,
    read_simulated_rows,
)
from eii_custodian.mobility.models import (
    ACTIVITY_SEGMENTS,
    HALF_HOURS,
    RESIDENT_ACTIVITIES,
    CellWeight,
    LabourPlacement,
    MobilityRefusal,
    NationalityCount,
    PresenceCount,
    SourceChain,
)
from eii_custodian.mobility.splits import allocate, split_cells

CELL_C = 103
CELL_D = 104
EVENT_CELLS = (CELL_A, CELL_C, CELL_D)


def test_event_move_sends_residents_and_visitors_into_the_event_cells(
    tmp_path: Path,
) -> None:
    inputs, presence, flows = _event_world(tmp_path)
    after = relocate(inputs, dict(presence), flows)
    moved_residents = [
        key
        for key, people in after.items()
        if key[0] == "national_day"
        and key[3] == "resident_not_working"
        and key[4] in EVENT_CELLS
        and people > 0
    ]
    moved_visitors = [
        key
        for key, people in after.items()
        if key[0] == "national_day"
        and key[3] == "visitor"
        and key[4] in EVENT_CELLS
        and people > 0
    ]
    assert moved_residents
    assert moved_visitors
    origin_resident = after.get(
        ("national_day", "regular", 40, "resident_not_working", CELL_A, ZONE_A),
        Decimal(0),
    )
    origin_visitor = after.get(
        ("national_day", "regular", 40, "visitor", CELL_A, ZONE_A), Decimal(0)
    )
    assert (
        origin_resident
        < presence[
            ("national_day", "regular", 40, "resident_not_working", CELL_A, ZONE_A)
        ]
    )
    assert (
        origin_visitor
        < presence[("national_day", "regular", 40, "visitor", CELL_A, ZONE_A)]
    )
    weights = {
        row.weight
        for row in inputs.cell_weights
        if row.cell in EVENT_CELLS and row.kind == "residence"
    }
    assert weights == {Decimal("1"), Decimal("2"), Decimal("3")}


def test_event_move_leaves_workers_where_they_stand(tmp_path: Path) -> None:
    inputs, presence, flows = _event_world(tmp_path)
    after = relocate(inputs, dict(presence), flows)
    for key, people in presence.items():
        if key[3] in {"office_worker", "shift_worker", "outdoor_worker"}:
            assert after.get(key, Decimal(0)) == people


def test_event_move_keeps_people_of_each_half_hour_and_activity(
    tmp_path: Path,
) -> None:
    inputs, presence, flows = _event_world(tmp_path)
    after = relocate(inputs, dict(presence), flows)
    small_people = Decimal("48")
    far_people = Decimal("10048")
    far_decay = (-inputs.calibration.discretionary_beta * Decimal(30)).exp()
    small_weights = {
        ZONE_A: small_people,
        ZONE_B: far_people * far_decay,
    }
    small_unconstrained = (
        Decimal("5000")
        * small_weights[ZONE_A]
        / sum(small_weights.values(), Decimal(0))
    )
    assert small_people < small_unconstrained
    small_allocated = _allocate(
        Decimal("5000"),
        small_weights,
        {ZONE_A: small_people, ZONE_B: far_people},
    )
    assert small_allocated[ZONE_A] == small_people
    for day in ("national_day", "match_day"):
        for activity in ACTIVITY_SEGMENTS:
            for slot in range(HALF_HOURS):
                assert _slot_people(presence, day, slot, activity) == _slot_people(
                    after, day, slot, activity
                )
    leftover = {
        ("national_day", "regular", 40, "visitor", CELL_A, ZONE_A): Decimal("100"),
    }
    _transfer(
        leftover, "national_day", 40, "visitor", ZONE_A, Decimal("100"), EVENT_CELLS
    )
    moved = sum(
        (
            leftover.get(
                ("national_day", "regular", 40, "visitor", cell, ZONE_A), Decimal(0)
            )
            for cell in EVENT_CELLS
        ),
        Decimal(0),
    )
    assert moved == Decimal("100")


def test_ramadan_moves_nobody(tmp_path: Path) -> None:
    inputs, presence, flows = _event_world(tmp_path)
    after = relocate(inputs, dict(presence), flows)
    for key, people in presence.items():
        if key[0] == "ramadan_day":
            assert after.get(key, Decimal(0)) == people


def test_one_missing_half_hour_is_event_slot_missing() -> None:
    grid = {
        (day, activity, slot)
        for day in ("national_day", "match_day", "ramadan_day")
        for activity in ACTIVITY_SEGMENTS
        for slot in range(HALF_HOURS)
    }
    grid.remove(("national_day", "visitor", 7))
    with pytest.raises(MobilityRefusal, match="event_slot_missing"):
        require_event_grid(grid, ("national_day", "match_day", "ramadan_day"))


def test_rows_before_the_gate_are_refused() -> None:
    with pytest.raises(MobilityRefusal, match="rules_late"):
        read_simulated_rows(None, ())


def test_a_changed_gate_record_is_refused(tmp_path: Path) -> None:
    request = one_zone_request(tmp_path)
    altered = dict(request.gate_record)
    altered["movement_base_a"] = "1"
    with pytest.raises(MobilityRefusal, match="gate_altered"):
        admit_inputs(replace(request, gate_record=altered))


def test_a_missing_shape_is_refused(tmp_path: Path) -> None:
    request = one_zone_request(tmp_path)
    bare = replace(request.calibration, shapes=())
    with pytest.raises(MobilityRefusal, match="missing_shape"):
        admit_inputs(replace(request, calibration=bare))


def test_a_missing_cost_is_refused(tmp_path: Path) -> None:
    request = one_zone_request(tmp_path)
    with pytest.raises(MobilityRefusal, match="missing_cost"):
        admit_inputs(replace(request, costs=()))


def test_a_cell_outside_the_frame_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    write_events(
        request.events_path,
        {
            "national_day": [999],
            "match_day": [CELL_B],
            "ramadan_day": [CELL_B],
        },
    )
    with pytest.raises(MobilityRefusal, match="outside_frame"):
        admit_inputs(request)


def test_a_protected_total_is_refused(tmp_path: Path) -> None:
    request = one_zone_request(tmp_path)
    with pytest.raises(MobilityRefusal, match="protected_total"):
        admit_inputs(replace(request, protected_total=Decimal("10")))


def test_a_good_request_passes_admission(tmp_path: Path) -> None:
    checked = admit_inputs(one_zone_request(tmp_path))
    assert checked.gate.admitted is True
    assert checked.stocks


def test_split_parts_of_each_kind_add_up_to_the_parent() -> None:
    rows, _flows = _split()
    parent = Decimal("300")
    for kind in ("age_band", "gender", "nationality_group"):
        total = sum((row.count for row in rows if row.split_kind == kind), Decimal(0))
        assert total == parent


def test_a_visitor_is_international_visitors_and_nothing_else() -> None:
    presence = (
        PresenceCount(CELL_A, "weekday", False, 12, "visitor", 30, Decimal("300")),
    )
    home = {
        (CELL_A, "weekday", False, 12): {
            "resident": {},
            "visitor": {ZONE_A: Decimal("300")},
        }
    }
    rows, _flows = split_cells(
        presence,
        (),
        ages(),
        genders(),
        nationality((ZONE_A,)),
        home,
        municipalities={CELL_A: MUNICIPALITY},
    )
    nation = [row for row in rows if row.split_kind == "nationality_group"]
    assert {row.split_value for row in nation} == {"international_visitors"}


def test_residents_take_the_groups_of_their_home_zone() -> None:
    presence = (
        PresenceCount(CELL_A, "weekday", False, 12, "resident", 30, Decimal("300")),
    )
    home = {
        (CELL_A, "weekday", False, 12): {
            "resident": {ZONE_A: Decimal("300")},
            "visitor": {},
        }
    }
    margin = (
        NationalityCount(ZONE_A, "group_alpha", Decimal("90")),
        NationalityCount(ZONE_A, "group_beta", Decimal("10")),
        NationalityCount(ZONE_B, "group_alpha", Decimal("10")),
        NationalityCount(ZONE_B, "group_beta", Decimal("90")),
    )
    rows, _flows = split_cells(
        presence,
        (),
        ages(),
        genders(),
        margin,
        home,
        municipalities={CELL_A: MUNICIPALITY},
    )
    values = {row.split_value for row in rows if row.split_kind == "nationality_group"}
    assert "international_visitors" not in values
    alpha = next(
        row
        for row in rows
        if row.split_kind == "nationality_group" and row.split_value == "group_alpha"
    )
    assert alpha.count > Decimal("150")


def test_a_cell_without_people_of_its_own_is_refused() -> None:
    presence = (
        PresenceCount(CELL_A, "weekday", False, 12, "resident", 30, Decimal("300")),
    )
    with pytest.raises(MobilityRefusal, match="missing_nationality_margin"):
        split_cells(
            presence,
            (),
            ages(),
            genders(),
            nationality((ZONE_A,)),
            {},
            municipalities={CELL_A: MUNICIPALITY},
        )


def test_a_stored_share_is_refused() -> None:
    with pytest.raises(MobilityRefusal, match="stored_share"):
        _split(emit_share=True)


def test_a_share_from_unreleased_counts_is_refused() -> None:
    with pytest.raises(MobilityRefusal, match="share_from_unreleased"):
        _split(from_unreleased=True)


def test_no_split_row_holds_two_of_the_three_kinds() -> None:
    rows, _flows = _split()
    assert rows
    for row in rows:
        assert row.split_kind in {"age_band", "gender", "nationality_group"}
        others = {"age_band", "gender", "nationality_group"} - {row.split_kind}
        assert row.split_value not in others


def test_a_negative_parent_count_is_refused() -> None:
    presence = (
        PresenceCount(CELL_A, "weekday", False, 12, "resident", 30, Decimal("-1")),
    )
    home = {
        (CELL_A, "weekday", False, 12): {
            "resident": {ZONE_A: Decimal("300")},
            "visitor": {},
        }
    }
    with pytest.raises(MobilityRefusal, match="negative_count"):
        split_cells(
            presence,
            (),
            ages(),
            genders(),
            nationality((ZONE_A,)),
            home,
            municipalities={CELL_A: MUNICIPALITY},
        )


def test_a_repeated_margin_of_one_zone_and_group_is_refused() -> None:
    presence = (
        PresenceCount(CELL_A, "weekday", False, 12, "resident", 30, Decimal("300")),
    )
    home = {
        (CELL_A, "weekday", False, 12): {
            "resident": {ZONE_A: Decimal("300")},
            "visitor": {},
        }
    }
    margin = (
        NationalityCount(ZONE_A, "group_alpha", Decimal("60")),
        NationalityCount(ZONE_A, "group_alpha", Decimal("40")),
    )
    with pytest.raises(MobilityRefusal, match="missing_nationality_margin"):
        split_cells(
            presence,
            (),
            ages(),
            genders(),
            margin,
            home,
            municipalities={CELL_A: MUNICIPALITY},
        )


def test_a_part_that_is_neither_resident_nor_visitor_is_refused() -> None:
    presence = (
        PresenceCount(CELL_A, "weekday", False, 12, "resident", 30, Decimal("300")),
    )
    home = {
        (CELL_A, "weekday", False, 12): {
            "resident": {ZONE_A: Decimal("300")},
            "worker": {ZONE_A: Decimal("10")},
        }
    }
    with pytest.raises(MobilityRefusal, match="joining_key"):
        split_cells(
            presence,
            (),
            ages(),
            genders(),
            nationality((ZONE_A,)),
            home,
            municipalities={CELL_A: MUNICIPALITY},
        )


def test_a_count_that_is_not_a_finite_decimal_is_refused() -> None:
    presence = (
        PresenceCount(CELL_A, "weekday", False, 12, "resident", 30, Decimal("300")),
    )
    home = {
        (CELL_A, "weekday", False, 12): {
            "resident": {ZONE_A: Decimal("300")},
            "visitor": {},
        }
    }
    margin = (NationalityCount(ZONE_A, "group_alpha", Decimal("NaN")),)
    with pytest.raises(MobilityRefusal, match="negative_count"):
        split_cells(
            presence,
            (),
            ages(),
            genders(),
            margin,
            home,
            municipalities={CELL_A: MUNICIPALITY},
        )


@settings(deadline=None)
@given(
    total=st.integers(min_value=0, max_value=20),
    weights=st.lists(
        st.tuples(
            st.sampled_from(("p", "q", "r", "s")),
            st.integers(min_value=1, max_value=9),
        ),
        min_size=1,
        max_size=4,
        unique_by=lambda item: item[0],
    ),
)
def test_allocate_matches_a_plain_largest_remainder_search(
    total: int, weights: list[tuple[str, int]]
) -> None:
    named = tuple((name, Decimal(weight)) for name, weight in weights)
    got = allocate(Decimal(total), named, Decimal(1))
    expect = _plain_largest_remainder(Decimal(total), named, Decimal(1))
    assert dict(got) == dict(expect)
    assert sum((count for _name, count in got), Decimal(0)) == Decimal(total)


def test_a_cost_row_that_is_handed_twice_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    handed = replace(request, costs=(*request.costs, request.costs[0]))
    with pytest.raises(MobilityRefusal, match=r"^repeated_row$"):
        admit_inputs(handed)


def test_a_zone_stock_that_is_handed_twice_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    handed = replace(request, stocks=(*request.stocks, request.stocks[0]))
    with pytest.raises(MobilityRefusal, match=r"^repeated_row$"):
        admit_inputs(handed)


def test_a_cell_weight_that_is_handed_twice_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    handed = replace(
        request, cell_weights=(*request.cell_weights, request.cell_weights[0])
    )
    with pytest.raises(MobilityRefusal, match=r"^repeated_row$"):
        admit_inputs(handed)


def test_a_shape_that_is_handed_twice_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    calibration = request.calibration
    handed = replace(calibration, shapes=(*calibration.shapes, calibration.shapes[0]))
    with pytest.raises(MobilityRefusal, match=r"^repeated_row$"):
        admit_inputs(replace(request, calibration=handed))


def test_an_attraction_that_is_handed_twice_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    calibration = request.calibration
    handed = replace(
        calibration, attraction=(*calibration.attraction, calibration.attraction[0])
    )
    with pytest.raises(MobilityRefusal, match=r"^repeated_row$"):
        admit_inputs(replace(request, calibration=handed))


def test_a_nationality_margin_that_is_handed_twice_is_refused_at_admission(
    tmp_path: Path,
) -> None:
    request = two_zone_request(tmp_path)
    handed = replace(
        request, nationality=(*request.nationality, request.nationality[0])
    )
    with pytest.raises(MobilityRefusal, match=r"^missing_nationality_margin$"):
        admit_inputs(handed)


def test_a_cost_without_a_number_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    first = replace(request.costs[0], minutes=Decimal("NaN"))
    with pytest.raises(MobilityRefusal, match=r"^negative_count$") as caught:
        admit_inputs(replace(request, costs=(first, *request.costs[1:])))
    assert caught.value.__context__ is None


def test_an_endless_stock_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    first = replace(request.stocks[0], visitors=Decimal("Infinity"))
    with pytest.raises(MobilityRefusal, match=r"^negative_count$") as caught:
        admit_inputs(replace(request, stocks=(first, *request.stocks[1:])))
    assert caught.value.__context__ is None


def test_a_text_in_the_place_of_a_stock_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    first = replace(request.stocks[0], visitors="SYN-kept-back")
    with pytest.raises(MobilityRefusal, match=r"^negative_count$") as caught:
        admit_inputs(replace(request, stocks=(first, *request.stocks[1:])))
    assert caught.value.__context__ is None


def test_an_endless_cell_weight_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    first = replace(request.cell_weights[0], weight=Decimal("Infinity"))
    with pytest.raises(MobilityRefusal, match=r"^negative_count$") as caught:
        admit_inputs(replace(request, cell_weights=(first, *request.cell_weights[1:])))
    assert caught.value.__context__ is None


def test_an_endless_trip_rate_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    handed = replace(request.calibration, trip_rate_office=Decimal("Infinity"))
    with pytest.raises(MobilityRefusal, match=r"^negative_count$"):
        admit_inputs(replace(request, calibration=handed))


def test_an_endless_national_day_factor_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    factor = Decimal("Infinity")
    handed = replace(request.calibration, national_day_trip_factor=factor)
    with pytest.raises(MobilityRefusal, match=r"^negative_count$"):
        admit_inputs(replace(request, calibration=handed))


def test_an_attendance_without_a_number_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    numbers = dict(request.events)
    numbers["match_day"] = replace(numbers["match_day"], attendance=Decimal("NaN"))
    with pytest.raises(MobilityRefusal, match=r"^negative_count$"):
        admit_inputs(replace(request, events=numbers))


def test_a_labour_placement_that_is_handed_twice_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    placed = LabourPlacement(ZONE_A, ZONE_B, "outdoor_worker", Decimal("4"))
    with pytest.raises(MobilityRefusal, match=r"^repeated_row$"):
        admit_inputs(replace(request, labour=(placed, placed)))


def test_an_endless_labour_placement_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    placed = LabourPlacement(ZONE_A, ZONE_B, "outdoor_worker", Decimal("Infinity"))
    with pytest.raises(MobilityRefusal, match=r"^negative_count$"):
        admit_inputs(replace(request, labour=(placed,)))


def test_an_endless_nationality_margin_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    first = replace(request.nationality[0], count=Decimal("Infinity"))
    handed = (first, *request.nationality[1:])
    with pytest.raises(MobilityRefusal, match=r"^negative_count$"):
        admit_inputs(replace(request, nationality=handed))


def test_an_endless_attraction_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    rows = request.calibration.attraction
    first = replace(rows[0], weight=Decimal("Infinity"))
    handed = replace(request.calibration, attraction=(first, *rows[1:]))
    with pytest.raises(MobilityRefusal, match=r"^negative_count$"):
        admit_inputs(replace(request, calibration=handed))


def test_an_endless_shape_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    rows = request.calibration.shapes
    first = replace(rows[0], weight=Decimal("Infinity"))
    handed = replace(request.calibration, shapes=(first, *rows[1:]))
    with pytest.raises(MobilityRefusal, match=r"^negative_count$"):
        admit_inputs(replace(request, calibration=handed))


def test_an_absent_national_day_factor_keeps_its_own_code(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    handed = replace(request.calibration, national_day_trip_factor=None)
    with pytest.raises(MobilityRefusal, match=r"^event_numeric_unwritten$"):
        admit_inputs(replace(request, calibration=handed))


def test_event_move_adds_its_rows_in_the_order_of_the_activity_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A set has another order in another process. The rows must not follow it."""
    inputs, presence, flows = _event_world(tmp_path)
    monkeypatch.setattr(events, "VISITOR_ACTIVITIES", ("visitor", *RESIDENT_ACTIVITIES))
    after = relocate(inputs, dict(presence), flows)
    added = [
        key[3]
        for key in after
        if key not in presence
        and key[:3] == ("match_day", "regular", 40)
        and key[4:] == (CELL_C, ZONE_A)
    ]
    assert added == ["resident_not_working", "visitor"]


def test_arrivals_are_refused_as_an_age_anchor() -> None:
    with pytest.raises(MobilityRefusal, match="arrivals_not_a_stock"):
        admit_anchor(ARRIVALS_ROLE, chain())


def test_another_table_by_sex_is_refused() -> None:
    with pytest.raises(MobilityRefusal, match="non_anchor_sex_split"):
        admit_anchor("labour_force_by_sex", chain())


def test_an_altered_anchor_payload_is_refused() -> None:
    good = chain()
    with pytest.raises(MobilityRefusal, match="lineage_altered"):
        admit_anchor(ANCHOR_ROLE, replace(good, payload=good.payload + b" "))


def test_a_chain_without_licence_is_refused() -> None:
    good = chain()
    bare = SourceChain(
        publisher=good.publisher,
        dataset=good.dataset,
        licence="",
        retrieval_date=good.retrieval_date,
        sha256=good.sha256,
        basis=good.basis,
        payload=good.payload,
        source_id=good.source_id,
    )
    with pytest.raises(MobilityRefusal, match="missing_provenance"):
        admit_anchor(ANCHOR_ROLE, bare)


def test_every_first_half_refusal_hides_path_count_zone_and_cell(
    tmp_path: Path,
) -> None:
    request = one_zone_request(tmp_path)
    calls = (
        ("rules_late", lambda: read_simulated_rows(None, ())),
        (
            "protected_total",
            lambda: admit_inputs(replace(request, protected_total=Decimal("10"))),
        ),
        ("missing_cost", lambda: admit_inputs(replace(request, costs=()))),
        (
            "missing_shape",
            lambda: admit_inputs(
                replace(request, calibration=replace(request.calibration, shapes=()))
            ),
        ),
        ("arrivals_not_a_stock", lambda: admit_anchor(ARRIVALS_ROLE, chain())),
        ("non_anchor_sex_split", lambda: admit_anchor("labour_force_by_sex", chain())),
        ("stored_share", lambda: _split(emit_share=True)),
        ("event_slot_missing", lambda: require_event_grid(set(), ("national_day",))),
    )
    needles = (
        str(tmp_path),
        "zone-alpha",
        "101",
        "300",
        request.events_path.name,
    )
    for code, call in calls:
        with pytest.raises(MobilityRefusal, match=code) as caught:
            call()
        shown = _displayed(caught.value)
        for needle in needles:
            assert needle not in shown
        assert caught.value.reason == code
        assert "/" not in caught.value.reason


def _event_world(
    directory: Path,
) -> tuple[
    object, dict[tuple[str, str, int, str, int, str], Decimal], tuple[GroupFlow, ...]
]:
    path = directory / "events.json"
    write_events(
        path,
        {
            "national_day": list(EVENT_CELLS),
            "match_day": list(EVENT_CELLS),
            "ramadan_day": [CELL_B],
        },
    )
    frame = (
        frame_cell(CELL_A, FLOW_A, ZONE_A),
        frame_cell(CELL_B, FLOW_B, ZONE_B),
        frame_cell(CELL_C, FLOW_B, ZONE_B),
        frame_cell(CELL_D, FLOW_B, ZONE_B),
    )
    request = request_for(
        (
            stock(ZONE_A, "24", "24", "0", "24", "24"),
            stock(ZONE_B, "48", "48", "0", "48", "48"),
        ),
        frame,
        (ZONE_A, ZONE_B),
        ((CELL_A, "retail", "6"), (CELL_C, "mosque", "7"), (CELL_D, "park", "5")),
        events_path=path,
    )
    numbers = dict(request.events)
    numbers["national_day"] = replace(numbers["national_day"], attendance=Decimal("36"))
    numbers["match_day"] = replace(numbers["match_day"], attendance=Decimal("36"))
    request = replace(
        request,
        events=numbers,
        cell_weights=(
            CellWeight(ZONE_A, CELL_A, "residence", Decimal("1")),
            CellWeight(ZONE_B, CELL_C, "residence", Decimal("2")),
            CellWeight(ZONE_B, CELL_D, "residence", Decimal("3")),
            CellWeight(ZONE_A, CELL_A, "workplace", Decimal("1")),
            CellWeight(ZONE_A, CELL_A, "lodging", Decimal("1")),
            CellWeight(ZONE_B, CELL_B, "residence", Decimal("1")),
            CellWeight(ZONE_B, CELL_B, "workplace", Decimal("1")),
            CellWeight(ZONE_B, CELL_B, "lodging", Decimal("1")),
            CellWeight(ZONE_B, CELL_C, "workplace", Decimal("1")),
            CellWeight(ZONE_B, CELL_C, "lodging", Decimal("1")),
            CellWeight(ZONE_B, CELL_D, "workplace", Decimal("1")),
            CellWeight(ZONE_B, CELL_D, "lodging", Decimal("1")),
        ),
    )
    inputs = admit_inputs(request)
    presence: dict[tuple[str, str, int, str, int, str], Decimal] = {}
    layout = (
        ("national_day", CELL_A, ZONE_A, Decimal("24"), Decimal("24"), Decimal("24")),
        ("national_day", CELL_B, ZONE_B, Decimal("48"), Decimal("48"), Decimal("48")),
        ("match_day", CELL_A, ZONE_A, Decimal("24"), Decimal("24"), Decimal("24")),
        ("match_day", CELL_B, ZONE_B, Decimal("48"), Decimal("48"), Decimal("48")),
        ("ramadan_day", CELL_A, ZONE_A, Decimal("24"), Decimal("24"), Decimal("24")),
        ("ramadan_day", CELL_B, ZONE_B, Decimal("48"), Decimal("48"), Decimal("48")),
    )
    for day, cell, zone, workers, residents, visitors in layout:
        for slot in range(HALF_HOURS):
            presence[(day, "regular", slot, "office_worker", cell, zone)] = workers
            presence[(day, "regular", slot, "resident_not_working", cell, zone)] = (
                residents
            )
            presence[(day, "regular", slot, "visitor", cell, zone)] = visitors
    flows = (
        GroupFlow("resident_not_working", ZONE_A, ZONE_A, Decimal("24"), True),
        GroupFlow("visitor", ZONE_A, ZONE_A, Decimal("24"), False),
        GroupFlow("resident_not_working", ZONE_B, ZONE_B, Decimal("48"), True),
        GroupFlow("visitor", ZONE_B, ZONE_B, Decimal("48"), False),
        GroupFlow("office_worker", ZONE_A, ZONE_A, Decimal("24"), True),
        GroupFlow("office_worker", ZONE_B, ZONE_B, Decimal("48"), True),
    )
    return inputs, presence, flows


def _slot_people(
    presence: dict[tuple[str, str, int, str, int, str], Decimal],
    day: str,
    slot: int,
    activity: str,
) -> Decimal:
    return sum(
        (
            people
            for key, people in presence.items()
            if key[0] == day and key[2] == slot and key[3] == activity
        ),
        Decimal(0),
    )


def _split(
    *, emit_share: bool = False, from_unreleased: bool = False
) -> tuple[tuple[object, ...], tuple[object, ...]]:
    presence = (
        PresenceCount(CELL_A, "weekday", False, 12, "resident", 20, Decimal("200")),
        PresenceCount(CELL_A, "weekday", False, 12, "visitor", 10, Decimal("100")),
    )
    home = {
        (CELL_A, "weekday", False, 12): {
            "resident": {ZONE_A: Decimal("200")},
            "visitor": {ZONE_A: Decimal("100")},
        }
    }
    return split_cells(
        presence,
        (),
        ages(),
        genders(),
        nationality((ZONE_A,)),
        home,
        municipalities={CELL_A: MUNICIPALITY},
        emit_share=emit_share,
        from_unreleased=from_unreleased,
    )


def _plain_largest_remainder(
    total: Decimal, weights: tuple[tuple[str, Decimal], ...], quantum: Decimal
) -> tuple[tuple[str, Decimal], ...]:
    positive = tuple((name, weight) for name, weight in weights if weight > 0)
    weight_sum = sum((weight for _, weight in positive), Decimal(0))
    units = int((total / quantum).to_integral_value(rounding=ROUND_HALF_UP))
    raw = tuple(weight / weight_sum * Decimal(units) for _, weight in positive)
    floors = [int(value.to_integral_value(rounding=ROUND_FLOOR)) for value in raw]
    left = units - sum(floors)
    assigned = list(floors)
    if left > 0:
        bulk, rem = divmod(left, len(positive))
        assigned = [floor + bulk for floor in floors]
        best: tuple[int, ...] | None = None
        best_score: tuple[Decimal, ...] | None = None
        for chosen in combinations(range(len(positive)), rem):
            trial = list(assigned)
            for index in chosen:
                trial[index] += 1
            remainders = tuple(
                sorted(
                    (raw[index] - Decimal(floors[index]) for index in chosen),
                    reverse=True,
                )
            )
            if best_score is None or remainders > best_score:
                best_score = remainders
                best = tuple(trial)
        if best is not None:
            assigned = list(best)
        elif rem == 0:
            assigned = [floor + bulk for floor in floors]
    elif left < 0:
        need = -left
        bulk, rem = divmod(need, len(positive))
        assigned = [floor - bulk for floor in floors]
        best = None
        best_score = None
        for chosen in combinations(range(len(positive)), rem):
            if any(assigned[index] == 0 for index in chosen):
                continue
            trial = list(assigned)
            for index in chosen:
                trial[index] -= 1
            remainders = tuple(
                sorted(raw[index] - Decimal(floors[index]) for index in chosen)
            )
            if best_score is None or remainders < best_score:
                best_score = remainders
                best = tuple(trial)
        if best is not None:
            assigned = list(best)
        elif rem == 0:
            assigned = [floor - bulk for floor in floors]
    return tuple(
        (positive[index][0], Decimal(assigned[index]) * quantum)
        for index in range(len(positive))
        if assigned[index] > 0
    )


def _displayed(exc: BaseException) -> str:
    # The line numbers of the source are no value of an input.
    trace = re.sub(r", line [0-9]+,", ",", "".join(traceback.format_exception(exc)))
    parts = [str(exc), repr(exc), trace]
    seen: set[int] = set()
    current: BaseException | None = exc
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        parts.append(str(current))
        parts.append(repr(current))
        cause = current.__cause__
        context = current.__context__ if not current.__suppress_context__ else None
        current = cause if cause is not None else context
    return "\n".join(parts)
