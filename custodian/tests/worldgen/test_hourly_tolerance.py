"""Hourly-shape tolerance from invented venue rows (decision 0062, F21)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import FrozenInstanceError, replace
from fractions import Fraction

import pytest
from custodian.tests.hourly_fixtures import busyness_rows, links
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.conformance.locate import repository_root
from eii_custodian.mobility.hourly import DAY_TYPES, pool_venue_shapes
from eii_custodian.mobility.models import (
    HOURS,
    BusynessRow,
    MobilityRefusal,
    VenueGroupLink,
)
from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.calibration.hourly_tolerance import (
    HourlyCell,
    HourlyTolerance,
    hourly_tolerance,
)
from eii_custodian.worldgen.employment.constants import (
    FIT_MIN_SHAPE_ROWS,
    FIT_PERCENT_SCALE,
)

# Decision 0062 section 8, V3: three invented venues over three hours.
# Indexes (20, 40, 40), (10, 10, 30) and (2, 3, 5) become the shares
# (1/5, 2/5, 2/5), (1/5, 1/5, 3/5) and (1/5, 3/10, 1/2).
# Leave-one-out: venue A against the mean of B and C, (1/5, 1/4, 11/20),
# largest gap 3/20; venue B against (1/5, 7/20, 9/20), largest gap 3/20;
# venue C against (1/5, 3/10, 1/2), largest gap 0. Median 3/20 of shares,
# 15 percentage points. Pooled shape (1/5, 3/10, 1/2). Flat (1/3, 1/3, 1/3).
# Flat gap 1/6 of shares, 50/3 points, which is above 15, so the cell is judged.
WORKED_A = (20, 40, 40)
WORKED_B = (10, 10, 30)
WORKED_C = (2, 3, 5)
WORKED_GAPS = (Fraction(15), Fraction(15), Fraction(0))
WORKED_TOLERANCE = Fraction(15)
WORKED_FLAT_GAP = Fraction(50, 3)
WORKED_POOLED = (Fraction(1, 5), Fraction(3, 10), Fraction(1, 2))

# Exactly at the tolerance: indexes (18, 37, 35), (18, 17, 55), (18, 27, 45).
# Shares (1/5, 37/90, 7/18), (1/5, 17/90, 11/18), (1/5, 3/10, 1/2).
# Gaps 1/6, 1/6 and 0 of shares; median 1/6; flat gap 1/6; 50/3 points.
EQUAL_A = (18, 37, 35)
EQUAL_B = (18, 17, 55)
EQUAL_C = (18, 27, 45)

SYN_A = "syn-venue-alpha"
SYN_B = "syn-venue-bravo"
SYN_C = "syn-venue-charlie"
SYN_D = "syn-venue-delta"
SYN_E = "syn-venue-echo"
SYN_F = "syn-venue-foxtrot"
SYN_G = "syn-venue-golf"
SYN_H = "syn-venue-hotel"
GROUP = "retail"
OTHER = "cafe"
THIRD = "park"
SMALLEST = FIT_MIN_SHAPE_ROWS
ROOT = repository_root()


def _rows(*venues: tuple[str, tuple[int, ...]], day: str = "monday") -> tuple:
    out: list[BusynessRow] = []
    for place, indexes in venues:
        out.extend(busyness_rows(place, indexes, day=day))
    return tuple(out)


def _links(*pairs: tuple[str, str]) -> tuple[VenueGroupLink, ...]:
    return links(*pairs)


def _worked_rows() -> tuple:
    return _rows((SYN_A, WORKED_A), (SYN_B, WORKED_B), (SYN_C, WORKED_C))


def _worked_links() -> tuple[VenueGroupLink, ...]:
    return _links((SYN_A, GROUP), (SYN_B, GROUP), (SYN_C, GROUP))


def _call(rows, group_links, smallest=SMALLEST, hours=3) -> HourlyTolerance:
    return hourly_tolerance(
        rows=rows, links=group_links, smallest=smallest, hours=hours
    )


def _cell(result: HourlyTolerance, group: str, day_type: str) -> HourlyCell:
    found = [
        cell
        for cell in result.cells
        if cell.group == group and cell.day_type == day_type
    ]
    assert len(found) == 1
    return found[0]


def _refusal(call) -> str:
    with pytest.raises(MobilityRefusal) as caught:
        call()
    return caught.value.reason


def _shapes_of(indexes: tuple[tuple[int, ...], ...]) -> list[tuple[Fraction, ...]]:
    rows = []
    for counts in indexes:
        total = sum(counts)
        rows.append(tuple(Fraction(value, total) for value in counts))
    return rows


def test_worked_case_of_the_decision() -> None:
    """Hand-worked C26 venues: gaps 15, 15 and 0, tolerance 15, cell judged."""
    result = _call(_worked_rows(), _worked_links())
    assert result.tolerance == WORKED_TOLERANCE
    assert type(result.tolerance) is Fraction
    weekday = _cell(result, GROUP, "weekday")
    assert weekday.kept_venues == SMALLEST
    assert weekday.word == "judged"
    assert WORKED_FLAT_GAP > WORKED_TOLERANCE
    assert tuple(cell.day_type for cell in result.cells) == DAY_TYPES * (
        len(result.cells) // len(DAY_TYPES)
    )


def test_two_cells_use_one_median_over_all_venues() -> None:
    """Own medians 50 and 0; one median over eight gaps is 0, not 25."""
    # Cafe: (1, 0, 0), (1, 0, 0), (0, 1, 0). Gaps 1/2, 1/2 and 1; median 1/2.
    # Retail: five copies of (1, 1, 2). Gaps all 0; median 0.
    # All gaps in points: 50, 50, 100, 0, 0, 0, 0, 0. Median 0.
    # Median of the two cell medians is 25; their mean is 25.
    cafe = _rows((SYN_A, (1, 0, 0)), (SYN_B, (1, 0, 0)), (SYN_C, (0, 1, 0)))
    retail = _rows(
        (SYN_D, (1, 1, 2)),
        (SYN_E, (1, 1, 2)),
        (SYN_F, (1, 1, 2)),
        (SYN_G, (1, 1, 2)),
        (SYN_H, (1, 1, 2)),
    )
    group_links = _links(
        (SYN_A, OTHER),
        (SYN_B, OTHER),
        (SYN_C, OTHER),
        (SYN_D, GROUP),
        (SYN_E, GROUP),
        (SYN_F, GROUP),
        (SYN_G, GROUP),
        (SYN_H, GROUP),
    )
    result = _call(cafe + retail, group_links)
    cafe_median = Fraction(50)
    retail_median = Fraction(0)
    median_of_medians = (cafe_median + retail_median) / 2
    assert cafe_median != retail_median
    assert result.tolerance == Fraction(0)
    assert result.tolerance != median_of_medians
    assert _cell(result, OTHER, "weekday").kept_venues == SMALLEST
    assert _cell(result, GROUP, "weekday").kept_venues == SMALLEST + 2
    assert _cell(result, OTHER, "weekday").word == "judged"
    assert _cell(result, GROUP, "weekday").word == "judged"


def test_three_two_and_none() -> None:
    """A group of three is judged; two and none give no gap and too_few_venues."""
    rows = (
        _worked_rows()
        + _rows((SYN_D, (1, 1, 2)), (SYN_E, (2, 2, 4)))
        + _rows((SYN_F, (0, 0, 0)))
    )
    group_links = _links(
        (SYN_A, GROUP),
        (SYN_B, GROUP),
        (SYN_C, GROUP),
        (SYN_D, OTHER),
        (SYN_E, OTHER),
        (SYN_F, THIRD),
    )
    result = _call(rows, group_links)
    assert result.tolerance == WORKED_TOLERANCE
    assert _cell(result, GROUP, "weekday").kept_venues == SMALLEST
    assert _cell(result, GROUP, "weekday").word == "judged"
    assert _cell(result, OTHER, "weekday").kept_venues == 2
    assert _cell(result, OTHER, "weekday").word == "too_few_venues"
    assert _cell(result, THIRD, "weekday").kept_venues == 0
    assert _cell(result, THIRD, "weekday").word == "too_few_venues"


def test_flat_equality_just_above_and_all_flat() -> None:
    """Equality with the flat gap passes; just above is judged; all-flat passes."""
    equal = _call(
        _rows((SYN_A, EQUAL_A), (SYN_B, EQUAL_B), (SYN_C, EQUAL_C)),
        _worked_links(),
    )
    assert equal.tolerance == WORKED_FLAT_GAP
    assert _cell(equal, GROUP, "weekday").word == "flat_passes"

    above = _call(_worked_rows(), _worked_links())
    assert above.tolerance == WORKED_TOLERANCE
    assert WORKED_FLAT_GAP > above.tolerance
    assert _cell(above, GROUP, "weekday").word == "judged"

    flat = _call(
        _rows((SYN_A, (1, 1, 1)), (SYN_B, (2, 2, 2)), (SYN_C, (3, 3, 3))),
        _worked_links(),
    )
    assert flat.tolerance == Fraction(0)
    assert _cell(flat, GROUP, "weekday").word == "flat_passes"


def test_flat_cell_gaps_stay_in_the_one_median() -> None:
    """Three zero gaps of a flat cell stay; the median of six gaps is 0, not 15."""
    rows = _worked_rows() + _rows(
        (SYN_D, (1, 1, 1)), (SYN_E, (1, 1, 1)), (SYN_F, (1, 1, 1))
    )
    group_links = _links(
        (SYN_A, GROUP),
        (SYN_B, GROUP),
        (SYN_C, GROUP),
        (SYN_D, OTHER),
        (SYN_E, OTHER),
        (SYN_F, OTHER),
    )
    result = _call(rows, group_links)
    assert result.tolerance == Fraction(0)
    assert result.tolerance != WORKED_TOLERANCE
    assert _cell(result, OTHER, "weekday").word == "flat_passes"
    assert _cell(result, GROUP, "weekday").word == "judged"


def test_another_order_changes_nothing() -> None:
    rows = _worked_rows()
    group_links = _worked_links()
    first = _call(rows, group_links)
    shuffled_rows = tuple(reversed(rows))
    shuffled_links = tuple(reversed(group_links))
    renamed = _rows(
        ("syn-venue-zulu", WORKED_A),
        ("syn-venue-yankee", WORKED_B),
        ("syn-venue-xray", WORKED_C),
    )
    renamed_links = _links(
        ("syn-venue-zulu", GROUP),
        ("syn-venue-yankee", GROUP),
        ("syn-venue-xray", GROUP),
    )
    assert _call(shuffled_rows, shuffled_links) == first
    assert _call(renamed, renamed_links) == first


def test_multiplying_one_venue_indexes_changes_nothing() -> None:
    """(2, 3, 5) times 2 stays inside 0..100 and keeps the same shares."""
    base = _call(_worked_rows(), _worked_links())
    scaled = _call(
        _rows((SYN_A, WORKED_A), (SYN_B, WORKED_B), (SYN_C, (4, 6, 10))),
        _worked_links(),
    )
    assert scaled == base


def test_agreement_with_loo_median_gap_and_shape_check() -> None:
    shapes = _shapes_of((WORKED_A, WORKED_B, WORKED_C))
    result = _call(_worked_rows(), _worked_links())
    share_tau = fit.loo_median_gap(shapes)
    assert result.tolerance == FIT_PERCENT_SCALE * share_tau
    assert _cell(result, GROUP, "weekday").word == "judged"
    assert fit.shape_check(WORKED_POOLED, shapes, share_tau) == fit.PASS
    pooled = pool_venue_shapes(_worked_rows(), _worked_links(), hours=3)
    day = next(item for item in pooled.days if item.day_type == "weekday")
    assert day.shares == WORKED_POOLED


def test_days_of_different_size_are_normalised_before_the_mean() -> None:
    """Day (1, 0, 0) and day (0, 10, 10) average to (1/2, 1/4, 1/4) after shares."""
    venue_a = busyness_rows(SYN_A, (1, 0, 0), day="monday") + busyness_rows(
        SYN_A, (0, 10, 10), day="thursday"
    )
    rows = venue_a + _rows((SYN_B, (1, 0, 0)), (SYN_C, (1, 0, 0)))
    result = _call(rows, _worked_links())
    # Venue A shape (1/2, 1/4, 1/4); B and C (1, 0, 0).
    # Mean of B,C = (1, 0, 0); gap of A = 1/2.
    # Mean of A,C = (3/4, 1/8, 1/8); gap of B = 1/4.
    # Mean of A,B = (3/4, 1/8, 1/8); gap of C = 1/4.
    # Median 1/4 of shares, 25 points.
    # Without per-day shares, A would be (1, 10, 10)/21 and the median would move.
    assert result.tolerance == Fraction(25)
    raw_a = (Fraction(1, 21), Fraction(10, 21), Fraction(10, 21))
    planted = [
        raw_a,
        (Fraction(1), Fraction(0), Fraction(0)),
        (Fraction(1), Fraction(0), Fraction(0)),
    ]
    planted_tau = FIT_PERCENT_SCALE * fit.loo_median_gap(planted)
    assert planted_tau != result.tolerance


def test_smallest_number_refuses_two_and_true() -> None:
    rows, group_links = _worked_rows(), _worked_links()
    assert (
        _refusal(lambda: _call(rows, group_links, smallest=2)) == "missing_calibration"
    )
    assert (
        _refusal(lambda: _call(rows, group_links, smallest=True))
        == "missing_calibration"
    )
    accepted = _call(rows, group_links, smallest=SMALLEST)
    assert accepted.tolerance == WORKED_TOLERANCE


def test_smallest_number_has_no_default_and_is_keyword_only() -> None:
    rows, group_links = _worked_rows(), _worked_links()
    with pytest.raises(TypeError):
        hourly_tolerance(rows, group_links, SMALLEST)  # type: ignore[misc]
    with pytest.raises(TypeError):
        hourly_tolerance(rows=rows, links=group_links)  # type: ignore[call-arg]


def test_no_venue_is_told() -> None:
    result = _call(_worked_rows(), _worked_links())
    text = repr(result) + str(result) + repr(result.cells)
    for name in (SYN_A, SYN_B, SYN_C):
        assert name not in text
    for shape in _shapes_of((WORKED_A, WORKED_B, WORKED_C)):
        assert str(shape) not in text
    assert "Fraction(0, 1)" not in text
    assert repr(WORKED_POOLED) not in text
    with pytest.raises(MobilityRefusal) as caught:
        _call(_worked_rows(), _links((SYN_A, GROUP), (SYN_B, GROUP)))
    blob = (
        repr(caught.value)
        + str(caught.value)
        + "".join(str(arg) for arg in caught.value.args)
    )
    assert caught.value.reason == "unmapped_category"
    assert SYN_A not in blob and SYN_C not in blob
    assert caught.value.__cause__ is None and caught.value.__context__ is None


@pytest.mark.parametrize("turned", (False, True))
def test_one_venue_under_two_groups_refuses_in_both_orders(turned: bool) -> None:
    rows = (
        *_worked_rows(),
        *_rows((SYN_D, EQUAL_A), (SYN_E, EQUAL_A), (SYN_F, EQUAL_A)),
    )
    good = (*_worked_links(), *_links((SYN_D, OTHER), (SYN_E, OTHER), (SYN_F, OTHER)))
    assert _call(rows, good).tolerance == 0
    twice = (*good, *_links((SYN_D, THIRD)))
    assert _refusal(lambda: _call(rows, twice[::-1] if turned else twice)) == (
        "unmapped_category"
    )
    assert _call(rows, (*good, good[3])) == _call(rows, good)


@pytest.mark.parametrize("turned", (False, True))
def test_one_hour_with_two_numbers_refuses_in_both_orders(turned: bool) -> None:
    rows = _worked_rows()
    other = (*rows, *_rows((SYN_C, (1, 3, 5)))[:1])
    assert _refusal(
        lambda: _call(other[::-1] if turned else other, _worked_links())
    ) == ("invalid_probability")
    assert _call((*rows, rows[-1]), _worked_links()) == _call(rows, _worked_links())


@pytest.mark.parametrize("own", (True, False))
def test_a_group_with_the_name_of_a_venue_refuses_without_the_name(own: bool) -> None:
    named = _links((SYN_A, SYN_A if own else SYN_B), (SYN_B, GROUP), (SYN_C, GROUP))
    with pytest.raises(MobilityRefusal) as caught:
        _call(_worked_rows(), named)
    assert caught.value.args == ("unmapped_category",)
    assert caught.value.__cause__ is None and caught.value.__context__ is None


@pytest.mark.parametrize(
    "told",
    (
        SYN_A + " ",
        " " + SYN_A,
        f"the hours of {SYN_A}",
        SYN_A.upper(),
        "syn-venue-of-nobody",
        GROUP + " ",
        GROUP.upper(),
    ),
)
def test_a_group_that_is_no_word_of_the_closed_list_refuses(told: str) -> None:
    """The groups are printed in the result; no text of a venue comes in by them."""
    named = _links((SYN_A, told), (SYN_B, GROUP), (SYN_C, GROUP))
    with pytest.raises(MobilityRefusal) as caught:
        _call(_worked_rows(), named)
    assert caught.value.args == ("unmapped_category",)
    assert caught.value.__cause__ is None and caught.value.__context__ is None


def test_a_venue_with_the_name_of_a_category_refuses() -> None:
    rows = _rows((OTHER, WORKED_A), (SYN_B, WORKED_B), (SYN_C, WORKED_C))
    named = _links((OTHER, GROUP), (SYN_B, GROUP), (SYN_C, GROUP))
    assert _call(rows, named).tolerance == WORKED_TOLERANCE
    named = (*named, *_links((SYN_D, OTHER)))
    assert _refusal(lambda: _call(rows, named)) == "unmapped_category"


@pytest.mark.parametrize(
    "field,value", [("day_of_week", []), ("hour", []), ("hour", {}), ("hour", True)]
)
def test_a_day_or_an_hour_of_another_type_refuses_by_its_code(field, value) -> None:
    rows = _worked_rows()
    broken = replace(rows[0])
    object.__setattr__(broken, field, value)
    assert (
        _refusal(lambda: _call((broken, *rows[1:]), _worked_links()))
        == "invalid_probability"
    )


@pytest.mark.parametrize("pair", ((SYN_A, ""), ("", GROUP), (SYN_A, 3), ((), GROUP)))
def test_a_link_that_is_no_pair_of_names_refuses(pair) -> None:
    refused = _links(*((SYN_B, GROUP), (SYN_C, GROUP), pair))
    assert _refusal(lambda: _call(_worked_rows(), refused)) == "unmapped_category"


def test_a_place_that_is_no_name_refuses() -> None:
    rows = _worked_rows()
    broken = (replace(rows[0], place_id=[SYN_A]), *rows[1:])
    assert _refusal(lambda: _call(broken, _worked_links())) == "invalid_probability"


def test_three_venues_below_a_smallest_number_of_four_give_no_number() -> None:
    result = _call(_worked_rows(), _worked_links(), smallest=4)
    assert result.tolerance is None
    assert {cell.word for cell in result.cells} == {"too_few_venues"}
    assert _cell(result, GROUP, "weekday").kept_venues == 3


def test_no_tolerance_out_of_nothing() -> None:
    rows = _rows((SYN_A, WORKED_A), (SYN_B, WORKED_B))
    group_links = _links((SYN_A, GROUP), (SYN_B, GROUP))
    result = _call(rows, group_links)
    assert result.tolerance is None
    assert result.cells
    assert all(cell.word == "too_few_venues" for cell in result.cells)
    zero = _call(
        _rows((SYN_A, (1, 1, 1)), (SYN_B, (1, 1, 1)), (SYN_C, (1, 1, 1))),
        _worked_links(),
    )
    assert zero.tolerance == Fraction(0)
    assert zero.tolerance is not None
    assert _cell(zero, GROUP, "weekday").word == "flat_passes"
    identical = _call(
        _rows((SYN_A, WORKED_A), (SYN_B, WORKED_A), (SYN_C, WORKED_A)),
        _worked_links(),
    )
    assert identical.tolerance == Fraction(0)
    assert _cell(identical, GROUP, "weekday").word == "judged"


def test_f21_still_ends_as_missing_tolerance() -> None:
    plan = fit.prepare_fit(fit.load_roster())
    summary = fit.evaluate_fit(
        plan,
        fit.FitInputs(),
        grant=fit.SandboxGrant(frozenset({"invented"}), "invented"),
        needed_mounts=frozenset({"invented"}),
        needed_role="invented",
    )
    gaps = {row.check_id: row.gap_reason for row in summary.gaps}
    assert gaps["F21"] == "MISSING_TOLERANCE"
    fit_text = (
        ROOT / "custodian/src/eii_custodian/worldgen/calibration/fit.py"
    ).read_text(encoding="utf-8")
    visitors = (ROOT / "custodian/src/eii_custodian/mobility/visitors.py").read_text(
        encoding="utf-8"
    )
    scorecard = (ROOT / "custodian/mobility/scorecard.yaml").read_text(encoding="utf-8")
    assert "hourly_tolerance" not in fit_text
    assert "hourly_tolerance" not in visitors
    assert "hourly_tolerance" not in scorecard


def test_cells_follow_sorted_groups_then_day_types() -> None:
    result = _call(_worked_rows(), _worked_links())
    assert tuple((cell.group, cell.day_type) for cell in result.cells) == tuple(
        (GROUP, day_type) for day_type in DAY_TYPES
    )


@pytest.mark.parametrize(
    "smallest,reason",
    [
        (False, "missing_calibration"),
        (0, "missing_calibration"),
        (1, "missing_calibration"),
        (-1, "missing_calibration"),
        (3.0, "missing_calibration"),
        ("3", "missing_calibration"),
        (None, "missing_calibration"),
    ],
)
def test_smallest_number_refuses_non_whole_and_below_three(smallest, reason) -> None:
    assert (
        _refusal(lambda: _call(_worked_rows(), _worked_links(), smallest=smallest))
        == reason
    )


def test_wrong_row_type_refuses_person_row() -> None:
    rows = list(_worked_rows())
    rows[0] = {"place_id": SYN_A}  # type: ignore[call-overload]
    assert _refusal(lambda: _call(tuple(rows), _worked_links())) == "person_row"


def test_wrong_link_type_refuses_person_row() -> None:
    bad = (VenueGroupLink(SYN_A, GROUP), {"place_id": SYN_B})
    assert _refusal(lambda: _call(_worked_rows(), bad)) == "person_row"


def test_unmapped_venue_refuses_unmapped_category() -> None:
    assert (
        _refusal(lambda: _call(_worked_rows(), _links((SYN_A, GROUP), (SYN_B, GROUP))))
        == "unmapped_category"
    )


def test_hour_outside_the_day_refuses_invalid_probability() -> None:
    rows = list(_worked_rows())
    bad = rows[0]
    rows[0] = BusynessRow(
        bad.place_id,
        bad.day_of_week,
        24,
        bad.busyness_index,
        bad.retrieved_on,
        bad.provider_updated_on,
        bad.source_id,
    )
    assert (
        _refusal(lambda: _call(tuple(rows), _worked_links())) == "invalid_probability"
    )


def test_index_above_the_row_range_refuses_invalid_probability() -> None:
    rows = list(_worked_rows())
    bad = rows[0]
    rows[0] = BusynessRow(
        bad.place_id,
        bad.day_of_week,
        bad.hour,
        101,
        bad.retrieved_on,
        bad.provider_updated_on,
        bad.source_id,
    )
    assert (
        _refusal(lambda: _call(tuple(rows), _worked_links())) == "invalid_probability"
    )


@settings(max_examples=40, deadline=None)
@given(st.permutations((0, 1, 2)))
def test_row_and_link_order_is_a_property(order: tuple[int, ...]) -> None:
    names = (SYN_A, SYN_B, SYN_C)
    indexes = (WORKED_A, WORKED_B, WORKED_C)
    rows = _rows(*((names[i], indexes[i]) for i in order))
    group_links = _links(*((names[i], GROUP) for i in reversed(order)))
    assert _call(rows, group_links) == _call(_worked_rows(), _worked_links())


def test_each_day_type_is_its_own_cell_and_the_floor_is_the_given_one() -> None:
    """Weekday gaps 15, 15, 0 and Friday gaps 0, 0, 0: the median of six is 0."""
    names = (SYN_A, SYN_B, SYN_C)
    group_links = _links(*((name, GROUP) for name in names), (SYN_D, OTHER))
    friday = _rows(*((name, (1, 1, 1)) for name in names), day="friday")
    result = _call(_worked_rows() + friday, group_links)
    assert result.tolerance == 0
    assert [(c.group, c.day_type, c.kept_venues, c.word) for c in result.cells] == [
        (OTHER, "weekday", 0, "too_few_venues"),
        (OTHER, "friday", 0, "too_few_venues"),
        (OTHER, "saturday", 0, "too_few_venues"),
        (GROUP, "weekday", 3, "judged"),
        (GROUP, "friday", 3, "flat_passes"),
        (GROUP, "saturday", 0, "too_few_venues"),
    ]
    four = (*names, SYN_E)
    more = _rows(*((name, (1, 1, 2)) for name in four), day="saturday")
    wide = _links(*((name, GROUP) for name in four))
    higher = _call(_worked_rows() + more, wide, smallest=4)
    assert higher.tolerance == 0
    assert [(c.kept_venues, c.word) for c in higher.cells] == [
        (3, "too_few_venues"),
        (0, "too_few_venues"),
        (4, "judged"),
    ]


def test_a_file_without_an_hour_never_makes_the_day_shorter() -> None:
    """23 of 24 hours in every venue: no day is kept, and no number comes out."""
    day = (*(1,) * 12, *(3,) * 12)
    names = (SYN_A, SYN_B, SYN_C)
    whole = _rows(*((name, day) for name in names))
    given = {"links": _worked_links(), "smallest": SMALLEST}
    full = hourly_tolerance(rows=whole, **given)
    assert (full.tolerance, _cell(full, GROUP, "weekday").word) == (0, "judged")
    short = tuple(row for row in whole if row.hour != HOURS - 1)
    result = hourly_tolerance(rows=short, **given)
    assert result.tolerance is None
    assert {cell.kept_venues for cell in result.cells} == {0}
    assert _refusal(lambda: _call(whole, _worked_links())) == "invalid_probability"


def test_result_is_frozen() -> None:
    result = _call(_worked_rows(), _worked_links())
    with pytest.raises(FrozenInstanceError):
        result.tolerance = Fraction(0)  # type: ignore[misc]
    assert type(result) is HourlyTolerance
    assert all(type(cell) is HourlyCell for cell in result.cells)


class _Changing(Sequence):
    """Yields its first items at the first walk and other ones at every later walk."""

    def __init__(self, first: tuple, later: tuple) -> None:
        self.first, self.later, self.walks = first, later, 0

    def __len__(self) -> int:
        return len(self.first)

    def __getitem__(self, index):
        return self.first[index]

    def __iter__(self):
        self.walks += 1
        return iter(self.first if self.walks == 1 else self.later)


def test_links_that_change_between_two_walks_name_no_venue() -> None:
    told = _links((SYN_A, SYN_A + " "), (SYN_B, GROUP), (SYN_C, GROUP))
    links = _Changing(_worked_links(), told)
    result = _call(_worked_rows(), links)
    assert result == _call(_worked_rows(), _worked_links())
    assert {cell.group for cell in result.cells} == {GROUP}
    assert links.walks == 1


def test_rows_that_change_between_two_walks_are_read_once() -> None:
    rows = _Changing(
        _worked_rows(),
        _rows((SYN_A, WORKED_B), (SYN_B, WORKED_B), (SYN_C, WORKED_B)),
    )
    assert _call(rows, _worked_links()) == _call(_worked_rows(), _worked_links())
    assert rows.walks == 1
