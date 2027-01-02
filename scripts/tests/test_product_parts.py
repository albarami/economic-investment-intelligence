"""Prove the product split preserves every test and reports deselection."""

from __future__ import annotations

import hashlib
import json
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
import warnings
from collections.abc import Collection, Sequence
from decimal import Decimal, localcontext
from fractions import Fraction
from io import StringIO
from pathlib import Path
from typing import Any
from unittest.mock import patch

import custodian_part_support as manifests
import runner_support as support
import yaml
from hypothesis import given
from hypothesis import strategies as st
from pytest import UsageError

sys.path.insert(0, str(support.SCRIPTS))

import ci_aggregate
import custodian_part_table as generator
import pytest_custodian_part as plugin
import run_tests

PLUGIN = "pytest_custodian_part"
OPTION = "--product-part"
FOLDER = "product/tests"
TABLE = "product_part_table.json"
COUNT = 8
PART_NAMES = tuple(f"python-product-{part}" for part in range(1, COUNT + 1))
HOSTED = support.SCRIPTS / "product_part_hosted.json"
LOCAL = support.SCRIPTS / "product_part_local.json"
DURATIONS = support.SCRIPTS / "product_part_durations.json"
A, B, C, D, E, F, G, H = (f"{FOLDER}/test_{name}.py::test_one" for name in "abcdefgh")


def oracle(module: str, count: int) -> int:
    """Decision 0109 item 2, spelled independently of the plugin."""
    return int(hashlib.sha256(module.encode("utf-8")).hexdigest(), 16) % count + 1


def assert_partition(whole: Sequence[str], parts: Sequence[Sequence[str]]) -> None:
    manifests.assert_partition(whole, parts, suite="product", count=COUNT)


def collect(root: Path, *args: str) -> list[str]:
    return manifests.nodeids(
        manifests.collect(root, (FOLDER, *args)), prefix=FOLDER + "/"
    )


def assert_budgets(
    modules: dict[str, int],
    hosted: dict[str, Fraction],
    local: dict[str, Fraction],
) -> None:
    """Compare estimated seconds with the actual timeout of each product suite."""
    limits = {suite.name: suite.timeout for suite in run_tests.SUITES}
    for machine, seconds in (("hosted", hosted), ("local", local)):
        for part in sorted(set(modules.values())):
            name = f"python-product-{part}"
            total = sum(seconds[m] for m, held in modules.items() if held == part)
            bound = Fraction(4 * limits[name], 5)
            if total > bound:
                raise AssertionError(
                    f"{machine} {name}: {total:.3f} estimated seconds exceeds "
                    f"four fifths ({bound} seconds)"
                )


def committed_estimates() -> tuple[dict[str, Fraction], dict[str, Fraction]]:
    times, _ = generator.read_inputs([], durations=DURATIONS)
    return generator.measured_runs(times, HOSTED, LOCAL)


