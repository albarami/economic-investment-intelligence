"""Release-primary classification on invented places; PUB-38 and PUB-57."""

from pathlib import Path

import pytest
from custodian.tests.fixtures.places.invented import (
    place_row,
    receipt_for,
    write_places,
)
from custodian.tests.test_places_build import _ATTR, _BOX, _grid
from custodian.tests.test_places_flagship import _FOOT, _Areas
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.publicdata.places import PlacesError
from eii_custodian.publicdata.places.build import (
    _flagship,
    build_places,
    required_verification,
)
from eii_custodian.publicdata.places.read import ReadBuilding, read_place_file


def _taxonomy(primary):
    return {
        "primary": primary,
        "hierarchy": ["restaurant", "italian_restaurant"],
        "alternates": ["italian_restaurant"],
    }


def _build(tmp_path, primary, reviewed="restaurant"):
    path = tmp_path / "syn-places.parquet"
    write_places(path, [place_row(taxonomy=primary)])
    return build_places(
        path,
        arabic_tag="ar",
        boundary=_BOX,
        grid=_grid((25.3, 51.5)),
        attribution=_ATTR,
        categories=(("syn_restaurant", reviewed),) if reviewed else (),
        places_receipt=receipt_for(path),
    ).places[0]


@pytest.mark.parametrize("reviewed", ["restaurant", "italian_restaurant"])
def test_t1_italian_primary_is_italian(tmp_path: Path, reviewed: str) -> None:
    place = _build(tmp_path, _taxonomy("italian_restaurant"), reviewed)
    assert place.category_class == "italian_restaurant"
    assert place.category == "syn_restaurant"


def test_t2_pizza_primary_stays_restaurant(tmp_path: Path) -> None:
    assert (
        _build(tmp_path, _taxonomy("pizza_restaurant")).category_class == "restaurant"
    )


@pytest.mark.parametrize("reviewed", ["food_service", "other", ""])
def test_t3_non_restaurants_never_promoted(tmp_path: Path, reviewed: str) -> None:
    assert (
        _build(tmp_path, _taxonomy("italian_restaurant"), reviewed).category_class
        == reviewed
    )


@pytest.mark.parametrize("taxonomy", [None, _taxonomy(None)])
def test_t4_null_taxonomy_keeps_class(tmp_path: Path, taxonomy) -> None:
    place = _build(tmp_path, taxonomy)
    assert place.category_class == "restaurant"
    raw = read_place_file(tmp_path / "syn-places.parquet", "ar")[0]
    assert hasattr(raw, "taxonomy_primary")
    assert raw.taxonomy_primary == ""


def test_t5_missing_taxonomy_refuses(tmp_path: Path) -> None:
    path = tmp_path / "syn-missing.parquet"
    write_places(path, [place_row()], drop=("taxonomy",))
    with pytest.raises(PlacesError, match=r"^taxonomy_missing$"):
        read_place_file(path, "ar")


@pytest.mark.parametrize("count", [1, 2])
def test_t6_flagship_counts_built_italians(tmp_path: Path, count: int) -> None:
    from dataclasses import replace

    place = _build(tmp_path, _taxonomy("italian_restaurant"))
    places = tuple(replace(place, place_id=f"SYN-ITALIAN-{i}") for i in range(count))
    record = _flagship(
        ({"record_key": "SYN-B", "place_key": "SYN-CAND", "use": "commercial"},),
        (ReadBuilding("SYN-B", place.lon, place.lat, _FOOT.wkb),),
        places,
        {p.place_id: "verified_open" for p in places},
        {"69": _BOX},
        _Areas(stand_in=False),
    )
    candidate = record.body["candidates"][0]
    assert candidate["counts"]["italian_walk_10"] == count
    assert candidate["counts"]["restaurants_walk_5"] == count
    assert candidate["checks"]["c_italian_walk_10"] is (count == 2)


def test_t7_required_verification_uses_stored_class_once(tmp_path: Path) -> None:
    place = _build(tmp_path, _taxonomy("italian_restaurant"))
    assert place.category_class == "italian_restaurant"
    assert required_verification(
        (place, place),
        frozenset({place.place_id}),
        {"syn_restaurant": "other"},
        story_ids=(),
    ) == (place.place_id,)
    assert required_verification(
        (place, place),
        frozenset({place.place_id}),
        {"syn_restaurant": "other"},
        story_ids=(place.place_id,),
    ) == (place.place_id,)


@given(st.one_of(st.none(), st.text(), st.integers(), st.lists(st.text())))
def test_primary_decoder_never_uses_hierarchy_or_alternates(primary) -> None:
    from eii_custodian.publicdata.places.read import _primary

    decoded = _primary(_taxonomy(primary))
    if isinstance(primary, str):
        assert decoded == primary
    else:
        assert decoded == ""
