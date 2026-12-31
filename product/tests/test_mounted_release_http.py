"""Mounted invented release: HTTP contracts, loaded provenance and refusal plants."""

import json
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest
from product.tests.public_http_support import Client
from public_release_fixture import build_fixture
from test_live_public_release_load import _RecordingPostgres

from eii_product.api.app import create_app
from eii_product.api.public_layers import PUBLIC_LAYER_KEYS
from eii_product.api.startup import ServingPolicy, developer_policy
from eii_product.config import ConfigError
from eii_product.ledger.local import LocalLedger
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.loader import _parquet_rows, run_load
from eii_product.store.protocol import QueryResult
from eii_product.store.receipt import ReceiptRefusal
from eii_product.store.registry import PACKAGED
from eii_product.store.release_check import check_release, manifest_rows


@pytest.fixture(scope="module")
def loaded(tmp_path_factory):
    folder = tmp_path_factory.mktemp("mounted-public")
    identity = build_fixture(folder, cards=True)
    yield load_cards(folder, identity)


def load_cards(folder, identity):
    checked = check_release(folder)
    reader = duckdb.connect()
    try:
        rows = {
            entry["name"]: _parquet_rows(
                folder / entry["file"], checked.schemas[entry["name"]], reader
            )
            for entry in checked.document["tables"]
        }
    finally:
        reader.close()
    rows["release_manifest"] = manifest_rows(checked.document)
    connection = _RecordingPostgres(rows, names=tuple(rows), columns=checked.schemas)
    assert (
        run_load(
            folder,
            host="invented.invalid",
            port=1,
            database="INVENTED",
            connect=lambda **kw: connection,
        )
        == 0
    )
    return folder, identity, rows


@pytest.fixture(scope="module")
def mounted(loaded, tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("mounted-ledger")
    folder, identity, rows = loaded
    store = EmbeddedStore(folder / "release.duckdb", identity, PACKAGED)
    ledger = LocalLedger(tmp_path / "ledger.sqlite")
    app = create_app(
        Path("product/tests/fixtures/tiles"),
        store=store,
        ledger=ledger,
        fc_setting_reader=lambda: None,
        release_dir=folder,
        startup_policy=developer_policy(folder),
    )
    yield Client(app), store, rows
    ledger.close()
    store.close()


@pytest.fixture
def unasked(mounted, loaded, tmp_path):
    """The store and rows of `mounted` behind an application that made no layer yet.

    An application keeps each finished layer (decision 0226), so a test that
    changes what the store answers asks this one.
    """
    _client, store, rows = mounted
    ledger = LocalLedger(tmp_path / "unasked.sqlite")
    app = create_app(
        Path("product/tests/fixtures/tiles"),
        store=store,
        ledger=ledger,
        fc_setting_reader=lambda: None,
        release_dir=loaded[0],
        # The start of `mounted` has verified this release.
        startup_policy=ServingPolicy("development", store.release_id, lambda: None),
    )
    yield Client(app), store, rows
    ledger.close()


def test_mounted_release_closed_projection(mounted):
    client, store, rows = mounted
    response = client.get(
        "/api/release", headers={"Origin": "https://invented.invalid"}
    )
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "release_id",
        "release_kind",
        "rules_version_id",
        "tables",
        "artefacts",
        "hour_keys",
        "day_keys",
        "month_keys",
        "basemap_url",
    }
    assert body["release_id"] == store.release_id
    assert body["release_kind"] == "public_only"
    assert body["rules_version_id"] == rows["release_manifest"][0]["rules_version_id"]
    assert body["tables"] == [
        {"releaseId": store.release_id, "tableName": r["table_name"]}
        for r in sorted(rows["release_manifest"], key=lambda r: r["table_name"])
    ]
    assert response.headers["content-type"] == "application/json"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert "access-control-allow-origin" not in response.headers


