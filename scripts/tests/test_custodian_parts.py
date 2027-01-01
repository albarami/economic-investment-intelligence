"""Prove the custodian split preserves every test and reports deselection."""

from __future__ import annotations

import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable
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
OPTION = "--custodian-part"
COUNT = manifests.CUSTODIAN_COUNT
PART_NAMES = tuple(f"python-custodian-{part}" for part in range(1, COUNT + 1))


class CustodianManifest(unittest.TestCase):
    def test_real_collection_is_an_exact_partition(self) -> None:
        suites = [suite for suite in run_tests.SUITES if suite.name in PART_NAMES]
        self.assertEqual(tuple(suite.name for suite in suites), PART_NAMES)
        self.assertEqual(tuple(suite.timeout for suite in suites), (3600,) * COUNT)
        whole = manifests.nodeids(manifests.collect(support.ROOT, ("custodian/tests",)))
        parts = [
            manifests.nodeids(manifests.collect(support.ROOT, suite.args))
            for suite in suites
        ]
        manifests.assert_partition(whole, parts)
        manifests.assert_modules_collected(
            whole,
            [
                path.relative_to(support.ROOT).as_posix()
                for pattern in ("test_*.py", "*_test.py")
                for path in (support.ROOT / "custodian/tests").rglob(pattern)
            ],
        )

    def test_custodian_part_count_is_ten(self) -> None:
        self.assertEqual(plugin.PART_COUNTS["custodian"], COUNT)
        names = tuple(
            suite.name
            for suite in run_tests.SUITES
            if suite.name.startswith("python-custodian-")
        )
        expected = tuple(f"python-custodian-{part}" for part in range(1, COUNT + 1))
        self.assertEqual(names, expected)
        rows = [suite for suite in run_tests.SUITES if suite.name in expected]
        self.assertEqual(tuple(suite.timeout for suite in rows), (3600,) * COUNT)
        self.assertEqual(tuple(suite.hosted_timeout for suite in rows), (2400,) * COUNT)
        workflow = (support.ROOT / ".github/workflows/ci.yml").read_text(
            encoding="utf-8"
        )
        for name in expected:
            self.assertIn(f"\n          - {name}\n", workflow)

    def test_custodian_count_agrees_in_all_five_places(self) -> None:
        import yaml

        runner = tuple(
            suite.name
            for suite in run_tests.SUITES
            if suite.name.startswith("python-custodian-")
        )
        workflow = yaml.safe_load(
            (support.ROOT / ".github/workflows/ci.yml").read_text()
        )
        matrix = tuple(
            name
            for name in workflow["jobs"]["suite"]["strategy"]["matrix"]["suite"]
            if name.startswith("python-custodian-")
        )
        table = json.loads((support.SCRIPTS / "custodian_part_table.json").read_text())
        document = (support.ROOT / "docs/12_TESTING_AND_QUALITY.md").read_text()
        sentence = re.search(
            r"Its (\w+) named custodian parts, `python-custodian-1` through "
            r"`python-custodian-(\d+)`",
            document,
        )
        self.assertIsNotNone(sentence, "document 12 custodian part sentence missing")
        assert sentence is not None
        self.assertEqual(runner, PART_NAMES)
        self.assertEqual(plugin.PART_COUNTS["custodian"], COUNT)
        self.assertEqual(table["parts"], COUNT)
        self.assertEqual(matrix, PART_NAMES)
        self.assertEqual(sentence.groups(), ("ten", str(COUNT)))

    def test_required_check_refuses_each_missing_custodian_suite(self) -> None:
        import ci_aggregate

        workflow = (support.ROOT / ".github/workflows/ci.yml").read_text()
        good = json.dumps(
            {"suite": {"result": "success"}, "web-spikes": {"result": "success"}}
        )
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "ci.yml"
            for name in PART_NAMES:
                with self.subTest(name=name):
                    path.write_text(workflow.replace(f"          - {name}\n", ""))
                    out = io.StringIO()
                    status = ci_aggregate.main([str(path), good], out)
                    self.assertEqual(status, 1)
                    self.assertEqual(
                        out.getvalue(), f"FAIL matrix-missing: {name}\nRESULT: FAILED\n"
                    )

    def test_real_collection_matches_the_committed_table(self) -> None:
        table_path = support.ROOT / "scripts" / "custodian_part_table.json"
        self.assertTrue(table_path.is_file(), "custodian_part_table.json is missing")
        table = json.loads(table_path.read_text(encoding="utf-8"))
        count = plugin.PART_COUNTS["custodian"]
        self.assertEqual(table["parts"], count)
        self.assertEqual(table["format"], 1)
        modules = table["modules"]
        self.assertIsInstance(modules, dict)
        whole = manifests.nodeids(manifests.collect(support.ROOT, ("custodian/tests",)))
        parts = [
            manifests.nodeids(
                manifests.collect(
                    support.ROOT,
                    ("custodian/tests", "-p", PLUGIN, OPTION, str(part)),
                )
            )
            for part in range(1, count + 1)
        ]
        manifests.assert_partition(whole, parts, count=count)
        located: dict[str, int] = {}
        for part_number, selected in enumerate(parts, 1):
            for node in selected:
                located[node.split("::", 1)[0]] = part_number
        for module, part_number in located.items():
            if module in modules:
                self.assertEqual(part_number, modules[module], module)
            else:
                self.assertEqual(part_number, plugin.module_part(module, count), module)

    def test_N2_duration_evidence_reproduces_the_committed_table(self) -> None:
        table = json.loads((support.SCRIPTS / "custodian_part_table.json").read_text())
        evidence = json.loads(
            (support.SCRIPTS / "custodian_part_durations.json").read_text()
        )
        self.assertEqual(evidence["inputs"], table["inputs"])
        times = {
            module: Decimal(seconds) for module, seconds in evidence["seconds"].items()
        }
        self.assertEqual(generator.assign_parts(times, COUNT), table["modules"])
        self.assertEqual(set(times), set(table["modules"]))

    def test_committed_table_states_ten_nonempty_parts(self) -> None:
        table_path = support.ROOT / "scripts" / "custodian_part_table.json"
        self.assertTrue(table_path.is_file(), "custodian_part_table.json is missing")
        table = json.loads(table_path.read_text(encoding="utf-8"))
        custodian_rows = [
            suite
            for suite in run_tests.SUITES
            if suite.name.startswith("python-custodian-")
        ]
        self.assertEqual(table["parts"], plugin.PART_COUNTS["custodian"])
        self.assertEqual(table["parts"], len(custodian_rows))
        self.assertEqual(table["parts"], COUNT)
        held = {part: 0 for part in range(1, COUNT + 1)}
        for part_number in table["modules"].values():
            self.assertIn(part_number, held)
            held[part_number] += 1
        for part_number, count in held.items():
            self.assertGreater(count, 0, part_number)

    def test_planted_uncollected_test_file_is_refused(self) -> None:
        modules = [node.split("::", 1)[0] for node in IDS]
        manifests.assert_modules_collected(IDS, modules)
        modules.append("custodian/tests/test_uncollected.py")
        with self.assertRaisesRegex(
            AssertionError, "custodian collection differs from test files"
        ):
            manifests.assert_modules_collected(IDS, modules)

    def test_planted_part_function_drops_a_module(self) -> None:
        def dropped(module: str, part: int) -> bool:
            return module != "custodian/tests/test_a.py" and assigned(module, part)

        with self.assertRaisesRegex(AssertionError, "do not cover"):
            manifests.assert_partition(IDS, partition(dropped))

    def test_planted_part_function_duplicates_a_module(self) -> None:
        def duplicated(module: str, part: int) -> bool:
            return module == "custodian/tests/test_a.py" or assigned(module, part)

        with self.assertRaisesRegex(AssertionError, "overlap"):
            manifests.assert_partition(IDS, partition(duplicated))

    def test_planted_duplicate_id_fails_the_count_check(self) -> None:
        parts = partition(assigned)
        parts[0].append(parts[0][0])
        with self.assertRaisesRegex(AssertionError, "counts do not add up"):
            manifests.assert_partition(IDS, parts)

    def test_planted_empty_part_is_refused(self) -> None:
        with self.assertRaisesRegex(AssertionError, "nonempty"):
            manifests.assert_partition(IDS, (IDS, *([] for _ in range(COUNT - 1))))

    def test_planted_off_by_one_part_count_is_refused(self) -> None:
        fewer = partition(assigned)
        fewer[-2].extend(fewer.pop())
        more = partition(assigned)
        more.append([more[0].pop()])
        for parts in (fewer, more):
            with (
                self.subTest(count=len(parts)),
                self.assertRaisesRegex(AssertionError, "all ten custodian parts"),
            ):
                manifests.assert_partition(IDS, parts)

    @given(st.integers(min_value=2, max_value=20))
    def test_module_cases_cannot_be_split_between_parts(self, count: int) -> None:
        parts = partition(assigned)
        extra = [f"custodian/tests/test_a.py::test_case_{i}" for i in range(count)]
        parts[0].extend(extra)
        whole = [*IDS, *extra]
        manifests.assert_partition(whole, parts)
        parts[1].append(parts[0].pop())
        with self.assertRaisesRegex(AssertionError, "module belongs to multiple parts"):
            manifests.assert_partition(whole, parts)


