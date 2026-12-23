"""A district sale always keeps the count and geography of its own row."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from product.tests.public_layer_render_fixture import registry_input
from product.tests.test_tools_http import service as service

from eii_core.facts import fact_id

TABLE = "pub_property_sale"
PATH = "/api/layers/property_prices"
FIRST = "استخدام افتراضي ألف"
SECOND = "استخدام افتراضي باء"


def sales(service):
    client, _, store, _ = service
    response = client.get(PATH)
    assert response.status_code == 200, response.text
    body = response.json()
    return body, body["payload"]["layers"][0]["features"], store


def annual_sales(service):
    service[2].tables["pub_property_resi"] = []
    return sales(service)


def row_for(store, feature, price):
    return next(
        row
        for row in store.tables[TABLE]
        if row["property_type"] == feature["class_group"]
        and row["period"] == feature["year"]
        and "district:" + row["district_key"] == price["geography"]["public_code"]
    )


def identity(row, metric, store):
    return fact_id(
        release_id=store.release_id,
        metric_key=metric,
        geography={"kind": "public", "public_code": "district:" + row["district_key"]},
        period=row["period"],
        qualifiers={"use_category": row["property_type"], "source_table": TABLE},
    )


def test_prices_belong_to_their_own_rows(service):
    body, features, store = annual_sales(service)
    assert len(features) == 8
    assert len({f["feature_id"] for f in features}) == 8
    prices = {f["fact_id"]: f for f in body["facts"] if f["unit"] == "qar_per_m2"}
    assert len(prices) == 8
    assert {f["fact_id"] for f in features} == set(prices)
    assert len({f["value"] for f in prices.values()}) == 8
    for feature in features:
        price = prices[feature["fact_id"]]
        row = row_for(store, feature, price)
        assert feature["metric_key"] == "district_sale"
        assert price["fact_id"] == identity(row, "district_sale", store)
        assert price["value"] == row["median_price_per_m2"]
        assert price["period"] == row["period"]
        assert feature["source_id"] == row["source_id"]
        assert feature["feature_id"] == ":".join(
            [TABLE, row["property_type"], row["district_key"], row["period"]]
        )
    assert "withheld" not in body["payload"]


def test_browser_fixture_matches_both_series(service):
    body, features, _ = sales(service)
    assert {f["series"] for f in features} == {
        "property_sales",
        "residential_unit_sales",
    }
    fixture = Path("web/tests/fixtures/public-layer-responses.json")
    assert body == json.loads(fixture.read_text())["property_prices"]


def test_count_companion_is_the_deal_count(service):
    body, features, store = annual_sales(service)
    assert all(f.get("deal_count_fact_id") for f in features)
    bindings = {b["fact"]["fact_id"]: b for b in registry_input(body, store)["facts"]}
    assert len(bindings) == 16
    for feature in features:
        price = bindings[feature["fact_id"]]["fact"]
        row = row_for(store, feature, price)
        companion = bindings[feature["deal_count_fact_id"]]
        count = companion["fact"]
        assert companion["metricKey"] == "district_sale_count"
        assert count["fact_id"] == identity(row, "district_sale_count", store)
        assert count["unit"] == "count"
        assert count["value"] == row["deal_count"]
        for field in ("period", "geography", "lineage_ref"):
            assert count[field] == price[field]
        assert count["label_en"] == "Deal count"
        assert count["label_ar"] == "عدد الصفقات"


@pytest.mark.parametrize("count", [0, None, -1, Decimal("1.5"), True, "2"])
def test_missing_count_withholds_price(service, count):
    store = service[2]
    store.tables[TABLE] = [{**store.tables[TABLE][0], "deal_count": count}]
    body, features, _ = annual_sales(service)
    assert body["facts"] == []
    assert features == []
    assert body["status"] == "NO_DATA"
    assert body["payload"]["withheld"] == [{"reason_key": "sale_count_missing"}]


def test_use_then_newest_year_then_district(service):
    body, features, _ = annual_sales(service)
    assert (features[0].get("class_group"), features[0].get("year")) == (FIRST, "2025")
    facts = {f["fact_id"]: f for f in body["facts"]}
    assert [
        (f["class_group"], f["year"], facts[f["fact_id"]]["geography"]["public_code"])
        for f in features
    ] == [
        (use, year, "district:INVENTED-district-" + district)
        for use in (FIRST, SECOND)
        for year in ("2025", "2024")
        for district in "ab"
    ]


def test_district_name_is_from_the_geometry_row(service):
    store = service[2]
    store.tables["district"][0]["name_en"] = "INVENTED district name"
    _, features, _ = sales(service)
    assert features[0]["name_segments"] == [
        {"kind": "plain", "text": "INVENTED district name"}
    ]


@pytest.mark.parametrize("missing", ["district", "geometry", "price", "source"])
def test_sale_gaps_leave_no_orphan(service, missing):
    store = service[2]
    row = store.tables[TABLE][0]
    store.tables[TABLE] = [row]
    if missing == "district":
        store.tables["district"] = []
    elif missing == "geometry":
        store.tables["district"][0]["geometry"] = None
    elif missing == "price":
        row["median_price_per_m2"] = None
    else:
        row["source_id"] = "INVENTED-missing-source"
    body, features, _ = annual_sales(service)
    assert (body["status"], features, body["facts"]) == ("NO_DATA", [], [])
    assert body["payload"].get("withheld", []) == (
        [{"reason_key": "source_missing"}] if missing == "source" else []
    )


def test_refused_count_binding_leaves_no_price(service, monkeypatch):
    from eii_product.api.public_layers import LayerRead

    store = service[2]
    store.tables[TABLE] = store.tables[TABLE][:1]
    original = LayerRead.fact

    def refuse_count(ctx, table, metric, *args, **kwargs):
        if metric == "district_sale_count":
            kwargs["source_id"] = "INVENTED-missing-source"
        return original(ctx, table, metric, *args, **kwargs)

    monkeypatch.setattr(LayerRead, "fact", refuse_count)
    body, features, _ = annual_sales(service)
    assert (body["status"], features, body["facts"]) == ("NO_DATA", [], [])
    assert body["payload"]["withheld"] == [{"reason_key": "source_missing"}]
