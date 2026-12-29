"""Bounded whole-table startup reads and service readiness on invented releases."""

from __future__ import annotations

import asyncio
import inspect
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
import unittest
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import Mock, patch

import test_s3_t28_promotion as promotion
from fastapi.routing import APIRoute
from s3_t20_support import LiveState, dead_port
from s3_t28_support import IDENTITY, ROOT, WorkspaceCase, fixture_reads, snapshots
from test_s3_t28_boundaries import FakeClock

from eii_product.api import health
from eii_product.store import loader, startup
from eii_product.store.postgres import release_schema
from eii_product.store.protocol import ReleaseStore
from eii_product.store.release_check import CheckedRelease
from operations import activation, deploy, process
from operations.common import Refusal
from operations.config import Environment
from operations.runtime import app_connection

HEALTHY = {"status": "ok", "release_id": IDENTITY, "release_hash": IDENTITY}


class QueryCancelled(Exception):
    """The invented driver cancelled one table read."""


class Connection:
    stand_in = True

    def __init__(self, checked: CheckedRelease, snapshot: startup.Snapshot) -> None:
        connect = Mock(return_value=self)
        url = "postgres://eii_app" + "@127.0.0.1/INVENTED_live"
        with patch.dict(sys.modules, {"psycopg": SimpleNamespace(connect=connect)}):
            app_connection({"EII_DATABASE_URL": url})
        self.options: str = connect.call_args.kwargs["options"]
        match = re.fullmatch(
            r"-c statement_timeout=([0-9]+) -c lock_timeout=[0-9]+", self.options
        )
        if match is None:
            raise AssertionError(f"Unexpected connection options {self.options!r}")
        self.session_seconds = self.seconds = int(match[1]) / 1000
        self.before: float | None = None
        self.statements: list[tuple[str, float]] = []
        self.reads: list[str] = []
        self.durations = dict.fromkeys(snapshot.rows, 0.0)
        self.rows = {
            name: [dict(row) for row in rows] for name, rows in snapshot.rows.items()
        }
        self.queries = {}
        for name in self.rows:
            columns = loader._columns(checked, name)
            sql = loader._select_sql(release_schema(IDENTITY), name, columns, "public")
            self.queries[sql] = name, columns

    def execute(self, sql: str, params: object = None) -> list[tuple[object, ...]]:
        self.statements.append((sql, self.seconds))
        if sql == "BEGIN READ ONLY":
            self.before = self.session_seconds
        elif sql in {"COMMIT", "ROLLBACK"}:
            if sql == "ROLLBACK" and self.before is not None:
                self.session_seconds = self.before
            self.seconds = self.session_seconds
            self.before = None
        elif "statement_timeout" in sql:
            setting = re.fullmatch(
                r"SET( LOCAL)? statement_timeout = '(0|[0-9]+s)'", sql
            )
            if setting is None:
                raise AssertionError(f"Unsupported timeout setting {sql!r}")
            seconds = int(setting[2].removesuffix("s"))
            if not setting[1]:
                self.session_seconds = seconds
            if not setting[1] or self.before is not None:
                self.seconds = seconds
        elif sql == startup.ROLE_SQL:
            return [("eii_app", False, False)]
        elif sql == loader._SCHEMA_EXISTS_SQL:
            return []
        elif sql == startup.INVENTORY_SQL:
            return [(name,) for name in sorted(self.rows)]
        elif sql == loader._POSTGIS_SCHEMA_SQL:
            return [("public",)]
        elif sql in self.queries:
            name, columns = self.queries[sql]
            self.reads.append(name)
            if self.seconds and self.durations[name] > self.seconds:
                raise QueryCancelled(name)
            return [tuple(row[c.name] for c in columns) for row in self.rows[name]]
        else:
            raise AssertionError(f"Unexpected statement {sql!r}")
        return []


