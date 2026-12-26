"""The shorter ways of a pressed spot give the answers of the plain ways (S3-T28)."""

import re
from decimal import Decimal

import pytest

from eii_core.shapes import exact_point, point_in_polygon
from eii_product.store import normalise
from eii_product.store.normalise import (
    LONG_GEOMETRY,
    hold_geometry,
    is_geometry_text,
)
from eii_product.store.protocol import StoreRefusal
from eii_product.tools import make_area

D = Decimal
# Longitude first, as an outline of an area is written; closed; not convex.
RING = [[D(x), D(y)] for x, y in ("00", "40", "44", "22", "04", "00")]
NO_LENGTH = [[D(x), D(y)] for x, y in ("00", "00", "40", "44", "04", "00")]
STEPS = [D(n) / 2 for n in range(-2, 11)] + [D("4.000001"), D("-0.000001")]
POINTS = tuple((f"p{lat}:{lon}", lat, lon) for lat in STEPS for lon in STEPS)


@pytest.mark.parametrize("ring", [RING, NO_LENGTH], ids=["ring", "edge_of_no_length"])
def test_the_points_of_an_area_are_those_of_the_exact_test(ring):
    exact = (tuple(exact_point(lat, lon) for lon, lat in ring),)
    plain = sorted(
        key
        for key, lat, lon in POINTS
        if point_in_polygon(exact_point(lat, lon), exact)
    )
    shape = {"type": "Polygon", "coordinates": [ring]}
    assert make_area._point_feature_ids({"layer": POINTS}, shape) == {"layer": plain}
    assert plain and (ring is NO_LENGTH or len(plain) < len(POINTS))


def test_a_point_far_from_the_area_is_never_made_exact(monkeypatch):
    asked = []
    real = make_area.exact_point
    monkeypatch.setattr(
        make_area, "exact_point", lambda *pair: asked.append(pair) or real(*pair)
    )
    layers = {"layer": (("near", D(1), D(1)), ("far", D(9), D(1)), ("off", D(1), D(9)))}
    shape = {"type": "Polygon", "coordinates": [RING]}
    assert make_area._point_feature_ids(layers, shape) == {"layer": ["near"]}
    assert asked[len(RING) :] == [(D(1), D(1))]


LONG = "01" + "AF" * LONG_GEOMETRY


@pytest.mark.parametrize(
    "text",
    [
        LONG,
        LONG + "0",
        LONG + "\n",
        LONG[:-1] + "a",
        LONG[:-1] + "G",
        "00" + LONG[2:],
        LONG[: LONG_GEOMETRY - 2],
        LONG[:LONG_GEOMETRY],
        LONG[: LONG_GEOMETRY - 3],
        "01",
        "0",
        "",
    ],
)
def test_a_geometry_text_is_judged_by_every_character(text):
    """Asked twice: the second answer of a long text is the remembered one."""
    wanted = re.fullmatch(r"01(?:[0-9A-F]{2})*", text) is not None and text[-1:] != "\n"
    for _ in range(2):
        assert is_geometry_text(LONG) is True
        assert is_geometry_text(text) is wanted
        if wanted:
            assert hold_geometry(text) == text
        else:
            with pytest.raises(StoreRefusal):
                hold_geometry(text)


def test_only_a_long_text_is_remembered():
    normalise._long_geometry.cache_clear()
    for _ in range(3):
        assert is_geometry_text(LONG) and is_geometry_text("01AF")
        assert not is_geometry_text(LONG.encode())
    held = normalise._long_geometry.cache_info()
    assert (held.currsize, held.misses, held.hits) == (1, 1, 2)
    assert held.maxsize == 4096
