"""The closed point read: one area id in, the zones that hold its point out.

Every zone, source and area here is invented. The second engine of the parity
case is a stand-in, so nothing here is two-store evidence.
"""

import asyncio
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from product.tests.public_http_support import Client
from product.tests.test_mounted_release_http import load_cards
from product.tests.test_public_routes_parity import SecondEngineStandIn
from product.tests.test_shapes_http import refused
from product.tests.test_tools_http import KEYS, CardStore, shape_area
from public_release_fixture import POINT_ZONES, SOURCE_ID, ZONE_SOURCE, build_fixture
from shapely.geometry import GeometryCollection, MultiPolygon, Point, Polygon, box

import h3
from eii_product.api.app import create_app
from eii_product.api.area_context import RoutingSource
from eii_product.api.startup import developer_policy
from eii_product.ledger.local import LocalLedger
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.parity import run_parity
from eii_product.store.protocol import QueryResult, StoreRefusal
from eii_product.store.registry import PACKAGED, Inventory
from eii_product.tools import registry

PATH = "/api/tools/point_context"
TILES = Path("product/tests/fixtures/tiles")
# Latitude and longitude as the fixture's zones lie. RING is one point of zone
# ``a`` whose digits stand in no geometry, so a leak of it can be told.
RING = (0.515625, 0.140625)
HOLE = (0.5, 0.3125)
ISLAND = (0.5, 0.5)
EDGE = (0.5, 1.0)
CORNER = (1.0, 1.0)
OVERLAP = (1.75, 1.75)
OWN_CORNER = (2.5, 0.5)
UNCOVERED = (0.5, 2.75)
CELL = str(h3.str_to_int(h3.latlng_to_cell(1, 1, 9)))


def route(mode, minutes, lat, lon):
    """An invented box in place of a routed outline."""
    d = Decimal(minutes) / 1000
    return (
        (lat - d, lon - d),
        (lat - d, lon + d),
        (lat + d, lon + d),
        (lat + d, lon - d),
        (lat - d, lon - d),
    )


@pytest.fixture(scope="module")
def mounted(tmp_path_factory):
    folder = tmp_path_factory.mktemp("point-context")
    identity = build_fixture(folder, cards=True, point_zones=True)
    _folder, _identity, rows = load_cards(folder, identity)
    store = EmbeddedStore(folder / "release.duckdb", identity, PACKAGED)
    ledger = LocalLedger(folder.parent / "point-context-ledger.sqlite")
    app = create_app(
        TILES,
        store=store,
        ledger=ledger,
        routing=RoutingSource.from_call(route),
        fc_setting_reader=lambda: None,
        release_dir=folder,
        startup_policy=developer_policy(folder),
    )
    yield app, store, ledger, rows
    ledger.close()
    store.close()


@pytest.fixture
def client(mounted):
    return Client(mounted[0])


def area(client, point, mode="distance", cutoff=500):
    """The identifier of an accepted pin, from the present make_area path."""
    body = client.post(
        "/api/tools/make_area",
        json={
            "latitude": point[0],
            "longitude": point[1],
            "mode": mode,
            "cutoff": cutoff,
        },
    ).json()
    assert body["status"] == "OK"
    return body["payload"]["area_id"]


def ask(client, area_id):
    return client.post(PATH, json={"area_id": area_id})


def swap(area_id, index, piece):
    """The same identifier with one of its fields replaced."""
    pieces = area_id.split("/")
    pieces[index] = piece
    return "/".join(pieces)


def altered(monkeypatch, store, name, change):
    """One named read answers with changed rows; every other read is as stored."""
    fetch = store.fetch

    def read(query, params):
        result = fetch(query, params)
        if query.name != name:
            return result
        rows = [dict(zip(result.columns, row, strict=True)) for row in result.rows]
        return QueryResult(
            result.columns,
            tuple(tuple(row[c] for c in result.columns) for row in change(rows)),
        )

    monkeypatch.setattr(store, "fetch", read)


