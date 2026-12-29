"""A sealed omission never becomes a query against an absent public table."""

import hashlib
import json
from decimal import Decimal

import pytest
from product.tests.public_layer_render_fixture import seed_contract_rows
from product.tests.test_tools_http import service as service
from pydantic import ValidationError

from eii_product.api import public_layers
from eii_product.api.public_layers import TABLES, read_layer
from eii_product.store.protocol import QueryResult

# Identifier-shaped runs are built, never written out (rule 9).
EIGHT_DIGITS = "1" * 8
ELEVEN_DIGITS = "1" * 11

CASES = [(key, table) for key, table in TABLES.items()] + [
    ("public_places", "pub_place_fsq"),
    ("land_prices", "district"),
    ("property_prices", "district"),
    ("property_prices", "pub_property_resi"),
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
    elif key == "property_prices" and table != "district":
        assert body["status"] == "ok"
        remaining = (
            "property_sales"
            if table == "pub_property_resi"
            else "residential_unit_sales"
        )
        assert {f["series"] for f in body["payload"]["layers"][0]["features"]} == {
            remaining
        }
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
        (["INVENTED " + "x" * 200 + " 2"], ["published_text_length"]),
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
            # Includes the guide gaps and the paired ft2/m2 facts of S3-T10.
            # test_land_missing_uses_once_per_district also pins the complete
            # old response without this one list, rebuilt from these facts.
            "land_prices",
            "1a4b782826261533dc6456712a22d238400c4d40b762a4e4529a4f4e26383ca7",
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
    body = response.json()
    if key == "land_prices":
        from product.tests.test_public_layers_http import check_extra_guide_use

        check_extra_guide_use(body)
        # Check the additions before comparing every pre-range field to main.
        payload = body["payload"]
        assert payload.pop("withheld", []) == [{"reason_key": "no_class_for_use"}]
        for zone in payload["layers"][0]["not_ranked"]:
            code = zone.pop("district_code", None)
            assert code and zone["feature_id"] == code + ":invented_residential"
            zone["feature_id"] = code
            assert zone.pop("use_states", []) == [
                {
                    "use_category": "invented_residential",
                    "reason_key": "no_price_for_this_use",
                }
            ]
    assert _digest(body) == expected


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


def _serialized(response):
    return json.dumps(response.json(), sort_keys=True, ensure_ascii=True)


def _digit_runs(text):
    runs = []
    current = ""
    for char in text:
        if char in "0123456789":
            current += char
            continue
        if len(current) in {8, 11}:
            runs.append(current)
        current = ""
    if len(current) in {8, 11}:
        runs.append(current)
    return runs


def _assert_key_absent(response, key):
    encoded = _serialized(response)
    assert key not in encoded
    assert key not in response.text
    for run in _digit_runs(key):
        assert run not in encoded
        assert run not in response.text


def _has_long_digit_run(text):
    current = 0
    for char in text:
        if char in "0123456789":
            current += 1
            if current >= 6:
                return True
        else:
            current = 0
    return False


def _feature_by_company(body, company):
    for feature in body["payload"]["layers"][0]["features"]:
        words = feature.get("words") or {}
        if words.get("company") == company:
            return feature
        for part in feature.get("field_segments", {}).get("company", []):
            if part.get("text") == company or part.get("value") == company:
                return feature
    raise AssertionError(company)


@pytest.mark.parametrize(
    "project_key,code",
    [
        ("INVENTED-project-" + EIGHT_DIGITS, "published_text_identifier"),
        ("INVENTED-project-" + ELEVEN_DIGITS, "published_text_identifier"),
        ("INVENTED-" + "x" * 200 + "2", "published_text_length"),
        (" INVENTED-project-2", "published_text_form"),
        ("INVENTED-project-٢", "published_text_form"),
    ],
)
def test_refused_project_key_absent_from_whole_response(service, project_key, code):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    original = store.tables["fdi_projects"][0]
    store.tables["fdi_projects"] = [
        {
            **original,
            "project_key": project_key,
            "company": "INVENTED Refused Co 2",
        },
        {**original, "project_key": "INVENTED-project-control"},
    ]
    response = client.get("/api/layers/fdi_projects")
    assert response.status_code == 200, response.text
    body = response.json()
    _assert_key_absent(response, project_key)
    features = body["payload"]["layers"][0]["features"]
    assert "INVENTED-project-control" in {feature["feature_id"] for feature in features}
    refused = _feature_by_company(body, "INVENTED Refused Co 2")
    opaque = refused["feature_id"]
    assert opaque != project_key
    assert not _has_long_digit_run(opaque)
    assert {"reason_key": code} in body["payload"]["withheld"]
    facts = {fact["fact_id"]: fact for fact in body["facts"]}
    geographies = {
        facts[refused["fact_id"]]["geography"]["public_code"],
        *(
            facts[refused[slot]]["geography"]["public_code"]
            for slot in ("capex_fact_id", "jobs_fact_id", "lon_fact_id", "lat_fact_id")
            if slot in refused
        ),
    }
    assert geographies == {"feature:" + opaque}
    for part in refused.get("name_segments") or []:
        if part["kind"] == "reference":
            assert part["recordId"] == opaque
    control = next(
        feature
        for feature in features
        if feature["feature_id"] == "INVENTED-project-control"
    )
    assert control["place_key"] == original["place_key"]


@pytest.mark.parametrize(
    "place_key,code",
    [
        ("INVENTED-place-" + EIGHT_DIGITS, "published_text_identifier"),
        ("INVENTED-place-" + ELEVEN_DIGITS, "published_text_identifier"),
        ("INVENTED-" + "y" * 200 + "2", "published_text_length"),
        (" INVENTED-place-2", "published_text_form"),
        ("INVENTED-place-٢", "published_text_form"),
    ],
)
def test_refused_place_key_absent_from_whole_response(service, place_key, code):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    original = store.tables["fdi_projects"][0]
    gazetteer = store.tables["gazetteer"][0]
    store.tables["gazetteer"] = [{**gazetteer, "place_key": place_key}]
    store.tables["fdi_projects"] = [
        {
            **original,
            "project_key": "INVENTED-project-placed",
            "company": "INVENTED Placed Co 2",
            "place_key": place_key,
            "lat": None,
            "lng": None,
        },
        {
            **original,
            "project_key": "INVENTED-project-control",
            "place_key": None,
        },
    ]
    response = client.get("/api/layers/fdi_projects")
    assert response.status_code == 200, response.text
    body = response.json()
    _assert_key_absent(response, place_key)
    features = body["payload"]["layers"][0]["features"]
    refused = next(
        feature
        for feature in features
        if feature["feature_id"] == "INVENTED-project-placed"
    )
    opaque = refused["place_key"]
    assert opaque != place_key
    assert opaque
    assert not _has_long_digit_run(opaque)
    assert body["payload"]["gazetteer_points"] == [opaque]
    assert {"reason_key": code} in body["payload"]["withheld"]
    control = next(
        feature
        for feature in features
        if feature["feature_id"] == "INVENTED-project-control"
    )
    assert control["feature_id"] == "INVENTED-project-control"
    landmarks = client.get("/api/layers/landmarks")
    assert landmarks.status_code == 200, landmarks.text
    _assert_key_absent(landmarks, place_key)
    landmark = landmarks.json()["payload"]["layers"][0]["features"][0]
    assert landmark["feature_id"] == "landmarks:" + opaque
    assert not _has_long_digit_run(landmark["feature_id"])
    assert {"reason_key": code} in landmarks.json()["payload"]["withheld"]


def test_refused_project_keeps_own_area_membership(service):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    original = store.tables["fdi_projects"][0]
    project_key = "INVENTED-project-" + EIGHT_DIGITS
    store.tables["fdi_projects"] = [
        {
            **original,
            "project_key": project_key,
            "company": "INVENTED Refused Co 2",
        }
    ]
    response = client.get("/api/layers/fdi_projects")
    assert response.status_code == 200, response.text
    body = response.json()
    _assert_key_absent(response, project_key)
    feature = body["payload"]["layers"][0]["features"][0]
    lon, lat = feature["position"]
    made = client.post(
        "/api/tools/make_area",
        json={"latitude": lat, "longitude": lon, "mode": "distance", "cutoff": 250},
    )
    assert made.status_code == 200, made.text
    envelope = made.json()
    assert envelope["status"] == "OK"
    assert (
        feature["feature_id"]
        in envelope["payload"]["point_feature_ids"]["fdi_projects"]
    )
    assert project_key not in json.dumps(envelope, sort_keys=True)


def test_opaque_identity_is_stable_and_distinct(service):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    original = store.tables["fdi_projects"][0]
    first_key = "INVENTED-project-" + EIGHT_DIGITS
    second_key = "INVENTED-project-" + ELEVEN_DIGITS
    store.tables["fdi_projects"] = [
        {**original, "project_key": first_key, "company": "INVENTED First Co 2"},
        {**original, "project_key": second_key, "company": "INVENTED Second Co 2"},
    ]
    first = client.get("/api/layers/fdi_projects")
    second = client.get("/api/layers/fdi_projects")
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    _assert_key_absent(first, first_key)
    _assert_key_absent(first, second_key)
    body = first.json()
    again = second.json()
    first_id = _feature_by_company(body, "INVENTED First Co 2")["feature_id"]
    second_id = _feature_by_company(body, "INVENTED Second Co 2")["feature_id"]
    assert first_id == _feature_by_company(again, "INVENTED First Co 2")["feature_id"]
    assert second_id == _feature_by_company(again, "INVENTED Second Co 2")["feature_id"]
    assert first_id != second_id
    assert not _has_long_digit_run(first_id)
    assert not _has_long_digit_run(second_id)


def _area_ids(client, lon, lat, layer):
    made = client.post(
        "/api/tools/make_area",
        json={"latitude": lat, "longitude": lon, "mode": "distance", "cutoff": 250},
    )
    assert made.status_code == 200, made.text
    envelope = made.json()
    assert envelope["status"] == "OK"
    return envelope["payload"]["point_feature_ids"][layer]


def _landmark_rows(result):
    """The HTTP fixture does not apply layer_landmarks' kind filter."""
    kind_at = result.columns.index("kind")
    rows = tuple(row for row in result.rows if row[kind_at] == "landmark")
    return QueryResult(result.columns, rows)


def _install_landmark_fetch(store, order_keys, delivered):
    """Return landmark rows in the requested order and record that order."""
    original = store.fetch

    def fetch(query, params):
        result = original(query, params)
        if query.name != "layer_landmarks":
            return result
        result = _landmark_rows(result)
        key_at = result.columns.index("place_key")
        by_key = {row[key_at]: row for row in result.rows}
        rows = tuple(by_key[key] for key in order_keys)
        delivered.append(tuple(row[key_at] for row in rows))
        return QueryResult(result.columns, rows)

    store.fetch = fetch
    return original


def _union_requested_orders(landmark_keys, fdi_keys, reverse):
    """Forward sequences, or their reverses when reverse is true."""
    landmark_order = tuple(reversed(landmark_keys)) if reverse else tuple(landmark_keys)
    if reverse and len(fdi_keys) > 1:
        fdi_order = tuple(reversed(fdi_keys))
    else:
        fdi_order = tuple(fdi_keys)
    return landmark_order, fdi_order


def _install_union_order_fetch(
    store, landmark_keys, fdi_keys, reverse, delivered, current_request
):
    """Order landmark and FDI rows as requested and record each delivery."""
    landmark_order, fdi_order = _union_requested_orders(
        landmark_keys, fdi_keys, reverse
    )
    original = store.fetch

    def fetch(query, params):
        result = original(query, params)
        request = current_request["layer"]
        if query.name == "layer_landmarks":
            result = _landmark_rows(result)
            key_at = result.columns.index("place_key")
            by_key = {row[key_at]: row for row in result.rows}
            rows = tuple(by_key[key] for key in landmark_order)
            delivered.append((request, query.name, tuple(row[key_at] for row in rows)))
            return QueryResult(result.columns, rows)
        if query.name == "layer_fdi_projects":
            key_at = result.columns.index("project_key")
            by_key = {row[key_at]: row for row in result.rows}
            rows = tuple(by_key[key] for key in fdi_order)
            delivered.append((request, query.name, tuple(row[key_at] for row in rows)))
            return QueryResult(result.columns, rows)
        return result

    store.fetch = fetch
    return original


def _collision_identities(client, store, accepted_first):
    original = store.tables["fdi_projects"][0]
    gazetteer = store.tables["gazetteer"][0]
    refused_key = "INVENTED-place-" + EIGHT_DIGITS
    accepted_key = public_layers._opaque_identity(refused_key)
    refused_row = {
        **gazetteer,
        "place_key": refused_key,
        "name_en": "INVENTED Refused Landmark 2",
        "lon": gazetteer["lon"],
        "lat": gazetteer["lat"],
    }
    accepted_row = {
        **gazetteer,
        "place_key": accepted_key,
        "name_en": "INVENTED Accepted Landmark 2",
        "lon": gazetteer["lon"] + Decimal("0.01"),
        "lat": gazetteer["lat"] + Decimal("0.01"),
    }
    store.tables["gazetteer"] = (
        [accepted_row, refused_row] if accepted_first else [refused_row, accepted_row]
    )
    store.tables["fdi_projects"] = [
        {
            **original,
            "project_key": "INVENTED-project-refused-place",
            "company": "INVENTED Refused Place Co",
            "place_key": refused_key,
            "lat": None,
            "lng": None,
        },
        {
            **original,
            "project_key": "INVENTED-project-accepted-place",
            "company": "INVENTED Accepted Place Co",
            "place_key": accepted_key,
            "lat": None,
            "lng": None,
        },
    ]
    order_keys = (
        (accepted_key, refused_key) if accepted_first else (refused_key, accepted_key)
    )
    delivered = []
    previous = _install_landmark_fetch(store, order_keys, delivered)
    try:
        first = client.get("/api/layers/landmarks")
        second = client.get("/api/layers/landmarks")
        assert first.status_code == 200, first.text
        assert second.status_code == 200, second.text
        assert delivered
        assert delivered[0] == order_keys
        assert all(seen == order_keys for seen in delivered)
        _assert_key_absent(first, refused_key)
        _assert_key_absent(second, refused_key)
        body = first.json()
        again = second.json()
        features = {
            feature["name_segments"][0].get("text")
            or feature["name_segments"][0].get("value"): feature
            for feature in body["payload"]["layers"][0]["features"]
        }
        refused_feature = features["INVENTED Refused Landmark 2"]
        accepted_feature = features["INVENTED Accepted Landmark 2"]
        refused_id = refused_feature["feature_id"]
        accepted_id = accepted_feature["feature_id"]
        assert accepted_id == "landmarks:" + accepted_key
        assert refused_id != accepted_id
        assert refused_id != "landmarks:" + refused_key
        assert not _has_long_digit_run(refused_id)
        assert not _has_long_digit_run(accepted_id)
        again_features = {
            feature["feature_id"]: feature
            for feature in again["payload"]["layers"][0]["features"]
        }
        assert refused_id in again_features
        assert accepted_id in again_features
        facts = {fact["fact_id"]: fact for fact in body["facts"]}
        refused_fact = facts[refused_feature["fact_id"]]
        accepted_fact = facts[accepted_feature["fact_id"]]
        assert refused_feature["fact_id"] != accepted_feature["fact_id"]
        assert refused_fact["value"] == "INVENTED Refused Landmark 2"
        assert accepted_fact["value"] == "INVENTED Accepted Landmark 2"
        assert (
            refused_fact["geography"]["public_code"]
            != accepted_fact["geography"]["public_code"]
        )
        assert len(body["payload"]["layers"][0]["features"]) == 2
        refused_lon, refused_lat = refused_feature["position"]
        accepted_lon, accepted_lat = accepted_feature["position"]
        assert refused_id in _area_ids(client, refused_lon, refused_lat, "landmarks")
        assert accepted_id in _area_ids(client, accepted_lon, accepted_lat, "landmarks")
        projects = client.get("/api/layers/fdi_projects")
        assert projects.status_code == 200, projects.text
        _assert_key_absent(projects, refused_key)
        project_body = projects.json()
        placed = {
            feature["feature_id"]: feature
            for feature in project_body["payload"]["layers"][0]["features"]
        }
        refused_project = placed["INVENTED-project-refused-place"]
        accepted_project = placed["INVENTED-project-accepted-place"]
        assert accepted_project["place_key"] == accepted_key
        assert refused_project["place_key"] != accepted_project["place_key"]
        assert refused_project["place_key"]
        assert refused_project["place_key"] != refused_key
        gazetteer_points = project_body["payload"]["gazetteer_points"]
        assert accepted_key in gazetteer_points
        assert refused_project["place_key"] in gazetteer_points
        assert len(set(gazetteer_points)) == 2
        assert refused_project["position"] != accepted_project["position"]
        refused_plon, refused_plat = refused_project["position"]
        accepted_plon, accepted_plat = accepted_project["position"]
        assert refused_project["feature_id"] in _area_ids(
            client, refused_plon, refused_plat, "fdi_projects"
        )
        assert accepted_project["feature_id"] in _area_ids(
            client, accepted_plon, accepted_plat, "fdi_projects"
        )
        return refused_id, accepted_id, refused_project["place_key"]
    finally:
        store.fetch = previous


def test_accepted_place_key_cannot_share_generated_identity(service):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    # Two row orders stand for two releases, so each area reads the layers again.
    client.app.state.area_contexts.point_snapshot = lambda: (
        public_layers.public_point_snapshot(store)
    )
    first = _collision_identities(client, store, True)
    second = _collision_identities(client, store, False)
    assert first == second


def test_mixed_kind_place_keeps_one_identity_across_layers(service):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    original = store.tables["fdi_projects"][0]
    gazetteer = store.tables["gazetteer"][0]
    refused_key = "INVENTED-" + "y" * 200 + "2"
    building_key = public_layers._opaque_identity(refused_key)
    store.tables["gazetteer"] = [
        {
            **gazetteer,
            "place_key": refused_key,
            "kind": "landmark",
            "name_en": "INVENTED Refused Landmark 2",
        },
        {
            **gazetteer,
            "place_key": building_key,
            "kind": "building",
            "name_en": "INVENTED Building 2",
            "lon": gazetteer["lon"] + Decimal("0.01"),
            "lat": gazetteer["lat"] + Decimal("0.01"),
        },
    ]
    store.tables["fdi_projects"] = [
        {
            **original,
            "project_key": "INVENTED-project-refused-place",
            "company": "INVENTED Refused Place Co",
            "place_key": refused_key,
            "lat": None,
            "lng": None,
        },
        {
            **original,
            "project_key": "INVENTED-project-building-place",
            "company": "INVENTED Building Place Co",
            "place_key": building_key,
            "lat": None,
            "lng": None,
        },
    ]
    previous = store.fetch

    def fetch(query, params):
        result = previous(query, params)
        if query.name != "layer_landmarks":
            return result
        return _landmark_rows(result)

    store.fetch = fetch
    try:
        landmarks = client.get("/api/layers/landmarks")
        projects = client.get("/api/layers/fdi_projects")
    finally:
        store.fetch = previous
    assert landmarks.status_code == 200, landmarks.text
    assert projects.status_code == 200, projects.text
    _assert_key_absent(landmarks, refused_key)
    _assert_key_absent(projects, refused_key)
    landmark_body = landmarks.json()
    project_body = projects.json()
    landmark = landmark_body["payload"]["layers"][0]["features"][0]
    facts = {fact["fact_id"]: fact for fact in landmark_body["facts"]}
    placed = {
        feature["feature_id"]: feature
        for feature in project_body["payload"]["layers"][0]["features"]
    }
    refused_project = placed["INVENTED-project-refused-place"]
    building_project = placed["INVENTED-project-building-place"]
    landmark_identity = landmark["feature_id"].removeprefix("landmarks:")
    fdi_identity = refused_project["place_key"]
    assert landmark_identity == fdi_identity
    assert facts[landmark["fact_id"]]["geography"]["public_code"] == (
        "place:" + fdi_identity
    )
    assert building_project["place_key"] == building_key
    assert fdi_identity != building_key
    assert landmark_identity != building_key
    assert building_key in project_body["payload"]["gazetteer_points"]
    assert fdi_identity in project_body["payload"]["gazetteer_points"]


def test_landmark_key_character_refusal_still_fails_closed(service):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    gazetteer = store.tables["gazetteer"][0]
    store.tables["gazetteer"] = [{**gazetteer, "place_key": "INVENTED-place-2\u200d"}]
    with pytest.raises(ValidationError, match="published_text_character") as error:
        read_layer(store, "landmarks")
    assert error.value.errors()[0]["ctx"]["error"].args == ("published_text_character",)
    response = client.get("/api/layers/landmarks")
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "operation_failed"


def test_unresolved_fdi_place_keeps_one_landmark_identity(service):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    original = store.tables["fdi_projects"][0]
    gazetteer = store.tables["gazetteer"][0]
    refused_key = "INVENTED-" + "y" * 200 + "2"
    token = public_layers._opaque_identity(refused_key)
    expected = token + "-a"
    store.tables["gazetteer"] = [
        {
            **gazetteer,
            "place_key": refused_key,
            "kind": "landmark",
            "name_en": "INVENTED Refused Landmark 2",
        },
    ]
    store.tables["fdi_projects"] = [
        {
            **original,
            "project_key": "INVENTED-project-refused-place",
            "company": "INVENTED Refused Place Co",
            "place_key": refused_key,
            "lat": None,
            "lng": None,
        },
        {
            **original,
            "project_key": "INVENTED-project-token-place",
            "company": "INVENTED Token Place Co",
            "place_key": token,
            "lat": None,
            "lng": None,
        },
    ]
    previous = store.fetch

    def fetch(query, params):
        result = previous(query, params)
        if query.name != "layer_landmarks":
            return result
        return _landmark_rows(result)

    store.fetch = fetch
    try:
        landmarks = client.get("/api/layers/landmarks")
        projects = client.get("/api/layers/fdi_projects")
    finally:
        store.fetch = previous
    assert landmarks.status_code == 200, landmarks.text
    assert projects.status_code == 200, projects.text
    _assert_key_absent(landmarks, refused_key)
    _assert_key_absent(projects, refused_key)
    landmark_body = landmarks.json()
    project_body = projects.json()
    landmark = landmark_body["payload"]["layers"][0]["features"][0]
    facts = {fact["fact_id"]: fact for fact in landmark_body["facts"]}
    placed = {
        feature["feature_id"]: feature
        for feature in project_body["payload"]["layers"][0]["features"]
    }
    refused_project = placed["INVENTED-project-refused-place"]
    token_project = placed["INVENTED-project-token-place"]
    landmark_identity = landmark["feature_id"].removeprefix("landmarks:")
    fdi_identity = refused_project["place_key"]
    assert landmark_identity == fdi_identity
    assert landmark_identity == expected
    assert fdi_identity == expected
    assert facts[landmark["fact_id"]]["geography"]["public_code"] == (
        "place:" + expected
    )
    assert token_project["place_key"] == token
    assert expected != token
    gazetteer_points = project_body["payload"]["gazetteer_points"]
    assert expected in gazetteer_points
    assert token not in gazetteer_points
    assert set(gazetteer_points) == {expected}
    refused_lon, refused_lat = landmark["position"]
    assert landmark["feature_id"] in _area_ids(
        client, refused_lon, refused_lat, "landmarks"
    )
    project_lon, project_lat = refused_project["position"]
    assert refused_project["feature_id"] in _area_ids(
        client, project_lon, project_lat, "fdi_projects"
    )


def _union_place(gazetteer, place_key, kind, name, shift):
    delta = Decimal(shift)
    return {
        **gazetteer,
        "place_key": place_key,
        "kind": kind,
        "name_en": name,
        "lon": gazetteer["lon"] + delta,
        "lat": gazetteer["lat"] + delta,
    }


def _union_project(original, project_key, company, place_key):
    return {
        **original,
        "project_key": project_key,
        "company": company,
        "place_key": place_key,
        "lat": None,
        "lng": None,
    }


def _union_cases():
    refused = {
        "two": "INVENTED-" + "y" * 200 + "2",
        "three": "INVENTED-" + "y" * 200 + "3",
        "four": "INVENTED-" + "y" * 200 + "4",
        "five": "INVENTED-" + "y" * 200 + "5",
        "six": "INVENTED-" + "y" * 200 + "6",
    }
    token = {name: public_layers._opaque_identity(key) for name, key in refused.items()}
    return (
        {
            "id": "accepted_shared_resolved",
            "places": (
                ("INVENTED-union-shared", "landmark", "INVENTED Union Shared"),
                (
                    "INVENTED-union-ctrl-shared",
                    "landmark",
                    "INVENTED Union Ctrl Shared",
                ),
            ),
            "projects": (
                (
                    "INVENTED-project-shared",
                    "INVENTED Shared Co",
                    "INVENTED-union-shared",
                ),
            ),
            "landmark_ids": {
                "INVENTED Union Shared": "INVENTED-union-shared",
                "INVENTED Union Ctrl Shared": "INVENTED-union-ctrl-shared",
            },
            "project_places": {"INVENTED-project-shared": "INVENTED-union-shared"},
            "gazetteer_points": {"INVENTED-union-shared"},
        },
        {
            "id": "accepted_landmark_and_unresolved_fdi",
            "places": (
                ("INVENTED-union-land", "landmark", "INVENTED Union Land"),
                ("INVENTED-union-ctrl-land", "landmark", "INVENTED Union Ctrl Land"),
            ),
            "projects": (
                (
                    "INVENTED-project-unresolved",
                    "INVENTED Unresolved Co",
                    "INVENTED-union-unresolved",
                ),
            ),
            "landmark_ids": {
                "INVENTED Union Land": "INVENTED-union-land",
                "INVENTED Union Ctrl Land": "INVENTED-union-ctrl-land",
            },
            "project_places": {
                "INVENTED-project-unresolved": "INVENTED-union-unresolved"
            },
            "gazetteer_points": set(),
        },
        {
            "id": "refused_landmark_token_free",
            "places": (
                (refused["three"], "landmark", "INVENTED Union Refused Free"),
                ("INVENTED-union-ctrl-free", "landmark", "INVENTED Union Ctrl Free"),
            ),
            "projects": (
                (
                    "INVENTED-project-free",
                    "INVENTED Free Co",
                    refused["three"],
                ),
            ),
            "landmark_ids": {
                "INVENTED Union Refused Free": token["three"],
                "INVENTED Union Ctrl Free": "INVENTED-union-ctrl-free",
            },
            "project_places": {"INVENTED-project-free": token["three"]},
            "gazetteer_points": {token["three"]},
            "refused": (refused["three"],),
        },
        {
            "id": "refused_token_occupied_unresolved_fdi",
            "places": (
                (refused["two"], "landmark", "INVENTED Union Refused Occupied"),
                ("INVENTED-union-ctrl-occ", "landmark", "INVENTED Union Ctrl Occ"),
            ),
            "projects": (
                ("INVENTED-project-occ-k", "INVENTED Occupied K Co", refused["two"]),
                ("INVENTED-project-occ-t", "INVENTED Occupied T Co", token["two"]),
            ),
            "landmark_ids": {
                "INVENTED Union Refused Occupied": token["two"] + "-a",
                "INVENTED Union Ctrl Occ": "INVENTED-union-ctrl-occ",
            },
            "project_places": {
                "INVENTED-project-occ-k": token["two"] + "-a",
                "INVENTED-project-occ-t": token["two"],
            },
            "gazetteer_points": {token["two"] + "-a"},
            "refused": (refused["two"],),
        },
        {
            "id": "refused_token_occupied_building",
            "places": (
                (refused["four"], "landmark", "INVENTED Union Refused Building"),
                (token["four"], "building", "INVENTED Union Building"),
                ("INVENTED-union-ctrl-bld", "landmark", "INVENTED Union Ctrl Bld"),
            ),
            "projects": (
                ("INVENTED-project-bld-k", "INVENTED Building K Co", refused["four"]),
                ("INVENTED-project-bld-t", "INVENTED Building T Co", token["four"]),
            ),
            "landmark_ids": {
                "INVENTED Union Refused Building": token["four"] + "-a",
                "INVENTED Union Ctrl Bld": "INVENTED-union-ctrl-bld",
            },
            "project_places": {
                "INVENTED-project-bld-k": token["four"] + "-a",
                "INVENTED-project-bld-t": token["four"],
            },
            "gazetteer_points": {token["four"] + "-a", token["four"]},
            "refused": (refused["four"],),
        },
        {
            "id": "landmark_token_is_unresolved_fdi",
            "places": (
                (refused["five"], "landmark", "INVENTED Union Landmark Only"),
                ("INVENTED-union-ctrl-lmk", "landmark", "INVENTED Union Ctrl Lmk"),
            ),
            "projects": (
                (
                    "INVENTED-project-token-only",
                    "INVENTED Token Only Co",
                    token["five"],
                ),
            ),
            "landmark_ids": {
                "INVENTED Union Landmark Only": token["five"] + "-a",
                "INVENTED Union Ctrl Lmk": "INVENTED-union-ctrl-lmk",
            },
            "project_places": {"INVENTED-project-token-only": token["five"]},
            "gazetteer_points": set(),
            "refused": (refused["five"],),
        },
        {
            "id": "refused_unresolved_fdi_token_is_landmark",
            "places": (
                (token["six"], "landmark", "INVENTED Union Token Landmark"),
                ("INVENTED-union-ctrl-tok", "landmark", "INVENTED Union Ctrl Tok"),
            ),
            "projects": (
                (
                    "INVENTED-project-unresolved-k",
                    "INVENTED Unresolved K Co",
                    refused["six"],
                ),
            ),
            "landmark_ids": {
                "INVENTED Union Token Landmark": token["six"],
                "INVENTED Union Ctrl Tok": "INVENTED-union-ctrl-tok",
            },
            "project_places": {"INVENTED-project-unresolved-k": token["six"] + "-a"},
            "gazetteer_points": set(),
            "refused": (refused["six"],),
        },
        {
            "id": "two_accepted_landmarks",
            "places": (
                ("INVENTED-union-one", "landmark", "INVENTED Union One"),
                ("INVENTED-union-two", "landmark", "INVENTED Union Two"),
            ),
            "projects": (
                ("INVENTED-project-one", "INVENTED One Co", "INVENTED-union-one"),
                ("INVENTED-project-two", "INVENTED Two Co", "INVENTED-union-two"),
            ),
            "landmark_ids": {
                "INVENTED Union One": "INVENTED-union-one",
                "INVENTED Union Two": "INVENTED-union-two",
            },
            "project_places": {
                "INVENTED-project-one": "INVENTED-union-one",
                "INVENTED-project-two": "INVENTED-union-two",
            },
            "gazetteer_points": {"INVENTED-union-one", "INVENTED-union-two"},
        },
    )


UNION_CASES = _union_cases()


@pytest.mark.parametrize("case", UNION_CASES, ids=[case["id"] for case in UNION_CASES])
@pytest.mark.parametrize("accepted_first", [True, False])
def test_union_place_keys_keep_one_identity(service, case, accepted_first):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    original = store.tables["fdi_projects"][0]
    gazetteer = store.tables["gazetteer"][0]
    store.tables["gazetteer"] = [
        _union_place(gazetteer, place_key, kind, name, "0.0" + str(index + 1))
        for index, (place_key, kind, name) in enumerate(case["places"])
    ]
    store.tables["fdi_projects"] = [
        _union_project(original, project_key, company, place_key)
        for project_key, company, place_key in case["projects"]
    ]
    landmark_keys = tuple(
        place_key for place_key, kind, _name in case["places"] if kind == "landmark"
    )
    fdi_keys = tuple(project_key for project_key, _company, _place in case["projects"])
    reverse = not accepted_first
    landmark_order, fdi_order = _union_requested_orders(
        landmark_keys, fdi_keys, reverse
    )
    forward_landmarks, forward_fdi = _union_requested_orders(
        landmark_keys, fdi_keys, False
    )
    reverse_landmarks, reverse_fdi = _union_requested_orders(
        landmark_keys, fdi_keys, True
    )
    assert forward_landmarks != reverse_landmarks, (
        case["id"] + " landmark sequences must differ"
    )
    if len(fdi_keys) > 1:
        assert forward_fdi != reverse_fdi, case["id"] + " FDI sequences must differ"
    delivered = []
    current_request = {"layer": ""}
    previous = _install_union_order_fetch(
        store, landmark_keys, fdi_keys, reverse, delivered, current_request
    )
    try:
        current_request["layer"] = "landmarks"
        landmarks = client.get("/api/layers/landmarks")
        current_request["layer"] = "fdi_projects"
        projects = client.get("/api/layers/fdi_projects")
    finally:
        store.fetch = previous
    assert landmarks.status_code == 200, landmarks.text
    assert projects.status_code == 200, projects.text
    landmark_delivered = [
        sequence
        for _request, query, sequence in delivered
        if query == "layer_landmarks"
    ]
    assert landmark_delivered
    assert landmark_delivered[0] == landmark_order, (
        case["id"]
        + " landmarks layer_landmarks delivered "
        + repr(landmark_delivered[0])
        + " not "
        + repr(landmark_order)
    )
    required_reads = [
        ("landmarks", "layer_landmarks", landmark_order),
        ("fdi_projects", "layer_fdi_projects", fdi_order),
    ]
    if hasattr(public_layers, "_union_place_keys"):
        required_reads.append(("landmarks", "layer_fdi_projects", fdi_order))
    for request, query, expected in required_reads:
        received = [
            sequence
            for seen_request, seen_query, sequence in delivered
            if seen_request == request and seen_query == query
        ]
        assert received, case["id"] + " " + request + " never received " + query
        for sequence in received:
            assert sequence == expected, (
                case["id"]
                + " "
                + request
                + " "
                + query
                + " delivered "
                + repr(sequence)
                + " not "
                + repr(expected)
            )
    for refused_key in case.get("refused", ()):
        _assert_key_absent(landmarks, refused_key)
        _assert_key_absent(projects, refused_key)
    landmark_body = landmarks.json()
    project_body = projects.json()
    landmark_features = {
        feature["name_segments"][0].get("text")
        or feature["name_segments"][0].get("value"): feature
        for feature in landmark_body["payload"]["layers"][0]["features"]
    }
    project_features = {
        feature["feature_id"]: feature
        for feature in project_body["payload"]["layers"][0]["features"]
    }
    landmark_identities = {
        name: feature["feature_id"].removeprefix("landmarks:")
        for name, feature in landmark_features.items()
    }
    project_identities = {
        project_key: project_features[project_key]["place_key"]
        for project_key in project_features
    }
    assert landmark_identities == case["landmark_ids"]
    assert project_identities == case["project_places"]
    raw_to_identity = {}
    for place_key, kind, name in case["places"]:
        if kind == "landmark":
            raw_to_identity[place_key] = landmark_identities[name]
    for project_key, _company, place_key in case["projects"]:
        mapped = project_identities[project_key]
        if place_key in raw_to_identity:
            assert raw_to_identity[place_key] == mapped
        raw_to_identity[place_key] = mapped
    identities = list(raw_to_identity.values())
    assert len(identities) == len(set(identities))
    for raw, mapped in raw_to_identity.items():
        if public_layers._key_published_text_refusal(raw) is None:
            assert mapped == raw
        else:
            assert mapped != raw
    assert set(project_body["payload"]["gazetteer_points"]) == case["gazetteer_points"]
