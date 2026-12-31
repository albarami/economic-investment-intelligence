"""S3-T12 box 13. Test the credits of individual released keys on a real mount."""

from dataclasses import replace
from datetime import date
from string import ascii_uppercase

import public_release_fixture as fixture
import pytest
from product.tests.test_mounted_credit import (
    ADDRESS,
    ADDRESS_URL,
    FIELDS,
    QUERY,
    projections,
)
from product.tests.test_mounted_release_http import load_cards
from product.tests.test_mounted_release_http import mounted as mounted

FAMILIES = (
    ("pub_night_lights", "night_lights", "ntl_blackmarble/2024-01"),
    ("pub_place_fsq", "public_places", "places_fsq/copy"),
)
CONTRIBUTORS = (
    ("pub_address_point", "address_points", ADDRESS),
    ("pub_parcel", "parcels", "gis_parcels"),
    ("pub_zoning", "zoning", "gis_zoning"),
    ("pub_rail_plan", "rail_plan", "gis_rail"),
    ("pub_health_centre", "health_centres", "gis_phcc"),
    ("pub_poi_comm", "commercial_points", "gis_poi_comm"),
    ("pub_land_price", "land_prices", "gis_land_price"),
    *FAMILIES,
)


def _credits():
    """Hold both keys so an unknown-source refusal cannot satisfy P4."""
    keys = [key for _, _, key in CONTRIBUTORS]
    keys.extend(child.split("/")[0] for _, _, child in FAMILIES)
    for day, key in enumerate(keys, 1):
        source = dict(
            fixture._source_record(),
            source_id=key,
            title=f"INVENTED dataset {key}",
            publisher=f"INVENTED publisher {ascii_uppercase[day - 1]}",
            licence_basis="owner_decision",
            url=ADDRESS_URL if key == ADDRESS else fixture.SOURCE_URL,
            retrieved_on=date(2025, 3, day).isoformat(),
            sha256=f"e{day:x}" * 32,
        )
        yield (
            source,
            dict(
                source,
                retrieved_on=date.fromisoformat(source["retrieved_on"]),
                terms_words=f"INVENTED terms for {key}",
                terms_read_on=date(2025, 2, day).isoformat(),
            ),
        )


def _rows(table, bindings, registry):
    rows = table.rows
    if table.name == "source_registry":
        return tuple(r for r in rows if r["source_id"] not in registry) + tuple(
            {**rows[0], **source} for source in registry.values()
        )
    if table.name == "fact_lineage":
        # One shared lineage per table, with two independently credited sources.
        return tuple(
            dict(row, source_id=key)
            for row in rows
            for key in (
                (bindings[row["table_name"]], fixture.SOURCE_ID)
                if row["table_name"] in bindings
                else (row["source_id"],)
            )
        )
    if table.name == "pub_place":
        # Isolate the copy so the layer's first fact really belongs to it.
        return ()
    if table.name not in bindings:
        return rows
    values = {"source_id": bindings[table.name]}
    if table.name == "pub_place_fsq":
        values["date_closed"] = None  # the shared row is closed, so not shown
    if table.name == "pub_address_point":
        values.update(
            feature_key="fea-invented-address",
            building_subtype=None,
            **{key + "_number": value for key, value in QUERY.items()},
        )
    if table.name == "pub_night_lights":
        values["period"] = "2024-01"
        rows = rows[:1]
    return tuple(dict(row, **values) for row in rows)


@pytest.fixture(scope="module")
def parent_table(request):
    """The controls cite children. Each P4 parameter changes one table only."""
    return getattr(request, "param", None)


@pytest.fixture(scope="module")
def loaded(tmp_path_factory, parent_table):
    folder = tmp_path_factory.mktemp("layer-credit")
    bindings = {table: key for table, _, key in CONTRIBUTORS}
    if parent_table:
        bindings[parent_table] = bindings[parent_table].split("/")[0]
    sources = {s["source_id"]: s for s in fixture._cards_sources()}
    registry = {}
    for source, row in _credits():
        sources[source["source_id"]] = source
        registry[row["source_id"]] = row
    tables = [
        replace(table, rows=_rows(table, bindings, registry))
        for table in fixture._cards_tables()
    ]
    identity = fixture.write_public_only(
        folder, fixture._scalars(), tuple(sources.values()), tables
    )
    return load_cards(folder, identity)


@pytest.mark.parametrize("table,layer,key", CONTRIBUTORS)
@pytest.mark.parametrize("view", ["layer", "lineage"])
def test_each_contributor_keeps_its_credit(mounted, table, layer, key, view):
    client, _, rows = mounted
    assert {row["source_id"] for row in rows[table]} == {key}
    sources = projections(client, layer)[view]
    assert sorted(s["sourceId"] for s in sources) == sorted([key, fixture.SOURCE_ID])
    registry = {r["source_id"]: r for r in rows["source_registry"]}
    for column in ("publisher", *FIELDS.values(), "retrieved_on"):
        assert registry[key][column] != registry[fixture.SOURCE_ID][column]
    for source in sources:
        held = registry[source["sourceId"]]
        publisher = held["publisher"]
        if view == "layer":
            publisher = [{"kind": "plain", "text": publisher}]
        assert source["publisher"] == publisher
        for field, column in FIELDS.items():
            assert source[field] == held[column], field
        assert source["retrievalDate"] == held["retrieved_on"].isoformat()


@pytest.mark.parametrize(
    "parent_table,layer,child", FAMILIES, indirect=["parent_table"]
)
def test_p4_parent_cannot_replace_child(mounted, parent_table, layer, child):
    client, _, rows = mounted
    parent = child.split("/")[0]
    assert {parent, child} <= {r["source_id"] for r in rows["source_registry"]}
    assert {r["source_id"] for r in rows[parent_table]} == {parent}
    assert {
        r["source_id"] for r in rows["fact_lineage"] if r["table_name"] == parent_table
    } == {parent, fixture.SOURCE_ID}

    response = client.get("/api/layers/" + layer)
    assert response.status_code == 200
    body = response.json()
    payload = body["payload"]
    if body["facts"]:
        fact_id = body["facts"][0]["fact_id"]
        lineage = client.get(f"/api/facts/{fact_id}/lineage")
        assert lineage.status_code == 200
        chain = lineage.json()
        assert chain["lineage"]["tableName"] == parent_table
        layer_ids = [s["sourceId"] for s in payload["sources"]]
        lineage_ids = [s["sourceId"] for s in chain["sources"]]
        assert parent not in layer_ids + lineage_ids, (
            f"{child} held, layer HTTP {response.status_code} {body['status']} "
            f"{layer_ids}, lineage HTTP {lineage.status_code} {lineage_ids}"
        )
    assert payload.get("withheld") == [{"reason_key": "chain_refused"}]
    assert body["status"] == "NO_DATA"
    assert body["facts"] == payload["layers"][0]["features"] == payload["sources"] == []