def outline_of(key):
    """The wire form of a fixture zone, written out from the fixture's own parts."""
    _source, parts = POINT_ZONES[key]
    if len(parts) > 1:
        return {"geometry": {"type": "MultiPolygon", "coordinates": parts}}
    return {"ring": parts[0][0]}


# --- P08: the closed input ---------------------------------------------------

BODY_LIMIT = 1024


def body_of(area_id):
    return json.dumps({"area_id": area_id})


REFUSED_BODIES = {
    "malformed": lambda a: body_of(a)[:-1],
    "empty": lambda a: "",
    "trailing text": lambda a: body_of(a) + "{}",
    "repeated field": lambda a: f'{{"area_id": "{a}", "area_id": "{a}"}}',
    "repeated behind an escape": lambda a: (
        f'{{"area_id": "{a}", "area\\u005fid": "{a}"}}'
    ),
    "missing field": lambda a: "{}",
    "one byte over the bound": lambda a: body_of(a).ljust(BODY_LIMIT + 1),
    "extra field": lambda a: json.dumps({"area_id": a, "cutoff": 500}),
    "extra point": lambda a: json.dumps({"area_id": a, "latitude": 1}),
    "another field": lambda a: json.dumps({"place_key": "INVENTED-pin"}),
    "number": lambda a: body_of(5),
    "null": lambda a: body_of(None),
    "true": lambda a: body_of(True),
    "list": lambda a: body_of([a]),
    "object": lambda a: body_of({"area_id": a}),
    "not an object": lambda a: json.dumps([a]),
    "list of the field name": lambda a: json.dumps(["area_id"]),
    "bare text": lambda a: json.dumps(a),
    "deep nesting": lambda a: "[" * BODY_LIMIT,
    "sixteen-bit text": lambda a: body_of(a).encode("utf-16-le"),
    "byte order mark": lambda a: b"\xef\xbb\xbf" + body_of(a).encode(),
}


def refused_body(name, area_id):
    made = REFUSED_BODIES[name](area_id)
    return made if isinstance(made, bytes) else made.encode()


REFUSED_IDS = {
    "empty": lambda a: "",
    "space before": lambda a: " " + a,
    "line end": lambda a: a + "\n",
    "foreign prefix": lambda a: swap(a, 1, "0123456789abcdef"),
    "other grammar": lambda a: swap(a, 0, "ma2"),
    "wrong mode": lambda a: swap(a, 2, "cycle"),
    "provider mode": lambda a: swap(a, 2, "traffic"),
    "wrong cutoff": lambda a: swap(a, 3, "750"),
    "zero cutoff": lambda a: swap(a, 3, "0"),
    "walk of twenty": lambda a: swap(swap(a, 2, "walk"), 3, "20"),
    "drive of twenty": lambda a: swap(swap(a, 2, "drive"), 3, "20"),
    "drive of thirty": lambda a: swap(swap(a, 2, "drive"), 3, "30"),
    "wrong cell": lambda a: swap(a, 4, CELL),
    "seven places": lambda a: swap(a, 5, "0.5156250"),
    "negative zero": lambda a: swap(a, 5, "-0.000000"),
    "arabic digits": lambda a: swap(a, 3, "\u0665\u0660\u0660"),
    "unregistered polygon": lambda a: "/".join(
        [*a.split("/")[:2], "polygon", "0" * 64]
    ),
}


def untouched(ledger, call):
    """A refused input leaves no governed row."""
    before = ledger.row_count()
    response = call()
    refused(response)
    assert response.json()["error"]["message_key"] == "invalid_argument"
    assert ledger.row_count() == before


@pytest.mark.parametrize("name", REFUSED_BODIES)
def test_closed_pin_refuses_body(client, mounted, name):
    good = area(client, RING)
    untouched(mounted[2], lambda: client.post(PATH, content=refused_body(name, good)))


@pytest.mark.parametrize("name", REFUSED_IDS)
def test_closed_pin_refuses_identifier(client, mounted, name):
    good = area(client, RING)
    untouched(mounted[2], lambda: ask(client, REFUSED_IDS[name](good)))


