"""Prove that the two web parts hold every Node test file exactly once."""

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
PART_NAMES = ("web-checks-1", "web-checks-2")
FOLDERS = (
    "scripts/tests/",
    "spikes/glyphs/tests/",
    "spikes/performance/tests/",
    "tests/credit-place/",
)
# These two run in no suite, as before the division (decision 0213).
IN_NO_SUITE = [
    "tests/node/opening-server.node-test.mjs",
    "tests/node/question-lab.node-test.mjs",
]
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
        whole, [selected(web, part) for part in parts], suite="web-checks", count=2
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
            [("node", "web", bound, 1942, None)] * 2,
        )
        self.assertEqual(flags(script_words()), bound)

    def test_workflow_holds_both_names_once_in_table_order(self) -> None:
        names = matrix_names(ci_support.WORKFLOW_DIR)
        self.assertEqual(
            tuple(name for name in names if name.startswith("web-checks")), PART_NAMES
        )

    def test_no_other_folder_holds_a_test_file(self) -> None:
        others = [name for name in node_tests(WEB) if not name.startswith(FOLDERS)]
        self.assertEqual(others, IN_NO_SUITE)


class InventedFolder(unittest.TestCase):
    """An invented web folder with one new file in each of the four folders."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="eii-web-part-")
        self.addCleanup(tmp.cleanup)
        self.web = Path(tmp.name)
        for folder in FOLDERS:
            support.put(self.web, folder + "new.node-test.mjs", "")
        self.globs = [folder + "*.node-test.mjs" for folder in FOLDERS]
        self.one, self.two = self.globs[:1], self.globs[1:]
        # The clean control: each refusal below changes one input of this call.
        assert_parts(self.web, (self.one, self.two), self.globs)

    def test_a_new_file_falls_into_one_part_of_the_real_rows(self) -> None:
        assert_parts(self.web, [suite.args for suite in web_rows()], script_words())

    def test_a_file_that_no_part_selects_is_refused(self) -> None:
        with self.assertRaisesRegex(
            AssertionError, "web-checks parts do not cover the whole collection"
        ):
            assert_parts(self.web, (self.one, self.two[1:]), self.globs)

    def test_a_file_that_both_parts_select_is_refused(self) -> None:
        with self.assertRaisesRegex(AssertionError, "web-checks parts overlap"):
            assert_parts(self.web, (self.one, [*self.two, *self.one]), self.globs)

    def test_a_part_without_a_file_is_refused(self) -> None:
        (self.web / FOLDERS[0] / "new.node-test.mjs").unlink()
        with self.assertRaisesRegex(
            AssertionError, "both web-checks parts must be nonempty"
        ):
            assert_parts(self.web, (self.one, self.two), self.globs)

    def test_a_file_that_no_word_reaches_is_refused(self) -> None:
        support.put(self.web, FOLDERS[0] + "deeper/new.node-test.mjs", "")
        with self.assertRaisesRegex(
            AssertionError, "web-checks collection differs from test files"
        ):
            assert_parts(self.web, (self.one, self.two), self.globs)
