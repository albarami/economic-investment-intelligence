"""Offline checks of the live companion's command contract."""

import json
from collections.abc import Iterator, Mapping
from contextlib import closing
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from typing import Any, cast
from unittest.mock import patch

import live_public_playbook as live
import live_public_release_load as load_proof
import pytest
from hypothesis import given
from hypothesis import strategies as st
from live_public_playbook import (
    RESOLVE_ROUTE_QUERIES,
    SELECTED_QUERIES,
    public_query_names,
)
from public_release_fixture import build_fixture
from test_live_public_release_load import (
    URL,
    _RecordingPostgres,
    embedded_fixture_store,
)

from eii_product.api.results import PublicResult
from eii_product.assistant.catalogue.load import catalogue_directory, load_catalogue
from eii_product.assistant.catalogue.schema import Catalogue
from eii_product.assistant.playbooks.engine import execute, require_identical
from eii_product.assistant.playbooks.models import Bundle
from eii_product.assistant.playbooks.registry import Definition, load_playbook
from eii_product.ledger.local import LocalLedger
from eii_product.store import parity
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.postgres import PostgresStore
from eii_product.store.protocol import ReleaseStore, StoreRefusal
from eii_product.store.registry import PACKAGED
from eii_product.tools import public_context_tools, registry
from eii_product.tools.scan_places import PLACE_QUERIES, scan_places
from eii_product.tools.scan_places import QUERY_NAMES as SCAN_QUERIES

_ROUTE_QUERY_NAMES = sorted(RESOLVE_ROUTE_QUERIES | set(SELECTED_QUERIES))
Pair = tuple[PostgresStore, EmbeddedStore, Path]


@pytest.fixture(scope="module")
def offline_pair(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Pair]:
    """Use the companion's actual fixture selection. Both labels read DuckDB."""
    with (
        patch.object(live, "build_fixture", side_effect=InterruptedError) as build,
        patch.object(load_proof, "_open", side_effect=AssertionError),
        pytest.raises(InterruptedError),
    ):
        live._run({"EII_DATABASE_URL": URL}, False)
    folder = tmp_path_factory.mktemp("invented-parity")
    identity = build_fixture(folder, **build.call_args.kwargs)
    embedded = embedded_fixture_store(folder, identity)
    try:
        recording = _RecordingPostgres({}, names=(), columns={})
        second = PostgresStore(recording, identity, PACKAGED)
        with patch.object(second, "fetch", embedded.fetch):
            yield second, embedded, folder
    finally:
        embedded.close()


@pytest.fixture(scope="module")
def site_check() -> tuple[Catalogue, Definition]:
    catalogue = load_catalogue(catalogue_directory())
    assert isinstance(catalogue, Catalogue)
    return catalogue, load_playbook("site_check", catalogue)


@pytest.fixture
def proof_ledger(tmp_path: Path) -> Iterator[LocalLedger]:
    with closing(LocalLedger(tmp_path / "proof.sqlite")) as ledger:
        yield ledger


