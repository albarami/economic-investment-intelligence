"""Lead-run BE-60 proof; the suite exercises the command with an offline runner."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
from typing import Any, cast

import live_public_release_load as load_proof
from public_release_fixture import build_fixture

from eii_product.assistant.catalogue.load import catalogue_directory, load_catalogue
from eii_product.assistant.catalogue.schema import Catalogue
from eii_product.assistant.playbooks.engine import execute, require_identical
from eii_product.assistant.playbooks.registry import load_playbook
from eii_product.assistant.templates.writer import compose
from eii_product.ledger.local import LocalLedger
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.loader import perform
from eii_product.store.postgres import PostgresStore
from eii_product.store.protocol import ReleaseStore
from eii_product.store.registry import PACKAGED
from eii_product.tools.make_area import MakeAreaContext


def judge(
    left: object, right: object, left_brief: object, right_brief: object, diverge: bool
) -> int:
    """The altered comparison returns three; an unexpected difference fails."""
    try:
        require_identical(left, right)
        require_identical(left_brief, right_brief)
    except ValueError:
        return 3 if diverge else 1
    return 1 if diverge else 0


def public_query_names() -> tuple[str, ...]:
    """Exact owned S3-T22 query inventory plus mounted source-chain reads."""
    from eii_product.tools.registry import (
        public_card_descriptors,
        public_layer_descriptors,
        public_transport_queries,
    )

    names = {
        q
        for tool in (
            *public_layer_descriptors(),
            *public_card_descriptors(cast(Any, None)),
        )
        for q in tool.queries
    }
    return tuple(sorted(names | set(public_transport_queries())))


def evidence_complete(record: Mapping[str, object], identity: str, commit: str) -> bool:
    """Lead gate predicate: pending, incomplete or another commit never closes it."""
    queries = record.get("queries")
    return (
        record.get("state") == "complete"
        and record.get("release_id") == identity
        and record.get("commit") == commit
        and record.get("exits") == [0, 3]
        and isinstance(queries, dict)
        and set(queries) == {"postgres", "embedded"}
        and all(
            isinstance(queries[engine], list)
            and set(queries[engine]) == set(public_query_names())
            for engine in queries
        )
    )


def public_projection(
    store: ReleaseStore, folder: Path
) -> tuple[list[dict[str, Any]], tuple[str, ...], MakeAreaContext]:
    """Execute one store's complete projection; offline tests make no live claim."""
    from eii_core.shapes import canonical_ring
    from eii_product.api.area_context import AreaContextFactory
    from eii_product.api.public_layers import PUBLIC_LAYER_KEYS, read_layer
    from eii_product.api.release import MountedRelease
    from eii_product.api.session_store import SessionShapes
    from eii_product.store.parity import TracingStore
    from eii_product.tools.make_area import RegisteredShape, ShapeMiss, make_area
    from eii_product.tools.public_context_tools import run_card

    class Shapes(SessionShapes):
        def find(self, key: str) -> RegisteredShape | ShapeMiss:
            return (
                RegisteredShape(
                    canonical_ring(((0.5, 0.5), (0.5, 2.5), (2.5, 2.5), (2.5, 0.5)))
                )
                if key == "ab" * 32
                else ShapeMiss("unknown")
            )

    found: list[str] = []
    traced = TracingStore(store, found)
    context = AreaContextFactory(store.release_id, None).for_session(Shapes())
    made = make_area(traced, {"shape_id": "ab" * 32}, context)
    if made.payload is None:
        raise ValueError("fixture_area_missing")
    mount = MountedRelease(traced, folder)
    output = [mount.summary()]
    for key in PUBLIC_LAYER_KEYS:
        body = mount.layer(read_layer(traced, key))
        output.append(body)
    for tool, args in (
        (
            "night_lights",
            {"area_id": made.payload["area_id"], "month_key": "2026-03"},
        ),
        (
            "population_age_sex",
            {"area_id": made.payload["area_id"], "split": "sex"},
        ),
        ("venue_busyness", {"place_keys": ["INVENTED-venue-a"]}),
    ):
        result = run_card(traced, tool, args, context)
        from eii_product.api.results import PublicResult

        if not isinstance(result, PublicResult):
            raise ValueError("fixture_card_missing")
        mount.card(result)
        output.append(
            dict(
                tool=tool,
                status=result.status,
                facts=[f.model_dump(mode="json") for f in result.facts],
                payload=result.payload,
            )
        )
    output.extend(mount.project(*emitted) for emitted in mount.emitted.values())
    return output, tuple(found), context


