"""An area keeps its points, its bytes and its refusals with the whole-number ring.

The pattern is ``core/tests/shapes_base_pattern.py``: the shapes of the base,
byte for byte. The membership of the base stands below, bound to that pattern. The
digests of T5 were written down from the unchanged code. Every pin, ring, point
and store is invented.
"""

from __future__ import annotations

import gc
import hashlib
import importlib.util
import itertools
import threading
from collections.abc import Callable, Mapping
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, cast

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from product.tests.make_area_support import (
    NO_CELL,
    ORIGIN,
    OUTSIDE,
    SHAPE_INSIDE,
    RecordingStore,
    context,
    geometry_rows,
)
from product.tests.test_public_playbook import catalogue, loaded_playbook

from eii_core import grid, shapes
from eii_product.assistant.playbooks import engine
from eii_product.store.registry import PACKAGED
from eii_product.tools import make_area as area
from eii_product.tools import routing
from eii_product.tools.kept_areas import KeptAreas
from eii_product.tools.make_area import MakeAreaContext, canonical_payload, decode_area

__all__ = ["loaded_playbook"]


def _base_pattern() -> Any:
    """The shapes of the base; a run of the product tests alone names no ``core``."""
    path = Path(__file__).parents[2] / "core" / "tests" / "shapes_base_pattern.py"
    spec = importlib.util.spec_from_file_location("shapes_base_pattern", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


old = _base_pattern()

D = Decimal
HAIR = D("1E-12")
REFUSALS = (ArithmeticError, AttributeError, LookupError, TypeError, ValueError)
# Sixteen directions around a pin, in turn, each with a reach of its own: a
# crooked outline that is simple, with level, upright and slanted edges.
_TURNS = (
    (1, 0, 3), (2, 1, 2), (1, 1, 4), (1, 2, 2), (0, 1, 5), (-1, 2, 2), (-1, 1, 3),
    (-2, 1, 2), (-1, 0, 4), (-2, -1, 2), (-1, -1, 5), (-1, -2, 2), (0, -1, 3),
    (1, -2, 2), (1, -1, 4), (2, -1, 2),
)  # fmt: skip
_UNIT = {"walk": D("0.000350"), "drive": D("0.001050")}


def crooked(mode: str, _minutes: int, latitude: Decimal, longitude: Decimal) -> Any:
    """The stand-in of the engine: latitude, longitude; closed; six decimals."""
    unit = _UNIT[mode]
    ring = [
        (latitude + north * reach * unit, longitude + east * reach * unit)
        for east, north, reach in _TURNS
    ]
    return (*ring, ring[0])


def _points_around(latitude: Decimal, longitude: Decimal) -> tuple[Any, ...]:
    """Corners, places on edges, the borders of the box, and a hair beside each."""
    found: list[tuple[str, Decimal, Decimal]] = [("pin", latitude, longitude)]
    for mode in ("walk", "drive"):
        ring = crooked(mode, 0, latitude, longitude)
        for number, (start, end) in enumerate(itertools.pairwise(ring)):
            middle = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
            found.extend(
                (
                    (f"{mode}-corner-{number}", *start),
                    (f"{mode}-edge-{number}", *middle),
                    (f"{mode}-in-or-out-{number}", middle[0] + HAIR, middle[1]),
                    (f"{mode}-out-or-in-{number}", middle[0], middle[1] - HAIR),
                    (f"{mode}-beside-{number}", start[0] - HAIR, start[1] + HAIR),
                )
            )
        south = min(lat for lat, _ in ring)
        west = min(lon for _, lon in ring)
        found.extend(
            (
                (f"{mode}-south-border", south, longitude + D("0.000001")),
                (f"{mode}-west-border", latitude + D("0.000001"), west),
                (f"{mode}-below-the-box", south - HAIR, longitude),
            )
        )
    found.append(("far", latitude + 1, longitude + 1))
    found.append(("pin", latitude + 1, longitude))  # one name, also outside
    return tuple(found)


def layers_around(latitude: Decimal, longitude: Decimal) -> dict[str, Any]:
    points = _points_around(latitude, longitude)
    return {
        "public_places": points,
        "address_points": tuple(reversed(points)),
        "landmarks": points[::3],
        "commercial_points": (),
        "fdi_projects": points[1::7],
    }


LAYERS = layers_around(*ORIGIN)


def old_point_feature_ids(
    layers: Mapping[str, tuple[Any, ...]] | None, shape: Mapping[str, object]
) -> dict[str, list[str]] | None:
    """``_point_feature_ids`` of the base, bound to the shapes of the base."""
    if layers is None:
        return None
    if shape["type"] == "Circle":
        lon, lat = cast(list[Decimal], shape["coordinates"])
        radius = cast(int, shape["radius_m"])

        def inside(latitude: Decimal, longitude: Decimal) -> bool:
            return old.within_radius(
                (float(lat), float(lon)),
                (float(latitude), float(longitude)),
                float(radius),
            )
    else:
        rings = cast(list[list[list[Decimal]]], shape["coordinates"])
        ring = tuple(old.exact_point(lat, lon) for lon, lat in rings[0])

        prepared = old.PreparedPolygon((ring,))
        south, north = min(lat for _, lat in rings[0]), max(lat for _, lat in rings[0])
        west, east = min(lon for lon, _ in rings[0]), max(lon for lon, _ in rings[0])

        def inside(latitude: Decimal, longitude: Decimal) -> bool:
            if prepared.boxed and not (
                south <= latitude <= north and west <= longitude <= east
            ):
                return False
            return prepared.holds(old.exact_point(latitude, longitude))

    return {
        key: sorted(
            {identifier for identifier, lat, lon in layers[key] if inside(lat, lon)}
        )
        for key in sorted(layers)
    }


def outcome(call: Callable[[], object]) -> tuple[str, object, str]:
    try:
        return ("value", call(), "")
    except REFUSALS as error:
        return ("refusal", type(error).__name__, str(error))


def outline_of(ring: Any) -> dict[str, object]:
    """An outline as the tool writes it: longitude first."""
    return {"type": "Polygon", "coordinates": [[[lon, lat] for lat, lon in ring]]}


def same_membership(layers: Any, shape: Mapping[str, object]) -> Any:
    was = outcome(lambda: old_point_feature_ids(layers, shape))
    now = outcome(lambda: area._point_feature_ids(layers, shape))
    assert now == was, shape
    if now[0] == "value" and now[1] is not None:
        held = cast(dict[str, list[str]], now[1])
        assert list(held) == sorted(layers)
        assert all(found == sorted(set(found)) for found in held.values())
    return now[1]


# T4 ------------------------------------------------------------------------

SHAPES: dict[str, dict[str, object]] = {
    "walk_ring": outline_of(crooked("walk", 5, *ORIGIN)),
    "drive_ring": outline_of(crooked("drive", 10, *ORIGIN)),
    "ring_not_closed": outline_of(crooked("drive", 10, *ORIGIN)[:-1]),
    "ring_with_an_edge_of_no_length": outline_of(
        (*crooked("walk", 5, *ORIGIN), crooked("walk", 5, *ORIGIN)[0])
    ),
    "circle": {
        "type": "Circle",
        "coordinates": [ORIGIN[1], ORIGIN[0]],
        "radius_m": 500,
    },
    "small_circle": {
        "type": "Circle",
        "coordinates": [D("0.0001"), D(0)],
        "radius_m": 250,
    },
}


@pytest.mark.parametrize("name", sorted(SHAPES))
def test_t4_each_layer_keeps_its_identifiers_in_their_order(name: str) -> None:
    held = same_membership(LAYERS, SHAPES[name])
    assert held["commercial_points"] == []
    assert "pin" in held["public_places"]
    assert held["address_points"] == held["public_places"]
    # An edge of no length holds every point, as the plain form of the base does.
    every = name == "ring_with_an_edge_of_no_length"
    assert ("far" in held["public_places"]) is every


def test_t4_a_point_on_the_border_of_the_box_is_inside() -> None:
    """The answers themselves: corners, edges and both borders of the box."""
    held = same_membership(LAYERS, SHAPES["drive_ring"])["public_places"]
    corners = {f"drive-corner-{number}" for number in range(len(_TURNS))}
    edges = {f"drive-edge-{number}" for number in range(len(_TURNS))}
    assert corners | edges <= set(held)
    assert "drive-below-the-box" not in held
    ring = crooked("drive", 10, *ORIGIN)
    south = min(ring)
    west = min(ring, key=lambda corner: corner[1])
    borders = {"south": (("south", *south),), "west": (("west", *west),)}
    assert same_membership(borders, SHAPES["drive_ring"]) == {
        "south": ["south"],
        "west": ["west"],
    }


def test_t4_a_missing_snapshot_stays_missing() -> None:
    for shape in SHAPES.values():
        assert same_membership(None, shape) is None
    store = RecordingStore(PACKAGED, geometry_rows())
    request = {
        "latitude": ORIGIN[0],
        "longitude": ORIGIN[1],
        "mode": "drive",
        "cutoff": 10,
    }
    bare = area.make_area(store, request, context(PACKAGED, routing=crooked))
    assert bare.payload is not None and bare.payload["point_feature_ids"] is None
    for asked in (
        context(PACKAGED, routing=crooked, public_points=LAYERS),
        context(PACKAGED, routing=crooked, point_snapshot=lambda: LAYERS),
    ):
        made = area.make_area(store, request, asked)
        assert made.payload is not None
        outline = cast(Mapping[str, object], made.payload["outline"])
        assert made.payload["point_feature_ids"] == old_point_feature_ids(
            LAYERS, outline
        )


@pytest.mark.parametrize(
    "point",
    [
        (0, 0),
        (0.0, 0.0005),
        (Fraction(1, 3000), Fraction(1, 7000)),
        ("0.0001", D(0)),
        (D("NaN"), D(0)),
        (D(0), D("Infinity")),
        (float("nan"), 0.0),
        (None, D(0)),
        (D(0), b"0"),
    ],
    ids=repr,
)
def test_t4_a_point_of_another_form_gets_the_answer_or_the_refusal_of_before(
    point: tuple[object, object],
) -> None:
    layers = {"layer": (("asked", *point), ("pin", *ORIGIN))}
    for shape in SHAPES.values():
        same_membership(layers, shape)


_SIXTH = st.integers(-4000, 4000).map(lambda number: D(number).scaleb(-6))
_LONG = st.integers(-(10**12), 10**12).map(lambda number: D(number).scaleb(-15))
_NUMBER = st.one_of(_SIXTH, _SIXTH, _LONG, st.sampled_from((D(0), D("0.001050"))))
_PLACE = st.tuples(st.sampled_from(("a", "b", "c", "d")), _NUMBER, _NUMBER)


@settings(deadline=None, max_examples=300)
@given(
    corners=st.lists(st.tuples(_SIXTH, _SIXTH), min_size=1, max_size=9),
    places=st.lists(_PLACE, min_size=0, max_size=12),
    mode=st.sampled_from(("walk", "drive")),
)
def test_t4_a_drawn_ring_keeps_the_identifiers_of_drawn_points(
    corners: list[tuple[Decimal, Decimal]],
    places: list[tuple[str, Decimal, Decimal]],
    mode: str,
) -> None:
    layers = {
        "zeta": tuple(places),
        "alpha": tuple(reversed(places)) + LAYERS["landmarks"],
    }
    same_membership(layers, outline_of(corners))
    same_membership(layers, outline_of(crooked(mode, 5, *corners[0])))


# T5 ------------------------------------------------------------------------

REQUESTS: dict[str, dict[str, object]] = {
    "on_foot": {
        "latitude": ORIGIN[0],
        "longitude": ORIGIN[1],
        "mode": "walk",
        "cutoff": 5,
    },
    "by_car": {
        "latitude": ORIGIN[0],
        "longitude": ORIGIN[1],
        "mode": "drive",
        "cutoff": 10,
    },
    "by_distance": {
        "latitude": ORIGIN[0],
        "longitude": ORIGIN[1],
        "mode": "distance",
        "cutoff": 500,
    },
    "by_car_without_a_cell": {
        "latitude": NO_CELL[0],
        "longitude": NO_CELL[1],
        "mode": "drive",
        "cutoff": 5,
    },
    "on_foot_at_a_named_place": {"place_key": "SYN-edge", "mode": "walk", "cutoff": 15},
    "drawn_shape": {"shape_id": SHAPE_INSIDE},
    "off_the_land": {
        "latitude": OUTSIDE[0],
        "longitude": OUTSIDE[1],
        "mode": "walk",
        "cutoff": 5,
    },
    "refused_cutoff": {
        "latitude": ORIGIN[0],
        "longitude": ORIGIN[1],
        "mode": "walk",
        "cutoff": 7,
    },
}
# An invented release. Its last letters were chosen so that no digest below
# holds a run of exactly eight or eleven digits.
RELEASE = "ab" * 30 + "aacb"
# SHA-256 of ``canonical_payload``, written down from the unchanged code: the
# answer of ``make_area`` and, where an area was made, that of ``decode_area``.
WRITTEN_DOWN: dict[str, str] = {
    "on_foot/with_points": (
        "70302b2e814ca68c1e4a64e1c0ff8851659492f2658784cdf3b63d10eff2a21c"
    ),
    "on_foot/with_points/decoded": (
        "70302b2e814ca68c1e4a64e1c0ff8851659492f2658784cdf3b63d10eff2a21c"
    ),
    "by_car/with_points": (
        "54e656e5cf71abee76e430ca5cdcd9f7c2c495c7580f5da040e10fa20bdb680b"
    ),
    "by_car/with_points/decoded": (
        "54e656e5cf71abee76e430ca5cdcd9f7c2c495c7580f5da040e10fa20bdb680b"
    ),
    "by_distance/with_points": (
        "6dbca52d6679acd5ea98a80c61f209ff25bed0d5f5208d6e557118d90dee93fb"
    ),
    "by_distance/with_points/decoded": (
        "6dbca52d6679acd5ea98a80c61f209ff25bed0d5f5208d6e557118d90dee93fb"
    ),
    "by_car_without_a_cell/with_points": (
        "c3f99ca7f211b90074b54734af2ff153c4f279f0c166b7c288c797c864bd5173"
    ),
    "by_car_without_a_cell/with_points/decoded": (
        "c3f99ca7f211b90074b54734af2ff153c4f279f0c166b7c288c797c864bd5173"
    ),
    "on_foot_at_a_named_place/with_points": (
        "831c9e3cf98ab61f21dbc13961bdd1d71a652a40a27bfdb684ada5889d112ac2"
    ),
    "on_foot_at_a_named_place/with_points/decoded": (
        "831c9e3cf98ab61f21dbc13961bdd1d71a652a40a27bfdb684ada5889d112ac2"
    ),
    "drawn_shape/with_points": (
        "a3eb90b65dedddb97974ed13e3e5ca10a14a74ec831ba7a967d9910d89afd0a1"
    ),
    "drawn_shape/with_points/decoded": (
        "a3eb90b65dedddb97974ed13e3e5ca10a14a74ec831ba7a967d9910d89afd0a1"
    ),
    "off_the_land/with_points": (
        "b0e4b8fa2ab1bcac96f168dbb55800c3688db22885a9e42a193a38790d57b5f7"
    ),
    "refused_cutoff/with_points": (
        "f8f7df9d75a0b45e5146bd56494d8798082c850dbf35eb1fc66503db7c5707b8"
    ),
    "on_foot/without_points": (
        "afa84e2cc501172509aa8f6f64caf6aac3a8a10bc8ab74731124419971da9b99"
    ),
    "on_foot/without_points/decoded": (
        "afa84e2cc501172509aa8f6f64caf6aac3a8a10bc8ab74731124419971da9b99"
    ),
    "by_car/without_points": (
        "bdd5c7bb863a14f8415589b6dccb0644f80fd1aeeb0531c59c8b4caa5ba851da"
    ),
    "by_car/without_points/decoded": (
        "bdd5c7bb863a14f8415589b6dccb0644f80fd1aeeb0531c59c8b4caa5ba851da"
    ),
    "by_distance/without_points": (
        "21af8746803d0ce15aa65adb99b023fb7c019e610ba3ea13ef1c620c382f5749"
    ),
    "by_distance/without_points/decoded": (
        "21af8746803d0ce15aa65adb99b023fb7c019e610ba3ea13ef1c620c382f5749"
    ),
    "by_car_without_a_cell/without_points": (
        "53de1f2f6df36d5af720206584876deafe72ed62d6cefe48029aab57b26013a5"
    ),
    "by_car_without_a_cell/without_points/decoded": (
        "53de1f2f6df36d5af720206584876deafe72ed62d6cefe48029aab57b26013a5"
    ),
    "on_foot_at_a_named_place/without_points": (
        "799a40abe18999cd411b4365c1741b31432f4cffa28514f8b7b2e20dd0bb7a02"
    ),
    "on_foot_at_a_named_place/without_points/decoded": (
        "799a40abe18999cd411b4365c1741b31432f4cffa28514f8b7b2e20dd0bb7a02"
    ),
    "drawn_shape/without_points": (
        "9a33e54ceea313e09645d132dab6164e628ee32af5cfc10ac32bfcab4c6049d8"
    ),
    "drawn_shape/without_points/decoded": (
        "9a33e54ceea313e09645d132dab6164e628ee32af5cfc10ac32bfcab4c6049d8"
    ),
    "off_the_land/without_points": (
        "b0e4b8fa2ab1bcac96f168dbb55800c3688db22885a9e42a193a38790d57b5f7"
    ),
    "refused_cutoff/without_points": (
        "f8f7df9d75a0b45e5146bd56494d8798082c850dbf35eb1fc66503db7c5707b8"
    ),
}


def answers(points: bool) -> dict[str, str]:
    store = RecordingStore(PACKAGED, geometry_rows())
    asked = context(
        PACKAGED,
        release_id=RELEASE,
        routing=crooked,
        public_points=LAYERS if points else None,
    )
    found: dict[str, str] = {}
    suffix = "with_points" if points else "without_points"
    for name, request in REQUESTS.items():
        made = area.make_area(store, request, asked)
        found[f"{name}/{suffix}"] = hashlib.sha256(canonical_payload(made)).hexdigest()
        if made.payload is not None:
            decoded = decode_area(store, cast(str, made.payload["area_id"]), asked)
            assert decoded.status == "OK", name
            found[f"{name}/{suffix}/decoded"] = hashlib.sha256(
                canonical_payload(decoded)
            ).hexdigest()
    return found


@pytest.mark.parametrize("points", [True, False], ids=["with_points", "without_points"])
def test_t5_the_bytes_of_an_area_are_those_written_down_from_the_base(
    points: bool,
) -> None:
    found = answers(points)
    suffix = "with_points" if points else "without_points"
    wanted = {
        key: value for key, value in WRITTEN_DOWN.items() if suffix in key.split("/")
    }
    assert len(wanted) == 14
    assert found == wanted


def test_t5_the_written_down_areas_hold_points_on_edges_and_corners() -> None:
    """The bytes are worth their digests: they carry the awkward points."""
    store = RecordingStore(PACKAGED, geometry_rows())
    asked = context(PACKAGED, routing=crooked, public_points=LAYERS)
    made = area.make_area(store, REQUESTS["by_car"], asked)
    assert made.payload is not None
    held = cast(dict[str, list[str]], made.payload["point_feature_ids"])[
        "public_places"
    ]
    assert {"drive-corner-0", "drive-edge-3", "walk-corner-5", "pin"} <= set(held)
    assert "drive-below-the-box" not in held and "far" not in held
    assert cast(dict[str, object], made.payload["units"])["cells"]


def test_t5_the_site_answer_is_the_same_by_the_comparison_of_the_engine(
    loaded_playbook: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The whole answer with the ring of the base and with the present ring."""
    store, ledger, definition = loaded_playbook
    frame = area._frame(store, PACKAGED)
    centre = grid.cell_centre(frame[len(frame) // 2][0])
    pin = (area.reduce_six(centre[0]), area.reduce_six(centre[1]))
    asked = MakeAreaContext(
        store.release_id,
        "public_only",
        definition.name,
        PACKAGED,
        engine.UnregisteredShapes(),
        routing=crooked,
        public_points=layers_around(*pin),
    )
    bundles = []
    for mode in ("walk", "drive"):
        inputs = {
            "activity": "INVENTED-activity",
            "pin": {"lat": pin[0], "lon": pin[1]},
            "mode": mode,
            "cutoff": 5 if mode == "walk" else 10,
            "lang": "en",
        }
        with monkeypatch.context() as base:
            base.setattr(shapes, "_PreparedRing", old._PreparedRing)
            was = engine.execute(
                store,
                definition,
                inputs,
                catalogue(),
                ledger,
                f"INVENTED-{mode}-was",
                area_context=asked,
            )
        now = engine.execute(
            store,
            definition,
            inputs,
            catalogue(),
            ledger,
            f"INVENTED-{mode}-now",
            area_context=asked,
        )
        engine.require_identical(was.wire(), now.wire())
        bundles.append(now)
    roles = bundles[1].area_roles
    assert roles["near"] is not None and roles["wider"] is not None
    assert roles["headline"] == roles["wider"] != roles["near"]


# T6 ------------------------------------------------------------------------

_AT = (D("0.004242"), D("0.004242"))
REFUSED_RINGS: dict[str, Any] = {
    "fold": (
        _AT,
        (D("0.004242"), D("0.014242")),
        (D("0.014242"), D("0.004242")),
        (D("0.014242"), D("0.014242")),
    ),
    "double_corner": (
        _AT,
        _AT,
        (D("0.004242"), D("0.014242")),
        (D("0.014242"), D("0.014242")),
    ),
    "no_area": (_AT, (D("0.014242"), D("0.014242")), (D("0.024242"), D("0.024242"))),
    "two_corners": (_AT, (D("0.014242"), D("0.014242"))),
    "not_a_number": (_AT, (D("NaN"), D("0.014242")), (D("0.014242"), D("0.014242"))),
    "text": (_AT, ("0.014242", D("0.014242")), (D("0.014242"), D("0.004242"))),
    "a_corner_of_three": (
        _AT,
        (D("0.004242"), D("0.014242"), D(0)),
        (D("0.014242"), D("0.014242")),
    ),
    "no_ring": None,
}


@pytest.mark.parametrize("name", sorted(REFUSED_RINGS))
def test_t6_a_refused_outline_keeps_its_class_and_reason_and_names_no_coordinate(
    name: str,
) -> None:
    store = RecordingStore(PACKAGED, geometry_rows())
    request = {
        "latitude": ORIGIN[0],
        "longitude": ORIGIN[1],
        "mode": "drive",
        "cutoff": 10,
    }
    asked = context(
        PACKAGED, routing=lambda *_pin: REFUSED_RINGS[name], public_points=LAYERS
    )
    with pytest.raises(routing.RoutingTilesUnavailable) as refused:
        area.make_area(store, request, asked)
    error = refused.value
    assert str(error) == routing.ROUTING_TILES_UNAVAILABLE
    assert error.__cause__ is None and error.__context__ is None
    assert "4242" not in repr(error)
    was = outcome(lambda: old.ring_is_simple(old.canonical_ring(REFUSED_RINGS[name])))
    now = outcome(
        lambda: shapes.ring_is_simple(shapes.canonical_ring(REFUSED_RINGS[name]))
    )
    assert now == was and "4242" not in now[2]


def test_t6_a_refused_point_of_a_layer_names_no_coordinate() -> None:
    layers = {"layer": (("asked", "0.004242x", D(0)),)}
    shape = SHAPES["ring_with_an_edge_of_no_length"]
    with pytest.raises(ValueError, match=r"\Ageometry text refused\Z") as refused:
        area._point_feature_ids(layers, shape)
    assert "4242" not in repr(refused.value)
    assert outcome(lambda: old_point_feature_ids(layers, shape)) == (
        "refusal",
        "ValueError",
        "geometry text refused",
    )


# T8 ------------------------------------------------------------------------


def _kept_state() -> dict[str, int]:
    """What the modules of an area hold between two calls: sizes, by name."""
    held = {"kept_polygons": shapes._kept_polygon.cache_info().currsize}
    for module in (shapes, grid, area, routing):
        for name, value in vars(module).items():
            if isinstance(value, (dict, list, set)):
                held[f"{module.__name__}.{name}"] = len(value)
            if hasattr(value, "cache_info") and name != "_kept_polygon":
                held[f"{module.__name__}.{name}"] = value.cache_info().currsize
    return held


def test_t8_two_areas_at_one_moment_get_each_its_own_and_nothing_of_a_spot_stays() -> (
    None
):
    store = RecordingStore(PACKAGED, geometry_rows())
    spots = {
        "first": {
            "latitude": ORIGIN[0],
            "longitude": ORIGIN[1],
            "mode": "drive",
            "cutoff": 10,
        },
        "second": {
            "latitude": D("0.002100"),
            "longitude": D("-0.001400"),
            "mode": "drive",
            "cutoff": 10,
        },
    }
    alone = {
        name: canonical_payload(
            area.make_area(
                store, request, context(PACKAGED, routing=crooked, public_points=LAYERS)
            )
        )
        for name, request in spots.items()
    }
    assert alone["first"] != alone["second"]
    before = _kept_state()
    # The finished areas that other tests of this process still hold.
    earlier = [item for item in gc.get_objects() if type(item) is area.MakeAreaResult]
    together = threading.Barrier(2, timeout=30)

    def met(mode: str, minutes: int, latitude: Decimal, longitude: Decimal) -> Any:
        together.wait()  # both areas are in the making before either goes on
        return crooked(mode, minutes, latitude, longitude)

    keeper: KeptAreas[Any] = KeptAreas(lambda: frozenset())
    asked = context(PACKAGED, routing=met, point_snapshot=lambda: LAYERS, kept=keeper)
    made: dict[str, bytes] = {}
    failed: list[BaseException] = []

    def make(name: str) -> None:
        try:
            made[name] = canonical_payload(area.make_area(store, spots[name], asked))
        except BaseException as error:  # handed to the asserting thread
            failed.append(error)

    threads = [threading.Thread(target=make, args=(name,)) for name in spots]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    assert not failed and made == alone
    # Look into the state: the keeper of areas and the modules hold no spot.
    assert len(keeper) == 0
    assert keeper._kept == {} and keeper._making == {} and keeper._bytes == 0
    assert _kept_state() == before
    gc.collect()
    left = [
        item
        for item in gc.get_objects()
        if type(item) is area.MakeAreaResult
        and not any(item is held for held in earlier)
    ]
    assert left == []
