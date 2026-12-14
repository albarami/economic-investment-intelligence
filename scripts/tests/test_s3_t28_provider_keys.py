"""S3-T28: the served API child environment admits the two provider keys on
staging and live only (OPS-73, OPS-74); every other environment, the install
step and every other restricted name keeps its refusal.
"""

from __future__ import annotations

import ast
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import s3_t28_support  # noqa: F401  (puts scripts, core and product on the path)
from fastapi.routing import APIRoute

from eii_product.api.map_modes import build_router
from eii_product.config import read_esri_api_key
from operations.common import Refusal
from operations.config import (
    API_NAMES,
    ENVIRONMENT_NAMES,
    INSTALL_NAMES,
    RESTRICTED,
    runtime_environment,
)

PROVIDER_KEYS = ("ESRI_API_KEY", "MAPTILE_API_KEY")
SERVED = ("live", "staging")
MAP_SETTINGS = (
    "EII_IMAGERY_TILE_BASE",
    "EII_PHOTOREAL_TILE_BASE",
    "EII_PHOTOREAL_LIMIT",
    "EII_PHOTOREAL_PRICE_PER_THOUSAND",
)
# The financial-centre register setting of S3-P10 is not on this train.
SERVED_NAMES = frozenset({*PROVIDER_KEYS, *MAP_SETTINGS})
VALUE = "INVENTED-provider-key-material"


class Served(unittest.TestCase):
    def test_served_environments_admit_exactly_the_documented_names(self) -> None:
        for environment in SERVED:
            with self.subTest(environment=environment):
                self.assertEqual(ENVIRONMENT_NAMES[environment], SERVED_NAMES)

    def test_live_and_staging_serve_each_provider_key(self) -> None:
        for environment in SERVED:
            for key in PROVIDER_KEYS:
                with self.subTest(environment=environment, key=key):
                    child = runtime_environment(
                        {"EII_ENVIRONMENT": environment, key: VALUE}
                    )
                    self.assertEqual(child[key], VALUE)

    def test_provider_keys_stay_out_of_common_and_install_names(self) -> None:
        for key in PROVIDER_KEYS:
            self.assertNotIn(key, API_NAMES)
            self.assertNotIn(key, INSTALL_NAMES)
            self.assertIn(key, RESTRICTED)

    def test_served_environments_pass_each_map_setting(self) -> None:
        for environment in SERVED:
            for name in MAP_SETTINGS:
                with self.subTest(environment=environment, name=name):
                    child = runtime_environment(
                        {"EII_ENVIRONMENT": environment, name: "x"}
                    )
                    self.assertEqual(child[name], "x")


class Refused(unittest.TestCase):
    def test_development_refuses_each_provider_key(self) -> None:
        for environ in ({}, {"EII_ENVIRONMENT": "development"}):
            for key in PROVIDER_KEYS:
                with (
                    self.subTest(environ=environ, key=key),
                    self.assertRaisesRegex(Refusal, "^unwanted_runtime_setting$"),
                ):
                    runtime_environment({**environ, key: VALUE})

    def test_install_step_refuses_each_provider_key_in_every_environment(self) -> None:
        for environment in ("development", *SERVED):
            for key in PROVIDER_KEYS:
                with (
                    self.subTest(environment=environment, key=key),
                    self.assertRaisesRegex(Refusal, "^unwanted_runtime_setting$"),
                ):
                    runtime_environment(
                        {"EII_ENVIRONMENT": environment, key: VALUE}, installing=True
                    )

    def test_install_child_never_outputs_blank_provider_keys(self) -> None:
        for environment in ("development", *SERVED):
            for key in PROVIDER_KEYS:
                with self.subTest(environment=environment, key=key):
                    child = runtime_environment(
                        {"EII_ENVIRONMENT": environment, key: ""}, installing=True
                    )
                    self.assertNotIn(key, child)

    def test_each_map_setting_is_refused_in_development_and_install(self) -> None:
        for environment in ("development", *SERVED):
            for installing in (False, True):
                if environment in SERVED and not installing:
                    continue
                for name in MAP_SETTINGS:
                    with (
                        self.subTest(
                            environment=environment, installing=installing, name=name
                        ),
                        self.assertRaisesRegex(Refusal, "^unwanted_runtime_setting$"),
                    ):
                        runtime_environment(
                            {"EII_ENVIRONMENT": environment, name: "x"},
                            installing=installing,
                        )

    def test_each_other_restricted_key_stays_refused_on_live_and_staging(
        self,
    ) -> None:
        for environment in SERVED:
            for key in sorted(RESTRICTED - frozenset(PROVIDER_KEYS)):
                with (
                    self.subTest(environment=environment, key=key),
                    self.assertRaisesRegex(Refusal, "^unwanted_runtime_setting$"),
                ):
                    runtime_environment(
                        {"EII_ENVIRONMENT": environment, key: "INVENTED-marker"}
                    )

    def test_unlisted_eii_name_stays_refused(self) -> None:
        for environment in SERVED:
            with (
                self.subTest(environment=environment),
                self.assertRaisesRegex(Refusal, "^unwanted_runtime_setting$"),
            ):
                runtime_environment(
                    {"EII_ENVIRONMENT": environment, "EII_INVENTED_OTHER": "x"}
                )

    def test_unknown_environment_serves_no_provider_key(self) -> None:
        for key in PROVIDER_KEYS:
            with (
                self.subTest(key=key),
                self.assertRaisesRegex(Refusal, "^unwanted_runtime_setting$"),
            ):
                runtime_environment({"EII_ENVIRONMENT": "INVENTED", key: VALUE})


