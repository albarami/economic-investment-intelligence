"""The monthly bulletin and annual sales remain independent on the same route."""

import pytest
from product.tests.public_layer_render_fixture import registry_input
from product.tests.test_property_sales import PATH, TABLE, sales
from product.tests.test_tools_http import service as service

from eii_core.facts import fact_id

RESI = "pub_property_resi"
CHILD = "prop_resi_units/weekly-residential-units-sales-bulletin"
MONTHLY = "residential_unit_sales"
ANNUAL = "property_sales"


def residential(features):
    return [f for f in features if f.get("series") == MONTHLY]


def identity(row, metric, store):
    return fact_id(
        release_id=store.release_id,
        metric_key=metric,
        geography={"kind": "public", "public_code": "district:" + row["district_key"]},
        period=row["period"],
        qualifiers={
            "use_category": row["unit_type"],
            "source_table": RESI,
            "price_basis": row["price_basis"],
        },
    )


def test_residential_prices_match_each_key(service):
    body, features, store = sales(service)
    units = residential(features)
    assert len(units) == 9
    assert len({f["feature_id"] for f in features}) == len(features) == 17
    assert len({f["fact_id"] for f in features}) == 17
    facts = {f["fact_id"]: f for f in body["facts"]}
    assert len(facts) == len(body["facts"]) == 34
    rows = {
        (r["unit_type"], r["district_key"], r["period"]): r
        for r in store.tables[RESI]
        if r["median_price"] is not None
    }
    for feature in units:
        price = facts[feature["fact_id"]]
        district = price["geography"]["public_code"].removeprefix("district:")
        key = (feature["class_group"], district, feature["month"])
        row = rows.pop(key)
        assert feature["feature_id"] == ":".join((RESI, *key))
        assert feature["metric_key"] == "district_sale"
        assert feature["name_segments"] == [{"kind": "plain", "text": district}]
        assert "year" not in feature
        assert price["period"] == row["period"]
        assert price["value"] == row["median_price"]
        assert price["fact_id"] == identity(row, "district_sale", store)
    assert not rows
    assert "withheld" not in body["payload"]


def test_residential_counts_are_per_row(service):
    body, features, store = sales(service)
    expected = {
        identity(row, "district_sale_count", store): row["deal_count"]
        for row in store.tables[RESI]
        if row["median_price"] is not None
    }
    ids = {f["deal_count_fact_id"] for f in residential(features)}
    assert ids == expected.keys()
    bindings = {b["fact"]["fact_id"]: b for b in registry_input(body, store)["facts"]}
    for feature in residential(features):
        companion = bindings[feature["deal_count_fact_id"]]
        assert companion["metricKey"] == "district_sale_count"
        count = companion["fact"]
        assert count["unit"] == "count"
        assert count["value"] == expected[count["fact_id"]]
        row = next(
            r
            for r in store.tables[RESI]
            if identity(r, "district_sale", store) == feature["fact_id"]
        )
        assert count["fact_id"] == identity(row, "district_sale_count", store)
        for field in ("period", "geography", "lineage_ref"):
            assert count[field] == bindings[feature["fact_id"]]["fact"][field]


def test_residential_price_basis_selects_unit(service):
    body, features, store = sales(service)
    expected = {
        identity(row, "district_sale", store): (
            "qar" if row["price_basis"] == "per_unit" else "qar_per_m2"
        )
        for row in store.tables[RESI]
        if row["median_price"] is not None
    }
    ids = {f["fact_id"] for f in residential(features)}
    assert {f["fact_id"]: f["unit"] for f in body["facts"] if f["fact_id"] in ids} == (
        expected
    )
    assert list(expected.values()).count("qar") == 1


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"price_basis": "INVENTED-unknown"}, "price_basis_unknown"),
        ({"deal_count": 0}, "sale_count_missing"),
        ({"source_key": "prop_resi_units"}, "source_missing"),
    ],
)
def test_residential_refusal(service, change, reason):
    store = service[2]
    store.tables[TABLE] = []
    store.tables[RESI] = [{**store.tables[RESI][0], **change}]
    body, features, _ = sales(service)
    assert body["payload"].get("withheld") == [{"reason_key": reason}]
    assert (features, body["facts"], body["status"]) == ([], [], "NO_DATA")