def test_land_price_range_load_read_and_unchanged_layer(mounted, loaded):
    import duckdb

    from eii_product.store.loader import _create_table

    client, store, rows = mounted
    ranges = [row for row in rows["pub_land_price"] if row["guide_price"] is None]
    assert len(ranges) == 1
    assert (ranges[0]["guide_price_low"], ranges[0]["guide_price_high"]) == (
        Decimal("300.00"),
        Decimal("400.00"),
    )
    checked = check_release(loaded[0])
    columns = checked.schemas["pub_land_price"]
    for name in ("guide_price", "guide_price_low", "guide_price_high"):
        column = next(column for column in columns if column.name == name)
        assert column.logical_type == "decimal(12,2)" and column.nullable
        assert f'"{name}" numeric(12,2) NULL' in _create_table(
            "invented", "pub_land_price", columns
        )
    with duckdb.connect(str(loaded[0] / "release.duckdb"), read_only=True) as db:
        types = {
            row[0]: row[1] for row in db.execute("DESCRIBE pub_land_price").fetchall()
        }
        assert {
            types[name]
            for name in ("guide_price", "guide_price_low", "guide_price_high")
        } == {"DECIMAL(12,2)"}
        assert db.execute(
            "SELECT guide_price, guide_price_low, guide_price_high FROM pub_land_price WHERE guide_price IS NULL"
        ).fetchall() == [(None, Decimal("300.00"), Decimal("400.00"))]
    query = PACKAGED.lookup("layer_land_prices")
    result = store.fetch(query, {})
    assert result.columns == (
        "district_key",
        "period",
        "use_category",
        "guide_price",
        "guide_price_low",
        "guide_price_high",
        "price_basis",
        "source_id",
        "geometry",
        "outline_relation",
    )
    assert len(result.rows) == 13
    assert sum(row[3] is None for row in result.rows) == 1
    bounds = [row[4:6] for row in result.rows if row[3] is None]
    assert bounds == [(Decimal("300.00"), Decimal("400.00"))]
    # The store normalises whole decimals to integers after the query.
    spec = PACKAGED.get(query.name)
    assert spec is not None
    with duckdb.connect(str(loaded[0] / "release.duckdb"), read_only=True) as db:
        raw = [r[4:6] for r in db.execute(spec.text).fetchall() if r[3] is None]
    assert raw == bounds
    assert all(isinstance(end, Decimal) for end in raw[0])
    assert all(row[4:6] == (None, None) for row in result.rows if row[3] is not None)
    answer = client.get("/api/layers/land_prices").json()
    assert answer["status"] == "ok"
    from product.tests.test_public_layers_http import check_extra_guide_use

    assert len(answer["facts"]) == 28
    check_extra_guide_use(answer)
    assert len(answer["facts"]) == 24
    features = answer["payload"]["layers"][0]["features"]
    assert len(features) == 12
    slots = {
        "fact_id": "guide_price_class",
        "published_price_fact_id": "guide_price_published",
    }
    assert {f["fact_id"] for f in answer["facts"]} == {
        feature[slot] for feature in features for slot in slots
    }
    for slot, metric in slots.items():
        assert len({feature[slot] for feature in features}) == 12
        chain = client.get("/api/facts/" + features[0][slot] + "/lineage").json()
        assert chain["binding"]["metricKey"] == metric
        assert chain["lineage"]["tableName"] == "pub_land_price"
    assert "invented_range" not in json.dumps(answer)


@pytest.mark.parametrize("extra_use", [False, True])
def test_mounted_range_opens_each_bound(unasked, monkeypatch, extra_use):
    from shapely.geometry import Polygon, box

    client, store, _ = unasked
    fetch = store.fetch

    def range_for_residential(query, params):
        result = fetch(query, params)
        if query.name != "layer_land_prices":
            return result
        rows = [
            ("INVENTED-district-b", row[1], "invented_residential", *row[3:])
            if row[2] == "invented_range"
            else row
            for row in result.rows
        ]
        if extra_use:
            for i, row in enumerate(rows):
                if row[0] == "INVENTED-district-b" and row[3] is None:
                    rows[i] = (*row[:-2], box(5, 5, 6, 6).wkb_hex, row[-1])
            single = next(row for row in rows if row[0] == "INVENTED-district-a")
            rows.append((*single[:2], "invented_studio", *single[3:]))
        return QueryResult(result.columns, tuple(rows))

    monkeypatch.setattr(store, "fetch", range_for_residential)
    body = client.get("/api/layers/land_prices").json()
    layer = body["payload"]["layers"][0]
    district = layer["not_ranked"][0]
    assert district.get("use_states")
    if extra_use:
        code = "district:INVENTED-district-b"
        assert district["feature_id"] == code + ":invented_residential"
        assert district["district_code"] == code
        assert district["available_uses"] == ["invented_commercial"]
        assert len(layer["not_ranked"]) == 9
        assert len(layer["features"]) == 13
        assert Polygon(district["ring"]).equals(box(5, 5, 6, 6))
        state, missing = district["use_states"]
        assert missing == {
            "use_category": "invented_studio",
            "reason_key": "no_price_for_this_use",
        }
    else:
        (state,) = district["use_states"]
    for slot, metric in (
        ("low_fact_id", "guide_price_low"),
        ("high_fact_id", "guide_price_high"),
        ("published_low_fact_id", "guide_price_low_published"),
        ("published_high_fact_id", "guide_price_high_published"),
    ):
        chain = client.get("/api/facts/" + state[slot] + "/lineage").json()
        assert chain["binding"]["metricKey"] == metric
        assert chain["lineage"]["tableName"] == "pub_land_price"


@pytest.mark.parametrize("key", PUBLIC_LAYER_KEYS)
def test_emitted_fact_chain_comes_from_loaded_rows(mounted, key):
    pages = json.loads(
        Path("product/src/eii_product/api/source_pages.json").read_text()
    )
    client, store, rows = mounted
    body = client.get("/api/layers/" + key).json()
    assert body["facts"]
    for fact in body["facts"]:
        response = client.get("/api/facts/" + fact["fact_id"] + "/lineage")
        assert response.status_code == 200
        chain = response.json()
        assert set(chain) == {"fact_id", "release_id", "lineage", "sources", "binding"}
        assert chain["fact_id"] == fact["fact_id"]
        assert chain["release_id"] == store.release_id
        line = chain["lineage"]
        held = [
            r for r in rows["fact_lineage"] if r["lineage_id"] == fact["lineage_ref"]
        ]
        assert line["tableName"] == held[0]["table_name"]
        assert line["method"] + "@" + line["methodVersion"] == held[0]["transform"]
        assert line["sourceIds"] == sorted({r["source_id"] for r in held})
        for source in chain["sources"]:
            original = next(
                r
                for r in rows["source_registry"]
                if r["source_id"] == source["sourceId"]
            )
            assert source == dict(
                sourceId=original["source_id"],
                kind=original["kind"],
                inputClass="public",
                publisher=original["publisher"],
                datasetOrPage=original["title"],
                licenceOrTerms=original["licence"],
                licenceBasis=original["licence_basis"],
                termsWords=original["terms_words"],
                termsReadOn=original["terms_read_on"],
                retrievalDate=str(original["retrieved_on"]),
                sha256=original["sha256"],
                publisherPage=pages.get(source["sourceId"].split("/")[0]),
            )
        assert chain["binding"]["metricKey"]
        assert "value" not in chain["binding"]


