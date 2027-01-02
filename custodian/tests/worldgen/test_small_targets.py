"""Invented person counts; hand-worked cases of decision 0326 items 4 and 5."""

from decimal import Decimal
from fractions import Fraction

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.small_targets import (
    small_total,
    split_cells,
    split_whole,
)


@pytest.mark.parametrize(
    "full,factor,expected",
    [
        (5, Fraction(1, 2), 3),  # 5/2 = 2 + 1/2, half upwards gives 3.
        (24000, Fraction(1, 100), 240),  # 24000/100 = 240 exactly.
        (7, Fraction(1), 7),  # Multiplication by one leaves seven people.
        (5, Fraction(1, 4), 1),  # 5/4 = 1 + 1/4, below half.
        (7, Fraction(1, 4), 2),  # 7/4 = 1 + 3/4, above half.
        # The odd whole number divided by two is a half; no float may lose it.
        (10**40 + 1, Fraction(1, 2), 5 * 10**39 + 1),
    ],
)
def test_t1_total(full, factor, expected):
    assert small_total(full, factor, required=True) == expected


@pytest.mark.parametrize("full", [0, 1])
def test_t1_empty(full):
    # Zero, and 1/100 of one person, both round to zero.
    with pytest.raises(WorldRefusal, match=r"^SMALL_EMPTY$"):
        small_total(full, Fraction(1, 100), required=True)
    assert small_total(full, Fraction(1, 100), required=False) == 0


@pytest.mark.parametrize(
    "factor",
    [
        0.5,
        True,
        False,
        "1/2",
        Fraction(0),
        Fraction(-1),
        Fraction(2),
        0,
        1,
        None,
        Decimal("0.5"),
    ],
)
def test_t2_factor(factor):
    with pytest.raises(WorldRefusal, match=r"^RECORD_SCALE$"):
        small_total(5, factor, required=True)


@pytest.mark.parametrize("reverse", [False, True])
def test_t3_different_remainders(reverse):
    weights = dict(reversed([("a", 1), ("b", 2)])) if reverse else {"a": 1, "b": 2}
    # Two people: exact 2/3, 4/3; floors 0, 1. The remainder 2/3 wins.
    counts = split_whole(2, weights, None)
    assert counts == {"a": 1, "b": 1}
    assert sum(counts.values()) == 2


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("order,winner", [(None, "a"), (("b", "a"), "b")])
def test_t3_equal_remainders(reverse, order, winner):
    weights = {"b": Fraction(1, 2), "a": Fraction(1, 2)}
    if reverse:
        weights = dict(reversed(list(weights.items())))
    # One person: exact 1/2 each. The first declared (else sorted) key wins.
    counts = split_whole(1, weights, order)
    assert counts[winner] == 1
    assert counts["b" if winner == "a" else "a"] == 0
    assert tuple(counts) == (order if order is not None else ("a", "b"))


def test_t3_zero():
    # No people means all zeros, including an empty group.
    assert split_whole(0, {"b": 0, "a": 0}, None) == {"a": 0, "b": 0}
    assert split_whole(0, {}, None) == {}


@pytest.mark.parametrize(
    "weights,total,minimum,expected,lost",
    [
        # Exact 2,4,4: remove 2; redistribute ten in ratio 4:4 -> 5,5.
        (
            {"a": 2, "b": 4, "c": 4},
            10,
            {"a": 3, "b": 3, "c": 3},
            {"a": 0, "b": 5, "c": 5},
            ("a",),
        ),
        # Exact 1,1,8: both ones fall together, leaving all ten in c.
        (
            {"a": 1, "b": 1, "c": 8},
            10,
            {"a": 2, "b": 2, "c": 2},
            {"a": 0, "b": 0, "c": 10},
            ("a", "b"),
        ),
        # Exact 3,3,4: both threes fall. Sequential removal would keep b:
        # after removing a alone, b would have 30/7, above four.
        (
            {"a": 3, "b": 3, "c": 4},
            10,
            {"a": 4, "b": 4, "c": 4},
            {"a": 0, "b": 0, "c": 10},
            ("a", "b"),
        ),
        # After removing 3: 19*4/16=19/4, 19*12/16=57/4 -> 5,14.
        # Equal redistribution instead gives 11/2,27/2 -> 6,13.
        (
            {"a": 3, "b": 4, "c": 12},
            19,
            {"a": 4, "b": 4, "c": 4},
            {"a": 0, "b": 5, "c": 14},
            ("a",),
        ),
        # Equality stays: exact 3 and 7, both meet the minimum of three.
        ({"a": 3, "b": 7}, 10, {"a": 3, "b": 3}, {"a": 3, "b": 7}, ()),
        # Exact 7/4 and 9/4: a falls even though it would round up to two.
        ({"a": 7, "b": 9}, 4, {"a": 2, "b": 2}, {"a": 0, "b": 4}, ("a",)),
        # An initially zero share never loses anyone and is not listed.
        ({"a": 0, "b": 4}, 4, {"a": 3, "b": 3}, {"a": 0, "b": 4}, ()),
    ],
)
@pytest.mark.parametrize("reverse", [False, True])
def test_t4_thin_cells(weights, total, minimum, expected, lost, reverse):
    if reverse:
        weights = dict(reversed(list(weights.items())))
    counts, removed = split_cells(total, weights, minimum, upper=None, order=None)
    assert counts == expected
    assert removed == lost
    assert len(removed) == len(set(removed))


