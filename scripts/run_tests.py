"""Run the network-free Python and web test suites."""

from __future__ import annotations

import os
import sys
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ci_environment
import run_tests_counts as counts
import run_tests_exec as runner_exec

TEST_FORM = "test [--seed N] [--suite NAME]"


class UsageError(Exception):
    """The command line is not `./eii test` with an optional seed and suite."""


@dataclass(frozen=True)
class Suite:
    """One row of the suite table."""

    name: str
    kind: str
    cwd: str
    args: tuple[str, ...]
    timeout: int
    hosted_timeout: int | None = None


@dataclass(frozen=True)
class SuiteResult:
    """Counts, failure lines and the optional output block of one suite."""

    name: str
    counts: counts.Counts | None
    fail_lines: tuple[str, ...]
    output_block: tuple[str, ...]


SUITES: tuple[Suite, ...] = (
    *(
        Suite(
            f"python-guards-{part}",
            "pytest",
            ".",
            (
                "scripts/tests",
                "-p",
                "pytest_custodian_part",
                "--guards-part",
                str(part),
            ),
            7200,
        )
        for part in range(1, 4)
    ),
    Suite("python-core", "pytest", ".", ("core/tests",), 600),
    *(
        Suite(
            f"python-custodian-{part}",
            "pytest",
            ".",
            (
                "custodian/tests",
                "-p",
                "pytest_custodian_part",
                "--custodian-part",
                str(part),
            ),
            3600,
            hosted_timeout=2400,
        )
        for part in range(1, 11)
    ),
    *(
        Suite(
            f"python-product-{part}",
            "pytest",
            ".",
            (
                "product/tests",
                "-p",
                "pytest_custodian_part",
                "--product-part",
                str(part),
            ),
            600,
        )
        for part in range(1, 9)
    ),
    # Each of the five test folders belongs to one web part, except five small
    # files of scripts/tests that part 1 takes, and except the opening browser
    # run, which is part 3 of its own (decision 0312). A new file in
    # scripts/tests falls into part 2 by itself, unless it is that opening run.
    # The contract file of the opening stays in part 2. At most one other test
    # file is in flight beside a browser run, so the renderer keeps the
    # processors of a four-processor timing run while the part's other files
    # drain alongside it (S2-T10 part B). Node sorts the files that the words
    # select, so the file named first is not the file started first.
    Suite(
        "web-checks-1",
        "node",
        "web",
        (
            "--test-concurrency=2",
            "spikes/performance/tests/run.node-test.mjs",
            "scripts/tests/format.node-test.mjs",
            "scripts/tests/lint-fe11.node-test.mjs",
            "scripts/tests/lint-rules.node-test.mjs",
            "scripts/tests/map-browser.node-test.mjs",
            "scripts/tests/typecheck.node-test.mjs",
            "tests/credit-place/*.node-test.mjs",
            "tests/node/*.node-test.mjs",
            "spikes/glyphs/tests/*.node-test.mjs",
            "spikes/performance/tests/*.node-test.mjs",
        ),
        1942,
    ),
    Suite(
        "web-checks-2",
        "node",
        "web",
        (
            "--test-concurrency=2",
            "scripts/tests/remote-check-browser.node-test.mjs",
            "scripts/tests/!(format|lint-fe11|lint-rules|map-browser|typecheck|"
            "opening-browser).node-test.mjs",
        ),
        1942,
    ),
    Suite(
        "web-checks-3",
        "node",
        "web",
        (
            "--test-concurrency=2",
            "scripts/tests/opening-browser.node-test.mjs",
        ),
        1942,
    ),
    Suite("web-unit", "vitest", "web", (), 600),
)

ROOT = Path(__file__).resolve().parents[1]
_SEED_MIN = 1000000000
_SEED_MAX = 4294967295
_SEED_DETAIL = "seed must be ten decimal digits from 1000000000 to 4294967295"