@pytest.mark.parametrize(
    "name",
    ("bad", "f_" + "a" * 31, "f_" + "A" * 32, "f_" + "a" * 1000, "%2e%2e%2fsecret"),
)
def test_malformed_fact_ids_refused(mounted, name):
    client, *_ = mounted
    response = client.get("/api/facts/" + name + "/lineage")
    assert response.status_code == (404 if "%2f" in name else 422)
    assert "value" not in response.json()


def test_foreign_fact_never_decodes_identifier(mounted):
    client, *_ = mounted
    assert client.get("/api/facts/f_" + "e" * 32 + "/lineage").status_code == 404


@pytest.mark.parametrize(
    "path", ("/api/release", "/api/facts/f_" + "a" * 32 + "/lineage")
)
def test_gets_refuse_query_and_body(mounted, path):
    client, *_ = mounted
    assert client.get(path + "?extra=INVENTED").status_code == 422
    assert client.request("GET", path, b"{}").status_code == 422


@pytest.mark.parametrize(
    "column,changed",
    (
        ("sha256", "cd" * 32),
        ("transform", "invented.fabricated@v9"),
        ("table_name", "pub_land_price"),
        ("input_class", "synthetic"),
        ("publisher", ""),
        ("licence", ""),
        ("licence_basis", None),
        ("terms_words", None),
        ("terms_read_on", None),
        ("title", ""),
        ("retrieved_on", None),
        ("kind", "synthetic_feed"),
        ("release_id", "ef" * 32),
    ),
)
def test_corrupt_loaded_chain_refuses_value_and_geometry(
    unasked, monkeypatch, column, changed
):
    client, store, _rows = unasked
    fetch = store.fetch

    def altered(query, params):
        result = fetch(query, params)
        if column == "sha256" and query.name != "sector_facts_sources":
            return result
        if column == "table_name" and query.name == "public_release_manifest":
            return result
        if column not in result.columns:
            return result
        index = result.columns.index(column)
        return QueryResult(
            result.columns,
            tuple(
                tuple(changed if i == index else v for i, v in enumerate(row))
                for row in result.rows
            ),
        )

    monkeypatch.setattr(store, "fetch", altered)
    response = client.get("/api/layers/parcels")
    assert response.status_code != 200 or (
        response.json()["facts"] == []
        and response.json()["payload"]["layers"][0]["features"] == []
    )


def test_unverified_mount_and_pending_receipt_refuse(loaded, mounted, tmp_path):
    folder, _identity, _ = loaded
    store = mounted[1]
    ledger = LocalLedger(tmp_path / "ledger.sqlite")
    try:
        app = create_app(
            Path("product/tests/fixtures/tiles"),
            store=store,
            ledger=ledger,
            fc_setting_reader=lambda: None,
        )
        assert Client(app).get("/api/release").status_code == 503
        receipt_path = folder / "load_receipt.json"
        original = receipt_path.read_text()
        pending = json.loads(original)
        pending["state"] = "pending"
        try:
            receipt_path.write_text(json.dumps(pending))
            with pytest.raises(ReceiptRefusal, match="receipt_not_complete"):
                create_app(
                    Path("product/tests/fixtures/tiles"),
                    store=store,
                    ledger=ledger,
                    release_dir=folder,
                    startup_policy=developer_policy(folder),
                    fc_setting_reader=lambda: None,
                )
        finally:
            receipt_path.write_text(original)
    finally:
        ledger.close()


@pytest.mark.parametrize("target", ("summary", "project"))
def test_unknown_response_property_and_sanitized_failures(mounted, monkeypatch, target):
    client, *_ = mounted
    body = client.get("/api/layers/parcels").json()
    fact = body["facts"][0]
    mount = client.app.state.release_mount
    original = getattr(mount, target)

    def unknown(*args):
        return {**original(*args), "INVENTED-extra": "INVENTED-secret-path-query"}

    monkeypatch.setattr(mount, target, unknown)
    path = (
        "/api/release"
        if target == "summary"
        else "/api/facts/" + fact["fact_id"] + "/lineage"
    )
    response = client.get(path)
    assert response.status_code == 500
    assert set(response.json()) == {"error"}
    assert "INVENTED-secret-path-query" not in response.text


def test_opaque_lineage_is_not_a_table_name(mounted):
    client, *_ = mounted
    response = client.get("/api/layers/parcels")
    assert response.status_code == 200
    body = response.json()
    fact = body["facts"][0]
    chain = client.get("/api/facts/" + fact["fact_id"] + "/lineage").json()
    assert fact["lineage_ref"] == "lin_pub_parcel_invented_suffix"
    assert chain["lineage"]["tableName"] == "pub_parcel"