def test_closed_pin(client, mounted, monkeypatch):
    """P08: one accepted form; a polygon, a query and another medium are refused."""
    _app, _store, ledger, _rows = mounted
    good = area(client, RING)
    accepted = ask(client, good)
    assert accepted.status_code == 200
    body = accepted.json()
    assert set(body) == KEYS and body["status"] == "OK"
    assert good.split("/")[4] == "none"
    assert body["facts"] == [] and body["blocks"] == [] and body["caveat_keys"] == []
    # A polygon of this very session is a valid area and no pin.
    drawn = shape_area(client)
    assert drawn.split("/")[2] == "polygon"
    untouched(ledger, lambda: ask(client, drawn))
    untouched(ledger, lambda: client.post(PATH + "?area=1", json={"area_id": good}))
    for medium in ("text/plain", "application/x-www-form-urlencoded", ""):
        untouched(
            ledger,
            lambda medium=medium: client.post(
                PATH, json={"area_id": good}, headers={"content-type": medium}
            ),
        )
    in_cell = area(client, CORNER)
    assert in_cell.split("/")[4] == CELL
    assert ask(client, in_cell).status_code == 200
    untouched(ledger, lambda: ask(client, swap(in_cell, 4, "none")))
    # The full bound is still accepted, and so is each preset.
    full = body_of(good).ljust(BODY_LIMIT).encode()
    assert client.post(PATH, content=full).status_code == 200
    for mode, cutoffs in (
        ("distance", (250, 500, 1000)),
        ("walk", (5, 10, 15)),
        ("drive", (5, 10, 15)),
    ):
        for cutoff in cutoffs:
            made = area(client, RING, mode, cutoff)
            assert made.split("/")[2:4] == [mode, str(cutoff)]
            assert ask(client, made).json()["payload"] == body["payload"]
    # Off the land the point is known and outside the scope: sea and abroad.
    for lat, lon in (("1.500000", "3.500000"), ("-33.000000", "151.000000")):
        outside = ask(client, swap(swap(good, 5, lat), 6, lon))
        assert outside.status_code == 200
        assert outside.json()["status"] == "OUT_OF_SCOPE"
        assert outside.json()["payload"] is None
        assert outside.json()["caveat_keys"] == ["outside_land"]
    monkeypatch.setattr("eii_product.api.area_context.PUBLIC_ONLY", "protected")
    other_mode = ask(client, good)
    refused(other_mode, 500, "INTERNAL")
    assert other_mode.json()["error"]["message_key"] == "not_public"


def test_closed_pin_bounds_come_before_any_read(client, mounted, monkeypatch):
    """The two bounds and the repeated field are refused with no store read."""
    good = area(client, RING)
    assert ask(client, good).status_code == 200
    store = mounted[1]
    calls = []
    fetch = store.fetch

    def counted(query, params):
        calls.append(query.name)
        return fetch(query, params)

    monkeypatch.setattr(store, "fetch", counted)
    long = swap(good, 4, "9" * 256)
    assert len(body_of(long)) < BODY_LIMIT
    untouched(mounted[2], lambda: ask(client, long))
    for name in ("repeated field", "one byte over the bound", "extra field"):
        untouched(
            mounted[2],
            lambda name=name: client.post(PATH, content=refused_body(name, good)),
        )
    assert calls == []


def test_closed_pin_stops_reading_at_the_bound(mounted, client):
    """A body above the bound is not read to its end."""
    app = mounted[0]
    good = body_of(area(client, RING)).ljust(BODY_LIMIT).encode()
    received = []
    sent = []

    async def receive():
        received.append(len(received))
        assert len(received) < 3, "read past the bound"
        return {
            "type": "http.request",
            "body": good if len(received) == 1 else b" ",
            "more_body": True,
        }

    async def send(message):
        sent.append(message)

    scope = dict(
        type="http",
        asgi={"version": "3.0", "spec_version": "2.3"},
        http_version="1.1",
        method="POST",
        scheme="http",
        path=PATH,
        raw_path=PATH.encode(),
        query_string=b"",
        root_path="",
        headers=[(b"content-type", b"application/json")],
        server=("testserver", 80),
        client=("127.0.0.1", 1234),
    )
    asyncio.run(app(scope, receive, send))
    assert sent[0]["status"] == 422
    assert len(received) == 2