def test_t4_removed_order():
    # Three and three both fall below four; declared b,a,c orders the loss list.
    assert split_cells(
        10,
        {"a": 3, "b": 3, "c": 4},
        {"a": 4, "b": 4, "c": 4},
        upper=None,
        order=("b", "a", "c"),
    ) == ({"b": 0, "a": 0, "c": 10}, ("b", "a"))


def test_t4_zero():
    # No initially positive share means no removals, even with positive minima.
    assert split_cells(0, {"a": 0}, {"a": 3}, upper={"a": 0}, order=None) == (
        {"a": 0},
        (),
    )
    assert split_cells(0, {}, {}, upper={}, order=None) == ({}, ())


def test_t4_no_minimum():
    # One person in two equal parts: a wins the sorted tie, with no thin cells.
    assert split_cells(1, {"b": 1, "a": 1}, None, upper=None, order=None) == (
        {"a": 1, "b": 0},
        (),
    )


def test_t5_no_cell():
    # Two people shared equally give one each, both below two: no survivor.
    with pytest.raises(WorldRefusal, match=r"^SMALL_CAPACITY$"):
        split_cells(2, {"a": 1, "b": 1}, {"a": 2, "b": 2}, upper=None, order=None)


def test_t5_upper():
    # Exact 2,4,4 with minimum three -> 0,5,5; four cannot hold five.
    with pytest.raises(WorldRefusal, match=r"^SMALL_CAPACITY$"):
        split_cells(
            10,
            {"a": 2, "b": 4, "c": 4},
            {"a": 3, "b": 3, "c": 3},
            upper={"a": 10, "b": 4, "c": 10},
            order=None,
        )
    assert split_cells(
        10,
        {"a": 2, "b": 4, "c": 4},
        {"a": 3, "b": 3, "c": 3},
        upper={"a": 0, "b": 5, "c": 5},
        order=None,
    ) == ({"a": 0, "b": 5, "c": 5}, ("a",))


def test_t5_fractional_minimum():
    # Exact 3/2 each meets minimum 3/2, but one rounded cell has only one.
    # A whole-person split cannot meet both minima and must refuse once.
    with pytest.raises(WorldRefusal, match=r"^SMALL_CAPACITY$"):
        split_cells(
            3,
            {"a": 1, "b": 1},
            {"a": Fraction(3, 2), "b": Fraction(3, 2)},
            upper=None,
            order=None,
        )


@pytest.mark.parametrize("full", [-1, True, 1.0, Fraction(1), "1", None])
def test_t6_full(full):
    with pytest.raises(WorldRefusal, match=r"^SMALL_SHAPE$"):
        small_total(full, Fraction(1), required=True)


def test_t6_required():
    with pytest.raises(WorldRefusal, match=r"^SMALL_SHAPE$"):
        small_total(1, Fraction(1), required=1)


@pytest.mark.parametrize("total", [-1, True, 1.0, Fraction(1), "1", None])
@pytest.mark.parametrize("cells", [False, True])
def test_t6_total(total, cells):
    with pytest.raises(WorldRefusal, match=r"^SMALL_SHAPE$"):
        if cells:
            split_cells(total, {"a": 1}, {"a": 0}, upper=None, order=None)
        else:
            split_whole(total, {"a": 1}, None)