def test_scan_places_live_case_and_coverage(
    offline_pair: Pair,
    site_check: tuple[Catalogue, Definition],
    proof_ledger: LocalLedger,
) -> None:
    with (
        patch.object(parity, "cover", wraps=parity.cover) as cover,
        patch.object(live, "require_identical", wraps=require_identical) as compare,
    ):
        traces = live.public_routes_proof(*offline_pair, proof_ledger, diverge=True)
    proof = cover.call_args.kwargs
    assert set(SCAN_QUERIES) <= set(proof["query_names"])
    assert all(set(trace) == set(proof["query_names"]) for trace in traces.values())
    assert "scan_places" in {t.key for t in proof["tools"]}
    (case,) = [c for c in proof["cases"] if c.tool == "scan_places"]
    assert (case,) == registry.scan_places_parity_cases(
        str(dict(case.inputs)["area_id"])
    )
    _, definition = site_check
    (projection_call,) = [
        call
        for call in compare.call_args_list
        if isinstance(call.args[0], list)
        and all(side[-1].get("tool") == "scan_places" for side in call.args)
    ]
    left, right = projection_call.args
    for projection in (left, right):
        cards = {entry["tool"]: entry for entry in projection if "tool" in entry}
        assert set(cards) | {c.tool for c in definition.calls} == set(
            registry.tool_keys()
        )
        # The point read answers with outlines and with each Fact, value and all.
        point = cards.pop("point_context")
        assert point["status"] == "OK" and point.get("facts")
        assert [o["feature_id"] for o in point["payload"]["zone"]["outlines"]] == [
            "zone:INVENTED-zone-c",
            "zone:INVENTED-zone-d",
        ]
        held = {fact["fact_id"]: fact for fact in point["facts"]}
        assert all(len(fact) == 15 for fact in held.values())
        slots = point["payload"]
        assert [
            [held[key]["unit"] for key in keys]
            for keys in (
                slots["nearest"]["fact_ids"],
                slots["station"]["fact_ids"],
                [slots["within"]["count_fact_id"]],
                [row["fact_id"] for row in slots["multiple"]],
            )
        ] == [["metres"], ["metres"], ["count"], ["ratio", "ratio"]]
        assert all(card["status"] == "OK" and card["facts"] for card in cards.values())
        scan = cards["scan_places"]
        assert scan["blocks"]["found_near_reason"] == "neighbours_geography_unreleased"
        assert "engine" not in scan and "call_id" not in scan
        (place,) = scan["payload"]["places"]
        assert place["verification_status"] == "verified_open"
        assert place["check_date"]["status"] == "OK"
        (visit,) = scan["payload"]["place_visits"]
        assert visit["place_id"] == place["place_id"]
        assert visit["value"]["status"] == "OK"
        assert {f["lineage_ref"] for f in scan["facts"]} >= {
            "lin_pub_place_verification",
            "lin_pub_venue_visits",
            "lin_road_link_scan_places_distance",
        }


@pytest.mark.parametrize(
    "tool", ("night_lights", "population_age_sex", "venue_busyness")
)
@pytest.mark.parametrize("plant", ("shared_no_data", "status", "facts"))
def test_each_store_refuses_empty_card(
    offline_pair: Pair, tool: str, plant: str
) -> None:
    run = public_context_tools.run_card

    def change(*args: Any) -> Any:
        result = run(*args)
        if isinstance(result, PublicResult) and result.tool == tool:
            return replace(
                result,
                status="NO_DATA" if plant != "facts" else result.status,
                facts=() if plant != "status" else result.facts,
            )
        return result

    second, embedded, folder = offline_pair
    with patch.object(public_context_tools, "run_card", change):
        for store in (second, embedded):
            with pytest.raises(ValueError, match=r"^fixture_card_empty$"):
                live.public_projection(store, folder)


@pytest.mark.parametrize(
    ("plant", "reason"),
    (
        ("status", "fixture_card_empty"),
        ("facts", "fixture_card_empty"),
        ("neighbours", "scan_neighbours_invalid"),
        ("envelope", "bundle_mismatch"),
    ),
)
def test_scan_places_rejects_incomplete_envelope(
    offline_pair: Pair, plant: str, reason: str, proof_ledger: LocalLedger
) -> None:

    def change(*args: Any) -> Any:
        result = scan_places(*args)
        if plant == "status":
            return result.model_copy(update={"status": "NO_DATA"})
        if plant == "facts":
            return result.model_copy(update={"facts": []})
        if plant == "neighbours":
            return result.model_copy(
                update={
                    "blocks": result.blocks.model_copy(
                        update={"found_near_reason": None}
                    )
                }
            )
        if args[0].engine == "embedded":
            return result.model_copy(update={"caveat_keys": []})
        return result

    with (
        patch.object(registry, "scan_places", change),
        pytest.raises(ValueError, match=f"^{reason}$"),
    ):
        live.public_routes_proof(*offline_pair, proof_ledger)