def test_both_facts_keep_the_series_source(service):
    body, features, store = sales(service)
    assert {f.get("source_id") for f in residential(features)} == {CHILD}
    data = registry_input(body, store)
    chains = {line["lineageId"]: line for line in data["lineages"]}
    facts = {f["fact_id"]: f for f in body["facts"]}
    original = store.tables[TABLE][0]["source_id"]
    assert {s["sourceId"] for s in data["sources"]} == {original, CHILD}
    for feature in features:
        table, source = (
            (RESI, CHILD) if feature["series"] == MONTHLY else (TABLE, original)
        )
        assert feature["source_id"] == source
        for slot in ("fact_id", "deal_count_fact_id"):
            chain = chains[facts[feature[slot]]["lineage_ref"]]
            assert chain["tableName"] == table
            assert chain["sourceIds"] == [source]


def test_residential_server_order(service):
    _, features, _ = sales(service)
    assert [f.get("series") for f in features] == [ANNUAL] * 8 + [MONTHLY] * 9
    assert [f["feature_id"] for f in residential(features)] == [
        ":".join((RESI, unit, "INVENTED-district-" + key, month))
        for unit in ("residential_unit", "unit_invented")
        for month in ("2025-12", "2025-11", "2025-10")
        for key in "ab"
        if month != "2025-10" or (unit == "residential_unit" and key == "a")
    ]


@pytest.mark.parametrize(
    "omitted,remaining",
    [([TABLE], [MONTHLY]), ([RESI], [ANNUAL]), ([TABLE, RESI], []), (["district"], [])],
)
def test_series_omissions(service, monkeypatch, omitted, remaining):
    store = service[2]
    _, complete, _ = sales(service)
    assert {f.get("series") for f in complete} == {ANNUAL, MONTHLY}
    store.tables["release_manifest"] = [
        r for r in store.tables["release_manifest"] if r["table_name"] not in omitted
    ]
    fetched = []
    original = store.fetch

    def track(query, params):
        fetched.append(query.name)
        return original(query, params)

    monkeypatch.setattr(store, "fetch", track)
    body, features, _ = sales(service)
    assert ("layer_property_resi" in fetched) == (RESI not in omitted)
    assert ("layer_property_prices" in fetched) == (TABLE not in omitted)
    assert ("layer_district_geometry" in fetched) == ("district" not in omitted)
    assert {f.get("series") for f in features} == set(remaining)
    assert body["status"] == ("ok" if remaining else "NO_DATA")
    if not remaining:
        assert body["facts"] == []


def test_declared_residential_table_must_exist(service):
    client, _, store, _ = service
    store.tables.pop(RESI)
    response = client.get(PATH)
    assert response.status_code == 500
    assert response.json()["error"]["message_key"] == "input_key_missing"


def test_residential_credit_excludes_other_registered_sources(service):
    store = service[2]
    store.tables[TABLE] = []
    store.tables[RESI] = store.tables[RESI][:1]
    line = next(r for r in store.tables["fact_lineage"] if r["table_name"] == RESI)
    other = next(r for r in store.tables["source_registry"] if r["source_id"] != CHILD)
    store.tables["fact_lineage"] = [
        *store.tables["fact_lineage"],
        {**line, "source_id": other["source_id"]},
    ]
    body, features, _ = sales(service)
    assert body["payload"].get("withheld") == [{"reason_key": "source_missing"}]
    assert (features, body["facts"], body["status"]) == ([], [], "NO_DATA")


def test_monthly_geometry_and_name_come_from_the_district(service):
    store = service[2]
    store.tables["district"][0]["name_en"] = "INVENTED renamed district"
    _, features, _ = sales(service)
    monthly = residential(features)
    assert monthly
    assert monthly[0]["name_segments"] == [
        {"kind": "plain", "text": "INVENTED renamed district"}
    ]
    assert monthly[0]["ring"] == features[0]["ring"]