@pytest.mark.parametrize(
    "weights",
    [
        None,
        [("a", 1)],
        {1: 1},
        {True: 1},
        {"a": True},
        {"a": 1.0},
        {"a": "1"},
        {"a": -1},
        {"a": Fraction(-1, 2)},
        {"a": 0},
        {},
    ],
)
def test_t6_weights(weights):
    with pytest.raises(WorldRefusal, match=r"^SMALL_SHAPE$"):
        split_whole(1, weights, None)


def test_t6_empty_group():
    # A positive total cannot be apportioned to an empty group.
    with pytest.raises(WorldRefusal) as caught:
        split_whole(1, {}, None)
    assert str(caught.value) == "SMALL_SHAPE"


@pytest.mark.parametrize(
    "case,code",
    [
        ("scale", "RECORD_SCALE"),
        ("mass", "SMALL_SHAPE"),
        ("survivors", "SMALL_CAPACITY"),
    ],
)
def test_t6_guard_reason(case, code):
    # Keep an explicit assertion for the refusal type even if arithmetic raises
    # a different exception after a guard is planted out.
    caught = None
    try:
        if case == "scale":
            small_total(1, Fraction(2), required=True)
        elif case == "mass":
            split_whole(1, {"a": 0}, None)
        else:
            split_cells(2, {"a": 1, "b": 1}, {"a": 2, "b": 2}, upper=None, order=None)
    except Exception as error:
        caught = error
    assert isinstance(caught, WorldRefusal)
    assert caught.args == (code,)


@pytest.mark.parametrize(
    "order",
    [("a",), ("a", "a"), ("a", "b", "c"), ("a", True), ("a", 1.0), "ab", {"a", "b"}, 1],
)
def test_t6_order(order):
    with pytest.raises(WorldRefusal, match=r"^SMALL_SHAPE$"):
        split_whole(1, {"a": 1, "b": 1}, order)


@pytest.mark.parametrize("field", ["minimum", "upper"])
@pytest.mark.parametrize(
    "value",
    [
        {},
        {"a": 0, "b": 0},
        {1: 0},
        {"a": True},
        {"a": 1.0},
        {"a": "0"},
        {"a": -1},
        {"a": Fraction(-1, 2)},
        [("a", 0)],
    ],
)
def test_t6_bounds(field, value):
    arguments = {"minimum": {"a": 0}, "upper": {"a": 1}, "order": None}
    arguments[field] = value
    with pytest.raises(WorldRefusal, match=r"^SMALL_SHAPE$"):
        split_cells(1, {"a": 1}, **arguments)


@st.composite
def groups(draw):
    size = draw(st.integers(min_value=1, max_value=8))
    keys = tuple(f"cell-{index}" for index in range(size))
    weights = dict(
        zip(
            keys,
            draw(
                st.lists(
                    st.one_of(
                        st.integers(min_value=0, max_value=20),
                        st.fractions(min_value=0, max_value=20, max_denominator=13),
                    ),
                    min_size=size,
                    max_size=size,
                )
            ),
            strict=True,
        )
    )
    # A positive first weight makes every positive-total group well-shaped.
    weights[keys[0]] = draw(st.integers(min_value=1, max_value=20))
    minima = dict(
        zip(
            keys,
            draw(
                st.lists(
                    st.integers(min_value=0, max_value=20), min_size=size, max_size=size
                )
            ),
            strict=True,
        )
    )
    order = draw(st.one_of(st.none(), st.permutations(keys)))
    arrival = draw(st.permutations(keys))
    total = draw(st.integers(min_value=0, max_value=10000))
    return total, weights, minima, order, arrival


@given(groups())
def test_t7_cells_properties(case):
    total, weights, minimum, order, arrival = case
    keys = tuple(sorted(weights)) if order is None else tuple(order)
    exact = {
        key: Fraction(total) * value / sum(weights.values())
        for key, value in weights.items()
    }
    # Declarative loss set, independent of allocation or any iterative removal.
    lost = tuple(key for key in keys if 0 < exact[key] < minimum[key])
    survivor_weight = sum(value for key, value in weights.items() if key not in lost)
    if total and not survivor_weight:
        with pytest.raises(WorldRefusal, match=r"^SMALL_CAPACITY$"):
            split_cells(total, weights, minimum, upper=None, order=order)
        return
    counts, removed = split_cells(total, weights, minimum, upper=None, order=order)
    assert sum(counts.values()) == total
    assert all(type(value) is int and value >= 0 for value in counts.values())
    assert removed == lost
    for key in keys:
        if key in lost:
            assert counts[key] == 0
        elif exact[key] > 0:
            after = Fraction(total) * weights[key] / survivor_weight
            assert abs(counts[key] - after) < 1
            assert counts[key] >= minimum[key]
    reordered = {key: weights[key] for key in arrival}
    assert split_cells(total, reordered, minimum, upper=None, order=order) == (
        counts,
        removed,
    )


