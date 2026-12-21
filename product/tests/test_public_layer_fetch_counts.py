"""Per-request reuse of the two packaged chain lookups, with every fact check kept."""

from __future__ import annotations

import pytest
from product.tests.public_layer_render_fixture import seed_contract_rows
from product.tests.test_tools_http import service as service

from eii_product.api.public_layers import (
    TABLES,
    LayerRead,
    _fdi_dashboard_url,
    ordinary,
)

ELEVEN_DIGITS = "1" * 11
N_ROWS = 4
LAYER_KEYS = (
    "commercial_points",
    "landmarks",
    "fdi_projects",
    "public_places",
    "health_centres",
    "rail_plan",
)
ID_FIELD = {
    "commercial_points": "feature_key",
    "landmarks": "place_key",
    "fdi_projects": "project_key",
    "public_places": "place_id",
    "health_centres": "feature_key",
    "rail_plan": "feature_key",
}
VALUE_FIELD = {
    "commercial_points": "name",
    "landmarks": "name_en",
    "fdi_projects": "company",
    "public_places": "name",
    "health_centres": "name_en",
    "rail_plan": "name_en",
}
DISTINCT_TABLES = {
    "commercial_points": 1,
    "landmarks": 1,
    "fdi_projects": 1,
    "public_places": 2,
    "health_centres": 1,
    "rail_plan": 1,
}


def _count_fetches(store, monkeypatch):
    names: list[str] = []
    original = store.fetch

    def tracked(query, params):
        names.append(query.name)
        return original(query, params)

    monkeypatch.setattr(store, "fetch", tracked)
    return names


def _shape_value(with_decimal: bool) -> str:
    return "INVENTED Name 2" if with_decimal else "INVENTED Name"


def _row_id(key: str, index: int) -> str:
    suffix = chr(ord("a") + index)
    if key == "fdi_projects":
        return "fdi_invented" + suffix + "abcdef"
    if key == "landmarks":
        return "INVENTED-landmark-" + suffix
    if key == "public_places":
        return "INVENTED-place-" + suffix
    if key == "commercial_points":
        return "fea-poiinvent" + suffix + "abcd"
    return "fea-invented" + suffix + "abcd"


def _clone_rows(template: dict, key: str, count: int, with_decimal: bool) -> list[dict]:
    identifier = ID_FIELD[key]
    value_field = VALUE_FIELD[key]
    rows = []
    for index in range(count):
        row = dict(template)
        row[identifier] = _row_id(key, index)
        if value_field in row:
            row[value_field] = _shape_value(with_decimal)
        elif "name" in row:
            row["name"] = _shape_value(with_decimal)
        elif "name_en" in row:
            row["name_en"] = _shape_value(with_decimal)
        rows.append(row)
    return rows


def _hold_layer(store, key: str, count: int, with_decimal: bool) -> None:
    table = TABLES[key]
    template = dict(store.tables[table][0])
    store.tables[table] = _clone_rows(template, key, count, with_decimal)
    if key == "public_places":
        fsq = dict(store.tables["pub_place_fsq"][0])
        held = []
        for index in range(count):
            row = dict(fsq)
            row["fsq_place_id"] = "INVENTED-fsq-" + chr(ord("a") + index)
            row["name"] = _shape_value(with_decimal)
            held.append(row)
        store.tables["pub_place_fsq"] = held
    if key == "fdi_projects":
        for row in store.tables[table]:
            row["announced"] = "2025-03-04"
            row["capex_unit"] = "Mn USD"
            row["capex_currency"] = "USD"
            row["description"] = "INVENTED Description 2"


def _lookup_counts(names: list[str]) -> tuple[int, int]:
    return names.count("public_lineage_for_table"), names.count("sector_facts_sources")


@pytest.mark.parametrize("key", LAYER_KEYS)
@pytest.mark.parametrize("with_decimal", [True, False])
def test_chain_lookups_stay_constant_from_one_row_to_n(
    service, monkeypatch, key, with_decimal
):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    target = DISTINCT_TABLES[key]
    measured = {}
    for count in (1, N_ROWS):
        _hold_layer(store, key, count, with_decimal)
        names = _count_fetches(store, monkeypatch)
        response = client.get("/api/layers/" + key)
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["payload"]["layers"][0]["features"]
        measured[count] = _lookup_counts(names)
    lineage_one, sources_one = measured[1]
    lineage_n, sources_n = measured[N_ROWS]
    # Target: both lookup counts stay at the distinct-table count.
    # Base red2 (run-red2.log): decimal True commercial/landmarks/health/rail
    # lineage and sources 1=1 N=4; public_places 1=2 N=8; fdi 1=53 N=197.
    # decimal False commercial/landmarks/health/rail 1=2 N=8; public_places
    # 1=4 N=16; fdi 1=53 N=197.
    assert (lineage_one, lineage_n, sources_one, sources_n) == (
        target,
        target,
        target,
        target,
    ), (
        f"{key} decimal={with_decimal} lineage 1={lineage_one} N={lineage_n} "
        f"sources 1={sources_one} N={sources_n} target={target}"
    )