def suite_timeout(suite: Suite, environ: Mapping[str, str]) -> int:
    """Select the suite's limit: its hosted limit on a GitHub-hosted runner, if it
    has one, and its table limit everywhere else (decision 0101)."""
    if suite.hosted_timeout is not None and ci_environment.is_hosted_runner(environ):
        return suite.hosted_timeout
    return suite.timeout


@dataclass(frozen=True)
class Arguments:
    """The optional seed and the optional name of the one suite to run."""

    seed: int | None
    suite: str | None


def parse_arguments(argv: Sequence[str], names: Sequence[str] = ()) -> Arguments:
    """Read an optional seed and suite name. Raise UsageError at the first fault."""
    seed: int | None = None
    suite: str | None = None
    index = 0
    while index < len(argv):
        word = argv[index]
        if word not in ("--seed", "--suite"):
            raise UsageError(f'unknown flag or argument "{word}"')
        if (seed if word == "--seed" else suite) is not None:
            raise UsageError(f"{word} given twice")
        if index + 1 >= len(argv):
            raise UsageError(f"{word} needs a value")
        value = argv[index + 1]
        index += 2
        if word == "--suite":
            if value not in names:
                raise UsageError(
                    f'unknown suite "{value}"; known suites: {", ".join(names)}'
                )
            suite = value
            continue
        if len(value) != 10 or not value.isascii() or not value.isdigit():
            raise UsageError(_SEED_DETAIL)
        number = int(value)
        if number < _SEED_MIN or number > _SEED_MAX:
            raise UsageError(_SEED_DETAIL)
        seed = number
    return Arguments(seed, suite)


def run_suite(
    suite: Suite,
    seed: int,
    root: Path,
    parent: Mapping[str, str],
    secrets: Mapping[str, str],
) -> SuiteResult:
    """Run one suite and return its counts and failure lines."""
    if suite.kind not in runner_exec.KINDS:
        raise ValueError(f"unknown suite kind: {suite.kind}")
    with tempfile.TemporaryDirectory(prefix="eii-suite-") as raw:
        tmp = Path(raw)
        try:
            env = runner_exec.child_env(suite.kind, parent, seed, tmp)
            cmd = runner_exec.build_command(suite, root, env, tmp, seed)
        except runner_exec.StartError as error:
            return SuiteResult(
                suite.name,
                None,
                (f"FAIL cannot-start: {suite.name}: {error}",),
                (),
            )
        timeout = suite_timeout(suite, parent)
        try:
            launched = runner_exec.launch(cmd, root / suite.cwd, env, timeout)
        except runner_exec.StartError as error:
            return SuiteResult(
                suite.name,
                None,
                (f"FAIL cannot-start: {suite.name}: {error}",),
                (),
            )
        redacted, found = runner_exec.redact(launched.output, secrets)
        found_in_skips: set[str] = set()

        def scrub(text: str) -> str:
            cleaned, names = runner_exec.redact(text, secrets)
            found_in_skips.update(names)
            return cleaned

        fail_lines: list[str] = []
        parsed: counts.Counts | None = None
        if launched.timed_out:
            fail_lines.append(
                f"FAIL timeout: {suite.name}: no result within {timeout} s; "
                "the process group was killed"
            )
        else:
            result_path = tmp / runner_exec.RESULT_FILES[suite.kind]
            try:
                payload = result_path.read_text(encoding="utf-8", errors="replace")
            except FileNotFoundError:
                fail_lines.append(
                    f"FAIL no-counts: {suite.name}: exit status {launched.status}; "
                    "no result file was written"
                )
            else:
                parser = {
                    "pytest": counts.parse_junit,
                    "node": counts.parse_node_records,
                    "vitest": counts.parse_vitest_json,
                }[suite.kind]
                try:
                    parsed = parser(payload)
                except counts.ParseError as error:
                    fail_lines.append(f"FAIL no-counts: {suite.name}: {error}")
                else:
                    fail_lines.extend(
                        counts.judge(suite.name, parsed, launched.status or 0, scrub)
                    )
        for name in sorted(set(found) | found_in_skips):
            fail_lines.append(
                f"FAIL secret-in-output: {suite.name}: "
                f"the output contained the value of {name}"
            )
        lines = runner_exec.tail(redacted)
        if fail_lines and lines:
            header = (
                f"--- output of {suite.name} "
                f"(last {runner_exec.OUTPUT_TAIL_LINES} lines) ---"
            )
            footer = f"--- end of output of {suite.name} ---"
            block = (header, *lines, footer)
        else:
            block = ()
        return SuiteResult(suite.name, parsed, tuple(fail_lines), block)