def public_routes_proof(
    postgres: PostgresStore,
    embedded: EmbeddedStore,
    folder: Path,
    ledger: LocalLedger,
    *,
    diverge: bool = False,
) -> dict[str, tuple[str, ...]]:
    """Require actual adapters before executing or reporting two-store evidence."""
    from eii_product.store.parity import ParityCase, cover
    from eii_product.tools.registry import (
        public_card_descriptors,
        public_layer_descriptors,
    )

    del ledger
    if type(postgres) is not PostgresStore or type(embedded) is not EmbeddedStore:
        raise ValueError("actual_stores_required")
    traces: dict[str, tuple[str, ...]] = {}
    outputs = []
    for store in (postgres, embedded):
        output, trace, context = public_projection(store, folder)
        traces[store.engine] = trace
        outputs.append(output)
    tools = (*public_layer_descriptors(), *public_card_descriptors(context))
    cover(
        tools=tools,
        cases=tuple(ParityCase(t.key, ()) for t in tools),
        traces=traces,
        identities={s.engine: s.release_id for s in (postgres, embedded)},
        query_names=public_query_names(),
    )
    require_identical(outputs[0], outputs[1])
    if diverge:
        changed = deepcopy(outputs[1])
        changed.pop()
        if judge(outputs[0], changed, {}, {}, True) != 3:
            raise ValueError("divergence_not_detected")
    print(
        json.dumps(dict(release_id=postgres.release_id, queries=traces), sort_keys=True)
    )
    return traces


def _run(environ: Mapping[str, str], diverge: bool) -> int:
    target = load_proof._target(environ)
    with tempfile.TemporaryDirectory(prefix="invented-playbook-") as temporary:
        folder = Path(temporary) / "release"
        identity = build_fixture(folder, cards=True)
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
                ledger = LocalLedger(Path(temporary) / "ledger.sqlite")
                stack.callback(ledger.close)
                catalogue = load_catalogue(catalogue_directory())
                if not isinstance(catalogue, Catalogue):
                    raise ValueError("catalogue_invalid")
                definition = load_playbook("site_check", catalogue)
                inputs = {
                    "activity": "INVENTED-activity",
                    "pin": {"lat": 25, "lon": 51},
                    "lang": "en",
                }
                results = []
                for store in (postgres, embedded):
                    for suffix in ("a", "b"):
                        bundle = execute(
                            store,
                            definition,
                            inputs,
                            catalogue,
                            ledger,
                            "INVENTED-" + store.engine + suffix,
                        )
                        results.append(
                            (
                                bundle.wire(),
                                compose(bundle, definition, catalogue).wire(),
                            )
                        )
                baseline, brief = results[0]
                for bundle_wire, rendered in results[1:]:
                    require_identical(baseline, bundle_wire)
                    require_identical(brief, rendered)
                public_routes_proof(postgres, embedded, folder, ledger, diverge=diverge)
                changed = deepcopy(results[-1][0])
                if diverge:
                    changed["steps"].reverse()
                return judge(baseline, changed, brief, results[-1][1], diverge)
        finally:
            try:
                if created:
                    load_proof._remove(setup, identity)
            finally:
                load_proof._close(setup)


def main(
    args: Sequence[str],
    environ: Mapping[str, str],
    *,
    runner: Callable[[Mapping[str, str], bool], int] = _run,
) -> int:
    if list(args) not in ([], ["--diverge"]):
        print("FAIL public-playbook: usage")
        return 2
    try:
        code = runner(environ, list(args) == ["--diverge"])
    except Exception:
        print("FAIL public-playbook: proof_failed")
        return 1
    print(
        {0: "PASS public-playbook", 3: "PASS public-playbook: divergence detected"}.get(
            code, "FAIL public-playbook: comparison"
        )
    )
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], os.environ))
