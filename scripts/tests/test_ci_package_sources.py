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
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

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
MIRROR_TOKEN = "EII_APT_MIRROR_LIST"
MIRROR_URI = "mirror+file:/etc/apt/apt-mirrors.txt"
NONE_KEPT = "no distribution source would be kept"
DISTRO_BODY = "URIs: http://archive.ubuntu.com/ubuntu/\n"
SIBLING_NAME = "syn-sibling-distro.sources"
TRUST_MARKERS = (
    "trusted=yes",
    "allow-insecure",
    "AllowInsecureRepositories",
    "AllowUnauthenticated",
)
RUNNER_DISTRO_NAME = "syn-runner-distro.sources"
RUNNER_DISTRO_BODY = (
    "Types: deb\n"
    "URIs: mirror+file:/etc/apt/apt-mirrors.txt\n"
    "Suites: syn-suite\n"
    "Components: main\n"
    "Signed-By: /usr/share/keyrings/syn-not-real.gpg\n"
)
RUNNER_MIRROR = (
    "http://syn-ec2.archive.ubuntu.com/ubuntu/\n"
    "http://syn-mirror.archive.ubuntu.com/ubuntu/\n"
)
VENDOR_ONE_NAME = "syn-vendor-oneline.list"
VENDOR_ONE_BODY = "deb http://syn-vendor-oneline-invalid/unreachable syn-suite main\n"
VENDOR_822_NAME = "syn-vendor-deb822.sources"
VENDOR_822_BODY = (
    "Types: deb\n"
    "URIs: http://syn-vendor-deb822-invalid/unreachable\n"
    "Suites: syn-suite\n"
    "Components: main\n"
)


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

    def test_runner_mirror_list_source_is_kept(self) -> None:
        command = self.source_command()
        before = RUNNER_DISTRO_BODY.encode()
        done, sources = self.run_folder(
            command,
            {
                RUNNER_DISTRO_NAME: RUNNER_DISTRO_BODY,
                VENDOR_ONE_NAME: VENDOR_ONE_BODY,
                VENDOR_822_NAME: VENDOR_822_BODY,
            },
            mirror_text=RUNNER_MIRROR,
        )
        distro = sources / RUNNER_DISTRO_NAME
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(counts_as_source(distro), "runner distribution source disabled")
        self.assertEqual(distro.read_bytes(), before)
        self.assertFalse(counts_as_source(sources / VENDOR_ONE_NAME), STILL_COUNTS)
        self.assertFalse(counts_as_source(sources / VENDOR_822_NAME), STILL_COUNTS)

    def test_mirror_list_with_a_foreign_host_no_longer_counts(self) -> None:
        command = self.source_command()
        done, sources = self.run_folder(
            command,
            {
                RUNNER_DISTRO_NAME: RUNNER_DISTRO_BODY,
                SIBLING_NAME: DISTRO_BODY,
            },
            mirror_text=(
                "http://syn-ec2.archive.ubuntu.com/ubuntu/\n"
                "http://syn-foreign-mirror-invalid/unreachable\n"
            ),
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(counts_as_source(sources / RUNNER_DISTRO_NAME), STILL_COUNTS)
        self.assertTrue(counts_as_source(sources / SIBLING_NAME))

    def test_mirror_scheme_with_a_local_file_is_kept(self) -> None:
        command = self.source_command()
        name = "syn-mirror-scheme.sources"
        body = "URIs: mirror:/etc/apt/apt-mirrors.txt\n"
        done, sources = self.run_folder(
            command,
            {name: body, VENDOR_ONE_NAME: VENDOR_ONE_BODY},
            mirror_text=RUNNER_MIRROR,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(
            counts_as_source(sources / name), "local mirror scheme disabled"
        )
        self.assertEqual((sources / name).read_text(encoding="utf-8"), body)

    def test_mirror_scheme_that_is_not_a_local_file_does_not_count(self) -> None:
        command = self.source_command()
        name = "syn-mirror-remote.sources"
        done, sources = self.run_folder(
            command,
            {
                name: "URIs: mirror:http://syn-remote-list-invalid/list\n",
                SIBLING_NAME: DISTRO_BODY,
            },
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(counts_as_source(sources / name), STILL_COUNTS)

    def test_unreadable_mirror_list_does_not_count(self) -> None:
        command = self.source_command()
        parent = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, parent, True)
        missing = parent / "syn-missing-mirrors.txt"
        done, sources = self.run_folder(
            command,
            {RUNNER_DISTRO_NAME: RUNNER_DISTRO_BODY, SIBLING_NAME: DISTRO_BODY},
            mirror_override=missing,
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(counts_as_source(sources / RUNNER_DISTRO_NAME), STILL_COUNTS)
        self.assertFalse(missing.exists())

    def test_empty_mirror_list_does_not_count(self) -> None:
        command = self.source_command()
        done, sources = self.run_folder(
            command,
            {RUNNER_DISTRO_NAME: RUNNER_DISTRO_BODY, SIBLING_NAME: DISTRO_BODY},
            mirror_text="# syn-comment-only\n\n",
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(counts_as_source(sources / RUNNER_DISTRO_NAME), STILL_COUNTS)

    def test_hyphen_lookalike_host_no_longer_counts(self) -> None:
        command = self.source_command()
        name = "syn-hyphen-lookalike.sources"
        done, sources = self.run_folder(
            command,
            {
                name: "URIs: http://archive.ubuntu.com-syn-invented/ubuntu/\n",
                SIBLING_NAME: DISTRO_BODY,
            },
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(
            counts_as_source(sources / name), "hyphen lookalike still counts"
        )

    def test_label_ending_in_archive_no_longer_counts(self) -> None:
        command = self.source_command()
        name = "syn-glued-archive.sources"
        done, sources = self.run_folder(
            command,
            {
                name: "URIs: http://synarchive.ubuntu.com/ubuntu/\n",
                SIBLING_NAME: DISTRO_BODY,
            },
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(
            counts_as_source(sources / name), "glued archive label still counts"
        )

    def test_comment_only_distribution_host_no_longer_counts(self) -> None:
        command = self.source_command()
        name = "syn-comment-only.sources"
        done, sources = self.run_folder(
            command,
            {
                name: "# deb http://archive.ubuntu.com/ubuntu syn-suite main\n",
                SIBLING_NAME: DISTRO_BODY,
            },
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(
            counts_as_source(sources / name), "comment-only host still counts"
        )

    def test_disabled_stanza_uris_do_not_count(self) -> None:
        command = self.source_command()
        name = "syn-disabled-stanza.sources"
        done, sources = self.run_folder(
            command,
            {
                name: "Enabled: no\nURIs: http://archive.ubuntu.com/ubuntu/\n",
                SIBLING_NAME: DISTRO_BODY,
            },
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(
            counts_as_source(sources / name), "disabled stanza still counts"
        )

    def test_file_with_one_foreign_uri_no_longer_counts(self) -> None:
        command = self.source_command()
        name = "syn-mixed-uris.sources"
        body = (
            "URIs: http://archive.ubuntu.com/ubuntu/"
            " http://syn-mixed-invalid/unreachable\n"
        )
        done, sources = self.run_folder(
            command,
            {name: body, SIBLING_NAME: "URIs: http://security.ubuntu.com/ubuntu/\n"},
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(counts_as_source(sources / name), "foreign uri still counts")

    def test_vendor_continuation_of_uris_no_longer_counts(self) -> None:
        command = self.source_command()
        name = "syn-vendor-continuation.sources"
        done, sources = self.run_folder(
            command,
            {
                name: (
                    "Types: deb\n"
                    "URIs: http://archive.ubuntu.com/ubuntu/\n"
                    " http://syn-vendor-cont-invalid/unreachable\n"
                    "Suites: syn-suite\n"
                    "Components: main\n"
                ),
                SIBLING_NAME: DISTRO_BODY,
            },
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(counts_as_source(sources / name), STILL_COUNTS)
        self.assertTrue(counts_as_source(sources / SIBLING_NAME))

    def test_all_distribution_uri_continuations_are_kept(self) -> None:
        command = self.source_command()
        name = "syn-continued-distro.sources"
        body = (
            "Types: deb\n"
            "URIs:\n"
            " http://archive.ubuntu.com/ubuntu/\n"
            "\thttp://security.ubuntu.com/ubuntu/\n"
            "Suites: syn-suite\n"
            "Components: main\n"
        )
        done, sources = self.run_folder(
            command,
            {name: body, SIBLING_NAME: "URIs: http://ports.ubuntu.com/ubuntu/\n"},
        )
        subject = sources / name
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(
            counts_as_source(subject), "distribution continuations disabled"
        )
        self.assertEqual(subject.read_text(encoding="utf-8"), body)

    def test_continuation_under_a_disabled_stanza_has_no_effect(self) -> None:
        command = self.source_command()
        name = "syn-disabled-continuation.sources"
        body = (
            "Enabled: no\n"
            "URIs: http://ports.ubuntu.com/ubuntu/\n"
            " http://syn-disabled-cont-invalid/unreachable\n"
            "\n"
            "Types: deb\n"
            "URIs:\n"
            " http://archive.ubuntu.com/ubuntu/\n"
            "\thttp://security.ubuntu.com/ubuntu/\n"
            "Suites: syn-suite\n"
            "Components: main\n"
        )
        done, sources = self.run_folder(
            command,
            {name: body, SIBLING_NAME: DISTRO_BODY},
        )
        subject = sources / name
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(
            counts_as_source(subject), "disabled-stanza continuation changed the file"
        )
        self.assertEqual(subject.read_text(encoding="utf-8"), body)

    def test_suites_continuation_that_looks_like_uris_is_kept(self) -> None:
        command = self.source_command()
        name = "syn-suites-lookalike.sources"
        body = (
            "Types: deb\n"
            "URIs: http://security.ubuntu.com/ubuntu/\n"
            "Suites: syn-suite\n"
            " URIs: http://syn-vendor-invalid/x\n"
            "Components: main\n"
        )
        done, sources = self.run_folder(
            command,
            {name: body, SIBLING_NAME: DISTRO_BODY},
        )
        subject = sources / name
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(
            counts_as_source(subject), "other-field continuation changed the file"
        )
        self.assertEqual(subject.read_text(encoding="utf-8"), body)

    def test_space_indented_comment_inside_uris_is_kept(self) -> None:
        command = self.source_command()
        name = "syn-space-comment.sources"
        body = (
            "Types: deb\n"
            "URIs: http://archive.ubuntu.com/ubuntu/\n"
            " # syn-space-comment-invalid\n"
            " http://security.ubuntu.com/ubuntu/\n"
            "Suites: syn-suite\n"
            "Components: main\n"
        )
        done, sources = self.run_folder(
            command,
            {name: body, SIBLING_NAME: DISTRO_BODY},
        )
        subject = sources / name
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(
            counts_as_source(subject), "space-indented comment disabled the file"
        )
        self.assertEqual(subject.read_text(encoding="utf-8"), body)

    def test_tab_indented_comment_inside_uris_is_kept(self) -> None:
        command = self.source_command()
        name = "syn-tab-comment.sources"
        body = (
            "Types: deb\n"
            "URIs: http://archive.ubuntu.com/ubuntu/\n"
            "\t# syn-tab-comment-invalid\n"
            " http://ports.ubuntu.com/ubuntu/\n"
            "Suites: syn-suite\n"
            "Components: main\n"
        )
        done, sources = self.run_folder(
            command,
            {name: body, SIBLING_NAME: "URIs: http://security.ubuntu.com/ubuntu/\n"},
        )
        subject = sources / name
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(
            counts_as_source(subject), "tab-indented comment disabled the file"
        )
        self.assertEqual(subject.read_text(encoding="utf-8"), body)

    def test_whitespace_only_line_ends_the_stanza(self) -> None:
        command = self.source_command()
        name = "syn-whitespace-separator.sources"
        body = (
            "Types: deb\n"
            "URIs: http://security.ubuntu.com/ubuntu/\n"
            "\n"
            "Enabled: no\n"
            "URIs: http://archive.ubuntu.com/ubuntu/\n"
            " \t \n"
            "Types: deb\n"
            "URIs: http://syn-separator-invalid/unreachable\n"
            "Suites: syn-suite\n"
            "Components: main\n"
        )
        done, sources = self.run_folder(
            command,
            {name: body, SIBLING_NAME: DISTRO_BODY},
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(
            counts_as_source(sources / name),
            "whitespace separator still joins the stanzas",
        )
        self.assertTrue(counts_as_source(sources / SIBLING_NAME))

    def test_comment_between_uri_continuations_is_judged(self) -> None:
        command = self.source_command()
        name = "syn-comment-between.sources"
        kept = (
            "Types: deb\n"
            "URIs:\n"
            " http://archive.ubuntu.com/ubuntu/\n"
            " # syn-between-comment-invalid\n"
            " http://security.ubuntu.com/ubuntu/\n"
            "Suites: syn-suite\n"
            "Components: main\n"
        )
        done, sources = self.run_folder(
            command,
            {name: kept, SIBLING_NAME: DISTRO_BODY},
        )
        subject = sources / name
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(
            counts_as_source(subject),
            "comment between continuations disabled the file",
        )
        self.assertEqual(subject.read_text(encoding="utf-8"), kept)
        refused = kept.replace(
            " http://security.ubuntu.com/ubuntu/\n",
            " http://syn-second-cont-invalid/unreachable\n",
        )
        done, sources = self.run_folder(
            command,
            {name: refused, SIBLING_NAME: DISTRO_BODY},
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(
            counts_as_source(sources / name),
            "unreachable continuation still counts",
        )

    def test_symbolic_link_is_judged_like_the_file_it_names(self) -> None:
        command = self.source_command()
        distro_name = "syn-link-distro.sources"
        kept_name = "syn-link-kept.sources"
        third_name = "syn-link-third.sources"
        done, sources = self.run_folder(
            command,
            {distro_name: DISTRO_BODY},
            links={kept_name: distro_name, third_name: "../syn-outside-third.sources"},
            outside={"syn-outside-third.sources": PLANTED_BODY},
        )
        third = sources / third_name
        kept = sources / kept_name
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(counts_as_source(third), "third-party link still counts")
        self.assertTrue(counts_as_source(kept))
        self.assertEqual(os.readlink(kept), distro_name)
        self.assertEqual(
            (sources / distro_name).read_text(encoding="utf-8"), DISTRO_BODY
        )
        outside = sources.parent / "syn-outside-third.sources"
        self.assertEqual(outside.read_text(encoding="utf-8"), PLANTED_BODY)

    def test_unreadable_symbolic_link_no_longer_counts(self) -> None:
        command = self.source_command()
        name = "syn-link-broken.sources"
        done, sources = self.run_folder(
            command,
            {SIBLING_NAME: DISTRO_BODY},
            links={name: "syn-absent-target"},
        )
        link = sources / name
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(link.is_symlink(), "unreadable link still counts")

    def test_no_distribution_source_exits_before_any_change(self) -> None:
        command = self.source_command()
        done, sources = self.run_folder(
            command,
            {VENDOR_ONE_NAME: VENDOR_ONE_BODY, VENDOR_822_NAME: VENDOR_822_BODY},
        )
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(done.stdout.strip(), NONE_KEPT)
        self.assertTrue(counts_as_source(sources / VENDOR_ONE_NAME))
        self.assertTrue(counts_as_source(sources / VENDOR_822_NAME))

    def test_command_prints_kept_and_disabled_names_only(self) -> None:
        command = self.source_command()
        kept = "syn-print-kept.sources"
        dropped = "syn-print-drop.sources"
        done, _sources = self.run_folder(
            command,
            {kept: DISTRO_BODY, dropped: PLANTED_BODY},
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(
            done.stdout,
            f"keep {kept}\ndisable {dropped}\n",
        )

    def test_oneline_option_block_and_deb_src_stay_distribution_sources(self) -> None:
        command = self.source_command()
        deb_name = "syn-oneline-options.list"
        src_name = "syn-debsrc.list"
        done, sources = self.run_folder(
            command,
            {
                deb_name: (
                    "deb [arch=amd64] http://security.ubuntu.com/ubuntu"
                    " syn-suite main\n"
                ),
                src_name: "deb-src http://ports.ubuntu.com/ubuntu syn-suite main\n",
                VENDOR_ONE_NAME: VENDOR_ONE_BODY,
            },
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(counts_as_source(sources / deb_name))
        self.assertTrue(counts_as_source(sources / src_name))
        self.assertFalse(counts_as_source(sources / VENDOR_ONE_NAME), STILL_COUNTS)

    def test_step_and_installs_set_no_trust_option(self) -> None:
        for filename, job_id in INSTALLING_JOBS:
            text = (rules.WORKFLOW_DIR / filename).read_text(encoding="utf-8")
            loaded: object = rules._parse_workflow(text)
            self.assertIsInstance(loaded, dict)
            assert isinstance(loaded, dict)
            job = loaded["jobs"][job_id]
            self.assertIsInstance(job, dict)
            assert isinstance(job, dict)
            runs = [
                step_run(step)
                for step in job["steps"]
                if is_source_step(step) or is_install_step(step)
            ]
            self.assertGreaterEqual(len(runs), 2)
            for run in runs:
                for needle in TRUST_MARKERS:
                    self.assertNotIn(needle, run)

    @settings(
        max_examples=8,
        deadline=None,
        database=None,
        derandomize=True,
        suppress_health_check=[HealthCheck.too_slow],
    )
    @given(
        base=st.sampled_from(("archive", "security", "ports")),
        extra=st.from_regex(r"[a-z]{1,6}", fullmatch=True),
        kind=st.sampled_from(("exact", "subdomain", "hyphen", "dotted", "glued")),
    )
    def test_distribution_host_boundary(self, base: str, extra: str, kind: str) -> None:
        root = f"{base}.ubuntu.com"
        keep = kind in {"exact", "subdomain"}
        if kind == "exact":
            host = root
        elif kind == "subdomain":
            host = f"{extra}.{root}"
        elif kind == "hyphen":
            host = f"{root}-{extra}"
        elif kind == "dotted":
            host = f"{root}.{extra}"
        else:
            host = f"{extra}{base}.ubuntu.com"
        command = self.source_command()
        subject = "syn-subject.sources"
        done, sources = self.run_folder(
            command,
            {
                subject: f"URIs: http://{host}/ubuntu/\n",
                SIBLING_NAME: "URIs: http://ports.ubuntu.com/ubuntu/\n",
            },
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(counts_as_source(sources / subject), keep, host)

    def source_command(self) -> str:
        """Return the one distribution-sources command shared by the installing jobs."""
        found: list[str] = []
        for filename, job_id in INSTALLING_JOBS:
            text = (rules.WORKFLOW_DIR / filename).read_text(encoding="utf-8")
            found.extend(commands_for_job(text, job_id))
        self.assertEqual(len(found), len(INSTALLING_JOBS))
        self.assertEqual(len(set(found)), 1)
        command = found[0]
        self.assertIsNone(INSTALL_APT.search(command))
        self.assertIsNone(INSTALL_BROWSER.search(command))
        return command

    def run_folder(
        self,
        command: str,
        files: dict[str, str],
        *,
        links: dict[str, str] | None = None,
        outside: dict[str, str] | None = None,
        mirror_text: str | None = None,
        mirror_override: Path | None = None,
    ) -> tuple[subprocess.CompletedProcess[str], Path]:
        """Run the selection command on a temporary sources folder."""
        parent = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, parent, True)
        sources = parent / "sources"
        sources.mkdir()
        for name, body in files.items():
            (sources / name).write_text(body, encoding="utf-8")
        for name, body in (outside or {}).items():
            (parent / name).write_text(body, encoding="utf-8")
        for name, target in (links or {}).items():
            os.symlink(target, sources / name)
        mirror: Path | None = mirror_override
        if mirror_text is not None:
            mirror = parent / "syn-mirrors.txt"
            mirror.write_text(mirror_text, encoding="utf-8")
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
        if mirror is None:
            env.pop(MIRROR_TOKEN, None)
        else:
            env[MIRROR_TOKEN] = str(mirror)
        done = subprocess.run(
            ["bash", "-eo", "pipefail", "-c", command],
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        self.assertFalse(sentinel.exists())
        return done, sources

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
