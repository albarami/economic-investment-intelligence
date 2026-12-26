"""Prove the product split preserves every test and reports deselection."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import custodian_part_support as manifests
import runner_support as support
from hypothesis import given
from hypothesis import strategies as st
from pytest import UsageError

sys.path.insert(0, str(support.SCRIPTS))

import custodian_part_table as generator
import pytest_custodian_part as plugin
import run_tests

PLUGIN = "pytest_custodian_part"
OPTION = "--product-part"
FOLDER = "product/tests"
TABLE = "product_part_table.json"
PART_NAMES = tuple(f"python-product-{part}" for part in "1234")
COUNT = 4
A, B, C, D = (f"{FOLDER}/test_{name}.py::test_one" for name in "abcd")


def oracle(module: str, count: int) -> int:
    """Decision 0109 item 2, spelled independently of the plugin."""
    return int(hashlib.sha256(module.encode("utf-8")).hexdigest(), 16) % count + 1


def assert_partition(whole: Sequence[str], parts: Sequence[Sequence[str]]) -> None:
    manifests.assert_partition(whole, parts, suite="product", count=COUNT)


def collect(root: Path, *args: str) -> list[str]:
    return manifests.nodeids(
        manifests.collect(root, (FOLDER, *args)), prefix=FOLDER + "/"
    )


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
        manifests.assert_modules_collected(
            whole,
            [
                path.relative_to(support.ROOT).as_posix()
                for pattern in ("test_*.py", "*_test.py")
                for path in (support.ROOT / FOLDER).rglob(pattern)
            ],
            suite="product",
        )

    def test_product_part_count_is_four(self) -> None:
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
        evidence_path = support.SCRIPTS / "product_part_durations.json"
        self.assertTrue(table_path.is_file(), f"{TABLE} is missing")
        self.assertTrue(
            evidence_path.is_file(), "product_part_durations.json is missing"
        )
        table = json.loads(table_path.read_text())
        evidence = json.loads(evidence_path.read_text())
        self.assertEqual(evidence["inputs"], table["inputs"])
        times = {
            module: Decimal(seconds) for module, seconds in evidence["seconds"].items()
        }
        self.assertEqual(
            generator.assign_parts(times, table["parts"]), table["modules"]
        )
        self.assertEqual(set(times), set(table["modules"]))

    def test_committed_table_states_four_nonempty_parts(self) -> None:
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
        evidence_path = support.SCRIPTS / "product_part_durations.json"
        self.assertTrue(table_path.is_file(), f"{TABLE} is missing")
        self.assertTrue(
            evidence_path.is_file(), "product_part_durations.json is missing"
        )
        evidence = json.loads(evidence_path.read_text())
        table = json.loads(table_path.read_text())
        times = {
            module: Decimal(seconds) for module, seconds in evidence["seconds"].items()
        }
        totals = {part: Decimal(0) for part in range(1, COUNT + 1)}
        for module, part in table["modules"].items():
            totals[part] += times[module]
        largest_module = max(times.values())
        bound = largest_module + sum(times.values(), Decimal(0)) / COUNT
        self.assertLessEqual(max(totals.values()), bound)

    def test_each_planted_violation_is_refused_by_its_own_clause(self) -> None:
        assert_partition([A, B, C, D], [[A], [B], [C], [D]])
        again = A.replace("test_one", "test_two")
        extra = f"{FOLDER}/test_e.py::test_one"
        planted: tuple[tuple[str, list[str], list[list[str]]], ...] = (
            ("product parts overlap", [A, B, C, D], [[A, B], [B], [C], [D]]),
            (
                "product parts do not cover the whole",
                [A, B, C, D],
                [[A], [B], [C], [extra]],
            ),
            (
                "product parts do not cover the whole",
                [A, B, C],
                [[A], [B], [C], [D]],
            ),
            (
                "product part counts do not add up",
                [A, B, C, D],
                [[A, A], [B], [C], [D]],
            ),
            (
                "all four product parts must be nonempty",
                [A, B, C, D],
                [[A, B], [], [C], [D]],
            ),
            (
                "all four product parts must be nonempty",
                [A, B, C],
                [[A], [B], [C]],
            ),
            (
                "all four product parts must be nonempty",
                [A, B, C, D],
                [[A], [B], [C], [D], [extra]],
            ),
            (
                "product module belongs to multiple",
                [A, again, B, C],
                [[A], [again], [B], [C]],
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
        with self.assertRaisesRegex(AssertionError, "nonempty"):
            manifests.assert_partition(
                ids, (ids, [], [], []), suite="product", count=COUNT
            )

    @given(
        st.text(),
        st.sampled_from((("custodian", 7), ("product", 4), ("guards", 3))),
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
            plugin.PART_COUNTS, {"custodian": 7, "product": 4, "guards": 3}
        )


class ProductPlugin(unittest.TestCase):
    def setUp(self) -> None:
        plugin_path = support.ROOT / "scripts" / f"{PLUGIN}.py"
        self.assertTrue(plugin_path.is_file(), "the partition plugin is missing")
        tmp = tempfile.TemporaryDirectory(prefix="eii-product-part-")
        self.addCleanup(tmp.cleanup)
        self.root = support.fixture_root(Path(tmp.name))
        shutil.copy2(plugin_path, self.root / "scripts" / plugin_path.name)
        for name in ("a", "b", "c", "d", "e", "i", "nested/test_nested"):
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
        self.assertEqual(len(whole), 14)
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
            (FOLDER, (OPTION, "5"), "invalid choice"),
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
            collect(self.root, "-p", PLUGIN, OPTION, "5")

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
            '{"format":1,"format":1,"parts":4,"inputs":[],"modules":{}}'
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
