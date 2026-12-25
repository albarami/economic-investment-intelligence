"""One monthly series on its own geography, through the mounted ASGI route."""

from dataclasses import replace
from urllib.parse import urlencode

import public_release_fixture as fixture
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from product.tests.public_http_support import Client
from product.tests.test_mounted_release_http import load_cards
from product.tests.test_mounted_release_http import mounted as mounted
from product.tests.test_mounted_release_http import unasked as unasked
from shapely.geometry import MultiPolygon, Polygon
from source_geometry_support import zone_ring

from eii_product.store.protocol import QueryResult

PATH = "/api/layers/construction_pipeline"
BOUNDARY = "invented-frame"
WEST = [[0, 0], [1.5, 0], [1.5, 3], [0, 3], [0, 0]]
EAST = [[1.5, 0], [3, 0], [3, 3], [1.5, 3], [1.5, 0]]


def _permits(row):
    def permit(code, period, count, **overrides):
        base = dict(
            row,
            municipality_code=code,
            period=period,
            document_type="building_permit",
            permit_type="New Building",
            building_type="all",
            document_count=count,
        )
        return dict(base, **overrides)

    return (
        permit("west", "2023-12", 180),
        permit("east", "2023-12", 72),
        permit("west", "2016-01", 39),
        permit("west", "2023", 430),
        permit("east", "2024", 510),
        permit("west", "2023-12", 900, permit_type="Extension"),
        permit("west", "2023-12", 901, building_type="House"),
        permit("east", "2023-12", 902, document_type="completion_certificate"),
        permit("east", "2025-01", 903, permit_type="Extension"),
        permit("west", "2025-02", 904, building_type="House"),
        permit("west", "2025-03", 905, document_type="completion_certificate"),
    )


def _tables():
    for table in fixture._resolve_tables():
        rows = table.rows
        if table.name == "pub_building_permits":
            rows = _permits(rows[0])
        elif table.name == "municipality":
            rows = tuple(
                dict(
                    rows[0],
                    municipality_code=code,
                    name_en=name,
                    name_ar=arabic,
                    source_id=BOUNDARY,
                    geometry=Polygon(ring).wkb,
                )
                for code, name, arabic, ring in (
                    ("west", "Invented West", "الغرب الافتراضي", WEST),
                    ("east", "Invented East", "الشرق الافتراضي", EAST),
                )
            )
        elif table.name == "source_registry":
            rows = (*rows, dict(rows[0], **_credit()))
        elif table.name == "fact_lineage":
            rows = tuple(
                dict(row, source_id=BOUNDARY)
                if row["table_name"] == "municipality"
                else row
                for row in rows
            )
        yield replace(table, rows=rows)


def _credit():
    return dict(
        source_id=BOUNDARY,
        publisher="Invented cartographer",
        title="Invented municipal outlines",
        licence_basis="portal_terms",
        terms_words="INVENTED municipal outline terms",
        terms_read_on="2025-04-13",
        sha256="cd" * 32,
    )


@pytest.fixture(scope="module")
def permit_release(tmp_path_factory):
    folder = tmp_path_factory.mktemp("permit-map")
    sources = fixture._cards_sources()
    outline = {key: value for key, value in _credit().items() if key in sources[0]}
    identity = fixture.write_public_only(
        folder,
        fixture._scalars(),
        (*sources, dict(sources[0], **outline)),
        tuple(_tables()),
    )
    return load_cards(folder, identity)


@pytest.fixture(scope="module")
def loaded(permit_release):
    return permit_release


def _area(client, left=0.25, right=1.25):
    ring = [[left, 1], [right, 1], [right, 2], [left, 2], [left, 1]]
    shape = client.post(
        "/api/areas/shapes",
        json={"geometry": {"type": "Polygon", "coordinates": [ring]}},
    ).json()
    result = client.post("/api/tools/make_area", json=shape).json()
    assert result.get("status") == "OK", result
    return result["payload"]["area_id"]


def _answer(client, **params):
    return client.get(PATH + "?" + urlencode(params)).json()


def _layer(body):
    return body.get("payload", {}).get("layers", [{}])[0]


def _chain(client, fact):
    return client.get("/api/facts/" + fact["fact_id"] + "/lineage")


def test_p1_published_geography(mounted):
    client, *_ = mounted
    body = _answer(client)
    layer = _layer(body)
    features = {f["geography_code"]: f for f in layer.get("features", [])}
    assert set(features) == {"municipality:west", "municipality:east"}, body
    facts = {f["fact_id"]: f for f in body["facts"]}
    for code, ring, count in (("west", WEST, 180), ("east", EAST, 72)):
        feature = features["municipality:" + code]
        assert feature["geometry"] == {"type": "Polygon", "coordinates": [ring]}
        assert feature["boundary_source_id"] == BOUNDARY
        assert feature["source_id"] == fixture.SOURCE_ID
        fact = facts[feature["fact_id"]]
        assert fact["value"] == count
        assert fact["geography"]["public_code"] == feature["geography_code"]
        assert fact["provenance"] == "public"
        assert fact["evidence_status"] == feature["evidence_status"] == "observed"
        assert _chain(client, fact).json()["lineage"]["sourceIds"] == [
            fixture.SOURCE_ID
        ]
    assert layer["boundary_method"] == fixture.LINEAGE_TRANSFORM
    assert {r["sourceId"] for r in body["payload"]["sources"]} == {
        BOUNDARY,
        fixture.SOURCE_ID,
    }


