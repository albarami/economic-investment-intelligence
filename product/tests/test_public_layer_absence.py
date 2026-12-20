"""A sealed omission never becomes a query against an absent public table."""

import hashlib
import json

import pytest
from product.tests.public_layer_render_fixture import seed_contract_rows
from product.tests.test_tools_http import service as service
from pydantic import ValidationError

from eii_product.api import public_layers
from eii_product.api.public_layers import TABLES, read_layer

# Identifier-shaped runs are built, never written out (rule 9).
EIGHT_DIGITS = "1" * 8
ELEVEN_DIGITS = "1" * 11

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


def _digest(body):
    encoded = json.dumps(body, sort_keys=True, ensure_ascii=True).encode()
    return hashlib.sha256(encoded).hexdigest()


@pytest.mark.parametrize("table", ["pub_place", "pub_place_fsq"])
@pytest.mark.parametrize(
    "refused_names,codes",
    [
        (["INVENTED Place " + EIGHT_DIGITS], ["published_text_identifier"]),
        ([" INVENTED Place 2"], ["published_text_form"]),
        (["INVENTED Place ٢"], ["published_text_form"]),
        (
            [
                "INVENTED Place " + EIGHT_DIGITS,
                " INVENTED Place 2",
                "INVENTED Place ٢",
            ],
            ["published_text_identifier", "published_text_form", "published_text_form"],
        ),
    ],
)
def test_place_names_withhold_only_refused_rows(service, table, refused_names, codes):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    original = store.tables[table][0]
    identifier = "place_id" if table == "pub_place" else "fsq_place_id"
    store.tables["pub_place"] = []
    store.tables["pub_place_fsq"] = []
    names = [*refused_names, "INVENTED Control 2"]
    store.tables[table] = [
        {**original, identifier: "INVENTED-place-" + suffix, "name": name}
        for suffix, name in zip(
            [*(str(index) for index in range(len(refused_names))), "control"],
            names,
            strict=True,
        )
    ]
    response = client.get("/api/layers/public_places")
    assert response.status_code == 200, response.text
    body = response.json()
    assert [f["feature_id"] for f in body["payload"]["layers"][0]["features"]] == [
        "public_places:INVENTED-place-control"
    ]
    assert sorted(
        entry["reason_key"] for entry in body["payload"]["withheld"]
    ) == sorted(codes)
    assert all(fact["value"] not in refused_names for fact in body["facts"])
    assert all(name not in response.text for name in refused_names)


@pytest.mark.parametrize(
    "names,codes",
    [
        (["INVENTED Project " + ELEVEN_DIGITS], ["published_text_identifier"]),
        (["INVENTED " + "x" * 200 + " 2"], ["published_text_length"]),
        (
            ["INVENTED Project " + ELEVEN_DIGITS, "INVENTED " + "x" * 200 + " 2"],
            ["published_text_identifier", "published_text_length"],
        ),
    ],
)
def test_project_names_withhold_only_refused_rows(service, names, codes):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    original = store.tables["fdi_projects"][0]
    store.tables["fdi_projects"] = [
        {**original, "project_key": "INVENTED-project-" + suffix, "company": name}
        for suffix, name in zip(
            [*(str(index) for index in range(len(names))), "control"],
            [*names, "INVENTED Control 2"],
            strict=True,
        )
    ]
    response = client.get("/api/layers/fdi_projects")
    assert response.status_code == 200, response.text
    body = response.json()
    assert [f["feature_id"] for f in body["payload"]["layers"][0]["features"]] == [
        "INVENTED-project-control"
    ]
    assert sorted(
        entry["reason_key"] for entry in body["payload"]["withheld"]
    ) == sorted(codes)
    assert all(fact["value"] not in names for fact in body["facts"])
    assert all(name not in response.text for name in names)