class HostedBudget(unittest.TestCase):
    def setUp(self) -> None:
        self.times = {"a.py": Decimal(2), "b.py": Decimal(6), "c.py": Decimal(3)}
        self.document: dict[str, Any] = {
            "format": 1,
            "commit": "a" * 40,
            "seconds": {"1": "12", "2": "9"},
            "modules": {"a.py": 1, "b.py": 1, "c.py": 2},
        }

    def estimates(self) -> dict[str, Fraction]:
        return generator.estimate_seconds(json.dumps(self.document), self.times)

    def test_committed_table_stays_below_four_fifths(self) -> None:
        table = json.loads((support.SCRIPTS / TABLE).read_text())
        self.assertTrue(HOSTED.is_file(), "product_part_hosted.json is missing")
        self.assertTrue(LOCAL.is_file(), "product_part_local.json is missing")
        assert_budgets(table["modules"], *committed_estimates())

    def test_measured_parts_are_refused_and_name_second_part(self) -> None:
        """The runs that led to six parts (decision 0300) stay refused.

        Part two took 486.7 seconds on the hosted runner and 490.4 on the build
        machine. The numbers stand here, since the committed files follow the
        newest green run and a healthy run is below the bound.
        """
        module = f"{FOLDER}/test_invented.py"
        safe = {module: Fraction()}
        over_hosted = {module: Fraction("486.7")}
        over_local = {module: Fraction("490.4")}
        for machine, hosted, local in (
            ("hosted", over_hosted, safe),
            ("local", safe, over_local),
        ):
            with (
                self.subTest(machine=machine),
                self.assertRaisesRegex(
                    AssertionError, f"{machine} python-product-2.*four fifths"
                ),
            ):
                assert_budgets({module: 2}, hosted, local)

    def test_exact_boundary_passes_and_excess_fails_for_each_suite(self) -> None:
        modules = {name: part for part, name in enumerate(PART_NAMES, 1)}
        seconds = {
            suite.name: Fraction(4 * suite.timeout, 5)
            for suite in run_tests.SUITES
            if suite.name in PART_NAMES
        }
        assert_budgets(modules, seconds, seconds)
        for name in seconds:
            over = {**seconds, name: seconds[name] + Fraction(1, 1000)}
            for machine, hosted, local in (
                ("hosted", over, seconds),
                ("local", seconds, over),
            ):
                with (
                    self.subTest(suite=name, machine=machine),
                    self.assertRaisesRegex(
                        AssertionError, f"{machine} {name}.*four fifths"
                    ),
                ):
                    assert_budgets(modules, hosted, local)

    def test_local_excess_alone_is_refused_and_names_its_part(self) -> None:
        with self.assertRaisesRegex(
            AssertionError, "local python-product-2.*four fifths"
        ):
            assert_budgets({"a.py": 2}, {"a.py": Fraction(1)}, {"a.py": Fraction(481)})

    def test_estimated_seconds_are_exact_in_a_small_context(self) -> None:
        self.times["b.py"] = Decimal(4)
        self.document["seconds"]["1"] = "1"
        with localcontext(prec=2):
            self.assertEqual(self.estimates()["a.py"], Fraction(1, 3))

    @given(st.integers(1, 1000), st.integers(1, 1000))
    def test_larger_share_is_independent_of_each_machine_scale(
        self, hosted_scale: int, local_scale: int
    ) -> None:
        hosted = {"a.py": 3, "b.py": 9, "c.py": 9}
        local = {"a.py": 2, "b.py": 6, "c.py": 32}
        with localcontext(prec=2):
            self.assertEqual(
                generator.product_weights(
                    {m: Fraction(v * hosted_scale) for m, v in hosted.items()},
                    {m: Fraction(v * local_scale) for m, v in local.items()},
                ),
                {
                    "a.py": Fraction(1, 7),
                    "b.py": Fraction(3, 7),
                    "c.py": Fraction(4, 5),
                },
            )

    def test_product_limits_are_identical(self) -> None:
        rows = [suite for suite in run_tests.SUITES if suite.name in PART_NAMES]
        self.assertEqual(len(rows), COUNT, "product suite limit rows")
        self.assertEqual(
            {suite.timeout for suite in rows}, {600}, "product suite limits"
        )
        self.assertTrue(all(suite.hosted_timeout is None for suite in rows))

    def test_module_seconds_are_scaled_by_their_original_part(self) -> None:
        self.assertEqual(
            self.estimates(),
            {"a.py": Decimal(3), "b.py": Decimal(9), "c.py": Decimal(9)},
        )

    def test_unknown_module_uses_its_committed_seconds(self) -> None:
        self.times["new.py"] = Decimal("7.25")
        self.assertEqual(self.estimates()["new.py"], Decimal("7.25"))

    def test_repeated_key_is_refused(self) -> None:
        text = json.dumps(self.document).replace(
            '"format": 1', '"format": 1, "format": 1'
        )
        with self.assertRaisesRegex(ValueError, "hosted repeated key"):
            generator.estimate_seconds(text, self.times)

    def test_module_in_two_hosted_parts_is_refused(self) -> None:
        text = json.dumps(self.document).replace('"a.py": 1', '"a.py": 1, "a.py": 2')
        with self.assertRaisesRegex(ValueError, "hosted repeated key"):
            generator.estimate_seconds(text, self.times)

    def test_missing_part_is_refused(self) -> None:
        self.document["seconds"].pop("2")
        with self.assertRaisesRegex(ValueError, "hosted missing part"):
            self.estimates()

    def test_non_positive_decimal_time_is_refused(self) -> None:
        for value in ("0", "-1", "NaN", "Infinity", "no", "", 3, True, None):
            with self.subTest(value=value):
                self.document["seconds"]["1"] = value
                with self.assertRaisesRegex(
                    ValueError, "hosted time is not a positive decimal"
                ):
                    self.estimates()

    def test_module_absent_from_durations_is_refused(self) -> None:
        self.document["modules"]["unknown.py"] = 1
        with self.assertRaisesRegex(
            ValueError, "hosted module absent from durations: unknown.py"
        ):
            self.estimates()

    def test_invalid_json_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "hosted invalid JSON"):
            generator.estimate_seconds("{", self.times)

    def test_wrong_shape_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "hosted required shape"):
            generator.estimate_seconds(
                json.dumps({**self.document, "extra": 1}), self.times
            )
        for key in self.document:
            document = {k: v for k, v in self.document.items() if k != key}
            with (
                self.subTest(key=key),
                self.assertRaisesRegex(ValueError, "hosted required shape"),
            ):
                generator.estimate_seconds(json.dumps(document), self.times)

    def test_wrong_container_types_are_refused(self) -> None:
        documents: tuple[object, ...] = (
            [],
            {**self.document, "seconds": []},
            {**self.document, "modules": []},
            {**self.document, "modules": {}},
        )
        for document in documents:
            with (
                self.subTest(document=document),
                self.assertRaisesRegex(ValueError, "hosted required shape"),
            ):
                generator.estimate_seconds(json.dumps(document), self.times)

    def test_zero_duration_total_is_refused(self) -> None:
        self.times["a.py"] = self.times["b.py"] = Decimal(0)
        with self.assertRaisesRegex(ValueError, "hosted part duration is not positive"):
            self.estimates()

    def test_wrong_format_is_refused(self) -> None:
        self.document["format"] = True
        with self.assertRaisesRegex(ValueError, "hosted format is not 1"):
            self.estimates()

    def test_wrong_commit_is_refused(self) -> None:
        self.document["commit"] = "bad"
        with self.assertRaisesRegex(ValueError, "hosted commit is not a full hash"):
            self.estimates()

    def test_invalid_part_is_refused(self) -> None:
        for part in (0, True, "1"):
            self.document["modules"]["a.py"] = part
            with (
                self.subTest(part=part),
                self.assertRaisesRegex(
                    ValueError, "hosted module part is not a positive integer"
                ),
            ):
                self.estimates()

    def test_part_without_modules_is_refused(self) -> None:
        self.document["seconds"]["3"] = "1"
        with self.assertRaisesRegex(ValueError, "hosted part has no modules"):
            self.estimates()

    @given(
        st.integers(min_value=1, max_value=1000),
        st.integers(min_value=1, max_value=1000),
    )
    def test_scaled_seconds_conserve_the_hosted_part_total(
        self, first: int, second: int
    ) -> None:
        times = {"a.py": Decimal(first), "b.py": Decimal(second)}
        document = {
            "format": 1,
            "commit": "b" * 40,
            "seconds": {"1": "8"},
            "modules": {"a.py": 1, "b.py": 1},
        }
        estimated = generator.estimate_seconds(json.dumps(document), times)
        self.assertEqual(sum(estimated.values()), 8)
        self.assertEqual(estimated["a.py"], Fraction(8 * first, first + second))


