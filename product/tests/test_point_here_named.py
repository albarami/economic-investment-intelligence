"""Each Fact of an honest answer for a pressed spot is named by one slot of it.

The case and its releases stood in ``test_point_here_http.py`` and are taken
from there unchanged, so that the two files run in two parts of the product
suite. In the words below "this file" is still that one, and "the other file"
is ``test_point_context_http.py``. Every district, parcel, zoning polygon,
building, place, count and source here is invented.
"""

import copy
from contextlib import contextmanager, nullcontext

import pytest
from product.tests.public_http_support import Client
from product.tests.test_point_context_http import (
    APART,
    CORNER,
    EDGE,
    HOLE,
    ISLAND,
    LAYERS,
    NO_ELECTRICITY,
    NORTH,
    OUTLINES,
    OVERLAP,
    OWN_CORNER,
    UNCOVERED,
    answered,
    ask,
    one,
    outlined,
    released,
    rewritten,
    second_publisher,
    tables_with,
    without,
)
from product.tests.test_point_context_http import FAR as AWAY
from product.tests.test_point_here_http import (  # noqa: F401
    BARE,
    CLEAR,
    EMPTY,
    FRINGE,
    IN_HOLE,
    MARKET,
    NEIGHBOUR,
    NOTCH,
    ON_EDGE,
    SECOND_PART,
    SPOT,
    TWO_ZONINGS,
    WITHHELD_ONLY,
    _misnamed,
    _no_parcels_and_no_zoning,
    _price_of_an_unknown_basis,
    _prices_of_one_year,
    _published_ranges,
    _slots,
    _unnamed,
    homes,
    unreviewed_shop,
    wide,
    widen,
    world,
)
from public_release_fixture import (
    POINT_OUT,
    POINT_ST_N,
    POINT_ST_S,
    POINT_TIE_N,
    SOURCE_ID,
    ZONE_SOURCE,
    typed_empty_geometry,
)


@contextmanager
def _emptied(folder):
    with (
        typed_empty_geometry(),
        released(folder, tables_with(dict.fromkeys(LAYERS, lambda rows: []))) as held,
    ):
        yield held


def _changed(changes):
    """A release of the other file: its own rows with these changes of tables."""
    return lambda folder: released(folder, tables_with(changes))


def _metric_price(tables):
    """A price already per square metre has no second price per square foot."""
    change = tables_with(
        {"pub_land_price": lambda rows: one(rows, price_basis="per_m2")}
    )
    return change(widen(tables))


def _rows_changed(rows):
    return one(rows, 0, value=rows[0]["value"] + 1)


def _zones_changed(rows):
    rows = rewritten("zone_code", "INVENTED-zone-a", source_id=SOURCE_ID)(rows)
    return without("zone_code", "INVENTED-zone-b")(rows)


def _centres_changed(rows):
    rows = rewritten("feature_key", POINT_TIE_N, source_id=ZONE_SOURCE)(rows)
    return without("feature_key", POINT_OUT)(rows)