@pytest.mark.parametrize(
    ("plant", "reason"),
    (
        ("metres", "bundle_mismatch"),
        ("count", "bundle_mismatch"),
        ("ratio", "bundle_mismatch"),
        ("label", "bundle_mismatch"),
        ("no fact", "fixture_card_empty"),
        ("no distance", "fixture_card_empty"),
        ("no count", "fixture_card_empty"),
    ),
)
def test_point_read_is_compared_fact_by_fact(
    offline_pair: Pair, plant: str, reason: str, proof_ledger: LocalLedger
) -> None:
    """One field of one Fact on one engine, or a metric that both engines lack."""
    from eii_product.tools import point_context as tool

    present = tool.point_context

    def change(store: ReleaseStore, *args: Any) -> PublicResult:
        result = present(store, *args)
        facts = list(result.facts)
        if plant == "no fact":
            return replace(result, facts=())
        if plant in {"no distance", "no count"}:
            gone = "metres" if plant == "no distance" else "count"
            kept = tuple(fact for fact in facts if fact.unit != gone)
            assert len(kept) < len(facts)
            return replace(result, facts=kept)
        if store.engine != "embedded":
            return result
        place = [fact.unit for fact in facts].index(
            "metres" if plant == "label" else plant
        )
        value = cast(int, facts[place].value)
        update: dict[str, Any] = (
            {"label_en": "INVENTED other label"}
            if plant == "label"
            else {"value": value + 1}
        )
        facts[place] = facts[place].model_copy(update=update)
        return replace(result, facts=tuple(facts))

    with (
        patch.object(tool, "point_context", change),
        pytest.raises(ValueError, match=f"^{reason}$"),
    ):
        live.public_routes_proof(*offline_pair, proof_ledger)


@pytest.mark.parametrize(
    ("plant", "reason"),
    (
        ("stage", "selected_stage_missing"),
        ("status", "selected_sector_missing"),
        ("facts", "selected_sector_missing"),
        ("trace", "selected_sector_trace_missing"),
    ),
)
def test_selected_bundle_requires_stage_and_sector(
    offline_pair: Pair,
    tmp_path: Path,
    plant: str,
    reason: str,
    site_check: tuple[Catalogue, Definition],
) -> None:
    catalogue, definition = site_check
    ledger = LocalLedger(tmp_path / "ledger.sqlite")

    def change(store: ReleaseStore, *args: Any, **kwargs: Any) -> Bundle:
        bundle = execute(store, *args, **kwargs)
        if plant == "trace":
            assert isinstance(store, parity.TracingStore)
            store._found.remove("sector_facts_accounts")
        for step in bundle.steps:
            if (plant == "stage" and step["tool"] == "stage") or (
                plant == "status" and step["key"] == "sector"
            ):
                step["status"] = "NO_DATA"
        if plant == "facts":
            for card in bundle.cards:
                if card["kind"] == "unit_economics":
                    for identity in card["fact_ids"]:
                        del bundle.facts[identity]
            assert bundle.facts
        return bundle

    try:
        with (
            patch.object(live, "execute", change),
            patch.object(live, "SELECTED_CASES", ("polygon",)),
        ):
            for store in offline_pair[:2]:
                with pytest.raises(ValueError, match=f"^{reason}$"):
                    live.selected_runs(
                        parity.TracingStore(store, []), definition, catalogue, ledger
                    )
    finally:
        ledger.close()


def _complete_record() -> dict[str, Any]:
    """One record whose per-engine lists cover every declared inventory."""
    required = sorted(
        set(live.public_query_names())
        | set(SCAN_QUERIES)
        | live.RESOLVE_ROUTE_QUERIES
        | set(live.SELECTED_QUERIES)
    )
    return dict(
        state="complete",
        release_id="ab" * 32,
        commit="cd" * 20,
        exits=[0, 3],
        queries={engine: list(required) for engine in ("postgres", "embedded")},
    )


