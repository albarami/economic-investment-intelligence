"""Two places of one seat: each answer keeps its own facts, chains and silence.

Every zone, source, point and listed place here is invented. The helpers and
the invented points are imported from the one-place HTTP tests; none of them
is copied.
"""

import json
from decimal import Decimal

from product.tests.ledger_clock_support import (
    freeze_ledger_clock,
    freeze_searched_log_clocks,
    prove_fixed_ledger_clock,
)
from product.tests.public_http_support import Client
from product.tests.test_point_context_http import (
    FAR,
    NORTH,
    RING,
    answered,
    area,
    ask,
    centres_at,
    facts_of,
    kept_for,
    named_in,
    positions,
    released,
    stations_at,
)
from product.tests.test_point_here_http import _metres, _place, _rows
from product.tests.test_shapes_http import refused
from public_release_fixture import POINT_CENTRES

LAYER = "/api/layers/zone_electricity_growth"
METRES_OR_COUNT = frozenset({"metres", "count"})
FIRST_REACH = 500
OTHER_REACH = 250
# The invented centres, each as a row with its position.
CENTRES = [
    (key, {"lat": lat, "lon": lon})
    for key, (kind, _source, lat, lon) in POINT_CENTRES.items()
    if kind == "centre"
]
# Invented listed places for X01, by directory and its key column. The first
# directory has two beside RING and three beside FAR, the second one beside FAR
# alone. No two of them lie at one distance from their point.
ADDED = {
    "pub_place": (
        "place_id",
        [
            _place("INVENTED-pair-ring-a", "0.516525", "0.140625"),
            _place("INVENTED-pair-ring-b", "0.515625", "0.142425"),
            _place("INVENTED-pair-far-a", "2.250400", "0.140625"),
            _place("INVENTED-pair-far-b", "2.248500", "0.140625"),
            _place("INVENTED-pair-far-c", "2.250000", "0.143825"),
        ],
    ),
    "pub_place_fsq": (
        "fsq_place_id",
        [
            {
                "fsq_place_id": "INVENTED-pair-far-d",
                "name": "INVENTED-pair-far-d",
                "lat": Decimal("2.252200"),
                "lon": Decimal("0.140625"),
            }
        ],
    ),
}
LISTED = [
    ((table, "public_places:" + row[column]), row)
    for table, (column, rows) in ADDED.items()
    for row in rows
]


def with_places(tables):
    """The invented release with the listed places of X01 in both directories."""
    return tuple(
        _rows(
            table,
            (
                *table.rows,
                *({**table.rows[0], **row} for row in ADDED[table.name][1]),
            ),
        )
        if table.name in ADDED
        else table
        for table in tables
    )


def reached(point, rows):
    """The rows inside the closed first reach of one point, nearest first:
    the key of each beside the metres that are shown for it."""
    measured = sorted((_metres(point, row), key) for key, row in rows)
    return [
        (key, shown) for (unrounded, shown), key in measured if unrounded <= FIRST_REACH
    ]


def worked_out(point):
    """The figures of one point, family by family, from the invented rows alone:
    beside each key the unit and the value that its Fact has to show."""
    centres, stations = centres_at(point), stations_at(point)
    inside, places = reached(point, CENTRES), reached(point, LISTED)
    return {
        "nearest": [(key, "metres", centres.distance_m) for key in centres.keys],
        "station": [(key, "metres", stations.distance_m) for key in stations.keys],
        "within": [(None, "count", len(inside))],
        "inside": [(key, "metres", shown) for key, shown in inside],
        "places": [(key, "metres", shown) for key, shown in places],
        "listed": [
            (table, "count", sum(key[0] == table for key, _shown in places))
            for table in ADDED
        ],
    }


def named(body):
    """The same families as one answer gives them, in its own order: beside
    each key of a measured slot the Fact that the slot names for it."""
    payload, facts = body["payload"], facts_of(body)
    nearest, station, within = (payload[k] for k in ("nearest", "station", "within"))
    places = payload["here"]["places"]
    slots = {
        "nearest": zip(nearest["keys"], nearest["fact_ids"], strict=True),
        "station": zip(station["keys"], station["fact_ids"], strict=True),
        "within": [(None, within["count_fact_id"])],
        "inside": [(item["key"], item["fact_id"]) for item in within["items"]],
        "places": [
            ((item["table"], item["key"]), item["distance_fact_id"])
            for item in places["items"]
        ],
        "listed": [(count["table"], count["fact_id"]) for count in places["counts"]],
    }
    return {
        family: [(key, facts[fact_id]) for key, fact_id in pairs]
        for family, pairs in slots.items()
    }


