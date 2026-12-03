"""Default commands need neither the optional CDSE pair nor its cache."""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import preflight_stubs as stubs
import runner_support as support
from test_preflight_run import _env0

import preflight
import preflight_rows as rows
from commands import preflight_cmd


class CdseDefaultCommands(unittest.TestCase):
    def test_preflight_exits_zero_without_pair_or_cache(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            environ, root, api_port, _ = _env0(Path(folder))
            self.assertNotIn("CDSE_CLIENT_ID", environ)
            self.assertNotIn("CDSE_CLIENT_SECRET", environ)
            self.assertFalse((root / "data/public_cache").exists())
            before = sorted(path.relative_to(root) for path in root.rglob("*"))
            with patch.object(rows, "default_tools", return_value=stubs.fake_tools()):
                report = preflight.run_preflight(root, environ, api_port=api_port)
            self.assertEqual(report.status, 0)
            for name in ("cdse-client-id", "cdse-client-secret"):
                self.assertIn(f"PASS {name}: absent", report.text_lines())
            self.assertEqual(
                sorted(path.relative_to(root) for path in root.rglob("*")), before
            )

    def test_preflight_command_exit_without_pair(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            environ, root, api_port, _ = _env0(Path(folder))
            self.assertNotIn("CDSE_CLIENT_ID", environ)
            self.assertNotIn("CDSE_CLIENT_SECRET", environ)
            self.assertFalse((root / "data/public_cache").exists())
            with (
                patch.object(rows, "default_tools", return_value=stubs.fake_tools()),
                patch.object(
                    rows, "api_port_row", return_value=rows.api_port_row(api_port)
                ),
                contextlib.redirect_stdout(io.StringIO()) as out,
            ):
                status = preflight_cmd.run(root, environ, ())
            self.assertEqual(status, 0, out.getvalue())
            for name in ("cdse-client-id", "cdse-client-secret"):
                self.assertIn(f"PASS {name}: absent", out.getvalue().splitlines())

    def test_runner_exit_without_pair_or_cache(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = support.fixture_root(Path(folder))
            environ = support.parent_env()
            self.assertNotIn("CDSE_CLIENT_ID", environ)
            self.assertNotIn("CDSE_CLIENT_SECRET", environ)
            self.assertFalse((root / "data/public_cache").exists())
            support.put(
                root,
                "fx/cdse/test_env.py",
                "import os\n\n"
                "def test_env():\n"
                "    assert 'CDSE_CLIENT_ID' not in os.environ\n"
                "    assert 'CDSE_CLIENT_SECRET' not in os.environ\n",
            )
            status, out, err = support.call(
                ["--seed", support.FIXTURE_SEED],
                (support.fx_suite("fx-cdse", "pytest", ".", ("fx/cdse",)),),
                root,
                environ,
                now=lambda: 0.0,
            )
            self.assertEqual(status, 0, (out, err))
            self.assertIn(
                "suite fx-cdse: 1 passed, 0 failed, 0 skipped", support.untimed(out)
            )
