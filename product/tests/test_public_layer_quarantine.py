"""Projection-only omission at the Public layer serving boundary."""

from __future__ import annotations

import pytest
from product.tests.public_layer_render_fixture import seed_contract_rows
from product.tests.test_tools_http import service as service
from pydantic import ValidationError

from eii_product.api.public_layers import read_layer


def read_or_none(store, key):
    try:
        return read_layer(store, key)
    except ValidationError:
        return None


@pytest.mark.parametrize(
    "key,table,identifier,column,value,feature_prefix",
    [
        (
            "public_places",
            "pub_place",
            "place_id",
            "name",
            "SYN Place 2A\u0661B",
            "public_places:",
        ),
        (
            "public_places",
            "pub_place_fsq",
            "fsq_place_id",
            "name",
            "SYN FSQ 2A\u200fB",
            "public_places:",
        ),
        (
            "landmarks",
            "gazetteer",
            "place_key",
            "name_en",
            "SYN Landmark 2A\tB",
            "landmarks:",
        ),
    ],
)
def test_quarantined_primary_omits_only_its_feature_without_a_withheld_entry(
    service, key, table, identifier, column, value, feature_prefix
):
    _client, _ledger, store, _calls = service
    seed_contract_rows(store)
    original = dict(store.tables[table][0])
    control_id = "SYN-clean"
    control = {
        **original,
        identifier: control_id,
        column: "SYN Control 2",
        "kind": "landmark",
    }
    if key == "public_places":
        store.tables["pub_place"] = []
        store.tables["pub_place_fsq"] = []
    store.tables[table] = [control]
    clean = read_layer(store, key)
    clean_withheld = clean["payload"].get("withheld", [])
    assert [
        feature["feature_id"] for feature in clean["payload"]["layers"][0]["features"]
    ] == [feature_prefix + control_id]

    quarantined = {
        **original,
        identifier: "SYN-quarantined",
        column: value,
        "kind": "landmark",
    }
    store.tables[table] = [quarantined, control]
    body = read_or_none(store, key)
    assert body is not None, "the admitted primary still raises during serving"
    features = body["payload"]["layers"][0]["features"]
    assert [feature["feature_id"] for feature in features] == [
        feature_prefix + control_id
    ]
    assert body["payload"].get("withheld", []) == clean_withheld
    assert "quarantine" not in body["payload"]
    assert all("quarantine" not in feature for feature in features)
    assert value not in str(body)

    control[column] = "SYN Hard 2A\u200dB"
    store.tables[table] = [control]
    with pytest.raises(ValidationError, match="published_text_character"):
        read_layer(store, key)


def test_quarantined_description_omits_only_that_field_and_keeps_the_project(service):
    _client, _ledger, store, _calls = service
    seed_contract_rows(store)
    original = dict(store.tables["fdi_projects"][0])
    row = {
        **original,
        "project_key": "SYN-project-a",
        "company": "SYN Company 2",
        "description": "SYN Description 2",
        "sector": " INVENTED Sector 2",
    }
    store.tables["fdi_projects"] = [row]
    clean = read_layer(store, "fdi_projects")
    clean_withheld = clean["payload"].get("withheld", [])
    assert clean_withheld == [{"reason_key": "published_text_form"}]

    row["description"] = "SYN Description 2A\u00adB"
    body = read_or_none(store, "fdi_projects")
    assert body is not None, "the quarantined description dropped the FDI project"
    features = body["payload"]["layers"][0]["features"]
    assert len(features) == 1
    feature = features[0]
    assert feature["feature_id"] == "SYN-project-a"
    assert "description" not in feature["field_segments"]
    assert "description" not in feature["words"]
    assert feature["field_segments"]["company"]
    assert "sector" not in feature["field_segments"]
    assert body["payload"].get("withheld", []) == clean_withheld
    assert "quarantine" not in body["payload"]

    row["description"] = "SYN Description 2A\u2028B"
    with pytest.raises(ValidationError, match="published_text_character"):
        read_layer(store, "fdi_projects")
    row["description"] = "SYN Description 2"
    row["company"] = "SYN Company 2A\u00adB"
    with pytest.raises(ValidationError, match="published_text_character"):
        read_layer(store, "fdi_projects")
