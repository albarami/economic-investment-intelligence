"""The custodian launcher must reach the workspace engine group offline."""

from __future__ import annotations

import os
import shlex
import subprocess
import unittest

import runner_support as support

ROOT = support.ROOT
LAUNCHER = ROOT / "eii"
CUSTODIAN_ARM = "build-public|build-world|build-release)"


def custodian_import_argv(text: str) -> list[str]:
    """Return the build-release uv argv with a duckdb import in place of the script."""
    lines = text.splitlines()
    arm_at = next(
        (index for index, line in enumerate(lines) if line.strip() == CUSTODIAN_ARM),
        None,
    )
    if arm_at is None:
        raise AssertionError("custodian arm missing")
    for line in lines[arm_at + 1 :]:
        stripped = line.strip()
        if stripped.startswith("exec uv "):
            tokens = shlex.split(stripped)
            python_at = tokens.index("python")
            return [*tokens[1:python_at], "python", "-c", "import duckdb"]
        if stripped.startswith("*)"):
            break
    raise AssertionError("custodian exec missing")


class CustodianEngineGroup(unittest.TestCase):
    def test_build_release_uv_imports_duckdb_offline(self) -> None:
        argv = custodian_import_argv(LAUNCHER.read_text(encoding="utf-8"))
        self.assertEqual(argv[0], "uv")
        self.assertIn("--locked", argv)
        self.assertIn("--offline", argv)
        self.assertEqual(argv[-3:], ["python", "-c", "import duckdb"])
        env = os.environ.copy()
        env["UV_OFFLINE"] = "1"
        proc = subprocess.run(
            argv,
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)


class CustodianArgvRefusals(unittest.TestCase):
    """Each refusal of the helper, with only its one marker removed."""

    def setUp(self) -> None:
        self.text = LAUNCHER.read_text(encoding="utf-8")

    def test_missing_custodian_arm_is_refused(self) -> None:
        text = self.text.replace(CUSTODIAN_ARM, "build-elsewhere)", 1)
        self.assertNotEqual(text, self.text)
        with self.assertRaises(AssertionError) as caught:
            custodian_import_argv(text)
        self.assertEqual(str(caught.exception), "custodian arm missing")

    def test_missing_custodian_exec_is_refused(self) -> None:
        lines = self.text.splitlines()
        at = next(i for i, line in enumerate(lines) if line.strip() == CUSTODIAN_ARM)
        assert lines[at + 1].strip().startswith("exec uv ")
        text = "\n".join([*lines[: at + 1], *lines[at + 2 :]])
        with self.assertRaises(AssertionError) as caught:
            custodian_import_argv(text)
        self.assertEqual(str(caught.exception), "custodian exec missing")