@settings(deadline=None)
@given(st.binary(max_size=80) | st.text(max_size=40).map(lambda t: body_of(t).encode()))
def test_closed_pin_never_answers_an_arbitrary_body(mounted, content):
    """Any bytes that are not an accepted identifier get the one closed refusal."""
    untouched(mounted[2], lambda: Client(mounted[0]).post(PATH, content=content))


def test_other_tools_keep_their_body_rule(client):
    """The raw bounds belong to this tool alone; make_area reads as it did."""
    pin = '{"latitude": 1, "longitude": 1, "mode": "distance", "cutoff": 250'
    padded = client.post(
        "/api/tools/make_area", content=(pin + "}").ljust(BODY_LIMIT + 1).encode()
    )
    assert padded.status_code == 200 and padded.json()["status"] == "OK"
    repeated = client.post(
        "/api/tools/make_area", content=(pin + ', "cutoff": 500}').encode()
    )
    assert repeated.json()["payload"]["record"]["request"]["radius_m"] == 500


# --- P09: the holding zones --------------------------------------------------


@pytest.mark.parametrize(
    ("point", "keys", "shared"),
    [
        pytest.param(RING, "a", False, id="ring"),
        pytest.param(HOLE, "", False, id="hole"),
        pytest.param(ISLAND, "a", False, id="island in the hole"),
        pytest.param(EDGE, "ab", True, id="shared edge"),
        pytest.param(CORNER, "abc", True, id="shared corner"),
        pytest.param(OVERLAP, "cd", False, id="overlap"),
        pytest.param(OWN_CORNER, "e", False, id="corner of two own parts"),
        pytest.param(UNCOVERED, "", False, id="land in no zone"),
    ],
)
def test_zone_parts(client, mounted, monkeypatch, point, keys, shared):
    """P09: every holder once, in key order, whole, with its own dated source."""
    _app, store, _ledger, rows = mounted
    response = ask(client, area(client, point))
    assert response.status_code == 200
    body = response.json()
    zone = body["payload"]["zone"]
    assert body["status"] == "OK"
    assert [o["feature_id"] for o in zone["outlines"]] == [
        "zone:INVENTED-zone-" + key for key in keys
    ]
    assert zone["shared_edge"] is shared
    state = "ok" if keys else "no_zone"
    assert (zone["state"], zone["reason"]) == (state, None if keys else "no_zone")
    dates = {SOURCE_ID: "2026-01-02", ZONE_SOURCE: "2026-02-03"}
    for key, outline in zip(keys, zone["outlines"], strict=True):
        source_id = POINT_ZONES[key][0]
        assert outline == {
            "feature_id": "zone:INVENTED-zone-" + key,
            "name_segments": [{"kind": "plain", "text": "INVENTED-zone-" + key}],
            "name_ar": [{"kind": "plain", "text": "منطقة مخترعة " + key}],
            "source_id": source_id,
            "retrieval_date": dates[source_id],
            **outline_of(key),
        }
    # The credit of the holders, or of every zone looked at when none holds.
    credited = sorted({POINT_ZONES[key][0] for key in keys or POINT_ZONES})
    held = {row["source_id"]: row for row in rows["source_registry"]}
    assert body["payload"]["sources"] == [
        dict(
            sourceId=source_id,
            kind=held[source_id]["kind"],
            inputClass="public",
            publisher=held[source_id]["publisher"],
            datasetOrPage=held[source_id]["title"],
            licenceOrTerms=held[source_id]["licence"],
            licenceBasis=held[source_id]["licence_basis"],
            termsWords=held[source_id]["terms_words"],
            termsReadOn=held[source_id]["terms_read_on"],
            retrievalDate=dates[source_id],
            sha256=held[source_id]["sha256"],
        )
        for source_id in credited
    ]
    # The order is the key order of the read, not the order of the store.
    altered(monkeypatch, store, "layer_zone_geometry", lambda found: found[::-1])
    assert ask(client, area(client, point)).json()["payload"] == body["payload"]


