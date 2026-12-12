"""Hosted jobs that install packages keep only the distribution's sources.

The source step is identified by the whole token ``EII_PACKAGE_SOURCES_DIR``.
An install step is identified by the whole tokens ``apt-get`` and
``spike:glyphs:install-browser``. A word that merely contains one of those
tokens is not a match.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import ci_workflow_rules as rules

SOURCE_TOKEN = "EII_PACKAGE_SOURCES_DIR"
APT_TOKEN = "apt-get"
BROWSER_TOKEN = "spike:glyphs:install-browser"
_IDENT_BEFORE = r"(?<![A-Za-z0-9_])"
_IDENT_AFTER = r"(?![A-Za-z0-9_])"
_WORD_BEFORE = r"(?<![A-Za-z0-9])"
_WORD_AFTER = r"(?![A-Za-z0-9-])"
SOURCE_STEP = re.compile(_IDENT_BEFORE + SOURCE_TOKEN + _IDENT_AFTER)
INSTALL_APT = re.compile(_WORD_BEFORE + APT_TOKEN + _WORD_AFTER)
INSTALL_BROWSER = re.compile(_WORD_BEFORE + BROWSER_TOKEN + _WORD_AFTER)
INSTALLING_JOBS = (
    ("ci.yml", "suite"),
    ("ci.yml", "web-spikes"),
    ("sandbox.yml", "sandbox-proof"),
)
SOURCE_SUFFIXES = (".list", ".sources")
SYNTHETIC_MARKER = "syn-distro-marker-invalid"
DISTRIBUTION_NAME = "syn-distro-archive.sources"
PLANTED_NAME = "syn-planted-third.sources"
PLANTED_BODY = "URIs: http://syn-planted-third-invalid/unreachable\n"
SYNTHETIC_DISTRIBUTION_BODY = "URIs: http://syn-distro-marker-invalid/kept\n"
PREFIX_NEAR_MISS = "syn-near-prefix.sources"
SUFFIX_NEAR_MISS = "syn-near-suffix.sources"
PREFIX_NEAR_BODY = "URIs: http://xsyn-distro-marker-invalid/unreachable\n"
SUFFIX_NEAR_BODY = "URIs: http://syn-distro-marker-invalidEXTRA/unreachable\n"
DEFAULT_DISTRIBUTION_BODY = "URIs: http://archive.ubuntu.com/ubuntu/\n"
LOOKALIKE_NAME = "syn-lookalike.sources"
LOOKALIKE_BODY = "URIs: http://archive.ubuntu.com.invalid/ubuntu/\n"
SOURCE_RUN = "printf '%s\\n' " + SOURCE_TOKEN
MISSING = "installs packages without the distribution-sources step"
REPEATED = "has the distribution-sources step more than once"
NOT_BEFORE = "distribution-sources step is not before the first package install"
UNNEEDED = "has the distribution-sources step but installs no packages"
STILL_COUNTS = "planted third-party file still counts as a source"


def step_run(step: object) -> str:
    """Return a step's run script, or an empty string when it has none."""
    if not isinstance(step, dict):
        return ""
    run = step.get("run")
    if not isinstance(run, str):
        return ""
    return run


def is_source_step(step: object) -> bool:
    """Whether the step is the distribution-sources selection."""
    return SOURCE_STEP.search(step_run(step)) is not None


def is_install_step(step: object) -> bool:
    """Whether the step installs packages from apt or the spike browser."""
    run = step_run(step)
    return (
        INSTALL_APT.search(run) is not None or INSTALL_BROWSER.search(run) is not None
    )


def _label(filename: str, job_id: str, reason: str) -> str:
    return f"{filename}: job {job_id} {reason}"


def problems_for_job(filename: str, job_id: str, steps: list[object]) -> list[str]:
    """Return the one distribution-sources problem for a job, if it has one."""
    source_at = [index for index, step in enumerate(steps) if is_source_step(step)]
    install_at = [index for index, step in enumerate(steps) if is_install_step(step)]
    if install_at and not source_at:
        return [_label(filename, job_id, MISSING)]
    if len(source_at) > 1:
        return [_label(filename, job_id, REPEATED)]
    if install_at and source_at and source_at[0] >= install_at[0]:
        return [_label(filename, job_id, NOT_BEFORE)]
    if source_at and not install_at:
        return [_label(filename, job_id, UNNEEDED)]
    return []