class ReadLimits(WorkspaceCase):
    def setUp(self) -> None:
        super().setUp()
        self.checked, self.receipt, self.left, right = snapshots(self.root)
        self.enterContext(fixture_reads(self.checked, self.receipt, self.left))
        self.db = Connection(self.checked, right)

    def test_a_slow_table(self) -> None:
        self.db.durations["source_registry"] = 34
        try:
            right = startup.postgres_snapshot(self.checked, self.db)
        except QueryCancelled as error:
            self.fail(f"Cancelled a valid 34-second read of {error}")
        startup.verify_snapshots(self.checked, self.receipt, self.left, right)
        for sql, seconds in self.db.statements:
            if sql.startswith("SELECT"):
                self.assertEqual(seconds, 300)

    def test_b_over_limit_aborts_before_next_table(self) -> None:
        self.db.durations["source_registry"] = 301
        with self.assertRaisesRegex(QueryCancelled, "^source_registry$"):
            startup.postgres_snapshot(self.checked, self.db)
        self.assertEqual(self.db.reads, ["source_registry"])
        self.assertEqual(self.db.statements[-1][0], "ROLLBACK")

    def test_c_changed_row(self) -> None:
        self.db.rows["source_registry"][0]["title"] = "INVENTED-changed"
        for seconds in (0, 34):
            with self.subTest(seconds=seconds):
                self.db.durations["source_registry"] = seconds
                try:
                    right = startup.postgres_snapshot(self.checked, self.db)
                except QueryCancelled as error:
                    self.fail(f"Cancelled {error} before comparing its rows")
                with self.assertRaisesRegex(
                    startup.StartupRefusal, "^startup_parity_failed$"
                ):
                    startup.verify_snapshots(
                        self.checked, self.receipt, self.left, right
                    )

    def test_d_visitor_limit_after_success_and_cancellation(self) -> None:
        self.assertEqual(
            self.db.options, "-c statement_timeout=4000 -c lock_timeout=4000"
        )
        for duration in (0, 301):
            with self.subTest(duration=duration):
                self.db.statements.clear()
                self.db.durations["source_registry"] = duration
                if duration:
                    with self.assertRaisesRegex(QueryCancelled, "^source_registry$"):
                        startup.postgres_snapshot(self.checked, self.db)
                else:
                    startup.postgres_snapshot(self.checked, self.db)
                self.assertEqual(self.db.seconds, 4)
                statements = [sql for sql, _ in self.db.statements]
                self.assertEqual(statements[0], "BEGIN READ ONLY")
                settings = [
                    i for i, sql in enumerate(statements) if "statement_timeout" in sql
                ]
                self.assertEqual(settings, [1])
                self.assertTrue(statements[1].startswith("SET LOCAL "), statements[1])
                self.assertEqual(statements[-1], "ROLLBACK")


class ServiceLimitCase(unittest.TestCase):
    fixture: promotion.Promotion
    stop: Mock
    child: subprocess.Popen[bytes]

    def operation(
        self, *, live: bool = False, fixture: promotion.Promotion | None = None
    ) -> dict[str, str]:
        if fixture is None:
            fixture = promotion.Promotion()
            fixture.setUp()
            self.addCleanup(fixture.doCleanups)
        self.fixture = fixture
        raw = fixture.raw
        if not live:
            port = dead_port()
            raw.update(
                operation="start_staging",
                environment="staging",
                entry_port=port,
                backend_port=port,
            )
        env = Environment(
            raw["environment"],
            fixture.root / "releases" / IDENTITY,
            fixture.state,
            raw["entry_port"],
            ("127.0.0.1", 5432, "INVENTED_" + raw["environment"]),
        )
        manifest = dict(features=fixture.reports["features"]["enabled"])
        self.enterContext(
            patch.multiple(
                deploy,
                read_environment=Mock(return_value=env),
                verify_peers=Mock(),
                request_for=Mock(return_value=raw),
                installed=Mock(return_value=(fixture.root, manifest)),
                check_stores=Mock(),
                staging_probe=Mock(),
            )
        )
        return dict(EII_ENVIRONMENT=env.name, EII_STATE_DIR=str(env.state))

    def fake_processes(self) -> FakeClock:
        clock = FakeClock()
        self.stop = Mock()
        self.enterContext(
            patch.multiple(
                process,
                time=clock,
                launch=lambda *args, **kwargs: kwargs,
                require_owned=lambda *_: None,
                terminate=self.stop,
            )
        )
        return clock

    def entry_health(self, clock: FakeClock, needed: float) -> Any:
        """The service answers at once; through the entry it takes `needed` seconds.

        With less time the probe uses up what it got and gives no answer.
        """

        def probe(port: int, timeout: float) -> dict[str, str] | None:
            if port != self.fixture.raw["entry_port"]:
                return HEALTHY
            clock.now += min(timeout, needed)
            return HEALTHY if timeout >= needed else None

        return probe

    def real_child(self, source: str) -> None:
        script = self.fixture.root / "scripts/operations/serve.py"
        script.parent.mkdir(parents=True)
        script.write_text(source)
        popen = subprocess.Popen

        def start(*args: Any, **kwargs: Any) -> subprocess.Popen[bytes]:
            child: subprocess.Popen[bytes] = popen(*args, **kwargs)
            self.child = child
            self.addCleanup(child.wait, timeout=5)
            self.addCleanup(child.terminate)
            return child

        self.enterContext(patch.object(subprocess, "Popen", start))