def main(
    argv: Sequence[str],
    *,
    suites: Sequence[Suite] = SUITES,
    root: Path = ROOT,
    environ: Mapping[str, str] | None = None,
    out: TextIO | None = None,
    err: TextIO | None = None,
    now: Callable[[], float] = time.time,
) -> int:
    """Print one run and return 0, 1 or 2."""
    stdout = sys.stdout if out is None else out
    stderr = sys.stderr if err is None else err
    try:
        return _main(argv, suites, root, environ, stdout, stderr, now)
    except KeyboardInterrupt:
        stdout.write("FAIL interrupted\n")
        stdout.flush()
        return 1


def _main(
    argv: Sequence[str],
    suites: Sequence[Suite],
    root: Path,
    environ: Mapping[str, str] | None,
    stdout: TextIO,
    stderr: TextIO,
    now: Callable[[], float],
) -> int:
    try:
        arguments = parse_arguments(argv, [suite.name for suite in suites])
    except UsageError as error:
        stderr.write(f"eii: usage error: {error}. Usage: ./eii {TEST_FORM}\n")
        return 2
    if arguments.suite is not None:
        suites = [suite for suite in suites if suite.name == arguments.suite]
    seed = arguments.seed if arguments.seed is not None else int(now())
    stdout.write(f"seed={seed}\n")
    stdout.flush()
    parent = dict(os.environ if environ is None else environ)
    secrets = {
        name: value
        for name, value in parent.items()
        if runner_exec.is_secret_name(name)
        and len(value) >= runner_exec.SECRET_MIN_LENGTH
    }
    results: list[SuiteResult] = []
    for suite in suites:
        started = now()
        try:
            result = run_suite(suite, seed, root, parent, secrets)
        except Exception as error:
            result = _internal(suite.name, error)
        elapsed = now() - started
        results.append(result)
        _print_suite(stdout, result, elapsed, suite_timeout(suite, parent))
    passed = sum(item.counts.passed for item in results if item.counts is not None)
    failed = sum(item.counts.failed for item in results if item.counts is not None)
    skipped = sum(item.counts.skipped for item in results if item.counts is not None)
    problems = sum(1 for item in results if item.fail_lines)
    stdout.write(
        f"total: {passed} passed, {failed} failed, {skipped} skipped "
        f"in {len(results)} suites, {problems} with problems\n"
    )
    stdout.write("RESULT: FAILED\n" if problems else "RESULT: PASSED\n")
    stdout.flush()
    return 1 if problems else 0


def _internal(name: str, error: Exception) -> SuiteResult:
    message = str(error)
    first = message.splitlines()[0] if message.strip() else ""
    detail = f": {first}" if first else ""
    line = f"FAIL internal-error: {name}: {type(error).__name__}{detail}"
    return SuiteResult(name, None, (line,), ())


def _print_suite(
    stdout: TextIO, result: SuiteResult, duration: float, limit: int
) -> None:
    share = f" ({duration / limit:.1%} of {limit} s limit)"
    if result.counts is None:
        stdout.write(
            f"suite {result.name}: counts unavailable in {duration:.1f} s{share}\n"
        )
    else:
        stdout.write(
            f"suite {result.name}: {result.counts.passed} passed, "
            f"{result.counts.failed} failed, {result.counts.skipped} skipped "
            f"in {duration:.1f} s{share}\n"
        )
    stdout.flush()
    for line in result.fail_lines:
        stdout.write(f"{line}\n")
        stdout.flush()
    for line in result.output_block:
        stdout.write(f"{line}\n")
        stdout.flush()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
