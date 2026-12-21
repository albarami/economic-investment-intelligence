"""S3-T12 box 13 extra cases A, B, C, D and K. Every value is invented."""

import os
import tempfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import live_public_release_load as load_proof
import public_release_fixture as fixture
import pytest
from product.tests.public_http_support import Client
from product.tests.test_mounted_credit import projections
from product.tests.test_mounted_release_http import load_cards
from product.tests.test_s3_t12_box13_layer_credit import CONTRIBUTORS, _credits, _rows

from eii_core.calc.public_methods import reliability
from eii_core.facts import UNITS, Fact, fact_id
from eii_custodian.release.public_only import write_public_only
from eii_product.api.app import create_app
from eii_product.api.public_layers import LayerRead, read_layer
from eii_product.api.release import Binding
from eii_product.api.startup import developer_policy
from eii_product.ledger.local import LocalLedger
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.loader import perform
from eii_product.store.parity import ParityCase, TracingStore, cover, run_parity
from eii_product.store.postgres import PostgresStore
from eii_product.store.registry import PACKAGED, Inventory
from eii_product.tools.public_context_tools import read
from eii_product.tools.registry import public_layer_descriptors

CHILD_COPY = "places_fsq/copy"
PARENT_COPY = "places_fsq"
COPYCAT = "places_fsq/copycat"
CHILD_NIGHT = "ntl_blackmarble/2024-01"
PARENT_NIGHT = "ntl_blackmarble"


def _credit_rows() -> tuple[tuple[dict[str, Any], dict[str, Any]], ...]:
    return tuple(
        cast(tuple[dict[str, Any], dict[str, Any]], item)
        for item in cast(Any, _credits)()
    )


def _bindings() -> dict[str, str]:
    return {table: key for table, _, key in CONTRIBUTORS}