@given(groups())
def test_t7_whole_properties(case):
    total, weights, _, order, arrival = case
    counts = split_whole(total, weights, order)
    assert sum(counts.values()) == total
    for key, weight in weights.items():
        exact = Fraction(total) * weight / sum(weights.values())
        assert type(counts[key]) is int and counts[key] >= 0
        assert abs(counts[key] - exact) < 1
    assert split_whole(total, {key: weights[key] for key in arrival}, order) == counts


@given(
    st.integers(min_value=0, max_value=10**40),
    st.fractions(min_value=Fraction(1, 1000), max_value=1, max_denominator=1000),
)
@example(5, Fraction(1, 2))
def test_t7_total_properties(full, factor):
    result = small_total(full, factor, required=False)
    error = Fraction(result) - full * factor
    assert -Fraction(1, 2) < error <= Fraction(1, 2)
    assert type(result) is int and 0 <= result <= full
    assert small_total(full, Fraction(1), required=False) == full


@pytest.mark.parametrize("active_exception", [False, True])
@pytest.mark.parametrize(
    "case,code",
    [
        ("factor", "RECORD_SCALE"),
        ("factor-range", "RECORD_SCALE"),
        ("shape", "SMALL_SHAPE"),
        ("shape-full", "SMALL_SHAPE"),
        ("shape-required", "SMALL_SHAPE"),
        ("shape-keys", "SMALL_SHAPE"),
        ("shape-order", "SMALL_SHAPE"),
        ("shape-bound", "SMALL_SHAPE"),
        ("shape-mass", "SMALL_SHAPE"),
        ("empty", "SMALL_EMPTY"),
        ("capacity", "SMALL_CAPACITY"),
        ("upper", "SMALL_CAPACITY"),
    ],
)
def test_t8_value_free(case, code, active_exception, capsys):
    key, number = "SYN-SMALL-SENTINEL", 917331

    def call():
        if case == "factor":
            return small_total(number, key, required=True)
        if case == "factor-range":
            return small_total(number, Fraction(number), required=True)
        if case == "shape":
            return split_whole(number, {key: -number}, None)
        if case == "shape-full":
            return small_total(-number, Fraction(1), required=True)
        if case == "shape-required":
            return small_total(number, Fraction(1), required=number)
        if case == "shape-keys":
            return split_whole(number, {number: number}, None)
        if case == "shape-order":
            return split_whole(number, {key: number}, (key, key))
        if case == "shape-bound":
            return split_cells(number, {key: number}, {}, upper=None, order=None)
        if case == "shape-mass":
            return split_whole(number, {key: 0}, None)
        if case == "empty":
            return small_total(number, Fraction(1, 10 * number), required=True)
        return split_cells(
            number,
            {key: number},
            {key: number + 1 if case == "capacity" else 0},
            upper={key: number - 1},
            order=None,
        )

    def check():
        with pytest.raises(WorldRefusal, match=f"^{code}$") as caught:
            call()
        error = caught.value
        assert error.args == (code,)
        assert str(error) == code
        assert error.__cause__ is None
        assert error.__context__ is None
        assert key not in repr(error) and str(number) not in repr(error)

    if active_exception:
        try:
            raise ValueError(key, number)
        except ValueError:
            check()
    else:
        check()
    captured = capsys.readouterr()
    assert captured.out == captured.err == ""


def test_t8_inputs_unchanged():
    weights = {"b": 4, "a": 2, "c": 4}
    minimum = {"a": 3, "b": 3, "c": 3}
    upper = {"a": 0, "b": 5, "c": 5}
    order = ["c", "a", "b"]
    before = [list(value.items()) for value in (weights, minimum, upper)]
    split_whole(10, weights, order)
    split_cells(10, weights, minimum, upper=upper, order=order)
    assert [list(value.items()) for value in (weights, minimum, upper)] == before
    assert order == ["c", "a", "b"]
