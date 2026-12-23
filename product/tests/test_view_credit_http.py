"""Visible credit of resolve and make_area on an invented mounted release."""

from decimal import Decimal
from pathlib import Path

import pytest
from product.tests.public_http_support import Client
from product.tests.test_mounted_release_http import load_cards
from product.tests.test_resolve_http import ResolveStore, request
from product.tests.test_shapes_http import polygon
from public_release_fixture import build_fixture

from eii_product.api.app import create_app
from eii_product.api.area_context import RoutingSource
from eii_product.api.release import MountedRelease
from eii_product.api.startup import developer_policy
from eii_product.ledger.local import LocalLedger
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.protocol import QueryResult
from eii_product.store.registry import PACKAGED

# Literals of the invented fixture, independent of the projection under test.
GAZETTEER_SOURCE = {
    "sourceId": "gis_landmarks",
    "kind": "public_dataset",
    "inputClass": "public",
    "publisher": "INVENTED gazetteer publisher",
    "datasetOrPage": "INVENTED gazetteer dataset",
    "licenceOrTerms": "INVENTED-licence",
    "licenceBasis": "portal_terms",
    "termsWords": "INVENTED gazetteer terms",
    "termsReadOn": "2025-03-11",
    "retrievalDate": "2026-01-02",
    "sha256": "ab" * 32,
}
SPINE_SOURCE = {
    "sourceId": "src-activity-spine",
    "kind": "public_dataset",
    "inputClass": "public",
    "publisher": "INVENTED spine publisher",
    "datasetOrPage": "INVENTED spine dataset",
    "licenceOrTerms": "INVENTED-licence",
    "licenceBasis": "owner_decision",
    "termsWords": "INVENTED spine terms",
    "termsReadOn": "pending",
    "retrievalDate": "2026-01-02",
    "sha256": "ab" * 32,
}
ROADS_SOURCE = {
    "sourceId": "roads_osm",
    "kind": "public_dataset",
    "inputClass": "public",
    "publisher": "INVENTED roads publisher",
    "datasetOrPage": "INVENTED roads dataset",
    "licenceOrTerms": "INVENTED-licence",
    "licenceBasis": "dataset",
    "termsWords": "INVENTED roads terms",
    "termsReadOn": "2024-08-19",
    "retrievalDate": "2026-01-02",
    "sha256": "ab" * 32,
}
SOURCE_KEYS = {
    "sourceId",
    "kind",
    "inputClass",
    "publisher",
    "datasetOrPage",
    "licenceOrTerms",
    "licenceBasis",
    "termsWords",
    "termsReadOn",
    "retrievalDate",
    "sha256",
}


def _route(mode, minutes, lat, lon):
    del mode, minutes
    span = Decimal(".01")
    return (
        (lat - span, lon - span),
        (lat - span, lon + span),
        (lat + span, lon + span),
        (lat + span, lon - span),
        (lat - span, lon - span),
    )


def _mount_app(tmp_path, folder):
    identity = build_fixture(folder, cards=True, resolver=True, scan_places=True)
    loaded = load_cards(folder, identity)
    folder, identity, rows = loaded
    store = EmbeddedStore(folder / "release.duckdb", identity, PACKAGED)
    ledger = LocalLedger(tmp_path / "ledger.sqlite")
    app = create_app(
        Path("product/tests/fixtures/tiles"),
        store=store,
        ledger=ledger,
        fc_setting_reader=lambda: None,
        release_dir=folder,
        startup_policy=developer_policy(folder),
        routing=RoutingSource.from_call(_route),
    )
    return Client(app), store, rows, ledger


@pytest.fixture
def mounted(tmp_path):
    folder = tmp_path / "release"
    folder.mkdir()
    client, store, rows, ledger = _mount_app(tmp_path, folder)
    yield client, store, rows
    ledger.close()
    store.close()


@pytest.fixture
def bare(tmp_path):
    store = ResolveStore()
    ledger = LocalLedger(tmp_path / "ledger.sqlite")
    app = create_app(
        Path("product/tests/fixtures/tiles"),
        store=store,
        ledger=ledger,
        key_reader=lambda: None,
        offline_reader=lambda: True,
        fc_setting_reader=lambda: None,
        routing=RoutingSource.from_call(_route),
    )
    yield Client(app)
    ledger.close()


def _ok(response):
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "OK"
    return body["payload"]


def test_resolve_candidates_carry_their_own_source_and_registry_records(mounted):
    client, _store, _rows = mounted
    payload = _ok(
        client.post("/api/tools/resolve", json=request("INVENTED-pair", kind="place"))
    )
    assert set(payload) == {"candidates", "sources"}
    candidates = payload["candidates"]
    assert [item["key"] for item in candidates] == [
        "INVENTED-landmark-a",
        "district:INVENTED-null",
    ]
    assert candidates[0]["source_id"] == "gis_landmarks"
    assert candidates[1]["source_id"] == "src-activity-spine"
    assert payload["sources"] == [GAZETTEER_SOURCE, SPINE_SOURCE]
    for record in payload["sources"]:
        assert set(record) == SOURCE_KEYS
        assert record["termsReadOn"] != record["retrievalDate"]
    assert payload["sources"][1]["termsReadOn"] == "pending"


