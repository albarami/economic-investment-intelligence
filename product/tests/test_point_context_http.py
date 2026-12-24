"""The closed point read: one area id in, the zones that hold its point out.

Every zone, source and area here is invented. The second engine of the parity
case is a stand-in, so nothing here is two-store evidence.
"""

import asyncio
import json
from contextlib import closing, contextmanager
from dataclasses import replace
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
from public_release_fixture import (
    POINT_CATCH,
    POINT_CENTRES,
    POINT_EDGE,
    POINT_MID,
    POINT_OUT,
    POINT_QUERY,
    POINT_SHOWN,
    POINT_ST_LINE,
    POINT_ST_N,
    POINT_ST_S,
    POINT_STATIONS,
    POINT_TIE_N,
    POINT_TIE_S,
    POINT_ZONES,
    SOURCE_ID,
    ZONE_SOURCE,
    build_fixture,
)
from shapely.geometry import GeometryCollection, MultiPolygon, Point, Polygon, box

import h3
from eii_custodian.release import public_only
from eii_product.api import tools as tool_routes
from eii_product.api.app import create_app
from eii_product.api.area_context import RoutingSource
from eii_product.api.release import MountedRelease
from eii_product.api.startup import developer_policy
from eii_product.ledger.local import LocalLedger
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.parity import TracingStore, run_parity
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


@contextmanager
def released(folder, change=None):
    """The mounted application over one invented release, closed at the end."""
    identity = build_fixture(folder, cards=True, point_zones=True, change=change)
    _folder, _identity, rows = load_cards(folder, identity)
    with (
        closing(EmbeddedStore(folder / "release.duckdb", identity, PACKAGED)) as store,
        closing(LocalLedger(folder.with_name(folder.name + ".sqlite"))) as ledger,
    ):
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


@pytest.fixture(scope="module")
def mounted(tmp_path_factory):
    with released(tmp_path_factory.mktemp("point-context")) as held:
        yield held


@pytest.fixture
def client(mounted):
    return Client(mounted[0])


def area(client, point, mode="distance", cutoff=500):
    """The identifier of an accepted pin, from the present make_area path."""
    response = client.post(
        "/api/tools/make_area",
        json={
            "latitude": point[0],
            "longitude": point[1],
            "mode": mode,
            "cutoff": cutoff,
        },
    )
    body = answered(response)
    assert body["status"] == "OK"
    return body["payload"]["area_id"]


def ask(client, area_id):
    return client.post(PATH, json={"area_id": area_id})