@pytest.mark.parametrize(
    "value,refused,code",
    [
        (
            "INVENTED Description " + ELEVEN_DIGITS,
            "INVENTED Description " + ELEVEN_DIGITS,
            "published_text_identifier",
        ),
        (" INVENTED Description 2", " INVENTED Description 2", "published_text_form"),
        (
            "INVENTED Description ٢",
            "INVENTED Description ٢",
            "published_text_form",
        ),
        (
            "INVENTED " * 24 + ELEVEN_DIGITS + " 2",
            "INVENTED " * 24 + ELEVEN_DIGITS + " 2",
            "published_text_length",
        ),
    ],
)
def test_project_field_withholds_only_refused_segment(service, value, refused, code):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    original = store.tables["fdi_projects"][0]
    store.tables["fdi_projects"] = [
        {**original, "project_key": "INVENTED-project-refused", "description": value},
        {**original, "project_key": "INVENTED-project-control"},
    ]
    response = client.get("/api/layers/fdi_projects")
    assert response.status_code == 200, response.text
    body = response.json()
    features = body["payload"]["layers"][0]["features"]
    assert {feature["feature_id"] for feature in features} == {
        "INVENTED-project-refused",
        "INVENTED-project-control",
    }
    assert body["payload"]["withheld"] == [{"reason_key": code}]
    facts = {fact["fact_id"]: fact for fact in body["facts"]}
    assert all(fact["value"] != refused for fact in facts.values())
    assert value not in response.text
    for feature in features:
        for parts in feature["field_segments"].values():
            for part in parts:
                if part["kind"] == "reference":
                    assert part["value"] != refused
                    assert facts[part["recordId"]]["value"] == part["value"]
        if feature["feature_id"] == "INVENTED-project-refused":
            assert "description" not in feature["field_segments"]
            assert "description" not in feature["words"]
        else:
            assert feature["field_segments"]["description"]


@pytest.mark.parametrize(
    "key,table,field",
    [
        ("public_places", "pub_place", "name"),
        ("fdi_projects", "fdi_projects", "company"),
        ("fdi_projects", "fdi_projects", "description"),
    ],
)
def test_other_fact_refusals_still_fail_the_layer(service, key, table, field):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    store.tables[table][0][field] = "INVENTED Refused 2‍"
    with pytest.raises(ValidationError, match="published_text_character") as error:
        read_layer(store, key)
    assert error.value.errors()[0]["ctx"]["error"].args == ("published_text_character",)
    response = client.get("/api/layers/" + key)
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "operation_failed"


@pytest.mark.parametrize(
    "key,expected",
    [
        (
            "public_places",
            "0ebf0d356ff822e45e692851bd56686a4058dd98a6734da6f6f61d57a06fd3ed",
        ),
        (
            "fdi_projects",
            "791cd4fc81d9a925c0608283ada4d254dfa27c4df12d48f5bd1035b6db676dea",
        ),
        (
            "land_prices",
            "9376691d6741de18aa0c541850a002fdc0db0a562fd6f134c74cf0737a7d81ff",
        ),
        (
            "zone_electricity_growth",
            "63aafef4b8d9d0edd150c84ca8e6be54cb41642a22bef6722a654e5f5ef000d2",
        ),
    ],
)
def test_no_refusal_preserves_base_response(service, key, expected):
    """Full response digests captured from unchanged main and its seeded store."""
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    response = client.get("/api/layers/" + key)
    assert response.status_code == 200, response.text
    assert _digest(response.json()) == expected


@pytest.mark.parametrize(
    "field,filter_key",
    [
        ("sector", "sector"),
        ("source_country", "source_country"),
        ("location_text", "stated_location"),
    ],
)
def test_refused_filter_field_leaves_no_orphan(service, field, filter_key):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    original = store.tables["fdi_projects"][0]
    refused = "INVENTED " + field + " " + ELEVEN_DIGITS
    store.tables["fdi_projects"] = [{**original, field: refused}]
    response = client.get("/api/layers/fdi_projects")
    assert response.status_code == 200, response.text
    body = response.json()
    feature = body["payload"]["layers"][0]["features"][0]
    assert body["payload"]["withheld"] == [{"reason_key": "published_text_identifier"}]
    assert field not in feature["field_segments"]
    assert field not in feature["words"]
    assert filter_key not in feature["filter"]
    assert body["payload"]["filter_options"][filter_key] == []
    assert feature["field_segments"]["company"]
    assert refused not in response.text