class ImageryReader(unittest.TestCase):
    def test_installed_entry_passes_the_existing_environment_reader(self) -> None:
        entry = Path(__file__).resolve().parents[1] / "operations/serve.py"
        tree = ast.parse(entry.read_text(encoding="utf-8"))
        call = next(
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "create_app"
        )
        reader = next(item.value for item in call.keywords if item.arg == "key_reader")
        self.assertIsInstance(reader, ast.Name)
        self.assertEqual(ast.unparse(reader), "read_esri_api_key")
        self.assertTrue(
            any(
                isinstance(node, ast.ImportFrom)
                and node.module == "eii_product.config"
                and any(item.name == "read_esri_api_key" for item in node.names)
                for node in ast.walk(tree)
            )
        )

    def test_imagery_reader_follows_the_closed_availability_chain_without_dispatch(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as folder:

            def no_dispatch(*args: object, **kwargs: object) -> object:
                self.fail("availability must not dispatch a provider request")

            # Each refusal changes exactly one input from the available case.
            for key, offline, base, expected in (
                (VALUE, False, "https://invented.invalid/tiles", None),
                ("", False, "https://invented.invalid/tiles", "no_key"),
                (VALUE, True, "https://invented.invalid/tiles", "offline"),
                (VALUE, False, "", "no_address"),
            ):

                def read_offline(value: bool = offline) -> bool:
                    return value

                with (
                    self.subTest(reason=expected),
                    patch.dict(
                        os.environ,
                        {
                            "ESRI_API_KEY": key,
                            "EII_IMAGERY_TILE_BASE": base,
                        },
                        clear=True,
                    ),
                ):
                    router = build_router(
                        read_esri_api_key,
                        read_offline,
                        no_dispatch,
                        Path(folder) / "count.log",
                    )
                    route = next(
                        route
                        for route in router.routes
                        if isinstance(route, APIRoute)
                        and route.path == "/api/map-modes"
                    )
                    response = route.endpoint()
                    self.assertEqual(
                        json.loads(response.body)["satellite"],
                        {
                            "available": expected is None,
                            "reason": expected,
                        },
                    )
                    self.assertNotIn(VALUE.encode(), response.body)


class Planted(unittest.TestCase):
    def test_admitting_a_third_key_turns_the_served_set_red(self) -> None:
        """A planted third admitted name fails the exact served set."""
        planted = {
            environment: names | {"TOMTOM_API_KEY"}
            for environment, names in ENVIRONMENT_NAMES.items()
        }
        result = unittest.TestResult()
        patcher = patch.dict(ENVIRONMENT_NAMES, planted)
        patcher.start()
        try:
            suite = unittest.TestSuite(
                (
                    Served(
                        "test_served_environments_admit_exactly_the_documented_names"
                    ),
                    Refused(
                        "test_each_other_restricted_key_stays_refused_on_live_and_staging"
                    ),
                )
            )
            suite.run(result)
        finally:
            patcher.stop()
        self.assertEqual(result.testsRun, 2)
        self.assertEqual(result.errors, [])
        self.assertEqual(len(result.failures), 4)


if __name__ == "__main__":
    unittest.main()
