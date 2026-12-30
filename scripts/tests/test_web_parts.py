"""Prove that the three web parts hold every Node test file exactly once."""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path

import ci_support
import custodian_part_support as manifests
import runner_support as support
from test_ci_shards import matrix_names

sys.path.insert(0, str(support.SCRIPTS))

import run_tests

WEB = support.ROOT / "web"
PART_NAMES = ("web-checks-1", "web-checks-2", "web-checks-3")
OPENING = "scripts/tests/opening-browser.node-test.mjs"
CONTRACT = "scripts/tests/opening-browser-contract.node-test.mjs"
FOLDERS = (
    "scripts/tests/",
    "spikes/glyphs/tests/",
    "spikes/performance/tests/",
    "tests/credit-place/",
    "tests/node/",
)
# Node's test runner expands its words with this glob and this exclusion.
GLOB = (
    "JSON.stringify(require('node:fs').globSync(process.argv.slice(1),"
    " { exclude: (name) => name === 'node_modules' }))"
)


def web_rows() -> list[run_tests.Suite]:
    return [suite for suite in run_tests.SUITES if suite.kind == "node"]


def script_words() -> list[str]:
    """Return the words of ``npm run test:checks`` after ``node --test``."""
    package = json.loads((WEB / "package.json").read_text(encoding="utf-8"))
    return shlex.split(package["scripts"]["test:checks"])[2:]


def flags(words: Sequence[str]) -> list[str]:
    return [word for word in words if word.startswith("-")]