def _sources_and_registry(
    credits: Sequence[tuple[dict[str, Any], dict[str, Any]]],
    rename: tuple[str, str] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    sources = {s["source_id"]: s for s in fixture._cards_sources()}
    registry = {}
    for source, row in credits:
        if rename and source["source_id"] == rename[0]:
            source = dict(
                source, source_id=rename[1], title=f"INVENTED dataset {rename[1]}"
            )
            row = dict(row, source_id=rename[1], title=source["title"])
        sources[source["source_id"]] = source
        registry[row["source_id"]] = row
    return sources, registry


def _tables(
    bindings: Mapping[str, str],
    registry: Mapping[str, Any],
    *,
    isolate_places: bool,
    extra_lineage: tuple[str, str, str] | None = None,
    rows_for: Any = _rows,
) -> list[Any]:
    tables = []
    for table in fixture._cards_tables():
        rows = cast(Sequence[Mapping[str, Any]], rows_for(table, bindings, registry))
        if table.name == "pub_place" and not isolate_places:
            rows = table.rows
        if extra_lineage and table.name == "fact_lineage":
            extra = extra_lineage
            rows = tuple(rows) + tuple(
                dict(row, source_id=extra[1])
                for row in rows
                if row["table_name"] == extra[0] and row["source_id"] == extra[2]
            )
        tables.append(replace(table, rows=tuple(rows)))
    return tables


def _write(folder: Path, tables: Sequence[Any], sources: Mapping[str, Any]) -> str:
    return write_public_only(
        folder, fixture._scalars(), tuple(sources.values()), tables
    )


@contextmanager
def _mounted(
    tmp_path: Path, identity_folder: tuple[Path, str]
) -> Iterator[tuple[Any, EmbeddedStore, Any, Any]]:
    folder, identity = identity_folder
    tmp_path.mkdir(parents=True, exist_ok=True)
    loaded_folder, _, rows = cast(
        tuple[Path, Any, Any], cast(Any, load_cards)(folder, identity)
    )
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
    try:
        yield cast(Any, cast(Any, Client)(app)), store, rows, app.state.release_mount
    finally:
        ledger.close()
        store.close()
    del loaded_folder


def _positive(
    folder: Path,
    *,
    isolate_places: bool = True,
    extra_lineage: tuple[str, str, str] | None = None,
    parent_table: str | None = None,
) -> tuple[Path, str]:
    bindings = _bindings()
    if parent_table:
        bindings[parent_table] = bindings[parent_table].split("/")[0]
    sources, registry = _sources_and_registry(_credit_rows())
    tables = _tables(
        bindings, registry, isolate_places=isolate_places, extra_lineage=extra_lineage
    )
    return folder, _write(folder, tables, sources)


def _copycat_p4(folder: Path) -> tuple[Path, str]:
    bindings = _bindings()
    bindings["pub_place_fsq"] = PARENT_COPY
    sources, registry = _sources_and_registry(
        _credit_rows(), rename=(CHILD_COPY, COPYCAT)
    )
    tables = _tables(bindings, registry, isolate_places=True)
    return folder, _write(folder, tables, sources)


def _night_fact(store: EmbeddedStore, rows: Mapping[str, Any]) -> tuple[Fact, Binding]:
    row = rows["pub_night_lights"][0]
    lineage = next(
        r["lineage_id"]
        for r in rows["fact_lineage"]
        if r["table_name"] == "pub_night_lights"
    )
    geography = {"kind": "public", "public_code": "cell:" + str(row["cell"])}
    identifier = fact_id(
        release_id=store.release_id,
        metric_key="radiance_class",
        geography=geography,
        period=row["period"],
        qualifiers={},
    )
    fact = Fact.model_validate(
        dict(
            fact_id=identifier,
            value=row["radiance"],
            unit="radiance_nw_cm2_sr",
            period=row["period"],
            geography=geography,
            provenance="public",
            input_classes=["public"],
            evidence_status="observed",
            reliability=reliability(None),
            coverage_keys=[],
            caveat_keys=["night_lights_not_activity"],
            label_en="Published layer value",
            label_ar="قيمة الطبقة المنشورة",
            lineage_ref=lineage,
            release_id=store.release_id,
        )
    )
    return fact, Binding(metricKey="radiance_class", qualifiers={})


def test_p4_contributing_parent(tmp_path: Path) -> None:
    control_folder = tmp_path / "a-control"
    control_folder.mkdir()
    control_built = _positive(control_folder, isolate_places=False)
    with _mounted(tmp_path / "a-control-m", control_built) as (_c, store, rows, _m):
        assert {r["source_id"] for r in rows["pub_place"]}
        assert {r["source_id"] for r in rows["pub_place_fsq"]} == {CHILD_COPY}
        control = read_layer(store, "public_places")
        assert control["status"] == "ok"
        assert {f["lineage_ref"] for f in control["facts"]} == {
            "lin_pub_place",
            "lin_pub_place_fsq",
        }
    folder = tmp_path / "a"
    folder.mkdir()
    identity_folder = _positive(
        folder,
        isolate_places=False,
        extra_lineage=("pub_place_fsq", PARENT_COPY, CHILD_COPY),
    )
    with _mounted(tmp_path / "a-m", identity_folder) as (_client, store, rows, _mount):
        assert {r["source_id"] for r in rows["pub_place_fsq"]} == {CHILD_COPY}
        assert PARENT_COPY in {
            r["source_id"]
            for r in rows["fact_lineage"]
            if r["table_name"] == "pub_place_fsq"
        }
        body = read_layer(store, "public_places")
        payload = body["payload"]
        assert payload.get("withheld") == [{"reason_key": "chain_refused"}]
        assert body["status"] == "ok"
        assert body["facts"]
        assert {f["lineage_ref"] for f in body["facts"]} == {"lin_pub_place"}
        feature_ids = {f["fact_id"] for f in body["payload"]["layers"][0]["features"]}
        assert feature_ids == {f["fact_id"] for f in body["facts"]}
        assert sorted(s["sourceId"] for s in body["payload"]["sources"]) == [
            fixture.SOURCE_ID
        ]


def test_p4_submitted_copy_credit(tmp_path: Path) -> None:
    child_folder = tmp_path / "b-child"
    child_folder.mkdir()
    child = _positive(child_folder, isolate_places=True)
    with _mounted(tmp_path / "b-clean", child) as (_c, store, rows, mount):
        body = read_layer(store, "public_places")
        assert body["status"] == "ok"
        original = mount.layer(body)
        assert original["status"] == "ok"
    parent_row = None
    with _mounted(tmp_path / "b-neg-setup", child) as (_c, store, rows, mount):
        body = read_layer(store, "public_places")
        parent_row = next(
            r for r in rows["source_registry"] if r["source_id"] == PARENT_COPY
        )
        source = next(
            s for s in body["payload"]["sources"] if s["sourceId"] == CHILD_COPY
        )
        source["sourceId"] = PARENT_COPY
        source["licenceBasis"] = parent_row["licence_basis"]
        source["termsWords"] = parent_row["terms_words"]
        source["termsReadOn"] = parent_row["terms_read_on"]
        source["retrievalDate"] = str(parent_row["retrieved_on"])
        source["publisher"] = [{"kind": "plain", "text": parent_row["publisher"]}]
        source["datasetOrPage"] = parent_row["title"]
        source["licenceOrTerms"] = parent_row["licence"]
        source["sourceRelease"] = {
            "referenceKind": "calendar_date",
            "value": source["sourceRelease"]["value"],
            "recordId": PARENT_COPY + "-release",
        }
        before = dict(mount.emitted)
        with pytest.raises(ValueError, match=r"^chain_refused$"):
            mount.layer(body)
        assert mount.emitted == before
        del store


def test_p4_lineage_projection(tmp_path: Path) -> None:
    child_folder = tmp_path / "c-child"
    child_folder.mkdir()
    child = _positive(child_folder, isolate_places=True)
    with _mounted(tmp_path / "c-child-m", child) as (_c, store, rows, mount):
        fact, binding = _night_fact(store, rows)
        projected = mount.project(fact, binding)
        assert sorted(s["sourceId"] for s in projected["sources"]) == sorted(
            [CHILD_NIGHT, fixture.SOURCE_ID]
        )
        assert mount.emitted == {}
    parent_folder = tmp_path / "c-parent"
    parent_folder.mkdir()
    parent = _positive(
        parent_folder, isolate_places=True, parent_table="pub_night_lights"
    )
    with _mounted(tmp_path / "c-parent-m", parent) as (_c, store, rows, mount):
        fact, binding = _night_fact(store, rows)
        before = dict(mount.emitted)
        with pytest.raises(ValueError, match=r"^chain_refused$"):
            mount.project(fact, binding)
        assert mount.emitted == before


def test_p4_copy_prefix_is_not_a_child(tmp_path: Path) -> None:
    folder = tmp_path / "d"
    folder.mkdir()
    built = _copycat_p4(folder)
    with _mounted(tmp_path / "d-m", built) as (client, _store, rows, _mount):
        ids = {r["source_id"] for r in rows["source_registry"]}
        assert CHILD_COPY not in ids
        assert COPYCAT in ids
        assert PARENT_COPY in ids
        body = client.get("/api/layers/public_places").json()
        assert body["status"] == "ok"
        assert not body["payload"].get("withheld")
        views = cast(dict[str, Any], cast(Any, projections)(client, "public_places"))
        for view in ("layer", "lineage"):
            assert sorted(s["sourceId"] for s in views[view]) == [
                PARENT_COPY,
                fixture.SOURCE_ID,
            ]


def test_p4_held_source_ids(tmp_path: Path) -> None:
    folder = tmp_path / "k"
    folder.mkdir()
    built = _positive(folder, isolate_places=True)
    with _mounted(tmp_path / "k-m", built) as (_c, store, rows, _mount):
        held = {row["source_id"] for row in rows["source_registry"]}
        assert {PARENT_NIGHT, CHILD_NIGHT, PARENT_COPY, CHILD_COPY} <= held
        lookup = LayerRead(store, "night_lights").held_source_ids
        assert set(lookup) == held
        named = {row["source_id"] for row in read(store, "layer_source_ids")}
        assert named == held
    second = EmbeddedStore(folder / "release.duckdb", built[1], PACKAGED)
    try:
        other = LayerRead(second, "public_places").held_source_ids
        assert set(other) == held
        named_other = {row["source_id"] for row in read(second, "layer_source_ids")}
        assert named_other == held
    finally:
        second.close()


def layer_source_ids_oi10(
    environ: Mapping[str, str],
    runner: Callable[[], object] | None = None,
) -> str | None:
    """Return the OI-10 skip reason only when the database mapping is empty."""
    if environ.get("EII_DATABASE_URL", "") == "":
        return "OI-10 no database"
    if runner is not None:
        runner()
    return None


def _parent_cited(folder: Path, parent_table: str) -> tuple[Path, str]:
    return _positive(folder, isolate_places=True, parent_table=parent_table)


def _both_parents(folder: Path) -> tuple[Path, str]:
    bindings = _bindings()
    bindings["pub_night_lights"] = PARENT_NIGHT
    bindings["pub_place_fsq"] = PARENT_COPY
    sources, registry = _sources_and_registry(_credit_rows())
    tables = _tables(bindings, registry, isolate_places=True)
    return folder, _write(folder, tables, sources)


def _layer_tools() -> tuple[Any, Any]:
    tools = {item.key: item for item in public_layer_descriptors()}
    return tools["layer:public_places"], tools["layer:night_lights"]


def _owned_inventory(tools: Sequence[Any]) -> Inventory:
    names = {query for tool in tools for query in tool.queries}
    return Inventory(
        tuple(query for query in PACKAGED.queries if query.name in names),
        PACKAGED.token,
        tuple(query for query in PACKAGED.names if query.name in names),
    )


def _run_owned(store: Any, tool: Any, month_key: str | None) -> list[str]:
    found: list[str] = []
    inputs: dict[str, str] = {}
    if month_key is not None:
        inputs["month_key"] = month_key
    tool.run(TracingStore(store, found), inputs)
    return found


def test_layer_source_ids_oi10_skip_decision() -> None:
    empty = layer_source_ids_oi10({})
    assert empty is not None
    assert empty.startswith("OI-10")
    called: list[str] = []

    def runner() -> None:
        called.append("ran")

    decided = layer_source_ids_oi10({"EII_DATABASE_URL": "invented-nonempty"}, runner)
    assert decided is None
    assert called == ["ran"]


def test_layer_source_ids_owned_embedded(tmp_path: Path) -> None:
    places_folder = tmp_path / "places"
    places_folder.mkdir()
    places_built = _parent_cited(places_folder, "pub_place_fsq")
    load_cards(places_folder, places_built[1])
    places_store = EmbeddedStore(
        places_folder / "release.duckdb", places_built[1], PACKAGED
    )
    night_folder = tmp_path / "night"
    night_folder.mkdir()
    night_built = _parent_cited(night_folder, "pub_night_lights")
    load_cards(night_folder, night_built[1])
    night_store = EmbeddedStore(
        night_folder / "release.duckdb", night_built[1], PACKAGED
    )
    places_tool, night_tool = _layer_tools()
    try:
        places_trace = _run_owned(places_store, places_tool, None)
        night_trace = _run_owned(night_store, night_tool, "2024-01")
        assert set(places_trace) <= set(places_tool.queries)
        assert set(night_trace) <= set(night_tool.queries)
        assert "layer_source_ids" in places_trace
        assert "layer_source_ids" in night_trace
    finally:
        places_store.close()
        night_store.close()


def _assert_registry_ids(store: Any, held: set[str]) -> None:
    named = {row["source_id"] for row in read(store, "layer_source_ids")}
    assert named == held


@pytest.mark.postgres
def test_layer_source_ids_parity_postgres_embedded() -> None:
    skip = layer_source_ids_oi10(os.environ)
    if skip is not None:
        pytest.skip(skip)
    with tempfile.TemporaryDirectory(prefix="invented-layer-source-ids-") as temporary:
        folder = Path(temporary) / "release"
        folder.mkdir()
        built = _both_parents(folder)
        identity = built[1]
        _, _, rows = cast(
            tuple[Path, Any, Any], cast(Any, load_cards)(folder, identity)
        )
        held = {row["source_id"] for row in rows["source_registry"]}
        target = load_proof._target(os.environ)
        database = load_proof.proof_database(identity)
        setup = load_proof._open(target, None, target.database)
        created = False
        try:
            if load_proof._exists(setup, "pg_database", "datname", database):
                raise ValueError("proof_database_exists")
            if not load_proof._exists(setup, "pg_roles", "rolname", "eii_owner"):
                raise ValueError("owner_role_unavailable")
            load_proof._statement(
                setup,
                f'CREATE DATABASE "{database}" TEMPLATE template0 OWNER eii_owner',
            )
            created = True
            proof = load_proof._open(target, None, database)
            try:
                load_proof._statement(proof, "CREATE EXTENSION postgis")
            finally:
                load_proof._close(proof)
            perform(
                folder,
                host=target.host,
                port=target.port,
                database=database,
                connect=load_proof._owner_connect(),
            )
            with ExitStack() as stack:
                connection = load_proof._open(target, None, database)
                stack.callback(load_proof._close, connection)
                postgres = PostgresStore(connection, identity, PACKAGED)
                embedded = EmbeddedStore(folder / "release.duckdb", identity, PACKAGED)
                stack.callback(embedded.close)
                if (
                    type(postgres) is not PostgresStore
                    or type(embedded) is not EmbeddedStore
                ):
                    raise ValueError("actual_stores_required")
                places_tool, night_tool = _layer_tools()
                tools = (places_tool, night_tool)
                cases = (
                    ParityCase(places_tool.key, ()),
                    ParityCase(night_tool.key, (("month_key", "2024-01"),)),
                )
                inventory = _owned_inventory(tools)
                outcome = run_parity(
                    (postgres, embedded),
                    tools,
                    cases,
                    inventory,
                    unit_precision=dict.fromkeys(UNITS, 4),
                    round_fact=lambda number, precision: number,
                )
                cover(
                    tools=tools,
                    cases=cases,
                    traces=outcome.traces,
                    identities={
                        postgres.engine: postgres.release_id,
                        embedded.engine: embedded.release_id,
                    },
                    query_names=tuple(query.name for query in inventory.queries),
                )
                for engine, trace in outcome.traces.items():
                    assert "layer_source_ids" in trace, engine
                _assert_registry_ids(postgres, held)
                _assert_registry_ids(embedded, held)
        finally:
            try:
                if created:
                    load_proof._remove(setup, identity)
            finally:
                load_proof._close(setup)