def figures(both, family):
    """One family of both answers: each key with the unit and the value shown."""
    return [
        [(key, fact["unit"], fact["value"]) for key, fact in held[family]]
        for held in both
    ]


def own_facts(body):
    """The identifiers of the Facts of one answer that are of its own area."""
    return {
        fact["fact_id"]
        for fact in body["facts"]
        if fact["geography"]["kind"] == "area_shape"
    }


def metres_or_count(body, area_id):
    """The metres and counts of one answer: those of its area, and the published.

    A published figure of a district or a municipality names that geography and
    can stand in both answers. Any other figure is of the requested area, and so
    is everything that is measured from the place itself.
    """
    held = [fact for fact in body["facts"] if fact["unit"] in METRES_OR_COUNT]
    published = [fact for fact in held if fact["geography"]["kind"] == "public"]
    own = [fact for fact in held if fact["geography"]["kind"] != "public"]
    assert own and published
    assert {fact["geography"].get("area_id") for fact in own} == {area_id}
    assert all(fact["geography"]["public_code"] for fact in published)
    assert all("area_id" not in fact["geography"] for fact in published)
    payload = body["payload"]
    measured = json.dumps(
        [payload[slot] for slot in ("nearest", "station", "within")]
        + [payload["here"]["places"]]
    )
    assert [fact["fact_id"] for fact in own if fact["fact_id"] in measured]
    assert not [fact["fact_id"] for fact in published if fact["fact_id"] in measured]
    return (
        {fact["fact_id"] for fact in own},
        {fact["fact_id"] for fact in published},
    )


def opened(client, fact_id):
    """The lineage of one Fact, as this seat asks for it."""
    return client.get("/api/facts/" + fact_id + "/lineage")


def test_two_places_keep_their_own_facts(tmp_path):
    """X01: each metres or count Fact keeps its own area or published geography,
    and each figure of a place shows the value worked out for that place."""
    own = worked_out(RING), worked_out(FAR)
    # First: no value of a family at one point is a value of it at the other,
    # and the listed places of one point lie at different distances. So no
    # exchanged figure, between the points or inside one list, can stay green.
    for family, at_ring in own[0].items():
        at_far = own[1][family]
        assert at_ring != at_far, family
        assert {figure[1:] for figure in at_ring}.isdisjoint(
            {figure[1:] for figure in at_far}
        ), family
    for at in own:
        assert at["nearest"] and at["station"] and at["listed"][0][2] >= 2
        assert len({shown for _key, _unit, shown in at["places"]}) == len(at["places"])
    with released(tmp_path / "own-facts", change=with_places) as held:
        visitor = Client(held[0])
        first_id = area(visitor, RING, "distance", FIRST_REACH)
        second_id = area(visitor, FAR, "distance", FIRST_REACH)
        first = answered(ask(visitor, first_id))
        second = answered(ask(visitor, second_id))
        assert first["status"] == "OK" and second["status"] == "OK"
        assert first["payload"]["nearest"]["keys"]
        assert second["payload"]["nearest"]["keys"]
        assert first["payload"]["station"]["keys"]
        assert second["payload"]["station"]["keys"]
        assert (
            first["payload"]["nearest"]["keys"] != second["payload"]["nearest"]["keys"]
        )
        assert (
            first["payload"]["station"]["keys"] != second["payload"]["station"]["keys"]
        )
        first_own, first_published = metres_or_count(first, first_id)
        second_own, second_published = metres_or_count(second, second_id)
        assert first_own.isdisjoint(second_own | second_published)
        assert second_own.isdisjoint(first_published)
        assert first["release_id"] == second["release_id"] == held[1].release_id
        told = named(first), named(second)
        assert figures(told, "nearest") == [at["nearest"] for at in own]
        assert figures(told, "station") == [at["station"] for at in own]
        assert figures(told, "within") == [at["within"] for at in own]
        assert figures(told, "inside") == [at["inside"] for at in own]
        assert figures(told, "places") == [at["places"] for at in own]
        assert figures(told, "listed") == [at["listed"] for at in own]
        # Every own metres or count of an answer is one of the Facts held above.
        for families, own_ids in zip(told, (first_own, second_own), strict=True):
            assert {
                fact["fact_id"] for pairs in families.values() for _key, fact in pairs
            } == own_ids