CELLS = {h3.latlng_to_cell(at, at, 9) for at in (1, 1.5, 2, 2.9)}
SIXTEENTHS = st.integers(0, 48).map(lambda n: n / 16)


def holds(parts, lat, lon):
    """Held and strictly inside, by comparing numbers with the fixture's boxes."""

    def within(ring, strict):
        west, south = map(min, zip(*ring, strict=True))
        east, north = map(max, zip(*ring, strict=True))
        if strict:
            return west < lon < east and south < lat < north
        return west <= lon <= east and south <= lat <= north

    held = any(
        within(outer, False) and not any(within(hole, True) for hole in holes)
        for outer, *holes in parts
    )
    inside = any(
        within(outer, True) and not any(within(hole, False) for hole in holes)
        for outer, *holes in parts
    )
    return held, inside


@settings(deadline=None)
@given(SIXTEENTHS, SIXTEENTHS)
def test_zone_parts_agree_with_plain_box_arithmetic(mounted, lat, lon):
    """Any point of the land: no holder left out, none added, the flag exact."""
    app, store, _ledger, _rows = mounted
    at = h3.latlng_to_cell(lat, lon, 9)
    cell = str(h3.str_to_int(at)) if at in CELLS else "none"
    pin = f"ma1/{store.release_id[:16]}/distance/250/{cell}/{lat:.6f}/{lon:.6f}"
    response = ask(Client(app), pin)
    assert response.status_code == 200
    zone = response.json()["payload"]["zone"]
    read = {key: holds(parts, lat, lon) for key, (_, parts) in POINT_ZONES.items()}
    held = sorted(key for key, (is_held, _) in read.items() if is_held)
    assert [o["feature_id"] for o in zone["outlines"]] == [
        "zone:INVENTED-zone-" + key for key in held
    ]
    assert zone["shared_edge"] is (sum(not read[key][1] for key in held) > 1)
    assert zone["state"] == ("ok" if held else "no_zone")


def test_no_zone_and_no_rows_are_two_states(client, mounted, monkeypatch):
    """A table without rows is absent coverage; a table that misses the point is not."""
    uncovered = area(client, UNCOVERED)
    missed = ask(client, uncovered)
    assert missed.status_code == 200
    assert missed.json()["status"] == "OK"
    assert missed.json()["caveat_keys"] == []
    assert missed.json()["payload"]["zone"] == {
        "state": "no_zone",
        "reason": "no_zone",
        "shared_edge": False,
        "outlines": [],
    }
    altered(monkeypatch, mounted[1], "layer_zone_geometry", lambda rows: [])
    empty = ask(client, uncovered).json()
    assert empty["status"] == "NO_DATA"
    assert empty["payload"] == {
        "zone": {
            "state": "no_coverage",
            "reason": "rows_empty",
            "shared_edge": False,
            "outlines": [],
        },
        "sources": [],
    }
    assert empty["caveat_keys"] == ["missing_input"]


def in_memory(tmp_path, change):
    """The unmounted cards release with the zone chain, changed before it is served."""
    store = CardStore()
    line = store.tables["fact_lineage"][0]
    store.tables["fact_lineage"] = [
        *store.tables["fact_lineage"],
        {
            **line,
            "lineage_id": "lin_zone",
            "table_name": "zone",
            "source_id": SOURCE_ID,
        },
    ]
    change(store.tables)
    ledger = LocalLedger(tmp_path / "ledger.sqlite")
    app = create_app(TILES, store=store, ledger=ledger, fc_setting_reader=lambda: None)
    return Client(app), ledger


def without_zone(tables):
    del tables["zone"]
    tables["release_manifest"] = [
        row for row in tables["release_manifest"] if row["table_name"] != "zone"
    ]
    tables["fact_lineage"] = [
        row for row in tables["fact_lineage"] if row["table_name"] != "zone"
    ]