class ProductAggregate(unittest.TestCase):
    def verdict(self, result: str = "success", *, missing: str = "") -> tuple[int, str]:
        workflow = (support.ROOT / ".github/workflows/ci.yml").read_text()
        if missing:
            workflow = workflow.replace(f"          - {missing}\n", "")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ci.yml"
            path.write_text(workflow)
            out = StringIO()
            needs = {job: {"result": "success"} for job in ci_aggregate.NEEDED}
            needs["suite"]["result"] = result
            return ci_aggregate.main(
                [str(path), json.dumps(needs)], out
            ), out.getvalue()

    def test_each_missing_product_suite_fails_required_check(self) -> None:
        for name in PART_NAMES:
            with self.subTest(name=name):
                code, text = self.verdict(missing=name)
                self.assertEqual(code, 1, text)
                self.assertIn(f"FAIL matrix-missing: {name}", text)

    def test_failed_matrix_job_fails_required_check(self) -> None:
        # A failed leg makes the matrix job fail by the platform's rule,
        # documented at the head of scripts/ci_aggregate.py.
        code, text = self.verdict("failure")
        self.assertEqual(code, 1, text)
        self.assertIn("FAIL shard-result: suite: failure", text)

    def test_cancelled_matrix_job_fails_required_check(self) -> None:
        code, text = self.verdict("cancelled")
        self.assertEqual(code, 1, text)
        self.assertIn("FAIL shard-result: suite: cancelled", text)

    def test_skipped_matrix_job_fails_required_check(self) -> None:
        code, text = self.verdict("skipped")
        self.assertEqual(code, 1, text)
        self.assertIn("FAIL shard-result: suite: skipped", text)

    def test_successful_jobs_pass_required_check(self) -> None:
        self.assertEqual(self.verdict(), (0, "RESULT: PASSED\n"))