def test_resolve_place_credit_is_the_gazetteer_row_not_the_retrieval_date(mounted):
    client, _store, _rows = mounted
    payload = _ok(client.post("/api/tools/resolve", json=request()))
    candidate = payload["candidates"][0]
    assert candidate["source_id"] == "gis_landmarks"
    assert payload["sources"] == [GAZETTEER_SOURCE]
    assert payload["sources"][0]["termsReadOn"] == "2025-03-11"
    assert payload["sources"][0]["retrievalDate"] == "2026-01-02"


def test_resolve_activity_credit_is_the_spine_row(mounted):
    client, _store, _rows = mounted
    payload = _ok(
        client.post(
            "/api/tools/resolve", json=request("INVENTED-Craft", kind="activity")
        )
    )
    assert payload["candidates"][0]["source_id"] == "src-activity-spine"
    assert payload["sources"] == [SPINE_SOURCE]
    assert payload["sources"][0]["termsReadOn"] == "pending"


def test_bare_resolve_without_a_mount_returns_empty_sources(bare):
    payload = _ok(bare.post("/api/tools/resolve", json=request()))
    assert payload["candidates"][0]["source_id"] == "gis_landmarks"
    assert payload["sources"] == []


def test_missing_registry_row_refuses_resolve(tmp_path, monkeypatch):
    original = MountedRelease.__init__

    def stripped(self, *args, **kwargs):
        original(self, *args, **kwargs)
        self.rows["source_registry"] = [
            row
            for row in self.rows["source_registry"]
            if row["source_id"] != "gis_landmarks"
        ]

    monkeypatch.setattr(MountedRelease, "__init__", stripped)
    folder = tmp_path / "release"
    folder.mkdir()
    client, store, _rows, ledger = _mount_app(tmp_path, folder)
    try:
        response = client.post("/api/tools/resolve", json=request())
        assert response.status_code == 500
        assert response.json()["error"]["message_key"] == "chain_refused"
    finally:
        ledger.close()
        store.close()


def test_empty_candidate_source_id_refuses_resolve(mounted, monkeypatch):
    client, store, _rows = mounted
    original = store.fetch

    def emptied(query, params):
        result = original(query, params)
        name = getattr(query, "name", None)
        if name != "resolve_gazetteer" or "source_id" not in result.columns:
            return result
        index = result.columns.index("source_id")
        rows = tuple(
            tuple("" if i == index else value for i, value in enumerate(row))
            for row in result.rows
        )
        return QueryResult(result.columns, rows)

    monkeypatch.setattr(store, "fetch", emptied)
    response = client.post("/api/tools/resolve", json=request())
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "chain_refused"


def test_drive_and_walk_areas_carry_roads_osm(mounted):
    client, _store, _rows = mounted
    pin = {"latitude": 1.0, "longitude": 1.0}
    drive = _ok(
        client.post("/api/tools/make_area", json={**pin, "mode": "drive", "cutoff": 10})
    )
    walk = _ok(
        client.post("/api/tools/make_area", json={**pin, "mode": "walk", "cutoff": 5})
    )
    named = _ok(
        client.post(
            "/api/tools/make_area",
            json={"place_key": "INVENTED-landmark-a", "mode": "drive", "cutoff": 10},
        )
    )
    again = _ok(client.post("/api/tools/make_area", json={"area_id": drive["area_id"]}))
    for payload in (drive, walk, named, again):
        assert payload["sources"] == [ROADS_SOURCE]
        assert (
            payload["sources"][0]["termsReadOn"]
            != payload["sources"][0]["retrievalDate"]
        )
    assert again["area_id"] == drive["area_id"]
    assert again["record"] == drive["record"]


def test_distance_and_drawn_areas_have_empty_sources(mounted):
    client, _store, _rows = mounted
    circle = _ok(
        client.post(
            "/api/tools/make_area",
            json={
                "latitude": 1.0,
                "longitude": 1.0,
                "mode": "distance",
                "cutoff": 250,
            },
        )
    )
    shape = client.post("/api/areas/shapes", json=polygon()).json()["shape_id"]
    drawn = _ok(client.post("/api/tools/make_area", json={"shape_id": shape}))
    assert circle["sources"] == []
    assert drawn["sources"] == []
    assert circle["record"]["shape"] == "radius"
    assert drawn["record"]["shape"] == "polygon"


def test_missing_roads_row_refuses_drive_area(tmp_path, monkeypatch):
    original = MountedRelease.__init__

    def stripped(self, *args, **kwargs):
        original(self, *args, **kwargs)
        self.rows["source_registry"] = [
            row
            for row in self.rows["source_registry"]
            if row["source_id"] != "roads_osm"
        ]

    monkeypatch.setattr(MountedRelease, "__init__", stripped)
    folder = tmp_path / "release"
    folder.mkdir()
    client, store, _rows, ledger = _mount_app(tmp_path, folder)
    try:
        response = client.post(
            "/api/tools/make_area",
            json={"latitude": 1.0, "longitude": 1.0, "mode": "drive", "cutoff": 10},
        )
        assert response.status_code == 500
        assert response.json()["error"]["message_key"] == "chain_refused"
    finally:
        ledger.close()
        store.close()