def test_release_without_the_table_has_no_coverage(tmp_path):
    """A sealed omission is named absence; the same release with the table answers."""
    served, ledger = in_memory(tmp_path, lambda tables: None)
    try:
        body = ask(served, area(served, RING)).json()
        assert body.get("status") == "OK"
        assert len(body["payload"]["zone"]["outlines"]) == 8
        assert [s["sourceId"] for s in body["payload"]["sources"]] == [SOURCE_ID]
    finally:
        ledger.close()
    (tmp_path / "absent").mkdir()
    served, ledger = in_memory(tmp_path / "absent", without_zone)
    try:
        body = ask(served, area(served, RING)).json()
        assert body["status"] == "NO_DATA"
        assert body["payload"]["zone"]["state"] == "no_coverage"
        assert body["payload"]["sources"] == []
        assert ledger.row_count() == 2
    finally:
        ledger.close()


# --- Corrupt data and chains: no outline, each at its own reason --------------


def one(rows, index=0, **values):
    """The same rows with one of them changed."""
    return [
        {**row, **values} if place == index else row for place, row in enumerate(rows)
    ]


BROKEN = {
    # A zone that does not hold the point is broken: the answer still refuses.
    "zone twice": (
        "layer_zone_geometry",
        lambda rows: [*rows, rows[0]],
        "duplicate_feature_key",
    ),
    "zone without a key": (
        "layer_zone_geometry",
        lambda rows: one(rows, 5, zone_code=None),
        "input_type_invalid",
    ),
    "geometry null": (
        "layer_zone_geometry",
        lambda rows: one(rows, 5, geometry=None),
        "source_geometry_invalid",
    ),
    "geometry not a shape": (
        "layer_zone_geometry",
        lambda rows: one(rows, 5, geometry="00"),
        "source_geometry_invalid",
    ),
    "geometry a point": (
        "layer_zone_geometry",
        lambda rows: one(rows, 5, geometry=Point(1, 1).wkb.hex()),
        "source_geometry_invalid",
    ),
    "geometry a collection": (
        "layer_zone_geometry",
        lambda rows: one(rows, 5, geometry=GeometryCollection([Point(1, 1)]).wkb.hex()),
        "source_geometry_invalid",
    ),
    "second part turned inside out": (
        "layer_zone_geometry",
        lambda rows: one(
            rows,
            5,
            geometry=MultiPolygon(
                [box(5, 5, 6, 6), Polygon([(7, 5), (7, 6), (8, 6), (8, 5)])]
            ).wkb.hex(),
        ),
        "source_geometry_invalid",
    ),
    "source of the zone unknown": (
        "layer_zone_geometry",
        lambda rows: one(rows, 5, source_id="src-invented-other"),
        "source_missing",
    ),
    "source of another table": (
        "layer_zone_geometry",
        lambda rows: one(rows, 5, source_id="ntl_blackmarble"),
        "source_missing",
    ),
    "no chain": ("public_lineage_for_table", lambda rows: [], "missing_input"),
    "two chains": (
        "public_lineage_for_table",
        lambda rows: one(rows, lineage_id="lin_zone_other"),
        "lineage_ambiguous",
    ),
    "chain of another table": (
        "public_lineage_for_table",
        lambda rows: [{**row, "lineage_id": "lin_pub_zoning"} for row in rows],
        "lineage_table_mismatch",
    ),
    "chain without a version": (
        "public_lineage_for_table",
        lambda rows: [{**row, "transform": "invented.module.hold"} for row in rows],
        "lineage_transform_missing",
    ),
    "generated input": (
        "public_lineage_for_table",
        lambda rows: one(rows, input_class="synthetic"),
        "lineage_class_invalid",
    ),
    "source not in the register": (
        "sector_facts_sources",
        lambda rows: rows[1:],
        "source_missing",
    ),
}


