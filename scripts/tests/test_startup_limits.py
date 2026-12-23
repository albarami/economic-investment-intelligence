"""Bounded whole-table startup reads and service readiness on invented releases."""

from __future__ import annotations

import inspect
import math
import os
import re
import subprocess
import sys
import time
import unittest
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock, patch

import test_s3_t28_promotion as promotion
from s3_t20_support import LiveState, dead_port
from s3_t28_support import IDENTITY, ROOT, WorkspaceCase, fixture_reads, snapshots
from test_s3_t28_boundaries import FakeClock

from eii_product.store import loader, startup
from eii_product.store.postgres import release_schema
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


class ServiceLimits(unittest.TestCase):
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
        self.real_child(
            "import time, pathlib\n"
            "while not pathlib.Path('finish').exists(): time.sleep(0.01)\n"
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
        status = os.waitid(
            os.P_PID, self.child.pid, os.WEXITED | os.WNOWAIT | os.WNOHANG
        )
        self.assertIsNotNone(status)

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