# Each invented release that an honest answer of the two files is asked of,
# beside the two that this file keeps for all its cases (``wide``, ``homes``):
# first the ones with all the land of the other file, then the widened ones.
_WHOLE_LAND = {
    "unchanged": released,
    "empty tables": _emptied,
    "tables left out": _changed(dict.fromkeys(LAYERS)),
    "the four tables left out": _changed(dict.fromkeys([*LAYERS, "pub_zone_utility"])),
    **{
        "no electricity, " + name: _changed({"pub_zone_utility": change})
        for name, change in NO_ELECTRICITY.items()
    },
    "two publishers of stations": _changed(
        {
            "pub_health_centre": lambda rows: [
                {**row, "source_id": SOURCE_ID} for row in rows
            ],
            "pub_rail_plan": rewritten(
                "feature_key", POINT_ST_S, source_id=ZONE_SOURCE
            ),
        }
    ),
    "changed rows": _changed(
        {
            "zone": _zones_changed,
            "pub_health_centre": _centres_changed,
            "pub_rail_plan": without("feature_key", POINT_ST_N),
            "pub_zone_utility": _rows_changed,
        }
    ),
    "second line of the utility chain": _changed({"fact_lineage": second_publisher}),
    **{
        name + " of " + str(count): _changed(outlined(name, count))
        for name in OUTLINES
        for count in (1, 2)
    },
}
_RELEASES = {
    **_WHOLE_LAND,
    "unreviewed shop": lambda folder: world(folder, change=unreviewed_shop),
    "no outlines of buildings": lambda folder: world(folder, building=False),
    "no parcels and no zoning": lambda folder: world(
        folder, change=_no_parcels_and_no_zoning
    ),
    "prices of one year": lambda folder: world(folder, change=_prices_of_one_year),
    "price per square metre": lambda folder: world(folder, change=_metric_price),
    "published ranges": lambda folder: world(folder, change=_published_ranges),
    "price of an unknown basis": lambda folder: world(
        folder, change=_price_of_an_unknown_basis
    ),
}
# The spots of this file that every release here answers; and its spot at the
# top of the land with those of the other file, which a widened release, with
# less land, may leave off it.
_OWN = (
    *(SPOT, IN_HOLE, ON_EDGE, SECOND_PART, NEIGHBOUR, BARE, EMPTY),
    *(NOTCH, CLEAR, TWO_ZONINGS, WITHHELD_ONLY, MARKET),
)
_THEIRS = (
    *(FRINGE, HOLE, ISLAND, EDGE, CORNER, OVERLAP),
    *(OWN_CORNER, UNCOVERED, NORTH, AWAY, APART),
)
_PLAIN = tuple(_WHOLE_LAND)


def _pressed(client, point, mode="distance", cutoff=500):
    """The pin and the answer at one spot; None at a spot that is off the land."""
    spot = {"latitude": point[0], "longitude": point[1]}
    made = answered(
        client.post(
            "/api/tools/make_area", json={**spot, "mode": mode, "cutoff": cutoff}
        )
    )
    if made["status"] == "OUT_OF_SCOPE":
        return None
    assert made["status"] == "OK"
    pin = made["payload"]["area_id"]
    return pin, answered(ask(client, pin))


@pytest.mark.parametrize("name", ["wide", "homes", *_RELEASES])
def test_every_fact_of_an_honest_answer_is_named_by_a_slot(request, tmp_path, name):
    """The counter-case: an honest answer holds no Fact that no slot names, no
    identifier twice, and no slot that names another figure than its own, at
    every spot of the two files and in both modes."""
    presses = [*((point, "distance", 500) for point in (*_OWN, *_THEIRS))]
    presses += [(SPOT, "walk", 5), (AWAY, "walk", 5)]
    with (
        nullcontext(request.getfixturevalue(name))
        if name in ("wide", "homes")
        else _RELEASES[name](tmp_path / "release")
    ) as held:
        visitor, mount = Client(held[0]), held[0].state.release_mount
        answers = [_pressed(visitor, *press) for press in presses]
        wrong = [_misnamed(got[1], got[0], mount) for got in answers if got]
        # Two slots that have taken the Fact of each other: the check finds both.
        pin, turned = copy.deepcopy(next(g for g in answers if g and g[1]["facts"]))
        slots = _slots(turned["payload"], pin)
        (a, i), (b, j) = next(
            ((h, k), (g, n))
            for h, k, m in slots
            for g, n, w in slots
            if m != w and h[k] != g[n]
        )
        a[i], b[j] = b[j], a[i]
        found = _misnamed(turned, pin, mount)
    off = [press[0] for press, got in zip(presses, answers, strict=True) if not got]
    assert set(off) <= (set() if name in _PLAIN else set(_THEIRS))
    bodies = [got[1] for got in answers if got]
    assert [body["status"] for body in bodies] == ["OK"] * len(bodies)
    assert [_unnamed(body) for body in bodies] == [([], [])] * len(bodies)
    assert wrong == [[]] * len(bodies)
    # The check itself finds a Fact that no slot names, and one that stands twice.
    first = next(body for body in bodies if body["facts"])
    extra = {**first["facts"][0], "fact_id": "f_" + "0" * 32}
    assert _unnamed({**first, "facts": [*first["facts"], extra, extra]}) == (
        [extra["fact_id"]] * 2,
        [extra["fact_id"]],
    )
    assert len(found) == 2
