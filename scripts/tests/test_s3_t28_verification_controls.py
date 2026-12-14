"""Planted omissions prove the launcher and discovery assertions themselves."""

import importlib
import shutil
import subprocess
import unittest
from types import ModuleType
from typing import Any

import commands_support
import test_s3_t28_controls as controls_fixture
from s3_t28_discovery import DenyStoreDrivers, require_cases
from s3_t28_support import ROOT, WorkspaceCase


class VerificationControls(WorkspaceCase):
    sensitive = controls_fixture.Controls.sensitive

    def require_red(self, assertion: Any) -> None:
        result = unittest.TestResult()
        unittest.FunctionTestCase(assertion).run(result)
        self.assertEqual(result.errors, [])
        self.assertEqual(len(result.failures), 1)
        self.assertIn("launcher", result.failures[0][1])

    def test_each_launcher_flag_and_product_package_has_a_recorded_argv_plant(
        self,
    ) -> None:
        commands_support.write_fake_uv(self.root)
        launcher = self.root / "eii"
        source = (ROOT / "eii").read_text()
        shell = shutil.which("sh")
        self.assertIsNotNone(shell)
        product = "--locked --offline --package eii-product"
        custodian = (
            "--locked --offline --all-packages --group engine "
            "--quiet python -I scripts/commands/main.py"
        )
        for word, fragment, product_side in (
            ("up", product, True),
            ("build-public", custodian, False),
            ("build-world", custodian, False),
            ("build-release", custodian, False),
        ):

            def assertion(
                command: str = word, product_command: bool = product_side
            ) -> None:
                result = subprocess.run(
                    [str(shell), str(launcher), command],
                    env={"PATH": str(self.root)},
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(result.returncode, 7, "launcher missed fake uv")
                values = result.stdout.splitlines()
                for required in ("--locked", "--offline"):
                    self.assertIn(
                        required, values, "launcher contract admitted omission"
                    )
                if product_command:
                    self.assertIn(
                        "--package", values, "launcher lost the product package"
                    )
                    self.assertIn(
                        "eii-product", values, "launcher lost the product package"
                    )
                    self.assertNotIn(
                        "eii-custodian",
                        values,
                        "launcher admitted Custodian to Product",
                    )
                    self.assertNotIn(
                        "--all-packages",
                        values,
                        "launcher admitted every package to Product",
                    )
                    self.assertNotIn(
                        "--group",
                        values,
                        "launcher admitted the engine group to Product",
                    )
                else:
                    self.assertIn(
                        "--all-packages", values, "launcher lost every package"
                    )
                    self.assertIn("--group", values, "launcher lost engine group")
                    self.assertIn("engine", values, "launcher lost engine group")
                    self.assertNotIn(
                        "--package", values, "launcher kept a package selector"
                    )
                    self.assertNotIn(
                        "eii-product", values, "launcher admitted Product to the build"
                    )
                    self.assertNotIn(
                        "eii-custodian",
                        values,
                        "launcher kept a custodian package selector",
                    )

            launcher.write_text(source)
            assertion()

            def plant(changed: str, selected_fragment: str = fragment) -> None:
                self.assertEqual(source.count(selected_fragment), 1)
                launcher.write_text(source.replace(selected_fragment, changed, 1))
                try:
                    self.require_red(assertion)
                finally:
                    launcher.write_text(source)
                self.assertEqual(launcher.read_bytes(), source.encode("utf-8"))

            tokens = (
                ("--locked", "--offline", "--package eii-product")
                if product_side
                else ("--locked", "--offline", "--all-packages", "--group engine")
            )
            for token in tokens:
                changed = fragment.replace(token, "", 1)
                with self.subTest(command=word, omitted=token):
                    plant(changed)
            if product_side:
                changed = fragment.replace("eii-product", "eii-custodian")
                with self.subTest(command=word, plant="custodian-package"):
                    plant(changed)
            else:
                with self.subTest(command=word, plant="missing-engine-group"):
                    plant(fragment.replace("--group engine", ""))

    def test_each_task_module_is_nonempty_and_each_driver_import_guard_is_deciding(
        self,
    ) -> None:
        loader = unittest.TestLoader()
        for path in sorted((ROOT / "scripts/tests").glob("test_s3_t28_*.py")):
            module = importlib.import_module(path.stem)
            self.assertGreater(require_cases(loader, module).countTestCases(), 0)
            with self.subTest(module=path.stem, plant="zero-cases"):
                self.sensitive(
                    require_cases,
                    (loader, ModuleType(path.stem)),
                    "INVENTED-empty-test-module",
                    kind=AssertionError,
                )
        finder = DenyStoreDrivers()
        self.assertIsNone(finder.find_spec("INVENTED_allowed"))
        for name in ("duckdb", "duckdb.extension", "psycopg", "psycopg.connection"):
            with self.subTest(driver=name):
                self.sensitive(
                    DenyStoreDrivers.find_spec,
                    (finder, name),
                    "INVENTED-driver-import-tripwire",
                    kind=AssertionError,
                )

    def test_public_build_command_and_closed_operation_refuse_dummy_requests(
        self,
    ) -> None:
        import contextlib
        import io
        from unittest.mock import patch

        from test_s3_t28_promotion import request

        from commands import build_release
        from operations import evidence

        for key, value in (
            ("EII_PARAMETER_SET", "A"),
            ("EII_PARAMETER_SET", "B"),
            ("EII_WINDOW_KEY", "INVENTED-window"),
            ("EII_WORLD_SEED", "INVENTED-seed"),
        ):
            with (
                self.subTest(setting=key, value=value),
                contextlib.redirect_stdout(io.StringIO()),
                contextlib.redirect_stderr(io.StringIO()),
                patch("commands.build_release.build_release") as build,
            ):
                mutant = controls_fixture.without_return(
                    build_release.run,
                    "exits.finish(4, 'build-release', 'public_only_parameter_selection')",
                )
                self.assertEqual(build_release.run(self.root, {}, ()), 0)
                build.reset_mock()
                self.assertEqual(build_release.run(self.root, {key: value}, ()), 4)
                build.assert_not_called()

                def assertion(
                    setting: str = key, choice: str = value, function: Any = mutant
                ) -> None:
                    self.assertEqual(
                        function(self.root, {setting: choice}, ()),
                        4,
                        "Public build admitted a protected request",
                    )

                result = unittest.TestResult()
                unittest.FunctionTestCase(assertion).run(result)
                self.assertEqual(result.errors, [])
                self.assertEqual(len(result.failures), 1)
                self.assertIn("admitted", result.failures[0][1])
                build.assert_called_once_with(self.root)
        raw = request()
        self.assertEqual(evidence.operation(raw), raw)
        for key in ("window_key", "register_append"):
            with self.subTest(operation_property=key):
                self.sensitive(
                    evidence.operation,
                    (dict(raw, **{key: "INVENTED-only"}),),
                    "operation_schema_invalid",
                )
