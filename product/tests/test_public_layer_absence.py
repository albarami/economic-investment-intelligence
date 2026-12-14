"""A sealed omission never becomes a query against an absent public table."""

import pytest
from product.tests.test_tools_http import service as service

from eii_product.api.public_layers import TABLES

CASES = [(key, table) for key, table in TABLES.items()] + [
    ("public_places", "pub_place_fsq"),
    ("land_prices", "district"),
    ("property_prices", "district"),
    ("zone_electricity_growth", "zone"),
    ("fdi_projects", "gazetteer"),
    ("accidents", "zone"),
]


@pytest.mark.parametrize("key,table", CASES)
def test_omitted_table_is_never_queried(service, monkeypatch, key, table):
    client, _ledger, store, _calls = service
    store.tables.pop(table)
    store.tables["release_manifest"] = [
        row for row in store.tables["release_manifest"] if row["table_name"] != table
    ]
    store.tables["fact_lineage"] = [
        row for row in store.tables["fact_lineage"] if row["table_name"] != table
    ]
    queries = []
    original = store.fetch

    def tracked(query, params):
        queries.append(query.name)
        return original(query, params)

    monkeypatch.setattr(store, "fetch", tracked)
    response = client.get("/api/layers/" + key)
    assert response.status_code == 200, response.text
    body = response.json()
    assert queries[0] == "public_release_manifest"
    if key == "public_places":
        assert body["status"] == "ok"
        assert body["payload"]["layers"][0]["features"]
    elif key == "fdi_projects" and table == "gazetteer":
        assert body["status"] == "ok"
        assert body["payload"]["gazetteer_points"] == []
    else:
        assert body["status"] == "NO_DATA"
        assert body["payload"]["layers"][0]["features"] == []


@pytest.mark.parametrize("key,table", CASES)
def test_declared_missing_table_still_refuses(service, key, table):
    client, _ledger, store, _calls = service
    store.tables.pop(table)
    response = client.get("/api/layers/" + key)
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "input_key_missing"
