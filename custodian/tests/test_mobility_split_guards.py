"""Guards for split, finalize and panel faults that the mutation run left standing.

Expected numbers are worked by hand in the comments. A refusal is the whole word.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import (
    CELL_A,
    CELL_B,
    MUNICIPALITY,
    ZONE_A,
    ZONE_B,
    ages,
    genders,
    nationality,
)
from custodian.tests.test_mobility_door import _refused
from custodian.tests.test_mobility_finalizer import fixture_aggregates

from eii_custodian.mobility.finalize import (
    _kept_parents,
    _labels_from_computation,
    _situations,
    _split_shapes,
    _split_totals,
    finalize_aggregates,
)
from eii_custodian.mobility.models import (
    AgeCount,
    AggregateSplits,
    FlowCount,
    GenderCount,
    NationalityCount,
    PresenceCount,
    SplitCount,
)
from eii_custodian.mobility.panel import (
    draw_panel_devices,
    retain_feeds,
    stochastic_round,
    zone_factor,
)
from eii_custodian.mobility.splits import (
    _kinds,
    _nationality_weights,
    allocate,
    reject_share_request,
    split_cells,
)

AGES = (("15-24", Decimal(1)), ("25-34", Decimal(1)))
GENDERS = (("male", Decimal(1)), ("female", Decimal(1)))
NATION = (("group_alpha", Fraction(1)),)
HOUR = (CELL_A, "weekday", False, 12)
PRESENCE = (
    PresenceCount(CELL_A, "weekday", False, 12, "resident", 30, Decimal("300")),
)
HOME = {
    HOUR: {"resident": {ZONE_A: Decimal("300")}, "visitor": {}},
}


def _home(
    resident: dict[str, Decimal] | None = None,
    visitor: dict[str, Decimal] | None = None,
    *,
    drop_resident: bool = False,
    drop_visitor: bool = False,
) -> dict[tuple[int, str, bool, int], dict[str, dict[str, Decimal]]]:
    parts: dict[str, dict[str, Decimal]] = {}
    if not drop_resident:
        parts["resident"] = {} if resident is None else resident
    if not drop_visitor:
        parts["visitor"] = {} if visitor is None else visitor
    return {HOUR: parts}


def _split(
    *,
    emit_share: bool = False,
    home_people: dict[tuple[int, str, bool, int], dict[str, dict[str, Decimal]]]
    | None = None,
    nationality_rows: tuple[NationalityCount, ...] | None = None,
    municipalities: dict[int, str] | None = None,
    ages_rows: tuple[AgeCount, ...] | None = None,
    genders_rows: tuple[GenderCount, ...] | None = None,
) -> tuple[tuple[SplitCount, ...], tuple[SplitCount, ...]]:
    return split_cells(
        PRESENCE,
        (),
        ages() if ages_rows is None else ages_rows,
        genders() if genders_rows is None else genders_rows,
        nationality((ZONE_A,)) if nationality_rows is None else nationality_rows,
        HOME if home_people is None else home_people,
        municipalities={CELL_A: MUNICIPALITY}
        if municipalities is None
        else municipalities,
        emit_share=emit_share,
    )


def _split_row(**changed: object) -> SplitCount:
    row = SplitCount(
        cell=CELL_A,
        origin_cell=None,
        destination_cell=None,
        day_type="weekday",
        summer=False,
        hour=12,
        split_kind="gender",
        split_value="male",
        count=Decimal("1.00"),
        panel_devices=1,
    )
    return replace(row, **changed)


def _flow_split(**changed: object) -> SplitCount:
    row = SplitCount(
        cell=None,
        origin_cell=CELL_A,
        destination_cell=CELL_B,
        day_type="weekday",
        summer=False,
        hour=12,
        split_kind="gender",
        split_value="male",
        count=Decimal("1.00"),
        panel_devices=1,
    )
    return replace(row, **changed)


def _presence_row(
    cell: int, hour: int, expanded: str, panel: int, segment: str = "resident"
) -> PresenceCount:
    return PresenceCount(
        cell, "weekday", False, hour, segment, panel, Decimal(expanded)
    )


# --- R3 numbers -----------------------------------------------------------


@pytest.mark.parametrize(
    ("total", "quantum", "units", "part"),
    [
        # 1/2 + 1/2 = 1, so one unit of 2. Just below: 1/3 + 1/2 = 5/6, floor 0.
        (Decimal(1), Decimal(2), 1, Decimal(2)),
        (Decimal(1), Decimal(3), 0, None),
        # 3/2 + 1/2 = 2. Just below 3/2: 4/3 + 1/2 = 11/6, floor 1.
        (Decimal(3), Decimal(2), 2, Decimal(4)),
        (Decimal(4), Decimal(3), 1, Decimal(3)),
    ],
)
def test_allocate_rounds_units_at_one_half_and_just_below(
    total: Decimal, quantum: Decimal, units: int, part: Decimal | None
) -> None:
    got = allocate(total, (("only", Decimal(1)),), quantum)
    if units == 0:
        assert got == ()
    else:
        assert got == (("only", part),)
        assert got[0][1] == Decimal(units) * quantum


def test_withheld_flow_rows_of_two_steps_are_added(tmp_path: Path) -> None:
    """Retention withholds 1 flow of 19 devices. The aggregate already holds 3. 1+3=4."""
    inputs, aggregates = fixture_aggregates(tmp_path)
    under = replace(
        aggregates,
        flows=(replace(aggregates.flows[0], panel_devices=19),),
        withheld_flow_rows=3,
    )
    result = finalize_aggregates(inputs, under)
    assert result.withheld_flow_rows == 4


@pytest.mark.parametrize(
    ("residents", "panel", "cap", "expected"),
    [
        # 5/5 = 1 exactly, kept. 6/4 = 1.5, between 1 and 2. 10/2 = 5 at the cap.
        (Decimal(5), 5, Decimal(50), Decimal(1)),
        (Decimal(6), 4, Decimal(50), Decimal("1.5")),
        (Decimal(10), 2, Decimal(5), Decimal(5)),
    ],
)
def test_zone_factor_at_one_between_one_and_two_and_at_the_cap(
    residents: Decimal, panel: int, cap: Decimal, expected: Decimal
) -> None:
    assert zone_factor(residents, panel, cap) == expected


def test_panel_share_of_exactly_one_is_taken_and_one_above_one_is_refused() -> None:
    """Share 1 of 10 people is 10 devices when the unit sits below the fraction 0."""
    assert draw_panel_devices(Decimal(10), Decimal(1), Decimal("0.5")) == 10
    _refused(
        "invalid_probability",
        lambda: draw_panel_devices(Decimal(10), Decimal("1.5"), Decimal("0.5")),
    )


@pytest.mark.parametrize(
    ("residents", "panel", "expected"),
    [
        # 0 residents and 4 panel members: 0/4 = 0, which is below 1.
        (Decimal(0), 4, "expansion_factor"),
        # 1 resident and 1 panel member: 1/1 = 1.
        (Decimal(1), 1, Decimal(1)),
        # 8 residents and 0 panel members: the zone is dropped.
        (Decimal(8), 0, None),
        # 8 residents and 1 panel member: 8/1 = 8, under the cap 50.
        (Decimal(8), 1, Decimal(8)),
    ],
)
def test_residents_and_panel_members_at_nought_and_one(
    residents: Decimal, panel: int, expected: Decimal | str | None
) -> None:
    if expected == "expansion_factor":
        _refused("expansion_factor", lambda: zone_factor(residents, panel, Decimal(50)))
    else:
        assert zone_factor(residents, panel, Decimal(50)) == expected


def test_a_zero_home_zone_is_left_out_and_the_next_zone_still_counts() -> None:
    """Zone A holds 0 people and no margin. Zone B holds 10. A break would drop B."""
    parts = {
        "resident": {ZONE_A: Decimal(0), ZONE_B: Decimal(10)},
        "visitor": {},
    }
    weights = dict(_nationality_weights(parts, nationality((ZONE_B,))))
    # ZONE_B is 60 alpha and 40 beta of 100, times 10 people: 6 and 4.
    assert weights["group_alpha"] == Fraction(6)
    assert weights["group_beta"] == Fraction(4)


def test_retain_leaves_out_a_missing_first_segment_and_keeps_the_next() -> None:
    """Resident is absent. Worker and visitor of 20 stay. A break would keep neither."""
    presence = (
        _presence_row(CELL_A, 12, "200", 20, "worker"),
        _presence_row(CELL_A, 12, "200", 20, "visitor"),
    )
    kept = retain_feeds(presence, (), (), (), "A")
    assert {row.segment for row in kept.presence} == {"worker", "visitor"}
    assert kept.withheld_presence_rows == 0


# --- allocate and share refusals ------------------------------------------


def test_a_stored_share_refusal_is_the_whole_word() -> None:
    _refused(
        "stored_share", lambda: reject_share_request(stored=True, from_unreleased=False)
    )
    _refused("stored_share", lambda: _split(emit_share=True))


def test_a_share_from_unreleased_refusal_is_the_whole_word() -> None:
    _refused(
        "share_from_unreleased",
        lambda: reject_share_request(stored=False, from_unreleased=True),
    )


def test_allocate_refuses_weights_that_are_all_nought() -> None:
    _refused(
        "impossible_margin",
        lambda: allocate(
            Decimal(4), (("a", Decimal(0)), ("b", Decimal(0))), Decimal(1)
        ),
    )


@pytest.mark.parametrize(
    ("total", "weights"),
    [
        (Decimal(5), (("a", Decimal(0)),)),
        (Decimal(-1), (("a", Decimal(1)),)),
    ],
)
def test_allocate_refuses_each_impossible_side_alone(
    total: Decimal, weights: tuple[tuple[str, Decimal], ...]
) -> None:
    _refused("impossible_margin", lambda: allocate(total, weights, Decimal(1)))


def test_a_zero_floor_is_left_out_of_the_allocation() -> None:
    """3 units, weights 1 and 100: the small name gets 0 and is omitted. 3 stays on b."""
    got = allocate(Decimal(3), (("a", Decimal(1)), ("b", Decimal(100))), Decimal(1))
    assert got == (("b", Decimal(3)),)


def test_impossible_margin_is_the_whole_word_in_allocate() -> None:
    _refused(
        "impossible_margin",
        lambda: allocate(Decimal(1), (), Decimal(1)),
    )


def test_impossible_margin_is_the_whole_word_when_a_zone_margin_is_nought() -> None:
    margin = (
        NationalityCount(ZONE_A, "group_alpha", Decimal(0)),
        NationalityCount(ZONE_A, "group_beta", Decimal(0)),
    )
    _refused(
        "impossible_margin",
        lambda: _nationality_weights(
            {"resident": {ZONE_A: Decimal(10)}, "visitor": {}}, margin
        ),
    )


def test_impossible_margin_is_the_whole_word_when_every_person_count_is_nought() -> (
    None
):
    _refused(
        "impossible_margin",
        lambda: _nationality_weights(
            {"resident": {ZONE_A: Decimal(0)}, "visitor": {ZONE_A: Decimal(0)}},
            nationality((ZONE_A,)),
        ),
    )


# --- nationality, vectors, kinds ------------------------------------------


def test_a_flow_without_people_of_its_own_is_the_whole_missing_margin_word() -> None:
    flow = (FlowCount(CELL_A, CELL_B, "weekday", False, 12, 30, Decimal("300")),)
    _refused(
        "missing_nationality_margin",
        lambda: split_cells(
            (),
            flow,
            ages(),
            genders(),
            nationality((ZONE_A,)),
            {},
            municipalities={},
            flow_people={},
            flow_municipalities={CELL_A: MUNICIPALITY},
        ),
    )


def test_empty_home_parts_are_the_whole_missing_margin_word() -> None:
    _refused(
        "missing_nationality_margin",
        lambda: _split(home_people=_home()),
    )


def test_a_home_zone_without_a_margin_row_is_the_whole_missing_margin_word() -> None:
    _refused(
        "missing_nationality_margin",
        lambda: _split(
            home_people=_home(resident={ZONE_B: Decimal("300")}),
            nationality_rows=nationality((ZONE_A,)),
        ),
    )


def test_an_empty_nationality_tuple_is_the_whole_missing_margin_word() -> None:
    _refused("missing_nationality_margin", lambda: _split(nationality_rows=()))


def test_a_repeated_zone_and_group_is_the_whole_missing_margin_word() -> None:
    margin = (
        NationalityCount(ZONE_A, "group_alpha", Decimal(60)),
        NationalityCount(ZONE_A, "group_alpha", Decimal(40)),
    )
    _refused("missing_nationality_margin", lambda: _split(nationality_rows=margin))


@pytest.mark.parametrize(
    "municipalities",
    [
        {},
        {CELL_A: "muni-missing"},
    ],
)
def test_each_missing_anchor_side_is_the_whole_word(
    municipalities: dict[int, str],
) -> None:
    _refused(
        "anchor_municipality_missing",
        lambda: _split(municipalities=municipalities),
    )


def test_a_municipality_in_ages_but_not_in_genders_is_refused() -> None:
    gendered = (GenderCount("male", Decimal(60), "muni-other"),)
    _refused(
        "anchor_municipality_missing",
        lambda: _split(genders_rows=gendered),
    )


def test_a_municipality_in_genders_but_not_in_ages_is_refused() -> None:
    aged = (AgeCount("15-24", Decimal(20), "muni-other"),)
    _refused(
        "anchor_municipality_missing",
        lambda: _split(ages_rows=aged),
    )


def test_visitor_parts_without_a_resident_key_still_split() -> None:
    rows, _flows = _split(
        home_people=_home(visitor={ZONE_A: Decimal("300")}, drop_resident=True)
    )
    assert rows


def test_resident_parts_without_a_visitor_key_still_split() -> None:
    rows, _flows = _split(
        home_people=_home(resident={ZONE_A: Decimal("300")}, drop_visitor=True)
    )
    parent = Decimal("300")
    for kind in ("age_band", "gender", "nationality_group"):
        total = sum((row.count for row in rows if row.split_kind == kind), Decimal(0))
        assert total == parent


def test_one_resident_person_is_kept_and_a_zero_person_zone_is_left_out() -> None:
    parts = {
        "resident": {ZONE_A: Decimal(0), ZONE_B: Decimal(1)},
        "visitor": {},
    }
    weights = dict(_nationality_weights(parts, nationality((ZONE_B,))))
    # 1 person times 60/100 and 40/100.
    assert weights["group_alpha"] == Fraction("0.6")
    assert weights["group_beta"] == Fraction("0.4")


def test_empty_visitor_counts_sum_to_nought_and_leave_resident_weights() -> None:
    weights = dict(
        _nationality_weights(
            {"resident": {ZONE_A: Decimal(10)}, "visitor": {}},
            nationality((ZONE_A,)),
        )
    )
    assert weights["group_alpha"] == Fraction(6)


def test_kinds_refuse_a_negative_panel_when_the_total_is_not_negative() -> None:
    _refused(
        "negative_count",
        lambda: _kinds(HOUR, None, Decimal(10), -1, AGES, GENDERS, NATION),
    )


def test_kinds_refuse_a_negative_total_when_the_panel_is_not_negative() -> None:
    _refused(
        "negative_count",
        lambda: _kinds(HOUR, None, Decimal(-1), 10, AGES, GENDERS, NATION),
    )


def test_a_parent_of_nought_writes_no_split_rows() -> None:
    assert _kinds(HOUR, None, Decimal(0), 4, AGES, GENDERS, NATION) == ()


def test_a_panel_of_nought_writes_no_split_rows() -> None:
    assert _kinds(HOUR, None, Decimal(4), 0, AGES, GENDERS, NATION) == ()


def test_a_parent_of_one_still_writes_split_rows() -> None:
    rows = _kinds(HOUR, None, Decimal(1), 4, AGES, GENDERS, NATION)
    assert rows
    assert (
        sum((row.count for row in rows if row.split_kind == "gender"), Decimal(0)) == 1
    )


def test_a_split_value_with_devices_and_a_nought_count_keeps_count_nought() -> None:
    """Panel 2, equal ages: 1 device each. Total 0.01 gives one hundredth to the first.

    The second value keeps 1 device and count 0.00, not a missing key and not 1.
    """
    rows = _kinds(HOUR, None, Decimal("0.01"), 2, AGES, GENDERS, NATION)
    age_rows = [row for row in rows if row.split_kind == "age_band"]
    counts = {row.split_value: row.count for row in age_rows}
    devices = {row.split_value: row.panel_devices for row in age_rows}
    assert devices == {"15-24": 1, "25-34": 1}
    assert counts["15-24"] == Decimal("0.01")
    assert counts["25-34"] == Decimal("0.00")


def test_a_nationality_count_of_nought_is_kept() -> None:
    margin = (
        NationalityCount(ZONE_A, "group_alpha", Decimal(0)),
        NationalityCount(ZONE_A, "group_beta", Decimal(10)),
    )
    rows, _flows = _split(nationality_rows=margin)
    assert rows


def test_a_home_people_count_of_nought_is_kept() -> None:
    rows, _flows = _split(
        home_people=_home(
            resident={ZONE_A: Decimal(0), ZONE_B: Decimal("300")},
        ),
        nationality_rows=nationality((ZONE_A, ZONE_B)),
    )
    assert rows


# --- finalize -------------------------------------------------------------


def test_situations_need_both_the_day_and_the_summer_flag() -> None:
    rows = tuple(
        _presence_row(CELL_A, hour, "10", 20, segment)
        for hour in (12, 13)
        for segment in ("resident", "worker", "visitor")
    )
    found = _situations(rows)
    lunch = [item for item in found if item.name == "weekday_lunch" and not item.summer]
    assert lunch
    # Summer lunch needs summer rows. A weekday row of the other summer flag is not enough.
    assert not [item for item in found if item.name == "weekday_lunch" and item.summer]
    other_day = tuple(replace(row, day_type="friday") for row in rows)
    assert not [
        item
        for item in _situations(other_day)
        if item.name == "weekday_lunch" and item.day_type == "weekday"
    ]


def test_event_labels_leave_out_a_foreign_day_and_keep_the_event_behind_it() -> None:
    computed = (
        ("weekday", "regular", 0, "visitor"),
        ("national_day", "regular", 0, "visitor"),
    )
    found = _labels_from_computation(computed)
    assert found == {("national_day", "visitor", 0)}


def test_situations_leave_out_a_short_cell_and_keep_the_complete_cell_behind_it() -> (
    None
):
    # Resident of CELL_A lacks hour 13. Worker and visitor are complete. A break
    # at the short resident would drop the two segments behind it.
    short_resident = (_presence_row(CELL_A, 12, "10", 20, "resident"),)
    complete_rest = tuple(
        _presence_row(CELL_A, hour, "10", 20, segment)
        for hour in (12, 13)
        for segment in ("worker", "visitor")
    )
    found = _situations((*short_resident, *complete_rest))
    lunch = [item for item in found if item.name == "weekday_lunch"]
    assert {item.segment for item in lunch} == {"worker", "visitor"}


def test_hourly_diagnostics_refusal_is_the_whole_word(tmp_path: Path) -> None:
    inputs, aggregates = fixture_aggregates(tmp_path)
    planted = replace(
        aggregates,
        aggregate_splits=AggregateSplits((), ()),
        withheld_flow_rows=1,
    )
    _refused("hourly_diagnostics", lambda: finalize_aggregates(inputs, planted))


def test_a_home_key_absent_from_the_presence_parents_is_a_joining_key(
    tmp_path: Path,
) -> None:
    inputs, aggregates = fixture_aggregates(tmp_path)
    parts = next(iter(aggregates.home_people.values()))
    planted = replace(
        aggregates,
        home_people={
            **aggregates.home_people,
            (CELL_B, "weekday", False, 0): parts,
        },
    )
    _refused("joining_key", lambda: finalize_aggregates(inputs, planted))


def test_a_home_key_that_is_not_a_tuple_is_a_joining_key(tmp_path: Path) -> None:
    inputs, aggregates = fixture_aggregates(tmp_path)
    parts = next(iter(aggregates.home_people.values()))
    planted = replace(aggregates, home_people={CELL_A: parts})
    _refused("joining_key", lambda: finalize_aggregates(inputs, planted))


def test_split_value_other_is_an_allowed_nationality_shape(tmp_path: Path) -> None:
    inputs, _aggregates = fixture_aggregates(tmp_path)
    row = _split_row(split_kind="nationality_group", split_value="other")
    _split_shapes(inputs, (row,), ())


@pytest.mark.parametrize(
    "row",
    [
        _flow_split(cell=CELL_A),
        _flow_split(origin_cell="71"),
        _flow_split(destination_cell="72"),
        _split_row(cell="101"),
        _split_row(origin_cell=CELL_A),
        _split_row(destination_cell=CELL_B),
        _split_row(day_type="dated-day"),
        _split_row(hour=24),
        _split_row(split_value="not-a-band"),
        _split_row(count=Decimal("-0.01")),
        _split_row(split_kind="not-a-kind"),
    ],
)
def test_each_split_shape_fault_alone_is_the_whole_word(
    tmp_path: Path, row: SplitCount
) -> None:
    inputs, _aggregates = fixture_aggregates(tmp_path)
    if row.cell is None:
        _refused("split_shape", lambda: _split_shapes(inputs, (), (row,)))
    else:
        _refused("split_shape", lambda: _split_shapes(inputs, (row,), ()))


def test_split_totals_skip_a_nought_parent_and_still_check_the_next() -> None:
    zero = PresenceCount(CELL_A, "weekday", False, 12, "resident", 0, Decimal(0))
    live = PresenceCount(CELL_B, "weekday", False, 12, "resident", 4, Decimal(4))
    good = (
        _split_row(
            cell=CELL_B,
            split_kind="age_band",
            split_value="15-24",
            count=Decimal(4),
            panel_devices=4,
        ),
        _split_row(
            cell=CELL_B,
            split_kind="gender",
            split_value="male",
            count=Decimal(4),
            panel_devices=4,
        ),
        _split_row(
            cell=CELL_B,
            split_kind="nationality_group",
            split_value="group_alpha",
            count=Decimal(4),
            panel_devices=4,
        ),
    )
    _split_totals((zero, live), (), good, ())
    bad = tuple(replace(row, count=Decimal(3)) for row in good)
    _refused("split_total_mismatch", lambda: _split_totals((zero, live), (), bad, ()))


def test_split_totals_check_a_parent_whose_total_is_one() -> None:
    live = PresenceCount(CELL_A, "weekday", False, 12, "resident", 4, Decimal(1))
    good = (
        _split_row(
            split_kind="age_band",
            split_value="15-24",
            count=Decimal(1),
            panel_devices=4,
        ),
        _split_row(
            split_kind="gender", split_value="male", count=Decimal(1), panel_devices=4
        ),
        _split_row(
            split_kind="nationality_group",
            split_value="group_alpha",
            count=Decimal(1),
            panel_devices=4,
        ),
    )
    _split_totals((live,), (), good, ())
    bad = tuple(replace(row, count=Decimal(0)) for row in good)
    _refused("split_total_mismatch", lambda: _split_totals((live,), (), bad, ()))


def test_split_totals_check_a_parent_whose_panel_is_one() -> None:
    live = PresenceCount(CELL_A, "weekday", False, 12, "resident", 1, Decimal(4))
    good = (
        _split_row(
            split_kind="age_band",
            split_value="15-24",
            count=Decimal(4),
            panel_devices=1,
        ),
        _split_row(
            split_kind="gender", split_value="male", count=Decimal(4), panel_devices=1
        ),
        _split_row(
            split_kind="nationality_group",
            split_value="group_alpha",
            count=Decimal(4),
            panel_devices=1,
        ),
    )
    _split_totals((live,), (), good, ())
    bad = tuple(replace(row, panel_devices=0) for row in good)
    _refused("split_total_mismatch", lambda: _split_totals((live,), (), bad, ()))


def test_split_totals_still_check_when_only_the_panel_is_nought() -> None:
    """Total 4 and panel 0: the or-guard skips. The and-fault would demand splits."""
    live = PresenceCount(CELL_A, "weekday", False, 12, "resident", 0, Decimal(4))
    _split_totals((live,), (), (), ())


def test_split_totals_still_check_when_only_the_total_is_nought() -> None:
    live = PresenceCount(CELL_A, "weekday", False, 12, "resident", 4, Decimal(0))
    _split_totals((live,), (), (), ())


def test_a_split_on_an_omitted_parent_is_the_whole_omitted_word() -> None:
    kept_presence = (
        _presence_row(CELL_A, 12, "10", 20, "resident"),
        _presence_row(CELL_A, 12, "10", 20, "worker"),
    )
    split = (_split_row(),)
    _refused(
        "split_parent_omitted",
        lambda: _kept_parents(kept_presence, (), split, ()),
    )


# --- panel ----------------------------------------------------------------


def test_stochastic_round_of_nought_is_nought() -> None:
    assert stochastic_round(Decimal(0), Decimal("0.5")) == 0


def test_stochastic_round_refuses_a_negative_value_with_the_whole_word() -> None:
    _refused(
        "negative_count", lambda: stochastic_round(Decimal("-0.1"), Decimal("0.5"))
    )


def test_zone_factor_refuses_a_negative_panel_with_the_whole_word() -> None:
    _refused("negative_count", lambda: zone_factor(Decimal(5), -1, Decimal(50)))


def test_penetration_above_one_is_the_whole_invalid_probability_word() -> None:
    _refused(
        "invalid_probability",
        lambda: draw_panel_devices(Decimal(10), Decimal("1.5"), Decimal("0.5")),
    )


def test_penetration_of_exactly_one_is_taken() -> None:
    assert draw_panel_devices(Decimal(8), Decimal(1), Decimal("0.2")) == 8


@pytest.mark.parametrize(
    ("residents", "panel"),
    [
        (Decimal(0), 3),
        (Decimal(3), 0),
        (Decimal(1), 1),
    ],
)
def test_zone_factor_takes_nought_and_one_on_each_side(
    residents: Decimal, panel: int
) -> None:
    if residents == 0:
        _refused("expansion_factor", lambda: zone_factor(residents, panel, Decimal(50)))
        return
    got = zone_factor(residents, panel, Decimal(50))
    if panel == 0:
        assert got is None
    else:
        assert got == residents / Decimal(panel)


def test_a_factor_below_one_is_the_whole_expansion_factor_word() -> None:
    _refused("expansion_factor", lambda: zone_factor(Decimal(3), 4, Decimal(50)))


def test_retain_keeps_a_split_whose_presence_cell_is_nought() -> None:
    presence = tuple(
        PresenceCount(0, "weekday", False, 12, segment, 20, Decimal(200))
        for segment in ("resident", "worker", "visitor")
    )
    split = (_split_row(cell=0),)
    kept = retain_feeds(presence, (), split, (), "A")
    assert kept.presence_splits == split
    assert kept.parameter_set == "A"


def test_retain_keeps_a_flow_split_whose_origin_or_destination_is_nought() -> None:
    flows = (FlowCount(0, 0, "weekday", False, 12, 20, Decimal(200)),)
    split = (_flow_split(origin_cell=0, destination_cell=0),)
    kept = retain_feeds((), flows, (), split, "A")
    assert kept.flow_splits == split


def test_retain_records_the_handed_parameter_set() -> None:
    kept = retain_feeds((), (), (), (), "B")
    assert kept.parameter_set == "B"
    assert kept.minimum == 30