def test_full_proof_query_names() -> None:
    required = _complete_record()["queries"]["postgres"]
    assert set(public_query_names(scan_places=True)) == set(required)


def test_full_proof_completed_fetches(
    offline_pair: Pair, proof_ledger: LocalLedger, capsys: pytest.CaptureFixture[str]
) -> None:
    """The printed record must match both adapters' reads, including repeats."""
    postgres, embedded, _ = offline_pair
    with (
        patch.object(postgres, "fetch", wraps=postgres.fetch) as remote,
        patch.object(embedded, "fetch", wraps=embedded.fetch) as local,
    ):
        traces = live.public_routes_proof(*offline_pair, proof_ledger)
    record = _complete_record()
    observed = {
        engine: [call.args[0].name for call in fetch.call_args_list]
        for engine, fetch in (("postgres", remote), ("embedded", local))
    }
    assert {k: set(v) for k, v in observed.items()} == {
        k: set(v) for k, v in record["queries"].items()
    }
    assert {k: list(v) for k, v in traces.items()} == observed
    (report,) = [
        json.loads(line)
        for line in capsys.readouterr().out.splitlines()
        if line.startswith("{")
    ]
    assert report == {"release_id": postgres.release_id, "queries": observed}
    record.update(report)
    assert live.evidence_complete(record, postgres.release_id, record["commit"])


def test_selected_divergence_must_be_detected(
    offline_pair: Pair, proof_ledger: LocalLedger
) -> None:
    judge = live.judge

    def unchanged(left: Any, right: Any, a: Any, b: Any, diverge: bool) -> int:
        if isinstance(left, dict) and "steps" in left:
            right = left
        return judge(left, right, a, b, diverge)

    with (
        patch.object(live, "judge", unchanged),
        pytest.raises(ValueError, match=r"^divergence_not_detected$"),
    ):
        live.public_routes_proof(*offline_pair, proof_ledger, diverge=True)


@pytest.mark.parametrize("omitted", PLACE_QUERIES)
def test_receipt_requires_each_scan_read(omitted: str) -> None:
    for engine in ("postgres", "embedded"):
        record = _complete_record()
        assert live.evidence_complete(record, "ab" * 32, "cd" * 20)
        record["queries"][engine].remove(omitted)
        assert not live.evidence_complete(record, "ab" * 32, "cd" * 20)


def test_resolve_trace_inventory_rejects_each_omitted_query() -> None:
    assert callable(getattr(live, "require_resolve_coverage", None))
    required = live.RESOLVE_ROUTE_QUERIES
    valid = {"embedded": list(required), "postgres": list(required)}
    live.require_resolve_coverage(valid)
    for engine in valid:
        for missing in required:
            poisoned = {**valid, engine: [name for name in required if name != missing]}
            with pytest.raises(ValueError, match="resolve_query_coverage"):
                live.require_resolve_coverage(poisoned)
    with pytest.raises(ValueError, match="resolve_query_coverage"):
        live.require_resolve_coverage({"embedded": list(required)})
    with pytest.raises(ValueError, match="resolve_query_coverage"):
        live.require_resolve_coverage(
            {**valid, "embedded": [*required, "INVENTED-query"]}
        )


def test_live_playbook_companion_exit_contract(
    capsys: pytest.CaptureFixture[str],
) -> None:
    bundle = {"steps": ["INVENTED-a", "INVENTED-b"], "facts": []}
    brief = {"catalogue_version": "INVENTED"}

    def runner(environ: Mapping[str, str], diverge: bool) -> int:
        right = deepcopy(bundle)
        if diverge:
            right["steps"].reverse()
        return live.judge(bundle, right, brief, brief, diverge)

    assert live.main([], {}, runner=runner) == 0
    assert live.main(["--diverge"], {}, runner=runner) == 3
    assert live.main(["--invented"], {}, runner=runner) == 2
    assert live.judge(bundle, bundle, brief, brief, True) == 1
    altered = deepcopy(brief)
    altered["catalogue_version"] = "INVENTED-other"
    assert live.judge(bundle, bundle, brief, altered, False) == 1
    assert "PASS public-playbook" in capsys.readouterr().out


