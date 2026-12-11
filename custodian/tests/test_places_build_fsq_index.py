"""Ordered duplicate candidates equal the frozen linear scan, on invented rows."""

from __future__ import annotations

import random
import sys
from collections.abc import Sequence

import pytest
from custodian.tests.test_places_build_survivors2 import (
    _BOX,
    _LICENCE,
    _RELEASE,
    _fsq_row,
    _pub_place,
)

from eii_custodian.publicdata.places import build
from eii_custodian.publicdata.places.display import place_stand_ins
from eii_custodian.publicdata.places_fsq.constants import DUPLICATE_WITHIN_M
from eii_custodian.publicdata.places_fsq.parse import ParsedRow
from eii_custodian.publicdata.places_fsq.policy import (
    DuplicateLink,
    PlaceStandIn,
    distance_m,
    duplicate_links,
    move_north,
    normalise_duplicate_name,
)

_SEED = 45123


def _reference_duplicate_links(
    rows: Sequence[ParsedRow], places: Sequence[PlaceStandIn]
) -> tuple[DuplicateLink, ...]:
    """Frozen base linear scan; only its private helper names are prefixed."""
    found: list[DuplicateLink] = []
    for row in rows:
        link = _reference_first_link(row, places)
        if link is not None:
            found.append(link)
    return tuple(found)


def _reference_first_link(
    row: ParsedRow, places: Sequence[PlaceStandIn]
) -> DuplicateLink | None:
    source = normalise_duplicate_name(row.name)
    if source == "":
        return None
    lon = float(row.lon)
    lat = float(row.lat)
    for place in places:
        if not _reference_same_name(source, place):
            continue
        metres = distance_m(lon, lat, place.lon, place.lat)
        if metres <= DUPLICATE_WITHIN_M:
            return DuplicateLink(
                row.fsq_place_id, place.place_id, metres, place.in_showcase
            )
    return None


def _reference_same_name(source: str, place: PlaceStandIn) -> bool:
    if normalise_duplicate_name(place.name) == source:
        return True
    if place.name_ar is None:
        return False
    return normalise_duplicate_name(place.name_ar) == source


def _row(key: str, name: str, metres: float = 0) -> ParsedRow:
    lon, lat = move_north(51.5, 25.3, metres)
    return _fsq_row(key, name, str(lon), str(lat))


def _stand_in(
    key: str,
    name: str,
    name_ar: str | None = None,
    metres: float = 0,
    in_showcase: bool = False,
) -> PlaceStandIn:
    lon, lat = move_north(51.5, 25.3, metres)
    return PlaceStandIn(key, name, name_ar, lon, lat, in_showcase)


@pytest.mark.parametrize(
    ("names", "stand_ins", "expected_ids"),
    (
        (("", "   "), (_stand_in("SYN-P-A", ""),), ()),
        (
            ("SYN-مقهى مخترع",),
            (_stand_in("SYN-P-A", "SYN-Invented", "SYN-مقهى مخترع"),),
            ("SYN-P-A",),
        ),
        (("SYN-مقهى مخترع",), (_stand_in("SYN-P-A", "SYN-Invented"),), ()),
        (
            ("SYN-Invented",),
            (_stand_in("SYN-P-A", "SYN-Invented", metres=DUPLICATE_WITHIN_M + 1),),
            (),
        ),
        (
            ("SYN-Invented",),
            (
                _stand_in("SYN-P-A", "SYN-Invented", metres=DUPLICATE_WITHIN_M + 1),
                _stand_in("SYN-P-B", "SYN-Invented", in_showcase=True),
            ),
            ("SYN-P-B",),
        ),
        (
            ("SYN-Invented",),
            (
                _stand_in("SYN-P-A", "SYN-Invented", metres=1, in_showcase=True),
                _stand_in("SYN-P-B", "SYN-Invented", metres=2),
            ),
            ("SYN-P-A",),
        ),
        (
            ("SYN-Invented",),
            (
                _stand_in("SYN-P-B", "SYN-Invented", metres=2),
                _stand_in("SYN-P-A", "SYN-Invented", metres=1, in_showcase=True),
            ),
            ("SYN-P-B",),
        ),
        (
            ("  SyN-Invented   Cafe  ",),
            (_stand_in("SYN-P-A", "syn-invented cafe"),),
            ("SYN-P-A",),
        ),
    ),
    ids=(
        "empty-names",
        "arabic-only",
        "arabic-absent",
        "beyond-distance",
        "distant-first",
        "tie-forward",
        "tie-swapped",
        "case-spacing",
    ),
)
def test_index_equals_linear_scan(
    names: tuple[str, ...],
    stand_ins: tuple[PlaceStandIn, ...],
    expected_ids: tuple[str, ...],
) -> None:
    from eii_custodian.publicdata.places.build import _duplicate_links_by_name

    rows = tuple(_row(f"SYN-F-{i}", name) for i, name in enumerate(names))
    reference = _reference_duplicate_links(rows, stand_ins)
    assert tuple(link.place_id for link in reference) == expected_ids
    assert _duplicate_links_by_name(rows, stand_ins) == reference
    assert duplicate_links(rows, stand_ins) == reference


