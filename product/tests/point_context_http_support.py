"""Invented point-read support; split without changing the cases."""

import re
import shutil
from collections import deque
from collections.abc import Mapping
from contextlib import closing, contextmanager
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from product.tests.public_http_support import Client
from product.tests.test_mounted_release_http import load_cards
from product.tests.test_public_routes_parity import SecondEngineStandIn
from product.tests.test_shapes_http import refused
from product.tests.test_tools_http import CardStore
from public_release_fixture import (
    POINT_CATCH,
    POINT_CENTRES,
    POINT_STATIONS,
    SOURCE_ID,
    ZONE_SOURCE,
    build_fixture,
)
from shapely.geometry import MultiPolygon, box

from eii_product.api.app import create_app
from eii_product.api.area_context import RoutingSource
from eii_product.api.startup import developer_policy
from eii_product.ledger.local import LocalLedger
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.parity import run_parity
from eii_product.store.protocol import QueryResult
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
def released(folder, change=None, wait=True):
    """The mounted application over one invented release, closed at the end."""
    identity = build_fixture(folder, cards=True, point_zones=True, change=change)
    with serving(load_cards(folder, identity), wait) as held:
        yield held


@contextmanager
def serving(loaded, wait=True):
    """The mounted application over a release that is made and loaded."""
    folder, identity, rows = loaded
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
        # The index of the plots is made beside the requests; a test waits for
        # it, so that every answer here is the answer of a finished index.
        if wait:
            app.state.release_mount.plot_index.join()
        yield app, store, ledger, rows


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    """The unchanged release, made and loaded once. Nobody opens this folder:
    each test that needs it for itself gets a copy (``copied``)."""
    folder = tmp_path_factory.mktemp("point-context")
    return load_cards(folder, build_fixture(folder, cards=True, point_zones=True))


@contextmanager
def copied(made, place):
    """A new application over a copy of its own of the unchanged release."""
    folder, identity, rows = made
    shutil.copytree(folder, place)
    with serving((place, identity, deepcopy(rows))) as held:
        yield held


@pytest.fixture(scope="module")
def mounted(made, tmp_path_factory):
    with copied(made, tmp_path_factory.mktemp("point-mounted") / "own") as held:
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


def as_before(body):
    """The answer as it was before the part ``here``: its present slots and
    the Facts that they name. The part and its Facts have tests of their own."""
    here = body["payload"].get("here") or {}
    named = {
        fact_id
        for key, slot in here.items()
        if key != "order"
        for fact_id in slot["fact_ids"]
    }
    return {
        **body,
        "payload": {k: v for k, v in body["payload"].items() if k != "here"},
        "facts": [fact for fact in body["facts"] if fact["fact_id"] not in named],
    }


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


# --- Corrupt data and chains: no outline, each at its own reason --------------


def one(rows, index=0, **values):
    """The same rows with one of them changed."""
    return [
        {**row, **values} if place == index else row for place, row in enumerate(rows)
    ]


# --- P12: the boundary: parity, ledger, failures ------------------------------


def positions(area_id, point=RING):
    """Every text that would give the chosen point away."""
    return ("ma1/", area_id, *area_id.split("/")[5:7], *(str(v) for v in point))


# The units of the Facts that the part ``here`` adds to the answer.
HERE_UNITS = (
    "qar_per_ft2",
    "qar_per_m2",
    "square_metre",
    "calendar_date",
    "published_text",
)


def point_parity(app, store, area_id, payloads, here=None, more=()):
    """The tool on the store and on its stand-in second engine, Facts compared."""
    context = app.state.area_contexts.for_session(app.state.sessions.shapes(None))
    tool = registry.point_context_descriptor(context, payloads, here)
    names = set(tool.queries)
    return run_parity(
        (store, SecondEngineStandIn(store)),
        (tool,),
        tuple(
            case
            for pin in (area_id, *more)
            for case in registry.point_context_parity_cases(pin)
        ),
        Inventory(
            tuple(q for q in PACKAGED.queries if q.name in names),
            PACKAGED.token,
            tuple(q for q in PACKAGED.names if q.name in names),
        ),
        unit_precision=dict.fromkeys(("metres", "count", "ratio", *HERE_UNITS), 0),
        round_fact=lambda value, places: value,
    )


# --- S3-T32: nearest, disk, facts, hero join, committed chain -----------------


def facts_of(body):
    return {fact["fact_id"]: fact for fact in body["facts"]}


def bound(client, body, key):
    """One Fact of an answer and its binding, as the answer and its chain give them."""
    from eii_core.facts import Fact
    from eii_product.api.release import PointBinding

    chain = answered(client.get("/api/facts/" + key + "/lineage"))
    return (
        Fact.model_validate(facts_of(body)[key]),
        PointBinding.model_validate(chain["binding"]),
    )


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


# --- Every read is the verified release, or there is no answer ----------------

ERROR_ID = re.compile(
    "[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}"
)


ZONE_ROWS = ("layer_zone_geometry", "zone_code")


CENTRE_ROWS = ("layer_health_centres", "feature_key")


STATION_ROWS = ("layer_rail_plan", "feature_key")


