"""Invented Public feature positions: membership belongs to the server."""

from decimal import Decimal

import pytest
from product.tests.make_area_support import (
    INSIDE_RING,
    NO_CELL,
    SHAPE_INSIDE,
    RecordingStore,
    box_route,
    context,
    geometry_rows,
)

from eii_core.shapes import great_circle_m
from eii_product.api.public_layers import PUBLIC_POINT_LAYER_KEYS
from eii_product.store.registry import PACKAGED
from eii_product.tools.make_area import MakeAreaResult, PublicPoint, make_area

# Points use the core's latitude/longitude order, not GeoJSON order.
POLYGON_POINTS = (
    ("edge", Decimal("0.005"), Decimal("0")),
    ("vertex", *INSIDE_RING[2]),
    ("inside", Decimal("0"), Decimal("0")),
    ("outside", Decimal("0.02"), Decimal("0.02")),
)


def test_p5_polygon_membership_includes_edges_and_vertices() -> None:
    result = make_area(
        RecordingStore(PACKAGED, geometry_rows()),
        {"shape_id": SHAPE_INSIDE},
        context(PACKAGED, public_points={"public_places": POLYGON_POINTS}),
    )
    assert result.status == "OK"
    assert result.payload["point_feature_ids"] == {
        "public_places": ["edge", "inside", "vertex"]
    }


def test_each_public_point_layer_includes_boundary_and_drops_outside() -> None:
    assert set(PUBLIC_POINT_LAYER_KEYS) == {
        "public_places",
        "commercial_points",
        "address_points",
        "landmarks",
        "fdi_projects",
    }
    result = make_area(
        RecordingStore(PACKAGED, geometry_rows()),
        {"shape_id": SHAPE_INSIDE},
        context(
            PACKAGED,
            public_points=dict.fromkeys(PUBLIC_POINT_LAYER_KEYS, POLYGON_POINTS),
        ),
    )
    assert result.status == "OK"
    assert result.payload["point_feature_ids"] == {
        key: ["edge", "inside", "vertex"] for key in PUBLIC_POINT_LAYER_KEYS
    }


def _pin_area(
    mode: str, cutoff: int, points: tuple[PublicPoint, ...]
) -> MakeAreaResult:
    lat, lon = NO_CELL
    return make_area(
        RecordingStore(PACKAGED, geometry_rows()),
        {"latitude": lat, "longitude": lon, "mode": mode, "cutoff": cutoff},
        context(
            PACKAGED,
            routing=box_route,
            public_points=dict.fromkeys(PUBLIC_POINT_LAYER_KEYS, points),
        ),
    )


def test_radius_membership_includes_the_cutoff_and_drops_beyond() -> None:
    lat, lon = NO_CELL
    # A three-degree bearing gives an exact float distance at this pin.
    cutoff = (Decimal("0.017870219691019346"), Decimal("0.015742666983703777"))
    centre = (float(lat), float(lon))
    assert great_circle_m(centre, (float(cutoff[0]), float(cutoff[1]))) == 250
    result = _pin_area(
        "distance",
        250,
        (("pin", lat, lon), ("cutoff", *cutoff), ("beyond", lat + 1, lon)),
    )
    assert result.status == "OK"
    assert result.payload["point_feature_ids"] == {
        key: ["cutoff", "pin"] for key in PUBLIC_POINT_LAYER_KEYS
    }


@pytest.mark.parametrize("mode", ["walk", "drive"])
def test_walk_and_drive_membership_includes_a_ring_edge(mode: str) -> None:
    lat, lon = NO_CELL
    result = _pin_area(
        mode,
        5,
        (
            ("vertex", lat, lon),
            ("edge", lat, lon + Decimal("0.000005")),
            ("outside", lat + 1, lon),
        ),
    )
    assert result.status == "OK"
    assert result.payload["outline"]["type"] == "Polygon"
    assert result.payload["point_feature_ids"] == {
        key: ["edge", "vertex"] for key in PUBLIC_POINT_LAYER_KEYS
    }


@pytest.mark.parametrize("mode", ["distance", "walk", "drive"])
def test_membership_uses_returned_outline_even_without_base_cell(mode: str) -> None:
    lat, lon = NO_CELL
    result = make_area(
        RecordingStore(PACKAGED, geometry_rows()),
        {
            "latitude": lat,
            "longitude": lon,
            "mode": mode,
            "cutoff": 250 if mode == "distance" else 5,
        },
        context(
            PACKAGED,
            routing=box_route,
            public_points={
                "public_places": (("inside", lat, lon), ("outside", lat + 1, lon + 1)),
                "health_centres": (),
            },
        ),
    )
    assert result.status == "OK"
    assert result.payload["record"]["anchor_cell"] is None
    assert result.payload["point_feature_ids"] == {
        "health_centres": [],
        "public_places": ["inside"],
    }


def test_missing_point_snapshot_is_unavailable_not_an_empty_result() -> None:
    result = make_area(
        RecordingStore(PACKAGED, geometry_rows()),
        {"shape_id": SHAPE_INSIDE},
        context(PACKAGED),
    )
    assert result.payload["point_feature_ids"] is None
