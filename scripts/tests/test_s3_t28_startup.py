"""Closed health, direct startup policy and independent exposure plants."""

from __future__ import annotations

import asyncio
import hashlib
import importlib
import io
import json
import logging
import shutil
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, redirect_stderr
from pathlib import Path
from typing import Any, cast
from unittest.mock import Mock, patch

from fastapi.routing import APIRoute
from pydantic import ValidationError
from s3_t28_support import COMMIT, IDENTITY, WorkspaceCase, snapshots
from test_s3_t28_promotion import request

from eii_core.manifest import canonical_json, release_hash
from eii_product.api import health
from eii_product.api.app import create_app
from eii_product.api.health import Health, HealthSource, build_router, local_assets
from eii_product.api.startup import ServingPolicy
from eii_product.config import ConfigError
from eii_product.store.postgres import PostgresStore, release_schema
from eii_product.store.protocol import (
    NormalValue,
    QueryResult,
    StoreHealth,
    StoreRefusal,
)
from eii_product.store.receipt import RECEIPT_NAME, ReceiptRefusal
from eii_product.store.registry import PACKAGED
from eii_product.store.release_check import (
    CheckedRelease,
    ReleaseRefusal,
    check_release,
    manifest_rows,
)
from eii_product.store.startup import StartupRefusal
from operations import deploy, serve
from operations.common import Refusal, encoded, sha
from operations.evidence import exposure


