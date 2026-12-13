"""Lead-run BE-60 proof; the suite exercises the command with an offline runner."""

from __future__ import annotations

import os
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path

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
from eii_product.store.registry import PACKAGED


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


def _run(environ: Mapping[str, str], diverge: bool) -> int:
    target = load_proof._target(environ)
    with tempfile.TemporaryDirectory(prefix="invented-playbook-") as temporary:
        folder = Path(temporary) / "release"
        identity = build_fixture(folder, playbook=True)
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
