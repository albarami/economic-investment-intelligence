"""Single-input refusal cases and coverage gaps for the closed place reads."""

from decimal import Decimal

import pytest
from product.tests.test_place_reads import cafe, district_tables, listed
from product.tests.test_tools_http import service as service
from product.tests.test_tools_http import shape_area

from eii_product.tools.public_context_tools import run_card


@pytest.mark.parametrize("table", ["district", "pub_census_district", "pub_place_fsq"])
def test_district_missing_tables_have_no_invented_number(service, table):
    client, _ledger, store, _calls = service
    keys = district_tables(store)
    store.tables["release_manifest"] = [
        row for row in store.tables["release_manifest"] if row["table_name"] != table
    ]
    response = client.post(
        "/api/tools/district_compare", json={"districts": keys, "kind": "cafes"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    if table == "district":
        assert body["status"] == "NO_DATA" and body["facts"] == []
        assert body["payload"]["entries"] == []
    else:
        measure = "residents" if table == "pub_census_district" else "listed"
        for entry in body["payload"]["entries"]:
            assert entry[measure] == {
                "status": "NO_DATA",
                "reason_key": "missing_input",
            }


@pytest.mark.parametrize("table", ["district", "pub_census_district", "pub_place_fsq"])
def test_present_table_with_cut_chain_refuses(service, table):
    client, _ledger, store, _calls = service
    keys = district_tables(store)
    store.tables["fact_lineage"] = [
        row for row in store.tables["fact_lineage"] if row["table_name"] != table
    ]
    response = client.post(
        "/api/tools/district_compare", json={"districts": keys, "kind": "cafes"}
    )
    assert response.status_code == 500, response.text
    assert response.json()["error"]["code"] == "INTERNAL"
    assert response.json()["error"]["message_key"] == "missing_input"
    with pytest.raises(ValueError, match=r"^missing_input$"):
        run_card(store, "district_compare", {"districts": keys, "kind": "cafes"}, None)


@pytest.mark.parametrize(
    "field,changed,reason",
    [
        ("unit", "households", "number_invalid"),
        ("value", Decimal("-1"), "number_invalid"),
        ("value", Decimal("1.5"), "count_fractional"),
        ("source_id", "INVENTED-unbound", "chain_refused"),
    ],
)
def test_census_cells_refuse_their_own_invalid_field(service, field, changed, reason):
    client, _ledger, store, _calls = service
    keys = district_tables(store)
    store.tables["pub_census_district"][0] = {
        **store.tables["pub_census_district"][0],
        field: changed,
    }
    response = client.post("/api/tools/district_compare", json={"districts": [keys[0]]})
    assert response.status_code == 500, response.text
    assert response.json()["error"]["code"] == "INTERNAL"
    if reason == "chain_refused":
        assert response.json()["error"]["message_key"] == "chain_refused"
    with pytest.raises(ValueError, match=reason):
        run_card(store, "district_compare", {"districts": [keys[0]]}, None)


def test_directory_editions_cannot_be_silently_mixed(service):
    client, _ledger, store, _calls = service
    area = shape_area(client)
    first = listed(store)
    store.tables["pub_place_fsq"] = [
        first,
        {
            **first,
            "fsq_place_id": "INVENTED-other",
            "source_release": "2026-03-18",
        },
    ]
    response = client.post(
        "/api/tools/listed_near", json={"area_id": area, "kind": "cafes"}
    )
    assert response.status_code == 500, response.text
    from eii_product.tools.area_outline import CircleOutline
    from eii_product.tools.place_reads import listed_near

    with pytest.raises(ValueError, match=r"^period_ambiguous$"):
        listed_near(
            store,
            {"area_id": area, "kind": "cafes"},
            CircleOutline(Decimal(1), Decimal(1), 500),
            (1, 1),
        )


@pytest.mark.parametrize(
    "tool,args",
    [
        ("listed_near", {"kind": "cafes", "area_id": True}),
        ("listed_near", {"kind": None, "area_id": "INVENTED"}),
        ("listed_near", {"kind": "cafes"}),
        ("district_compare", {"districts": "INVENTED-A"}),
        ("district_compare", {"districts": [True]}),
        ("district_compare", {"districts": ["INVENTED-A"], "kind": None}),
    ],
)
def test_strict_schema_never_coerces(service, tool, args):
    client, ledger, store, _calls = service
    district_tables(store)
    response = client.post("/api/tools/" + tool, json=args)
    assert response.status_code == 422, response.text
    assert response.json()["error"]["code"] == "INVALID_ARGUMENT"
    assert ledger.rows() == []


def test_shared_border_owner_does_not_depend_on_selected_columns(service):
    client, _ledger, store, _calls = service
    keys = district_tables(store)
    store.tables["pub_place_fsq"] = [listed(store)]
    response = client.post(
        "/api/tools/district_compare", json={"districts": [keys[1]], "kind": "cafes"}
    )
    assert response.status_code == 200, response.text
    entry = response.json()["payload"]["entries"][0]
    assert entry["members"] == []
    fact = next(
        f
        for f in response.json()["facts"]
        if f["fact_id"] == entry["listed"]["fact_id"]
    )
    assert fact["value"] == 0


@pytest.mark.parametrize(
    "name",
    [
        "INVENTED " + "1234" + "5678",
        "INVENTED " + "1234" + "5678901",
        "INVENTED \u0661",
        "INVENTED 1\u0661",
        "INVENTED 1" + "x" * 200,
        " INVENTED 1",
    ],
)
def test_t2_published_name_withheld_by_layer_is_not_counted(service, name):
    client, _ledger, store, _calls = service
    store.tables["pub_place_fsq"] = [listed(store, name=name)]
    area = shape_area(client)
    response = client.post(
        "/api/tools/listed_near", json={"area_id": area, "kind": "cafes"}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["payload"]["entries"]) == 1
    assert body["facts"][0]["value"] == 0


def test_district_row_must_name_a_source_in_its_chain(service):
    client, _ledger, store, _calls = service
    keys = district_tables(store)
    store.tables["district"][0] = {
        **store.tables["district"][0],
        "source_id": "INVENTED-unbound",
    }
    response = client.post("/api/tools/district_compare", json={"districts": [keys[0]]})
    assert response.status_code == 500, response.text
    assert response.json()["error"]["message_key"] == "source_missing"


def test_cut_first_directory_verification_cannot_affect_the_count(service):
    client, _ledger, store, _calls = service
    store.tables["pub_place"] = [cafe(store, display_context="showcase")]
    store.tables["pub_place_verification"] = [
        {**store.tables["pub_place_verification"][0], "place_id": "INVENTED-cafe"}
    ]
    area = shape_area(client)
    store.tables["fact_lineage"] = [
        row
        for row in store.tables["fact_lineage"]
        if row["table_name"] != "pub_place_verification"
    ]
    response = client.post(
        "/api/tools/listed_near", json={"area_id": area, "kind": "cafes"}
    )
    assert response.status_code == 200, response.text
    assert response.json()["facts"][0]["value"] == 0


@pytest.mark.parametrize(
    "context,confidence",
    [
        ("INVENTED-unreviewed", "0.9"),
        ("outside", "1.0001"),
        ("outside", "-0.0001"),
    ],
)
def test_t2_corrupt_display_metadata_is_withheld_in_accepted_area(
    service, context, confidence
):
    from eii_core.shapes import canonical_ring
    from eii_product.tools.area_outline import PolygonOutline
    from eii_product.tools.place_reads import listed_near

    client, _ledger, store, _calls = service
    area = shape_area(client)
    store.tables["pub_place"] = [
        cafe(store, display_context=context, confidence=Decimal(confidence))
    ]
    args = {"area_id": area, "kind": "cafes"}
    response = client.post("/api/tools/listed_near", json=args)
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["payload"]["entries"]) == 1
    assert body["facts"][0]["value"] == 0
    # Use an already accepted outline; the area dependency remains enabled.
    edge = Decimal("1.1")
    outline = PolygonOutline(
        canonical_ring(((1, 1), (1, edge), (edge, edge), (edge, 1)))
    )
    result = listed_near(store, args, outline, None)
    assert result.status == "OK"
    assert len(result.payload["entries"]) == 1
    assert result.facts[0].value == 0


@pytest.mark.parametrize("source_id", ["INVENTED-unbound", "busy_besttime"])
def test_unselected_border_source_must_be_bound_before_it_can_own_a_place(
    service, source_id
):
    client, _ledger, store, _calls = service
    keys = district_tables(store)
    store.tables["pub_place_fsq"] = [listed(store)]
    store.tables["district"][0] = {
        **store.tables["district"][0],
        "source_id": source_id,
    }
    response = client.post(
        "/api/tools/district_compare", json={"districts": [keys[1]], "kind": "cafes"}
    )
    assert response.status_code == 500, response.text
    assert response.json()["error"]["message_key"] == "source_missing"