def package_source_problems(filename: str, text: str) -> list[str]:
    """Return distribution-sources problems for every job in one workflow."""
    loaded: object = rules._parse_workflow(text)
    if not isinstance(loaded, dict):
        return [f"{filename}: workflow is not a mapping"]
    raw_jobs = loaded.get("jobs")
    if not isinstance(raw_jobs, dict):
        return [f"{filename}: jobs block is not a mapping"]
    found: list[str] = []
    for job_id, job in raw_jobs.items():
        name = str(job_id)
        if not isinstance(job, dict):
            found.append(f"{filename}: job {name} is not a mapping")
            continue
        steps = job.get("steps")
        if not isinstance(steps, list):
            found.append(f"{filename}: job {name} steps are not a list")
            continue
        found.extend(problems_for_job(filename, name, list(steps)))
    return found


def commands_for_job(text: str, job_id: str) -> list[str]:
    """Return the source-selection command of one job, once per matching step."""
    loaded: object = rules._parse_workflow(text)
    if not isinstance(loaded, dict):
        return []
    raw_jobs = loaded.get("jobs")
    if not isinstance(raw_jobs, dict):
        return []
    job = raw_jobs.get(job_id)
    if not isinstance(job, dict):
        return []
    steps = job.get("steps")
    if not isinstance(steps, list):
        return []
    return [step_run(step) for step in steps if is_source_step(step)]


def workflow_text(jobs: dict[str, list[str]]) -> str:
    """Build a minimal workflow whose step scripts are the given runs."""
    lines = ["name: syn", "on:", "  pull_request:", "jobs:"]
    for job_id, runs in jobs.items():
        lines.append(f"  {job_id}:")
        lines.append("    steps:")
        for index, run in enumerate(runs):
            lines.append(f"      - name: syn-step-{index}")
            lines.append(f"        run: {run}")
    return "\n".join(lines) + "\n"


def counts_as_source(path: Path) -> bool:
    """Whether apt would read this path as a package source file."""
    return path.is_file() and path.name.endswith(SOURCE_SUFFIXES)


def real_problems() -> list[str]:
    """Problems in the checked-in ci and sandbox workflows."""
    found: list[str] = []
    for filename in ("ci.yml", "sandbox.yml"):
        text = (rules.WORKFLOW_DIR / filename).read_text(encoding="utf-8")
        found.extend(package_source_problems(filename, text))
    return found


def _is_installing_problem(problem: str) -> bool:
    return any(
        problem.startswith(f"{filename}: job {job_id} ")
        for filename, job_id in INSTALLING_JOBS
    )


