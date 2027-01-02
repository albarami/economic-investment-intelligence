"""Plant-harness tests for S0-T07."""

from __future__ import annotations

import fcntl
import io
import mmap
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import ci_support as support

import ci_plant_cases as cases
import ci_plant_workspace as scratch
import ci_plants as plants


class PlantHarness(unittest.TestCase):
    def test_type_check_prepares_engine_in_each_scratch_copy(self) -> None:
        home, env = support.temp_home(self)
        case = next(case for case in cases.CASES if case.command == cases.MYPY)
        for name in ("clean", "planted"):
            with self.subTest(copy=name):
                copy = home / name
                with patch.object(plants, "execute", return_value=(0, "synced")) as run:
                    plants.prepare(copy, support.ROOT, case, env)
                run.assert_called_once_with(
                    [
                        "uv",
                        "sync",
                        "--managed-python",
                        "--all-packages",
                        "--locked",
                        "--group",
                        "engine",
                    ],
                    copy,
                    env,
                    plants.SETUP_TIMEOUT_SECONDS,
                )

    def test_failed_engine_sync_stops_before_type_check(self) -> None:
        home, env = support.temp_home(self)
        case = next(case for case in cases.CASES if case.command == cases.MYPY)
        with patch.object(plants, "make_copy", return_value=home / "copy"):
            with patch.object(plants, "execute", return_value=(1, "sync failed")):
                with patch.object(
                    plants, "run_check", return_value=(1, "failed")
                ) as check:
                    reason = plants.run_case(
                        case, support.ROOT, home / "scratch", env, {}
                    )
        check.assert_not_called()
        self.assertIn("engine sync failed (status 1)", reason or "")

    def test_exact_sixteen_cases(self) -> None:
        self.assertEqual(len(cases.CASES), 17)
        self.assertEqual(len(cases.CLASSES), 17)
        self.assertEqual(len({case.check for case in cases.CASES}), 17)
        self.assertEqual(len({case.name for case in cases.CASES}), 17)
        self.assertEqual(tuple(case.check for case in cases.CASES), cases.CLASSES)

    def test_one_case_per_guard(self) -> None:
        plants.validate_cases(cases.CASES)
        planted = (
            *cases.CASES[:-1],
            replace(cases.CASES[-1], check=cases.CASES[0].check),
        )
        with self.assertRaises(plants.PlantError):
            plants.validate_cases(planted)
        repeated_name = (
            *cases.CASES[:-1],
            replace(cases.CASES[-1], name=cases.CASES[0].name),
        )
        with self.assertRaises(plants.PlantError):
            plants.validate_cases(repeated_name)
        unregistered = (
            *cases.CASES[:-1],
            replace(cases.CASES[-1], plant="unregistered-plant"),
        )
        with self.assertRaises(plants.PlantError):
            plants.validate_cases(unregistered)

    def test_broken_case_table_stops_the_run_before_any_case(self) -> None:
        planted = (
            *cases.CASES[:-1],
            replace(cases.CASES[-1], check=cases.CASES[0].check),
        )
        with patch.object(cases, "CASES", planted):
            with patch.object(plants, "run_case") as run_case:
                with self.assertRaises(plants.PlantError):
                    plants.run_all(support.ROOT, {}, io.StringIO(), io.StringIO())
        run_case.assert_not_called()

    def test_copy_destination_that_resolves_to_the_root_is_refused(self) -> None:
        for destination_kind in ("root", "symlink", "parent"):
            with self.subTest(destination_kind=destination_kind):
                home, env = support.temp_home(self)
                root = support.history_repo(home, env)
                link = home / "root-link"
                link.symlink_to(root, target_is_directory=True)
                destination = {
                    "root": root,
                    "symlink": link,
                    "parent": root.parent,
                }[destination_kind]
                with self.assertRaises(plants.PlantError):
                    plants.make_copy(root, destination, env)

    def test_clean_before_plant(self) -> None:
        home, env = support.temp_home(self)
        controls: dict[tuple[str, str], tuple[int, str]] = {}
        case = cases.CASES[0]
        with patch.object(plants, "make_copy", return_value=home / "copy"):
            with patch.object(plants, "prepare"):
                with patch.object(
                    plants, "run_check", return_value=(1, "failed control")
                ):
                    reason = plants.run_case(
                        case, support.ROOT, home / "scratch", env, controls
                    )
        self.assertIsNotNone(reason)
        self.assertIn("clean copy failed", reason or "")

    def test_scratch_only_writes(self) -> None:
        home, env = support.temp_home(self)
        case = cases.CASES[0]
        controls: dict[tuple[str, str], tuple[int, str]] = {}
        destinations: list[Path] = []

        def _copy(root: Path, destination: Path, environment: dict[str, str]) -> Path:
            if destination == support.ROOT or destination.is_relative_to(
                support.ROOT / ".git"
            ):
                raise AssertionError("wrote to the real checkout")
            destinations.append(destination)
            destination.mkdir(parents=True, exist_ok=True)
            return destination

        with patch.object(plants, "make_copy", side_effect=_copy):
            with patch.object(plants, "prepare"):
                with patch.object(
                    plants,
                    "run_check",
                    side_effect=[(0, "clean"), (1, case.expect)],
                ):
                    with patch.object(cases, "git"):
                        with patch.dict(
                            cases.PLANTS, {case.plant: lambda *_a, **_k: None}
                        ):
                            reason = plants.run_case(
                                case, support.ROOT, home / "scratch", env, controls
                            )
        self.assertIsNone(reason)
        self.assertEqual(len(destinations), 2)

    def test_planted_copy_that_passes_is_reported(self) -> None:
        home, env = support.temp_home(self)
        case = cases.CASES[0]
        controls: dict[tuple[str, str], tuple[int, str]] = {}
        with patch.object(plants, "make_copy", return_value=home / "copy"):
            with patch.object(plants, "prepare"):
                with patch.object(
                    plants,
                    "run_check",
                    side_effect=[(0, "clean"), (0, "planted ok")],
                ):
                    with patch.object(cases, "git"):
                        with patch.dict(
                            cases.PLANTS, {case.plant: lambda *_a, **_k: None}
                        ):
                            reason = plants.run_case(
                                case, support.ROOT, home / "scratch", env, controls
                            )
        self.assertIsNotNone(reason)
        self.assertIn("the planted copy passed", reason or "")

    def test_failure_without_the_evidence_line_is_reported(self) -> None:
        home, env = support.temp_home(self)
        case = cases.CASES[0]
        controls: dict[tuple[str, str], tuple[int, str]] = {}
        with patch.object(plants, "make_copy", return_value=home / "copy"):
            with patch.object(plants, "prepare"):
                with patch.object(
                    plants,
                    "run_check",
                    side_effect=[(0, "clean"), (1, "failed without evidence")],
                ):
                    with patch.object(cases, "git"):
                        with patch.dict(
                            cases.PLANTS, {case.plant: lambda *_a, **_k: None}
                        ):
                            reason = plants.run_case(
                                case, support.ROOT, home / "scratch", env, controls
                            )
        self.assertIsNotNone(reason)
        self.assertIn("was not printed", reason or "")

    def test_totals_and_exit(self) -> None:
        out = io.StringIO()
        err = io.StringIO()
        with patch.object(
            plants,
            "run_case",
            side_effect=[None] * len(cases.CASES),
        ):
            status = plants.run_all(support.ROOT, {}, out, err)
        self.assertEqual(status, 0)
        text = out.getvalue()
        self.assertIn("plants: 17 cases, 17 blocked, 0 failed", text)
        self.assertIn("RESULT: PASSED", text)
        out_fail = io.StringIO()
        err_fail = io.StringIO()
        with patch.object(
            plants,
            "run_case",
            side_effect=[None] * (len(cases.CASES) - 1) + ["planted copy passed"],
        ):
            status_fail = plants.run_all(support.ROOT, {}, out_fail, err_fail)
        self.assertEqual(status_fail, 1)
        self.assertIn("plants: 17 cases, 16 blocked, 1 failed", out_fail.getvalue())
        self.assertIn("RESULT: FAILED", out_fail.getvalue())
        self.assertIn("FAIL plant", err_fail.getvalue())
        self.assertIn(cases.CASES[-1].name, err_fail.getvalue())

    def test_completed_case_copy_is_removed_before_next_case(self) -> None:
        seen: list[Path] = []

        def run_case(
            _case: cases.Case,
            _root: Path,
            scratch: Path,
            _env: dict[str, str],
            _controls: dict[tuple[str, str], tuple[int, str]],
        ) -> str | None:
            for previous in seen:
                self.assertFalse(previous.exists(), "prior case still consumes disk")
            scratch.mkdir(parents=True, exist_ok=True)
            (scratch / "copy").write_bytes(b"disposable")
            seen.append(scratch)
            return "expected failure" if len(seen) == 1 else None

        with patch.object(plants, "run_case", side_effect=run_case):
            status = plants.run_all(support.ROOT, {}, io.StringIO(), io.StringIO())
        self.assertEqual(status, 1)
        self.assertEqual(len(seen), len(cases.CASES))
        self.assertTrue(all(not path.exists() for path in seen))

    def test_usage(self) -> None:
        status, _stdout, stderr = support.run_module("ci_plants.py", ["wrong"])
        self.assertEqual(status, 2)
        self.assertIn("usage: ci_plants.py run", stderr)