class Startup(WorkspaceCase):
    @contextmanager
    def probe_clock(self, entered: threading.Event) -> Iterator[list[float]]:
        """Advance the probe's clock by its join budget once the worker blocks."""
        clock = [0.0]
        join = threading.Thread.join

        def budget_join(thread: threading.Thread, timeout: float | None = None) -> None:
            self.assertTrue(entered.wait(1.0))
            if timeout is None:
                self.fail("probe join requires its timeout budget")
            clock[0] += timeout
            join(thread, timeout=0.0)

        with (
            patch(
                "eii_product.api.health.time.monotonic", side_effect=lambda: clock[0]
            ),
            patch("threading.Thread.join", autospec=True, side_effect=budget_join),
        ):
            yield clock

    def run_service(
        self,
        visit: Callable[[PostgresStore, HealthSource], None],
        connections: list[Mock],
        *,
        fail_build: bool = False,
    ) -> None:
        checked, receipt, _, _ = snapshots(self.root)
        (self.root / RECEIPT_NAME).write_bytes(encoded(receipt))
        target = dict(request(), backend_port=1)
        env = Mock(release=self.root)
        env.name = "staging"
        args = [
            "serve",
            "--port",
            "1",
            "--release-id",
            IDENTITY,
            "--application-sha256",
            target["application_sha256"],
        ]
        spec = PACKAGED.get("public_release_manifest")
        assert spec is not None
        rows = sorted(
            manifest_rows(checked.document), key=lambda row: str(row["table_name"])
        )

        def connect(_: object) -> Mock:
            cursor = Mock(description=[(col.name,) for col in spec.returns])
            cursor.fetchone.return_value = (release_schema(IDENTITY),)
            cursor.fetchall.return_value = [
                tuple(row[col.name] for col in spec.returns) for row in rows
            ]
            connection = Mock(
                autocommit=True,
                closed=False,
                close=Mock(),
                cursor=Mock(return_value=cursor),
            )
            connection.execute.return_value.fetchone.return_value = ("4s",)
            connections.append(connection)
            return connection

        def build(_: object, **kwargs: Any) -> Any:
            if fail_build:
                raise RuntimeError("INVENTED-build")
            return kwargs

        def run(app: Any, **options: Any) -> None:
            visit(app["store"], app["health_source"])

        with (
            patch.object(sys, "argv", args),
            patch.dict(sys.modules, uvicorn=Mock(run=run)),
            patch.object(serve, "verify_runtime"),
            patch.object(serve, "_environment", return_value=(env, {})),
            patch.object(serve, "_start_reason"),
            patch("operations.deploy.request_for", return_value=target),
            patch("operations.evidence.exposure"),
            patch(
                "operations.runtime.installed",
                return_value=(serve.APPLICATION_ROOT, {}),
            ),
            patch("operations.activation.entries", return_value=[{"request": target}]),
            patch("operations.runtime.app_connection", side_effect=connect),
            patch("eii_product.store.startup.verify_startup", return_value=checked),
            patch(
                "eii_product.store.release_check.check_release", return_value=checked
            ),
            patch("eii_product.api.map_assets.map_asset_paths"),
            patch(
                "eii_product.api.health.local_assets", return_value=("ok", "ok", "ok")
            ),
            patch("eii_product.api.area_context.routing_from_release"),
            patch("eii_product.store.embedded.EmbeddedStore"),
            patch(
                "eii_product.ledger.local.LocalLedger",
                return_value=Mock(row_count=lambda: 0),
            ),
            patch(
                "operations.config.persistent_paths",
                return_value=(self.root / "journal", self.root / "counts"),
            ),
            patch("eii_product.api.app.create_app", side_effect=build),
        ):
            self.assertEqual(serve.main(), 0)

    def test_reader_cannot_hold_ping(self) -> None:
        def visit(store: PostgresStore, source: HealthSource) -> None:
            with store._lock:
                result = source.read()
            self.finish_probe(source)
            self.assertEqual((result.postgres, result.status), ("up", "ok"))

        self.run_service(visit, [])

    def test_reader_between_ping_and_comparison(self) -> None:
        def visit(store: PostgresStore, source: HealthSource) -> None:
            def after_ping(*args: Any) -> None:
                store._lock.acquire()
                serve_receipt(*args)

            serve_receipt = serve.receipt_valid
            with patch.object(serve, "receipt_valid", after_ping):
                try:
                    result = source.read()
                finally:
                    if store._lock.locked():
                        store._lock.release()
                    self.finish_probe(source)
            self.assertEqual((result.parity, result.status), ("identical", "ok"))

        self.run_service(visit, [])

    def test_two_connections_and_only_one_for_visitors(self) -> None:
        connections: list[Mock] = []

        def visit(store: PostgresStore, source: HealthSource) -> None:
            self.assertEqual(len(connections), 2)
            first, second = connections
            second.cursor.reset_mock()
            store.fetch(PACKAGED.lookup("public_release_manifest"), {})
            second.cursor.assert_not_called()
            first.cursor.reset_mock()
            self.assertEqual(source.read().status, "ok")
            first.cursor.assert_not_called()
            self.assertEqual(second.cursor.call_count, 2)

        self.run_service(visit, connections)
        for connection in connections:
            connection.close.assert_called_once_with()

    def test_both_connections_close_on_failed_start(self) -> None:
        connections: list[Mock] = []
        with self.assertRaisesRegex(RuntimeError, "^INVENTED-build$"):
            self.run_service(Mock(), connections, fail_build=True)
        self.assertEqual(len(connections), 2)
        for connection in connections:
            connection.close.assert_called_once_with()

    def test_closed_serving_connection_degrades(self) -> None:
        connections: list[Mock] = []

        def visit(store: PostgresStore, source: HealthSource) -> None:
            connections[0].closed = True
            status, body = self.http_health(source)
            self.assert_outcome(status, body, 503, ("degraded", "down", "identical"))

        self.run_service(visit, connections)

    def test_database_gone_before_and_after_first_visitor(self) -> None:
        connections: list[Mock] = []

        def visit(store: PostgresStore, source: HealthSource) -> None:
            self.assertEqual(source.read().status, "ok")
            for connection in connections:
                connection.cursor.return_value.execute.side_effect = OSError("INVENTED")
            for phase in ("before", "after"):
                if phase == "after":
                    with self.assertRaisesRegex(
                        StoreRefusal, "^engine operation failed$"
                    ):
                        store.fetch(PACKAGED.lookup("public_release_manifest"), {})
                    connections[0].closed = True
                start = time.perf_counter()
                status, body = self.http_health(source)
                elapsed = time.perf_counter() - start
                print(f"{phase} visitor: {elapsed:.6f}s")
                self.assertLess(elapsed, health.HEALTH_PROBE_BUDGET_SECONDS)
                self.assert_outcome(
                    status, body, 503, ("degraded", "down", "unverified")
                )
            for connection in connections:
                connection.cursor.return_value.execute.side_effect = None
            self.assertEqual(source.read().postgres, "down")

        self.run_service(visit, connections)

    def test_deploy_requires_up_even_on_ok(self) -> None:
        source = HealthSource(
            self.store(), Mock(), lambda: 0, lambda: ("ok", "ok", "ok")
        )
        body = source.read().model_dump()
        for word in ("up", "down", "unverified"):
            with (
                self.subTest(word=word),
                patch(
                    "operations.deploy.get",
                    return_value=(200, encoded(dict(body, postgres=word))),
                ),
            ):
                if word == "up":
                    self.assertEqual(deploy.health_probe(1, 4.0), body)
                else:
                    with self.assertRaises(Refusal) as error:
                        deploy.health_probe(1, 4.0)
                    self.assertEqual(error.exception.reason, "startup_not_ready")

    def test_postgres_vocabulary(self) -> None:
        source = HealthSource(
            self.store(), Mock(), lambda: 0, lambda: ("ok", "ok", "ok")
        )
        body = source.read().model_dump()
        with self.assertRaises(ValidationError) as error:
            Health.model_validate(dict(body, postgres="unverified_more"))
        self.assertEqual(error.exception.errors()[0]["loc"], ("postgres",))
        self.assertEqual(error.exception.errors()[0]["type"], "literal_error")
        self.assertEqual(
            Health.model_validate(dict(body, postgres="unverified")).postgres,
            "unverified",
        )

    def test_ping_expires_while_reading_assets(self) -> None:
        clock = [0.0]

        def assets() -> tuple[
            health.AssetStatus, health.AssetStatus, health.AssetStatus
        ]:
            clock[0] = 5.0
            return ("ok", "ok", "ok")

        source = HealthSource(self.store(), Mock(), lambda: 0, assets)
        with patch.object(health, "time", monotonic=lambda: clock[0]):
            status, body = self.http_health(source)
        self.assert_outcome(status, body, 503, ("degraded", "unverified", "identical"))

    def test_late_ping_is_not_a_timely_answer(self) -> None:
        clock = [0.0]

        def late(_: float) -> StoreHealth:
            clock[0] = 4.25
            return StoreHealth(ok=True)

        store = self.store()
        store.ping.side_effect = late
        join = threading.Thread.join
        source = HealthSource(store, Mock(), lambda: 0, lambda: ("ok", "ok", "ok"))
        with (
            patch.object(health, "time", monotonic=lambda: clock[0]),
            patch.object(
                threading.Thread, "join", lambda thread, timeout=None: join(thread, 1.0)
            ),
            self.assertLogs("eii_product.api.health", level="WARNING") as logs,
        ):
            status, body = self.http_health(source)
            self.assert_outcome(
                status, body, 503, ("degraded", "unverified", "identical")
            )
        self.assertEqual(
            [record.getMessage() for record in logs.records],
            ["health_probe_refused database verification_timeout 4250 0"],
        )

    def test_plain_probe_warnings(self) -> None:
        for database, comparison, fault, expected in (
            (1.0, 1.0, "", ""),
            (1.25, 1.5, "", "health_probe_slow comparison verification_slow 1250 1500"),
            (1.25, 0.5, "", "health_probe_slow database verification_slow 1250 500"),
            (0.25, 1.5, "", "health_probe_slow comparison verification_slow 250 1500"),
            (
                0.25,
                0.0,
                "database",
                "health_probe_refused database operation_os_error 250 0",
            ),
            (
                0.25,
                0.5,
                "comparison",
                "health_probe_refused comparison operation_os_error 250 500",
            ),
        ):
            with self.subTest(expected=expected):
                self.assert_warning(database, comparison, fault, expected)

    def assert_warning(
        self, database: float, comparison: float, fault: str, expected: str
    ) -> None:
        clock = [0.0]

        def step(name: str, seconds: float) -> None:
            clock[0] += seconds
            if fault == name:
                raise OSError("INVENTED-driver-text")

        def ping(_: float) -> StoreHealth:
            step("database", database)
            return StoreHealth(ok=True)

        def verify() -> None:
            step("comparison", comparison)

        store = self.store()
        store.ping.side_effect = ping
        source = HealthSource(store, verify, lambda: 0, lambda: ("ok", "ok", "ok"))
        stream = io.StringIO()
        with (
            patch.object(health, "time", monotonic=lambda: clock[0]),
            patch.object(logging, "getLogger", return_value=logging.Logger("probe")),
            redirect_stderr(stream),
        ):
            source.read()
            self.assertEqual(stream.getvalue().strip(), expected)

    def measure_reader(self, hold_seconds: float) -> None:
        def visit(store: PostgresStore, source: HealthSource) -> None:
            for _ in range(20):
                entered = threading.Event()

                def reader(entered: threading.Event = entered) -> None:
                    with store._lock:
                        entered.set()
                        time.sleep(hold_seconds)

                thread = threading.Thread(target=reader)
                thread.start()
                entered.wait()
                start = time.perf_counter()
                result = source.read()
                print(result.postgres, time.perf_counter() - start)
                thread.join()
                self.finish_probe(source)

        self.run_service(visit, [])

    def mounted_identity(self) -> tuple[Callable[[], None], Any]:
        checked, receipt, _, _ = snapshots(self.root)
        (self.root / RECEIPT_NAME).write_bytes(encoded(receipt))
        store = self.store()
        self.bind_rows(store, IDENTITY, checked.document)
        return (
            lambda: serve.confirm_mounted_identity(
                self.root, IDENTITY, checked.document, store
            ),
            store,
        )

    def test_health_probe_rehashes_the_release_on_each_probe(self) -> None:
        """Each probe checks the release again; a second read is a second hash."""
        folder, release_id, store, document = self.mount_release()
        calls: list[Path] = []

        def counting(target: Path) -> object:
            calls.append(target)
            return _checked_release(target)

        source = HealthSource(
            store,
            self.release_verify(folder, release_id, store, document, seal=False),
            lambda: 0,
            lambda: ("ok", "ok", "ok"),
        )
        with patch(
            "eii_product.store.release_check.check_release", side_effect=counting
        ):
            first = source.read()
            self.finish_probe(source, threading.Event())
            second = source.read()
        self.assertEqual(
            (first.status, first.postgres, first.parity), ("ok", "up", "identical")
        )
        self.assertEqual(
            (second.status, second.postgres, second.parity), ("ok", "up", "identical")
        )
        self.assertEqual(len(calls), 2)
        self.assertEqual(set(calls), {folder})

    def test_health_probe_slow_verifier_keeps_postgres_up(self) -> None:
        verify, store = self.mounted_identity()
        release = threading.Event()
        verifying = threading.Event()

        def slow_verify() -> None:
            verifying.set()
            release.wait()
            verify()

        source = HealthSource(store, slow_verify, lambda: 0, lambda: ("ok", "ok", "ok"))
        try:
            with (
                self.probe_clock(verifying),
                self.assertLogs("eii_product.api.health", level="WARNING") as logs,
            ):
                started = time.monotonic()
                result = source.read()
                self.assertEqual(
                    (result.postgres, result.parity, result.status),
                    ("up", "unverified", "degraded"),
                )
                self.assertLess(
                    time.monotonic() - started, health.POSTGRES_PING_MAX_AGE_SECONDS
                )
            self.assertEqual(len(logs.records), 1)
            self.assertEqual(
                logs.records[0].getMessage(),
                "health_probe_refused comparison verification_timeout 0 4000",
            )
            self.assertEqual(logs.records[0].levelname, "WARNING")
            self.assertEqual(
                getattr(logs.records[0], "error_code", None), "verification_timeout"
            )
        finally:
            release.set()
            assert source._probe.thread is not None
            source._probe.thread.join()

    def test_health_probe_stale_ping_reads_unverified(self) -> None:
        verify, store = self.mounted_identity()
        release = threading.Event()
        verifying = threading.Event()

        def slow_verify() -> None:
            verifying.set()
            release.wait()
            verify()

        source = HealthSource(store, slow_verify, lambda: 0, lambda: ("ok", "ok", "ok"))
        try:
            with (
                self.probe_clock(verifying) as clock,
                self.assertLogs("eii_product.api.health", level="WARNING") as logs,
            ):
                self.assertEqual(source.read().postgres, "up")
                clock[0] = 5.0
                self.assertEqual(source.read().postgres, "unverified")
                clock[0] = 5.2
                result = source.read()
                self.assertEqual(result.postgres, "unverified")
                self.assertEqual(result.status, "degraded")
            self.assertEqual(
                [getattr(record, "error_code", None) for record in logs.records],
                ["verification_timeout"] * 3,
            )
            store.ping.assert_called_once_with(4.0)
        finally:
            release.set()
            assert source._probe.thread is not None
            source._probe.thread.join()

    def test_health_probe_completed_stale_ping_reads_unverified(self) -> None:
        for age in (5.0, 5.2):
            with self.subTest(age=age):
                self.completed_ping(age)

    def completed_ping(self, age: float) -> None:
        verify, store = self.mounted_identity()
        release = threading.Event()
        verifying = threading.Event()
        clock = [0.0]
        join = threading.Thread.join

        def slow_verify() -> None:
            verifying.set()
            release.wait()
            verify()

        def completing_join(thread: threading.Thread, timeout: float) -> None:
            self.assertTrue(verifying.wait(1.0))
            clock[0] = age
            release.set()
            join(thread, timeout=1.0)
            self.assertFalse(thread.is_alive())

        source = HealthSource(store, slow_verify, lambda: 0, lambda: ("ok", "ok", "ok"))
        try:
            with (
                patch(
                    "eii_product.api.health.time.monotonic",
                    side_effect=lambda: clock[0],
                ),
                patch(
                    "threading.Thread.join", autospec=True, side_effect=completing_join
                ),
            ):
                result = source.read()
                self.assertEqual(result.postgres, "unverified")
                self.assertEqual(result.status, "degraded")
                self.assertEqual(result.parity, "identical")
            store.ping.assert_called_once_with(4.0)
        finally:
            release.set()
            assert source._probe.thread is not None
            join(source._probe.thread)

    def test_health_probe_unanswered_ping_is_unverified(self) -> None:
        verify, store = self.mounted_identity()
        release = threading.Event()
        pinging = threading.Event()

        def slow_ping(timeout: float) -> StoreHealth:
            pinging.set()
            release.wait()
            return StoreHealth(ok=True)

        store.ping.side_effect = slow_ping
        source = HealthSource(store, verify, lambda: 0, lambda: ("ok", "ok", "ok"))
        try:
            with (
                self.probe_clock(pinging),
                self.assertLogs("eii_product.api.health", level="WARNING") as logs,
            ):
                result = source.read()
            self.assertEqual(result.postgres, "unverified")
            self.assertEqual(
                logs.records[0].getMessage(),
                "health_probe_refused database verification_timeout 4000 0",
            )
            self.assertEqual(result.status, "degraded")
            self.assertEqual(
                [getattr(record, "error_code", None) for record in logs.records],
                ["verification_timeout"],
            )
        finally:
            release.set()
            assert source._probe.thread is not None
            source._probe.thread.join()

    def test_health_probe_negative_ping_skips_verification(self) -> None:
        _, store = self.mounted_identity()
        store.ping.return_value = Mock(ok=False)
        verify = Mock()
        source = HealthSource(store, verify, lambda: 0, lambda: ("ok", "ok", "ok"))
        result = source.read()
        self.assertEqual(result.postgres, "down")
        self.assertEqual(result.status, "degraded")
        verify.assert_not_called()

    def test_mounted_identity_mismatch_is_startup_identity_mismatch(self) -> None:
        verify, store = self.mounted_identity()
        result = store.fetch.return_value
        rows = [list(row) for row in result.rows]
        rows[0][result.columns.index("sha256")] = "de" * 32
        store.fetch.return_value = QueryResult(result.columns, tuple(map(tuple, rows)))
        with self.assertRaises(Refusal) as caught:
            verify()
        self.assertEqual(caught.exception.reason, "startup_identity_mismatch")

    def test_mounted_identity_receipt_missing(self) -> None:
        verify, _ = self.mounted_identity()
        (self.root / RECEIPT_NAME).unlink()
        with self.assertRaises(ReceiptRefusal) as caught:
            verify()
        self.assertEqual(caught.exception.reason, "receipt_missing")

    def test_mounted_identity_receipt_unreadable(self) -> None:
        verify, _ = self.mounted_identity()
        (self.root / RECEIPT_NAME).write_bytes(b"not-json")
        with self.assertRaises(ReceiptRefusal) as caught:
            verify()
        self.assertEqual(caught.exception.reason, "receipt_unreadable")

    def change_receipt(self, **changes: object) -> None:
        path = self.root / RECEIPT_NAME
        path.write_bytes(encoded(dict(json.loads(path.read_bytes()), **changes)))

    def test_mounted_identity_receipt_forbidden_field(self) -> None:
        verify, _ = self.mounted_identity()
        self.change_receipt(window_key="INVENTED-window")
        with self.assertRaises(ReceiptRefusal) as caught:
            verify()
        self.assertEqual(caught.exception.reason, "receipt_forbidden_field")

    def test_mounted_identity_receipt_not_complete(self) -> None:
        verify, _ = self.mounted_identity()
        self.change_receipt(state="partial")
        with self.assertRaises(ReceiptRefusal) as caught:
            verify()
        self.assertEqual(caught.exception.reason, "receipt_not_complete")

    def test_mounted_identity_receipt_release_mismatch(self) -> None:
        verify, _ = self.mounted_identity()
        self.change_receipt(release_id="c" + IDENTITY[1:])
        with self.assertRaises(ReceiptRefusal) as caught:
            verify()
        self.assertEqual(caught.exception.reason, "receipt_release_mismatch")

    def test_mounted_identity_store_refusal_keeps_postgres_up(self) -> None:
        verify, store = self.mounted_identity()
        store.fetch.side_effect = StoreRefusal("STORE_UNAVAILABLE")
        source = HealthSource(store, verify, lambda: 0, lambda: ("ok", "ok", "ok"))
        with self.assertLogs("eii_product.api.health", level="WARNING") as logs:
            result = source.read()
        self.assertEqual(
            (result.postgres, result.parity, result.status),
            ("up", "failed", "degraded"),
        )
        self.assertEqual(
            getattr(logs.records[0], "error_code", None), "STORE_UNAVAILABLE"
        )

    def test_http_health_status_for_each_independent_degradation(self) -> None:
        store = self.store()
        verify = Mock()
        assets = Mock(return_value=("ok", "ok", "ok"))
        source = HealthSource(store, verify, lambda: 2, assets)
        route = build_router(source).routes[0]
        assert isinstance(route, APIRoute)
        endpoint = route.endpoint
        self.assertEqual(asyncio.run(endpoint()).status_code, 200)
        for mode in ("postgres", "receipt", "parity", "tiles", "fonts", "replays"):
            store.ping.side_effect = None
            verify.side_effect = None
            assets.return_value = ("ok", "ok", "ok")
            if mode == "postgres":
                store.ping.side_effect = OSError("INVENTED-offline")
            elif mode in {"receipt", "parity"}:
                verify.side_effect = StartupRefusal(
                    "receipt_not_complete"
                    if mode == "receipt"
                    else "startup_parity_failed"
                )
            else:
                values = ["ok", "ok", "ok"]
                values[("tiles", "fonts", "replays").index(mode)] = "missing"
                assets.return_value = tuple(values)
            with self.subTest(mode=mode):
                response = asyncio.run(endpoint())
                self.assertEqual(response.status_code, 503)
                self.assertEqual(json.loads(response.body)["store"], "postgres")

    def test_local_assets_reflect_present_and_missing_inputs(self) -> None:
        from eii_product.store.release_check import CheckedRelease

        release, web = self.root / "release", self.root / "web"
        (release / "artefacts/tiles").mkdir(parents=True)
        (release / "artefacts/fonts/Noto Sans Medium").mkdir(parents=True)
        (web / "assets").mkdir(parents=True)
        (release / "artefacts/tiles/basemap.pmtiles").write_bytes(b"INVENTED-tile")
        (release / "artefacts/fonts/Noto Sans Medium/0-255.pbf").write_bytes(
            b"INVENTED-glyph"
        )
        (web / "assets/font.woff2").write_bytes(b"INVENTED-font")
        checked = CheckedRelease(
            release,
            {
                "artefacts": [
                    {"path": "artefacts/tiles/basemap.pmtiles"},
                    {"path": "artefacts/fonts/Noto Sans Medium/0-255.pbf"},
                ]
            },
            {},
        )
        self.assertEqual(local_assets(checked, web), ("ok", "ok", "ok"))
        (release / "artefacts/tiles/basemap.pmtiles").unlink()
        self.assertEqual(local_assets(checked, web), ("missing", "ok", "ok"))
        (web / "assets/font.woff2").unlink()
        self.assertEqual(local_assets(checked, web), ("missing", "missing", "ok"))

    def test_failed_new_entry_readiness_stops_only_that_owned_child(self) -> None:
        from operations.config import Environment
        from operations.deploy import up

        env = Environment(
            "live",
            self.root / "live/releases" / IDENTITY,
            self.root / "live/state",
            8088,
            ("127.0.0.1", 5432, "INVENTED_live"),
        )
        env.state.mkdir(parents=True)
        raw = request()
        child = dict(pid=17, release_id=IDENTITY)
        with (
            patch("operations.deploy.read_environment", return_value=env),
            patch("operations.deploy.verify_peers"),
            patch("operations.deploy.request_for", return_value=raw),
            patch(
                "operations.deploy.installed",
                return_value=(self.root, dict(features=[])),
            ),
            patch("operations.deploy.check_stores"),
            patch("operations.deploy.activate", return_value=raw),
            patch("operations.deploy.process.launch", return_value=child),
            patch(
                "operations.deploy.process.wait_ready",
                side_effect=Refusal("startup_not_ready"),
            ),
            patch("operations.deploy.process.terminate") as stop,
        ):
            with self.assertRaisesRegex(Refusal, "startup_not_ready"):
                up({})
            stop.assert_called_once_with(child, "live")

    def store(self) -> Any:
        store = Mock()
        store.engine = "postgres"
        store.release_id = IDENTITY
        store.ping.return_value = StoreHealth(ok=True)
        return store

    def test_health_exact_keys_types_enums_and_secret_absence(self) -> None:
        store = self.store()
        verify = Mock()
        source = HealthSource(store, verify, lambda: 3, lambda: ("ok", "ok", "ok"))
        value = source.read().model_dump()
        self.assertEqual(
            set(value),
            {
                "status",
                "store",
                "postgres",
                "release_id",
                "release_hash",
                "parity",
                "ledger",
                "local_ledger_rows",
                "model",
                "traffic",
                "tiles",
                "fonts",
                "replays",
            },
        )
        self.assertEqual(value["status"], "ok")
        self.assertEqual(value["local_ledger_rows"], 3)
        store.ping.side_effect = RuntimeError("SYN-secret-health-marker")
        down = source.read().model_dump()
        self.assertEqual(
            (down["status"], down["postgres"], down["store"]),
            ("degraded", "down", "postgres"),
        )
        self.assertNotIn("SYN-secret-health-marker", json.dumps(down))
        store.ping.side_effect = None
        verify.side_effect = ValueError("SYN-secret-health-marker")
        self.assertEqual(source.read().parity, "failed")
        for changed in (
            dict(value, extra="SYN-secret-health-marker"),
            dict(value, traffic="unknown"),
        ):
            with self.subTest(changed=set(changed)), self.assertRaises(ValidationError):
                Health.model_validate(changed)

    def test_direct_factory_requires_verified_policy(self) -> None:
        for folder in (None, self.root):
            with (
                self.subTest(release=folder is not None),
                self.assertRaisesRegex(ConfigError, "startup_policy_required"),
            ):
                create_app(
                    self.root,
                    store=self.store(),
                    ledger=Mock(),
                    release_dir=folder,
                    web_dir=self.root,
                    count_path=self.root / "count.log",
                    key_reader=lambda: None,
                    offline_reader=lambda: True,
                    fc_setting_reader=lambda: None,
                )
        with self.assertRaisesRegex(ConfigError, "release_dir_required"):
            create_app(
                self.root,
                store=self.store(),
                ledger=Mock(),
                web_dir=self.root,
                count_path=self.root / "count.log",
                key_reader=lambda: None,
                offline_reader=lambda: True,
                fc_setting_reader=lambda: None,
                startup_policy=ServingPolicy("live", IDENTITY, lambda: None),
            )

    def test_hung_postgres_degrades_within_five_seconds_without_switch(self) -> None:
        release = threading.Event()
        pinging = threading.Event()
        store = self.store()

        def block_ping(_: float) -> StoreHealth:
            pinging.set()
            release.wait()
            return StoreHealth(ok=True)

        store.ping.side_effect = block_ping
        source = HealthSource(
            store, lambda: None, lambda: 0, lambda: ("ok", "ok", "ok")
        )
        try:
            with self.probe_clock(pinging) as clock:
                started = time.monotonic()
                real_started = time.perf_counter()
                result = source.read()
                real_elapsed = time.perf_counter() - real_started
                simulated_join = clock[0] - started
                self.assertLess(time.monotonic() - started, 5.0)
                self.assertLess(real_elapsed + simulated_join, 5.0)
                self.assertEqual(
                    (result.status, result.postgres, result.store),
                    ("degraded", "unverified", "postgres"),
                )
                thread = source._probe.thread
                source.read()
                self.assertIs(source._probe.thread, thread)
        finally:
            release.set()
            assert source._probe.thread is not None
            source._probe.thread.join()

    def test_direct_policy_runs_shared_verifier_and_rejects_traffic(self) -> None:
        verify = Mock()
        policy = ServingPolicy("live", IDENTITY, verify)
        policy.require(self.store(), self.root)
        verify.assert_called_once()
        bad: Any = "live"
        with self.assertRaisesRegex(StartupRefusal, "traffic_mode_refused"):
            ServingPolicy("live", IDENTITY, verify, traffic=bad).require(
                self.store(), self.root
            )
        verify.side_effect = StartupRefusal("startup_parity_failed")
        with self.assertRaisesRegex(StartupRefusal, "startup_parity_failed"):
            policy.require(self.store(), self.root)

    def test_loopback_needs_no_gate(self) -> None:
        exposure(self.root, request())

    def test_each_public_gate_failure_and_lead_handover(self) -> None:
        raw = request()
        raw.update(operation="expose_public", exposure="public_entry")
        callback = Mock()
        for mode in ("missing", "failed", "commit", "release"):
            gate = dict(
                gate="S3",
                verdict="APPROVED",
                **{
                    key: raw[key]
                    for key in ("code_version", "release_id", "application_sha256")
                },
            )
            if mode == "failed":
                gate["verdict"] = "REJECTED"
            elif mode == "commit":
                gate["code_version"] = "ba" * 20
            elif mode == "release":
                gate["release_id"] = "ac" * 32
            path = self.root / "gate.json"
            path.write_bytes(encoded(gate))
            raw["gate_approval"] = (
                None if mode == "missing" else dict(file=path.name, sha256=sha(path))
            )
            with (
                self.subTest(mode=mode),
                self.assertRaisesRegex(Refusal, "public_gate_approval_required"),
            ):
                exposure(self.root, raw, callback)
            callback.assert_not_called()
        gate.update(code_version=COMMIT, release_id=IDENTITY)
        path.write_bytes(encoded(gate))
        raw["gate_approval"] = dict(file=path.name, sha256=sha(path))
        exposure(self.root, raw, callback)
        callback.assert_not_called()  # Validation does not open an entry.
        raw["actor"] = "operator"
        with self.assertRaisesRegex(Refusal, "public_handover_lead_required"):
            exposure(self.root, raw, callback)
        raw["actor"] = "lead"
        with self.assertRaisesRegex(Refusal, "public_entry_requires_s3_t20"):
            exposure(self.root, raw)

    def mount_release(self) -> tuple[Path, str, Any, dict[str, Any]]:
        """A synthetic release, its receipt, and the mounted manifest rows."""
        folder = self.root / "SYN-release"
        folder.mkdir()
        if _drivers_denied():
            document = _write_driver_free_release(folder, "invented-code")
        else:
            tests = str(Path(__file__).resolve().parents[2] / "product" / "tests")
            if tests not in sys.path:
                sys.path.insert(0, tests)
            module: Any = importlib.import_module("test_release_check")
            document, _rows = module._parquet_release(folder)
        release_id = str(document["release_id"])
        _write_receipt(folder, release_id)
        store = self.store()
        self.bind_rows(store, release_id, document)
        return folder, release_id, store, document

    def bind_rows(self, store: Any, release_id: str, document: dict[str, Any]) -> None:
        """Point the stand-in at one release's manifest rows."""
        store.release_id = release_id
        rows = sorted(manifest_rows(document), key=lambda row: str(row["table_name"]))
        columns = tuple(rows[0])
        store.fetch.reset_mock()
        store.fetch.return_value = QueryResult(
            columns,
            tuple(
                tuple(cast(NormalValue, row[column]) for column in columns)
                for row in rows
            ),
        )

    def call_served_receipt(
        self, folder: Path, release_id: str, store: Any, *, seal: bool = True
    ) -> None:
        """The health callback. A driver-free run uses the digest seam, not a skip."""
        if seal and _drivers_denied():
            with patch("eii_product.store.release_check.check_release", _digest_seam):
                serve.receipt_valid(folder, release_id, store)
            return
        serve.receipt_valid(folder, release_id, store)

    def retarget_release(self, folder: Path, code_version: str) -> str:
        """Change one manifest field and recompute the release id. Files stay."""
        path = folder / "manifest.json"
        document = json.loads(path.read_text(encoding="utf-8"))
        if type(document) is not dict:
            raise AssertionError("invented manifest")
        document["code_version"] = code_version
        document["release_id"] = release_hash(document)
        path.write_bytes(canonical_json(document).encode("utf-8"))
        identity = document["release_id"]
        if type(identity) is not str:
            raise AssertionError("invented release id")
        return identity

    def list_one_artefact(self, folder: Path) -> tuple[str, dict[str, Any]]:
        """Add one listed artefact whose bytes match the manifest digest."""
        payload = b"INVENTED-artefact"
        relative = "tiles/basemap.pmtiles"
        path = folder / relative
        path.parent.mkdir(parents=True)
        path.write_bytes(payload)
        manifest_path = folder / "manifest.json"
        document = json.loads(manifest_path.read_text(encoding="utf-8"))
        if type(document) is not dict or type(document.get("artefacts")) is not list:
            raise AssertionError("invented manifest")
        document["artefacts"].append(
            {"path": relative, "sha256": hashlib.sha256(payload).hexdigest()}
        )
        document["release_id"] = release_hash(document)
        manifest_path.write_bytes(canonical_json(document).encode("utf-8"))
        identity = document["release_id"]
        if type(identity) is not str:
            raise AssertionError("invented release id")
        _write_receipt(folder, identity)
        return identity, document

    def release_verify(
        self,
        folder: Path,
        release_id: str,
        store: Any,
        document: dict[str, Any],
        *,
        seal: bool = True,
    ) -> Callable[[], None]:
        """Call the served receipt check. `document` is the mounted manifest."""
        del document

        def verify() -> None:
            self.call_served_receipt(folder, release_id, store, seal=seal)

        return verify

    def flip_release_byte(self, folder: Path) -> None:
        path = folder / "tables" / "pub_census_national.parquet"
        data = bytearray(path.read_bytes())
        data[-1] ^= 0x01
        path.write_bytes(bytes(data))

    def finish_probe(
        self, source: HealthSource, release: threading.Event | None = None
    ) -> None:
        if release is not None:
            release.set()
        thread = source._probe.thread
        if thread is not None:
            thread.join(timeout=5)

    def http_health(self, source: HealthSource) -> tuple[int, dict[str, Any]]:
        route = build_router(source).routes[0]
        assert isinstance(route, APIRoute)
        response = asyncio.run(route.endpoint())
        body = json.loads(response.body)
        self.assertIsInstance(body, dict)
        return response.status_code, body

    def assert_closed_body(self, body: dict[str, Any]) -> None:
        self.assertEqual(set(body), set(Health.model_fields))
        rendered = json.dumps(body)
        self.assertNotIn(str(self.root), rendered)
        self.assertNotIn("Traceback", rendered)
        self.assertNotIn("ReleaseRefusal", rendered)
        self.assertNotIn("digest_mismatch", rendered)

    def assert_outcome(
        self,
        status: int,
        body: dict[str, Any],
        expected_status: int,
        outcome: tuple[str, str, str],
    ) -> None:
        self.assert_closed_body(body)
        self.assertEqual(status, expected_status)
        self.assertEqual((body["status"], body["postgres"], body["parity"]), outcome)

    def read_blocked(
        self, source: HealthSource, entered: threading.Event
    ) -> tuple[int, dict[str, Any]]:
        real_join = threading.Thread.join

        def join_after_block(
            thread: threading.Thread, timeout: float | None = None
        ) -> None:
            self.assertTrue(entered.wait(30))
            real_join(thread, timeout)

        with (
            patch(
                "eii_product.api.health.HEALTH_PROBE_BUDGET_SECONDS",
                0.0,
                create=True,
            ),
            # At zero budget a completed ping must take zero simulated time.
            patch.object(health, "time", monotonic=lambda: 0.0),
            patch("threading.Thread.join", autospec=True, side_effect=join_after_block),
        ):
            return self.http_health(source)

    def test_health_probe_healthy_release_is_identical(self) -> None:
        folder, release_id, store, document = self.mount_release()
        source = HealthSource(
            store,
            self.release_verify(folder, release_id, store, document),
            lambda: 0,
            lambda: ("ok", "ok", "ok"),
        )
        status, body = self.http_health(source)
        self.assert_outcome(status, body, 200, ("ok", "up", "identical"))

    def test_health_probe_invalid_release_bytes_are_failed(self) -> None:
        folder, release_id, store, document = self.mount_release()
        self.flip_release_byte(folder)
        source = HealthSource(
            store,
            self.release_verify(folder, release_id, store, document),
            lambda: 0,
            lambda: ("ok", "ok", "ok"),
        )
        status, body = self.http_health(source)
        self.assert_outcome(status, body, 503, ("degraded", "up", "failed"))

    def test_health_probe_changed_bytes_after_start_are_failed(self) -> None:
        folder, release_id, store, document = self.mount_release()
        source = HealthSource(
            store,
            self.release_verify(folder, release_id, store, document),
            lambda: 0,
            lambda: ("ok", "ok", "ok"),
        )
        status, body = self.http_health(source)
        self.assert_outcome(status, body, 200, ("ok", "up", "identical"))
        self.finish_probe(source)
        self.flip_release_byte(folder)
        status, body = self.http_health(source)
        self.assert_outcome(status, body, 503, ("degraded", "up", "failed"))

    def test_served_receipt_for_a_with_rows_of_b_is_refused_before_fetch(self) -> None:
        """Receipt A on a folder that checks as B, with B's rows, is not accepted."""
        folder_a, identity_a, store, _document_a = self.mount_release()
        folder_b = self.root / "release-b"
        shutil.copytree(folder_a, folder_b)
        identity_b = self.retarget_release(folder_b, "invented-code-b")
        self.assertNotEqual(identity_a, identity_b)
        shutil.copyfile(folder_a / RECEIPT_NAME, folder_b / RECEIPT_NAME)
        document_b = json.loads(
            (folder_b / "manifest.json").read_text(encoding="utf-8")
        )
        self.bind_rows(store, identity_a, document_b)
        with self.assertRaises(Refusal) as caught:
            self.call_served_receipt(folder_b, identity_a, store)
        self.assertEqual(caught.exception.reason, "startup_identity_mismatch")
        store.fetch.assert_not_called()

    def test_served_receipt_refuses_a_different_mounted_release_before_fetch(
        self,
    ) -> None:
        """Rows of A with the store still bound to another release id are refused."""
        folder, release_id, store, document = self.mount_release()
        store.release_id = "b" * 32
        self.assertNotEqual(store.release_id, release_id)
        self.bind_rows(store, "b" * 32, document)
        with self.assertRaises(Refusal) as caught:
            self.call_served_receipt(folder, release_id, store)
        self.assertEqual(caught.exception.reason, "startup_identity_mismatch")
        store.fetch.assert_not_called()

    def test_served_receipt_refuses_checked_and_mounted_b_at_startup_a(self) -> None:
        """Only the startup binding disagrees with B and B's mounted rows."""
        folder_a, identity_a, store, _document_a = self.mount_release()
        folder_b = self.root / "release-b"
        shutil.copytree(folder_a, folder_b)
        identity_b = self.retarget_release(folder_b, "invented-code-b")
        self.assertNotEqual(identity_a, identity_b)
        document_b = json.loads(
            (folder_b / "manifest.json").read_text(encoding="utf-8")
        )
        self.bind_rows(store, identity_b, document_b)
        with self.assertRaises(Refusal) as caught:
            self.call_served_receipt(folder_b, identity_a, store)
        self.assertEqual(caught.exception.reason, "startup_identity_mismatch")
        store.fetch.assert_not_called()

    def test_health_probe_changed_artefact_after_start_is_failed(self) -> None:
        """One listed artefact byte changed after a healthy probe is refused next."""
        folder, release_id, store, _document = self.mount_release()
        release_id, document = self.list_one_artefact(folder)
        self.bind_rows(store, release_id, document)
        source = HealthSource(
            store,
            self.release_verify(folder, release_id, store, document),
            lambda: 0,
            lambda: ("ok", "ok", "ok"),
        )
        status, body = self.http_health(source)
        self.assert_outcome(status, body, 200, ("ok", "up", "identical"))
        self.finish_probe(source)
        payload = (folder / "tiles" / "basemap.pmtiles").read_bytes()
        (folder / "tiles" / "basemap.pmtiles").write_bytes(
            payload[:-1] + bytes([payload[-1] ^ 0x01])
        )
        store.fetch.reset_mock()
        observed_reason = ""
        try:
            self.call_served_receipt(folder, release_id, store)
        except Refusal as refusal:
            observed_reason = refusal.reason
        self.assertEqual(observed_reason, "startup_artefact_mismatch")
        store.fetch.assert_not_called()
        status, body = self.http_health(source)
        self.assert_outcome(status, body, 503, ("degraded", "up", "failed"))
        self.finish_probe(source)
        store.fetch.assert_not_called()

    def test_served_receipt_refuses_an_unlisted_file_before_fetch(self) -> None:
        """An extra file is the inventory refusal, before any mounted-row read."""
        folder, release_id, store, _document = self.mount_release()
        (folder / "INVENTED-extra.txt").write_bytes(b"INVENTED")
        with self.assertRaises(Refusal) as caught:
            self.call_served_receipt(folder, release_id, store)
        self.assertEqual(caught.exception.reason, "startup_inventory_mismatch")
        store.fetch.assert_not_called()

    def test_health_probe_database_refusal_is_unverified(self) -> None:
        store = self.store()
        store.ping.return_value = Mock(ok=False)
        calls: list[Path] = []

        def counting(target: Path) -> object:
            calls.append(target)
            return check_release(target)

        source = HealthSource(
            store,
            self.release_verify(self.root, store.release_id, store, {}),
            lambda: 0,
            lambda: ("ok", "ok", "ok"),
        )
        with patch(
            "eii_product.store.release_check.check_release", side_effect=counting
        ):
            status, body = self.http_health(source)
        self.assert_outcome(status, body, 503, ("degraded", "down", "unverified"))
        self.assertEqual(calls, [])

    def test_health_probe_timeout_after_ping_is_unverified(self) -> None:
        store = self.store()
        entered = threading.Event()
        release = threading.Event()

        def block_check() -> None:
            entered.set()
            release.wait()

        source = HealthSource(store, block_check, lambda: 0, lambda: ("ok", "ok", "ok"))
        self.addCleanup(self.finish_probe, source, release)
        with self.assertLogs("eii_product.api.health", level="WARNING") as logs:
            status, body = self.read_blocked(source, entered)
        self.assert_outcome(status, body, 503, ("degraded", "up", "unverified"))
        self.assertEqual(len(logs.records), 1)
        self.assertEqual(
            logs.records[0].getMessage(),
            "health_probe_refused comparison verification_timeout 0 0",
        )
        self.assertEqual(
            getattr(logs.records[0], "error_code", None), "verification_timeout"
        )

    def test_health_probe_timeout_during_ping_is_unverified(self) -> None:
        store = self.store()
        entered = threading.Event()
        release = threading.Event()
        verify = Mock()

        def block_ping(timeout: float) -> StoreHealth:
            entered.set()
            release.wait()
            return StoreHealth(ok=True)

        store.ping.side_effect = block_ping
        source = HealthSource(store, verify, lambda: 0, lambda: ("ok", "ok", "ok"))
        self.addCleanup(self.finish_probe, source, release)
        status, body = self.read_blocked(source, entered)
        self.assert_outcome(status, body, 503, ("degraded", "unverified", "unverified"))
        verify.assert_not_called()


