"""The routes of the residents card over HTTP, for the page test beside them.

`web/tests/component/residents-http.test.tsx` starts this module. It serves the
invented store of `test_residents_sources` on a free loopback port, prints that
port and ends when its standard input closes, so it cannot outlive its test.
Every kind of store stands four times: once sound and once for each fault.
"""

import socket
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import uvicorn
from fastapi import FastAPI
from product.tests.market_reads_support import context
from product.tests.test_market_reads import mount_for
from product.tests.test_residents_sources import invented

from eii_product.api.release import Summary, Table, build_release_router
from eii_product.api.tools import build_tools_router
from eii_product.ledger.local import LocalLedger

ENGINES = ("embedded", "postgres")
FAULTS = ("sound", "rows-relabelled", "chain-relabelled", "whole-table")


def relabel_rows(store: Any) -> None:
    """The stored rows of one figure name a wrong file of the same table."""
    for row in store.tables["pub_population_age_sex"]:
        if row["source_id"] == "SYN-men" and row["age_group"] == "15 - 64":
            row["source_id"] = "SYN-women"


def name_other_files(mount: Any, fault: str) -> None:
    """The rows are right; the opened chain names other files of the table."""
    opened = mount.opened

    def wrong(fact_id: str, seat: str | None) -> Any:
        fact, binding = mount.find(fact_id, seat)
        files = binding.rowSourceIds
        if fault == "chain-relabelled" and files == ("SYN-men",):
            files = ("SYN-women",)
        if fault == "whole-table":
            files = tuple(
                row["source_id"]
                for row in mount.rows["fact_lineage"]
                if "lin_" + row["table_name"] == fact.lineage_ref
            )
        binding = binding.model_copy(update={"rowSourceIds": files})
        mount.emitted[fact_id] = (fact, binding)
        return opened(fact_id, seat)

    mount.opened = wrong


def served(engine: str, fault: str, ledger: LocalLedger) -> FastAPI:
    store: Any = invented(engine=engine)
    if fault == "rows-relabelled":
        relabel_rows(store)
    mount: Any = mount_for(store)
    summary = Summary(
        release_id=store.release_id,
        release_kind="public_only",
        rules_version_id="SYN-rules",
        tables=[
            Table(releaseId=store.release_id, tableName=name)
            for name in store.tables
            if name != "release_manifest"
        ],
        artefacts=[],
        hour_keys=[],
        day_keys=[],
        month_keys=[],
        basemap_url=None,
    ).model_dump()
    mount.summary = lambda: summary
    if fault in ("chain-relabelled", "whole-table"):
        name_other_files(mount, fault)
    app = FastAPI()
    seat = SimpleNamespace(dependency=context)
    app.include_router(build_tools_router(store, ledger, None, seat, mount=mount))
    app.include_router(build_release_router(mount))
    return app


def main() -> None:
    with tempfile.TemporaryDirectory() as folder, socket.socket() as listener:
        ledger = LocalLedger(Path(folder) / "ledger.sqlite")
        site = FastAPI()
        for engine in ENGINES:
            for fault in FAULTS:
                site.mount(f"/{engine}/{fault}", served(engine, fault, ledger))
        server = uvicorn.Server(uvicorn.Config(site, log_level="warning"))

        def end_with_the_test() -> None:
            sys.stdin.read()
            server.should_exit = True

        threading.Thread(target=end_with_the_test, daemon=True).start()
        listener.bind(("127.0.0.1", 0))
        listener.listen()  # before the port is told: a request may come at once
        print(listener.getsockname()[1], flush=True)
        server.run(sockets=[listener])
        ledger.close()


if __name__ == "__main__":
    main()
