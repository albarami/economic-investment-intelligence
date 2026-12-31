"""Scoped embedded execution and stand-in ownership, never two-store evidence."""

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import public_release_fixture
import pytest
from product.tests.public_http_support import Client
from product.tests.test_mounted_release_http import load_cards
from product.tests.test_mounted_release_http import loaded as loaded
from product.tests.test_mounted_release_http import mounted as mounted
from public_release_fixture import build_fixture

from eii_core.facts import UNITS
from eii_core.shapes import canonical_ring
from eii_product.api.app import create_app
from eii_product.api.area_context import AreaContextFactory
from eii_product.ledger.local import LocalLedger
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.normalise import compare_queries
from eii_product.store.parity import ParityCase, cover, run_parity
from eii_product.store.protocol import StoreRefusal
from eii_product.store.registry import PACKAGED, Inventory
from eii_product.tools.make_area import RegisteredShape, ShapeMiss, make_area
from eii_product.tools.registry import public_card_descriptors, public_layer_descriptors


class Shapes:
    def find(self, key):
        if key == "ab" * 32:
            return RegisteredShape(
                canonical_ring(((0.5, 0.5), (0.5, 2.5), (2.5, 2.5), (2.5, 0.5)))
            )
        return ShapeMiss("unknown")


class SecondEngineStandIn:
    """Delegate to the embedded engine; provides no PostgreSQL execution proof."""

    engine = "postgres"

    def __init__(self, store):
        self.store = store
        self.release_id = store.release_id

    def fetch(self, query, params):
        return self.store.fetch(query, params)


class CreditStandIn(SecondEngineStandIn):
    def fetch_changed(self, query, params, name):
        result = self.fetch(query, params)
        first = list(result.rows[0])
        first[result.columns.index(name)] += " INVENTED-CHANGED"
        return replace(result, rows=(tuple(first), *result.rows[1:]))


@pytest.fixture(scope="module")
def executed(tmp_path_factory):
    folder = tmp_path_factory.mktemp("public-route-parity")
    tables = list(public_release_fixture._cards_tables())
    for index, table in enumerate(tables):
        if table.name == "fact_lineage":
            template = next(
                row for row in table.rows if row["table_name"] == "pub_place"
            )
            # These newly consumed inputs need their own complete invented chain.
            additions = tuple(
                {**template, "lineage_id": "lin_" + name, "table_name": name}
                for name in ("district", "pub_census_district")
                if not any(row["table_name"] == name for row in table.rows)
            )
            tables[index] = replace(table, rows=(*table.rows, *additions))
    with patch.object(
        public_release_fixture, "_cards_tables", return_value=tuple(tables)
    ):
        identity = build_fixture(folder, cards=True)
    from test_live_public_release_load import _RecordingPostgres

    from eii_product.store.loader import _parquet_rows, run_load
    from eii_product.store.release_check import check_release, manifest_rows

    checked = check_release(folder)
    rows = {
        entry["name"]: _parquet_rows(
            folder / entry["file"], checked.schemas[entry["name"]]
        )
        for entry in checked.document["tables"]
    }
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
    store = EmbeddedStore(folder / "release.duckdb", identity, PACKAGED)
    try:
        context = AreaContextFactory(store.release_id, None).for_session(Shapes())
        made = make_area(store, {"shape_id": "ab" * 32}, context)
        assert made.status == "OK"
        area = made.payload["area_id"]
        groups = {
            "public_layers": (
                public_layer_descriptors(),
                tuple(
                    ParityCase(
                        d.key,
                        (("month_key", "2026-03"),)
                        if d.key == "layer:night_lights"
                        else (),
                    )
                    for d in public_layer_descriptors()
                ),
            ),
            "public_cards": (
                public_card_descriptors(context),
                (
                    ParityCase(
                        "night_lights", (("area_id", area), ("month_key", "2026-03"))
                    ),
                    ParityCase(
                        "venue_busyness", (("place_keys", ["INVENTED-venue-a"]),)
                    ),
                    ParityCase(
                        "population_age_sex", (("area_id", area), ("split", "sex"))
                    ),
                    ParityCase("imports_sheet", (("goods", "medical_equipment"),)),
                    ParityCase("licence_table", (("trade", "medical_equipment"),)),
                    ParityCase("hotel_sheet", (("indicator", "occupancy"),)),
                    ParityCase("licence_changes", (("trade", "medical_equipment"),)),
                    ParityCase("residents_sheet", ()),
                    ParityCase("pay_sheet", ()),
                    ParityCase("pay_sheet", (("occupation", "clerks"),)),
                    ParityCase("business_size_sheet", ()),
                    ParityCase(
                        "business_size_sheet",
                        (
                            ("table_code", "sec_hr_size"),
                            ("activity", "INVENTED-activity"),
                        ),
                    ),
                    ParityCase("transit_sheet", ()),
                    ParityCase("transit_sheet", (("mode", "metro"),)),
                    ParityCase("visits_sheet", (("kind", "health_centres"),)),
                    ParityCase(
                        "visits_sheet",
                        (("kind", "museums"), ("venue_key", "venue:invented:1")),
                    ),
                    ParityCase("listed_near", (("area_id", area), ("kind", "cafes"))),
                    ParityCase(
                        "district_compare",
                        (("districts", ["INVENTED-district-a"]), ("kind", "cafes")),
                    ),
                ),
            ),
        }
        result = {}
        for name, (tools, cases) in groups.items():
            names = {q for tool in tools for q in tool.queries}
            inventory = Inventory(
                tuple(q for q in PACKAGED.queries if q.name in names),
                PACKAGED.token,
                tuple(q for q in PACKAGED.names if q.name in names),
            )
            run = run_parity(
                (store, SecondEngineStandIn(store)),
                tools,
                cases,
                inventory,
                unit_precision=dict.fromkeys(UNITS, 4),
                round_fact=lambda number, precision: number,
            )
            result[name] = (tools, cases, inventory, run)
        yield result
    finally:
        store.close()