def selected(web: Path, words: Sequence[str]) -> list[str]:
    """List the files that WORDS select in WEB; Node lists them and runs none."""
    globs = [word for word in words if not word.startswith("-")]
    listed = subprocess.run(
        ["node", "--print", GLOB, *globs],
        cwd=web,
        env=support.parent_env(),
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return [str(name) for name in json.loads(listed.stdout)]


def node_tests(web: Path) -> list[str]:
    """List every ``*.node-test.mjs`` file of WEB outside ``node_modules``."""
    return sorted(
        path.relative_to(web).as_posix()
        for path in web.rglob("*.node-test.mjs")
        if "node_modules" not in path.parts
    )


def assert_parts(
    web: Path, parts: Sequence[Sequence[str]], script: Sequence[str]
) -> None:
    """Prove the parts disjoint and equal to the script's files and the folders'."""
    whole = selected(web, script)
    manifests.assert_partition(
        whole, [selected(web, part) for part in parts], suite="web-checks", count=3
    )
    manifests.assert_modules_collected(
        whole,
        [name for name in node_tests(web) if name.startswith(FOLDERS)],
        suite="web-checks",
    )


class WebParts(unittest.TestCase):
    def test_real_files_are_an_exact_partition(self) -> None:
        rows = web_rows()
        self.assertEqual(tuple(suite.name for suite in rows), PART_NAMES)
        assert_parts(WEB, [suite.args for suite in rows], script_words())

    def test_rows_differ_in_their_files_only(self) -> None:
        bound = ["--test-concurrency=2"]
        self.assertEqual(
            [
                (s.kind, s.cwd, flags(s.args), s.timeout, s.hosted_timeout)
                for s in web_rows()
            ],
            [("node", "web", bound, 1942, None)] * 3,
        )
        self.assertEqual(flags(script_words()), bound)

    def test_workflow_holds_both_names_once_in_table_order(self) -> None:
        names = matrix_names(ci_support.WORKFLOW_DIR)
        self.assertEqual(
            tuple(name for name in names if name.startswith("web-checks")), PART_NAMES
        )

    def test_no_other_folder_holds_a_test_file(self) -> None:
        others = [name for name in node_tests(WEB) if not name.startswith(FOLDERS)]
        self.assertEqual(others, [])

    def test_three_parts_partition_node_list_table_and_matrix(self) -> None:
        rows = web_rows()
        self.assertEqual(tuple(suite.name for suite in rows), PART_NAMES)
        names = [suite.name for suite in run_tests.SUITES]
        start = names.index("web-checks-1")
        self.assertEqual(tuple(names[start : start + 3]), PART_NAMES)
        self.assertEqual(names[start + 3], "web-unit")
        matrix = matrix_names(ci_support.WORKFLOW_DIR)
        self.assertEqual(
            tuple(name for name in matrix if name.startswith("web-checks")), PART_NAMES
        )
        listed = selected(WEB, script_words())
        parts = [selected(WEB, suite.args) for suite in rows]
        self.assertEqual(
            sorted(name for part in parts for name in part), sorted(listed)
        )
        self.assertEqual(len(listed), len(set(listed)))
        self.assertEqual(
            [(s.kind, s.cwd, flags(s.args), s.timeout, s.hosted_timeout) for s in rows],
            [("node", "web", ["--test-concurrency=2"], 1942, None)] * 3,
        )
        files = [
            tuple(word for word in suite.args if not word.startswith("-"))
            for suite in rows
        ]
        self.assertEqual(len(set(files)), 3)

    def test_third_part_is_the_opening_browser_run_alone(self) -> None:
        rows = {suite.name: suite for suite in web_rows()}
        self.assertIn("web-checks-3", rows)
        self.assertEqual(selected(WEB, rows["web-checks-3"].args), [OPENING])
        two = selected(WEB, rows["web-checks-2"].args)
        self.assertIn(CONTRACT, two)
        self.assertNotIn(OPENING, two)


class InventedFolder(unittest.TestCase):
    """An invented web folder with one new file in each of the five folders."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="eii-web-part-")
        self.addCleanup(tmp.cleanup)
        self.web = Path(tmp.name)
        for folder in FOLDERS:
            support.put(self.web, folder + "new.node-test.mjs", "")
        support.put(self.web, OPENING, "")
        self.globs = [folder + "*.node-test.mjs" for folder in FOLDERS]
        self.one, self.two, self.three = (
            self.globs[:1],
            self.globs[1:3],
            self.globs[3:],
        )
        # The clean control: each refusal below changes one input of this call.
        assert_parts(self.web, (self.one, self.two, self.three), self.globs)

    def _lists(self) -> tuple[list[str], list[list[str]]]:
        whole = selected(self.web, self.globs)
        parts = [selected(self.web, part) for part in (self.one, self.two, self.three)]
        return whole, parts

    def test_a_new_file_falls_into_one_part_of_the_real_rows(self) -> None:
        assert_parts(self.web, [suite.args for suite in web_rows()], script_words())

    def test_a_file_that_no_part_selects_is_refused(self) -> None:
        with self.assertRaisesRegex(
            AssertionError, "web-checks parts do not cover the whole collection"
        ):
            assert_parts(self.web, (self.one, self.two[1:], self.three), self.globs)

    def test_a_file_that_both_parts_select_is_refused(self) -> None:
        with self.assertRaisesRegex(AssertionError, "web-checks parts overlap"):
            assert_parts(
                self.web, (self.one, [*self.two, *self.one], self.three), self.globs
            )

    def test_a_part_without_a_file_is_refused(self) -> None:
        (self.web / FOLDERS[0] / "new.node-test.mjs").unlink()
        (self.web / OPENING).unlink()
        with self.assertRaisesRegex(
            AssertionError, "all three web-checks parts must be nonempty"
        ):
            assert_parts(self.web, (self.one, self.two, self.three), self.globs)

    def test_a_file_that_no_word_reaches_is_refused(self) -> None:
        support.put(self.web, FOLDERS[0] + "deeper/new.node-test.mjs", "")
        with self.assertRaisesRegex(
            AssertionError, "web-checks collection differs from test files"
        ):
            assert_parts(self.web, (self.one, self.two, self.three), self.globs)

    def test_a_lost_file_is_named_in_the_refusal(self) -> None:
        whole, parts = self._lists()
        lost = FOLDERS[1] + "new.node-test.mjs"
        parts[1] = [name for name in parts[1] if name != lost]
        with self.assertRaises(AssertionError) as raised:
            manifests.assert_partition(whole, parts, suite="web-checks", count=3)
        message = str(raised.exception)
        self.assertIn("web-checks parts do not cover the whole collection", message)
        self.assertIn(lost, message)

    def test_a_doubled_file_is_named_in_the_refusal(self) -> None:
        whole, parts = self._lists()
        doubled = FOLDERS[0] + "new.node-test.mjs"
        parts[1] = [*parts[1], doubled]
        with self.assertRaises(AssertionError) as raised:
            manifests.assert_partition(whole, parts, suite="web-checks", count=3)
        message = str(raised.exception)
        self.assertIn("web-checks parts overlap", message)
        self.assertIn(doubled, message)

    def test_two_lost_files_are_named_sorted(self) -> None:
        whole, parts = self._lists()
        first = FOLDERS[1] + "new.node-test.mjs"
        second = FOLDERS[3] + "new.node-test.mjs"
        parts[1] = [name for name in parts[1] if name != first]
        parts[2] = [name for name in parts[2] if name != second]
        with self.assertRaises(AssertionError) as raised:
            manifests.assert_partition(whole, parts, suite="web-checks", count=3)
        message = str(raised.exception)
        self.assertIn("web-checks parts do not cover the whole collection", message)
        self.assertIn(first, message)
        self.assertIn(second, message)
        self.assertLess(message.index(first), message.index(second))

    def test_two_doubled_files_are_named_sorted(self) -> None:
        whole, parts = self._lists()
        first = FOLDERS[0] + "new.node-test.mjs"
        second = OPENING
        parts[1] = [*parts[1], first, second]
        with self.assertRaises(AssertionError) as raised:
            manifests.assert_partition(whole, parts, suite="web-checks", count=3)
        message = str(raised.exception)
        self.assertIn("web-checks parts overlap", message)
        self.assertIn(first, message)
        self.assertIn(second, message)
        ordered = tuple(sorted((first, second)))
        self.assertLess(message.index(ordered[0]), message.index(ordered[1]))

    def test_an_empty_part_and_a_list_of_two_parts_are_refused(self) -> None:
        whole, parts = self._lists()
        with self.assertRaisesRegex(
            AssertionError, "all three web-checks parts must be nonempty"
        ):
            manifests.assert_partition(
                whole, (parts[0], [], parts[2]), suite="web-checks", count=3
            )
        with self.assertRaisesRegex(
            AssertionError, "all three web-checks parts must be nonempty"
        ):
            assert_parts(self.web, (self.one, [*self.two, *self.three]), self.globs)
        with self.assertRaisesRegex(
            AssertionError, "all three web-checks parts must be nonempty"
        ):
            assert_parts(
                self.web,
                (self.one, self.two, self.three[:1], self.three[1:]),
                self.globs,
            )