def test_live_playbook_proof_exception_refuses(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert live.main([], {}, runner=lambda environ, diverge: 0) == 0
    capsys.readouterr()

    def failed(environ: Mapping[str, str], diverge: bool) -> int:
        raise ValueError("invented_proof_failure")

    assert live.main([], {}, runner=failed) == 1
    assert capsys.readouterr().out == "FAIL public-playbook: operation_failed\n"


def test_public_route_inventory_and_standin_refusal() -> None:
    names = live.public_query_names()
    assert {
        "public_release_manifest",
        "public_lineage_for_table",
        "sector_facts_sources",
        "layer_fdi_gazetteer",
        "layer_company_points",
    } <= set(names)

    class SecondEngineStandIn:
        engine = "postgres"

    standin = SecondEngineStandIn()
    with pytest.raises(ValueError, match="actual_stores_required"):
        live.public_routes_proof(
            cast(Any, standin), cast(Any, object()), cast(Any, None), cast(Any, None)
        )


@pytest.mark.parametrize(
    "plant", ("pending", "missing", "wrong_commit", "missing_query")
)
def test_live_receipt_cannot_close_pending_evidence(plant: str) -> None:
    record = _complete_record()
    assert live.evidence_complete(record, "ab" * 32, "cd" * 20)
    if plant == "pending":
        record["state"] = "pending"
    if plant == "missing":
        del record["exits"]
    if plant == "wrong_commit":
        record["commit"] = "ef" * 20
    if plant == "missing_query":
        record["queries"]["postgres"].pop()
    assert not live.evidence_complete(record, "ab" * 32, "cd" * 20)


def test_live_record_of_public_queries_alone_is_incomplete() -> None:
    """The resolver and selected inventories are part of complete evidence."""
    record = _complete_record()
    record["queries"] = {
        engine: list(live.public_query_names()) for engine in ("postgres", "embedded")
    }
    assert not live.evidence_complete(record, "ab" * 32, "cd" * 20)


@pytest.mark.parametrize("omitted", _ROUTE_QUERY_NAMES)
def test_live_record_missing_a_route_query_is_incomplete(omitted: str) -> None:
    record = _complete_record()
    assert live.evidence_complete(record, "ab" * 32, "cd" * 20)
    for engine in ("postgres", "embedded"):
        changed = deepcopy(record)
        changed["queries"][engine].remove(omitted)
        assert not live.evidence_complete(changed, "ab" * 32, "cd" * 20)


@given(data=st.data())
def test_evidence_gate_covers_every_route_name(data: st.DataObject) -> None:
    """Any nonempty gap in either engine's recorded list stays incomplete."""
    record = _complete_record()
    required = sorted(record["queries"]["postgres"])
    engine = data.draw(st.sampled_from(("postgres", "embedded")))
    removed = data.draw(st.sets(st.sampled_from(required), min_size=1))
    changed = deepcopy(record)
    changed["queries"][engine] = [name for name in required if name not in removed]
    assert not live.evidence_complete(changed, "ab" * 32, "cd" * 20)
    extras = data.draw(
        st.sets(
            st.text(min_size=1).filter(lambda name: name not in set(required)),
            min_size=1,
        )
    )
    shuffled = data.draw(
        st.permutations([*required, *required[: len(required) // 2], *extras])
    )
    changed["queries"][engine] = shuffled
    assert live.evidence_complete(changed, "ab" * 32, "cd" * 20)


@pytest.mark.parametrize("removed", public_query_names())
def test_every_omitted_actual_query_trace_refuses(removed: str) -> None:
    from eii_product.store.parity import ParityCase, cover
    from eii_product.tools.registry import (
        public_card_descriptors,
        public_layer_descriptors,
    )

    tools = (*public_layer_descriptors(), *public_card_descriptors(cast(Any, None)))
    names = public_query_names()
    with pytest.raises(StoreRefusal, match="query not executed"):
        cover(
            tools=tools,
            cases=tuple(ParityCase(t.key, ()) for t in tools),
            traces={
                "postgres": tuple(q for q in names if q != removed),
                "embedded": names,
            },
            identities={"postgres": "ab" * 32, "embedded": "ab" * 32},
            query_names=names,
        )


@pytest.fixture(scope="module")
def full_coverage(
    offline_pair: Pair, tmp_path_factory: pytest.TempPathFactory
) -> dict[str, Any]:
    path = tmp_path_factory.mktemp("invented-coverage") / "ledger.sqlite"
    with (
        closing(LocalLedger(path)) as ledger,
        patch.object(parity, "cover", wraps=parity.cover) as cover,
    ):
        live.public_routes_proof(*offline_pair, ledger)
    return dict(cover.call_args.kwargs)


@pytest.mark.parametrize("removed", _complete_record()["queries"]["postgres"])
def test_full_proof_requires_each_execution(
    full_coverage: dict[str, Any], removed: str
) -> None:
    for engine in ("postgres", "embedded"):
        traces = full_coverage["traces"].copy()
        assert removed in set(traces[engine]), (engine, removed)
        traces[engine] = tuple(q for q in traces[engine] if q != removed)
        with pytest.raises(StoreRefusal, match=r"^query not executed$"):
            parity.cover(**{**full_coverage, "traces": traces})


@pytest.mark.parametrize("omitted", ["polygon", "distance", "walk", "drive", "default"])
def test_selected_case_coverage_is_independent_of_queries(omitted: str) -> None:
    executed = {
        (engine, case)
        for engine in ("postgres", "embedded")
        for case in live.SELECTED_CASES
    }
    live.require_selected_cases(executed)
    executed.remove(("postgres", omitted))
    with pytest.raises(ValueError, match="selected_case_missing"):
        live.require_selected_cases(executed)


def test_absent_live_record_cannot_close_selected_gate() -> None:
    with pytest.raises(ValueError, match="live_selected_evidence_pending"):
        live.require_live_selected_record(None)
    with pytest.raises(ValueError, match="live_selected_evidence_pending"):
        live.require_live_selected_record({"kind": "control", "exit": 0})


def test_live_selected_record_requires_both_commands_and_scoped_queries() -> None:
    record = {
        "kind": "live",
        "normal_exit": 0,
        "diverge_exit": 3,
        "commit": "ab" * 20,
        "release_id": "cd" * 32,
        "cases": {
            engine: list(live.SELECTED_CASES) for engine in ("postgres", "embedded")
        },
        "queries": {
            engine: list(live.SELECTED_QUERIES) for engine in ("postgres", "embedded")
        },
    }
    live.require_live_selected_record(record)
    for field in (
        "kind",
        "normal_exit",
        "diverge_exit",
        "commit",
        "release_id",
        "cases",
        "queries",
    ):
        changed = {key: value for key, value in record.items() if key != field}
        with pytest.raises(ValueError, match="live_selected_evidence_pending"):
            live.require_live_selected_record(changed)
    for omitted in live.SELECTED_QUERIES:
        traces = {
            engine: list(live.SELECTED_QUERIES) for engine in ("postgres", "embedded")
        }
        live.require_selected_queries(traces)
        traces["postgres"].remove(omitted)
        with pytest.raises(ValueError, match="selected_query_missing"):
            live.require_selected_queries(traces)


def test_live_resolver_exact_traces(offline_pair: Pair, tmp_path: Path) -> None:
    """The resolver runs before the scan and must cover exactly its declared reads."""
    ledger = LocalLedger(tmp_path / "resolver.sqlite")
    try:
        second, embedded, _ = offline_pair
        left, other = live.resolve_route_cases(second, ledger)
        right, local = live.resolve_route_cases(embedded, ledger)
        live.require_resolve_coverage({"postgres": other, "embedded": local})
        require_identical(left, right)
    finally:
        ledger.close()