def test_foreign_release_and_unbound_metric_cannot_register(mounted):
    from eii_core.facts import Fact
    from eii_product.api.release import Binding

    client, *_ = mounted
    body = client.get("/api/layers/parcels").json()
    fact = Fact.model_validate(body["facts"][0])
    mount = client.app.state.release_mount
    with pytest.raises(ValueError, match="chain_refused"):
        mount.register(
            [
                (
                    fact.model_copy(update={"release_id": "ef" * 32}),
                    Binding(metricKey="parcel_area", qualifiers={}),
                )
            ]
        )
    with pytest.raises(ValueError, match="metric_unbound"):
        mount.register([(fact, Binding(metricKey="", qualifiers={}))])


@pytest.mark.parametrize(
    "name",
    (
        "public_release_manifest",
        "public_lineage_for_table",
        "sector_facts_lineage",
        "sector_facts_sources",
    ),
)
def test_each_absent_named_chain_link_refuses_geometry(unasked, monkeypatch, name):
    client, store, _ = unasked
    original = store.fetch

    def missing(query, params):
        result = original(query, params)
        return QueryResult(result.columns, ()) if query.name == name else result

    monkeypatch.setattr(store, "fetch", missing)
    response = client.get("/api/layers/parcels")
    assert response.status_code != 200 or response.json()["facts"] == []


@pytest.mark.parametrize(
    "tool,args",
    (
        ("night_lights", {"month_key": "2026-03"}),
        ("population_age_sex", {"split": "sex"}),
        ("venue_busyness", {"place_keys": ["INVENTED-venue-a"], "weekday": "monday"}),
    ),
)
def test_card_facts_keep_envelope_and_transport_binding(mounted, tool, args):
    from product.tests.test_tools_http import KEYS

    client, *_ = mounted
    if tool != "venue_busyness":
        shape = client.post(
            "/api/areas/shapes",
            json={
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[0.5, 0.5], [2.5, 0.5], [2.5, 2.5], [0.5, 2.5], [0.5, 0.5]]
                    ],
                }
            },
        ).json()["shape_id"]
        area = client.post("/api/tools/make_area", json={"shape_id": shape}).json()[
            "payload"
        ]["area_id"]
        args = {**args, "area_id": area}
    response = client.post("/api/tools/" + tool, json=args)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == KEYS and body["facts"]
    for fact in body["facts"]:
        chain = client.get("/api/facts/" + fact["fact_id"] + "/lineage").json()
        assert chain["fact_id"] == fact["fact_id"]
        for source in chain["sources"]:
            original = next(
                row
                for row in mounted[2]["source_registry"]
                if row["source_id"] == source["sourceId"]
            )
            assert source.get("licenceBasis") == original["licence_basis"]
            assert source.get("termsWords") == original["terms_words"]
            assert source.get("termsReadOn") == original["terms_read_on"]
        binding = chain["binding"]
        assert binding["metricKey"] in {
            "night_lights_radiance",
            "population_grid_people",
            "venue_busyness_index",
        }
        assert set(binding) == {"metricKey", "presentation", "qualifiers"}
        assert set(fact) == {
            "fact_id",
            "value",
            "unit",
            "period",
            "geography",
            "provenance",
            "input_classes",
            "evidence_status",
            "reliability",
            "coverage_keys",
            "caveat_keys",
            "label_en",
            "label_ar",
            "lineage_ref",
            "release_id",
        }
        assert "value" not in body["payload"]
    _assert_a8_g_payload_holds_no_number(body["payload"])


def _assert_a8_g_payload_holds_no_number(
    value: object, path: tuple[object, ...] = ()
) -> None:
    """A8 (g) keeps numbers in facts. These cards have no drawing geometry."""
    if type(value) is bool:
        return
    assert type(value) not in (int, float, Decimal), path
    if type(value) is dict:
        for key, item in value.items():
            _assert_a8_g_payload_holds_no_number(item, (*path, key))
        return
    if type(value) in (list, tuple):
        for index, item in enumerate(value):
            _assert_a8_g_payload_holds_no_number(item, (*path, index))


def test_a8_g_rejects_number_under_geometry() -> None:
    path = r"^\('entries', 0, 'geometry', 'count'\)"
    for count in (3, 3.0, Decimal("3")):
        with pytest.raises(AssertionError, match=path):
            _assert_a8_g_payload_holds_no_number(
                {"entries": [{"geometry": {"count": count}}]}
            )
    _assert_a8_g_payload_holds_no_number({"entries": ["3", None, True, False, [[]]]})


def test_transport_projection_record(mounted):
    """Component runner consumes real response JSON from the loaded fixture."""
    client, *_ = mounted
    body = client.get("/api/layers/zone_electricity_growth").json()
    summary = client.get("/api/release")
    assert summary.status_code == 200 and body["facts"]
    shape = client.post(
        "/api/areas/shapes",
        json={
            "geometry": {
                "type": "Polygon",
                "coordinates": [
                    [[0.5, 0.5], [2.5, 0.5], [2.5, 2.5], [0.5, 2.5], [0.5, 0.5]]
                ],
            }
        },
    ).json()["shape_id"]
    area = client.post("/api/tools/make_area", json={"shape_id": shape}).json()[
        "payload"
    ]["area_id"]
    cards = {
        tool: client.post("/api/tools/" + tool, json=args).json()
        for tool, args in (
            ("night_lights", {"area_id": area, "month_key": "2026-03"}),
            ("population_age_sex", {"area_id": area, "split": "sex"}),
            (
                "venue_busyness",
                {"place_keys": ["INVENTED-venue-a"], "weekday": "monday"},
            ),
        )
    }
    chains = {}
    for result in (body, *cards.values()):
        assert result["facts"]
        for fact in result["facts"]:
            assert (
                fact["release_id"]
                == summary.json()["release_id"]
                == mounted[1].release_id
            )
            response = client.get("/api/facts/" + fact["fact_id"] + "/lineage")
            assert response.status_code == 200
            chains[fact["fact_id"]] = response.json()
    print(
        "MOUNTED_PROJECTION="
        + json.dumps(
            dict(release=summary.json(), body=body, cards=cards, chains=chains)
        )
    )