def test_fdi_known_field_kinds_keep_one_chain_pair(service, monkeypatch):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    _hold_layer(store, "fdi_projects", 1, True)
    row = store.tables["fdi_projects"][0]
    assert row["announced"]
    assert row["capex_value"] is not None
    assert row["jobs"] is not None
    assert row["lng"] is not None
    assert row["lat"] is not None
    names = _count_fetches(store, monkeypatch)
    response = client.get("/api/layers/fdi_projects")
    assert response.status_code == 200, response.text
    feature = response.json()["payload"]["layers"][0]["features"][0]
    kinds = [
        part["kind"] for parts in feature["field_segments"].values() for part in parts
    ]
    assert "reference" in kinds
    lineage, sources = _lookup_counts(names)
    assert lineage == 1, f"fdi lineage count={lineage} target=1"
    assert sources == 1, f"fdi sources count={sources} target=1"


def test_broken_chain_withholds_every_fact_of_the_table(service):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    _hold_layer(store, "commercial_points", 3, True)
    store.tables["fact_lineage"] = [
        row
        for row in store.tables["fact_lineage"]
        if row["table_name"] != "pub_poi_comm"
    ]
    response = client.get("/api/layers/commercial_points")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["facts"] == []
    assert body["payload"]["layers"][0]["features"] == []
    withheld = body["payload"]["withheld"]
    assert len(withheld) == 3
    assert withheld == [{"reason_key": "missing_input"}] * 3


def test_nondecimal_retrieval_date_reraises_missing_lineage(service):
    _client, _ledger, store, _calls = service
    seed_contract_rows(store)
    _hold_layer(store, "commercial_points", 1, False)
    store.tables["fact_lineage"] = [
        row
        for row in store.tables["fact_lineage"]
        if row["table_name"] != "pub_poi_comm"
    ]
    ctx = LayerRead(store, "commercial_points")
    with pytest.raises(ValueError, match=r"^missing_input$"):
        ordinary(ctx)


def test_missing_credit_still_refuses(service):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    _hold_layer(store, "commercial_points", 2, True)
    source_id = store.tables["pub_poi_comm"][0]["source_id"]
    store.tables["source_registry"] = [
        {**row, "licence_basis": ""} if row["source_id"] == source_id else row
        for row in store.tables["source_registry"]
    ]
    response = client.get("/api/layers/commercial_points")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["facts"] == []
    assert body["payload"]["withheld"] == [{"reason_key": "chain_refused"}] * 2


def test_foreign_source_id_refuses_that_row_only(service):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    _hold_layer(store, "commercial_points", 2, True)
    store.tables["pub_poi_comm"][1]["source_id"] = "INVENTED-unregistered-source"
    response = client.get("/api/layers/commercial_points")
    assert response.status_code == 200, response.text
    body = response.json()
    features = body["payload"]["layers"][0]["features"]
    assert [feature["feature_id"] for feature in features] == [
        "commercial_points:fea-poiinventaabcd"
    ]
    assert body["payload"]["withheld"] == [{"reason_key": "source_missing"}]


def test_fdi_published_text_field_withholds_the_segment_only(service):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    original = store.tables["fdi_projects"][0]
    refused = "INVENTED Description " + ELEVEN_DIGITS
    store.tables["fdi_projects"] = [
        {**original, "project_key": "INVENTED-project-refused", "description": refused},
        {**original, "project_key": "INVENTED-project-control"},
    ]
    response = client.get("/api/layers/fdi_projects")
    assert response.status_code == 200, response.text
    body = response.json()
    features = {
        feature["feature_id"]: feature
        for feature in body["payload"]["layers"][0]["features"]
    }
    assert set(features) == {"INVENTED-project-refused", "INVENTED-project-control"}
    assert body["payload"]["withheld"] == [{"reason_key": "published_text_identifier"}]
    assert "description" not in features["INVENTED-project-refused"]["field_segments"]
    assert features["INVENTED-project-control"]["field_segments"]["description"]
    assert refused not in response.text


def test_fdi_dashboard_url_reraises_refused_chain(service):
    _client, _ledger, store, _calls = service
    seed_contract_rows(store)
    store.tables["fact_lineage"] = [
        row
        for row in store.tables["fact_lineage"]
        if row["table_name"] != "fdi_projects"
    ]
    ctx = LayerRead(store, "fdi_projects")
    with pytest.raises(ValueError, match=r"^missing_input$"):
        _fdi_dashboard_url(ctx)


def test_chain_is_not_reused_across_requests(service):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    _hold_layer(store, "commercial_points", 2, True)
    first = client.get("/api/layers/commercial_points")
    assert first.status_code == 200, first.text
    assert first.json()["payload"]["layers"][0]["features"]
    store.tables["fact_lineage"] = [
        row
        for row in store.tables["fact_lineage"]
        if row["table_name"] != "pub_poi_comm"
    ]
    second = client.get("/api/layers/commercial_points")
    assert second.status_code == 200, second.text
    body = second.json()
    assert body["facts"] == []
    assert body["payload"]["layers"][0]["features"] == []
    assert body["payload"]["withheld"] == [{"reason_key": "missing_input"}] * 2