def _drivers_denied() -> bool:
    """The driver-free discovery installs this finder and forbids both store drivers."""
    return any(getattr(finder, "s3_t28_tripwire", False) for finder in sys.meta_path)


def _checked_release(folder: Path) -> object:
    """Real file check when the engine is present; the digest seam otherwise."""
    if _drivers_denied():
        return _digest_seam(folder)
    return check_release(folder)


def _digest_seam(folder: Path) -> CheckedRelease:
    """Hash listed table files and the release id. Artefact bytes stay with verify_artefacts."""
    document = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if type(document) is not dict:
        raise ReleaseRefusal("release_missing")
    tables = document.get("tables")
    if type(tables) is not list:
        raise ReleaseRefusal("empty_table_list")
    for entry in tables:
        if type(entry) is not dict:
            raise ReleaseRefusal("digest_mismatch")
        file_name = entry.get("file")
        recorded = entry.get("sha256")
        if type(file_name) is not str or type(recorded) is not str:
            raise ReleaseRefusal("digest_mismatch")
        digest = hashlib.sha256((folder / file_name).read_bytes()).hexdigest()
        if digest != recorded:
            raise ReleaseRefusal("digest_mismatch")
    if release_hash(document) != document.get("release_id"):
        raise ReleaseRefusal("digest_mismatch")
    return CheckedRelease(folder, document, {})