def test_loaded_errors_never_expose_exception_text(mounted, monkeypatch, capsys):
    client, store, _ = mounted

    def failed(*args):
        raise RuntimeError("INVENTED-secret-path-query")

    monkeypatch.setattr(store, "fetch", failed)
    response = client.get("/api/release")
    assert response.status_code == 500
    assert set(response.json()["error"]) == {"code", "message_key", "error_id"}
    assert "INVENTED-secret-path-query" not in response.text + capsys.readouterr().out


@pytest.mark.parametrize(
    "field,value", (("engines", ["embedded"]), ("row_counts", {}), ("digests", {}))
)
def test_incomplete_complete_receipt_is_not_a_verified_mount(
    loaded, mounted, field, value
):
    from eii_product.api.release import MountedRelease

    folder, _, _ = loaded
    path = folder / "load_receipt.json"
    original = path.read_text()
    record = json.loads(original)
    record[field] = value
    try:
        path.write_text(json.dumps(record))
        with pytest.raises(ValueError, match="mount_unverified"):
            MountedRelease(mounted[1], folder)
    finally:
        path.write_text(original)


def test_live_projection_executes_the_inventory_on_embedded(loaded, mounted):
    import live_public_playbook as live

    _output, trace, _context = live.public_projection(mounted[1], loaded[0])
    assert set(trace) == set(live.public_query_names())


def test_venue_lineage_preserves_stored_row_citation(mounted):
    client, *_ = mounted
    result = client.post(
        "/api/tools/venue_busyness",
        json={"place_keys": ["INVENTED-venue-a"], "weekday": "monday"},
    ).json()
    entry = next(e for e in result["payload"]["entries"] if e.get("fact_id"))
    response = client.get("/api/facts/" + entry["fact_id"] + "/lineage")
    assert response.status_code == 200
    lineage = response.json()["lineage"]
    assert lineage["rowRetrievalDate"] == entry["retrieved_on"]
    assert lineage["providerUpdatedOn"] == entry["provider_updated_on"]


BUSY_TABLE = "pub_venue_busyness"
# Every key of the busyness tool's answer, and of the chain of one of its
# figures, with the path that leads to it; the items of a list share a level.
BUSY_TOOL_KEYS = {
    "/tool",
    "/call_id",
    "/release_id",
    "/engine",
    "/status",
    "/blocks",
    "/facts",
    "/facts[]/fact_id",
    "/facts[]/value",
    "/facts[]/unit",
    "/facts[]/period",
    "/facts[]/geography",
    "/facts[]/geography/kind",
    "/facts[]/geography/public_code",
    "/facts[]/provenance",
    "/facts[]/input_classes",
    "/facts[]/evidence_status",
    "/facts[]/reliability",
    "/facts[]/coverage_keys",
    "/facts[]/caveat_keys",
    "/facts[]/label_en",
    "/facts[]/label_ar",
    "/facts[]/lineage_ref",
    "/facts[]/release_id",
    "/payload",
    "/payload/entries",
    "/payload/entries[]/place_key",
    "/payload/entries[]/weekday",
    "/payload/entries[]/hour",
    "/payload/entries[]/status",
    "/payload/entries[]/reason_key",
    "/payload/entries[]/retrieved_on",
    "/payload/entries[]/provider_updated_on",
    "/payload/entries[]/fact_id",
    "/caveat_keys",
}
BUSY_CHAIN_KEYS = {
    "/fact_id",
    "/release_id",
    "/lineage",
    "/lineage/lineageId",
    "/lineage/releaseId",
    "/lineage/tableName",
    "/lineage/method",
    "/lineage/methodVersion",
    "/lineage/sourceIds",
    "/lineage/inputClasses",
    "/lineage/rowRetrievalDate",
    "/lineage/providerUpdatedOn",
    "/sources",
    "/sources[]/sourceId",
    "/sources[]/kind",
    "/sources[]/inputClass",
    "/sources[]/publisher",
    "/sources[]/datasetOrPage",
    "/sources[]/licenceOrTerms",
    "/sources[]/licenceBasis",
    "/sources[]/termsWords",
    "/sources[]/termsReadOn",
    "/sources[]/retrievalDate",
    "/sources[]/sha256",
    "/sources[]/publisherPage",
    "/binding",
    "/binding/metricKey",
    "/binding/presentation",
    "/binding/qualifiers",
    "/binding/qualifiers/day_of_week",
    "/binding/qualifiers/hour",
}


def _key_paths(value, path=""):
    if isinstance(value, dict):
        for key, inner in value.items():
            yield f"{path}/{key}"
            yield from _key_paths(inner, f"{path}/{key}")
    elif isinstance(value, list):
        for inner in value:
            yield from _key_paths(inner, path + "[]")