def test_seeded_batch_equals_linear_scan() -> None:
    from eii_custodian.publicdata.places.build import _duplicate_links_by_name

    rng = random.Random(_SEED)
    names = ("SYN-Invented", " syn-invented ", "SYN-مقهى مخترع", "", "   ", "SYN  Cafe")
    stand_ins = tuple(
        _stand_in(
            f"SYN-P-{i}",
            rng.choice(names),
            rng.choice((*names, None)),
            rng.uniform(-3, 3) * DUPLICATE_WITHIN_M,
            bool(i % 2),
        )
        for i in range(200)
    )
    rows = tuple(
        _row(f"SYN-F-{i}", rng.choice(names), rng.uniform(-3, 3) * DUPLICATE_WITHIN_M)
        for i in range(500)
    )
    reference = _reference_duplicate_links(rows, stand_ins)
    assert _duplicate_links_by_name(rows, stand_ins) == reference
    assert duplicate_links(rows, stand_ins) == reference


def test_index_shortlist_lists_each_position_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from eii_custodian.publicdata.places.build import _duplicate_links_by_name

    stand_ins = (
        _stand_in("SYN-P-A", "SYN-Invented", " syn-invented "),
        _stand_in("SYN-P-B", "SYN-Invented", in_showcase=True),
    )
    rows = (_row("SYN-F-A", "SYN-Invented"),)
    calls: list[tuple[PlaceStandIn, ...]] = []

    def record(
        batch: Sequence[ParsedRow], shortlist: tuple[PlaceStandIn, ...]
    ) -> tuple[DuplicateLink, ...]:
        calls.append(shortlist)
        return duplicate_links(batch, shortlist)

    monkeypatch.setattr(build, "duplicate_links", record)
    assert _duplicate_links_by_name(rows, stand_ins) == _reference_duplicate_links(
        rows, stand_ins
    )
    assert calls == [stand_ins]


def test_fsq_note_counts_reference_links() -> None:
    places = (
        _pub_place(place_id="SYN-P-A", name="SYN-Invented A"),
        _pub_place(place_id="SYN-P-B", name="SYN-Invented B"),
    )
    rows = (
        _row("SYN-F-A", "SYN-Invented A"),
        _row("SYN-F-B", "SYN-Invented B"),
        _row("SYN-F-C", "SYN-Unlinked"),
    )
    reference = _reference_duplicate_links(rows, place_stand_ins(places, frozenset()))
    assert len(reference) == 2
    shown, notes = build._fsq(rows, places, frozenset(), _BOX, _RELEASE, _LICENCE)
    assert tuple(row.fsq_place_id for row in shown) == ("SYN-F-C",)
    assert notes == (f"fsq_duplicate_not_shown: {len(reference)}",)


def test_distinct_names_normalise_at_most_linearly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    places = tuple(
        _pub_place(place_id=f"SYN-P-{i}", name=f"SYN-Place-{i}") for i in range(200)
    )
    rows = tuple(_row(f"SYN-F-{i}", f"SYN-Row-{i}") for i in range(200))
    calls = 0

    def counted(value: str) -> str:
        nonlocal calls
        calls += 1
        return normalise_duplicate_name(value)

    for name, module in tuple(sys.modules.items()):
        if name.startswith(
            ("eii_custodian.publicdata.places.", "eii_custodian.publicdata.places_fsq.")
        ) and (module is build or hasattr(module, "normalise_duplicate_name")):
            monkeypatch.setattr(
                module, "normalise_duplicate_name", counted, raising=False
            )
    build._fsq(rows, places, frozenset(), _BOX, _RELEASE, _LICENCE)
    assert calls <= 5 * (len(rows) + len(places))