def _write_receipt(folder: Path, release_id: str) -> None:
    (folder / RECEIPT_NAME).write_bytes(
        encoded({"release_id": release_id, "state": "complete"})
    )


def _write_driver_free_release(folder: Path, code_version: str) -> dict[str, Any]:
    """One invented manifest and table file. No store driver is imported."""
    payload = b"INVENTED-table"
    relative = "tables/pub_census_national.parquet"
    target = folder / relative
    target.parent.mkdir(parents=True)
    target.write_bytes(payload)
    document: dict[str, Any] = {
        "artefacts": [],
        "build_id": "build-invented",
        "built_at": "2026-01-02T00:00:00Z",
        "code_version": code_version,
        "engine_versions": {
            "duckdb": "2.0.0",
            "postgis_target": "3.6",
            "python": "3.14",
        },
        "release_contract_version": "release.v1",
        "release_id": "ab" * 32,
        "release_kind": "public_only",
        "rules_version_id": "invented-rules",
        "sources": [],
        "tables": [
            {
                "file": relative,
                "grain": "invented",
                "name": "pub_census_national",
                "provenance_class": "public",
                "row_count": 1,
                "schema_sha256": "cd" * 32,
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
        ],
    }
    document["release_id"] = release_hash(document)
    (folder / "manifest.json").write_bytes(canonical_json(document).encode("utf-8"))
    return document