@pytest.mark.parametrize("name", BROKEN)
def test_broken_input_gives_no_answer(client, mounted, monkeypatch, name):
    query, change, code = BROKEN[name]
    _app, store, ledger, _rows = mounted
    good = area(client, RING)
    assert ask(client, good).status_code == 200
    altered(monkeypatch, store, query, change)
    before = ledger.row_count()
    response = ask(client, good)
    refused(response, 500, "INTERNAL")
    assert response.json()["error"]["message_key"] == code
    assert ledger.row_count() == before


CREDIT_FIELDS = {
    "publisher": "source_publisher_missing",
    "title": "source_title_missing",
    "url": "source_url_missing",
    "licence": "source_licence_missing",
    "sha256": "source_hash_missing",
    "retrieved_on": "source_retrieval_missing",
    "licence_basis": "chain_refused",
    "terms_words": "chain_refused",
    "terms_read_on": "chain_refused",
}


@pytest.mark.parametrize("field", CREDIT_FIELDS)
def test_incomplete_credit_gives_no_answer(client, mounted, monkeypatch, field):
    _app, store, ledger, _rows = mounted
    good = area(client, RING)
    assert ask(client, good).status_code == 200
    altered(
        monkeypatch,
        store,
        "sector_facts_sources",
        lambda rows: [{**row, field: ""} for row in rows],
    )
    before = ledger.row_count()
    response = ask(client, good)
    refused(response, 500, "INTERNAL")
    assert response.json()["error"]["message_key"] == CREDIT_FIELDS[field]
    assert ledger.row_count() == before


def test_empty_table_without_its_chain_gives_no_answer(client, mounted, monkeypatch):
    """A declared table needs its chain, rows or none: a gap is not absence."""
    _app, store, ledger, _rows = mounted
    good = area(client, RING)
    altered(monkeypatch, store, "layer_zone_geometry", lambda rows: [])
    assert ask(client, good).json().get("status") == "NO_DATA"
    altered(monkeypatch, store, "public_lineage_for_table", lambda rows: [])
    before = ledger.row_count()
    response = ask(client, good)
    refused(response, 500, "INTERNAL")
    assert response.json()["error"]["message_key"] == "missing_input"
    assert ledger.row_count() == before


@pytest.mark.parametrize(
    ("query", "field", "value"),
    [
        ("sector_facts_sources", "publisher", "INVENTED other publisher"),
        ("sector_facts_sources", "sha256", "ef" * 32),
        ("sector_facts_sources", "licence", "INVENTED other licence"),
        ("sector_facts_sources", "retrieved_on", date(2026, 2, 4)),
        ("sector_facts_lineage", "transform", "invented.other.hold@v2"),
    ],
)
def test_store_that_differs_from_the_mounted_files_gives_no_answer(
    client, mounted, monkeypatch, query, field, value
):
    """A chain can be whole and still not be the chain of the verified release."""
    _app, store, ledger, _rows = mounted
    good = area(client, RING)
    assert ask(client, good).status_code == 200
    altered(
        monkeypatch,
        store,
        query,
        lambda rows: [{**row, field: value} for row in rows],
    )
    before = ledger.row_count()
    response = ask(client, good)
    refused(response, 500, "INTERNAL")
    assert response.json()["error"]["message_key"] == "chain_refused"
    assert ledger.row_count() == before


def test_credit_sent_is_the_credit_checked(client, mounted, monkeypatch):
    """A first read that differs is refused even when the second one is clean."""
    _app, store, ledger, _rows = mounted
    good = area(client, RING)
    assert ask(client, good).status_code == 200
    reads = []

    def first_only(rows):
        reads.append(len(rows))
        changed = {"publisher": "INVENTED other publisher"} if len(reads) == 1 else {}
        return [{**row, **changed} for row in rows]

    altered(monkeypatch, store, "sector_facts_sources", first_only)
    before = ledger.row_count()
    response = ask(client, good)
    refused(response, 500, "INTERNAL")
    assert response.json()["error"]["message_key"] == "chain_refused"
    assert len(reads) == 2
    assert ledger.row_count() == before