class ServiceLimits(ServiceLimitCase):
    def test_e_slow_service(self) -> None:
        settings = self.operation()
        clock = self.fake_processes()

        def probe(port: int, timeout: float) -> dict[str, str] | None:
            if clock.now < 120:
                return None
            self.assertEqual(timeout, 5.0)
            return dict(status="ok", release_id=IDENTITY, release_hash=IDENTITY)

        with patch.object(deploy, "health_probe", probe):
            try:
                route = deploy.up(settings)
            except Refusal as error:
                if error.reason != "startup_not_ready":
                    raise
                self.fail(f"Service refused after {clock.now:g} seconds")
        self.assertEqual(route["release_id"], IDENTITY)
        self.assertGreaterEqual(clock.now, 120)
        self.stop.assert_not_called()

    def test_f_unanswered_child_stops_before_switch(self) -> None:
        settings = self.operation()
        before = self.fixture.execute()
        self.real_child("import signal\nsignal.pause()\n")
        with (
            patch.object(process, "SERVICE_READY_SECONDS", 1.0),
            patch.object(deploy, "health_probe", return_value=None),
            self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
        ):
            deploy.up(settings)
        self.assertIsNotNone(
            self.child.poll(), f"Still running child PID {self.child.pid}"
        )
        self.assertEqual(activation.active_route(self.fixture.state), before)

    def test_f_full_service_deadline(self) -> None:
        self.assertEqual(process.SERVICE_READY_SECONDS, 3600.0)
        settings = self.operation()
        clock = self.fake_processes()
        with (
            patch.object(deploy, "health_probe", lambda *_: None),
            self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
        ):
            deploy.up(settings)
        self.assertGreaterEqual(clock.now, 3600)
        self.assertLessEqual(clock.now, 3600 + 0.02)
        self.stop.assert_called_once()

    def test_g_uncollected_exit_during_wait(self) -> None:
        settings = self.operation()
        # Separate, touched mappings prolong kernel teardown after cmdline
        # disappears. Exit without Python first releasing those mappings.
        self.real_child(
            "import mmap, os, time, pathlib\n"
            "pages = [mmap.mmap(-1, 4096) for _ in range(16384)]\n"
            "for page in pages: page[0] = 1\n"
            "while not pathlib.Path('finish').exists(): time.sleep(0.01)\n"
            "os._exit(0)\n"
        )

        def finish(port: int, timeout: float) -> None:
            (self.fixture.root / "finish").touch()

        # Leave the child unreaped and observe the wait's own refusal, even
        # when a subsequent attempt to stop a dead child would also refuse.
        with (
            patch.object(process, "SERVICE_READY_SECONDS", 20.0),
            patch.object(deploy, "health_probe", finish),
            patch.object(process, "terminate"),
            patch.object(process, "wait_ready", wraps=process.wait_ready) as wait,
        ):
            start = time.monotonic()
            with self.assertRaisesRegex(Refusal, "^process_identity_mismatch$"):
                deploy.up(settings)
            self.assertLess(time.monotonic() - start, 5)
        self.assertEqual(wait.call_args.kwargs.get("startup_seconds"), 20.0)
        deadline = time.monotonic() + 5.0
        status = os.waitid(
            os.P_PID, self.child.pid, os.WEXITED | os.WNOWAIT | os.WNOHANG
        )
        while status is None and (remaining := deadline - time.monotonic()) > 0:
            time.sleep(min(0.01, remaining))
            status = os.waitid(
                os.P_PID, self.child.pid, os.WEXITED | os.WNOWAIT | os.WNOHANG
            )
        self.assertIsNotNone(status, "Child had not ended within 5 seconds")
        try:
            again = os.waitid(
                os.P_PID, self.child.pid, os.WEXITED | os.WNOWAIT | os.WNOHANG
            )
        except ChildProcessError:
            self.fail("Child was collected before the second status query")
        self.assertEqual(again, status)

    def test_h_only_service_gets_long_wait(self) -> None:
        self.assertEqual(process.SERVICE_PROBE_SECONDS, 5.0)
        settings = self.operation(live=True)
        self.fake_processes()
        answer = dict(status="ok", release_id=IDENTITY, release_hash=IDENTITY)
        # Distinguish the service probe setting from the equal READY_SECONDS.
        with (
            patch.object(process, "SERVICE_PROBE_SECONDS", 4.5),
            patch.object(deploy, "health_probe", return_value=answer) as probe,
            patch.object(process, "wait_ready", wraps=process.wait_ready) as wait,
        ):
            deploy.up(settings)
        service, entry = wait.call_args_list
        self.assertEqual(service.args[0]["port"], self.fixture.raw["backend_port"])
        self.assertEqual(
            service.kwargs, dict(startup_seconds=3600.0, probe_seconds=4.5)
        )
        self.assertEqual(entry.args[0]["port"], self.fixture.raw["entry_port"])
        self.assertEqual(entry.kwargs, dict(startup_seconds=60.0, probe_seconds=30.0))
        self.assertEqual([call.args[1] for call in probe.call_args_list], [4.5, 30.0])

    def test_h_publication_and_shutdown_keep_short_limit(self) -> None:
        self.assertEqual(process.READY_SECONDS, 5.0)
        parameters = inspect.signature(process.published_identity).parameters
        self.assertEqual(parameters["seconds"].default, process.READY_SECONDS)
        with (
            patch("operations.process.os.pidfd_open", return_value=17),
            patch("operations.process.os.close"),
            patch.object(process, "require_owned"),
            patch("operations.process.signal.pidfd_send_signal"),
            patch("operations.process.select.poll") as poll,
        ):
            poll.return_value.poll.return_value = []
            with self.assertRaisesRegex(Refusal, "^process_shutdown_failed$"):
                process.terminate({"pid": 17}, "live")
            poll.return_value.poll.assert_called_once_with(5000)

    def test_i_slow_health_answer_through_the_entry(self) -> None:
        settings = self.operation(live=True)
        clock = self.fake_processes()
        with patch.object(deploy, "health_probe", self.entry_health(clock, 11.0)):
            try:
                route = deploy.up(settings)
            except Refusal as error:
                if error.reason != "startup_not_ready":
                    raise
                self.fail(f"Entry refused as {error.reason} after {clock.now:g} s")
        self.assertEqual(route["release_id"], IDENTITY)
        self.assertEqual(clock.now, 11.0)
        self.stop.assert_not_called()

    def test_i_entry_that_never_answers(self) -> None:
        settings = self.operation(live=True)
        clock = self.fake_processes()
        with (
            patch.object(deploy, "health_probe", self.entry_health(clock, math.inf)),
            self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
        ):
            deploy.up(settings)
        self.assertGreaterEqual(clock.now, 60)
        self.assertLessEqual(clock.now, 60 + 0.02)
        self.stop.assert_called_once()
        self.assertEqual(
            self.stop.call_args.args[0]["port"], self.fixture.raw["entry_port"]
        )

    def test_i_closed_answer_keeps_its_short_limits(self) -> None:
        # A loopback route of a really bound state: the entry's own closed answer.
        live = LiveState(self)
        live.expose()
        live.request("restart")
        settings = self.operation(live=True, fixture=live.fixture)
        clock = self.fake_processes()
        given: list[float] = []

        def silent(port: int, timeout: float) -> None:
            given.append(timeout)
            clock.now += timeout

        with (
            patch.object(deploy, "health_probe", return_value=HEALTHY),
            patch.object(deploy, "entry_probe", silent),
            self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
        ):
            deploy.up(settings)
        self.assertEqual((given[0], max(given)), (1.0, 1.0))
        self.assertGreaterEqual(clock.now, 5)
        self.assertLessEqual(clock.now, 5 + 0.02)
        self.stop.assert_called_once()

    def test_i_document_13_names_the_entry_limits(self) -> None:
        document = ROOT / "docs/13_DEPLOYMENT_AND_OPERATIONS.md"
        paragraphs = [
            line
            for line in document.read_text().splitlines()
            if line.startswith("**Entry readiness.**")
        ]
        self.assertEqual(len(paragraphs), 1)
        named = [float(n) for n in re.findall(r"([0-9]+) seconds?", paragraphs[0])]
        self.assertEqual(named, [30.0, 60.0, 1.0, 5.0])
        short = inspect.signature(process.wait_ready).parameters
        self.assertEqual(
            named,
            [
                process.ENTRY_PROBE_SECONDS,
                process.ENTRY_READY_SECONDS,
                short["probe_seconds"].default,
                short["startup_seconds"].default,
            ],
        )