def test_the_busyness_answers_keep_their_keys_and_name_the_table_nowhere_new(mounted):
    client, _store, rows = mounted
    response = client.post(
        "/api/tools/venue_busyness", json={"place_keys": ["INVENTED-venue-a"]}
    )
    body = response.json()
    assert response.status_code == 200 and body["status"] == "OK"
    assert set(_key_paths(body)) == BUSY_TOOL_KEYS

    def level(prefix):
        return {
            path.removeprefix(prefix)
            for path in BUSY_TOOL_KEYS
            if path.startswith(prefix + "/")
        }

    entries = body["payload"]["entries"]
    assert {entry["status"] for entry in entries} == {"OK", "NO_DATA"}
    for entry in entries:
        absent = set() if entry["status"] == "OK" else {"/fact_id"}
        assert set(_key_paths(entry)) == level("/payload/entries[]") - absent
    assert all(set(_key_paths(fact)) == level("/facts[]") for fact in body["facts"])
    # The table's name stands in this answer only inside the lineage id of a figure.
    (ref,) = {
        row["lineage_id"]
        for row in rows["fact_lineage"]
        if row["table_name"] == BUSY_TABLE
    }
    assert {fact.pop("lineage_ref") for fact in body["facts"]} == {ref}
    assert BUSY_TABLE not in json.dumps(body)
    for fact in body["facts"]:
        answer = client.get("/api/facts/" + fact["fact_id"] + "/lineage")
        chain = answer.json()
        assert answer.status_code == 200
        assert set(_key_paths(chain)) == BUSY_CHAIN_KEYS
        # In a chain it stands where it stood: the id and the table of the chain.
        lineage = chain["lineage"]
        assert (lineage.pop("lineageId"), lineage.pop("tableName")) == (ref, BUSY_TABLE)
        assert BUSY_TABLE not in json.dumps(chain)


def test_ledger_failure_does_not_admit_an_unemitted_fact(
    loaded, mounted, tmp_path, monkeypatch
):
    from eii_product.tools.public_context_tools import venue

    folder, _, _ = loaded
    store = mounted[1]
    args = {"place_keys": ["INVENTED-venue-a"], "weekday": "wednesday"}
    expected = venue(store, args).facts[0].fact_id
    ledger = LocalLedger(tmp_path / "refusing-ledger.sqlite")
    try:
        client = Client(
            create_app(
                Path("product/tests/fixtures/tiles"),
                store=store,
                ledger=ledger,
                release_dir=folder,
                startup_policy=developer_policy(folder),
                fc_setting_reader=lambda: None,
            )
        )

        def failed(*args):
            raise RuntimeError("INVENTED-ledger-failure")

        monkeypatch.setattr(LocalLedger, "write", failed)
        assert client.post("/api/tools/venue_busyness", json=args).status_code == 500
        assert client.get("/api/facts/" + expected + "/lineage").status_code == 404
    finally:
        ledger.close()


def test_unconfigured_mount_names_no_basemap(mounted):
    summary = mounted[0].get("/api/release").json()
    assert "basemap_url" in summary
    assert summary["basemap_url"] is None


def test_configured_mount_names_the_same_origin_basemap(mounted, loaded, tmp_path):
    folder, _, _ = loaded
    store = mounted[1]
    ledger = LocalLedger(tmp_path / "map-ledger.sqlite")
    try:
        app = create_app(
            tmp_path / "tiles",
            store=store,
            ledger=ledger,
            release_dir=folder,
            startup_policy=developer_policy(folder),
            basemap_name="basemap.pmtiles",
            fc_setting_reader=lambda: None,
        )
        assert Client(app).get("/api/release").json()["basemap_url"] == (
            "/tiles/basemap.pmtiles"
        )
    finally:
        ledger.close()


@pytest.mark.parametrize(
    "name", ("../basemap.pmtiles", "other.pmtiles", "https://invented.invalid/map")
)
def test_basemap_configuration_refuses_unknown_names(name, tmp_path, mounted, loaded):
    from eii_product.api.release import MountedRelease

    with pytest.raises(ConfigError, match="basemap_name"):
        create_app(tmp_path, basemap_name=name, fc_setting_reader=lambda: None)
    with pytest.raises(ValueError, match="mount_unverified"):
        MountedRelease(mounted[1], loaded[0], basemap_name=name)


