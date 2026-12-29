"""MTH-126 invented examples, refusal plants and whole-domain properties."""

from decimal import Decimal
from itertools import pairwise

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from eii_core.calc.firms_per_tower import CLASS_KEYS, TowerCount, _breaks
from eii_core.calc.layer_classes import (
    ClassInputError,
    equal_count_classes,
    positive_count,
)


@pytest.mark.parametrize(
    "value,expected",
    [
        (1, True),
        (0, False),
        (-1, False),
        (True, False),
        (Decimal("1"), False),
        (1.0, False),
        ("1", False),
        (None, False),
    ],
)
def test_positive_count(value, expected):
    assert positive_count(value) is expected


@given(st.lists(st.integers(1, 500), min_size=1, max_size=50))
def test_positions_reproduce_drawn_values_with_ties(values):
    pairs = [(f"key-{i}", value) for i, value in enumerate(values)]
    scale = equal_count_classes(pairs)
    position = getattr(scale, "position", None)
    assert callable(position)
    assert position(min(values) - 1) == "below"
    assert position(max(values) + 1) == "above"
    for key, value in pairs:
        assert position(value) == scale.classes[key]
    for first, second in pairwise(scale.breaks):
        assert position(Decimal(first.high) + Decimal("0.01")) == second.class_key


@given(st.integers(min_value=1))
def test_positive_count_respects_sign(value):
    assert positive_count(value) is True
    assert positive_count(-value) is False


@pytest.mark.parametrize(
    "pairs,expected",
    [
        (
            list(zip("abcdefghij", [1, 2, 2, 3, 5, 8, 8, 8, 13, 21], strict=True)),
            [(1, 2, "c"), (3, 3, "d"), (5, 5, "e"), (8, 8, "h"), (13, 21, "j")],
        ),
        (
            list(zip("abcdef", [1, 1, 1, 1, 1, 2], strict=True)),
            [(1, 1, "e"), (2, 2, "f")],
        ),
        (
            list(zip("abcdefghij", [1, 2, 2, 3, 3, 4, 4, 5, 5, 6], strict=True)),
            [(1, 2, "c"), (3, 3, "e"), (4, 4, "g"), (5, 5, "i"), (6, 6, "j")],
        ),
        (
            list(zip("abcdef", [1, 2, 3, 4, 5, 6], strict=True)),
            [(1, 1, "a"), (2, 2, "b"), (3, 3, "c"), (4, 4, "d"), (5, 6, "f")],
        ),
        (list(zip("pqrst", [4, 4, 4, 7, 7], strict=True)), [(4, 4, "r"), (7, 7, "t")]),
        ([("u", 9)], [(9, 9, "u")]),
    ],
)
def test_ruled_fixtures(pairs, expected):
    result = equal_count_classes(pairs)
    assert [(b.low, b.high, b.boundary_key) for b in result.breaks] == expected
    assert [b.class_key for b in result.breaks] == list(CLASS_KEYS[: len(expected)])
    assert result == equal_count_classes(list(reversed(pairs)))


@pytest.mark.parametrize(
    "pairs,reason",
    [
        ([], "class_input_empty"),
        ([("a", 1), ("a", 2)], "class_key_duplicate"),
        ([("a", True)], "class_value_type"),
        ([("a", 1.0)], "class_value_type"),
        ([("a", "1")], "class_value_type"),
        ([("a", Decimal("NaN"))], "class_value_nonfinite"),
        ([("a", Decimal("Infinity"))], "class_value_nonfinite"),
        ([("a", Decimal("-Infinity"))], "class_value_nonfinite"),
    ],
)
def test_guard_plants(pairs, reason):
    with pytest.raises(ClassInputError, match=reason) as error:
        equal_count_classes(pairs)
    assert str(error.value) == reason


def _keyed(values):
    return [(f"k{i:03}", value) for i, value in enumerate(values)]


def _sizes(result):
    held = list(result.classes.values())
    return [held.count(b.class_key) for b in result.breaks]


def _whole_fifths(count):
    """The four targets, counted and not divided: the most items that fit."""
    return [
        max(j for j in range(count + 1) if 5 * j <= i * count) for i in (1, 2, 3, 4)
    ]