OTHER_RELEASE = "cd" * 32


def health_document(**changes: Any) -> dict[str, Any]:
    body = dict(
        status="ok",
        store="postgres",
        postgres="up",
        release_id=IDENTITY,
        release_hash=IDENTITY,
        parity="identical",
        ledger="local",
        local_ledger_rows=0,
        model="template",
        traffic="simulated",
        tiles="ok",
        fonts="ok",
        replays="ok",
    )
    body.update(changes)
    return body


def not_yet_document(**changes: Any) -> dict[str, Any]:
    values = dict(status="degraded", parity="unverified", postgres="up")
    values.update(changes)
    return health_document(**values)


def encoded_health(document: dict[str, Any] | bytes) -> bytes:
    if isinstance(document, bytes):
        return document
    return json.dumps(document).encode()


class PatientStart(ServiceLimitCase):
    def invented_get(
        self,
        clock: FakeClock,
        answers: list[tuple[int, dict[str, Any] | bytes] | None],
    ) -> Any:
        asked: list[float] = []

        def get(port: int, path: str, timeout: float = 4.0) -> tuple[int, bytes]:
            del port, path, timeout
            asked.append(clock.now)
            item = answers[min(len(asked) - 1, len(answers) - 1)]
            if item is None:
                raise TimeoutError()
            status, body = item
            return status, encoded_health(body)

        return get, asked

    def test_t1_unverified_then_good_waits_with_one_second_pauses(self) -> None:
        settings = self.operation()
        clock = self.fake_processes()
        answers: list[tuple[int, dict[str, Any] | bytes] | None] = [
            (503, not_yet_document()),
            (503, not_yet_document()),
            (200, health_document()),
        ]
        get, asked = self.invented_get(clock, answers)
        with patch.object(deploy, "get", get):
            try:
                route = deploy.up(settings)
            except Refusal as error:
                self.fail(f"start refused as {error.reason} after {clock.now:g} s")
        self.assertEqual(route["release_id"], IDENTITY)
        self.assertEqual(asked, [0.0, 1.0, 2.0])
        self.assertEqual(clock.now, 2.0)
        self.stop.assert_not_called()

    def test_t2_unverified_then_failed_refuses_without_another_question(self) -> None:
        settings = self.operation()
        clock = self.fake_processes()
        answers: list[tuple[int, dict[str, Any] | bytes] | None] = [
            (503, not_yet_document()),
            (503, not_yet_document(parity="failed")),
            (200, health_document()),
        ]
        get, asked = self.invented_get(clock, answers)
        with (
            patch.object(deploy, "get", get),
            self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
        ):
            deploy.up(settings)
        self.assertGreaterEqual(len(asked), 1)
        self.assertLessEqual(len(asked), 2)
        self.assertLess(clock.now, 900.0)
        self.stop.assert_called_once()

    def test_t3_unverified_for_ever_refuses_at_900_and_at_the_call_deadline(
        self,
    ) -> None:
        settings = self.operation()
        clock = self.fake_processes()
        answers: list[tuple[int, dict[str, Any] | bytes] | None] = [
            (503, not_yet_document())
        ]
        get, asked = self.invented_get(clock, answers)
        with (
            patch.object(deploy, "get", get),
            self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
        ):
            deploy.up(settings)
        self.assertGreaterEqual(clock.now, 900.0)
        self.assertLessEqual(clock.now, 901.0)
        self.assertGreaterEqual(asked[0], 0.0)
        self.stop.assert_called_once()

        settings = self.operation()
        clock = self.fake_processes()
        asked_late: list[float] = []

        def late(port: int, path: str, timeout: float = 4.0) -> tuple[int, bytes]:
            del port, path, timeout
            asked_late.append(clock.now)
            if clock.now < 3500.0:
                raise TimeoutError()
            return 503, encoded_health(not_yet_document())

        with (
            patch.object(deploy, "get", late),
            self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
        ):
            deploy.up(settings)
        self.assertGreaterEqual(clock.now, 3600.0)
        self.assertLessEqual(clock.now, 3600.0 + 1.0)
        self.assertGreaterEqual(asked_late[-1], 3500.0)
        self.stop.assert_called_once()

    def test_t4_timeouts_do_not_restart_the_900_seconds(self) -> None:
        settings = self.operation()
        clock = self.fake_processes()
        asked: list[float] = []
        seen_unverified = 0

        def get(port: int, path: str, timeout: float = 4.0) -> tuple[int, bytes]:
            nonlocal seen_unverified
            del port, path, timeout
            asked.append(clock.now)
            if seen_unverified == 0:
                seen_unverified = 1
                return 503, encoded_health(not_yet_document())
            if clock.now < 10.0:
                raise TimeoutError()
            return 503, encoded_health(not_yet_document())

        with (
            patch.object(deploy, "get", get),
            self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
        ):
            deploy.up(settings)
        self.assertGreaterEqual(clock.now, 900.0)
        self.assertLessEqual(clock.now, 901.0)
        self.assertGreater(asked[-1], 10.0)
        self.stop.assert_called_once()

    def test_t5_each_other_answer_is_refused_with_one_question(self) -> None:
        cases: list[tuple[str, int, dict[str, Any] | bytes]] = [
            ("failed", 503, not_yet_document(parity="failed")),
            (
                "identical_down",
                503,
                health_document(status="degraded", postgres="down", parity="identical"),
            ),
            (
                "other_release",
                200,
                health_document(release_id=OTHER_RELEASE, release_hash=OTHER_RELEASE),
            ),
            ("missing_tiles", 503, not_yet_document(tiles="missing")),
            ("invalid_fonts", 503, not_yet_document(fonts="invalid")),
            ("model_live", 503, not_yet_document(model="live")),
            ("traffic_live", 503, not_yet_document(traffic="live")),
            ("malformed", 503, b"{"),
            (
                "missing_field",
                503,
                {k: v for k, v in not_yet_document().items() if k != "tiles"},
            ),
            ("unknown_field", 503, dict(not_yet_document(), extra="no")),
            ("http_200_degraded", 200, not_yet_document()),
            ("http_503_good", 503, health_document()),
            ("database_unverified_200", 200, health_document(postgres="unverified")),
            (
                "database_unverified_files_failed",
                503,
                not_yet_document(postgres="unverified", parity="failed"),
            ),
        ]
        for name, status, body in cases:
            with self.subTest(name=name):
                settings = self.operation()
                clock = self.fake_processes()
                get, asked = self.invented_get(clock, [(status, body)])
                with (
                    patch.object(deploy, "get", get),
                    self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
                ):
                    deploy.up(settings)
                self.assertEqual(asked, [0.0])
                self.assertEqual(clock.now, 0.0)
                self.stop.assert_called_once()

    def test_t6_unverified_other_identity_is_refused_with_one_question(self) -> None:
        for changes in (
            dict(release_id=OTHER_RELEASE),
            dict(release_hash=OTHER_RELEASE),
        ):
            with self.subTest(changes=changes):
                settings = self.operation()
                clock = self.fake_processes()
                get, asked = self.invented_get(
                    clock, [(503, not_yet_document(**changes))]
                )
                with (
                    patch.object(deploy, "get", get),
                    self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
                ):
                    deploy.up(settings)
                self.assertEqual(asked, [0.0])
                self.assertEqual(clock.now, 0.0)
                self.stop.assert_called_once()

    def test_t7_dead_child_during_unverified_refuses_at_the_next_question(self) -> None:
        settings = self.operation()
        clock = self.fake_processes()
        owned = Mock(side_effect=[None, Refusal("process_identity_mismatch")])
        get, asked = self.invented_get(clock, [(503, not_yet_document())])
        with (
            patch.object(process, "require_owned", owned),
            patch.object(deploy, "get", get),
            self.assertRaisesRegex(Refusal, "^process_identity_mismatch$"),
        ):
            deploy.up(settings)
        self.assertEqual(asked, [0.0])
        self.assertEqual(clock.now, 1.0)
        self.assertEqual(owned.call_count, 2)

    def test_t8_good_at_first_asks_once(self) -> None:
        settings = self.operation()
        clock = self.fake_processes()
        get, asked = self.invented_get(clock, [(200, health_document())])
        with patch.object(deploy, "get", get):
            route = deploy.up(settings)
        self.assertEqual(route["release_id"], IDENTITY)
        self.assertEqual(asked, [0.0])
        self.assertEqual(clock.now, 0.0)
        self.stop.assert_not_called()

    def test_t9_entry_waits_inside_60_seconds_and_stops_when_never_ready(self) -> None:
        settings = self.operation(live=True)
        clock = self.fake_processes()
        entry_asked: list[float] = []
        entry_answers: list[tuple[int, dict[str, Any]]] = [
            (503, not_yet_document()),
            (200, health_document()),
        ]

        def ready_then_entry(
            port: int, path: str, timeout: float = 4.0
        ) -> tuple[int, bytes]:
            del path, timeout
            if port != self.fixture.raw["entry_port"]:
                return 200, encoded_health(health_document())
            entry_asked.append(clock.now)
            status, body = entry_answers[
                min(len(entry_asked) - 1, len(entry_answers) - 1)
            ]
            return status, encoded_health(body)

        with patch.object(deploy, "get", ready_then_entry):
            try:
                route = deploy.up(settings)
            except Refusal as error:
                self.fail(f"entry refused as {error.reason} after {clock.now:g} s")
        self.assertEqual(route["release_id"], IDENTITY)
        self.assertEqual(entry_asked, [0.0, 1.0])
        self.stop.assert_not_called()

        settings = self.operation(live=True)
        clock = self.fake_processes()
        entry_asked = []

        def never(port: int, path: str, timeout: float = 4.0) -> tuple[int, bytes]:
            del path, timeout
            if port != self.fixture.raw["entry_port"]:
                return 200, encoded_health(health_document())
            entry_asked.append(clock.now)
            return 503, encoded_health(not_yet_document())

        with (
            patch.object(deploy, "get", never),
            self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
        ):
            deploy.up(settings)
        self.assertGreaterEqual(clock.now, 60.0)
        self.assertLessEqual(clock.now, 61.0)
        self.stop.assert_called_once()
        self.assertEqual(
            self.stop.call_args.args[0]["port"], self.fixture.raw["entry_port"]
        )

    def test_t10_staging_probe_refuses_unverified_and_closed_wait_stays_short(
        self,
    ) -> None:
        raw = promotion.request()
        route = dict(raw, backend_port=18088)
        report = dict(raw, port=18088)
        asked: list[str] = []

        def get(port: int, path: str, timeout: float = 4.0) -> tuple[int, bytes]:
            del port, timeout
            asked.append(path)
            if path == "/health":
                return 503, encoded_health(not_yet_document())
            return 200, json.dumps(dict(release_id=IDENTITY)).encode()

        fixture = promotion.Promotion()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        env = Environment(
            "live",
            fixture.root / "live/releases" / IDENTITY,
            fixture.state,
            8088,
            ("127.0.0.1", 5432, "INVENTED_live"),
        )
        with (
            patch.object(deploy, "active_route", return_value=route),
            patch.object(deploy, "installed"),
            patch.object(
                deploy,
                "read_json",
                return_value=dict(database=["127.0.0.1", 5432, "INVENTED_staging"]),
            ),
            patch.object(process, "require_owned"),
            patch.object(deploy, "get", get),
            self.assertRaisesRegex(Refusal, "^promotion_evidence_staging$"),
        ):
            deploy.staging_probe(env, report)
        self.assertEqual(asked, ["/health"])

        clock = FakeClock()
        record = dict(port=18088, release_id=IDENTITY)
        given: list[float] = []

        def silent(port: int, timeout: float) -> None:
            del port
            given.append(timeout)
            clock.now += timeout

        monotonic, sleep = clock.patched()
        with (
            patch.object(process, "require_owned"),
            monotonic,
            sleep,
            self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
        ):
            process.wait_closed(record, "live", silent, "remote_exposure_required")
        self.assertEqual((given[0], max(given)), (1.0, 1.0))
        self.assertGreaterEqual(clock.now, 5.0)
        self.assertLessEqual(clock.now, 5.0 + 0.02)

    def test_t11_a_database_that_is_down_refuses_at_once(self) -> None:
        for store in ("postgres", "embedded"):
            with self.subTest(store=store):
                settings = self.operation()
                clock = self.fake_processes()
                down = not_yet_document(store=store, postgres="down")
                get, asked = self.invented_get(
                    clock, [(503, down), (200, health_document())]
                )
                with (
                    patch.object(deploy, "get", get),
                    self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
                ):
                    deploy.up(settings)
                self.assertEqual(asked, [0.0])
                self.assertEqual(clock.now, 0.0)
                self.stop.assert_called_once()

    def _t12_good_at(self, when: float) -> None:
        settings = self.operation()
        clock = self.fake_processes()
        asked: list[float] = []

        def get(port: int, path: str, timeout: float = 4.0) -> tuple[int, bytes]:
            del port, path, timeout
            asked.append(clock.now)
            if len(asked) == 1:
                return 503, encoded_health(not_yet_document())
            clock.now = when
            return 200, encoded_health(health_document())

        with (
            patch.object(deploy, "get", get),
            self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
        ):
            deploy.up(settings)
        self.assertGreaterEqual(asked[-1], 0.0)
        self.assertEqual(clock.now, when)
        self.stop.assert_called_once()

    def test_t12_good_at_or_after_the_bound_is_refused(self) -> None:
        for when in (900.0, 901.0):
            with self.subTest(when=when):
                self._t12_good_at(when)

    def test_t13_silence_after_not_yet_refuses_at_900(self) -> None:
        settings = self.operation()
        clock = self.fake_processes()
        asked: list[float] = []

        def get(port: int, path: str, timeout: float = 4.0) -> tuple[int, bytes]:
            del port, path, timeout
            asked.append(clock.now)
            if len(asked) == 1:
                return 503, encoded_health(not_yet_document())
            raise TimeoutError()

        with (
            patch.object(deploy, "get", get),
            self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
        ):
            deploy.up(settings)
        self.assertGreaterEqual(clock.now, 900.0)
        self.assertLessEqual(clock.now, 901.0)
        self.assertGreater(len(asked), 1)
        self.stop.assert_called_once()

    def test_t14_good_just_before_the_bound_is_accepted(self) -> None:
        settings = self.operation()
        clock = self.fake_processes()
        asked: list[float] = []

        def get(port: int, path: str, timeout: float = 4.0) -> tuple[int, bytes]:
            del port, path, timeout
            asked.append(clock.now)
            if len(asked) == 1:
                return 503, encoded_health(not_yet_document())
            clock.now = 899.0
            return 200, encoded_health(health_document())

        with patch.object(deploy, "get", get):
            try:
                route = deploy.up(settings)
            except Refusal as error:
                self.fail(f"start refused as {error.reason} after {clock.now:g} s")
        self.assertEqual(route["release_id"], IDENTITY)
        self.assertEqual(clock.now, 899.0)
        self.stop.assert_not_called()

    def test_t15_entry_not_yet_then_silence_or_late_good_is_refused(self) -> None:
        settings = self.operation(live=True)
        clock = self.fake_processes()
        entry_asked: list[float] = []

        def silence(port: int, path: str, timeout: float = 4.0) -> tuple[int, bytes]:
            del path, timeout
            if port != self.fixture.raw["entry_port"]:
                return 200, encoded_health(health_document())
            entry_asked.append(clock.now)
            if len(entry_asked) == 1:
                return 503, encoded_health(not_yet_document())
            raise TimeoutError()

        with (
            patch.object(deploy, "get", silence),
            self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
        ):
            deploy.up(settings)
        self.assertGreaterEqual(clock.now, 60.0)
        self.assertLessEqual(clock.now, 61.0)
        self.stop.assert_called_once()
        self.assertEqual(
            self.stop.call_args.args[0]["port"], self.fixture.raw["entry_port"]
        )

        settings = self.operation(live=True)
        clock = self.fake_processes()
        entry_asked = []

        def late_good(port: int, path: str, timeout: float = 4.0) -> tuple[int, bytes]:
            del path, timeout
            if port != self.fixture.raw["entry_port"]:
                return 200, encoded_health(health_document())
            entry_asked.append(clock.now)
            if len(entry_asked) == 1:
                return 503, encoded_health(not_yet_document())
            clock.now = 60.0
            return 200, encoded_health(health_document())

        with (
            patch.object(deploy, "get", late_good),
            self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
        ):
            deploy.up(settings)
        self.assertEqual(clock.now, 60.0)
        self.stop.assert_called_once()
        self.assertEqual(
            self.stop.call_args.args[0]["port"], self.fixture.raw["entry_port"]
        )

    def test_t16_without_not_yet_the_call_deadline_holds(self) -> None:
        settings = self.operation()
        clock = self.fake_processes()
        get, asked = self.invented_get(clock, [None])
        with (
            patch.object(deploy, "get", get),
            self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
        ):
            deploy.up(settings)
        self.assertGreaterEqual(clock.now, 3600.0)
        self.assertLessEqual(clock.now, 3600.0 + 0.02)
        self.assertGreater(len(asked), 1)
        self.stop.assert_called_once()

    def service_answers(self) -> dict[str, tuple[int, bytes]]:
        """The program's own answers, in its own bytes, from its own health route."""
        proved = threading.Event()
        store = SimpleNamespace(
            engine="postgres",
            release_id=IDENTITY,
            ping=lambda _: SimpleNamespace(ok=True),
        )
        source = health.HealthSource(
            cast(ReleaseStore, store),
            lambda: self.assertTrue(proved.wait(10)),
            lambda: 0,
            lambda: ("ok", "ok", "ok"),
        )
        self.addCleanup(proved.set)
        route = cast(APIRoute, health.build_router(source).routes[0]).endpoint

        def answer() -> tuple[int, bytes]:
            response = asyncio.run(route())
            return response.status_code, bytes(response.body)

        with (
            patch.object(health, "HEALTH_PROBE_BUDGET_SECONDS", 0.05),
            patch.object(health, "POSTGRES_PING_MAX_AGE_SECONDS", 0.01),
        ):
            pending = answer()
        worker = source._probe.thread
        assert worker is not None
        proved.set()
        worker.join(10)
        stale = source._health(
            (True, time.monotonic() - health.POSTGRES_PING_MAX_AGE_SECONDS),
            "identical",
        )
        with patch.object(health.HealthSource, "_health", lambda *_: stale):
            just_proved = answer()
        return dict(pending=pending, just_proved=just_proved, ready=answer())

    def test_t17_the_programs_own_unverified_database_is_waited_for(self) -> None:
        answers = self.service_answers()
        seen = [
            (status, json.loads(body)["postgres"], json.loads(body)["parity"])
            for status, body in answers.values()
        ]
        self.assertEqual(
            seen,
            [
                (503, "unverified", "unverified"),
                (503, "unverified", "identical"),
                (200, "up", "identical"),
            ],
        )
        settings = self.operation()
        clock = self.fake_processes()
        get, asked = self.invented_get(clock, list(answers.values()))
        with patch.object(deploy, "get", get):
            try:
                route = deploy.up(settings)
            except Refusal as error:
                self.fail(f"start refused as {error.reason} after {clock.now:g} s")
        self.assertEqual(route["release_id"], IDENTITY)
        self.assertEqual(asked, [0.0, 1.0, 2.0])
        self.stop.assert_not_called()

    def test_t18_an_unverified_database_for_ever_refuses_at_900(self) -> None:
        answers = self.service_answers()
        for name in ("pending", "just_proved"):
            with self.subTest(name=name):
                settings = self.operation()
                clock = self.fake_processes()
                get, asked = self.invented_get(clock, [answers[name]])

                def bounded(
                    port: int,
                    path: str,
                    timeout: float = 4.0,
                    get: Any = get,
                    asked: list[float] = asked,
                ) -> tuple[int, bytes]:
                    self.assertLess(len(asked), 1000, "the wait has no end")
                    return cast(tuple[int, bytes], get(port, path, timeout))

                with (
                    patch.object(deploy, "get", bounded),
                    self.assertRaisesRegex(Refusal, "^startup_not_ready$"),
                ):
                    deploy.up(settings)
                self.assertGreaterEqual(clock.now, 900.0)
                self.assertLessEqual(clock.now, 901.0)
                self.stop.assert_called_once()
