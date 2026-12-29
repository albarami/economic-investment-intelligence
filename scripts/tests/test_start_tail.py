"""Exercise the installed entry with invented dependencies and no listening port."""

from __future__ import annotations

import io
import itertools
import json
import os
import runpy
import sys
from contextlib import redirect_stderr
from types import SimpleNamespace
from unittest.mock import Mock, patch

from s3_t28_support import APPLICATION, IDENTITY, ROOT, WorkspaceCase

from eii_product.api.startup import ServingPolicy
from operations import runtime, serve
from operations.common import Refusal


class DriverError(Exception):
    """An unstructured driver fault."""


class Connection:
    def __init__(self, options: str) -> None:
        setting = next(s for s in options.split() if s.startswith("statement_timeout="))
        self.limit = self.reset_to = int(setting.split("=")[1]) / 1000
        self.events: list[str] = []

    def execute(self, sql: str) -> Connection:
        self.events.append(sql)
        if sql == "SET statement_timeout = '300s'":
            self.limit = 300
        elif sql == "RESET statement_timeout":
            self.limit = self.reset_to
        elif sql != "SHOW statement_timeout":
            raise AssertionError(sql)
        return self

    def fetchone(self) -> tuple[str]:
        return (f"{self.limit:g}s",)

    def slow_read(self) -> None:
        if self.limit < 9:
            raise DriverError("INVENTED slow read")

    def close(self) -> None:
        self.events.append("close")


class StartTail(WorkspaceCase):
    def setUp(self) -> None:
        super().setUp()
        home = self.root / "development"
        self.state = home / "state"
        self.state.mkdir(parents=True)
        self.record = self.state / "start-refused.json"
        settings = dict(
            EII_STATE_DIR=str(self.state),
            EII_RELEASE_DIR=str(home / "releases" / IDENTITY),
            EII_DATABASE_URL="postgres://eii_app" + "@" + "127.0.0.1/INVENTED",
        )
        request = dict(
            release_id=IDENTITY, application_sha256=APPLICATION, backend_port=8000
        )
        args = ["serve", "--release-id", IDENTITY, "--application-sha256", APPLICATION]
        self.enterContext(patch.dict(os.environ, settings, clear=True))
        self.enterContext(patch.object(sys, "argv", [*args, "--port", "8000"]))
        self.enterContext(patch.object(sys, "path", sys.path.copy()))
        self.enterContext(patch("operations.deploy.request_for", return_value=request))
        self.enterContext(patch("operations.evidence.exposure"))
        self.enterContext(
            patch("operations.runtime.installed", return_value=(ROOT, {}))
        )
        self.enterContext(
            patch("operations.activation.entries", return_value=[{"request": request}])
        )
        version = ".".join(map(str, sys.version_info[:3]))
        metadata = dict(python_version=version, packages={})
        self.enterContext(patch("operations.common.read_json", return_value=metadata))
        self.verify = self.enterContext(
            patch("eii_product.store.startup.verify_startup")
        )
        self.enterContext(patch("eii_product.api.map_assets.map_asset_paths"))
        self.enterContext(patch("eii_product.api.area_context.routing_from_release"))
        self.enterContext(patch("eii_product.store.embedded.EmbeddedStore"))
        self.enterContext(patch("eii_product.store.postgres.PostgresStore"))
        self.enterContext(patch("eii_product.ledger.local.LocalLedger"))
        self.build = self.enterContext(patch("eii_product.api.app.create_app"))
        self.port = self.enterContext(patch("uvicorn.run"))
        connect = Mock()
        drivers = dict(
            psycopg=SimpleNamespace(connect=connect), duckdb=Mock(), shapely=Mock()
        )
        self.enterContext(patch.dict(sys.modules, drivers))
        runtime.app_connection(settings)
        options = connect.call_args.kwargs["options"]
        # The start opens two: the one that serves, then the one that asks for health.
        self.connection, self.probe = Connection(options), Connection(options)
        connect.side_effect = itertools.cycle((self.connection, self.probe))

    def entry(self, status: int) -> str:
        stderr = io.StringIO()
        with redirect_stderr(stderr), self.assertRaises(SystemExit) as caught:
            runpy.run_path(serve.__file__, run_name="__main__")
        self.assertEqual(caught.exception.code, status, stderr.getvalue())
        return stderr.getvalue()

    def refused(self, error: Exception, word: str) -> None:
        self.build.side_effect = error
        line = self.entry(4)
        self.port.assert_not_called()
        expected = dict(status="startup_refused", error_code=word)
        self.assertEqual(line, json.dumps(expected) + "\n")

    def test_reason_and_next_good_start(self) -> None:
        word = "release_lineage_refused"
        self.refused(Refusal(word), word)
        self.assertTrue(self.record.is_file())
        self.assertEqual(json.loads(self.record.read_bytes()), {"error_code": word})
        self.build.side_effect = None
        self.assertEqual(self.entry(0), "")
        self.port.assert_called_once()
        self.assertFalse(self.record.exists())

    def test_reason_omits_driver_text(self) -> None:
        self.refused(DriverError("INVENTED login=INVENTED_USER"), "operation_failed")
        self.assertTrue(self.record.is_file())
        self.assertEqual(
            json.loads(self.record.read_bytes()), {"error_code": "operation_failed"}
        )

    def test_reason_with_missing_folder(self) -> None:
        self.state.rmdir()
        self.refused(Refusal("release_lineage_refused"), "release_lineage_refused")
        self.assertFalse(self.state.exists())

    def test_reason_with_unwritable_folder(self) -> None:
        with patch("operations.common.atomic_json", side_effect=PermissionError):
            self.refused(Refusal("release_lineage_refused"), "release_lineage_refused")
        self.assertFalse(self.record.exists())

    def test_slow_read_only_passes_during_build(self) -> None:
        with runtime.building_limit(self.connection):
            try:
                self.connection.slow_read()
            except DriverError as error:
                self.fail(str(error))
        with self.assertRaisesRegex(DriverError, "^INVENTED slow read$"):
            self.connection.slow_read()

    def test_check_build_restore_then_port(self) -> None:
        connection = self.connection
        events = connection.events

        def build(
            *args: object, startup_policy: ServingPolicy, **kwargs: object
        ) -> None:
            events.append(f"build {connection.limit}")
            startup_policy.verify()

        self.verify.side_effect = lambda *a, **kw: events.append("check")
        self.build.side_effect = build
        self.port.side_effect = lambda *a, **kw: events.append(
            f"port {connection.limit:g}"
        )
        self.assertEqual(serve.main(), 0)
        self.assertEqual(
            events,
            [
                "check",
                "SET statement_timeout = '300s'",
                "build 300",
                "check",
                "RESET statement_timeout",
                "SHOW statement_timeout",
                "port 4",
                "close",
            ],
        )
        self.assertEqual(self.probe.events, ["close"])

    def test_bad_restore_refuses_before_port(self) -> None:
        self.connection.reset_to = 5
        with self.assertRaisesRegex(Refusal, "^service_limit_not_restored$"):
            serve.main()
        self.port.assert_not_called()

    def test_build_error_keeps_its_reason(self) -> None:
        error = Refusal("release_lineage_refused")
        self.connection.reset_to = 5
        with self.assertRaisesRegex(Refusal, "^release_lineage_refused$") as caught:
            with runtime.building_limit(self.connection):
                raise error
        self.assertIs(caught.exception, error)
        self.assertEqual(self.connection.limit, 5)

    def test_embedded_build_needs_no_connection(self) -> None:
        with runtime.building_limit(None):
            self.connection.events.append("build")
        self.assertEqual(self.connection.events, ["build"])