@pytest.mark.parametrize(
    "values,sizes",
    [
        ([1] * 16 + [2] * 56 + [3] * 16, [16, 56, 16]),
        (
            sorted(
                [v for v in range(88) if v not in (17, 35, 52, 70)] + [16, 34, 51, 69]
            ),
            [18, 18, 17, 18, 17],
        ),
        ([v for v in range(8) for _ in range(11)], [22, 11, 22, 11, 22]),
        ([5] * 60 + list(range(10, 38)), [60, 10, 18]),
        (list(range(-14, 0)) + [5] * 60 + list(range(10, 24)), [14, 60, 14]),
        (list(range(-28, 0)) + [5] * 60, [17, 11, 60]),
        ([1, 2] + [3] * 86, [2, 86]),
    ],
)
def test_class_sizes_with_ties(values, sizes):
    assert len(values) == 88
    assert _sizes(equal_count_classes(_keyed(values))) == sizes


@given(st.lists(st.integers(0, 3), min_size=1, max_size=60))
@example([1, 1, 1, 1, 1, 2])
def test_one_class_only_when_all_equal(values):
    result = equal_count_classes(_keyed(values))
    assert (len(result.breaks) == 1) == (len(set(values)) == 1)


def _oracle_sizes(values):
    """Walk outward from each target, upward first; shares no code with the method."""
    ordered = sorted(values)
    count = len(ordered)
    edge = [0 < p < count and ordered[p - 1] != ordered[p] for p in range(count + 1)]
    cuts = set()
    for target in _whole_fifths(count) if any(edge) else []:
        for step in range(count + 1):
            if target + step <= count and edge[target + step]:
                cuts.add(target + step)
                break
            if target - step >= 0 and edge[target - step]:
                cuts.add(target - step)
                break
    marks = [0, *sorted(cuts), count]
    return [high - low for low, high in pairwise(marks)]


@given(st.lists(st.integers(0, 3), min_size=1, max_size=60))
@example([1, 1, 1, 1, 1, 2])
def test_cuts_are_the_nearest_boundaries(values):
    assert _sizes(equal_count_classes(_keyed(values))) == _oracle_sizes(values)


@given(
    st.one_of(
        st.lists(st.integers(-100, 100), min_size=1, max_size=80),
        st.lists(st.integers(-100, 100), min_size=1, max_size=80, unique=True),
    ),
    st.data(),
)
def test_partition_ties_permutation_and_existing_method(values, data):
    pairs = [(f"k{i:03}", value) for i, value in enumerate(values)]
    result = equal_count_classes(pairs)
    assert result == equal_count_classes(list(reversed(pairs)))
    assert result == equal_count_classes(data.draw(st.permutations(pairs)))
    assert result == equal_count_classes([(k, Decimal(v)) for k, v in pairs])
    assert set(result.classes) == {k for k, _ in pairs}
    for key, value in pairs:
        matching = [b for b in result.breaks if b.low <= value <= b.high]
        assert len(matching) == 1
        assert result.classes[key] == matching[0].class_key
    for left, right in zip(result.breaks, result.breaks[1:], strict=False):
        assert left.high < right.low
    old = _breaks([TowerCount(k, v, "", None, "none", ()) for k, v in pairs])
    ordered = sorted(values)
    tied = any(
        0 < t < len(ordered) and ordered[t - 1] == ordered[t]
        for t in _whole_fifths(len(ordered))
    )
    if tied:
        assert {b.boundary_tower for b in old} <= {
            b.boundary_key for b in result.breaks
        }
        assert len(result.breaks) >= len(old)
    else:
        assert [
            (b.class_key, b.low, b.high, b.boundary_key) for b in result.breaks
        ] == [(b.class_key, b.low, b.high, b.boundary_tower) for b in old]


@given(st.lists(st.integers(-100, 100), min_size=1, max_size=80))
def test_classes_ignore_the_scale_of_values(values):
    plain = equal_count_classes(_keyed(values))
    scaled = equal_count_classes(_keyed([3 * v + 7 for v in values]))
    assert scaled.classes == plain.classes
    assert [b.boundary_key for b in scaled.breaks] == [
        b.boundary_key for b in plain.breaks
    ]