class DistributionPackageSources(unittest.TestCase):
    def test_installing_jobs_place_the_step_once_before_the_first_install(
        self,
    ) -> None:
        installing = [item for item in real_problems() if _is_installing_problem(item)]
        self.assertEqual(installing, [])

    def test_jobs_that_install_nothing_have_no_distribution_sources_step(self) -> None:
        idle = [item for item in real_problems() if not _is_installing_problem(item)]
        self.assertEqual(idle, [])

    def test_planted_third_party_source_no_longer_counts(self) -> None:
        found: list[str] = []
        for filename, job_id in INSTALLING_JOBS:
            text = (rules.WORKFLOW_DIR / filename).read_text(encoding="utf-8")
            found.extend(commands_for_job(text, job_id))
        self.assertEqual(len(found), len(INSTALLING_JOBS))
        self.assertEqual(len(set(found)), 1)
        command = found[0]
        self.assertIsNone(INSTALL_APT.search(command))
        self.assertIsNone(INSTALL_BROWSER.search(command))
        self.assert_sources_kept(command, SYNTHETIC_MARKER, synthetic=True)
        self.assert_sources_kept(command, None, synthetic=False)

    def test_keep_every_file_command_fails_the_same_assertion(self) -> None:
        with self.assertRaises(AssertionError) as caught:
            self.assert_sources_kept("true", SYNTHETIC_MARKER, synthetic=True)
        self.assertIn(STILL_COUNTS, str(caught.exception))

    def test_ordered_step_is_accepted(self) -> None:
        text = workflow_text(
            {
                "syn-job": [
                    SOURCE_RUN,
                    "apt-get update",
                    "npm run " + BROWSER_TOKEN,
                ]
            }
        )
        self.assertEqual(package_source_problems("syn.yml", text), [])

    def test_missing_step_before_apt_get_is_refused(self) -> None:
        text = workflow_text({"syn-job": ["apt-get update"]})
        self.assertEqual(
            package_source_problems("syn.yml", text),
            [_label("syn.yml", "syn-job", MISSING)],
        )

    def test_missing_step_before_the_browser_install_is_refused(self) -> None:
        text = workflow_text({"syn-job": ["npm run " + BROWSER_TOKEN]})
        self.assertEqual(
            package_source_problems("syn.yml", text),
            [_label("syn.yml", "syn-job", MISSING)],
        )

    def test_step_after_the_install_is_refused(self) -> None:
        text = workflow_text({"syn-job": ["apt-get update", SOURCE_RUN]})
        self.assertEqual(
            package_source_problems("syn.yml", text),
            [_label("syn.yml", "syn-job", NOT_BEFORE)],
        )

    def test_repeated_step_is_refused(self) -> None:
        text = workflow_text({"syn-job": [SOURCE_RUN, SOURCE_RUN, "apt-get update"]})
        self.assertEqual(
            package_source_problems("syn.yml", text),
            [_label("syn.yml", "syn-job", REPEATED)],
        )

    def test_step_on_a_job_that_installs_nothing_is_refused(self) -> None:
        text = workflow_text({"syn-job": [SOURCE_RUN]})
        self.assertEqual(
            package_source_problems("syn.yml", text),
            [_label("syn.yml", "syn-job", UNNEEDED)],
        )

    def test_apt_get_suffix_is_not_a_package_install(self) -> None:
        text = workflow_text({"syn-job": ["apt-getter update"]})
        self.assertEqual(package_source_problems("syn.yml", text), [])

    def test_apt_get_prefix_is_not_a_package_install(self) -> None:
        text = workflow_text({"syn-job": ["xapt-get update"]})
        self.assertEqual(package_source_problems("syn.yml", text), [])

    def test_browser_token_suffix_is_not_a_package_install(self) -> None:
        text = workflow_text({"syn-job": ["npm run " + BROWSER_TOKEN + "extra"]})
        self.assertEqual(package_source_problems("syn.yml", text), [])

    def test_browser_token_prefix_is_not_a_package_install(self) -> None:
        text = workflow_text({"syn-job": ["npm run x" + BROWSER_TOKEN]})
        self.assertEqual(package_source_problems("syn.yml", text), [])

    def test_source_token_suffix_is_not_the_distribution_sources_step(self) -> None:
        text = workflow_text(
            {"syn-job": ["printf '%s\\n' " + SOURCE_TOKEN + "ECTORY", "apt-get update"]}
        )
        self.assertEqual(
            package_source_problems("syn.yml", text),
            [_label("syn.yml", "syn-job", MISSING)],
        )

    def test_source_token_prefix_is_not_the_distribution_sources_step(self) -> None:
        text = workflow_text(
            {"syn-job": ["printf '%s\\n' X" + SOURCE_TOKEN, "apt-get update"]}
        )
        self.assertEqual(
            package_source_problems("syn.yml", text),
            [_label("syn.yml", "syn-job", MISSING)],
        )

    def assert_sources_kept(
        self, command: str, marker: str | None, *, synthetic: bool
    ) -> None:
        """Run the selection command and require the planted source to be disabled."""
        parent = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, parent, True)
        sources = parent / "sources"
        sources.mkdir()
        distribution = sources / DISTRIBUTION_NAME
        planted = sources / PLANTED_NAME
        if synthetic:
            distribution.write_text(SYNTHETIC_DISTRIBUTION_BODY, encoding="utf-8")
            (sources / PREFIX_NEAR_MISS).write_text(PREFIX_NEAR_BODY, encoding="utf-8")
            (sources / SUFFIX_NEAR_MISS).write_text(SUFFIX_NEAR_BODY, encoding="utf-8")
        else:
            distribution.write_text(DEFAULT_DISTRIBUTION_BODY, encoding="utf-8")
            (sources / LOOKALIKE_NAME).write_text(LOOKALIKE_BODY, encoding="utf-8")
        planted.write_text(PLANTED_BODY, encoding="utf-8")
        before = distribution.read_bytes()
        bindir = parent / "syn-bin"
        bindir.mkdir()
        sentinel = parent / "syn-sudo-invoked"
        sudo = bindir / "sudo"
        sudo.write_text(
            "#!/bin/sh\nprintf '%s\\n' invoked > \"$EII_SYN_SUDO_SENTINEL\"\nexit 99\n",
            encoding="utf-8",
        )
        sudo.chmod(0o755)
        env = os.environ.copy()
        env["PATH"] = str(bindir) + os.pathsep + env.get("PATH", "")
        env["EII_PACKAGE_SOURCES_DIR"] = str(sources)
        env["EII_SYN_SUDO_SENTINEL"] = str(sentinel)
        env.pop("EII_DISTRIBUTION_SOURCE_MARKER", None)
        if marker is not None:
            env["EII_DISTRIBUTION_SOURCE_MARKER"] = marker
        done = subprocess.run(
            ["bash", "-eo", "pipefail", "-c", command],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(sentinel.exists())
        self.assertEqual(distribution.read_bytes(), before)
        self.assertTrue(counts_as_source(distribution))
        self.assertFalse(counts_as_source(planted), STILL_COUNTS)
        if synthetic:
            self.assertFalse(counts_as_source(sources / PREFIX_NEAR_MISS))
            self.assertFalse(counts_as_source(sources / SUFFIX_NEAR_MISS))
        else:
            self.assertFalse(counts_as_source(sources / LOOKALIKE_NAME))
