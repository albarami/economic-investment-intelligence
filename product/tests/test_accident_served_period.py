"""J1: the mounted invented release serves the latest accident year only.

Counts are read from the served facts. The layer keeps the latest period by
taking ``rows[-1]["period"]`` after the query's period order.
"""

from __future__ import annotations

from product.tests.test_mounted_release_http import loaded as loaded
from product.tests.test_mounted_release_http import mounted as mounted

CAVEAT = "accidents_recorded_not_risk"


def _served(body: dict[str, object]) -> dict[str, dict[str, object]]:
    facts = body["facts"]
    assert isinstance(facts, list)
    zones = {
        fact["geography"]["public_code"]: fact["value"]
        for fact in facts
        if fact["unit"] == "published_text"
    }
    counts: dict[str, dict[str, object]] = {}
    for fact in facts:
        if fact["unit"] != "count":
            continue
        zone = zones[fact["geography"]["public_code"]]
        assert isinstance(zone, str)
        counts[zone] = fact
    return counts


def test_accidents_layer_serves_the_latest_year_only(mounted: object) -> None:
    client = mounted[0]
    response = client.get("/api/layers/accidents")
    assert response.status_code == 200
    body = response.json()
    facts = body["facts"]
    assert isinstance(facts, list) and facts
    assert {fact["period"] for fact in facts} == {"2024"}
    for fact in facts:
        if fact["unit"] == "count":
            assert fact["period"] == "2024"
            assert fact["caveat_keys"] == [CAVEAT]
            assert fact["value"] != 9
    counts = _served(body)
    assert set(counts) == {"51", "52"}
    assert counts["51"]["value"] == 5
    assert counts["52"]["value"] == 0
    assert type(counts["52"]["value"]) is int
    features = body["payload"]["layers"][0]["features"]
    assert {feature["source_zone"] for feature in features} == {"51", "52"}