def test_p2_exact_series(mounted):
    client, *_ = mounted
    body = _answer(client, month_key="2023-12")
    assert sorted(f["value"] for f in body.get("facts", [])) == [72, 180], body
    assert len(_layer(body)["features"]) == 2
    assert _layer(body)["months"] == ["2016-01", "2023-12"]


def _invalid(response):
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_ARGUMENT"


def test_p3_month(mounted):
    client, *_ = mounted
    latest = _answer(client)
    assert _layer(latest).get("month") == "2023-12", latest
    assert latest == _answer(client, month_key="2023-12")
    old = _answer(client, month_key="2016-01")
    assert [(f["period"], f["value"]) for f in old["facts"]] == [("2016-01", 39)]
    absent = _answer(client, month_key="2022-01")
    assert absent["status"] == "NO_DATA"
    assert absent["facts"] == []
    for query in ("month_key=", "month_key=2023-12&month_key=2023-12", "x=y"):
        _invalid(client.get(PATH + "?" + query))
    _invalid(client.get("/api/layers/parcels?month_key=2023-12"))


@settings(max_examples=12, derandomize=True)
@given(st.integers(13, 99))
def test_bad_months(mounted, month):
    _invalid(mounted[0].get(f"{PATH}?month_key=2023-{month}"))


def test_p3b_no_years(mounted):
    client, *_ = mounted
    body = _answer(client, area_id=_area(client))
    assert _layer(body).get("months") == ["2016-01", "2023-12"], body
    assert {f["period"] for f in body["facts"]} == {"2023-12"}
    _invalid(client.get(PATH + "?month_key=2024"))


def test_p4_estimate_and_credits(mounted):
    client, *_ = mounted
    area = _area(client)
    body = _answer(client, area_id=area, month_key="2023-12")
    estimates = [f for f in body.get("facts", []) if "area_id" in f["geography"]]
    assert len(estimates) == 1, body
    fact = estimates[0]
    assert fact["evidence_status"] == "inferred"
    assert fact["value"] == 40
    assert fact["period"] == "2023-12"
    assert fact["geography"]["area_id"] == area
    assert fact["geography"]["apportioned_from"] == "municipality:west"
    assert fact["caveat_keys"] == ["apportioned_estimate"]
    feature = _layer(body)["features"][-1]
    assert feature["fact_id"] == fact["fact_id"]
    assert feature["apportioned_from"] == "municipality:west"
    assert feature["evidence_status"] == "inferred"
    assert feature["method_id"] == "area@C18-v1"
    assert feature["feature_id"] == body["payload"]["selected_feature_id"]
    chain = _chain(client, fact).json()
    assert chain["lineage"]["method"] == "area"
    assert chain["lineage"]["methodVersion"] == "C18-v1"
    assert chain["lineage"]["tableName"] == "pub_building_permits"
    assert {s["sourceId"]: s["sha256"] for s in chain["sources"]} == {
        BOUNDARY: "cd" * 32,
        fixture.SOURCE_ID: fixture.SOURCE_SHA,
    }
    assert _chain(Client(client.app), fact).json()["error"]["code"] == "NOT_FOUND"


def _no_estimate(body, reason, count):
    assert _layer(body).get("area_reason") == reason, body
    assert len(body["facts"]) == len(_layer(body)["features"]) == count
    assert all(f["evidence_status"] == "observed" for f in body["facts"])


def test_p5_crossing_including_missing_row(mounted):
    client, *_ = mounted
    area = _area(client, 0.75, 1.75)
    _no_estimate(_answer(client, area_id=area), "multiple_municipalities", 2)
    _no_estimate(
        _answer(client, area_id=area, month_key="2016-01"),
        "multiple_municipalities",
        1,
    )


def test_p6_missing_and_outside(mounted, monkeypatch):
    client, store, _ = mounted
    area = _area(client, 1.75, 2.75)
    body = _answer(client, area_id=area, month_key="2016-01")
    _no_estimate(body, "NO_DATA", 1)
    (entry,) = _layer(body)["not_ranked"]
    assert entry["geometry"] == {"type": "Polygon", "coordinates": [EAST]}
    assert entry["reason_key"] == "missing_input"
    assert "fact_id" not in entry
    assert body["facts"][0]["value"] == 39
    # The returned shape remains valid on make_area's land. Only the layer
    # projection loses its eastern polygon, so the drawing now misses it.
    fetch = store.fetch

    def west_only(query, params):
        result = fetch(query, params)
        if query.name == "construction_pipeline_municipalities":
            return QueryResult(
                result.columns, tuple(r for r in result.rows if r[0] == "west")
            )
        return result

    monkeypatch.setattr(store, "fetch", west_only)
    _no_estimate(_answer(client, area_id=area, month_key="2016-01"), "NO_DATA", 1)