def test_fixed_source_credit_parity(mounted):
    _, store, rows = mounted
    sources = sorted(rows["source_registry"], key=lambda row: row["source_id"])
    query = PACKAGED.lookup("sector_facts_sources")
    params = {"sources": [row["source_id"] for row in sources]}
    second = SecondEngineStandIn(store)
    result = store.fetch(query, params)
    compare_queries(
        store.release_id, result, second.release_id, second.fetch(query, params)
    )
    credit = {"licence_basis", "terms_words", "terms_read_on"}
    assert credit <= set(result.columns)
    assert {
        c.name for c in PACKAGED.get(query.name).returns if c.type_name == "text"
    } >= credit
    for original, values in zip(sources, result.rows, strict=True):
        actual = dict(zip(result.columns, values, strict=True))
        assert actual == {key: original[key] for key in result.columns}
        assert all(type(actual[key]) is str for key in credit)


@pytest.mark.parametrize("name", ["licence_basis", "terms_words", "terms_read_on"])
def test_one_credit_column_difference_is_refused(mounted, name):
    import live_public_playbook as live

    _, store, rows = mounted
    query = PACKAGED.lookup("sector_facts_sources")
    params = {"sources": sorted(row["source_id"] for row in rows["source_registry"])}
    left = store.fetch(query, params)
    second = CreditStandIn(store)
    right = second.fetch_changed(query, params, name)
    unchanged = second.fetch(query, params)
    left_rows, right_rows, left_rows_copy = (
        [dict(zip(result.columns, row, strict=True)) for row in result.rows]
        for result in (left, right, unchanged)
    )
    assert type(right_rows[0][name]) is str
    assert [
        (index, key)
        for index, (a, b) in enumerate(zip(left_rows, right_rows, strict=True))
        for key in left.columns
        if a[key] != b[key]
    ] == [(0, name)]

    with pytest.raises(StoreRefusal) as exc:
        compare_queries(store.release_id, left, second.release_id, right)
    assert str(exc.value) == f"field mismatch row=0 column={left.columns.index(name)}"
    assert live.judge(left_rows, right_rows, {}, {}, True) == 3
    assert live.judge(left_rows, right_rows, {}, {}, False) == 1

    compare_queries(store.release_id, left, second.release_id, unchanged)
    assert live.judge(left_rows, left_rows_copy, {}, {}, False) == 0
    assert live.judge(left_rows, left_rows_copy, {}, {}, True) == 1