class PlantRecovery(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "checkout"
        self.root.mkdir()
        self.temp = self.base / "tmp"
        self.temp.mkdir()
        self.enterContext(patch.object(tempfile, "tempdir", str(self.temp)))

    def worker(self, source: str) -> subprocess.Popen[str]:
        child = subprocess.Popen(
            [sys.executable, "-B", "-c", source, str(self.root)],
            cwd=Path(plants.__file__).parent,
            env={**os.environ, "TMPDIR": str(self.temp)},
            stdout=subprocess.PIPE,
            text=True,
        )
        assert child.stdout is not None
        self.addCleanup(child.stdout.close)
        self.addCleanup(child.wait, timeout=10)
        self.addCleanup(child.kill)
        return child

    def start(self) -> tuple[subprocess.Popen[str], Path]:
        # Pause inside the actual run_all path, with a partially copied case.
        child = self.worker(
            """
import io, signal, sys
from pathlib import Path
import ci_plants as plants
def wait(case, root, scratch, environment, controls):
    (scratch / "copy").write_text("partial")
    print(scratch.parent, flush=True)
    signal.pause()
plants.run_case = wait
plants.run_all(Path(sys.argv[1]), {}, io.StringIO(), io.StringIO())
"""
        )
        assert child.stdout is not None
        name = child.stdout.readline().strip()
        self.assertTrue(name)
        path = Path(name)
        self.assertTrue(path.is_relative_to(self.temp))
        return child, path

    def crash(self) -> Path:
        child, path = self.start()
        child.kill()
        self.assertEqual(child.wait(timeout=10), -signal.SIGKILL)
        self.assertTrue(path.exists())
        return path

    def restart(self) -> None:
        child = self.worker(
            """
import io, sys
from pathlib import Path
import ci_plants as plants
plants.run_case = lambda *_: None
sys.exit(plants.run_all(Path(sys.argv[1]), {}, io.StringIO(), sys.stderr))
"""
        )
        self.assertEqual(child.wait(timeout=10), 0)

    def test_crash_recovered_on_fresh_run_but_live_run_untouched(self) -> None:
        child, current = self.start()
        abandoned = self.crash()
        self.restart()
        self.assertFalse(abandoned.exists())
        self.assertTrue(current.is_dir())
        self.assertIsNone(child.poll())

    def test_exception_releases_current_run(self) -> None:
        roots: list[Path] = []

        def fail(_case: cases.Case, _root: Path, scratch: Path, *_: object) -> None:
            roots.append(scratch.parent)
            raise RuntimeError("synthetic exception")

        with patch.object(plants, "run_case", side_effect=fail):
            with self.assertRaisesRegex(RuntimeError, "synthetic exception"):
                plants.run_all(self.root, {}, io.StringIO(), io.StringIO())
        self.assertEqual(len(roots), 1)
        self.assertFalse(roots[0].exists())

    def test_recovery_interrupted_mid_removal_can_restart(self) -> None:
        abandoned = self.crash()
        child = self.worker(
            """
import os, signal, sys
from pathlib import Path
import ci_plant_workspace as guard
from ci_plant_workspace import workspace
remove = guard._remove
def interrupted(*args, **kwargs):
    remove(*args, **kwargs)
    os.kill(os.getpid(), signal.SIGKILL)
guard._remove = interrupted
with workspace(Path(sys.argv[1])):
    sys.exit(3)
"""
        )
        self.assertEqual(child.wait(timeout=10), -signal.SIGKILL)
        self.assertEqual(len(list(abandoned.iterdir())), 1)
        self.restart()
        self.assertFalse(abandoned.exists())

    def test_dead_parent_does_not_imply_unused_workspace(self) -> None:
        child, path = self.start()
        with subprocess.Popen(
            [sys.executable, "-B", "-c", "import signal; signal.pause()"], cwd=path
        ) as checker:
            try:
                child.kill()
                child.wait(timeout=10)
                self.restart()
                self.assertTrue(path.exists())
            finally:
                checker.kill()
        self.restart()
        self.assertFalse(path.exists())

    def test_locked_workspace_retried_only_after_unlock(self) -> None:
        path = self.crash()
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            self.restart()
            self.assertTrue(path.exists())
        finally:
            os.close(fd)
        self.restart()
        self.assertFalse(path.exists())

    def test_no_cleanup_from_prefix_or_untrusted_tag(self) -> None:
        path = self.crash()
        original = path.with_name("original")
        path.rename(original)
        path.mkdir(mode=0o700)
        (path / "config").mkdir()
        sentinel = path / "config" / "wanted"
        sentinel.write_text("preserve")
        legacy = self.temp / "eii-plants-old"
        legacy.mkdir()
        for tag in (None, b"wrong", os.getxattr(original, scratch.TAG)):
            if tag is not None:
                os.setxattr(path, scratch.TAG, tag)
            self.restart()
            self.assertEqual(sentinel.read_text(), "preserve")
            self.assertTrue(original.is_dir())
            self.assertTrue(legacy.is_dir())

    def test_substituted_links_and_malformed_trees_are_held(self) -> None:
        foreign = self.base / "foreign"
        foreign.mkdir()
        sentinel = foreign / "notes"
        sentinel.write_text("preserve")
        symlink = self.crash()
        symlink.rename(symlink.with_name("original"))
        symlink.symlink_to(foreign, target_is_directory=True)
        altered = self.crash()
        (altered / "case-1234abcd").symlink_to(foreign, target_is_directory=True)
        unknown = self.crash()
        (unknown / "notes").write_text("unique")
        self.restart()
        self.assertTrue(symlink.is_symlink())
        self.assertTrue((altered / "case-1234abcd").is_symlink())
        self.assertEqual((unknown / "notes").read_text(), "unique")
        self.assertEqual(sentinel.read_text(), "preserve")

    def test_other_checkout_and_other_temp_area_are_untouched(self) -> None:
        path = self.crash()
        other = self.base / "second"
        other.mkdir()
        with scratch.workspace(other):
            self.assertTrue(path.is_dir())
        with (
            patch.object(tempfile, "tempdir", str(other)),
            scratch.workspace(self.root),
        ):
            self.assertTrue(path.is_dir())
        self.restart()
        self.assertFalse(path.exists())

    def test_unsafe_namespace_refused(self) -> None:
        live = self.crash()
        namespace = live.parent
        namespace.chmod(0o755)
        with self.assertRaises(OSError), scratch.workspace(self.root):
            self.fail("shared workspace")
        moved = namespace.rename(self.base / "moved")
        namespace.symlink_to(moved, target_is_directory=True)
        with self.assertRaises(OSError), scratch.workspace(self.root):
            self.fail("followed namespace symlink")
        self.assertTrue((moved / live.name).exists())

    def test_mount_or_inaccessible_activity_blocks_recovery(self) -> None:
        for check in ("_mounted", "_unused"):
            path = self.crash()
            with patch.object(scratch, check, side_effect=PermissionError):
                scratch._recover(path.parent, self.open_directory(path.parent))
            self.assertTrue(path.exists())
        self.restart()
        self.assertFalse(path.exists())

    def open_directory(self, path: Path) -> int:
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, fd)
        return fd

    def test_moved_namespace_and_substituted_case_survive_restart(self) -> None:
        path = self.crash()
        checkout = self.base / "replacement"
        checkout.mkdir()
        with scratch.workspace(checkout) as other:
            original = other.parent
        original.rmdir()
        path.parent.rename(original)
        with scratch.workspace(checkout):
            self.assertTrue((original / path.name).exists())
        original.rename(path.parent)
        case = next(path.glob("case-*"))
        case.rename(self.base / "kept")
        case.mkdir(mode=0o700)
        (case / "notes").write_text("wanted")
        self.restart()
        self.assertEqual((case / "notes").read_text(), "wanted")

    def test_live_mapped_copy_survives_restart(self) -> None:
        path = self.crash()
        with next(path.glob("case-*/copy")).open("rb") as src:
            mapping = mmap.mmap(src.fileno(), 0, access=mmap.ACCESS_READ, trackfd=False)
        with mapping:
            self.restart()
            self.assertTrue(path.exists())
        self.restart()
        self.assertFalse(path.exists())

    def check_held(self, attack: Callable[[Path], None]) -> Path:
        out, err = io.StringIO(), io.StringIO()
        paths: list[Path] = []

        def hold(_case: cases.Case, _root: Path, path: Path, *_: object) -> None:
            paths.append(path)
            attack(path)

        with patch.object(plants, "run_case", side_effect=hold):
            self.assertEqual(plants.run_all(self.root, {}, out, err), 1)
        self.assertNotIn("RESULT: PASSED", out.getvalue())
        self.assertIn("scratch", err.getvalue())
        self.assertIn(cases.CASES[len(paths) - 1].name, err.getvalue())
        self.assertIn(f"{len(cases.CASES) - len(paths)} cases not run", err.getvalue())
        self.assertIn("ScratchError", err.getvalue())
        self.assertIn(paths[0].parent.name, err.getvalue())
        if not (paths[0].parent / "wanted").exists():
            self.assertIn(paths[0].name, err.getvalue())
            self.assertIn("caused by", err.getvalue())
        return paths[0]

    def test_case_replacement_never_deleted(self) -> None:
        def replace_case(path: Path) -> None:
            path.rename(self.base / "moved")
            path.mkdir(mode=0o700)
            (path / "wanted").write_text("preserve")

        case = self.check_held(replace_case)
        self.assertEqual((case / "wanted").read_text(), "preserve")

    def test_mount_and_unrecognized_root_block_success(self) -> None:
        with patch.object(scratch, "_mounted", return_value=True):
            case = self.check_held(lambda path: (path / "kept").touch())
        self.assertTrue((case / "kept").is_file())
        case = self.check_held(lambda path: (path.parent / "wanted").touch())
        self.assertTrue((case.parent / "wanted").is_file())

    def test_active_checker_blocks_normal_completion(self) -> None:
        def start_checker(path: Path) -> None:
            checker = subprocess.Popen(
                [sys.executable, "-B", "-c", "import signal; signal.pause()"], cwd=path
            )
            self.addCleanup(checker.wait, timeout=10)
            self.addCleanup(checker.kill)

        self.assertTrue(self.check_held(start_checker).exists())

    def test_restart_rechecks_case_between_validation_and_removal(self) -> None:
        path = self.crash()
        case = next(path.glob("case-*"))
        remove = scratch._remove

        def swap(parent: int, entry: Path, fd: int) -> None:
            if entry == case:
                entry.rename(self.base / "moved")
                entry.mkdir(mode=0o700)
                (entry / "wanted").write_text("preserve")
            remove(parent, entry, fd)

        with patch.object(scratch, "_remove", side_effect=swap):
            scratch._recover(path.parent, self.open_directory(path.parent))
        self.assertEqual((case / "wanted").read_text(), "preserve")
        self.assertTrue((self.base / "moved" / "copy").exists())

    def test_shared_case_and_own_handles_block_release(self) -> None:
        path = self.crash()
        case = next(path.glob("case-*"))
        case.chmod(0o755)
        self.restart()
        self.assertTrue(case.exists())
        case.chmod(0o700)
        with (case / "copy").open("rb") as handle:
            scratch._recover(path.parent, self.open_directory(path.parent))
            self.assertTrue(case.is_dir())
            self.assertEqual(handle.read(), b"partial")
        self.restart()
        self.assertFalse(path.exists())

    def test_unmarked_abandoned_run_is_reported_and_retained(self) -> None:
        path = self.crash()
        os.removexattr(path, scratch.TAG)
        err = io.StringIO()
        with patch.object(plants, "run_case", return_value=None):
            self.assertEqual(plants.run_all(self.root, {}, io.StringIO(), err), 0)
        self.assertTrue(path.is_dir())
        self.assertIn(path.name, err.getvalue())
        self.assertIn("held", err.getvalue())
        self.assertIn("Error", err.getvalue())
        self.assertEqual(err.getvalue().count(path.name), 1)

    def test_nondumpable_process_strictly_before_and_after_start(self) -> None:
        # The child only controls its own dumpability, and exits on stdin EOF.
        program = """
import ctypes, sys
if ctypes.CDLL(None).prctl(4, 0, 0, 0, 0) != 0:
    raise RuntimeError("cannot set PR_SET_DUMPABLE")
print("ready", flush=True)
sys.stdin.read()
"""
        for older in (True, False):
            with (
                self.subTest(older=older),
                subprocess.Popen(
                    [sys.executable, "-B", "-c", program],
                    stdout=subprocess.PIPE,
                    stdin=subprocess.PIPE,
                ) as child,
            ):
                assert child.stdout is not None
                self.assertEqual(child.stdout.readline(), b"ready\n")
                proc = Path("/proc") / str(child.pid)
                ticks = int((proc / "stat").read_text().rsplit(")", 1)[1].split()[19])
                born = ticks // os.sysconf("SC_CLK_TCK") + int(older)
                while time.clock_gettime(time.CLOCK_BOOTTIME) < born:
                    time.sleep(0.01)
                with patch.object(Path, "iterdir", return_value=iter([proc])):
                    if older:
                        self.assertTrue(scratch._unused(self.root, born, -1))
                    else:
                        with self.assertRaises(PermissionError):
                            scratch._unused(self.root, born, -1)

    def test_observable_older_process_still_blocks_cleanup(self) -> None:
        proc = Path("/proc") / str(os.getpid())
        with (
            patch.object(Path, "iterdir", return_value=iter([proc])),
            patch.object(Path, "readlink", return_value=self.root),
        ):
            self.assertFalse(scratch._unused(self.root, 2**48, -1))

    def test_start_tick_on_boundary_does_not_prove_age(self) -> None:
        stat = "123 (name contains ) and space) S " + "0 " * 18
        with patch.object(os, "sysconf", return_value=100):
            for value, older in ((999, True), (1000, False), (1001, False)):
                with patch.object(
                    Path, "read_bytes", return_value=f"{stat}{value}".encode()
                ):
                    self.assertEqual(scratch._predates(self.root, 10), older)

    def test_unreadable_task_requires_exit_proof(self) -> None:
        with subprocess.Popen(
            [sys.executable, "-B", "-c", "import signal; signal.pause()"]
        ) as checker:
            proc = Path("/proc") / str(checker.pid)
            try:
                with (
                    patch.object(Path, "iterdir", return_value=iter([proc])),
                    patch.object(Path, "readlink", side_effect=PermissionError),
                    patch.object(scratch, "_predates", return_value=False),
                ):
                    with self.assertRaises(PermissionError):
                        scratch._unused(self.root, 0, -1)
                checker.kill()
                os.waitid(os.P_PID, checker.pid, os.WEXITED | os.WNOWAIT)
                with (
                    patch.object(Path, "iterdir", return_value=iter([proc])),
                    patch.object(Path, "readlink", side_effect=PermissionError),
                    patch.object(scratch, "_predates", return_value=False),
                ):
                    self.assertTrue(scratch._unused(self.root, 0, -1))
            finally:
                checker.kill()
