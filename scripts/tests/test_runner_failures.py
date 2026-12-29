"""Failure, time-out, output and interrupt tests for the runner."""

from __future__ import annotations

import os
import signal
import sys
import tempfile
import threading
import time
import unittest
from collections.abc import Mapping, Sequence
from pathlib import Path
from unittest.mock import patch

import own_process as own
import runner_support as support

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import run_tests
import run_tests_exec

# The idle-hang guard uses its own small table limit. The children sleep far
# longer. The run must return inside the limit plus this margin, or the group
# was not killed.
_IDLE_HANG_LIMIT_S = 10
_IDLE_HANG_MARGIN_S = 30
_IDLE_HANG_SLEEP_S = 90
_IDENTITY_IMPORT = (
    f"import sys; sys.path.insert(0, {str(Path(own.__file__).parent)!r}); "
    "from own_process import read_start\n"
)


def _pid_and_group(path: Path) -> tuple[own.Remembered, int]:
    """Read a process id and process-group id written by a fixture child."""
    pid_text, group_text, start = path.read_text(encoding="utf-8").split()
    return own.Remembered(int(pid_text), start), int(group_text)


class RunnerFailures(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="eii-fail-")
        self.root = support.fixture_root(Path(self._tmp.name))

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_crashing_runner_is_a_failed_suite(self) -> None:
        support.put(
            self.root, "fx/crash/test_one.py", "def test_one():\n    assert True\n"
        )
        with self.subTest(row="conftest"):
            (self.root / "conftest.py").write_text(
                "raise RuntimeError('boom')\n", encoding="utf-8"
            )
            self._no_counts("fx-crash", ("fx/crash",), "4")
        (self.root / "conftest.py").write_text(
            (support.ROOT / "conftest.py").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        with self.subTest(row="sigkill"):
            support.put(
                self.root,
                "fx/crash/test_one.py",
                "import os\nimport signal\n\n"
                "def test_one():\n    os.kill(os.getpid(), signal.SIGKILL)\n",
            )
            self._no_counts("fx-crash", ("fx/crash",), "-9")
        with self.subTest(row="no-pyproject"):
            support.put(
                self.root, "fx/crash/test_one.py", "def test_one():\n    assert True\n"
            )
            (self.root / "pyproject.toml").unlink()
            self._no_counts("fx-crash", ("fx/crash",), "4")
        (self.root / "pyproject.toml").write_text(
            (support.ROOT / "pyproject.toml").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        shutil_conftest = (support.ROOT / "conftest.py").read_text(encoding="utf-8")
        (self.root / "conftest.py").write_text(shutil_conftest, encoding="utf-8")
        with self.subTest(row="missing-path"):
            status, out, _err = self._run(
                (support.fx_suite("fx-crash", "pytest", ".", ("fx/missing",)),)
            )
            visible = support.visible(out)
            self.assertEqual(status, 1, visible)
            self.assertIn("suite fx-crash: 0 passed, 0 failed, 0 skipped", visible)
            self.assertIn("FAIL no-tests: fx-crash: the suite ran no tests", visible)
        with self.subTest(row="pytest-exit"):
            support.put(
                self.root,
                "fx/exit1/test_one.py",
                "import pytest\n\n"
                "def test_one():\n    pytest.exit('stop', returncode=0)\n\n"
                "def test_two():\n    assert True\n",
            )
            support.put(
                self.root,
                "fx/exit2/test_one.py",
                "import pytest\n\n"
                "def test_one():\n    assert True\n\n"
                "def test_two():\n    pytest.exit('stop', returncode=0)\n\n"
                "def test_three():\n    assert True\n",
            )
            status, out, _err = self._run(
                (
                    support.fx_suite("fx-exit1", "pytest", ".", ("fx/exit1",)),
                    support.fx_suite("fx-exit2", "pytest", ".", ("fx/exit2",)),
                )
            )
            visible = support.visible(out)
            self.assertEqual(status, 1, visible)
            self.assertNotIn("RESULT: PASSED", visible)
            for name in ("fx-exit1", "fx-exit2"):
                self.assertIn(f"suite {name}: counts unavailable", visible)
                self.assertIn(
                    "FAIL no-counts: "
                    f"{name}: attribute tests is missing or smaller than "
                    "the number of testcase elements",
                    visible,
                )

    def test_garbage_result_is_a_failed_suite(self) -> None:
        original = (self.root / "conftest.py").read_text(encoding="utf-8")
        (self.root / "conftest.py").write_text(
            original
            + "\n"
            + "def pytest_unconfigure(config):\n"
            + "    path = getattr(config.option, 'xmlpath', None)\n"
            + "    if path:\n"
            + "        from pathlib import Path\n"
            + "        Path(path).write_text('garbage', encoding='utf-8')\n",
            encoding="utf-8",
        )
        support.put(
            self.root, "fx/garbage/test_one.py", "def test_one():\n    assert True\n"
        )
        status, out, _err = self._run(
            (support.fx_suite("fx-garbage", "pytest", ".", ("fx/garbage",)),)
        )
        visible = support.visible(out)
        self.assertEqual(status, 1, visible)
        self.assertIn("FAIL no-counts: fx-garbage: not well-formed XML", visible)

    def test_suite_that_cannot_start(self) -> None:
        status, out, err = self._run(
            (support.fx_suite("fx-nowhere", "pytest", "nowhere", ()),)
        )
        self.assertEqual(err, [])
        self.assertEqual(status, 1)
        self.assertEqual(
            support.untimed(out),
            [
                f"seed={support.FIXTURE_SEED}",
                "suite fx-nowhere: counts unavailable",
                "FAIL cannot-start: fx-nowhere: working folder nowhere does not exist",
                "total: 0 passed, 0 failed, 0 skipped in 1 suites, 1 with problems",
                "RESULT: FAILED",
            ],
        )

    def test_timeout_kills_the_process_group(self) -> None:
        pid_path = self.root / "fx" / "slow" / "pid.txt"
        support.put(
            self.root,
            "fx/slow/test_slow.py",
            _IDENTITY_IMPORT + "import os\nimport time\nfrom pathlib import Path\n\n"
            "def test_slow():\n"
            f"    Path({str(pid_path)!r}).write_text(f'{{os.getpid()}} {{read_start(os.getpid())}}', encoding='utf-8')\n"
            "    time.sleep(60)\n",
        )
        started = time.monotonic()
        status, out, _err = self._run(
            (support.fx_suite("fx-slow", "pytest", ".", ("fx/slow",), timeout=10),)
        )
        self.assertLess(
            time.monotonic() - started,
            40.0,
            "the timed-out child was not killed before its 60 s sleep ended",
        )
        self.assertEqual(status, 1, out)
        self.assertIn(
            "FAIL timeout: fx-slow: no result within 10 s; the process group was killed",
            support.visible(out),
        )
        pid = self._await_pid(pid_path, 20)
        self._await_dead(pid, 5)

    def test_idle_hang_kills_the_child_and_the_grandchild(self) -> None:
        """An idle child and its grandchild, in one process group, are killed.

        Coverage of the process-group kill the runner already has. The fixture
        suite goes through ``run_tests`` and the real ``launch``. Both block
        on sleep. The suite fails with ``FAIL timeout`` naming its small
        limit, and both process ids are gone within the limit plus the
        margin, measured after both death checks.
        """
        child_path = self.root / "fx" / "idle" / "child.txt"
        grand_path = self.root / "fx" / "idle" / "grand.txt"
        support.put(
            self.root,
            "fx/idle/grandchild.py",
            _IDENTITY_IMPORT + "import os\nimport time\nfrom pathlib import Path\n"
            f"Path({str(grand_path)!r}).write_text(\n"
            "    f'{os.getpid()} {os.getpgid(0)} {read_start(os.getpid())}', encoding='utf-8'\n"
            ")\n"
            f"time.sleep({_IDLE_HANG_SLEEP_S})\n",
        )
        support.put(
            self.root,
            "fx/idle/test_idle.py",
            _IDENTITY_IMPORT + "import os\nimport subprocess\nimport sys\nimport time\n"
            "from pathlib import Path\n\n"
            "def test_idle():\n"
            f"    Path({str(child_path)!r}).write_text(\n"
            "        f'{os.getpid()} {os.getpgid(0)} {read_start(os.getpid())}', encoding='utf-8'\n"
            "    )\n"
            "    subprocess.Popen([sys.executable, 'fx/idle/grandchild.py'])\n"
            f"    deadline = time.monotonic() + {_IDLE_HANG_LIMIT_S}\n"
            f"    path = Path({str(grand_path)!r})\n"
            "    while not path.is_file() and time.monotonic() < deadline:\n"
            "        time.sleep(0.05)\n"
            f"    time.sleep({_IDLE_HANG_SLEEP_S})\n",
        )
        started = time.monotonic()
        status, out, _err = self._run(
            (
                support.fx_suite(
                    "fx-idle",
                    "pytest",
                    ".",
                    ("fx/idle",),
                    timeout=_IDLE_HANG_LIMIT_S,
                ),
            )
        )
        visible = support.visible(out)
        self.assertIn(
            "FAIL timeout: fx-idle: no result within "
            f"{_IDLE_HANG_LIMIT_S} s; the process group was killed",
            visible,
        )
        self.assertEqual(status, 1, out)
        self.assertIn("RESULT: FAILED", visible)
        self.assertTrue(child_path.is_file(), "child pid file missing")
        self.assertTrue(grand_path.is_file(), "grandchild pid file missing")
        child_pid, child_group = _pid_and_group(child_path)
        grand_pid, grand_group = _pid_and_group(grand_path)
        self.assertEqual(child_group, grand_group)
        self.assertNotEqual(child_pid.pid, grand_pid.pid)
        self._await_dead(child_pid, 5)
        self._await_dead(grand_pid, 5)
        self.assertLess(
            time.monotonic() - started,
            _IDLE_HANG_LIMIT_S + _IDLE_HANG_MARGIN_S,
            "the idle hang was not killed within the limit plus the margin",
        )

    def test_hosted_web_checks_timeout_prints_the_selected_limit(self) -> None:
        suite = run_tests.Suite("web-checks", "pytest", "web", (), 1800)
        seen: list[int] = []

        def fake_launch(
            cmd: Sequence[str], cwd: Path, env: Mapping[str, str], timeout: int
        ) -> run_tests_exec.Launched:
            seen.append(timeout)
            return run_tests_exec.Launched(status=None, output="", timed_out=True)

        original = run_tests_exec.launch
        run_tests_exec.launch = fake_launch
        try:
            with patch.dict(
                os.environ,
                {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted"},
                clear=True,
            ):
                status, out, _err = support.call(
                    ["--seed", support.FIXTURE_SEED],
                    (suite,),
                    self.root,
                    os.environ,
                )
        finally:
            run_tests_exec.launch = original
        self.assertEqual(seen, [1800])
        self.assertEqual(status, 1, out)
        self.assertIn(
            "FAIL timeout: web-checks: no result within 1800 s; "
            "the process group was killed",
            support.visible(out),
        )

    def test_custodian_part_launches_with_the_selected_limit(self) -> None:
        # N3: every custodian row must enforce both selected launch limits.
        parts = [
            suite
            for suite in run_tests.SUITES
            if suite.name.startswith("python-custodian-")
        ]
        hosted = {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted"}
        seen: list[int] = []

        def fake_launch(
            cmd: Sequence[str], cwd: Path, env: Mapping[str, str], timeout: int
        ) -> run_tests_exec.Launched:
            seen.append(timeout)
            return run_tests_exec.Launched(status=None, output="", timed_out=True)

        for part in parts:
            for environ, limit in ((hosted, 2400), ({}, 3600)):
                seen.clear()
                original = run_tests_exec.launch
                run_tests_exec.launch = fake_launch
                try:
                    with self.subTest(part=part.name, limit=limit):
                        status, out, _err = support.call(
                            ["--seed", support.FIXTURE_SEED],
                            (part,),
                            self.root,
                            {**support.parent_env(), **environ},
                        )
                        self.assertEqual(seen, [limit])
                        self.assertEqual(status, 1, out)
                        visible = support.visible(out)
                        self.assertIn(
                            f"FAIL timeout: {part.name}: no result within {limit} s; "
                            "the process group was killed",
                            visible,
                        )
                        # The share of the limit is printed against the selected limit.
                        self.assertTrue(
                            any(f"of {limit} s limit)" in line for line in out), out
                        )
                finally:
                    run_tests_exec.launch = original

    def test_hosted_limit_lets_a_slow_suite_finish_and_the_table_limit_kills_it(
        self,
    ) -> None:
        # Planted case of decision 0101: one suite that runs longer than its table
        # limit and shorter than its hosted limit passes on a hosted runner and is
        # still killed with FAIL timeout everywhere else.
        support.put(
            self.root,
            "fx/limit/test_limit.py",
            "import time\n\ndef test_limit():\n    time.sleep(8)\n",
        )
        suite = run_tests.Suite(
            "fx-limit", "pytest", ".", ("fx/limit",), 3, hosted_timeout=90
        )
        hosted = {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted"}
        status, out, _err = support.call(
            ["--seed", support.FIXTURE_SEED],
            (suite,),
            self.root,
            {**support.parent_env(), **hosted},
        )
        self.assertEqual(status, 0, out)
        self.assertIn("RESULT: PASSED", support.visible(out))
        status, out, _err = self._run((suite,))
        self.assertEqual(status, 1, out)
        self.assertIn(
            "FAIL timeout: fx-limit: no result within 3 s; the process group was killed",
            support.visible(out),
        )

    def test_unknown_kind_is_one_internal_error_line(self) -> None:
        suite = run_tests.Suite("fx-bogus", "bogus", ".", (), 5)
        status, out, _err = self._run((suite,))
        self.assertEqual(status, 1)
        visible = support.visible(out)
        index = visible.index("suite fx-bogus: counts unavailable")
        self.assertEqual(
            visible[index + 1],
            "FAIL internal-error: fx-bogus: ValueError: unknown suite kind: bogus",
        )
        self.assertFalse(any(line.startswith("--- output of ") for line in out))
        self.assertFalse(any(line.startswith("Traceback") for line in out))
        self.assertFalse(any(line.startswith("    File") for line in out))

    def test_unknown_kind_stops_before_any_child_environment(self) -> None:
        seen: list[str] = []
        original = run_tests_exec.child_env

        def spy(
            kind: str,
            parent: Mapping[str, str],
            seed: int,
            tmp: Path,
        ) -> dict[str, str]:
            seen.append(kind)
            return original(kind, parent, seed, tmp)

        run_tests_exec.child_env = spy
        try:
            status, out, _err = self._run(
                (run_tests.Suite("fx-bogus", "bogus", ".", (), 5),)
            )
        finally:
            run_tests_exec.child_env = original
        self.assertEqual(seen, [])
        self.assertEqual(status, 1)
        self.assertIn("unknown suite kind: bogus", "\n".join(out))

    def test_output_block_is_the_last_200_lines(self) -> None:
        prints = "\n".join(f"    print('N {index:04d}')" for index in range(1, 251))
        support.put(
            self.root,
            "fx/tail/test_tail.py",
            "def test_tail():\n" + prints + "\n    assert False\n",
        )
        status, out, _err = self._run(
            (support.fx_suite("fx-tail", "pytest", ".", ("fx/tail",)),)
        )
        self.assertEqual(status, 1, out)
        start = out.index("--- output of fx-tail (last 200 lines) ---")
        end = out.index("--- end of output of fx-tail ---")
        block = out[start + 1 : end]
        self.assertEqual(len(block), 200)
        self.assertNotIn("N 0001", block)
        self.assertTrue(block[-1].strip())

    def test_non_utf8_output_is_replaced(self) -> None:
        body = (
            "import sys\n\n"
            "def test_bytes(capsys):\n"
            "    with capsys.disabled():\n"
            "        sys.stdout.buffer.write(b'\\xff\\xfe raw\\n')\n"
            "        sys.stdout.buffer.flush()\n"
        )
        support.put(self.root, "fx/bytes/test_bytes.py", body + "    assert True\n")
        support.put(
            self.root,
            "fx/bytes-fail/test_bytes.py",
            body + "    assert False\n",
        )
        status, out, _err = self._run(
            (
                support.fx_suite("fx-bytes", "pytest", ".", ("fx/bytes",)),
                support.fx_suite("fx-bytes-fail", "pytest", ".", ("fx/bytes-fail",)),
            )
        )
        visible = support.visible(out)
        self.assertIn("suite fx-bytes: 1 passed, 0 failed, 0 skipped", visible)
        self.assertIn("FAIL tests-failed: fx-bytes-fail: 1 failed", visible)
        self.assertIn("\ufffd", "\n".join(out))
        self.assertFalse(
            any(line.startswith("FAIL internal-error:") for line in visible)
        )
        self.assertEqual(status, 1)

    def test_interrupt_kills_the_process_group(self) -> None:
        pid_path = self.root / "fx" / "intr" / "pid.txt"
        support.put(
            self.root,
            "fx/intr/test_intr.py",
            _IDENTITY_IMPORT + "import os\nimport time\nfrom pathlib import Path\n\n"
            "def test_intr():\n"
            f"    Path({str(pid_path)!r}).write_text(f'{{os.getpid()}} {{read_start(os.getpid())}}', encoding='utf-8')\n"
            "    time.sleep(60)\n",
        )
        suite = support.fx_suite("fx-intr", "pytest", ".", ("fx/intr",), timeout=30)
        started = time.monotonic()
        finished = threading.Event()
        child_started: list[float] = []
        worker = threading.Thread(
            target=self._interrupt_when_ready,
            args=(pid_path, started, suite.timeout, finished, child_started),
        )
        previous = signal.signal(signal.SIGINT, signal.default_int_handler)
        try:
            worker.start()
            try:
                status, out, _err = self._run((suite,))
            finally:
                finished.set()
                worker.join(timeout=5)
        except KeyboardInterrupt:
            self.fail(
                "SIGINT reached the test after the runner returned; "
                f"child-start seconds={child_started}; suite limit={suite.timeout} s"
            )
        finally:
            signal.signal(signal.SIGINT, previous)
        self.assertEqual(status, 1, out)
        self.assertIn(
            "FAIL interrupted",
            out,
            f"child-start seconds={child_started}; "
            f"runner elapsed={time.monotonic() - started:.3f} s; "
            f"suite limit={suite.timeout} s; output={out}",
        )
        self.assertFalse(any(line.startswith("Traceback") for line in out))
        pid = self._await_pid(pid_path, 2)
        self._await_dead(pid, 5)

    def _interrupt_when_ready(
        self,
        pid_path: Path,
        started: float,
        timeout: int,
        finished: threading.Event,
        child_started: list[float],
    ) -> None:
        # All times are monotonic seconds, sharing the suite's startup budget.
        deadline = started + timeout
        while time.monotonic() < deadline:
            if pid_path.is_file():
                child_started.append(time.monotonic() - started)
                if not finished.wait(0.2):
                    os.kill(os.getpid(), signal.SIGINT)
                return
            if finished.wait(0.05):
                return

    def _no_counts(self, name: str, args: tuple[str, ...], code: str) -> None:
        status, out, _err = self._run((support.fx_suite(name, "pytest", ".", args),))
        visible = support.visible(out)
        self.assertEqual(status, 1, visible)
        self.assertIn(f"suite {name}: counts unavailable", visible)
        self.assertIn(
            f"FAIL no-counts: {name}: exit status {code}; no result file was written",
            visible,
        )

    def _await_pid(self, path: Path, seconds: float) -> own.Remembered:
        deadline = time.time() + seconds
        while time.time() < deadline:
            if path.is_file() and path.read_text(encoding="utf-8").strip():
                record = own.remember(path)
                self.assertIsNotNone(record.start, "child identity missing")
                return record
            time.sleep(0.05)
        self.fail("pid file never appeared")
        raise AssertionError("unreachable")

    def _await_dead(self, pid: own.Remembered, seconds: float) -> None:
        deadline = time.time() + seconds
        while time.time() < deadline:
            if not own.alive(pid):
                return
            time.sleep(0.05)
        self.fail(f"process {pid.pid} still exists")

    def _run(
        self, suites: tuple[run_tests.Suite, ...]
    ) -> tuple[int, list[str], list[str]]:
        return support.call(
            ["--seed", support.FIXTURE_SEED],
            suites,
            self.root,
            support.parent_env(),
        )


class RunnerOwnership(unittest.TestCase):
    def test_T6_no_signal_after_collection(self) -> None:
        # The result constructor fails after communicate has collected a real child.
        with (
            patch.object(
                run_tests_exec, "Launched", side_effect=RuntimeError("after collect")
            ),
            patch.object(os, "killpg") as send,
        ):
            with self.assertRaisesRegex(RuntimeError, "^after collect$"):
                run_tests_exec.launch(
                    [sys.executable, "-I", "-c", "pass"], Path.cwd(), {}, 3
                )
            send.assert_not_called()
