"""Outside-scan equivalence and bounded visits; invented places only."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal

import pytest
from custodian.tests.test_places_display_survivors import _row
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.publicdata.places import display
from eii_custodian.publicdata.places.display import PubPlace, _pair_key


# Verbatim base_is 97f3d7f3edbd3f69a67aa18033517bbe5f6c64a3 oracle.
def _absorb_outside(
    places: Sequence[PubPlace],
    pairs: Sequence[tuple[str, str]],
    inside: frozenset[str],
    absorbed: dict[str, str],
) -> None:
    by_id = {place.place_id: place for place in places}
    pair_set = set(pairs)
    order = sorted(
        places,
        key=lambda place: (-place.confidence, place.place_id),
    )
    for keeper in order:
        if keeper.place_id in absorbed or keeper.place_id in inside:
            continue
        for other in places:
            if other.place_id == keeper.place_id or other.place_id in absorbed:
                continue
            if other.place_id in inside or keeper.place_id in inside:
                continue
            key = _pair_key(keeper.place_id, other.place_id)
            if key not in pair_set:
                continue
            if other.confidence < keeper.confidence:
                absorbed[other.place_id] = keeper.place_id
            elif by_id[other.place_id].confidence < keeper.confidence:
                absorbed[other.place_id] = keeper.place_id


# id suffix, name group, latitude step (0.0004 degrees), confidence in tenths.
Row = tuple[int, int, int, int]


def _places(rows: Sequence[Row]) -> tuple[PubPlace, ...]:
    return tuple(
        replace(
            _row(
                f"syn-place-{key:04d}",
                Decimal(confidence) / 10,
                Decimal("51.5"),
                Decimal("25.3") + Decimal(step) * Decimal("0.0004"),
                name=f"SYN Invented {label}",
                name_ar=f"SYN Alias {label % 2}",
            ),
            merged_ids=f"syn-prior-{index:04d}" if index % 3 == 0 else "",
        )
        for index, (key, label, step, confidence) in enumerate(rows)
    )


def _assert_equivalent(
    rows: Sequence[Row], inside_keys: set[int], statuses: dict[int, str]
) -> None:
    places = _places(rows)
    inside = frozenset(f"syn-place-{key:04d}" for key in inside_keys)
    status = {f"syn-place-{key:04d}": value for key, value in statuses.items()}
    actual = display.resolve_duplicates(places, inside, status)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(display, "_absorb_outside", _absorb_outside)
        expected = display.resolve_duplicates(places, inside, status)
    assert actual == expected
    assert display.hidden_count(actual.places, actual.shown) == display.hidden_count(
        expected.places, expected.shown
    )


@given(
    rows=st.lists(
        st.tuples(
            st.integers(0, 12), st.integers(0, 3), st.integers(0, 5), st.integers(0, 10)
        ),
        max_size=24,
    ),
    inside_keys=st.sets(st.integers(0, 12)),
    statuses=st.dictionaries(
        st.integers(0, 12),
        st.sampled_from(["verified_open", "closed_or_moved", "not_found", "duplicate"]),
    ),
)
def test_outside_scan_equals_base_on_every_outcome_field(
    rows: list[Row], inside_keys: set[int], statuses: dict[int, str]
) -> None:
    """Unsorted rows, repeated ids, ties, aliases, distance steps and inside reviews."""
    _assert_equivalent(rows, inside_keys, statuses)


@pytest.mark.parametrize(
    ("rows", "inside", "status"),
    [
        ([(0, 0, 0, 8), (1, 0, 0, 8)], set(), {}),
        ([(0, 0, 0, 9), (1, 0, 1, 8), (2, 0, 2, 7)], set(), {}),
        (
            [(0, 0, 0, 9), (1, 0, 1, 8), (2, 0, 0, 7)],
            {0},
            {0: "verified_open", 1: "duplicate"},
        ),
        ([(0, 0, 0, 9), (1, 0, 1, 8), (2, 0, 2, 7), (3, 1, 4, 6)], set(), {}),
        ([(0, 0, 0, 8), (1, 1, 4, 7)], set(), {}),
        ([(i, 0, 0, 10 - i % 5) for i in range(20)], set(), {}),
        ([(0, 0, 0, 5), (0, 0, 0, 4), (1, 0, 0, 5)], set(), {}),
        ([(2, 0, 2, 9), (1, 0, 1, 8), (0, 0, 0, 10)], set(), {}),
        ([], set(), {}),
    ],
    ids=[
        "ties",
        "chain",
        "inside-outside",
        "absorbed-keeper",
        "no-pairs",
        "dense",
        "repeated-id",
        "first-keeper",
        "empty",
    ],
)
def test_fixed_outside_equivalence(
    rows: list[Row], inside: set[int], status: dict[int, str]
) -> None:
    _assert_equivalent(rows, inside, status)


@pytest.mark.parametrize(("size", "dense"), [(2000, False), (200, True)])
def test_partner_visits_are_bounded(
    monkeypatch: pytest.MonkeyPatch, size: int, dense: bool
) -> None:
    places = tuple(
        replace(
            _row(
                f"syn-place-{i:04d}", Decimal("0.8"), Decimal("51.5"), Decimal("25.3")
            ),
            name="SYN Shared" if dense else f"SYN Distinct {i}",
        )
        for i in range(size)
    )
    pairs = display._pairs(places)
    visits = 0

    def counted_key(left: str, right: str) -> tuple[str, str]:
        nonlocal visits
        visits += 1
        return _pair_key(left, right)

    monkeypatch.setattr(display, "_pair_key", counted_key)
    display._absorb_outside(places, pairs, frozenset(), {})
    print(f"places={size} pairs={len(pairs)} visits={visits}")
    assert visits <= 2 * len(pairs) + len(places)
    if dense:
        assert visits == 2 * len(pairs)