IDS = [
    f"custodian/tests/test_{name}.py::test_one"
    for name in ("a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k")
]


def assigned(module: str, part: int) -> bool:
    assignments = {
        "test_a.py": 1,
        "test_b.py": 2,
        "test_c.py": 3,
        "test_d.py": 1,
        "test_e.py": 4,
        "test_f.py": 5,
        "test_g.py": 6,
        "test_h.py": 7,
        "test_i.py": 8,
        "test_j.py": 9,
        "test_k.py": 10,
    }
    return assignments[module.rsplit("/", 1)[-1]] == part


def partition(select: Callable[[str, int], bool]) -> list[list[str]]:
    return [
        [test for test in IDS if select(test.split("::")[0], part)]
        for part in range(1, COUNT + 1)
    ]


class CustodianPlugin(unittest.TestCase):
    def setUp(self) -> None:
        plugin = support.ROOT / "scripts" / f"{PLUGIN}.py"
        self.assertTrue(plugin.is_file(), "the custodian partition plugin is missing")
        tmp = tempfile.TemporaryDirectory(prefix="eii-custodian-part-")
        self.addCleanup(tmp.cleanup)
        self.root = support.fixture_root(Path(tmp.name))
        shutil.copy2(plugin, self.root / "scripts" / plugin.name)
        for name in (
            "a",
            "b",
            "c",
            "fill_15",
            "nested/test_nested",
            "extra_0",
            "fill_22",
            "fill_8",
            "new_13",
            "new_2",
            "new_1",
            "new_15",
        ):
            support.put(
                self.root,
                f"custodian/tests/test_{name}.py",
                "import pytest\n"
                "@pytest.mark.parametrize('value', ['alpha', 'beta'])\n"
                "def test_one(value):\n    assert value\n",
            )
        self.write_table({})

    def table_path(self) -> Path:
        return self.root / "scripts" / "custodian_part_table.json"

    def write_table(self, modules: dict[str, int], /, **replacements: object) -> None:
        """Write an invented table beside the copied plugin."""
        payload: dict[str, object] = {
            "format": 1,
            "parts": plugin.PART_COUNTS["custodian"],
            "inputs": [],
            "modules": modules,
        }
        payload.update(replacements)
        self.table_path().write_text(json.dumps(payload) + "\n", encoding="utf-8")

    def write_raw_table(self, text: str) -> None:
        self.table_path().write_text(text, encoding="utf-8")

    def collect_part(self, part: str = "1") -> subprocess.CompletedProcess[str]:
        return manifests.collect(
            self.root, ("custodian/tests", "-p", PLUGIN, OPTION, part)
        )

    def collect(self, *args: str) -> list[str]:
        return manifests.nodeids(
            manifests.collect(self.root, ("custodian/tests", *args))
        )

    def test_sha256_posix_module_paths_assign_all_cases_together(self) -> None:
        whole = self.collect()
        self.assertEqual(len(whole), 24)
        parts = [
            self.collect("-p", PLUGIN, OPTION, str(part))
            for part in range(1, COUNT + 1)
        ]
        manifests.assert_partition(whole, parts)
        for part, actual in enumerate(parts, 1):
            expected = [
                test
                for test in whole
                if int(
                    hashlib.sha256(test.split("::")[0].encode("utf-8")).hexdigest(), 16
                )
                % COUNT
                == part - 1
            ]
            self.assertEqual(actual, expected)

    def test_loaded_plugin_without_option_preserves_collection(self) -> None:
        self.assertEqual(self.collect("-p", PLUGIN), self.collect())

    def test_new_module_fallback_uses_ten_parts(self) -> None:
        module = "custodian/tests/test_new_module.py"
        expected = (
            int.from_bytes(hashlib.sha256(module.encode()).digest(), "big") % COUNT + 1
        )
        self.assertEqual(plugin.custodian_part(module, {}), expected)

    def test_unknown_or_missing_part_is_a_usage_error(self) -> None:
        for args, detail in (
            ((OPTION, str(COUNT + 1)), "invalid choice"),
            ((OPTION, "0"), "invalid choice"),
            ((OPTION, ""), "invalid choice"),
            ((OPTION,), "expected one argument"),
        ):
            with self.subTest(args=args):
                proc = manifests.collect(
                    self.root, ("custodian/tests", "-p", PLUGIN, *args)
                )
                self.assertEqual(proc.returncode, 4, proc.stdout + proc.stderr)
                self.assertIn(OPTION, proc.stderr)
                self.assertIn(detail, proc.stderr)

    def test_part_option_on_empty_folder_is_a_usage_error(self) -> None:
        (self.root / "empty").mkdir()
        proc = manifests.collect(self.root, ("empty", "-p", PLUGIN, OPTION, "1"))
        self.assertEqual(proc.returncode, 4, proc.stdout + proc.stderr)
        self.assertIn("custodian part 1 selected no tests", proc.stderr)

    def test_excluded_items_are_deselected_and_never_skipped(self) -> None:
        proc = manifests.collect(
            self.root, ("custodian/tests", "-p", PLUGIN, OPTION, "1")
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("deselected", proc.stdout)
        self.assertNotIn("skipped", proc.stdout)

    def test_N8_executed_part_passes_and_deselects_without_skips(self) -> None:
        modules = {
            path.relative_to(self.root).as_posix(): 2
            for path in (self.root / "custodian/tests").rglob("test_*.py")
        }
        modules.update({"custodian/tests/test_a.py": 1, "custodian/tests/test_b.py": 1})
        self.write_table(modules)
        proc = manifests.collect(
            self.root,
            ("custodian/tests", "-p", PLUGIN, OPTION, "1"),
            collect_only=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout, r"\b4 passed, 20 deselected\b")
        self.assertNotIn("skipped", proc.stdout)

    def assert_loader_refusal(self, message: str) -> None:
        with patch.object(plugin, "_table_file", return_value=self.table_path()):
            with self.assertRaises(UsageError) as caught:
                plugin.load_custodian_modules()
        self.assertEqual(str(caught.exception), message)

    def test_N1_repeated_keys_are_refused_at_every_object_level(self) -> None:
        documents = (
            '{"format":1,"format":1,"parts":7,"inputs":[],"modules":{}}',
            '{"format":1,"parts":7,"inputs":[{"name":"x","name":"y","sha256":"s"}],"modules":{}}',
            '{"format":1,"parts":7,"inputs":[],"modules":{"custodian/tests/test_a.py":1,"custodian/tests/test_a.py":2}}',
        )
        for document in documents:
            with self.subTest(document=document):
                self.write_raw_table(document)
                self.assert_loader_refusal(
                    "custodian_part_table.json has a repeated key"
                )

    def test_N9_read_and_encoding_failures_refuse_exactly(self) -> None:
        with patch.object(
            Path, "read_text", side_effect=OSError("invented read failure")
        ):
            self.assert_loader_refusal("custodian_part_table.json is not valid JSON")
        self.table_path().write_bytes(b"\xff")
        self.assert_loader_refusal("custodian_part_table.json is not valid JSON")

    def test_N9_nested_shape_and_type_refusals(self) -> None:
        changes: tuple[dict[str, object], ...] = (
            {"inputs": {}},
            {"modules": []},
            {"inputs": [None]},
            {"inputs": [{"name": "x"}]},
            {"inputs": [{"name": "x", "sha256": "s", "extra": True}]},
            {"inputs": [{"name": 1, "sha256": "s"}]},
            {"inputs": [{"name": "x", "sha256": 1}]},
        )
        for change in changes:
            with self.subTest(change=change):
                self.write_table({}, **change)
                self.assert_loader_refusal(
                    "custodian_part_table.json does not have the required shape"
                )
        self.write_raw_table("[]")
        self.assert_loader_refusal(
            "custodian_part_table.json does not have the required shape"
        )

    def test_N9_path_component_refusals(self) -> None:
        for module in (
            "custodian/tests//test_a.py",
            "custodian/tests/./test_a.py",
            "custodian/tests/../test_a.py",
        ):
            with self.subTest(module=module):
                self.write_table({module: 1})
                self.assert_loader_refusal(
                    "custodian_part_table.json names a module outside custodian/tests/"
                )

    def test_N9_upper_part_and_boolean_metadata_refusals(self) -> None:
        self.write_table(
            {"custodian/tests/test_a.py": plugin.PART_COUNTS["custodian"] + 1}
        )
        self.assert_loader_refusal(
            "custodian_part_table.json names a part outside 1 to its part count"
        )
        self.write_table({}, format=True)
        self.assert_loader_refusal("custodian_part_table.json format is not 1")
        self.write_table({}, parts=True)
        self.assert_loader_refusal(
            "custodian_part_table.json parts does not equal the custodian part count"
        )

    def test_N4_N5_oracle_reads_once_per_operation_and_observes_replacement(
        self,
    ) -> None:
        module = "custodian/tests/test_a.py"
        self.write_table({module: 1})
        with (
            patch.object(plugin, "_table_file", return_value=self.table_path()),
            patch.object(
                self.table_path().__class__,
                "read_text",
                autospec=True,
                side_effect=lambda path, **kwargs: path.read_bytes().decode("utf-8"),
            ) as read,
        ):
            assigned = plugin.load_custodian_modules()
            for _ in range(3):
                self.assertEqual(plugin.custodian_part(module, assigned), 1)
                self.assertEqual(
                    plugin.custodian_part("custodian/tests/test_absent.py", assigned),
                    plugin.module_part("custodian/tests/test_absent.py"),
                )
            self.assertEqual(read.call_count, 1)
            self.write_table({module: 2})
            self.assertEqual(plugin.custodian_part(module), 2)
            self.assertEqual(read.call_count, 2)

    def test_module_absent_from_the_table_runs_in_its_sha256_part(self) -> None:
        count = plugin.PART_COUNTS["custodian"]
        whole = self.collect()
        modules = sorted({node.split("::", 1)[0] for node in whole})
        by_part: dict[int, list[str]] = {}
        for module in modules:
            by_part.setdefault(plugin.module_part(module, count), []).append(module)
        shared = sorted(part for part, group in by_part.items() if len(group) >= 2)[0]
        named, left_out = sorted(by_part[shared])[:2]
        named_part = shared % count + 1
        table = {
            module: plugin.module_part(module, count)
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
            self.collect("-p", PLUGIN, OPTION, str(part))
            for part in range(1, count + 1)
        ]
        manifests.assert_partition(whole, parts, count=count)
        named_ids = [node for node in whole if node.startswith(named + "::")]
        self.assertEqual(
            [node for node in parts[named_part - 1] if node.startswith(named + "::")],
            named_ids,
        )
        left_ids = [node for node in whole if node.startswith(left_out + "::")]
        fallback = plugin.module_part(left_out, count)
        self.assertEqual(
            [node for node in parts[fallback - 1] if node.startswith(left_out + "::")],
            left_ids,
        )

    def assert_table_refusal(self, message: str) -> None:
        proc = self.collect_part()
        self.assertEqual(proc.returncode, 4, proc.stdout + proc.stderr)
        self.assertIn(message, proc.stderr)

    def test_missing_table_is_a_usage_error(self) -> None:
        self.table_path().unlink()
        self.assert_table_refusal("custodian_part_table.json is missing")

    def test_table_that_is_not_json_is_a_usage_error(self) -> None:
        self.write_raw_table("{")
        self.assert_table_refusal("custodian_part_table.json is not valid JSON")

    def test_table_with_the_wrong_shape_is_a_usage_error(self) -> None:
        self.write_table({}, extra=True)
        self.assert_table_refusal(
            "custodian_part_table.json does not have the required shape"
        )

    def test_table_format_other_than_one_is_a_usage_error(self) -> None:
        self.write_table({}, format=2)
        self.assert_table_refusal("custodian_part_table.json format is not 1")

    def test_table_part_count_other_than_the_plugin_is_a_usage_error(self) -> None:
        self.write_table({}, parts=plugin.PART_COUNTS["custodian"] + 1)
        self.assert_table_refusal(
            "custodian_part_table.json parts does not equal the custodian part count"
        )

    def test_boolean_part_is_not_an_integer(self) -> None:
        self.write_raw_table(
            json.dumps(
                {
                    "format": 1,
                    "parts": plugin.PART_COUNTS["custodian"],
                    "inputs": [],
                    "modules": {"custodian/tests/test_a.py": True},
                }
            )
        )
        self.assert_table_refusal(
            "custodian_part_table.json names a part that is not an integer"
        )

    def test_part_outside_the_table_count_is_a_usage_error(self) -> None:
        self.write_table({"custodian/tests/test_a.py": 0})
        self.assert_table_refusal(
            "custodian_part_table.json names a part outside 1 to its part count"
        )

    def test_module_outside_custodian_tests_is_a_usage_error(self) -> None:
        self.write_table({"other/test_a.py": 1})
        self.assert_table_refusal(
            "custodian_part_table.json names a module outside custodian/tests/"
        )

    def test_module_that_does_not_end_with_py_is_a_usage_error(self) -> None:
        self.write_table({"custodian/tests/test_a.txt": 1})
        self.assert_table_refusal(
            "custodian_part_table.json names a module that does not end with .py"
        )