def test_structured_address_without_its_registry_source(mounted):
    client, _, rows = mounted
    assert all(r["source_id"] != "gis_address" for r in rows["source_registry"])
    response = client.post(
        "/api/address-search/structured",
        json={"zone": "71", "street": "802", "building": "9"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "missing-source"
    assert response.json()["candidates"] == []


def _assert_missing_chain_link(
    mounted, unasked, monkeypatch, queries, column, changed, reason
):
    client, store, _ = mounted
    control = client.get("/api/layers/parcels")
    assert control.status_code == 200
    emitted_id = control.json()["facts"][0]["fact_id"]
    fetch = store.fetch

    def altered(query, params):
        result = fetch(query, params)
        if query.name not in queries:
            return result
        if column is None:
            return QueryResult(result.columns, ())
        index = result.columns.index(column)
        return QueryResult(
            result.columns,
            tuple(
                tuple(changed if i == index else value for i, value in enumerate(row))
                for row in result.rows
            ),
        )

    monkeypatch.setattr(store, "fetch", altered)
    lineage = client.get("/api/facts/" + emitted_id + "/lineage")
    assert lineage.status_code == 500
    assert lineage.json()["error"]["code"] == "INTERNAL"
    assert lineage.json()["error"]["message_key"] == "chain_refused"
    layer = unasked[0].get("/api/layers/parcels")
    assert layer.status_code == 200
    body = layer.json()
    assert body["status"] == "NO_DATA"
    assert body["payload"]["withheld"] == [{"reason_key": reason}]
    assert body["facts"] == []
    assert body["payload"]["layers"][0]["features"] == []


def test_b1_non_public_lineage_refuses_value_and_geometry(
    mounted, unasked, monkeypatch
):
    _assert_missing_chain_link(
        mounted,
        unasked,
        monkeypatch,
        ("public_lineage_for_table", "sector_facts_lineage"),
        "input_class",
        "synthetic",
        "lineage_class_invalid",
    )


def test_b2_release_table_missing_refuses_value_and_geometry(
    mounted, unasked, monkeypatch
):
    _assert_missing_chain_link(
        mounted,
        unasked,
        monkeypatch,
        ("public_lineage_for_table", "sector_facts_lineage"),
        "table_name",
        "",
        "lineage_table_missing",
    )


def test_b3_method_version_missing_refuses_value_and_geometry(
    mounted, unasked, monkeypatch
):
    _assert_missing_chain_link(
        mounted,
        unasked,
        monkeypatch,
        ("public_lineage_for_table", "sector_facts_lineage"),
        "transform",
        "",
        "lineage_transform_missing",
    )


def test_b4_source_missing_refuses_value_and_geometry(mounted, unasked, monkeypatch):
    _assert_missing_chain_link(
        mounted,
        unasked,
        monkeypatch,
        ("sector_facts_sources",),
        None,
        None,
        "source_missing",
    )


def test_b5_source_publisher_missing_refuses_value_and_geometry(
    mounted, unasked, monkeypatch
):
    _assert_missing_chain_link(
        mounted,
        unasked,
        monkeypatch,
        ("sector_facts_sources",),
        "publisher",
        "",
        "source_publisher_missing",
    )


def test_b6_source_title_missing_refuses_value_and_geometry(
    mounted, unasked, monkeypatch
):
    _assert_missing_chain_link(
        mounted,
        unasked,
        monkeypatch,
        ("sector_facts_sources",),
        "title",
        "",
        "source_title_missing",
    )


def test_b7_source_licence_missing_refuses_value_and_geometry(
    mounted, unasked, monkeypatch
):
    _assert_missing_chain_link(
        mounted,
        unasked,
        monkeypatch,
        ("sector_facts_sources",),
        "licence",
        "",
        "source_licence_missing",
    )


def test_b8_source_licence_basis_missing_refuses_value_and_geometry(
    mounted, unasked, monkeypatch
):
    _assert_missing_chain_link(
        mounted,
        unasked,
        monkeypatch,
        ("sector_facts_sources",),
        "licence_basis",
        None,
        "chain_refused",
    )

    from eii_core.facts import _credit_problem
    from eii_product.tools.public_context_tools import read

    lines = read(mounted[1], "public_lineage_for_table", table_name="pub_parcel")
    source = read(mounted[1], "sector_facts_sources", sources=[lines[0]["source_id"]])[
        0
    ]
    assert _credit_problem(source) == "source_licence_basis_invalid"


def test_b9_source_terms_words_missing_refuses_value_and_geometry(
    mounted, unasked, monkeypatch
):
    _assert_missing_chain_link(
        mounted,
        unasked,
        monkeypatch,
        ("sector_facts_sources",),
        "terms_words",
        None,
        "chain_refused",
    )

    from eii_core.facts import _credit_problem
    from eii_product.tools.public_context_tools import read

    lines = read(mounted[1], "public_lineage_for_table", table_name="pub_parcel")
    source = read(mounted[1], "sector_facts_sources", sources=[lines[0]["source_id"]])[
        0
    ]
    assert _credit_problem(source) == "source_terms_words_invalid"


def test_b10_source_terms_read_on_missing_refuses_value_and_geometry(
    mounted, unasked, monkeypatch
):
    _assert_missing_chain_link(
        mounted,
        unasked,
        monkeypatch,
        ("sector_facts_sources",),
        "terms_read_on",
        None,
        "chain_refused",
    )

    from eii_core.facts import _credit_problem
    from eii_product.tools.public_context_tools import read

    lines = read(mounted[1], "public_lineage_for_table", table_name="pub_parcel")
    source = read(mounted[1], "sector_facts_sources", sources=[lines[0]["source_id"]])[
        0
    ]
    assert _credit_problem(source) == "source_terms_read_on_invalid"


def test_b11_source_retrieval_missing_refuses_value_and_geometry(
    mounted, unasked, monkeypatch
):
    _assert_missing_chain_link(
        mounted,
        unasked,
        monkeypatch,
        ("sector_facts_sources",),
        "retrieved_on",
        None,
        "source_retrieval_missing",
    )


def test_b12_source_hash_missing_refuses_value_and_geometry(
    mounted, unasked, monkeypatch
):
    _assert_missing_chain_link(
        mounted,
        unasked,
        monkeypatch,
        ("sector_facts_sources",),
        "sha256",
        "",
        "source_hash_missing",
    )


def _parcel_control(client):
    response = client.get("/api/layers/parcels")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["facts"]
    assert body["payload"]["layers"][0]["features"]
    return body["facts"][0]["fact_id"]


def _get_with_empty_query(mounted, monkeypatch, name):
    client, store, _ = mounted
    fetch = store.fetch
    calls = []

    def traced(query, params):
        result = fetch(query, params)
        calls.append(query.name)
        if query.name == name:
            return QueryResult(result.columns, ())
        return result

    monkeypatch.setattr(store, "fetch", traced)

    def get(path):
        calls.clear()
        response = client.get(path)
        assert name in calls
        return response

    return get


def _assert_closed_refusal(response, reason):
    assert response.status_code == 500
    body = response.json()
    assert set(body) == {"error"}
    error = body["error"]
    assert set(error) == {"code", "message_key", "error_id"}
    assert error["code"] == "INTERNAL"
    assert error["message_key"] == reason


def _empty_parcels_payload(response):
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "NO_DATA"
    assert body["facts"] == []
    payload = body["payload"]
    assert payload["sources"] == []
    assert payload["layers"]
    for layer in payload["layers"]:
        assert layer["features"] == []
    return payload


def test_e1_empty_release_manifest_refuses_summary_and_parcels(
    mounted, unasked, monkeypatch
):
    client = mounted[0]
    summary = client.get("/api/release")
    assert summary.status_code == 200
    assert summary.json()["tables"]
    _parcel_control(client)

    get = _get_with_empty_query(mounted, monkeypatch, "public_release_manifest")
    _assert_closed_refusal(get("/api/release"), "mount_unverified")
    get = _get_with_empty_query(unasked, monkeypatch, "public_release_manifest")
    payload = _empty_parcels_payload(get("/api/layers/parcels"))
    assert "withheld" not in payload


def test_e2_empty_table_lineage_withholds_parcels(mounted, unasked, monkeypatch):
    _parcel_control(mounted[0])
    get = _get_with_empty_query(unasked, monkeypatch, "public_lineage_for_table")
    payload = _empty_parcels_payload(get("/api/layers/parcels"))
    assert payload["withheld"] == [{"reason_key": "missing_input"}]


def test_e3_empty_fact_lineage_refuses_projection(mounted, unasked, monkeypatch):
    client = mounted[0]
    fact_id = _parcel_control(client)
    path = f"/api/facts/{fact_id}/lineage"
    control = client.get(path)
    assert control.status_code == 200
    assert control.json()["fact_id"] == fact_id

    get = _get_with_empty_query(mounted, monkeypatch, "sector_facts_lineage")
    _assert_closed_refusal(get(path), "chain_refused")
    get = _get_with_empty_query(unasked, monkeypatch, "sector_facts_lineage")
    _assert_closed_refusal(get("/api/layers/parcels"), "chain_refused")


def test_price_ground_stores(loaded, mounted):
    from eii_product.store.loader import _create_table

    cols = check_release(loaded[0]).schemas["pub_land_price"]
    ddl = _create_table("invented", "pub_land_price", cols)
    assert '"geometry" bytea NOT NULL' in ddl
    assert '"outline_meets_district" boolean NOT NULL' in ddl
    for name in ("layer_land_prices", "point_here_land_prices"):
        result = mounted[1].fetch(PACKAGED.lookup(name), {})
        assert result.columns[-2:] == ("geometry", "outline_relation")
        assert all(r[-2] and r[-1] == "meets" for r in result.rows)


@pytest.mark.parametrize(
    "missing",
    ["geometry", "outline_meets_district", "guide_price_low", "guide_price_high"],
)
def test_old_price_ground_refused(tmp_path, missing):
    from dataclasses import replace

    from eii_product.store.release_check import ReleaseRefusal

    def old(tables):
        return tuple(
            replace(
                t,
                columns=tuple(c for c in t.columns if c.name != missing),
                rows=tuple(
                    {k: v for k, v in row.items() if k != missing} for row in t.rows
                ),
            )
            if t.name == "pub_land_price"
            else t
            for t in tables
        )

    # A release of singles can omit a bound without dropping half a range.
    build_fixture(tmp_path, cards=not missing.startswith("guide_price_"), change=old)
    with pytest.raises(ReleaseRefusal, match=r"^release_incomplete$"):
        check_release(tmp_path)


@pytest.mark.parametrize("bound", ["guide_price_low", "guide_price_high"])
@pytest.mark.parametrize(
    "change",
    [{"logical_type": "decimal(12,4)"}, {"nullable": False}],
    ids=["type", "required"],
)
def test_altered_price_bound_refused(tmp_path, bound, change):
    from dataclasses import replace

    from eii_product.store.release_check import ReleaseRefusal

    def altered(tables):
        # Use the intact range so even a required bound has a value.
        return tuple(
            replace(
                t,
                columns=tuple(
                    replace(c, **change) if c.name == bound else c for c in t.columns
                ),
                rows=tuple(r for r in t.rows if r["guide_price"] is None),
            )
            if t.name == "pub_land_price"
            else t
            for t in tables
        )

    build_fixture(tmp_path, cards=True, change=altered)
    with pytest.raises(ReleaseRefusal, match=r"^release_incomplete$"):
        check_release(tmp_path)
