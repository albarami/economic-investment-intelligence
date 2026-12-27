"""Invented closed place-card cases; no source cache, service or browser."""

import json
import math
import random
from datetime import date
from decimal import Decimal

import pytest
from product.tests.test_tools_http import service as service
from product.tests.test_tools_http import shape_area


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
    seed = store.tables["pub_place"][0]
    store.tables["pub_place"] = [
        {
            **seed,
            "place_id": "INVENTED-cafe-border",
            "name": "INVENTED Cafe 7",
            "category": "cafe",
            "display_context": "outside",
            "confidence": Decimal("0.7000"),
            "lon": Decimal("1"),
            "lat": Decimal("1.05"),
        }
    ]
    store.tables["pub_place"].extend(
        [
            cafe(
                store,
                "INVENTED-same-a",
                name="INVENTED Same",
                lon=Decimal("1.05"),
                lat=Decimal("1.05"),
            ),
            cafe(
                store,
                "INVENTED-same-b",
                name="INVENTED Same",
                lon=Decimal("1.05"),
                lat=Decimal("1.05"),
            ),
            cafe(store, "INVENTED-outside", lon=Decimal("2"), lat=Decimal("2")),
        ]
    )
    store.tables["pub_place_fsq"] = [
        {
            **store.tables["pub_place_fsq"][0],
            "fsq_place_id": "INVENTED-fsq-cafe",
            "name": "INVENTED FSQ Cafe",
            "lon": Decimal("1.05"),
            "lat": Decimal("1.05"),
            "category_ids": "INVENTED-cafe",
            "category_labels": "Cafe",
        }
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
        "public_places:" + row["place_id"]
        for row in store.tables["pub_place"]
        if row["category"] in body["payload"]["categories"]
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
def test_t2_each_hidden_reason(service, context, confidence, status):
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
    area = shape_area(client)
    response = client.post(
        "/api/tools/listed_near", json={"area_id": area, "kind": "cafes"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    if context is None:
        # A null context is unreviewed, not judged: the count is unknown, and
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
        cafe(
            store,
            f"INVENTED-p-{i}",
            lon=Decimal(rng.randrange(0, 300)) / 100,
            lat=Decimal(rng.randrange(0, 300)) / 100,
        )
        for i in range(200)
    ]
    store.tables["pub_place"] = rows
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
            r["place_id"]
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
        store.tables["pub_place"] = []
    elif mode == "missing":
        store.tables["release_manifest"] = [
            r
            for r in store.tables["release_manifest"]
            if r["table_name"] != "pub_place"
        ]
    else:
        store.tables["fact_lineage"] = [
            r for r in store.tables["fact_lineage"] if r["table_name"] != "pub_place"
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
    store.tables["pub_place"] = [
        cafe(store, "INVENTED-hole", lon=Decimal("0.3"), lat=Decimal("0.3")),
        cafe(store, "INVENTED-border", lon=Decimal(1)),
        cafe(store, "INVENTED-part", lon=Decimal("3.5")),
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
    store.tables["pub_place"] = [
        cafe(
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
    store.tables["pub_place"] = [
        cafe(store, "INVENTED-a-farther", lat=Decimal("1.000002")),
        cafe(store, "INVENTED-z-closer", lat=Decimal("1.000001")),
        cafe(store, "INVENTED-y-closer", lat=Decimal("1.000001")),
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
        "cafe",
        "restaurant",
        "convenience_store",
        "hotel",
        "fashion_and_apparel_store",
        "shopping_mall",
        "bank_or_credit_union",
        "pharmacy_and_drug_store",
        "gym",
    ]
    store.tables["pub_place"] = [
        cafe(
            store,
            f"INVENTED-load-{i:05d}",
            category=categories[i % len(categories)],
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
        compares = tool == "district_compare"
        assert fetched.count("place_reads_census") == compares
        outlines.append(len(prepared))
    # Nothing for a list; for one, two or four districts the same few outlines.
    assert outlines[0] == 0
    assert len(set(outlines[1:])) == 1
    assert 0 < outlines[1] <= 3 * len(store.tables["district"])