def test_p7_area_scope(mounted):
    client, *_ = mounted
    area = _area(client)
    accepted = client.get(PATH + "?" + urlencode({"area_id": area}))
    assert accepted.status_code == 200, accepted.text
    _invalid(Client(client.app).get(PATH + "?area_id=" + area))
    _invalid(client.get(PATH + "?area_id=bad"))
    _invalid(client.get(PATH + "?area_id=" + area[:-64] + "d" * 64))
    _invalid(
        client.get(
            PATH
            + "?area_id="
            + area.split("/polygon/")[0]
            + "/distance/250/none/1.000000/1.000000"
        )
    )
    _invalid(client.get(PATH + "?area_id=" + area + "&area_id=" + area))
    _invalid(client.get(PATH + "?geometry=Polygon"))
    _invalid(client.get("/api/layers/parcels?area_id=" + area))
    _invalid(client.get("/api/layers/night_lights?area_id=" + area))


@pytest.mark.parametrize("source", [BOUNDARY, fixture.SOURCE_ID])
def test_p8_incomplete_credit(unasked, monkeypatch, source):
    client, store, _ = unasked
    fetch = store.fetch

    def incomplete(query, params):
        result = fetch(query, params)
        if query.name != "sector_facts_sources" or source not in params["sources"]:
            return result
        return QueryResult(
            result.columns,
            tuple(
                tuple(
                    None if c == "terms_words" else v
                    for c, v in zip(result.columns, row, strict=True)
                )
                for row in result.rows
            ),
        )

    monkeypatch.setattr(store, "fetch", incomplete)
    body = _answer(client)
    assert body.get("status") == "NO_DATA", body
    assert body["payload"]["withheld"] == [{"reason_key": "chain_refused"}]
    assert body["facts"] == _layer(body)["features"] == []


def test_p7_coordinate_bearing_pin_is_not_a_drawing(mounted):
    client, *_ = mounted
    pin = client.post(
        "/api/tools/make_area",
        json={"latitude": 1, "longitude": 1, "mode": "distance", "cutoff": 250},
    ).json()
    assert pin["status"] == "OK"
    _invalid(client.get(PATH + "?area_id=" + pin["payload"]["area_id"]))


def test_absent_polygons(unasked, monkeypatch):
    client, store, _ = unasked
    fetch = store.fetch

    def empty(query, params):
        result = fetch(query, params)
        if query.name == "construction_pipeline_municipalities":
            return QueryResult(result.columns, ())
        return result

    monkeypatch.setattr(store, "fetch", empty)
    body = _answer(client)
    assert body.get("status") == "NO_DATA", body
    assert body["facts"] == _layer(body)["features"] == []


# One ring over the earlier 65,536-position limit; the raised limit must keep it.
_LARGE_RING_POSITIONS = 65_537
_ISLAND = [(2, 0), (3, 0), (3, 1), (2, 1), (2, 0)]


def test_municipality_ring_over_former_limit_is_served(unasked, monkeypatch):
    client, store, _ = unasked
    outline = MultiPolygon(
        [Polygon(zone_ring(_LARGE_RING_POSITIONS)), Polygon(_ISLAND)]
    )
    geometry_hex = outline.wkb.hex().upper()
    expected = {
        "type": "MultiPolygon",
        "coordinates": [
            [[list(point) for point in part.exterior.coords]] for part in outline.geoms
        ],
    }
    fetch = store.fetch

    def large_west(query, params):
        result = fetch(query, params)
        if query.name != "construction_pipeline_municipalities":
            return result
        rows = tuple(
            (row[0], row[1], row[2], geometry_hex, row[4]) if row[0] == "west" else row
            for row in result.rows
        )
        return QueryResult(result.columns, rows)

    monkeypatch.setattr(store, "fetch", large_west)
    response = client.get(PATH)
    assert response.status_code == 200, response.text
    features = {
        feature["geography_code"]: feature
        for feature in _layer(response.json()).get("features", [])
    }
    geometry = features["municipality:west"]["geometry"]
    assert geometry["type"] == "MultiPolygon"
    assert len(geometry["coordinates"]) == 2
    assert len(geometry["coordinates"][0][0]) == _LARGE_RING_POSITIONS
    assert geometry == expected


def test_refused_calculation_does_not_escape(mounted, monkeypatch):
    from eii_core.calc.apportion import Result

    client, *_ = mounted
    area = _area(client)
    monkeypatch.setattr(
        "eii_product.api.construction_pipeline.apportion", lambda *_: Result("REFUSED")
    )
    body = _answer(client, area_id=area)
    assert body["error"]["code"] == "INTERNAL"
    assert body["error"]["message_key"] == "chain_refused"