class ProductManifest(unittest.TestCase):
    def test_real_collection_is_an_exact_partition(self) -> None:
        suites = [suite for suite in run_tests.SUITES if suite.name in PART_NAMES]
        self.assertEqual(tuple(suite.name for suite in suites), PART_NAMES)
        self.assertEqual(
            [(suite.args, suite.timeout) for suite in suites],
            [
                ((FOLDER, "-p", PLUGIN, OPTION, str(part)), 600)
                for part in range(1, COUNT + 1)
            ],
        )
        whole = collect(support.ROOT)
        parts = [collect(support.ROOT, *suite.args[1:]) for suite in suites]
        assert_partition(whole, parts)
        modules = [
            path.relative_to(support.ROOT).as_posix()
            for pattern in ("test_*.py", "*_test.py")
            for path in (support.ROOT / FOLDER).rglob(pattern)
        ]
        manifests.assert_modules_collected(whole, modules, suite="product")
        self.check_durations(modules, json.loads(DURATIONS.read_text())["seconds"])

    def test_product_part_count_is_consistent(self) -> None:
        self.assertEqual(plugin.PART_COUNTS["product"], COUNT)
        names = tuple(
            suite.name
            for suite in run_tests.SUITES
            if suite.name.startswith("python-product-")
        )
        self.assertEqual(names, PART_NAMES)
        rows = [suite for suite in run_tests.SUITES if suite.name in PART_NAMES]
        self.assertEqual(tuple(suite.timeout for suite in rows), (600,) * COUNT)
        workflow = (support.ROOT / ".github/workflows/ci.yml").read_text(
            encoding="utf-8"
        )
        for name in PART_NAMES:
            self.assertIn(f"\n          - {name}\n", workflow)
        table = json.loads((support.SCRIPTS / TABLE).read_text())
        self.assertEqual(table["parts"], COUNT, "table product part count")
        matrix = yaml.safe_load(workflow)["jobs"]["suite"]["strategy"]["matrix"][
            "suite"
        ]
        self.assertEqual(
            tuple(name for name in matrix if name.startswith("python-product-")),
            PART_NAMES,
            "workflow product part count",
        )
        document = (support.ROOT / "docs/12_TESTING_AND_QUALITY.md").read_text()
        self.assertIn(
            f"named product parts `python-product-1` through `python-product-{COUNT}`",
            document,
            "document 12 product part count",
        )

    def test_real_collection_matches_the_committed_table(self) -> None:
        table_path = support.ROOT / "scripts" / TABLE
        self.assertTrue(table_path.is_file(), f"{TABLE} is missing")
        table = json.loads(table_path.read_text(encoding="utf-8"))
        self.assertEqual(table["parts"], plugin.PART_COUNTS["product"])
        self.assertEqual(table["format"], 1)
        modules = table["modules"]
        self.assertIsInstance(modules, dict)
        whole = collect(support.ROOT)
        parts = [
            collect(support.ROOT, "-p", PLUGIN, OPTION, str(part))
            for part in range(1, COUNT + 1)
        ]
        assert_partition(whole, parts)
        located: dict[str, int] = {}
        for part_number, selected in enumerate(parts, 1):
            for node in selected:
                located[node.split("::", 1)[0]] = part_number
        for module, part_number in located.items():
            if module in modules:
                self.assertEqual(part_number, modules[module], module)
            else:
                self.assertEqual(part_number, plugin.module_part(module, COUNT), module)

    def test_duration_evidence_reproduces_the_committed_table(self) -> None:
        table_path = support.SCRIPTS / TABLE
        self.assertTrue(table_path.is_file(), f"{TABLE} is missing")
        self.assertTrue(DURATIONS.is_file(), "product_part_durations.json is missing")
        self.assertTrue(LOCAL.is_file(), "product_part_local.json is missing")
        table = json.loads(table_path.read_text())
        evidence = json.loads(DURATIONS.read_text())
        self.assertEqual(evidence["inputs"], table["inputs"])
        try:
            rebuilt = generator.build_table(
                [], COUNT, product=(DURATIONS, HOSTED, LOCAL)
            )
        except (generator.TableError, ValueError) as exc:
            self.fail(str(exc))
        self.assertEqual(
            generator.render_table(rebuilt).encode(), table_path.read_bytes()
        )
        self.assertEqual(set(evidence["seconds"]), set(table["modules"]))

    def test_six_part_evidence_builds_eight_without_changing_seconds(self) -> None:
        times, _ = generator.read_inputs([], durations=DURATIONS)
        before = generator.measured_runs(times, HOSTED, LOCAL)
        table = generator.build_table([], COUNT, product=(DURATIONS, HOSTED, LOCAL))
        self.assertEqual(table["parts"], COUNT)
        self.assertEqual(set(table["modules"].values()), set(range(1, COUNT + 1)))
        self.assertEqual(set(table["modules"]), set(times))
        for path, estimated in zip((HOSTED, LOCAL), before, strict=True):
            document = json.loads(path.read_text())
            self.assertEqual(set(document["seconds"]), set("123456"))
            self.assertEqual(
                generator.estimate_seconds(path.read_text(), times), estimated
            )
            for part, seconds in document["seconds"].items():
                self.assertEqual(
                    sum(
                        estimated[module]
                        for module, held in document["modules"].items()
                        if held == int(part)
                    ),
                    Fraction(seconds),
                )
        self.assertEqual(generator.measured_runs(times, HOSTED, LOCAL), before)

    def test_untimed_file_warns_with_the_command_to_add_it(self) -> None:
        module = f"{FOLDER}/test_invented_absent.py"
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            self.check_durations(["known.py", module], {"known.py"})
        self.assertEqual(len(caught), 1)
        message = str(caught[0].message)
        self.assertNotIn("known.py", message)
        self.assertIn(
            f"pytest -c pyproject.toml --rootdir . {module} --junitxml=", message
        )
        self.assertIn("--product-weights scripts/product_part_durations.json", message)
        self.assertIn("--durations-output scripts/product_part_durations.json", message)
        self.assertIn("--output scripts/product_part_table.json", message)

    @staticmethod
    def check_durations(modules: Sequence[str], timed: Collection[str]) -> None:
        missing = sorted(set(modules).difference(timed))
        if missing:
            warnings.warn(
                "Untimed product files use SHA-256 fallback. Run "
                "uv run --locked --offline --all-packages --group engine python -P "
                f"-m pytest -c pyproject.toml --rootdir . {shlex.join(missing)} "
                "--junitxml=additional.junit.xml && "
                "uv run --locked --offline python scripts/custodian_part_table.py "
                f"--parts {COUNT} --product-weights scripts/product_part_durations.json "
                "scripts/product_part_hosted.json scripts/product_part_local.json "
                "--durations-output scripts/product_part_durations.json "
                "--output scripts/product_part_table.json additional.junit.xml",
                stacklevel=2,
            )

    def test_committed_table_states_nonempty_parts(self) -> None:
        table_path = support.SCRIPTS / TABLE
        self.assertTrue(table_path.is_file(), f"{TABLE} is missing")
        table = json.loads(table_path.read_text(encoding="utf-8"))
        rows = [
            suite
            for suite in run_tests.SUITES
            if suite.name.startswith("python-product-")
        ]
        self.assertEqual(table["parts"], plugin.PART_COUNTS["product"])
        self.assertEqual(table["parts"], len(rows))
        self.assertEqual(table["parts"], COUNT)
        held = {part: 0 for part in range(1, COUNT + 1)}
        for part_number in table["modules"].values():
            self.assertIn(part_number, held)
            held[part_number] += 1
        for part_number, count in held.items():
            self.assertGreater(count, 0, part_number)

    def test_largest_part_stays_within_the_balance_bound(self) -> None:
        table_path = support.SCRIPTS / TABLE
        self.assertTrue(table_path.is_file(), f"{TABLE} is missing")
        self.assertTrue(DURATIONS.is_file(), "product_part_durations.json is missing")
        self.assertTrue(LOCAL.is_file(), "product_part_local.json is missing")
        table = json.loads(table_path.read_text())
        weights = generator.product_weights(*committed_estimates())
        totals = {part: Fraction() for part in range(1, COUNT + 1)}
        for module, part in table["modules"].items():
            totals[part] += weights[module]
        bound = max(weights.values()) + sum(weights.values(), Fraction()) / COUNT
        self.assertLessEqual(max(totals.values()), bound)

    def test_each_planted_violation_is_refused_by_its_own_clause(self) -> None:
        assert_partition(
            [A, B, C, D, E, F, G, H], [[A], [B], [C], [D], [E], [F], [G], [H]]
        )
        again = A.replace("test_one", "test_two")
        extra = f"{FOLDER}/test_i.py::test_one"
        planted: tuple[tuple[str, list[str], list[list[str]]], ...] = (
            (
                "product parts overlap",
                [A, B, C, D, E, F, G, H],
                [[A, B], [B], [C], [D], [E], [F], [G], [H]],
            ),
            (
                "product parts do not cover the whole",
                [A, B, C, D, E, F, G, H],
                [[A], [B], [C], [D], [extra], [F], [G], [H]],
            ),
            (
                "product parts do not cover the whole",
                [A, B, C, D, E, F, G],
                [[A], [B], [C], [D], [E], [F], [G], [H]],
            ),
            (
                "product part counts do not add up",
                [A, B, C, D, E, F, G, H],
                [[A, A], [B], [C], [D], [E], [F], [G], [H]],
            ),
            (
                "all eight product parts must be nonempty",
                [A, B, C, D, E, F, G, H],
                [[A, B], [], [C], [D], [E], [F], [G], [H]],
            ),
            (
                "all eight product parts must be nonempty",
                [A, B, C, D, E, F, G],
                [[A], [B], [C], [D], [E], [F], [G]],
            ),
            (
                "all eight product parts must be nonempty",
                [A, B, C, D, E, F, G, H],
                [[A], [B], [C], [D], [E], [F], [G], [H], [extra]],
            ),
            (
                "product module belongs to multiple",
                [A, again, B, C, D, E, F, G],
                [[A], [again], [B], [C], [D], [E], [F], [G]],
            ),
        )
        for reason, whole, parts in planted:
            with (
                self.subTest(reason=reason, parts=parts),
                self.assertRaisesRegex(AssertionError, reason),
            ):
                assert_partition(whole, parts)

    def test_planted_uncollected_test_file_is_refused(self) -> None:
        modules = [node.split("::", 1)[0] for node in (A, B, C)]
        manifests.assert_modules_collected([A, B, C], modules, suite="product")
        with self.assertRaisesRegex(
            AssertionError, "product collection differs from test files"
        ):
            manifests.assert_modules_collected(
                [A, B, C], [*modules, f"{FOLDER}/test_uncollected.py"], suite="product"
            )

    def test_planted_empty_part_is_refused(self) -> None:
        ids = [f"{FOLDER}/test_{name}.py::test_one" for name in "abc"]
        with self.assertRaisesRegex(
            AssertionError, "all eight product parts must be nonempty"
        ):
            manifests.assert_partition(
                ids,
                (ids, *([] for _ in range(COUNT - 1))),
                suite="product",
                count=COUNT,
            )

    @given(
        st.text(),
        st.sampled_from((("custodian", 10), ("product", COUNT), ("guards", 3))),
    )
    def test_every_path_lands_in_exactly_the_oracle_part(
        self, path: str, suite: tuple[str, int]
    ) -> None:
        name, count = suite
        part = plugin.module_part(path, count)
        self.assertIn(part, range(1, count + 1))
        self.assertEqual(part, oracle(path, count))
        if name == "custodian":
            self.assertEqual(plugin.module_part(path), part)

    def test_part_counts_are_the_decided_ones(self) -> None:
        self.assertEqual(
            plugin.PART_COUNTS, {"custodian": 10, "product": COUNT, "guards": 3}
        )