def test_both_places_chains_stay_open_for_the_seat(tmp_path):
    """X02: after A, B and A at another reach, every chain stays this seat's."""
    with released(tmp_path / "chains") as held:
        app = held[0]
        visitor = Client(app)
        first_id = area(visitor, RING, "distance", FIRST_REACH)
        second_id = area(visitor, FAR, "distance", FIRST_REACH)
        again_id = area(visitor, RING, "distance", OTHER_REACH)
        answers = [
            answered(ask(visitor, first_id)),
            answered(ask(visitor, second_id)),
            answered(ask(visitor, again_id)),
        ]
        identifiers = []
        for body in answers:
            assert body["status"] == "OK"
            assert body["facts"]
            identifiers.extend(fact["fact_id"] for fact in body["facts"])
        assert identifiers
        stranger = Client(app)
        for fact_id in identifiers:
            assert opened(visitor, fact_id).status_code == 200
            refused(opened(stranger, fact_id), 404, "NOT_FOUND")


def test_two_places_of_one_zone_share_the_layer_fact(tmp_path):
    """X03: two points of one zone name the layer's one multiple Fact."""
    with released(tmp_path / "one-zone") as held:
        visitor = Client(held[0])
        first = answered(ask(visitor, area(visitor, RING, "distance", FIRST_REACH)))
        second = answered(ask(visitor, area(visitor, NORTH, "distance", FIRST_REACH)))
        assert first["status"] == "OK" and second["status"] == "OK"
        first_zones = [
            row["feature_id"] for row in first["payload"]["zone"]["outlines"]
        ]
        second_zones = [
            row["feature_id"] for row in second["payload"]["zone"]["outlines"]
        ]
        assert first_zones and first_zones == second_zones
        (first_multiple,) = first["payload"]["multiple"]
        (second_multiple,) = second["payload"]["multiple"]
        assert first_multiple["fact_id"] and second_multiple["fact_id"]
        assert first_multiple["fact_id"] == second_multiple["fact_id"]
        layer = answered(visitor.get(LAYER))
        assert first_multiple["fact_id"] in facts_of(layer)
        assert first["payload"]["series"]
        assert first["payload"]["series"] == second["payload"]["series"]
        # The zone is shared; what is measured from each place is not.
        first_own, second_own = own_facts(first), own_facts(second)
        assert first_own and second_own
        assert first_own.isdisjoint(second_own)


def test_two_answers_leave_no_position(tmp_path, monkeypatch, capfd, caplog):
    """X04: after both answers nothing kept or written names either place."""
    with released(tmp_path / "kept") as held:
        app, _store, ledger, _rows = held
        visitor = Client(app)
        freeze_ledger_clock(monkeypatch)
        freeze_searched_log_clocks(monkeypatch)
        first_id = area(visitor, RING, "distance", FIRST_REACH)
        second_id = area(visitor, FAR, "distance", FIRST_REACH)
        capfd.readouterr()
        caplog.clear()
        first = answered(ask(visitor, first_id))
        second = answered(ask(visitor, second_id))
        assert first["facts"] and second["facts"]
        assert first_id in {fact["geography"].get("area_id") for fact in first["facts"]}
        assert second_id in {
            fact["geography"].get("area_id") for fact in second["facts"]
        }
        seat = app.state.sessions.shapes(visitor.cookies["eii_session"]).seat
        leaves = kept_for(app)
        assert seat in leaves
        assert {fact["fact_id"] for fact in first["facts"]} <= set(leaves)
        assert {fact["fact_id"] for fact in second["facts"]} <= set(leaves)
        assert named_in(leaves, first_id, RING) == ([], [])
        assert named_in(leaves, second_id, FAR) == ([], [])
        written = capfd.readouterr()
        blob = "\n".join(
            (
                json.dumps(ledger.rows()),
                written.out,
                written.err,
                caplog.text,
            )
        )
        looked_for = (
            *positions(first_id, RING),
            *positions(second_id, FAR),
        )
        prove_fixed_ledger_clock(ledger.rows(), looked_for)
        for area_id, point in ((first_id, RING), (second_id, FAR)):
            assert [found for found in positions(area_id, point) if found in blob] == []