def refused_chain(held, area_id, reason="chain_refused"):
    """A newcomer gets the one closed reason: no row, no session, nothing named."""
    app, _store, ledger, _rows = held
    rows, sessions = ledger.row_count(), app.state.sessions.count
    newcomer = Client(app)
    response = ask(newcomer, area_id)
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == reason
    refused(response, 500, "INTERNAL")
    assert ledger.row_count() == rows
    assert app.state.sessions.count == sessions
    assert dict(newcomer.cookies) == {}
    named = (*positions(area_id), "INVENTED", "fea-", "src-", "layer_", "pub_")
    # The identifier of the error is drawn at random and can spell the start of
    # a feature key: its form is checked, and the rest of the body is searched.
    error_id = response.json()["error"]["error_id"]
    assert ERROR_ID.fullmatch(error_id)
    told = response.text.replace(error_id, "")
    assert [name for name in named if name in told] == []


def rewritten(field, key, **values):
    """The change of one row, found by its key."""

    def change(rows):
        assert [row[field] for row in rows].count(key) == 1
        return [{**row, **values} if row[field] == key else row for row in rows]

    return change


def without(field, key):
    """The rows without the one row of that key."""

    def change(rows):
        assert [row[field] for row in rows].count(key) == 1
        return [row for row in rows if row[field] != key]

    return change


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


# At NORTH one centre of the first publisher is nearest, and the closed distance
# of 250 holds two centres of that publisher; the count looked at the centres of
# both. At FAR, in zone ``e``, every zone and every winner is of the first
# publisher. APART shares its digits with no row of the release.
NORTH = (0.517625, 0.140625)


FAR = (2.25, 0.140625)


APART = (0.546875, 0.171875)


POINT_GUARD = "fea-d0e5d0e5d0e5d0e5"


def without_ids(value):
    """The same answer without the identifiers that carry a release or a pin."""
    if isinstance(value, dict):
        return {
            key: without_ids(item)
            for key, item in value.items()
            if key not in {"fact_id", "fact_ids", "count_fact_id"}
        }
    if isinstance(value, list):
        return [without_ids(item) for item in value]
    return value


def shown(body):
    """The unit and the value of each Fact, in the order of the answer."""
    return [(fact["unit"], fact["value"]) for fact in body["facts"]]


def second_publisher(rows):
    """The chain of the utility table with a line of the second publisher."""
    (line,) = [row for row in rows if row["lineage_id"] == "lin_pub_zone_utility"]
    return [*rows, {**line, "source_id": ZONE_SOURCE}]


# --- A shape of several parts ---------------------------------------------------


def outline(count):
    """One box, or several boxes that do not touch."""
    boxes = [box(0.2 + part, 0.2, 0.21 + part, 0.21) for part in range(count)]
    return boxes[0] if count == 1 else MultiPolygon(boxes)


OUTLINES = {
    "catchment": ("pub_health_centre", POINT_CATCH, "catchment"),
    "protection zone": ("pub_rail_plan", POINT_GUARD, "protection_zone"),
}


def outlined(name, count):
    """A release whose one row of the second publisher is an outline of that kind."""
    table, key, kind = OUTLINES[name]

    def own(rows):
        return [
            {**row, "source_id": SOURCE_ID} for row in rows if row["feature_key"] != key
        ]

    def with_outline(rows):
        row = {
            **rows[0],
            "feature_key": key,
            "feature_kind": kind,
            "name_en": "INVENTED-" + key,
            "name_ar": None,
            "geometry": outline(count).wkb,
            "source_id": ZONE_SOURCE,
        }
        return [*own(rows), row]

    return {"pub_health_centre": own, "pub_rail_plan": own, table: with_outline}


# --- No electricity rows --------------------------------------------------------

NO_ELECTRICITY = {
    "empty": lambda rows: [],
    "water alone": lambda rows: [{**row, "utility": "water"} for row in rows],
}


# --- The session keeps no position ---------------------------------------------


def everything(*roots):
    """Each text, number and run of bytes that the objects hold, however deep."""
    seen, leaves, queue = set(), [], list(roots)
    while queue:
        value = queue.pop()
        if isinstance(value, (str, bytes, int, float, Decimal)):
            leaves.append(value)
        elif value is None or id(value) in seen or callable(value):
            continue
        elif isinstance(value, Mapping):
            queue.extend([*value.keys(), *value.values()])
        elif isinstance(value, (list, tuple, set, frozenset, deque)):
            queue.extend(value)
        else:
            queue.extend(getattr(value, "__dict__", {}).values())
            names = getattr(type(value), "__slots__", ())
            queue.extend(getattr(value, name, None) for name in names)
        seen.add(id(value))
    return leaves


def kept_for(app):
    """What the mounted release and the session store hold; never the store."""
    mount = app.state.release_mount
    held = [value for name, value in vars(mount).items() if name != "store"]
    return everything(held, app.state.sessions)


def named_in(leaves, area_id, point):
    """The texts and numbers among them that name the chosen place."""
    texts = [
        leaf if isinstance(leaf, str) else leaf.decode("latin-1")
        for leaf in leaves
        if isinstance(leaf, (str, bytes))
    ]
    told = [name for name in positions(area_id, point) if name in "\n".join(texts)]
    numbers = [
        leaf for leaf in leaves if isinstance(leaf, (float, Decimal)) and leaf in point
    ]
    return told, numbers


# --- One Fact of a layer and of a point answer ---------------------------------

HERO = "/api/layers/zone_electricity_growth"