class ProductPlugin(unittest.TestCase):
    def setUp(self) -> None:
        plugin_path = support.ROOT / "scripts" / f"{PLUGIN}.py"
        self.assertTrue(plugin_path.is_file(), "the partition plugin is missing")
        tmp = tempfile.TemporaryDirectory(prefix="eii-product-part-")
        self.addCleanup(tmp.cleanup)
        self.root = support.fixture_root(Path(tmp.name))
        shutil.copy2(plugin_path, self.root / "scripts" / plugin_path.name)
        for name in (
            "a",
            "b",
            "c",
            "d",
            "e",
            "g",
            "i",
            "k",
            "nested/test_nested",
            "invented_31",
            "invented_4",
        ):
            support.put(
                self.root,
                f"{FOLDER}/test_{name}.py",
                "import pytest\n"
                "@pytest.mark.parametrize('value', ['alpha', 'beta'])\n"
                "def test_one(value):\n    assert value\n",
            )
        self.write_table({})

    def table_path(self) -> Path:
        return self.root / "scripts" / TABLE

    def write_table(self, modules: dict[str, int], /, **replacements: object) -> None:
        payload: dict[str, object] = {
            "format": 1,
            "parts": COUNT,
            "inputs": [],
            "modules": modules,
        }
        payload.update(replacements)
        self.table_path().write_text(json.dumps(payload) + "\n", encoding="utf-8")

    def write_raw_table(self, text: str) -> None:
        self.table_path().write_text(text, encoding="utf-8")

    def collect_part(self, part: str = "1") -> subprocess.CompletedProcess[str]:
        return manifests.collect(self.root, (FOLDER, "-p", PLUGIN, OPTION, part))

    def test_sha256_posix_module_paths_assign_all_cases_together(self) -> None:
        whole = collect(self.root)
        self.assertEqual(len(whole), 22)
        parts = [
            collect(self.root, "-p", PLUGIN, OPTION, str(part))
            for part in range(1, COUNT + 1)
        ]
        assert_partition(whole, parts)
        for part, actual in enumerate(parts, 1):
            self.assertEqual(
                actual, [t for t in whole if oracle(t.split("::")[0], COUNT) == part]
            )

    def test_loaded_plugin_without_option_preserves_collection(self) -> None:
        self.assertEqual(collect(self.root, "-p", PLUGIN), collect(self.root))

    def test_each_refused_command_line_names_its_own_reason(self) -> None:
        (self.root / "empty").mkdir()
        both = (OPTION, "1", "--custodian-part", "1")
        for folder, args, detail in (
            (FOLDER, (OPTION, str(COUNT + 1)), "invalid choice"),
            (FOLDER, (OPTION, "0"), "invalid choice"),
            (FOLDER, (OPTION, ""), "invalid choice"),
            (FOLDER, (OPTION,), "expected one argument"),
            ("empty", (OPTION, "1"), "product part 1 selected no tests"),
            (FOLDER, both, "only one part option may be given"),
        ):
            with self.subTest(args=args):
                proc = manifests.collect(self.root, (folder, "-p", PLUGIN, *args))
                self.assertEqual(proc.returncode, 4, proc.stdout + proc.stderr)
                self.assertIn(detail, proc.stderr)

    def test_failed_collection_is_refused_and_never_read_as_empty(self) -> None:
        self.assertGreater(len(collect(self.root, "-p", PLUGIN, OPTION, "2")), 0)
        with self.assertRaisesRegex(AssertionError, "collection exit 4"):
            collect(self.root, "-p", PLUGIN, OPTION, str(COUNT + 1))

    def test_excluded_items_are_deselected_and_never_skipped(self) -> None:
        proc = manifests.collect(self.root, (FOLDER, "-p", PLUGIN, OPTION, "1"))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("deselected", proc.stdout)
        self.assertNotIn("skipped", proc.stdout)

    def test_module_absent_from_the_table_runs_in_its_sha256_part(self) -> None:
        whole = collect(self.root)
        modules = sorted({node.split("::", 1)[0] for node in whole})
        by_part: dict[int, list[str]] = {}
        for module in modules:
            by_part.setdefault(plugin.module_part(module, COUNT), []).append(module)
        shared = sorted(part for part, group in by_part.items() if len(group) >= 2)[0]
        named, left_out = sorted(by_part[shared])[:2]
        named_part = shared % COUNT + 1
        table = {
            module: plugin.module_part(module, COUNT)
            for module in modules
            if module != left_out
        }
        table[named] = named_part
        if shared not in table.values():
            donor = sorted(
                module
                for module, part in table.items()
                if part == named_part and module != named
            )[0]
            table[donor] = shared
        self.assertEqual(
            plugin._table_part(left_out, table, COUNT), oracle(left_out, COUNT)
        )
        self.write_table(table)
        parts = [
            collect(self.root, "-p", PLUGIN, OPTION, str(part))
            for part in range(1, COUNT + 1)
        ]
        assert_partition(whole, parts)
        named_ids = [node for node in whole if node.startswith(named + "::")]
        self.assertEqual(
            [node for node in parts[named_part - 1] if node.startswith(named + "::")],
            named_ids,
        )
        left_ids = [node for node in whole if node.startswith(left_out + "::")]
        fallback = plugin.module_part(left_out, COUNT)
        self.assertEqual(
            [node for node in parts[fallback - 1] if node.startswith(left_out + "::")],
            left_ids,
        )

    def test_new_module_the_table_lacks_runs_exactly_once(self) -> None:
        whole = collect(self.root)
        modules = {
            module: plugin.module_part(module, COUNT)
            for module in {node.split("::", 1)[0] for node in whole}
        }
        self.write_table(modules)
        support.put(
            self.root,
            f"{FOLDER}/test_invented_absent.py",
            "def test_one():\n    assert True\n",
        )
        whole = collect(self.root)
        parts = [
            collect(self.root, "-p", PLUGIN, OPTION, str(part))
            for part in range(1, COUNT + 1)
        ]
        assert_partition(whole, parts)
        invented = [
            node
            for node in whole
            if node.startswith(f"{FOLDER}/test_invented_absent.py::")
        ]
        self.assertEqual(len(invented), 1)
        found = [
            node
            for part in parts
            for node in part
            if node.startswith(f"{FOLDER}/test_invented_absent.py::")
        ]
        self.assertEqual(found, invented)

    def assert_loader_refusal(self, message: str) -> None:
        proc = self.collect_part()
        self.assertEqual(proc.returncode, 4, proc.stdout + proc.stderr)
        self.assertIn(message, proc.stderr)
        if hasattr(plugin, "load_product_modules") and hasattr(
            plugin, "_product_table_file"
        ):
            with patch.object(
                plugin, "_product_table_file", return_value=self.table_path()
            ):
                with self.assertRaises(UsageError) as caught:
                    plugin.load_product_modules()
            self.assertEqual(str(caught.exception), message)

    def test_missing_table_is_a_usage_error(self) -> None:
        self.table_path().unlink()
        proc = self.collect_part()
        self.assertEqual(proc.returncode, 4, proc.stdout + proc.stderr)
        self.assertIn(f"{TABLE} is missing", proc.stderr)

    def test_table_that_is_not_json_is_a_usage_error(self) -> None:
        self.write_raw_table("{")
        proc = self.collect_part()
        self.assertEqual(proc.returncode, 4, proc.stdout + proc.stderr)
        self.assertIn(f"{TABLE} is not valid JSON", proc.stderr)

    def test_repeated_keys_are_refused(self) -> None:
        self.write_raw_table(
            f'{{"format":1,"format":1,"parts":{COUNT},"inputs":[],"modules":{{}}}}'
        )
        self.assert_loader_refusal(f"{TABLE} has a repeated key")

    def test_table_with_the_wrong_shape_is_a_usage_error(self) -> None:
        self.write_table({}, extra=True)
        self.assert_loader_refusal(f"{TABLE} does not have the required shape")

    def test_table_format_other_than_one_is_a_usage_error(self) -> None:
        self.write_table({}, format=2)
        self.assert_loader_refusal(f"{TABLE} format is not 1")

    def test_table_part_count_other_than_the_plugin_is_a_usage_error(self) -> None:
        self.write_table({}, parts=COUNT + 1)
        self.assert_loader_refusal(
            f"{TABLE} parts does not equal the product part count"
        )

    def test_boolean_part_is_not_an_integer(self) -> None:
        self.write_raw_table(
            json.dumps(
                {
                    "format": 1,
                    "parts": COUNT,
                    "inputs": [],
                    "modules": {f"{FOLDER}/test_a.py": True},
                }
            )
        )
        self.assert_loader_refusal(f"{TABLE} names a part that is not an integer")

    def test_part_outside_the_table_count_is_a_usage_error(self) -> None:
        self.write_table({f"{FOLDER}/test_a.py": 0})
        self.assert_loader_refusal(f"{TABLE} names a part outside 1 to its part count")

    def test_module_outside_product_tests_is_a_usage_error(self) -> None:
        self.write_table({"other/test_a.py": 1})
        self.assert_loader_refusal(f"{TABLE} names a module outside product/tests/")

    def test_module_that_does_not_end_with_py_is_a_usage_error(self) -> None:
        self.write_table({f"{FOLDER}/test_a.txt": 1})
        self.assert_loader_refusal(f"{TABLE} names a module that does not end with .py")

    def test_empty_table_part_selects_no_tests(self) -> None:
        modules = {
            path.relative_to(self.root).as_posix(): 1
            for path in (self.root / FOLDER).rglob("test_*.py")
        }
        for path in list(modules):
            if path.endswith("test_b.py"):
                modules[path] = 2
        self.write_table(modules)
        proc = self.collect_part("3")
        self.assertEqual(proc.returncode, 4, proc.stdout + proc.stderr)
        self.assertIn("product part 3 selected no tests", proc.stderr)