def test_all_named_reads_are_executed(executed):
    union = set()
    for name, (tools, _cases, inventory, result) in executed.items():
        assert result.coverage.passed
        assert all(
            r.status == ("ok" if name == "public_layers" else "OK") and r.facts
            for r in result.results
        ), [(r.tool, r.status, len(r.facts)) for r in result.results]
        expected = {q.name for q in inventory.queries}
        assert expected == {q for t in tools for q in t.queries}
        for trace in result.traces.values():
            assert set(trace) == expected
        union.update(expected)
    new = {
        q.name
        for q in PACKAGED.queries
        if q.name.startswith(
            (
                "layer_",
                "night_lights_",
                "venue_busyness_",
                "population_age_sex_",
                "place_reads_",
                "residents_reads_",
                "sector_facts_residents_all",
            )
        )
    }
    assert len(new) == 33
    assert "layer_property_resi" in new
    assert "layer_fdi_gazetteer" in new
    assert "layer_company_points" in new
    # S3-T09 box 2 step 1 lists this read and does not mount it on a route.
    unmounted = {"layer_fc_company_fields"}
    assert unmounted <= new
    assert new - unmounted <= union


NEW_NAMES = tuple(
    q.name
    for q in PACKAGED.queries
    if q.name.startswith(
        (
            "layer_",
            "night_lights_",
            "venue_busyness_",
            "population_age_sex_",
            "place_reads_",
            "residents_reads_",
            "sector_facts_residents_all",
        )
    )
)


@pytest.mark.parametrize("removed", NEW_NAMES)
def test_each_missing_query_trace_is_refused(executed, removed):
    for tools, cases, inventory, result in executed.values():
        if removed not in {q.name for q in inventory.queries}:
            continue
        traces = {
            engine: tuple(q for q in trace if engine != "postgres" or q != removed)
            for engine, trace in result.traces.items()
        }
        with pytest.raises(StoreRefusal, match="query not executed"):
            cover(
                tools=tools,
                cases=cases,
                traces=traces,
                identities=dict.fromkeys(traces, "INVENTED-release"),
                query_names=tuple(q.name for q in inventory.queries),
            )


@pytest.mark.parametrize(
    "group,index",
    [("public_layers", i) for i in range(len(public_layer_descriptors()))]
    + [("public_cards", i) for i in range(14)],
)
def test_each_missing_case_is_refused(executed, group, index):
    tools, cases, inventory, result = executed[group]
    assert group != "public_cards" or len(tools) == 14
    key = tools[index].key  # a card with two cases is missing when both are
    with pytest.raises(StoreRefusal, match="tool case missing"):
        cover(
            tools=tools,
            cases=tuple(case for case in cases if case.tool != key),
            traces=result.traces,
            identities=dict.fromkeys(result.traces, "INVENTED-release"),
            query_names=tuple(q.name for q in inventory.queries),
        )


def test_empty_ownership_is_refused(tmp_path):
    from product.tests.test_tools_http import CardStore

    tools = public_layer_descriptors()
    names = {q for t in tools for q in t.queries}
    inventory = Inventory(
        tuple(q for q in PACKAGED.queries if q.name in names),
        PACKAGED.token,
        tuple(q for q in PACKAGED.names if q.name in names),
    )
    store = CardStore()
    with pytest.raises(StoreRefusal, match="query not owned"):
        run_parity(
            (store, SecondEngineStandIn(store)),
            (replace(tools[0], queries=()),),
            (ParityCase(tools[0].key, ()),),
            inventory,
            unit_precision=dict.fromkeys(UNITS, 4),
            round_fact=lambda number, precision: number,
        )


def test_venue_table_not_released_embedded_and_stand_in(tmp_path):
    folder = tmp_path / "invented-release"
    folder.mkdir()
    identity = build_fixture(
        folder,
        cards=True,
        change=lambda tables: tuple(
            table for table in tables if table.name != "pub_venue_busyness"
        ),
    )
    load_cards(folder, identity)
    embedded = EmbeddedStore(folder / "release.duckdb", identity, PACKAGED)
    answers = []
    try:
        for store in (embedded, SecondEngineStandIn(embedded)):
            ledger = LocalLedger(tmp_path / (store.engine + ".sqlite"))
            try:
                client = Client(
                    create_app(
                        Path("product/tests/fixtures/tiles"),
                        store=store,
                        ledger=ledger,
                        fc_setting_reader=lambda: None,
                    )
                )
                response = client.post(
                    "/api/tools/venue_busyness",
                    json={"place_keys": ["INVENTED-venue-a"]},
                )
                assert response.status_code == 200
                body = response.json()
                assert body["engine"] == store.engine
                assert body["status"] == "NO_DATA"
                assert body["caveat_keys"] == ["table_not_released"]
                assert body["facts"] == [] and body["blocks"] == []
                assert body["payload"] is None
                answers.append(
                    {k: v for k, v in body.items() if k not in {"call_id", "engine"}}
                )
            finally:
                ledger.close()
    finally:
        embedded.close()
    assert answers[0] == answers[1]
