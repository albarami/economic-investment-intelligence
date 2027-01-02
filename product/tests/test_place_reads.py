"""Invented closed place-card cases; no source cache, service or browser."""

import json
import math
import random
from datetime import date
from decimal import Decimal

import pytest
from product.tests.point_here_http_support import NEIGHBOUR
from product.tests.point_here_http_support import SPOT as BUILDING_SPOT
from product.tests.point_here_http_support import fsq_building as fsq_building
from product.tests.test_tools_http import service as service
from product.tests.test_tools_http import shape_area

# The source's identifiers are the only real values in these invented rows.
CAFE = "4bf58dd8d48988d16d941735"
COFFEE = "4bf58dd8d48988d1e0931735"
FOOD = "4bf58dd8d48988d16e941735"
WITHHELD = "4bf58dd8d48988d125941735"
EDITION = "2026-03-21"


def listed(store, key="INVENTED-cafe", **changes):
    return {
        **store.tables["pub_place_fsq"][0],
        "fsq_place_id": key,
        "name": "INVENTED Cafe",
        "name_ar": None,
        "category_ids": CAFE,
        "category_labels": "INVENTED Cafe",
        "source_release": EDITION,
        "date_closed": None,
        "lon": Decimal("1"),
        "lat": Decimal("1"),
        **changes,
    }


def cafe(store, key="INVENTED-cafe", **changes):
    return {
        **store.tables["pub_place"][0],
        "place_id": key,
        "name": "INVENTED Cafe",
        "name_ar": None,
        "category": "cafe",
        "display_context": "outside",
        "confidence": Decimal("0.7000"),
        "lon": Decimal("1"),
        "lat": Decimal("1"),
        **changes,
    }


def value(body, entry):
    return next(f["value"] for f in body["facts"] if f["fact_id"] == entry["fact_id"])


def mounted_memory(store):
    from copy import deepcopy

    from eii_product.api.release import MountedRelease

    mount = object.__new__(MountedRelease)
    mount.store = store
    mount.rows = deepcopy(store.tables)
    mount.artefact_lineages = {}
    mount.citations = {}
    mount.emitted = {}
    mount.answered = {}
    mount.summary = lambda: {
        "tables": [
            {"tableName": row["table_name"]} for row in store.tables["release_manifest"]
        ]
    }
    return mount


def district_tables(store):
    from shapely.geometry import MultiPolygon, Polygon

    source = "INVENTED-border-source"
    original = next(
        row
        for row in store.tables["source_registry"]
        if row["source_id"] == store.tables["pub_place"][0]["source_id"]
    )
    store.tables["source_registry"] = [
        *store.tables["source_registry"],
        {**original, "source_id": source, "title": "INVENTED district borders"},
    ]
    polygons = [
        Polygon(
            [(0, 0), (1, 0), (1, 2), (0, 2)],
            holes=[[(0.2, 0.2), (0.4, 0.2), (0.4, 0.4), (0.2, 0.4)]],
        ),
        MultiPolygon(
            [
                Polygon([(1, 0), (2, 0), (2, 2), (1, 2)]),
                Polygon([(3, 0), (4, 0), (4, 2), (3, 2)]),
            ]
        ),
        Polygon([(5, 0), (6, 0), (6, 2), (5, 2)]),
        Polygon([(7, 0), (8, 0), (8, 2), (7, 2)]),
    ]
    keys = ["INVENTED-A", "INVENTED-B", "INVENTED-C", "INVENTED-D"]
    store.tables["district"] = [
        dict(
            district_key=key,
            name_en=key,
            name_ar="منطقة مختلقة",
            municipality_code="INVENTED-M",
            geometry=polygon.wkb,
            source_id=source,
        )
        for key, polygon in zip(keys, polygons, strict=True)
    ]
    store.tables["pub_census_district"] = [
        dict(
            district_key=key,
            period=period,
            indicator="residents",
            unit="persons",
            value=Decimal(amount),
            source_id=original["source_id"],
        )
        for key, period, amount in [
            (keys[0], "2020", 100),
            (keys[1], "2015", 300),
            (keys[3], "2020", 0),
        ]
    ]
    for table in ("district", "pub_census_district"):
        store.tables["release_manifest"] = [
            row
            for row in store.tables["release_manifest"]
            if row["table_name"] != table
        ]
        store.tables["release_manifest"].append(
            {**store.tables["release_manifest"][0], "table_name": table}
        )
        template = next(
            row
            for row in store.tables["fact_lineage"]
            if row["table_name"] == "pub_place"
        )
        store.tables["fact_lineage"] = [
            row for row in store.tables["fact_lineage"] if row["table_name"] != table
        ]
        store.tables["fact_lineage"].append(
            {
                **template,
                "table_name": table,
                "lineage_id": "lin_" + table + "_invented",
                "source_id": source if table == "district" else template["source_id"],
            }
        )
    return keys