# --- P12: the boundary: parity, ledger, failures ------------------------------


def positions(area_id):
    """Every text that would give the chosen point away."""
    return ("ma1/", area_id, *area_id.split("/")[5:7], *(str(v) for v in RING))


def test_point_boundary(client, mounted, monkeypatch, capfd, caplog):
    """P12: one canonical result, one redacted row, and failures that name nothing."""
    app, store, ledger, _rows = mounted
    assert registry.tool_keys().count("point_context") == 1
    context = app.state.area_contexts.for_session(app.state.sessions.shapes(None))
    payloads = []
    tool = registry.point_context_descriptor(context, payloads)
    good = area(client, RING)
    cases = registry.point_context_parity_cases(good)
    names = set(tool.queries)
    result = run_parity(
        (store, SecondEngineStandIn(store)),
        (tool,),
        cases,
        Inventory(
            tuple(q for q in PACKAGED.queries if q.name in names),
            PACKAGED.token,
            tuple(q for q in PACKAGED.names if q.name in names),
        ),
        unit_precision={},
        round_fact=lambda value, places: value,
    )
    assert result.coverage.passed and result.coverage.tools == 1
    assert [r.status for r in result.results] == ["OK"]
    assert len(payloads) == 2 and payloads[0] == payloads[1]
    capfd.readouterr()
    caplog.clear()
    before, sessions = ledger.row_count(), app.state.sessions.count
    response = ask(client, good)
    assert json.loads(payloads[0])["payload"] == response.json()["payload"]
    outside = ask(client, swap(good, 6, "3.500000"))
    rows = ledger.rows()[before:]
    assert [(r["tool"], r["status"], r["arguments"]) for r in rows] == [
        ("point_context", status, {"area_id": "area_redacted"})
        for status in ("OK", "OUT_OF_SCOPE")
    ]
    assert [r["answer_id"] for r in rows] == [
        answer.json()["call_id"] for answer in (response, outside)
    ]
    assert [r["fact_ids"] for r in rows] == [[], []]
    assert "set-cookie" not in response.headers
    assert app.state.sessions.count == sessions
    fetch = store.fetch
    seen = [response, outside]
    for error, status, code in (
        (StoreRefusal("STORE_UNAVAILABLE"), 503, "STORE_UNAVAILABLE"),
        (TimeoutError(good), 504, "QUERY_TIMEOUT"),
        (RuntimeError(good), 500, "INTERNAL"),
    ):

        def failing(query, params, error=error):
            if query.name == "layer_zone_geometry":
                raise error
            return fetch(query, params)

        monkeypatch.setattr(store, "fetch", failing)
        failed = ask(client, good)
        refused(failed, status, code)
        seen.append(failed)
    monkeypatch.setattr(store, "fetch", fetch)
    seen.append(client.post(PATH, json={"area_id": good, "extra": good}))
    refused(seen[-1])
    assert len(ledger.rows()) == before + 2
    written = capfd.readouterr()
    assert written.out.count('"event":"playbook_refused"') == 4
    assert [r.text for r in seen[2:] if PATH in r.text or "layer_zone" in r.text] == []
    for text in (
        *(r.text for r in seen),
        *(json.dumps(r.headers) for r in seen),
        json.dumps(ledger.rows()),
        written.out,
        written.err,
        caplog.text,
    ):
        assert [found for found in positions(good) if found in text] == []
    assert {r.headers.get("cache-control") for r in seen} == {"no-store"}


def test_no_list_of_a_model_names_the_tool():
    """The tool is registered for a person and stands in no assistant source."""
    from eii_product.tools.public_context_tools import CARD_MODELS

    assert "point_context" in registry.tool_keys()
    assert "point_context" not in CARD_MODELS
    assistant = Path(registry.__file__).parents[1] / "assistant"
    sources = [p for p in assistant.rglob("*") if p.suffix in {".py", ".yaml", ".json"}]
    assert len(sources) > 10
    assert [p.name for p in sources if "point_context" in p.read_text()] == []
