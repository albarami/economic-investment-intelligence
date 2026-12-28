"""Invented pairs and Unicode properties for the one SYN-20 collision check."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata import name_inventory
from eii_custodian.publicdata.name_inventory import Contribution, check_inventory
from eii_custodian.publicdata.places_fsq import names


@pytest.mark.parametrize(
    ("left", "right"),
    [
        ("SYN زُقْنَر", "SYN زقنر"),
        ("SYN زقــنر", "SYN زقنر"),
        ("SYN Kité Lantern", "SYN Kite Lantern"),
        ("SYN Kité Lantern", "SYN Kite\u0301 Lantern"),
        ("SYN Ki\u200fte Lantern", "SYN Kite Lantern"),
        ("SYN \uff2b\uff49\uff54\uff45 Lantern", "SYN Kite Lantern"),
        ("S\u0301Y\u200dN Kite Lantern", "Kite Lantern"),
        ("SYN زٱقنة", "SYN زاقنه"),
        ("SYN زؤئأإآى", "SYN زوياااي"),
        ("SYN ز\u200fقنر", "SYN زقنر"),
        ("SYN Ki\u0640te Lantern", "SYN Kite Lantern"),
        ("SYN K\u0903ite Lantern", "SYN Kite Lantern"),
        ("SYN K\u20ddite Lantern", "SYN Kite Lantern"),
    ],
    ids=[
        "marks",
        "tatweel",
        "accent",
        "accent_forms",
        "format",
        "width",
        "syn_marks",
        "arabic_table",
        "hamza",
        "arabic_format",
        "latin_tatweel",
        "spacing_mark",
        "enclosing_mark",
    ],
)
def test_normal_form_pairs(left: str, right: str) -> None:
    assert names.normalise_collision_name(left) == names.normalise_collision_name(right)
    assert not names.check_labels([left], [right], 1).ok


@pytest.mark.parametrize(
    ("left", "right", "expected"),
    [
        ("SYN پکژ", "SYN بكج", "پکژ"),
        ("SYNKite", "Kite", "synkite"),
        ("SYNزقنر", "زقنر", "synزقنر"),
        ("وSYNزقنر", "زقنر", "وsynزقنر"),
    ],
)
def test_distinct_letters_and_token_boundaries(
    left: str, right: str, expected: str
) -> None:
    assert names.normalise_collision_name(left) == expected
    assert names.normalise_collision_name(left) != names.normalise_collision_name(right)
    assert names.check_labels([left], [right], 1).ok


@settings(deadline=None)
@given(st.text())
def test_normal_form_is_idempotent(value: str) -> None:
    once = names.normalise_collision_name(value)
    assert names.normalise_collision_name(once) == once


@pytest.mark.parametrize("noise", ["\u0301", "\u064e", "\u0640", "\u200f", "\u200d"])
@settings(deadline=None)
@given(st.text(alphabet="abcXYZ زقنر", min_size=1))
def test_marks_tatweel_and_format_are_inert(noise: str, value: str) -> None:
    decorated = noise + noise.join(value) + noise
    assert names.normalise_collision_name(decorated) == names.normalise_collision_name(
        value
    )


def old_rule(value: str) -> str:
    table = str.maketrans(
        {
            "\u0623": "\u0627",
            "\u0625": "\u0627",
            "\u0622": "\u0627",
            "\u0671": "\u0627",
            "\u0649": "\u064a",
            "\u0629": "\u0647",
            "\u0624": "\u0648",
            "\u0626": "\u064a",
        }
    )
    return " ".join(
        word for word in value.casefold().translate(table).split() if word != "syn"
    )


@settings(deadline=None)
@given(st.text(alphabet="abcXYZ أإآٱاىيةهؤوئي\t\n ", max_size=40))
def test_old_equivalences_are_preserved(value: str) -> None:
    old = old_rule(value)
    assert old_rule(old) == old
    assert names.normalise_collision_name(value) == names.normalise_collision_name(old)


def plain_collision(label: str, real: list[str], limit: int) -> bool:
    if not label:
        return False
    left = label.split()
    for name in real:
        if not name:
            continue
        right = name.split()
        contained = bool(left and right) and (
            any(left[i : i + len(right)] == right for i in range(len(left)))
            or any(right[i : i + len(left)] == left for i in range(len(right)))
        )
        if label == name or contained or names.edit_distance(label, name) < limit:
            return True
    return False


@settings(deadline=None)
@given(
    st.text(alphabet="ab زق ", max_size=14),
    st.lists(st.text(alphabet="ab زق ", max_size=14), max_size=5),
    st.integers(1, 4),
)
def test_bound_matches_plain_comparison(
    label: str, real: list[str], limit: int
) -> None:
    assert names._collides(label, real, limit) == plain_collision(label, real, limit)


def test_length_bound_avoids_distance_calls() -> None:
    with patch.object(names, "edit_distance", wraps=names.edit_distance) as distance:
        assert not names._collides("syn-az", ["syn-bbbbbbbbbb"], 3)
        assert distance.call_count == 0


@pytest.mark.parametrize("limit", [1, 2, 3, 4])
def test_length_bound_keeps_last_allowed_distance(limit: int) -> None:
    label = "syn-az"
    real = [label + "x" * (limit - 1)]
    assert names._collides(label, real, limit) == plain_collision(label, real, limit)
    assert names._collides(label, real, limit)


def test_empty_label_legacy_contract() -> None:
    assert names.check_labels(["SYN"], ["SYN Zaqnara"], 1).ok
    assert check_inventory(
        [""], [Contribution("syn-register-a", ("SYN Zaqnara",), {})], 1
    ).ok


def test_measurement_counts_each_source_and_limit() -> None:
    measure = getattr(name_inventory, "measure_collisions", None)
    assert callable(measure), "source-by-limit measurement is required"
    result = measure(
        ["SYN Zaqnara", "SYN Zaqnarx", "SYN Zaqnaxx", "SYN Vellumo"],
        [
            Contribution("syn-register-a", ("SYN Zaqnara", "SYN Zaqnara"), {}),
            Contribution("syn-register-b", ("SYN Zaqnara", "SYN Vellumo"), {}),
        ],
    )
    assert result == {
        "syn-register-a": {1: 1, 2: 2, 3: 3},
        "syn-register-b": {1: 2, 2: 3, 3: 4},
    }
    assert all(
        isinstance(source, str)
        and all(
            type(limit) is int and type(count) is int for limit, count in counts.items()
        )
        for source, counts in result.items()
    )