def test_t1_list_count_and_map_name_the_same_members(service):
    client, _ledger, store, _calls = service
    store.tables["pub_place"] = [cafe(store, "INVENTED-first")]
    store.tables["pub_place_fsq"] = [
        listed(
            store, "INVENTED-cafe-border", name="INVENTED Cafe 7", lat=Decimal("1.05")
        ),
        *[
            listed(
                store,
                "INVENTED-same-" + suffix,
                name="INVENTED Same",
                lon=Decimal("1.05"),
                lat=Decimal("1.05"),
            )
            for suffix in ("a", "b")
        ],
        listed(store, "INVENTED-outside", lon=Decimal("2"), lat=Decimal("2")),
        listed(
            store,
            "INVENTED-fsq-cafe",
            name="INVENTED FSQ Cafe",
            lon=Decimal("1.05"),
            lat=Decimal("1.05"),
            category_ids="INVENTED-cafe",
        ),
    ]
    area = shape_area(client)
    response = client.post(
        "/api/tools/listed_near", json={"area_id": area, "kind": "cafes"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "OK"
    entries = body["payload"]["entries"]
    members = [row for row in entries if row["entry"] == "place"]
    assert [row["id"] for row in members] == [
        "INVENTED-cafe-border",
        "INVENTED-same-a",
        "INVENTED-same-b",
    ]
    count = next(row for row in entries if row["entry"] == "count")
    facts = {fact["fact_id"]: fact for fact in body["facts"]}
    assert facts[count["fact_id"]]["value"] == len(members)
    assert members[0]["name_segments"][0]["kind"] == "reference"
    assert "fact_id" not in members[0]
    assert members[0]["position"] == [1, 1.05]
    from eii_product.api.public_layers import read_layer

    features = read_layer(store, "public_places")["payload"]["layers"][0]["features"]
    expected = {"public_places:" + row["id"] for row in members}
    directory = {
        "public_places:" + row["fsq_place_id"]
        for row in store.tables["pub_place_fsq"]
        if row["category_ids"] == CAFE
    }
    mapped = {
        f["feature_id"]
        for f in features
        if f["feature_id"] in directory
        and 1 <= f["position"][0] <= 1.1
        and 1 <= f["position"][1] <= 1.1
    }
    assert mapped == expected
    assert store.tables["pub_place_fsq"]


@pytest.mark.parametrize(
    "context,confidence,status",
    [
        (None, "0.9", None),
        ("absorbed", "0.9", "verified_open"),
        ("outside", "0.6999", "verified_open"),
        ("showcase", "0.9", None),
        ("showcase", "0.9", "closed_or_moved"),
        ("showcase", "0.9", "not_found"),
        ("showcase", "0.9", "duplicate"),
    ],
)
def test_t2_each_hidden_reason(service, context, confidence, status, monkeypatch):
    client, _ledger, store, _calls = service
    row = cafe(store, display_context=context, confidence=Decimal(confidence))
    store.tables["pub_place"] = [row]
    verification_source = store.tables["pub_place_verification"][0]["source_id"]
    store.tables["pub_place_verification"] = []
    if status:
        store.tables["pub_place_verification"] = [
            dict(
                place_id=row["place_id"],
                check_date=date(2026, 1, 1),
                reviewer_role="INVENTED-reviewer",
                verification_link="https://invented.invalid",
                status=status,
                source_id=verification_source,
            )
        ]
    from eii_product.api import public_layers as layers

    # Keep every first-directory exclusion on the map. Only the second
    # directory can withhold these cards, under its own rule.
    features = layers.read_layer(store, "public_places")["payload"]["layers"][0][
        "features"
    ]
    assert "public_places:INVENTED-cafe" not in {f["feature_id"] for f in features}
    identifier = "INVENTED-other"
    store.tables["pub_place_fsq"] = [listed(store, identifier, category_ids="")]
    if context is None:
        monkeypatch.setattr(
            layers, "LISTED_PLACES_LEFT_OUT", {layers.listed_place_key(identifier)}
        )
    area = shape_area(client)
    response = client.post(
        "/api/tools/listed_near", json={"area_id": area, "kind": "cafes"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    if context is None:
        # An unproven context leaves the count unknown, and
        # the answer is the one of a release without the table.
        assert body["status"] == "NO_DATA" and body["facts"] == []
        assert body["payload"]["entries"] == [
            {"entry": "count", "status": "NO_DATA", "reason_key": "missing_input"}
        ]
        assert body["payload"]["edition"] is None
        assert body["payload"]["sources"] == []
        return
    assert body["status"] == "OK"
    assert [r["entry"] for r in body["payload"]["entries"]] == ["count"]
    assert value(body, body["payload"]["entries"][0]) == 0


def test_t3_generated_outlines_and_independent_membership(service):
    from shapely.geometry import Point, Polygon

    client, _ledger, store, _calls = service
    rng = random.Random(261)
    rows = [
        listed(
            store,
            f"INVENTED-p-{i}",
            lon=Decimal(rng.randrange(0, 300)) / 100,
            lat=Decimal(rng.randrange(0, 300)) / 100,
        )
        for i in range(200)
    ]
    store.tables["pub_place_fsq"] = rows
    outlines = [(0.5, 0.5, 2.5, 2.5), (0.8, 0.8, 1.2, 1.2)]
    for _ in range(10):
        west, south = (rng.randrange(1, 8) / 4 for _ in range(2))
        outlines.append(
            (
                west,
                south,
                west + rng.randrange(1, 4) / 4,
                south + rng.randrange(1, 4) / 4,
            )
        )
    for west, south, east, north in outlines:
        ring = [
            [west, south],
            [east, south],
            [east, north],
            [west, north],
            [west, south],
        ]
        shape = client.post(
            "/api/areas/shapes",
            json={"geometry": {"type": "Polygon", "coordinates": [ring]}},
        ).json()["shape_id"]
        area = client.post("/api/tools/make_area", json={"shape_id": shape}).json()[
            "payload"
        ]["area_id"]
        response = client.post(
            "/api/tools/listed_near", json={"area_id": area, "kind": "cafes"}
        )
        assert response.status_code == 200, response.text
        body = response.json()
        ids = [r["id"] for r in body["payload"]["entries"] if r["entry"] == "place"]
        expected = sorted(
            r["fsq_place_id"]
            for r in rows
            if Polygon(ring).covers(Point(float(r["lon"]), float(r["lat"])))
        )
        assert ids == expected
        assert len(ids) == len(set(ids)) == value(body, body["payload"]["entries"][0])


@pytest.mark.parametrize("mode", ["empty", "missing", "broken"])
def test_t4_empty_missing_and_broken_are_distinct(service, mode):
    client, _ledger, store, _calls = service
    area = shape_area(client)
    if mode == "empty":
        store.tables["pub_place_fsq"] = []
    elif mode == "missing":
        store.tables["release_manifest"] = [
            r
            for r in store.tables["release_manifest"]
            if r["table_name"] != "pub_place_fsq"
        ]
    else:
        store.tables["fact_lineage"] = [
            r
            for r in store.tables["fact_lineage"]
            if r["table_name"] != "pub_place_fsq"
        ]
    response = client.post(
        "/api/tools/listed_near", json={"area_id": area, "kind": "cafes"}
    )
    assert response.status_code == (500 if mode == "broken" else 200), response.text
    body = response.json()
    if mode == "empty":
        assert body["status"] == "OK"
        assert value(body, body["payload"]["entries"][0]) == 0
    elif mode == "missing":
        assert body["status"] == "NO_DATA" and body["facts"] == []
        assert body["payload"]["entries"][0] == {
            "entry": "count",
            "status": "NO_DATA",
            "reason_key": "missing_input",
        }
    else:
        assert body["error"]["code"] == "INTERNAL"


def test_t5_district_hole_border_parts_and_own_census(service):
    client, _ledger, store, _calls = service
    keys = district_tables(store)
    store.tables["pub_place_fsq"] = [
        listed(store, "INVENTED-hole", lon=Decimal("0.3"), lat=Decimal("0.3")),
        listed(store, "INVENTED-border", lon=Decimal(1)),
        listed(store, "INVENTED-part", lon=Decimal("3.5")),
    ]
    response = client.post(
        "/api/tools/district_compare", json={"districts": keys, "kind": "cafes"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    entries = body["payload"]["entries"]
    assert [[r["id"] for r in e["members"]] for e in entries] == [
        ["INVENTED-border"],
        ["INVENTED-part"],
        [],
        [],
    ]
    assert [value(body, e["listed"]) for e in entries] == [1, 1, 0, 0]
    assert [value(body, entries[i]["residents"]) for i in (0, 1, 3)] == [100, 300, 0]
    assert [entries[i]["residents"]["period"] for i in (0, 1)] == ["2020", "2015"]
    assert entries[2]["residents"] == {
        "status": "NO_DATA",
        "reason_key": "missing_input",
    }
    assert all("fact_id" not in member for e in entries for member in e["members"])


def test_t6_input_order_and_exact_bars(service):
    client, _ledger, store, _calls = service
    keys = district_tables(store)
    seen = []
    for order in (keys, list(reversed(keys))):
        response = client.post("/api/tools/district_compare", json={"districts": order})
        assert response.status_code == 200, response.text
        body = response.json()
        entries = body["payload"]["entries"]
        assert [e["district_key"] for e in entries] == order
        assert all("listed" not in e and "members" not in e for e in entries)
        seen.append({e["district_key"]: e["residents"] for e in entries})
    assert seen[0] == seen[1]
    assert [seen[0][keys[i]]["bar"] for i in (0, 1, 3)] == [333, 1000, 0]


def test_t7_ten_distances_independent_spherical_cosine(service):
    client, _ledger, store, _calls = service
    origin = (1.0, 1.0)
    points = [(1 + i / 10000, 1 + (9 - i) / 10000) for i in range(10)]
    store.tables["pub_place_fsq"] = [
        listed(
            store,
            f"INVENTED-distance-{i}",
            lat=Decimal(str(lat)),
            lon=Decimal(str(lon)),
        )
        for i, (lat, lon) in enumerate(points)
    ]
    area = client.post(
        "/api/tools/make_area",
        json={"latitude": 1, "longitude": 1, "mode": "distance", "cutoff": 500},
    ).json()["payload"]["area_id"]
    response = client.post(
        "/api/tools/listed_near", json={"area_id": area, "kind": "cafes"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    actual = {
        e["id"]: value(body, e)
        for e in body["payload"]["entries"]
        if e["entry"] == "place"
    }
    lat0, lon0 = map(math.radians, origin)
    expected = {}
    for i, (lat, lon) in enumerate(points):
        lat, lon = map(math.radians, (lat, lon))
        cosine = math.sin(lat0) * math.sin(lat) + math.cos(lat0) * math.cos(
            lat
        ) * math.cos(lon - lon0)
        expected[f"INVENTED-distance-{i}"] = round(6371008.8 * math.acos(cosine))
    assert actual == expected


def test_t7_unrounded_order_and_exact_distance_ties(service):
    client, _ledger, store, _calls = service
    store.tables["pub_place_fsq"] = [
        listed(store, "INVENTED-a-farther", lat=Decimal("1.000002")),
        listed(store, "INVENTED-z-closer", lat=Decimal("1.000001")),
        listed(store, "INVENTED-y-closer", lat=Decimal("1.000001")),
    ]
    area = client.post(
        "/api/tools/make_area",
        json={"latitude": 1, "longitude": 1, "mode": "distance", "cutoff": 500},
    ).json()["payload"]["area_id"]
    response = client.post(
        "/api/tools/listed_near", json={"area_id": area, "kind": "cafes"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    members = [
        entry for entry in body["payload"]["entries"] if entry["entry"] == "place"
    ]
    assert [entry["id"] for entry in members] == [
        "INVENTED-y-closer",
        "INVENTED-z-closer",
        "INVENTED-a-farther",
    ]
    assert [value(body, entry) for entry in members] == [0, 0, 0]
    assert all(
        next(fact for fact in body["facts"] if fact["fact_id"] == entry["fact_id"])[
            "evidence_status"
        ]
        == "inferred"
        for entry in members
    )


@pytest.mark.parametrize(
    "tool,args",
    [
        ("listed_near", {"kind": "INVENTED-unknown"}),
        ("listed_near", {"kind": "cafes", "extra": "INVENTED-private"}),
        (
            "listed_near",
            {
                "kind": "cafes",
                "area_id": "ma1/" + "cd" * 8 + "/distance/500/none/1.000000/1.000000",
            },
        ),
        ("district_compare", {"districts": ["INVENTED-unknown"]}),
        ("district_compare", {"districts": ["INVENTED-A", "INVENTED-A"]}),
        ("district_compare", {"districts": []}),
        (
            "district_compare",
            {
                "districts": [
                    "INVENTED-A",
                    "INVENTED-B",
                    "INVENTED-C",
                    "INVENTED-D",
                    "INVENTED-E",
                ]
            },
        ),
        ("district_compare", {"districts": ["INVENTED-A"], "kind": "INVENTED-unknown"}),
        (
            "district_compare",
            {"districts": ["INVENTED-A"], "extra": "INVENTED-private"},
        ),
    ],
)
def test_t9_closed_refusals_repeat_no_input(service, tool, args, capsys):
    client, ledger, store, _calls = service
    district_tables(store)
    store.tables["district"].append(
        {**store.tables["district"][0], "district_key": "INVENTED-E"}
    )
    if tool == "listed_near":
        args = {"area_id": shape_area(client), **args}
    response = client.post("/api/tools/" + tool, json=args)
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "INVALID_ARGUMENT"
    output = (
        response.text
        + capsys.readouterr().out
        + capsys.readouterr().err
        + json.dumps(ledger.rows())
    )
    assert "INVENTED" not in output
    assert args.get("area_id", "NEVER-RETURNED") not in output


def test_t8_every_fact_is_admitted_with_its_border_chain(service):
    from eii_product.tools.public_context_tools import CARD_MODELS, run_card

    client, _ledger, store, _calls = service
    keys = district_tables(store)
    assert "district_compare" in CARD_MODELS
    result = run_card(
        store, "district_compare", {"districts": keys, "kind": "cafes"}, None
    )
    mount = mounted_memory(store)
    mount.prepare_card(result)()
    assert set(mount.emitted) == {f.fact_id for f in result.facts}
    for entry in result.payload["entries"]:
        projected = mount.project(
            next(f for f in result.facts if f.fact_id == entry["listed"]["fact_id"]),
            mount.emitted[entry["listed"]["fact_id"]][1],
        )
        assert "INVENTED-border-source" in projected["lineage"]["sourceIds"]
    store.tables["source_registry"] = [
        r
        for r in store.tables["source_registry"]
        if r["source_id"] != "INVENTED-border-source"
    ]
    response = client.post(
        "/api/tools/district_compare", json={"districts": keys, "kind": "cafes"}
    )
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL"


def test_t10_closed_tools_and_reads(service):
    from eii_product.store.registry import PACKAGED
    from eii_product.tools.registry import public_card_descriptors, tool_keys

    _client, _ledger, _store, _calls = service
    assert {"listed_near", "district_compare"} <= set(tool_keys())
    descriptors = {d.key: d for d in public_card_descriptors(None)}
    for key in ("listed_near", "district_compare"):
        assert key in descriptors
        for query in descriptors[key].queries:
            assert PACKAGED.get(query) is not None
    assert "place_reads_places" in descriptors["listed_near"].queries
    assert all(
        "scan_places_verification" not in descriptors[k].queries
        for k in ("listed_near", "district_compare")
    )
    assert "place_reads_census" in descriptors["district_compare"].queries


def test_t10_twenty_thousand_rows_are_read_once(service, monkeypatch):
    """The work grows with the districts and not with the rows: no clock."""
    from eii_core.calc import place_reads
    from eii_product.tools.public_context_tools import CARD_MODELS, run_card

    client, _ledger, store, _calls = service
    keys = district_tables(store)
    assert "listed_near" in CARD_MODELS
    # Nine declared kinds, not nine copies of a single member. Every row is invented.
    categories = [
        CAFE,
        "4d4b7105d754a06374d81259",
        "4d954b0ea243a5684a65b473",
        "4bf58dd8d48988d1fa931735",
        "4bf58dd8d48988d103951735",
        "4bf58dd8d48988d1fd941735",
        "4bf58dd8d48988d10a951735",
        "4bf58dd8d48988d10f951735",
        "4bf58dd8d48988d176941735",
    ]
    store.tables["pub_place_fsq"] = [
        listed(
            store,
            f"INVENTED-load-{i:05d}",
            category_ids=categories[i % len(categories)],
            lon=Decimal(i % 800) / 100,
            lat=Decimal((i * 37) % 200) / 100,
        )
        for i in range(20000)
    ]
    made = client.post(
        "/api/tools/make_area",
        json={"latitude": 1, "longitude": 1, "mode": "distance", "cutoff": 500},
    )
    area = made.json()["payload"]["area_id"]
    context = client.app.state.area_contexts.for_session(None)
    cases = [("listed_near", {"area_id": area, "kind": "cafes"})] + [
        ("district_compare", {"districts": keys[:n], "kind": "cafes"})
        for n in (1, 2, 4)
    ]
    fetched, prepared, outlines = [], [], []
    fetch, polygon = store.fetch, place_reads.PreparedPolygon

    def counted_fetch(query, *rest, **named):
        fetched.append(getattr(query, "name", query))
        return fetch(query, *rest, **named)

    def counted_polygon(rings):
        prepared.append(rings)
        return polygon(rings)

    monkeypatch.setattr(store, "fetch", counted_fetch)
    monkeypatch.setattr(place_reads, "PreparedPolygon", counted_polygon)
    for tool, args in cases:
        fetched.clear()
        prepared.clear()
        assert run_card(store, tool, args, context).status == "OK"
        assert fetched.count("place_reads_places") == 1
        assert fetched.count("place_reads_editions") == 1
        assert "scan_places_verification" not in fetched
        compares = tool == "district_compare"
        assert fetched.count("place_reads_census") == compares
        outlines.append(len(prepared))
    # Nothing for a list; for one, two or four districts the same few outlines.
    assert outlines[0] == 0
    assert len(set(outlines[1:])) == 1
    assert 0 < outlines[1] <= 3 * len(store.tables["district"])


def test_t2_the_packaged_bridge_matches_the_reviewed_rows():
    """Compare the complete projection, including order and duplicate keys."""
    import csv
    import hashlib
    from pathlib import Path

    from eii_product.tools import place_reads

    reviewed = Path("custodian/publicdata/review/places_fsq_categories.csv")
    bridge = Path(place_reads.__file__).with_name("place_categories.json")
    assert bridge.is_file(), "missing reviewed categories in product"
    rows = list(csv.DictReader(reviewed.read_text(encoding="utf-8").splitlines()))
    words = {word for group in place_reads.KINDS.values() for word in group}
    assert {row["mapping_version"] for row in rows} == {"fsq-map-1"}
    expected = [
        [row["source_category_id"], row["place_category_key"]]
        for row in rows
        if row["review_status"] == "approved" and row["place_category_key"] in words
    ]
    assert len(dict(expected)) == len(expected) == 177
    assert json.loads(bridge.read_bytes()) == {
        "sha256": hashlib.sha256(reviewed.read_bytes()).hexdigest(),
        "version": "fsq-map-1",
        "categories": expected,
    }


SPOT = (25.25, 51.25)
DISTRICTS = ["INVENTED-district-a", "INVENTED-district-b"]
SECOND_ID = "cafebeefdeadbeefabcdfeda"


def page_tables(*, absent=False, context="outside"):
    """Both sources in the same invented reach with distinct keys and chains."""
    from product.tests.point_context_http_support import tables_with
    from public_release_fixture import ZONE_SOURCE
    from shapely.geometry import box

    point = dict(lon=Decimal("51.25"), lat=Decimal("25.25"), name_ar=None)
    square = box(51, 25, 51.5, 25.5).wkb

    def second(rows):
        row = dict(rows[0], **point, source_id=ZONE_SOURCE, source_release=EDITION)
        row["date_closed"] = None
        return [
            dict(
                row, fsq_place_id=SECOND_ID, category_ids=COFFEE, name="INVENTED Cafe 7"
            ),
            dict(
                row,
                fsq_place_id="INVENTED-plain",
                category_ids=CAFE,
                name="INVENTED Plain",
            ),
            dict(
                row,
                fsq_place_id="INVENTED-empty",
                category_ids="",
                name="INVENTED Empty",
            ),
        ]

    def lines(rows):
        return [
            dict(r, source_id=ZONE_SOURCE) if r["table_name"] == "pub_place_fsq" else r
            for r in rows
            if not (absent and r["table_name"] == "pub_place_fsq")
        ]

    def first(rows):
        return [
            dict(
                rows[0],
                **point,
                category="cafe",
                display_context=context,
                source_release=EDITION,
                name="INVENTED First 7",
                place_id="INVENTED-first",
            )
        ]

    return tables_with(
        {
            "municipality": lambda rows: [dict(rows[0], geometry=square)],
            "district": lambda rows: [dict(rows[0], geometry=square), rows[1]],
            "pub_place_fsq": None if absent else second,
            "pub_place": first,
            "fact_lineage": lines,
        }
    )


def served_pair(client):
    from product.tests.point_context_http_support import answered, area

    spot = area(client, SPOT)
    bodies = {}
    for tool, args in (
        ("listed_near", {"area_id": spot}),
        ("district_compare", {"districts": DISTRICTS}),
    ):
        body = answered(
            client.post("/api/tools/" + tool, json={**args, "kind": "cafes"})
        )
        chains = {}
        for fact in body["facts"]:
            key = fact["fact_id"]
            chains[key] = answered(client.get("/api/facts/" + key + "/lineage"))
        bodies[tool] = {"body": body, "chains": chains}
    return {"area": spot, "release": answered(client.get("/api/release")), **bodies}


@pytest.fixture(scope="module")
def reviewed_release(tmp_path_factory):
    from product.tests.point_context_http_support import Client, released

    with released(tmp_path_factory.mktemp("directory"), page_tables()) as (app, *_):
        client = Client(app)
        yield client, served_pair(client)


@pytest.mark.parametrize(
    "point, expected", [(BUILDING_SPOT, ["INVENTED-open"]), (NEIGHBOUR, [])]
)
def test_fsq_listed_near_excludes_closed_places(fsq_building, point, expected):
    from product.tests.point_context_http_support import Client, answered, area

    client = Client(fsq_building[0])
    args = {"area_id": area(client, point), "kind": "cafes"}
    body = answered(client.post("/api/tools/listed_near", json=args))
    assert body["status"] == "OK" and body["payload"]["edition"] == EDITION
    count, *members = body["payload"]["entries"]
    assert value(body, count) == len(expected)
    assert [row["id"] for row in members] == expected


def test_fsq_districts_exclude_closed_places(fsq_building):
    from product.tests.point_context_http_support import Client, answered

    client = Client(fsq_building[0])
    args = {"districts": DISTRICTS, "kind": "cafes"}
    body = answered(client.post("/api/tools/district_compare", json=args))
    entries = body["payload"]["entries"]
    assert [value(body, e["listed"]) for e in entries] == [1, 0]
    assert [[row["id"] for row in e["members"]] for e in entries] == [
        ["INVENTED-open"],
        [],
    ]


def test_t1_only_mapped_second_directory_members_over_http(reviewed_release):
    client, pair = reviewed_release
    near = pair["listed_near"]["body"]
    count, *members = near["payload"]["entries"]
    assert value(near, count) == len(members) == 2
    assert near["payload"]["edition"] == EDITION
    expected = {"INVENTED-plain", SECOND_ID}
    assert {m["id"] for m in members} == expected
    district = pair["district_compare"]["body"]
    entries = district["payload"]["entries"]
    assert [value(district, e["listed"]) for e in entries] == [2, 0]
    features = client.get("/api/layers/public_places").json()["payload"]["layers"][0][
        "features"
    ]
    mapped = {
        f["feature_id"].removeprefix("public_places:"): f["position"] for f in features
    }
    for found in (members, entries[0]["members"]):
        assert {m["id"]: m["position"] for m in found} == {
            key: mapped[key] for key in expected
        }


def test_t7_each_chain_names_the_reviewed_source(reviewed_release):
    from public_release_fixture import SOURCE_ID, ZONE_SOURCE

    _, pair = reviewed_release
    for tool in ("listed_near", "district_compare"):
        held = pair[tool]
        credits = {s["sourceId"]: s for s in held["body"]["payload"]["sources"]}
        metrics = set()
        for chain in held["chains"].values():
            line = chain["lineage"]
            metric = chain["binding"]["metricKey"]
            metrics.add(metric)
            assert line["tableName"] == "pub_place_fsq"
            ids = [ZONE_SOURCE]
            if metric == "place_listing":
                assert line["lineageId"] == "lin_pub_place_fsq"
                assert (line["method"], line["methodVersion"]) == (
                    "invented.module.hold",
                    "v1",
                )
            else:
                if tool == "district_compare":
                    ids.append(SOURCE_ID)
                assert line["method"] == "eii_product.tools.place_reads." + tool
                assert line["methodVersion"] == "place-reads-v2"
            assert line["sourceIds"] == ids == [s["sourceId"] for s in chain["sources"]]
            for source in chain["sources"]:
                credit = credits[source["sourceId"]]
                for key in ("datasetOrPage", "licenceOrTerms", "retrievalDate"):
                    assert credit[key] == source[key]
        assert metrics == {"listed_place_count", "place_listing"} | (
            {"place_distance_metres"} if tool == "listed_near" else set()
        )


def test_t3_order_membership_and_whole_identifiers(service):
    client, _, store, _ = service
    keys = district_tables(store)
    store.tables["pub_place_fsq"] = [
        listed(store, "INVENTED-double", category_ids=f"{COFFEE};{CAFE}"),
        listed(store, "INVENTED-both", category_ids=f"{WITHHELD};{FOOD};{CAFE}"),
        listed(store, "INVENTED-unknown", category_ids=CAFE + "a"),
        listed(store, "INVENTED-withheld", category_ids=WITHHELD),
        listed(store, "INVENTED-empty", category_ids=""),
    ]
    area = shape_area(client)
    for kind, expected in (
        ("cafes", [("INVENTED-both", "cafe"), ("INVENTED-double", "coffee_shop")]),
        ("restaurants", [("INVENTED-both", "fast_food_restaurant")]),
    ):
        near = client.post(
            "/api/tools/listed_near", json={"area_id": area, "kind": kind}
        ).json()
        count, *members = near["payload"]["entries"]
        assert value(near, count) == len(expected)
        district = client.post(
            "/api/tools/district_compare", json={"districts": keys[:1], "kind": kind}
        ).json()
        entry = district["payload"]["entries"][0]
        assert value(district, entry["listed"]) == len(expected)
        for group in (members, entry["members"]):
            assert [(m["id"], m["category"]) for m in group] == expected


def test_t4_uncategorised_row_in_reach_precedes_every_kind(service, monkeypatch):
    from eii_product.api import public_layers
    from eii_product.tools.place_reads import KINDS

    client, _, store, _ = service
    keys = district_tables(store)
    key = "INVENTED-unproven"
    monkeypatch.setattr(
        public_layers, "LISTED_PLACES_LEFT_OUT", {public_layers.listed_place_key(key)}
    )
    area = shape_area(client)
    for inside in (True, False):
        store.tables["pub_place_fsq"] = [
            listed(store),
            listed(
                store, key, category_ids="", lon=Decimal("1.05" if inside else "7.5")
            ),
        ]
        for kind in KINDS:
            body = client.post(
                "/api/tools/listed_near", json={"area_id": area, "kind": kind}
            ).json()
            entries = body["payload"]["entries"]
            if inside:
                assert entries == [
                    {
                        "entry": "count",
                        "status": "NO_DATA",
                        "reason_key": "missing_input",
                    }
                ]
                assert body["facts"] == body["payload"]["sources"] == []
                assert body["payload"]["edition"] is None
            else:
                assert value(body, entries[0]) == int(kind == "cafes")
            body = client.post(
                "/api/tools/district_compare",
                json={"districts": keys[:3], "kind": kind},
            ).json()
            entries = body["payload"]["entries"]
            if inside:
                assert [e["listed"] for e in entries] == [
                    {"status": "NO_DATA", "reason_key": "missing_input"}
                ] * 3
                assert [e["members"] for e in entries] == [[], [], []]
            else:
                assert [value(body, e["listed"]) for e in entries] == [
                    int(kind == "cafes"),
                    0,
                    0,
                ]


def test_t5_rejected_text_leaves_a_known_count(service):
    from eii_product.api.public_layers import read_layer

    client, _, store, _ = service
    keys = district_tables(store)
    store.tables["pub_place_fsq"] = [
        listed(store),
        listed(store, "INVENTED-hidden", name="INVENTED 1\u0661"),
    ]
    features = read_layer(store, "public_places")["payload"]["layers"][0]["features"]
    assert "public_places:INVENTED-hidden" not in {f["feature_id"] for f in features}
    body = client.post(
        "/api/tools/listed_near", json={"area_id": shape_area(client), "kind": "cafes"}
    ).json()
    assert body["status"] == "OK"
    count, *members = body["payload"]["entries"]
    assert value(body, count) == 1
    assert [m["id"] for m in members] == ["INVENTED-cafe"]
    body = client.post(
        "/api/tools/district_compare", json={"districts": keys[:1], "kind": "cafes"}
    ).json()
    entry = body["payload"]["entries"][0]
    assert entry["listed"]["status"] == "OK"
    assert value(body, entry["listed"]) == 1


@pytest.mark.parametrize("missing", [False, True])
def test_t7_a_changed_or_missing_line_refuses_over_http(
    reviewed_release, monkeypatch, missing
):
    from product.tests.point_context_http_support import altered

    client, pair = reviewed_release

    def changed(rows):
        return [
            dict(r, transform="invented.other@v1")
            if r["table_name"] == "pub_place_fsq"
            else r
            for r in rows
            if not (missing and r["table_name"] == "pub_place_fsq")
        ]

    altered(
        monkeypatch,
        client.app.state.release_mount.store,
        "sector_facts_lineage",
        changed,
    )
    for tool in ("listed_near", "district_compare"):
        for key in pair[tool]["chains"]:
            response = client.get("/api/facts/" + key + "/lineage")
            assert response.status_code == 500
            assert response.json()["error"]["message_key"] == "chain_refused"


@pytest.mark.parametrize("context", ["outside", None])
def test_t1_first_directory_has_no_effect_on_either_card(service, context):
    client, _, store, _ = service
    keys = district_tables(store)
    store.tables["pub_place_fsq"] = [listed(store, "INVENTED-second")]
    store.tables["pub_place"] = [cafe(store, "INVENTED-first", display_context=context)]
    area = shape_area(client)
    for tool, args in (
        ("listed_near", {"area_id": area}),
        ("district_compare", {"districts": keys[:1]}),
    ):
        response = client.post("/api/tools/" + tool, json={"kind": "cafes", **args})
        assert response.status_code == 200
        entries = response.json()["payload"]["entries"]
        members = entries[1:] if tool == "listed_near" else entries[0]["members"]
        assert [m["id"] for m in members] == ["INVENTED-second"]
