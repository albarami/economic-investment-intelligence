"""Invented two-step hourly shapes and the literal base compatibility oracle."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import FrozenInstanceError, asdict, replace
from fractions import Fraction
from types import SimpleNamespace

import pytest
from custodian.tests.hourly_fixtures import busyness_rows, cache_bytes, links
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.mobility.hourly import (
    DAY_TYPE_OF,
    DAY_TYPES,
    POOLED_LINEAGE,
    VenueDayShape,
    VenueShapes,
    _check_rows,
    apply_minimum_venues,
    pool_hourly_shape,
    pool_venue_shapes,
    pooled_shape_weights,
)
from eii_custodian.mobility.models import (
    HOURS,
    BusynessRow,
    CacheEntry,
    MobilityRefusal,
    PooledDayShape,
    PooledShapes,
    VenueGroupLink,
)


# Literal copy from base b8f9a422d7ec0f126880c6cb842eb74ccdc56bc6.
def old_pool_hourly_shape(
    rows: Sequence[object],
    links: Sequence[object],
    minimum: int | None,
    *,
    hours: int = HOURS,
    entry: CacheEntry | None = None,
) -> PooledShapes:
    """Pool kept venue-days into one shape per category group and day type.

    Every venue-day is normalized by its own daily sum, venue shapes are the
    mean over that venue's kept days of a day type, and venues are averaged
    with equal weight. Shares are the MTH-92 comparison form summing to one;
    weights are the SYN-86 generator form, share times the hour count, mean
    one. Groups below ``minimum`` keep the flat shape and are not anchors.
    """
    if type(minimum) is not int or minimum < 2:
        raise MobilityRefusal("missing_calibration")
    checked = _check_rows(rows)
    link: dict[str, str] = {}
    for item in links:
        if type(item) is not VenueGroupLink:
            raise MobilityRefusal("person_row")
        link[item.place_id] = item.category_group
    venue_days: dict[tuple[str, str], list[BusynessRow]] = defaultdict(list)
    for row in checked:
        if row.place_id not in link:
            raise MobilityRefusal("unmapped_category")
        if row.hour >= hours:
            raise MobilityRefusal("invalid_probability")
        venue_days[(row.place_id, row.day_of_week)].append(row)
    # venue -> day_type -> list of venue-day share vectors.
    venue_shape_days: dict[tuple[str, str], list[tuple[Fraction, ...]]] = defaultdict(
        list
    )
    for (place, day_name), day_rows in venue_days.items():
        counts = [0] * hours
        seen = [False] * hours
        for row in day_rows:
            counts[row.hour] = row.busyness_index
            seen[row.hour] = True
        if not all(seen):
            continue
        total = sum(counts)
        if total == 0:
            continue
        shares = tuple(Fraction(value, total) for value in counts)
        venue_shape_days[(place, DAY_TYPE_OF[day_name])].append(shares)
    # venue -> day_type -> venue shape (equal weight over kept venue-days).
    venue_shapes: dict[tuple[str, str], tuple[Fraction, ...]] = {}
    for key, days in venue_shape_days.items():
        venue_shapes[key] = tuple(
            Fraction(sum(day[h] for day in days), len(days)) for h in range(hours)
        )
    groups = sorted(set(link.values()))
    kept: dict[tuple[str, str], list[tuple[Fraction, ...]]] = defaultdict(list)
    for (place, day_type), shape in venue_shapes.items():
        kept[(link[place], day_type)].append(shape)
    out: list[PooledDayShape] = []
    sources = tuple(sorted({row.source_id for row in checked}))
    for group in groups:
        for day_type in DAY_TYPES:
            shapes = kept.get((group, day_type), [])
            if len(shapes) >= minimum:
                pooled = tuple(
                    Fraction(sum(shape[h] for shape in shapes), len(shapes))
                    for h in range(hours)
                )
                pooled_total = sum(pooled, Fraction(0))
                shares = tuple(value / pooled_total for value in pooled)
                weights = tuple(value * hours for value in shares)
                out.append(
                    PooledDayShape(group, day_type, shares, weights, len(shapes), True)
                )
            else:
                flat = tuple(Fraction(1, hours) for _ in range(hours))
                out.append(
                    PooledDayShape(
                        group,
                        day_type,
                        flat,
                        tuple(Fraction(1) for _ in range(hours)),
                        len(shapes),
                        False,
                    )
                )
    lineage = (
        ("mob.hourly_shape_by_category", "ANCHORED"),
        ("mob.hourly_shape_min_venues", "ASSUMED"),
    )
    retrieved = tuple(sorted({row.retrieved_on for row in checked}))
    return PooledShapes(tuple(out), minimum, sources, lineage, entry, retrieved)


ENTRY = cache_bytes("invented.bin", b"invented venue rows")
VENUE_LINEAGE = (("mob.hourly_shape_by_category", "ANCHORED"),)


def _fixture():
    rows = busyness_rows("invented-a", (10, 20, 30, 40)) + busyness_rows(
        "invented-b", (20, 40, 60, 80)
    )
    return rows, links(("invented-a", "retail"), ("invented-b", "retail"))


def _shapes():
    rows, groups = _fixture()
    return pool_venue_shapes(rows, groups, hours=4, entry=ENTRY)


def test_syn86_two_steps_exact_fractions():
    shapes = _shapes()
    assert shapes.days[0] == VenueDayShape(
        "retail",
        "weekday",
        2,
        (Fraction(1, 10), Fraction(1, 5), Fraction(3, 10), Fraction(2, 5)),
    )
    pooled = apply_minimum_venues(shapes, 2)
    assert pooled.days[0].weights == (
        Fraction(2, 5),
        Fraction(4, 5),
        Fraction(6, 5),
        Fraction(8, 5),
    )
    assert pooled.days[0].shares == shapes.days[0].shares
    assert all(type(value) is Fraction for value in pooled.days[0].weights)
    assert pooled_shape_weights(pooled)


def test_three_venues_all_day_types_hand_computed():
    rows = (
        busyness_rows("invented-a", (10, 0, 0, 0))
        + busyness_rows("invented-a", (0, 2, 0, 0), day="thursday")
        + busyness_rows("invented-b", (1, 1, 1, 1))
        + busyness_rows("invented-c", (0, 0, 9))  # missing hour
        + busyness_rows("invented-a", (0, 20, 0, 0), day="friday")
        + busyness_rows("invented-b", (0, 0, 3, 0), day="friday")
        + busyness_rows("invented-c", (0, 0, 0, 7), day="friday")
        + busyness_rows("invented-a", (1, 0, 0, 0), day="saturday")
        + busyness_rows("invented-b", (0, 1, 0, 0), day="saturday")
        + busyness_rows("invented-c", (0, 0, 0, 0), day="saturday")
    )
    groups = links(*((f"invented-{name}", "retail") for name in "abc"))
    shapes = pool_venue_shapes(rows, groups, hours=4)
    assert shapes.days == (
        VenueDayShape(
            "retail",
            "weekday",
            2,
            (Fraction(3, 8), Fraction(3, 8), Fraction(1, 8), Fraction(1, 8)),
        ),
        VenueDayShape(
            "retail",
            "friday",
            3,
            (Fraction(0), Fraction(1, 3), Fraction(1, 3), Fraction(1, 3)),
        ),
        VenueDayShape(
            "retail",
            "saturday",
            2,
            (Fraction(1, 2), Fraction(1, 2), Fraction(0), Fraction(0)),
        ),
    )


def test_single_and_empty_groups_never_expose_a_venue_shape():
    own = (Fraction(1, 10), Fraction(1, 5), Fraction(3, 10), Fraction(2, 5))
    shapes = pool_venue_shapes(
        busyness_rows("invented-solo", (10, 20, 30, 40)),
        links(("invented-solo", "solo"), ("invented-empty", "empty")),
        hours=4,
    )
    assert tuple(
        (day.category, day.day_type, day.kept_venues) for day in shapes.days
    ) == (
        ("empty", "weekday", 0),
        ("empty", "friday", 0),
        ("empty", "saturday", 0),
        ("solo", "weekday", 1),
        ("solo", "friday", 0),
        ("solo", "saturday", 0),
    )
    assert all(day.shares is None for day in shapes.days)
    assert own not in tuple(day.shares for day in shapes.days)
    assert repr(own) not in repr(shapes)
    assert "invented-solo" not in repr(shapes)
    with pytest.raises(FrozenInstanceError):
        shapes.hours = 1
    with pytest.raises(FrozenInstanceError):
        shapes.days[0].kept_venues = 1


def _boundary_shapes():
    rows = ()
    groups = []
    for count in (2, 3, 4):
        for index in range(count):
            name = f"invented-{count}-{index}"
            rows += busyness_rows(name, (1, 3))
            groups.append((name, f"group-{count}"))
    return pool_venue_shapes(rows, links(*groups), hours=2, entry=ENTRY)


def test_minimum_boundary_keeps_equality_and_above():
    pooled = apply_minimum_venues(_boundary_shapes(), 3)
    assert tuple(
        (day.kept_venues, day.pooled, day.shares, day.weights)
        for day in pooled.days
        if day.day_type == "weekday"
    ) == (
        (2, False, (Fraction(1, 2), Fraction(1, 2)), (Fraction(1), Fraction(1))),
        (3, True, (Fraction(1, 4), Fraction(3, 4)), (Fraction(1, 2), Fraction(3, 2))),
        (4, True, (Fraction(1, 4), Fraction(3, 4)), (Fraction(1, 2), Fraction(3, 2))),
    )


def test_one_pool_can_receive_two_minimums_without_mutation():
    shapes = _boundary_shapes()
    before = asdict(shapes)
    two = apply_minimum_venues(shapes, 2)
    three = apply_minimum_venues(shapes, 3)
    assert asdict(shapes) == before
    assert tuple(
        (a.category, a.day_type)
        for a, b in zip(two.days, three.days, strict=True)
        if a != b
    ) == (("group-2", "weekday"),)
    assert two.minimum == 2 and three.minimum == 3


@st.composite
def _tables(draw):
    hours = draw(st.integers(min_value=1, max_value=4))
    groups = links(
        *(
            (f"invented-{i}", group)
            for i, group in enumerate(
                draw(
                    st.lists(
                        st.sampled_from(("retail", "other")), min_size=0, max_size=5
                    )
                )
            )
        )
    )
    specs = draw(
        st.lists(
            st.tuples(
                st.integers(min_value=0, max_value=5),
                st.sampled_from(("sunday", "monday", "thursday", "friday", "saturday")),
                st.lists(
                    st.integers(min_value=0, max_value=100), min_size=0, max_size=4
                ),
            ),
            min_size=0,
            max_size=12,
        )
    )
    if draw(st.booleans()):
        specs = [
            (
                i,
                day,
                draw(
                    st.lists(
                        st.integers(min_value=0, max_value=100),
                        min_size=hours,
                        max_size=hours,
                    )
                ),
            )
            for i in range(len(groups))
            for day in ("monday", "thursday", "friday", "saturday")
        ]
    rows = tuple(
        row
        for place, day, indices in specs
        for row in busyness_rows(f"invented-{place}", tuple(indices), day=day)
    )
    fault = draw(st.sampled_from(("none", "none", "row", "link", "index")))
    if fault == "row":
        rows = (*rows, object())
    elif fault == "link":
        groups = (*groups, object())
    elif fault == "index":
        rows = (
            *rows,
            BusynessRow(
                "invented-0", "monday", 0, -1, "2025-12-01", None, "busy_besttime"
            ),
        )
    return rows, groups, hours


@settings(max_examples=150, deadline=None, derandomize=True)
@given(table=_tables(), minimum=st.integers(min_value=2, max_value=5))
@example(table=((), (), 4), minimum=2)
@example(table=(*_fixture(), 4), minimum=2)
def test_old_answer_field_by_field_or_same_refusal(table, minimum):
    rows, groups, hours = table
    try:
        expected = old_pool_hourly_shape(
            rows, groups, minimum, hours=hours, entry=ENTRY
        )
    except MobilityRefusal as expected_error:
        with pytest.raises(MobilityRefusal) as actual_error:
            pool_hourly_shape(rows, groups, minimum, hours=hours, entry=ENTRY)
        assert actual_error.value.reason == expected_error.reason
    else:
        actual = pool_hourly_shape(rows, groups, minimum, hours=hours, entry=ENTRY)
        assert asdict(actual) == asdict(expected)


@pytest.mark.parametrize(
    "minimum", [None, True, False, 2.0, "2", Fraction(2), -1, 0, 1]
)
def test_step_two_refuses_invalid_minimum(minimum):
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        apply_minimum_venues(_shapes(), minimum)


def test_step_two_refuses_wrong_result_type():
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        apply_minimum_venues(SimpleNamespace(**vars(_shapes())), 2)


def test_step_two_refuses_subclass():
    class OtherShapes(VenueShapes):
        pass

    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        apply_minimum_venues(OtherShapes(**vars(_shapes())), 2)


@pytest.mark.parametrize(
    "fault",
    [
        "lineage",
        "assumed_lineage",
        "duplicate",
        "missing_day",
        "unknown_day",
        "fractional_count",
        "boolean_count",
        "negative_count",
        "one_with_shares",
        "zero_with_shares",
        "missing_shares",
        "length",
        "negative_share",
        "sum",
        "float_share",
        "integer_share",
        "mutable_shares",
        "mutable_days",
        "day_type",
        "zero_hours",
        "boolean_hours",
        "fractional_hours",
        "category_type",
        "day_name_type",
    ],
)
def test_step_two_refuses_invalid_shape(fault):
    shapes = _shapes()
    day = shapes.days[0]
    if fault == "lineage":
        shapes = replace(shapes, lineage=())
    elif fault == "assumed_lineage":
        shapes = replace(shapes, lineage=POOLED_LINEAGE)
    elif fault == "duplicate":
        shapes = replace(shapes, days=(*shapes.days, day))
    elif fault == "missing_day":
        shapes = replace(shapes, days=shapes.days[:-1])
    elif fault == "mutable_days":
        shapes = replace(shapes, days=list(shapes.days))
    elif fault.endswith("hours"):
        # No day can mask a structural-hour refusal with a vector-length fault.
        shapes = replace(
            shapes,
            days=(),
            hours={
                "zero_hours": 0,
                "boolean_hours": True,
                "fractional_hours": Fraction(4),
            }[fault],
        )
    elif fault in ("boolean_count", "negative_count"):
        # Change a zero-venue day only, keeping its withheld shares valid.
        changed = replace(
            shapes.days[1], kept_venues=True if fault == "boolean_count" else -1
        )
        shapes = replace(shapes, days=(day, changed, shapes.days[2]))
    else:
        changes = {
            "category_type": {"category": type("OtherName", (str,), {})(day.category)},
            "day_name_type": {"day_type": type("OtherName", (str,), {})(day.day_type)},
            "unknown_day": {"day_type": "holiday"},
            "fractional_count": {"kept_venues": Fraction(2)},
            "boolean_count": {"kept_venues": True},
            "negative_count": {"kept_venues": -1},
            "one_with_shares": {"kept_venues": 1},
            "zero_with_shares": {"kept_venues": 0},
            "missing_shares": {"shares": None},
            "length": {"shares": (Fraction(1, 3),) * 3},
            "negative_share": {
                "shares": (Fraction(-1), Fraction(2), Fraction(0), Fraction(0))
            },
            "sum": {"shares": (Fraction(1, 2),) * 4},
            "float_share": {"shares": (0.25,) * 4},
            "integer_share": {"shares": (1, 0, 0, 0)},
            "mutable_shares": {"shares": list(day.shares)},
        }
        changed = (
            SimpleNamespace(**vars(day))
            if fault == "day_type"
            else replace(day, **changes[fault])
        )
        days = (changed, *shapes.days[1:])
        shapes = replace(shapes, days=days)
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        apply_minimum_venues(shapes, 2)


def test_step_one_cannot_enter_generator():
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        pooled_shape_weights(_shapes())


def test_lineage_and_source_metadata_are_separate():
    rows, groups = _fixture()
    rows = (
        replace(rows[0], source_id="invented-other", retrieved_on="2025-12-02"),
        *rows[1:],
    )
    shapes = pool_venue_shapes(rows, groups, hours=4, entry=ENTRY)
    assert shapes.lineage == VENUE_LINEAGE
    assert shapes.hours == 4
    assert shapes.source_ids == ("busy_besttime", "invented-other")
    assert shapes.input_entry is ENTRY
    assert shapes.retrieved_on == ("2025-12-01", "2025-12-02")
    pooled = apply_minimum_venues(shapes, 2)
    assert pooled.lineage == POOLED_LINEAGE
    assert pooled.source_ids == shapes.source_ids
    assert pooled.input_entry is shapes.input_entry
    assert pooled.retrieved_on == shapes.retrieved_on


def test_invalid_minimum_precedes_invalid_rows():
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        pool_hourly_shape((object(),), (), 1)


@pytest.mark.parametrize(
    ("rows", "groups", "hours", "reason"),
    [
        ((object(),), (), 4, "person_row"),
        ((), (object(),), 4, "person_row"),
        (busyness_rows("invented-a", (1,)), (), 4, "unmapped_category"),
        (
            busyness_rows("invented-a", (1, 2)),
            links(("invented-a", "retail")),
            1,
            "invalid_probability",
        ),
    ],
)
def test_step_one_keeps_existing_refusals(rows, groups, hours, reason):
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        pool_venue_shapes(rows, groups, hours=hours)


def test_empty_input_has_no_days_and_keeps_structural_hours():
    shapes = pool_venue_shapes((), ())
    assert shapes.hours == HOURS
    assert shapes.days == ()
    assert apply_minimum_venues(shapes, 2) == old_pool_hourly_shape((), (), 2)