def test_fdi_secondary_references_survive_field_withholding(service):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    original = store.tables["fdi_projects"][0]
    refused = "INVENTED Description " + ELEVEN_DIGITS
    store.tables["fdi_projects"] = [{**original, "description": refused}]
    response = client.get("/api/layers/fdi_projects")
    assert response.status_code == 200, response.text
    body = response.json()
    registry = {row["source_id"]: row for row in store.tables["source_registry"]}
    for source in body["payload"]["sources"]:
        row = registry[source["sourceId"]]
        assert source["attribution"] == [{"kind": "plain", "text": row["title"]}]
        assert source["publisher"] == [{"kind": "plain", "text": row["publisher"]}]
    assert body["payload"]["credits"]["gatherer"] == [
        {"kind": "plain", "text": "INVENTED-dataset"}
    ]
    assert body["payload"]["credits"]["publisher"] == [
        {"kind": "plain", "text": "INVENTED-publisher"}
    ]
    assert refused not in response.text


def test_other_unit_validation_still_fails_closed(service):
    client, _ledger, store, _calls = service
    store.tables["pub_parcel"][0]["area_m2"] = "INVENTED-not-a-number"
    with pytest.raises(ValidationError, match="number_required"):
        read_layer(store, "parcels")
    response = client.get("/api/layers/parcels")
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "operation_failed"


@pytest.mark.parametrize("seat", ["ordinary", "fdi_field"])
@pytest.mark.parametrize("position", [0, 1, 2])
def test_true_source_error_at_any_position_still_fails(service, seat, position):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    if seat == "ordinary":
        key, table, field = "public_places", "pub_place", "name"
        original = store.tables[table][0]
        store.tables["pub_place_fsq"] = []
        store.tables[table] = [
            {
                **original,
                "place_id": "INVENTED-position-" + str(index),
                "name": "INVENTED Control " + str(index + 2),
            }
            for index in range(3)
        ]
    else:
        key, table, field = "fdi_projects", "fdi_projects", "description"
        original = store.tables[table][0]
        store.tables[table] = [
            {
                **original,
                "project_key": "INVENTED-position-" + str(index),
                "company": "INVENTED Control " + str(index + 2),
                "description": "INVENTED Description " + str(index + 2),
            }
            for index in range(3)
        ]
    store.tables[table][position][field] = "INVENTED Refused 2‍"
    with pytest.raises(ValidationError, match="published_text_character"):
        read_layer(store, key)
    response = client.get("/api/layers/" + key)
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "operation_failed"


def test_area_membership_keeps_otherwise_valid_point(service):
    client, _ledger, store, _calls = service
    store.tables["pub_place"][0]["name"] = "INVENTED Place " + EIGHT_DIGITS
    response = client.get("/api/layers/public_places")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["payload"]["withheld"] == [{"reason_key": "published_text_identifier"}]
    control = body["payload"]["layers"][0]["features"][0]
    lon, lat = control["position"]
    made = client.post(
        "/api/tools/make_area",
        json={"latitude": lat, "longitude": lon, "mode": "distance", "cutoff": 250},
    )
    assert made.status_code == 200, made.text
    envelope = made.json()
    assert envelope["status"] == "OK"
    assert (
        control["feature_id"]
        in envelope["payload"]["point_feature_ids"]["public_places"]
    )


def test_area_membership_other_withholding_still_fails(monkeypatch):
    def refused_read(_store, _key):
        return {
            "payload": {
                "withheld": [{"reason_key": "source_missing"}],
                "layers": [{"features": []}],
            }
        }

    monkeypatch.setattr(public_layers, "read_layer", refused_read)
    with pytest.raises(ValueError, match="source_missing"):
        public_layers.public_point_snapshot(object())