def answered(response):
    """The body of an answer; the status is looked at before any field."""
    assert response.status_code == 200
    return response.json()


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
    assert (
        body["facts"]
        and body["blocks"] == []
        and body["caveat_keys"] == ["your_inputs"]
    )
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
            other = answered(ask(client, made))["payload"]
            assert other["zone"] == body["payload"]["zone"]
            assert other["nearest"]["keys"] == body["payload"]["nearest"]["keys"]
            assert other["station"]["keys"] == body["payload"]["station"]["keys"]
            assert other["series"] == body["payload"]["series"]
            assert [row["zone_key"] for row in other["multiple"]] == [
                row["zone_key"] for row in body["payload"]["multiple"]
            ]
            if mode == "distance" and cutoff == 500:
                assert [item["key"] for item in other["within"]["items"]] == [
                    item["key"] for item in body["payload"]["within"]["items"]
                ]
            elif mode != "distance":
                assert other["within"] is None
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
    zone_credits = [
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
    sent = {item["sourceId"]: item for item in body["payload"]["sources"]}
    for record in zone_credits:
        assert sent[record["sourceId"]] == record
    # The order is the key order of the read, not the order of the store.
    altered(monkeypatch, store, "layer_zone_geometry", lambda found: found[::-1])
    assert answered(ask(client, area(client, point)))["payload"] == body["payload"]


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
    assert missed.json()["caveat_keys"] == ["your_inputs"]
    assert missed.json()["payload"]["zone"] == {
        "state": "no_zone",
        "reason": "no_zone",
        "shared_edge": False,
        "outlines": [],
    }
    altered(monkeypatch, mounted[1], "layer_zone_geometry", lambda rows: [])
    empty = answered(ask(unmounted(mounted), uncovered))
    assert empty["status"] == "OK"
    assert empty["payload"]["zone"] == {
        "state": "no_coverage",
        "reason": "rows_empty",
        "shared_edge": False,
        "outlines": [],
    }
    assert empty["caveat_keys"] == ["your_inputs"]


def unmounted(held):
    """The same store and ledger without a mounted release: nothing to compare.

    What the tool makes of altered rows is seen here; on the mounted release the
    same rows are refused.
    """
    _app, store, ledger, _rows = held
    return Client(
        create_app(
            TILES,
            store=store,
            ledger=ledger,
            routing=RoutingSource.from_call(route),
            fc_setting_reader=lambda: None,
        )
    )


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
        body = answered(ask(served, area(served, RING)))
        assert body.get("status") == "OK"
        assert len(body["payload"]["zone"]["outlines"]) == 8
        assert [s["sourceId"] for s in body["payload"]["sources"]] == [SOURCE_ID]
    finally:
        ledger.close()
    (tmp_path / "absent").mkdir()
    served, ledger = in_memory(tmp_path / "absent", without_zone)
    try:
        body = answered(ask(served, area(served, RING)))
        assert body["status"] == "OK"
        assert body["payload"]["zone"]["state"] == "no_coverage"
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
    assert answered(ask(unmounted(mounted), good)).get("status") == "OK"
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
    assert len(reads) == 4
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
    assert json.loads(payloads[0])["payload"] == answered(response)["payload"]
    outside = ask(client, swap(good, 6, "3.500000"))
    rows = ledger.rows()[before:]
    assert [(r["tool"], r["status"], r["arguments"]) for r in rows] == [
        ("point_context", status, {"area_id": "area_redacted"})
        for status in ("OK", "OUT_OF_SCOPE")
    ]
    assert [r["answer_id"] for r in rows] == [
        answer.json()["call_id"] for answer in (response, outside)
    ]
    assert [r["fact_ids"] for r in rows] == [
        [fact["fact_id"] for fact in response.json()["facts"]],
        [],
    ]
    assert "eii_session" in client.cookies
    assert app.state.sessions.count == sessions + 1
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
    ok_body = response.json()
    assert [
        found for found in positions(good) if found in json.dumps(ok_body["payload"])
    ] == []
    for fact in ok_body["facts"]:
        geography = fact["geography"]
        if geography.get("kind") == "area_shape":
            assert geography["area_id"] == good
        rest = {key: value for key, value in fact.items() if key != "geography"}
        assert [found for found in positions(good) if found in json.dumps(rest)] == []
    for text in (
        outside.text,
        *(r.text for r in seen[2:]),
        *(json.dumps(r.headers) for r in seen),
        json.dumps(ledger.rows()),
        written.out,
        written.err,
        caplog.text,
    ):
        assert [found for found in positions(good) if found in text] == []
    assert {r.headers.get("cache-control") for r in seen} == {"no-store"}


def test_point_read_owns_no_land_query(mounted):
    """The outline is the application's own read: the first time and when kept."""
    held, store, ledger, _rows = mounted
    good = area(Client(held), RING)
    app = create_app(
        TILES,
        store=store,
        ledger=ledger,
        routing=RoutingSource.from_call(route),
        fc_setting_reader=lambda: None,
    )
    context = app.state.area_contexts.for_session(app.state.sessions.shapes(None))
    assert (
        "make_area_municipalities"
        not in registry.point_context_descriptor(context, []).queries
    )

    def asked(context):
        """Queries of the tool's own store, and the land reads of any store."""
        own, land = [], []
        fetch = store.fetch

        def counted(query, params):
            if query.name == "make_area_municipalities":
                land.append(query.name)
            return fetch(query, params)

        tool = registry.point_context_descriptor(context, [])
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(store, "fetch", counted)
            tool.run(TracingStore(store, own), {"area_id": good})
        return set(own) - set(tool.queries), len(land)

    assert asked(context) == (set(), 1)
    assert asked(context) == (set(), 0)
    # Without the application's outline the tool's store would be asked.
    assert asked(replace(context, land=None)) == ({"make_area_municipalities"}, 1)


def test_no_list_of_a_model_names_the_tool():
    """The tool is registered for a person and stands in no assistant source."""
    from eii_product.tools.public_context_tools import CARD_MODELS

    assert "point_context" in registry.tool_keys()
    assert "point_context" not in CARD_MODELS
    assistant = Path(registry.__file__).parents[1] / "assistant"
    sources = [p for p in assistant.rglob("*") if p.suffix in {".py", ".yaml", ".json"}]
    assert len(sources) > 10
    assert [p.name for p in sources if "point_context" in p.read_text()] == []


# --- S3-T32: nearest, disk, facts, hero join, committed chain -----------------


def facts_of(body):
    return {fact["fact_id"]: fact for fact in body["facts"]}


def centres_at(point):
    from eii_core.calc.point_reads import PointFeature, SourceRef, nearest_health_centre

    rows = [
        PointFeature(
            key,
            "INVENTED-" + key,
            None,
            lat,
            lon,
            SourceRef(
                source, "2026-01-02" if source == SOURCE_ID else "2026-02-03", None
            ),
            kind,
        )
        for key, (kind, source, lat, lon) in POINT_CENTRES.items()
        if kind == "centre"
    ]
    return nearest_health_centre(point, rows)


def stations_at(point):
    from eii_core.calc.point_reads import (
        PointFeature,
        SourceRef,
        nearest_planned_rail_station,
    )

    rows = [
        PointFeature(
            key,
            "INVENTED-" + key,
            None,
            lat,
            lon,
            SourceRef(source, "2026-01-02", None),
            kind,
        )
        for key, (kind, source, lat, lon) in POINT_STATIONS.items()
        if kind == "planned_station"
    ]
    return nearest_planned_rail_station(point, rows)


def test_nearest_metres(client, mounted):
    """R1: winning keys and sources, ties kept, shown-metre neighbours stay out."""
    body = answered(ask(client, area(client, RING)))
    assert "nearest" in body["payload"] and "station" in body["payload"]
    nearest = body["payload"]["nearest"]
    station = body["payload"]["station"]
    health = centres_at(POINT_QUERY)
    rail = stations_at(POINT_QUERY)
    assert nearest["state"] == "ok" and nearest["reason"] is None
    assert nearest["keys"] == list(health.keys) == [POINT_TIE_N, POINT_TIE_S]
    assert POINT_SHOWN not in nearest["keys"]
    assert station["keys"] == list(rail.keys) == [POINT_ST_N, POINT_ST_S]
    assert POINT_ST_LINE not in station["keys"]
    assert POINT_CATCH not in nearest["keys"]
    held = facts_of(body)
    for key, metres in zip(nearest["keys"], (health.distance_m,) * 2, strict=True):
        fact = held[nearest["fact_ids"][nearest["keys"].index(key)]]
        assert fact["value"] == metres == health.distance_m
        assert fact["unit"] == "metres"
    for key in station["keys"]:
        fact = held[station["fact_ids"][station["keys"].index(key)]]
        assert fact["value"] == rail.distance_m
    assert {item["sourceId"] for item in nearest["sources"]} == {SOURCE_ID, ZONE_SOURCE}
    assert {item["sourceId"] for item in station["sources"]} == {SOURCE_ID}


def test_closed_disk(client, mounted, monkeypatch):
    """R2: closed edge, nearest-first, outside source, zero versus empty, no minutes."""
    from eii_core.calc.point_reads import PointFeature, SourceRef, centres_within_reach
    from eii_core.shapes import within_radius

    pin = area(client, RING, "distance", 500)
    body = answered(ask(client, pin))
    assert "within" in body["payload"]
    within = body["payload"]["within"]
    rows = [
        PointFeature(
            key,
            "INVENTED-" + key,
            None,
            lat,
            lon,
            SourceRef(
                source, "2026-01-02" if source == SOURCE_ID else "2026-02-03", None
            ),
            kind,
        )
        for key, (kind, source, lat, lon) in POINT_CENTRES.items()
        if kind == "centre"
    ]
    found = centres_within_reach(POINT_QUERY, rows, 500)
    assert within["state"] == "ok"
    assert [item["key"] for item in within["items"]] == [
        item[0] for item in found.items
    ]
    assert POINT_EDGE in [item["key"] for item in within["items"]]
    assert POINT_OUT not in [item["key"] for item in within["items"]]
    assert POINT_MID in [item["key"] for item in within["items"]]
    assert within_radius(
        POINT_QUERY, (POINT_CENTRES[POINT_EDGE][2], POINT_CENTRES[POINT_EDGE][3]), 500
    )
    held = facts_of(body)
    count = held[within["count_fact_id"]]
    assert count["value"] == found.value == len(within["items"])
    assert count["unit"] == "count"
    credited = {item["sourceId"] for item in within["sources"]}
    assert ZONE_SOURCE in credited and SOURCE_ID in credited
    walk = answered(ask(client, area(client, RING, "walk", 5)))
    assert walk["payload"]["within"] is None
    assert all(
        fact["unit"] != "count"
        or fact["geography"]["kind"] != "area_shape"
        or "centres" not in fact["label_en"].lower()
        for fact in walk["facts"]
    )
    drive = answered(ask(client, area(client, RING, "drive", 5)))
    assert drive["payload"]["within"] is None
    altered(monkeypatch, mounted[1], "layer_health_centres", lambda rows: [])
    empty = answered(ask(unmounted(mounted), pin))
    assert empty["payload"]["within"]["state"] == "no_coverage"
    assert empty["payload"]["within"]["reason"] == "rows_empty"
    assert empty["payload"]["within"]["count_fact_id"] is None
    assert empty["payload"]["nearest"]["state"] == "no_coverage"
    monkeypatch.undo()

    def far(rows):
        moved = []
        for row in rows:
            if row["feature_kind"] != "centre":
                moved.append(row)
                continue
            from shapely.geometry import Point

            moved.append({**row, "geometry": Point(2.5, 2.5).wkb.hex()})
        return moved

    altered(monkeypatch, mounted[1], "layer_health_centres", far)
    covered = answered(ask(unmounted(mounted), pin))
    assert covered["payload"]["within"]["state"] == "ok"
    assert (
        facts_of(covered)[covered["payload"]["within"]["count_fact_id"]]["value"] == 0
    )
    assert covered["payload"]["within"]["items"] == []
    # No centre is inside; the rows that were examined keep their credit.
    examined = {item["sourceId"] for item in covered["payload"]["within"]["sources"]}
    assert examined == {SOURCE_ID, ZONE_SOURCE}


def test_fact_binding(client, mounted, monkeypatch):
    """R3: exact point facts, shared identifiers, and each refusal at its reason."""
    from eii_core.facts import fact_id

    pin = area(client, RING)
    response = ask(client, pin)
    body = answered(response)
    assert "nearest" in body["payload"] and "within" in body["payload"]
    nearest = body["payload"]["nearest"]
    within = body["payload"]["within"]
    held = facts_of(body)
    key = nearest["keys"][0]
    fact = held[nearest["fact_ids"][0]]
    geography = {"kind": "area_shape", "area_id": pin}
    assert fact["unit"] == "metres"
    assert fact["period"] == "period_not_published"
    assert fact["geography"] == geography
    assert fact["provenance"] == "public"
    assert fact["input_classes"] == ["public", "user_input"]
    assert fact["evidence_status"] == "inferred"
    assert fact["caveat_keys"] == ["your_inputs"]
    assert fact["fact_id"] == fact_id(
        release_id=mounted[1].release_id,
        metric_key="centre_distance",
        geography=geography,
        period="period_not_published",
        qualifiers={"feature_key": key},
    )
    shared = next(item for item in within["items"] if item["key"] == key)
    assert shared["fact_id"] == fact["fact_id"]
    count = held[within["count_fact_id"]]
    assert count["input_classes"] == ["public"]
    assert count["evidence_status"] == "observed"
    assert count["caveat_keys"] == ["calculated"]
    assert count["fact_id"] == fact_id(
        release_id=mounted[1].release_id,
        metric_key="centres_in_radius",
        geography=geography,
        period="period_not_published",
        qualifiers={},
    )
    chain = client.get("/api/facts/" + fact["fact_id"] + "/lineage")
    assert chain.status_code == 200
    bound = chain.json()
    assert bound["binding"]["metricKey"] == "centre_distance"
    assert bound["binding"]["qualifiers"] == {"feature_key": key}
    assert bound["binding"]["calculation"] == "MTH-127"
    assert bound["binding"]["calculationVersion"] == "MTH-127-v1"
    assert bound["lineage"]["tableName"] == "pub_health_centre"
    source_id = POINT_CENTRES[key][1]
    assert bound["binding"]["rowSourceId"] == source_id
    assert bound["binding"]["rowRetrievalDate"] == (
        "2026-01-02" if source_id == SOURCE_ID else "2026-02-03"
    )
    other = nearest["keys"][1]
    other_chain = answered(
        client.get("/api/facts/" + nearest["fact_ids"][1] + "/lineage")
    )
    other_source = POINT_CENTRES[other][1]
    assert other_chain["binding"]["rowSourceId"] == other_source
    assert other_source != source_id
    ledger = mounted[2]
    good = pin
    cases = {
        "source": (
            "layer_health_centres",
            lambda rows: one(rows, 0, source_id=""),
            "source_missing",
        ),
        "kind": (
            "layer_health_centres",
            lambda rows: one(rows, 0, feature_kind="hospital"),
            "input_type_invalid",
        ),
        "geometry": (
            "layer_health_centres",
            lambda rows: one(rows, 0, geometry=None),
            "source_geometry_invalid",
        ),
        "duplicate": (
            "layer_health_centres",
            lambda rows: [*rows, rows[0]],
            "duplicate_feature_key",
        ),
        "period": (
            "layer_health_centres",
            lambda rows: one(rows, 0, period="2024"),
            "period mismatch",
        ),
    }
    for query, change, code in cases.values():
        altered(monkeypatch, mounted[1], query, change)
        before = ledger.row_count()
        refused_answer = ask(client, good)
        refused(refused_answer, 500, "INTERNAL")
        assert refused_answer.json()["error"]["message_key"] == code
        assert ledger.row_count() == before
        monkeypatch.undo()


@pytest.mark.parametrize(
    "values",
    [
        pytest.param({"rowRetrievalDate": "2026-02-04"}, id="another date"),
        pytest.param({"rowSourceId": ZONE_SOURCE}, id="date of another source"),
        pytest.param({"rowSourceId": "src-invented-other"}, id="unknown source"),
        pytest.param(
            {"rowSourceId": "roads_osm"}, id="registered source of another table"
        ),
    ],
)
def test_binding_that_is_not_the_registered_row_is_refused(client, mounted, values):
    """The mount itself refuses a dated source that its registry does not hold."""
    app, _store, _ledger, rows = mounted
    mount = app.state.release_mount
    body = answered(ask(client, area(client, RING)))
    nearest = body["payload"]["nearest"]
    key = nearest["fact_ids"][nearest["keys"].index(POINT_TIE_N)]
    seat = app.state.sessions.shapes(client.cookies["eii_session"]).seat
    fact, binding = mount.find(key, seat)
    assert list(mount.checked([(fact, binding)])) == [key]
    if values == {"rowSourceId": "roads_osm"}:
        (held,) = [r for r in rows["source_registry"] if r["source_id"] == "roads_osm"]
        values = {**values, "rowRetrievalDate": str(held["retrieved_on"])}
    other = binding.model_copy(update=values)
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        mount.checked([(fact, other)])


def test_hero_join(client, mounted, monkeypatch):
    """R10: C9 order reversed, original facts, years, absences, no ticks if none."""
    from eii_core.calc.point_reads import (
        SourceRef,
        ZoneMultiple,
        electricity_multiple_of_zone,
    )

    pin = area(client, RING)
    body = answered(ask(client, pin))
    layer = answered(client.get("/api/layers/zone_electricity_growth"))
    ranked = {
        feature["feature_id"]: feature["fact_id"]
        for feature in layer["payload"]["layers"][0]["features"]
    }
    assert "series" in body["payload"] and "multiple" in body["payload"]
    series = body["payload"]["series"]
    from eii_core.calc.public_methods import AnnualEnergy, zone_momentum
    from eii_product.tools.public_context_tools import read
    from eii_product.tools.sector_facts import Context, Inputs

    calc_ctx = Context(
        mounted[1],
        Inputs(activity="INVENTED", topic="zone_momentum", geography="national"),
    )
    utility = read(mounted[1], "sector_facts_utility", periods=["2021", "2025"])
    totals = read(mounted[1], "sector_facts_utility_national", periods=["2021", "2025"])

    def energy(row, national=False):
        code = "national" if national else "zone:" + row["zone_code"]
        reading = calc_ctx.measure(row, "pub_zone_utility", "value", "kwh", code)
        return AnnualEnergy(
            code,
            {"2021": 2021, "2025": 2025}[row["period"]],
            reading.value,
            national or row["completeness"] == "complete",
            reading,
        )

    national = {row["period"]: energy(row, True) for row in totals}
    order = zone_momentum(
        [energy(row) for row in utility], national["2021"], national["2025"]
    )["order_unrounded"]
    assert series == list(reversed(order))
    held = facts_of(body)
    zone_a = "zone:INVENTED-zone-a"
    multiple = next(
        row for row in body["payload"]["multiple"] if row["zone_key"] == zone_a
    )
    assert multiple["state"] == "ok"
    assert multiple["fact_id"] == ranked[zone_a]
    assert held[multiple["fact_id"]] == next(
        fact for fact in layer["facts"] if fact["fact_id"] == ranked[zone_a]
    )
    assert multiple["year_before"] == 2021 and multiple["year_after"] == 2025
    altered(
        monkeypatch,
        mounted[1],
        "sector_facts_utility",
        lambda rows: [
            {**row, "value": Decimal("0")}
            if row["zone_code"] == "INVENTED-zone-a" and row["period"] == "2021"
            else row
            for row in rows
        ],
    )
    zero = answered(ask(unmounted(mounted), pin))
    zero_row = next(
        row for row in zero["payload"]["multiple"] if row["zone_key"] == zone_a
    )
    assert zero_row["reason"] == "no_denominator"
    altered(
        monkeypatch,
        mounted[1],
        "sector_facts_utility",
        lambda rows: [row for row in rows if row["zone_code"] != "INVENTED-zone-a"],
    )
    absent = answered(ask(unmounted(mounted), pin))
    missing_row = next(
        row for row in absent["payload"]["multiple"] if row["zone_key"] == zone_a
    )
    assert missing_row["reason"] == "missing_input"
    with pytest.raises(ValueError, match="multiple_years_missing"):
        electricity_multiple_of_zone(
            ZoneMultiple(
                zone_a,
                Decimal("1.1"),
                None,
                2025,
                None,
                SourceRef(SOURCE_ID, "2026-01-02", None),
            )
        )
    with pytest.raises(ValueError, match="multiple_reason_missing"):
        electricity_multiple_of_zone(
            ZoneMultiple(
                zone_a, None, 2021, 2025, "  ", SourceRef(SOURCE_ID, "2026-01-02", None)
            )
        )
    altered(monkeypatch, mounted[1], "sector_facts_utility", lambda rows: [])
    none = answered(ask(unmounted(mounted), pin))
    assert none["payload"]["series"] == []


def test_committed_chain(client, mounted, monkeypatch):
    """R11: admit on commit, same seat, cap, rollback, other seat, broken hash."""
    from contextlib import contextmanager

    from eii_product.api.session_store import CapReached, SessionStore

    app, store, ledger, _rows = mounted
    # The filled store and the small one below end with this case.
    monkeypatch.setitem(app.state._state, "sessions", SessionStore())
    pin = area(client, RING)
    unknown = "f_" + "0" * 32
    assert client.get("/api/facts/" + unknown + "/lineage").status_code == 404
    first = ask(client, pin)
    assert first.status_code == 200
    assert "nearest" in first.json()["payload"]
    fact_id = first.json()["payload"]["nearest"]["fact_ids"][0]
    assert "eii_session" in client.cookies
    assert client.get("/api/facts/" + fact_id + "/lineage").status_code == 200
    other = Client(app)
    assert other.get("/api/facts/" + fact_id + "/lineage").status_code == 404
    sessions = app.state.sessions
    kept = client.cookies["eii_session"]
    while not isinstance(sessions.admit(None), CapReached):
        pass
    capped = Client(app)
    full = ask(capped, area(capped, RING))
    refused(full, 429, "RATE_LIMITED")
    assert "eii_session" not in capped.cookies
    client.cookies["eii_session"] = kept
    app.state.sessions = SessionStore(3)
    held = Client(app)
    earlier = ask(held, area(held, RING))
    seat = held.cookies["eii_session"]
    earlier_id = answered(earlier)["payload"]["nearest"]["fact_ids"][0]
    transaction = ledger.transaction
    depth = [0]

    @contextmanager
    def failing():
        depth[0] += 1
        try:
            with transaction():
                yield
                if depth[0] == 1:
                    raise RuntimeError("INVENTED-commit-failure")
        finally:
            depth[0] -= 1

    newcomer = Client(app)
    new_pin = area(newcomer, RING)
    count = app.state.sessions.count
    monkeypatch.setattr(ledger, "transaction", failing)
    failed = ask(newcomer, new_pin)
    refused(failed, 500, "INTERNAL")
    monkeypatch.setattr(ledger, "transaction", transaction)
    assert dict(newcomer.cookies) == {}
    assert app.state.sessions.count == count
    failed_id = None
    if failed.json().get("payload"):
        failed_id = failed.json()["payload"]["nearest"]["fact_ids"][0]
    if failed_id:
        assert newcomer.get("/api/facts/" + failed_id + "/lineage").status_code == 404
    assert held.get("/api/facts/" + earlier_id + "/lineage").status_code == 200
    assert dict(held.cookies) == {"eii_session": seat}
    altered(
        monkeypatch,
        store,
        "sector_facts_sources",
        lambda rows: [{**row, "sha256": "ef" * 32} for row in rows],
    )
    broken = ask(client, pin)
    refused(broken, 500, "INTERNAL")
    assert broken.json()["error"]["message_key"] == "chain_refused"


# --- Every read is the verified release, or there is no answer ----------------

ZONE_ROWS = ("layer_zone_geometry", "zone_code")
CENTRE_ROWS = ("layer_health_centres", "feature_key")
STATION_ROWS = ("layer_rail_plan", "feature_key")


def refused_chain(held, area_id):
    """A newcomer gets the one closed reason: no row, no session, nothing named."""
    app, _store, ledger, _rows = held
    rows, sessions = ledger.row_count(), app.state.sessions.count
    newcomer = Client(app)
    response = ask(newcomer, area_id)
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "chain_refused"
    refused(response, 500, "INTERNAL")
    assert ledger.row_count() == rows
    assert app.state.sessions.count == sessions
    assert dict(newcomer.cookies) == {}
    named = (*positions(area_id), "INVENTED", "fea-", "src-", "layer_", "pub_")
    assert [name for name in named if name in response.text] == []


# At RING zone ``a`` holds the point and ``b`` does not; the two tied centres and
# the two tied stations win; the shown centre and the line do not.
EXCHANGED = {
    "holding zone": (ZONE_ROWS, "INVENTED-zone-a", SOURCE_ID),
    "zone that does not hold": (ZONE_ROWS, "INVENTED-zone-b", ZONE_SOURCE),
    "nearest centre": (CENTRE_ROWS, POINT_TIE_N, ZONE_SOURCE),
    "centre that is not nearest": (CENTRE_ROWS, POINT_SHOWN, ZONE_SOURCE),
    "catchment": (CENTRE_ROWS, POINT_CATCH, ZONE_SOURCE),
    "nearest station": (STATION_ROWS, POINT_ST_N, ZONE_SOURCE),
    "line that is no station": (STATION_ROWS, POINT_ST_LINE, ZONE_SOURCE),
}


def rewritten(field, key, **values):
    """The change of one row, found by its key."""

    def change(rows):
        assert [row[field] for row in rows].count(key) == 1
        return [{**row, **values} if row[field] == key else row for row in rows]

    return change


@pytest.mark.parametrize("name", EXCHANGED)
def test_source_of_another_row_gives_no_answer(client, mounted, monkeypatch, name):
    """A source of the same table is refused when it is not the row's own."""
    (query, field), key, source_id = EXCHANGED[name]
    good = area(client, RING)
    assert ask(client, good).status_code == 200
    altered(monkeypatch, mounted[1], query, rewritten(field, key, source_id=source_id))
    refused_chain(mounted, good)


@pytest.mark.parametrize("query", [ZONE_ROWS[0], CENTRE_ROWS[0], STATION_ROWS[0]])
def test_same_rows_in_another_order_are_answered(client, mounted, monkeypatch, query):
    """Rows are compared by key: the order of a store is no difference."""
    good = area(client, RING)
    first = ask(client, good)
    assert first.status_code == 200
    altered(monkeypatch, mounted[1], query, lambda rows: rows[::-1])
    again = ask(client, good)
    assert again.status_code == 200
    assert again.json()["payload"] == first.json()["payload"]


def without(field, key):
    """The rows without the one row of that key."""

    def change(rows):
        assert [row[field] for row in rows].count(key) == 1
        return [row for row in rows if row[field] != key]

    return change


ABSENT = {
    "holding zone": (ZONE_ROWS, "INVENTED-zone-a"),
    "zone that does not hold": (ZONE_ROWS, "INVENTED-zone-b"),
    "nearest centre": (CENTRE_ROWS, POINT_TIE_N),
    "centre that is not nearest": (CENTRE_ROWS, POINT_OUT),
    "nearest station": (STATION_ROWS, POINT_ST_N),
    "line that is no station": (STATION_ROWS, POINT_ST_LINE),
}


@pytest.mark.parametrize("name", ABSENT)
def test_missing_row_gives_no_answer(client, mounted, monkeypatch, name):
    """A row of the release that the store does not give is refused."""
    (query, field), key = ABSENT[name]
    good = area(client, RING)
    assert ask(client, good).status_code == 200
    altered(monkeypatch, mounted[1], query, without(field, key))
    refused_chain(mounted, good)


@pytest.mark.parametrize("query", [ZONE_ROWS[0], CENTRE_ROWS[0], STATION_ROWS[0]])
def test_emptied_table_gives_no_answer(client, mounted, monkeypatch, query):
    """A table that the release holds with rows is not taken for an empty one."""
    good = area(client, RING)
    assert ask(client, good).status_code == 200
    altered(monkeypatch, mounted[1], query, lambda rows: [])
    refused_chain(mounted, good)


BLANK = {
    "holding zone": (ZONE_ROWS, "INVENTED-zone-a"),
    "zone that does not hold": (ZONE_ROWS, "INVENTED-zone-b"),
    "nearest centre": (CENTRE_ROWS, POINT_TIE_N),
    "centre that is not nearest": (CENTRE_ROWS, POINT_OUT),
    "nearest station": (STATION_ROWS, POINT_ST_N),
    "line that is no station": (STATION_ROWS, POINT_ST_LINE),
}


@pytest.mark.parametrize("blank", ["", " \t"], ids=["empty", "spaces"])
@pytest.mark.parametrize("name", BLANK)
def test_blank_key_gives_no_answer(client, mounted, monkeypatch, name, blank):
    """A row without a readable key cannot be compared with its own row."""
    (query, field), key = BLANK[name]
    good = area(client, RING)
    assert ask(client, good).status_code == 200
    altered(monkeypatch, mounted[1], query, rewritten(field, key, **{field: blank}))
    refused_chain(mounted, good)


LAYERS = {
    "zone": ZONE_ROWS,
    "pub_health_centre": CENTRE_ROWS,
    "pub_rail_plan": STATION_ROWS,
}


def tables_with(changes):
    """A release whose own tables hold the changed rows; None leaves a table out."""

    def change(tables):
        gone = {name for name, rows in changes.items() if rows is None}
        written = []
        for table in tables:
            if table.name in gone:
                continue
            rows = table.rows
            if table.name in changes:
                rows = tuple(changes[table.name](list(rows)))
            elif table.name == "fact_lineage":
                rows = tuple(row for row in rows if row["table_name"] not in gone)
            written.append(replace(table, rows=rows))
        return tuple(written)

    return change


@pytest.fixture(scope="module")
def empty(tmp_path_factory):
    """A release that declares the three tables and holds no row of them.

    By default the writer's engine drops the type of a geometry column without
    rows, and the loader cannot open it; this form of the file keeps the type.
    """
    plain = public_only._copy_sql

    def typed(*args):
        return plain(*args, extra="GEOPARQUET_VERSION 'BOTH'")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(public_only, "_copy_sql", typed)
        with released(
            tmp_path_factory.mktemp("point-empty"),
            tables_with(dict.fromkeys(LAYERS, lambda rows: [])),
        ) as held:
            yield held


@pytest.fixture(scope="module")
def left_out(tmp_path_factory):
    """A release that leaves the three tables out, with their chains."""
    with released(
        tmp_path_factory.mktemp("point-left-out"),
        tables_with(dict.fromkeys(LAYERS)),
    ) as held:
        yield held


NOTHING = {"state": "no_coverage", "reason": "rows_empty"}


@pytest.mark.parametrize("release", ["empty", "left_out"])
def test_true_absence_is_still_answered(request, release):
    """An empty table and a table left out stay what the release itself says."""
    held = request.getfixturevalue(release)
    client = Client(held[0])
    response = ask(client, area(client, RING))
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "OK" and body["facts"] == []
    payload = body["payload"]
    assert payload["zone"] == {**NOTHING, "shared_edge": False, "outlines": []}
    for slot in ("nearest", "station"):
        assert payload[slot] == {**NOTHING, "keys": [], "fact_ids": [], "sources": []}
    assert payload["within"] == {
        **NOTHING,
        "count_fact_id": None,
        "items": [],
        "sources": [],
    }
    assert payload["multiple"] == [] and payload["series"] != []
    assert payload["sources"] == []


@pytest.mark.parametrize("release", ["mounted", "empty"])
@pytest.mark.parametrize("table", LAYERS)
def test_table_out_of_the_store_manifest_gives_no_answer(
    request, monkeypatch, release, table
):
    """A table that the store stops naming is not one that the release left out."""
    held = request.getfixturevalue(release)
    client = Client(held[0])
    good = area(client, RING)
    assert ask(client, good).status_code == 200
    altered(
        monkeypatch, held[1], "public_release_manifest", without("table_name", table)
    )
    refused_chain(held, good)


@pytest.mark.parametrize("release", ["mounted", "left_out"])
def test_no_data_is_compared_like_an_answer(request, monkeypatch, release):
    """NO_DATA is given only when the release holds none of the four tables."""
    held = request.getfixturevalue(release)
    client = Client(held[0])
    good = area(client, RING)
    assert ask(client, good).status_code == 200
    out = {*LAYERS, "pub_zone_utility"}
    altered(
        monkeypatch,
        held[1],
        "public_release_manifest",
        lambda rows: [row for row in rows if row["table_name"] not in out],
    )
    refused_chain(held, good)


def test_release_without_the_four_tables_has_no_data(tmp_path):
    """The opposite of the case above: the release itself leaves them out."""
    gone = dict.fromkeys([*LAYERS, "pub_zone_utility"])
    with released(tmp_path / "none", tables_with(gone)) as held:
        client = Client(held[0])
        response = ask(client, area(client, RING))
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "NO_DATA" and body["facts"] == []
        assert body["payload"]["series"] == []


# A difference in the chain of a declared table without rows; no credit goes out.
CHAINS = {
    "publisher": ("sector_facts_sources", {"publisher": "INVENTED other publisher"}),
    "address": ("sector_facts_sources", {"url": "https://invented.invalid/other"}),
    "method": ("public_lineage_for_table", {"transform": "invented.other.hold@v2"}),
}


@pytest.mark.parametrize("name", CHAINS)
def test_empty_table_with_another_chain_gives_no_answer(empty, monkeypatch, name):
    query, values = CHAINS[name]
    client = Client(empty[0])
    good = area(client, RING)
    assert ask(client, good).status_code == 200
    changed = []

    def change(rows):
        changed.extend(row for row in rows if row["source_id"] == ZONE_SOURCE)
        if not any(row["source_id"] == ZONE_SOURCE for row in rows):
            return rows
        chosen = (
            {ZONE_SOURCE}
            if query == "sector_facts_sources"
            else {
                ZONE_SOURCE,
                SOURCE_ID,
            }
        )
        return [
            {**row, **values} if row["source_id"] in chosen else row for row in rows
        ]

    altered(monkeypatch, empty[1], query, change)
    refused_chain(empty, good)
    assert changed


def test_lineage_line_missing_from_the_store_gives_no_answer(
    client, mounted, monkeypatch
):
    """A chain that lost the line of a source it does not need here is refused."""
    good = area(client, RING)
    assert ask(client, good).status_code == 200
    altered(
        monkeypatch,
        mounted[1],
        "layer_zone_geometry",
        lambda rows: [row for row in rows if row["source_id"] == ZONE_SOURCE],
    )
    altered(
        monkeypatch,
        mounted[1],
        "public_lineage_for_table",
        lambda rows: [
            row
            for row in rows
            if row["table_name"] != "zone" or row["source_id"] == ZONE_SOURCE
        ],
    )
    refused_chain(mounted, good)


def test_later_read_that_differs_gives_no_answer(client, mounted, monkeypatch):
    """Every read of a request is compared, also the second one of a table."""
    good = area(client, RING)
    assert ask(client, good).status_code == 200
    reads = []

    def later(rows):
        reads.append(len(rows))
        return rows if len(reads) == 1 else rows[:-1]

    altered(monkeypatch, mounted[1], "public_release_manifest", later)
    refused_chain(mounted, good)
    assert len(reads) > 1


def of_zone_a(row):
    return row["zone_code"] == "INVENTED-zone-a"


UTILITY = {
    "changed value": (
        "sector_facts_utility",
        lambda rows: one(rows, 0, value=rows[0]["value"] + 1),
    ),
    "missing zone": (
        "sector_facts_utility",
        lambda rows: [row for row in rows if not of_zone_a(row)],
    ),
    "national total": (
        "sector_facts_utility_national",
        lambda rows: one(rows, 0, value=rows[0]["value"] + 1),
    ),
    "method of its chain": (
        "sector_facts_lineage",
        lambda rows: [{**row, "transform": "invented.other@v2"} for row in rows],
    ),
}


@pytest.mark.parametrize("name", UTILITY)
def test_other_utility_rows_give_no_answer(client, mounted, monkeypatch, name):
    """The multiple and its series are calculated from the verified rows alone."""
    query, change = UTILITY[name]
    good = area(client, RING)
    assert ask(client, good).status_code == 200
    altered(monkeypatch, mounted[1], query, change)
    refused_chain(mounted, good)


def test_value_that_no_digest_takes_gives_no_answer(client, mounted, monkeypatch):
    """A value outside the closed scalars, in a column that the tool never uses."""
    good = area(client, RING)
    assert ask(client, good).status_code == 200
    altered(
        monkeypatch,
        mounted[1],
        "layer_zone_geometry",
        lambda rows: one(rows, 0, municipality_code=b"INVENTED"),
    )
    refused_chain(mounted, good)


def test_read_that_nothing_compares_gives_no_answer(client, mounted, monkeypatch):
    """A new read of the tool is refused until its comparison is written."""
    good = area(client, RING)
    present = tool_routes.point_context

    def more(store, area_id, context):
        store.fetch(PACKAGED.lookup("layer_night_lights_months"), {})
        return present(store, area_id, context)

    assert ask(client, good).status_code == 200
    monkeypatch.setattr(tool_routes, "point_context", more)
    refused_chain(mounted, good)


def test_mount_holds_only_rows_that_the_receipt_counts(tmp_path):
    """The rows that a read is compared with are the ones that were loaded."""
    folder = tmp_path / "own"
    with released(folder) as (_app, store, _ledger, _rows):
        path = folder / "load_receipt.json"
        saved = path.read_text(encoding="utf-8")
        told = {}
        for table in (None, *LAYERS, "pub_zone_utility"):
            receipt = json.loads(saved)
            if table is not None:
                receipt["digests"][table] = "ef" * 32
            path.write_text(json.dumps(receipt), encoding="utf-8")
            try:
                MountedRelease(store, folder)
                told[table] = "mounted"
            except ValueError as error:
                told[table] = str(error)
    assert told == {
        None: "mounted",
        **dict.fromkeys((*LAYERS, "pub_zone_utility"), "mount_unverified"),
    }


def test_release_that_holds_the_changed_rows_is_answered(tmp_path):
    """The very rows refused above are answered when they are the release's own."""
    a, b = "INVENTED-zone-a", "INVENTED-zone-b"

    def zones(rows):
        rows = rewritten("zone_code", a, source_id=SOURCE_ID)(rows)
        return without("zone_code", b)(rows)

    def centres(rows):
        rows = rewritten("feature_key", POINT_TIE_N, source_id=ZONE_SOURCE)(rows)
        return without("feature_key", POINT_OUT)(rows)

    changes = {
        "zone": zones,
        "pub_health_centre": centres,
        "pub_rail_plan": without("feature_key", POINT_ST_N),
        "pub_zone_utility": lambda rows: one(rows, 0, value=rows[0]["value"] + 1),
    }
    with released(tmp_path / "changed", tables_with(changes)) as held:
        client = Client(held[0])
        response = ask(client, area(client, RING))
        assert response.status_code == 200
        payload = response.json()["payload"]
        assert [o["source_id"] for o in payload["zone"]["outlines"]] == [SOURCE_ID]
        assert payload["nearest"]["keys"] == [POINT_TIE_N, POINT_TIE_S]
        assert payload["station"]["keys"] == [POINT_ST_S]


@pytest.mark.parametrize(
    ("table", "key"),
    [
        ("zone", "INVENTED-zone-b"),
        ("pub_health_centre", POINT_OUT),
        ("pub_rail_plan", POINT_ST_LINE),
    ],
)
def test_blank_key_of_the_release_itself_gives_no_answer(tmp_path, table, key):
    """Rows that agree with the release are refused too when a key is blank."""
    field = LAYERS[table][1]
    changes = {table: rewritten(field, key, **{field: ""})}
    with released(tmp_path / "blank", tables_with(changes)) as held:
        refused_chain(held, area(Client(held[0]), RING))


OTHERS = st.none() | st.text(max_size=8) | st.sampled_from([SOURCE_ID, ZONE_SOURCE])


@settings(deadline=None)
@given(data=st.data(), table=st.sampled_from(sorted(LAYERS)))
def test_no_changed_value_of_a_row_is_ever_answered(mounted, data, table):
    """Any one field of any one row: a value that is not the row's gives no answer."""
    app, store, ledger, _rows = mounted
    query, _field = LAYERS[table]
    result = store.fetch(PACKAGED.lookup(query), {})
    place = data.draw(st.integers(0, len(result.rows) - 1))
    column = data.draw(st.integers(0, len(result.columns) - 1))
    held = result.rows[place][column]
    others = OTHERS | st.sampled_from([row[column] for row in result.rows])
    value = data.draw(others.filter(lambda drawn: drawn != held))
    good = area(Client(app), RING)
    before = ledger.row_count()
    with pytest.MonkeyPatch.context() as patch:
        altered(
            patch,
            store,
            query,
            lambda rows: one(rows, place, **{result.columns[column]: value}),
        )
        response = ask(Client(app), good)
    assert response.status_code == 500
    refused(response, 500, "INTERNAL")
    # The comparison, or the refusal that the broken field already had.
    assert response.json()["error"]["message_key"] in {
        "chain_refused",
        "duplicate_feature_key",
        "input_type_invalid",
        "operation_failed",
        "period mismatch",
        "source_geometry_invalid",
        "source_missing",
    }
    assert ledger.row_count() == before


# --- One spelling of a place --------------------------------------------------


@pytest.mark.parametrize(
    ("latitude", "longitude", "status"),
    [
        pytest.param("0.000000", "3.500000", "OUT_OF_SCOPE", id="latitude, off"),
        pytest.param("3.500000", "0.000000", "OUT_OF_SCOPE", id="longitude, off"),
        pytest.param("0.000000", "0.500000", "OK", id="latitude, on"),
        pytest.param("0.500000", "0.000000", "OK", id="longitude, on"),
    ],
)
def test_negative_zero_is_no_place(
    client, mounted, monkeypatch, latitude, longitude, status
):
    """Refused before anything is decoded; the plain zero stays what it is."""
    app, store, ledger, _rows = mounted
    if status == "OK":
        plain = area(client, (float(latitude), float(longitude)))
    else:
        plain = swap(swap(area(client, RING), 5, latitude), 6, longitude)
    accepted = ask(client, plain)
    assert accepted.status_code == 200 and accepted.json()["status"] == status
    index = 5 if latitude == "0.000000" else 6
    signed = swap(plain, index, "-0.000000")
    # The other tools keep their present answer to the same spelling.
    other = client.post("/api/tools/make_area", json={"area_id": signed})
    if status == "OK":
        refused(other)
    else:
        assert other.status_code == 200 and other.json()["status"] == status
    reads = []
    fetch = store.fetch

    def counted(query, params):
        reads.append(query.name)
        return fetch(query, params)

    monkeypatch.setattr(store, "fetch", counted)
    decoded = []
    from eii_product.tools import point_context as tool

    decode = tool.decode_area

    def seen(*args):
        decoded.append(len(args))
        return decode(*args)

    monkeypatch.setattr(tool, "decode_area", seen)
    before, sessions = ledger.row_count(), app.state.sessions.count
    response = ask(Client(app), signed)
    assert response.status_code == 422
    refused(response)
    assert response.json()["error"]["message_key"] == "invalid_argument"
    assert (decoded, reads) == ([], [])
    assert (ledger.row_count(), app.state.sessions.count) == (before, sessions)
