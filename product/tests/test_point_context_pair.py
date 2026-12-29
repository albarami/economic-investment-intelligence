"""Two places of one seat: each answer keeps its own facts, chains and silence.

Every zone, source and point here is invented. The helpers and the invented
points are imported from the one-place HTTP tests; none of them is copied.
"""

import json

from product.tests.public_http_support import Client
from product.tests.test_point_context_http import (
    FAR,
    NORTH,
    RING,
    answered,
    area,
    ask,
    facts_of,
    kept_for,
    named_in,
    positions,
    released,
)
from product.tests.test_shapes_http import refused

LAYER = "/api/layers/zone_electricity_growth"
METRES_OR_COUNT = frozenset({"metres", "count"})
FIRST_REACH = 500
OTHER_REACH = 250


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
    """X01: each metres or count Fact keeps its own area or published geography."""
    with released(tmp_path / "own-facts") as held:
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


def test_two_answers_leave_no_position(tmp_path, capfd, caplog):
    """X04: after both answers nothing kept or written names either place."""
    with released(tmp_path / "kept") as held:
        app, _store, ledger, _rows = held
        visitor = Client(app)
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
        for area_id, point in ((first_id, RING), (second_id, FAR)):
            assert [found for found in positions(area_id, point) if found in blob] == []
