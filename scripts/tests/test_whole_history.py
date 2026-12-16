"""Exercise the data path check on invented histories with a clean secret scan."""

from __future__ import annotations

import io
import shutil
import unittest
from functools import partial
from pathlib import Path
from unittest.mock import patch

import ci_support as support

import ci_history_scan as history
import ci_plant_cases
import hooks_gitleaks

FIXTURE = support.ROOT / "product/tests/fixtures/fc_register/stand_in_register.json"
REGISTER = f"data/fc_register/{FIXTURE.name}"
TAGS = ("lightweight", "annotated")


class WholeHistory(unittest.TestCase):
    def _history(
        self, repo: Path, env: dict[str, str], shape: str, include: bool
    ) -> str:
        """Return the commit under test after leaving the requested refs in place."""
        git = partial(ci_plant_cases.git, repo, env)
        if shape != "head":
            git("switch", "-qc", "side")
        if shape == "merge":
            git("commit", "-q", "--allow-empty", "-m", "test: side parent")
            git("switch", "-q", "main")
            git("merge", "--no-ff", "--no-commit", "side")

        # Give every shape harmless paths close to the root data/ boundary.
        for directory in ("metadata", "data-extra", "nested/data"):
            (repo / directory).mkdir(parents=True)
            (repo / directory / "note").write_text("note\n", encoding="utf-8")
        if include:
            (repo / REGISTER).parent.mkdir(parents=True)
            shutil.copyfile(FIXTURE, repo / REGISTER)
        git("add", "-A")
        git("commit", "-qm", "test: record path control")
        commit = git("rev-parse", "HEAD")

        if shape == "merge":
            parents = git("rev-list", "--parents", "-1", "HEAD").split()[1:]
            self.assertEqual(len(parents), 2)
            for parent in parents:
                self.assertEqual(git("ls-tree", "-r", parent, "--", REGISTER), "")
        elif shape != "head":
            git("switch", "-q", "main")
            if shape == "lightweight":
                git("tag", "only", commit)
            elif shape == "annotated":
                git("tag", "-a", "only", "-m", "test: only tag", commit)
            if shape != "side":
                git("branch", "-D", "side")
                git("reflog", "expire", "--expire=all", "--all")
                self.assertNotIn(commit, git("rev-list", "--branches", "--reflog"))
                refs = git("for-each-ref", "--contains", commit, "--format=%(refname)")
                self.assertEqual(refs, "refs/tags/only" if shape in TAGS else "")
        return commit

    def _scan(self, shape: str, *, include: bool = True) -> tuple[int, str, str]:
        home, env = support.temp_home(self)
        repo = support.history_repo(home, env)
        commit = self._history(repo, env, shape, include)
        count = int(history.run_git(repo, env, "rev-list", "--count", "HEAD"))
        output = support.scanner_output(status=0, commits=count)
        binary = home / "gitleaks"
        binary.write_text(f"#!/bin/sh\ncat <<'END'\n{output}END\n", encoding="utf-8")
        binary.chmod(0o755)
        err = io.StringIO()
        with patch.object(hooks_gitleaks, "verify_binary", return_value=binary):
            status = history.scan(repo, env, io.StringIO(), err)
        return status, err.getvalue(), f"FAIL data-in-history: {REGISTER}: {commit}\n"

    def test_side_branch(self) -> None:
        status, report, expected = self._scan("side")
        self.assertEqual(report, expected)
        self.assertEqual(status, 1)

    def test_tag_only(self) -> None:
        for tag in TAGS:
            with self.subTest(tag=tag):
                status, report, expected = self._scan(tag)
                self.assertEqual(report, expected)
                self.assertEqual(status, 1)

    def test_unreachable(self) -> None:
        status, report, expected = self._scan("unreachable")
        self.assertEqual(report, expected)
        self.assertEqual(status, 1)

    def test_merge_only(self) -> None:
        status, report, expected = self._scan("merge")
        self.assertEqual(report, expected)
        self.assertEqual(status, 1)

    def test_clean(self) -> None:
        for shape in ("side", *TAGS, "unreachable", "merge", "head"):
            with self.subTest(shape=shape):
                status, report, _ = self._scan(shape, include=False)
                self.assertEqual(report, "")
                self.assertEqual(status, 0)

    def test_head(self) -> None:
        status, report, expected = self._scan("head")
        self.assertEqual(report, expected)
        self.assertEqual(status, 1)
