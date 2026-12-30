#!/usr/bin/env python3
"""Black-box tests for scripts/check_capture_copies.py.

The real program runs in a child process on invented files in temporary
folders, except T8, which calls a module function in this process.
"""

from __future__ import annotations

import hashlib
import importlib.util
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Protocol, cast

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "check_capture_copies.py"

SUMMARY_OK = "checked capture copies: {n} file(s): OK"
SUMMARY_FAIL = "checked capture copies: {n} file(s): {k} failure(s)"
FIRST_SKIPPED = "first place not looked at"


class CheckerModule(Protocol):
    CHUNK_SIZE: int
    look_at: Callable[[Path], os.stat_result]

    def inspect_listed_file(self, root: Path, relative: str) -> str | None: ...


def load_module() -> CheckerModule:
    spec = importlib.util.spec_from_file_location("check_capture_copies", SCRIPT)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load check_capture_copies")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return cast(CheckerModule, module)


def digest_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def list_line(data: bytes, relative: str) -> str:
    return f"{digest_of(data)}  {relative}\n"


def write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def run_script(
    args: list[str], cwd: Path | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
    )


def stdout_lines(result: subprocess.CompletedProcess[str]) -> list[str]:
    if result.stdout == "":
        return []
    text = result.stdout[:-1] if result.stdout.endswith("\n") else result.stdout
    return text.split("\n")


def last_nonempty_line(result: subprocess.CompletedProcess[str]) -> str:
    combined = (result.stdout + result.stderr).splitlines()
    return combined[-1] if combined else ""


class CaptureCopyFixture:
    def __init__(self, folder: str) -> None:
        self.root = Path(folder)
        self.copy = self.root / "copy"
        self.first = self.root / "first"
        self.list_path = self.root / "hashes.txt"
        self.copy.mkdir()
        self.first.mkdir()
        self.files = {
            "alpha.txt": b"alpha-bytes",
            "nested/beta.txt": b"beta-bytes-here",
            "gamma.txt": b"gamma",
        }
        for relative, data in self.files.items():
            write_bytes(self.copy / relative, data)
            write_bytes(self.first / relative, data)
        self.write_list()

    def write_list(self, lines: list[str] | None = None) -> None:
        if lines is None:
            lines = [list_line(data, relative) for relative, data in self.files.items()]
        self.list_path.write_text("".join(lines), encoding="utf-8")

    def both_args(self) -> list[str]:
        return [
            "--list",
            str(self.list_path),
            "--copy",
            str(self.copy),
            "--first",
            str(self.first),
        ]

    def copy_args(self) -> list[str]:
        return ["--list", str(self.list_path), "--copy", str(self.copy)]

    def secrets(self) -> list[str]:
        names = list(self.files) + [Path(relative).name for relative in self.files]
        hashes = [digest_of(data) for data in self.files.values()]
        paths = [
            str(self.copy),
            str(self.first),
            str(self.list_path),
            str(self.root),
        ]
        return names + hashes + paths


class CheckCaptureCopiesTests(unittest.TestCase):
    def assert_no_leak(
        self, result: subprocess.CompletedProcess[str], secrets: list[str]
    ) -> None:
        blob = result.stdout + result.stderr
        for secret in secrets:
            if secret:
                self.assertNotIn(secret, blob)

    def test_t1_both_places_match(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            result = run_script(fixture.both_args())
            self.assertEqual(result.returncode, 0, result.stderr)
            lines = stdout_lines(result)
            self.assertEqual(lines, [SUMMARY_OK.format(n=3)])
            self.assertEqual(result.stderr, "")
            self.assert_no_leak(result, fixture.secrets())

    def test_t1_copy_alone(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            result = run_script(fixture.copy_args())
            self.assertEqual(result.returncode, 0, result.stderr)
            lines = stdout_lines(result)
            self.assertEqual(lines, [SUMMARY_OK.format(n=3), FIRST_SKIPPED])
            self.assertEqual(result.stderr, "")

    def test_t1_missing_argument_is_exit_2(self) -> None:
        result = run_script(["--copy", "somewhere"])
        self.assertEqual(result.returncode, 2)
        self.assertEqual(len(result.stderr.splitlines()), 1)
        self.assertNotIn("OK", last_nonempty_line(result))

    def test_t2_changed_byte_in_copy(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            target = fixture.copy / "nested/beta.txt"
            data = bytearray(target.read_bytes())
            data[0] = data[0] ^ 0x01
            target.write_bytes(bytes(data))
            result = run_script(fixture.both_args())
            self.assertEqual(result.returncode, 1)
            lines = stdout_lines(result)
            self.assertEqual(lines[:1], ["FAIL copy line 2: hash-differs"])
            self.assertEqual(lines[-1], SUMMARY_FAIL.format(n=3, k=1))
            self.assert_no_leak(result, fixture.secrets())

    def test_t2_changed_byte_in_first(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            target = fixture.first / "alpha.txt"
            data = bytearray(target.read_bytes())
            data[-1] = data[-1] ^ 0x01
            target.write_bytes(bytes(data))
            result = run_script(fixture.both_args())
            self.assertEqual(result.returncode, 1)
            lines = stdout_lines(result)
            self.assertEqual(lines[:1], ["FAIL first line 1: hash-differs"])
            self.assertEqual(lines[-1], SUMMARY_FAIL.format(n=3, k=1))

    def test_t3_missing_file_in_copy(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            (fixture.copy / "gamma.txt").unlink()
            result = run_script(fixture.copy_args())
            self.assertEqual(result.returncode, 1)
            lines = stdout_lines(result)
            self.assertEqual(lines[:1], ["FAIL copy line 3: missing"])
            self.assertEqual(lines[-2], SUMMARY_FAIL.format(n=3, k=1))
            self.assertEqual(lines[-1], FIRST_SKIPPED)

    def test_t3_empty_folder_as_copy(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            empty = fixture.root / "empty"
            empty.mkdir()
            result = run_script(
                ["--list", str(fixture.list_path), "--copy", str(empty)]
            )
            self.assertEqual(result.returncode, 1)
            lines = stdout_lines(result)
            self.assertEqual(
                lines[:3],
                [
                    "FAIL copy line 1: missing",
                    "FAIL copy line 2: missing",
                    "FAIL copy line 3: missing",
                ],
            )
            self.assertEqual(lines[-2], SUMMARY_FAIL.format(n=3, k=3))

    def test_t3_folder_where_file_should_be(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            (fixture.copy / "gamma.txt").unlink()
            (fixture.copy / "gamma.txt").mkdir()
            result = run_script(fixture.copy_args())
            self.assertEqual(result.returncode, 1)
            lines = stdout_lines(result)
            self.assertEqual(lines[:1], ["FAIL copy line 3: not-a-file"])
            self.assertEqual(lines[-2], SUMMARY_FAIL.format(n=3, k=1))

    def test_t4_extra_file_in_copy(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            write_bytes(fixture.copy / "extra.txt", b"extra")
            write_bytes(fixture.copy / ".hidden", b"hidden")
            result = run_script(fixture.copy_args())
            self.assertEqual(result.returncode, 1)
            lines = stdout_lines(result)
            self.assertEqual(lines[:1], ["FAIL copy: not-listed 2"])
            self.assertEqual(lines[-2], SUMMARY_FAIL.format(n=3, k=1))
            self.assert_no_leak(result, [*fixture.secrets(), "extra.txt", ".hidden"])

    def test_t4_extra_file_in_first_is_no_failure(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            write_bytes(fixture.first / "extra.txt", b"extra")
            result = run_script(fixture.both_args())
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(stdout_lines(result), [SUMMARY_OK.format(n=3)])

    def test_t5_link_to_the_right_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            target = fixture.copy / "alpha.txt"
            target.unlink()
            target.symlink_to(fixture.first / "alpha.txt")
            result = run_script(fixture.copy_args())
            self.assertEqual(result.returncode, 1)
            lines = stdout_lines(result)
            self.assertEqual(lines[:1], ["FAIL copy line 1: not-a-file"])
            self.assertEqual(lines[-2], SUMMARY_FAIL.format(n=3, k=1))

    def test_t5_folder_on_the_way_is_a_link(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            nested = fixture.copy / "nested"
            real = fixture.root / "real-nested"
            nested.rename(real)
            nested.symlink_to(real)
            result = run_script(fixture.copy_args())
            self.assertEqual(result.returncode, 1)
            lines = stdout_lines(result)
            self.assertEqual(lines[:1], ["FAIL copy line 2: not-a-file"])
            self.assertEqual(lines[-2], SUMMARY_FAIL.format(n=3, k=1))

    def test_t5_given_folder_is_a_link(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            linked = fixture.root / "copy-link"
            linked.symlink_to(fixture.copy)
            result = run_script(
                ["--list", str(fixture.list_path), "--copy", str(linked)]
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(len(result.stderr.splitlines()), 1)
            self.assertNotIn("OK", last_nonempty_line(result))
            self.assert_no_leak(result, [*fixture.secrets(), str(linked)])

    def test_t6_same_folder_twice(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            result = run_script(
                [
                    "--list",
                    str(fixture.list_path),
                    "--copy",
                    str(fixture.copy),
                    "--first",
                    str(fixture.copy),
                ]
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(len(result.stderr.splitlines()), 1)
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn("OK", last_nonempty_line(result))

    def test_t6_one_folder_inside_the_other(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            inner = fixture.copy / "inner-first"
            inner.mkdir()
            for relative, data in fixture.files.items():
                write_bytes(inner / relative, data)
            result = run_script(
                [
                    "--list",
                    str(fixture.list_path),
                    "--copy",
                    str(fixture.copy),
                    "--first",
                    str(inner),
                ]
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(len(result.stderr.splitlines()), 1)
            self.assertNotIn("OK", last_nonempty_line(result))

    def test_t6_hard_link_is_same_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            (fixture.copy / "alpha.txt").unlink()
            os.link(fixture.first / "alpha.txt", fixture.copy / "alpha.txt")
            result = run_script(fixture.both_args())
            self.assertEqual(result.returncode, 1)
            lines = stdout_lines(result)
            self.assertEqual(lines[:1], ["FAIL copy line 1: same-file"])
            self.assertEqual(lines[-1], SUMMARY_FAIL.format(n=3, k=1))

    def _assert_list_refused(
        self, payload: bytes, line_token: str | None = None
    ) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            fixture.list_path.write_bytes(payload)
            result = run_script(fixture.copy_args())
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
            self.assertEqual(len(result.stderr.splitlines()), 1)
            if line_token is not None:
                self.assertIn(line_token, result.stderr)
            self.assertNotIn("OK", last_nonempty_line(result))
            self.assertFalse(result.stdout.endswith(SUMMARY_OK.format(n=3) + "\n"))

    def test_t7_empty_list(self) -> None:
        self._assert_list_refused(b"")

    def test_t7_one_blank(self) -> None:
        digest = digest_of(b"alpha-bytes")
        self._assert_list_refused(f"{digest} alpha.txt\n".encode(), "1")

    def test_t7_capitals(self) -> None:
        digest = digest_of(b"alpha-bytes").upper()
        self._assert_list_refused(f"{digest}  alpha.txt\n".encode(), "1")

    def test_t7_sixty_three_characters(self) -> None:
        digest = digest_of(b"alpha-bytes")[:63]
        self._assert_list_refused(f"{digest}  alpha.txt\n".encode(), "1")

    def test_t7_absolute_path(self) -> None:
        digest = digest_of(b"alpha-bytes")
        self._assert_list_refused(f"{digest}  /alpha.txt\n".encode(), "1")

    def test_t7_dot_dot(self) -> None:
        digest = digest_of(b"alpha-bytes")
        self._assert_list_refused(f"{digest}  ../alpha.txt\n".encode(), "1")

    def test_t7_path_twice(self) -> None:
        digest = digest_of(b"alpha-bytes")
        payload = f"{digest}  alpha.txt\n{digest}  alpha.txt\n".encode()
        self._assert_list_refused(payload, "2")

    def test_t7_carriage_return(self) -> None:
        digest = digest_of(b"alpha-bytes")
        self._assert_list_refused(f"{digest}  alpha.txt\r\n".encode(), "1")

    def test_t7_no_line_feed_at_end(self) -> None:
        digest = digest_of(b"alpha-bytes")
        self._assert_list_refused(f"{digest}  alpha.txt".encode(), "1")

    def test_t7_not_utf8(self) -> None:
        digest = digest_of(b"alpha-bytes")
        payload = digest.encode() + b"  alpha.txt\n\xff\n"
        self._assert_list_refused(payload)

    def test_t8_unreadable_file(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("running as a user who can read everything")
        module = load_module()
        self.assertTrue(hasattr(module, "inspect_listed_file"))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "secret.bin"
            path.write_bytes(b"secret-bytes")
            path.chmod(0)
            try:
                word = module.inspect_listed_file(Path(folder), "secret.bin")
            finally:
                path.chmod(stat.S_IRUSR | stat.S_IWUSR)
            self.assertEqual(word, "unreadable")

    def test_t8_file_changed_between_looks(self) -> None:
        module = load_module()
        self.assertTrue(hasattr(module, "look_at"))
        self.assertTrue(hasattr(module, "inspect_listed_file"))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "changing.bin"
            path.write_bytes(b"before-bytes")
            original = module.look_at
            calls = {"n": 0}

            def flaky(target: Path) -> os.stat_result:
                calls["n"] += 1
                result = original(target)
                if calls["n"] == 1:
                    path.write_bytes(b"after-bytes-changed")
                return result

            module.look_at = flaky
            try:
                word = module.inspect_listed_file(Path(folder), "changing.bin")
            finally:
                module.look_at = original
            self.assertEqual(word, "changed")

    def test_t9_one_fault_of_each_kind(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            changed = bytearray((fixture.copy / "alpha.txt").read_bytes())
            changed[0] ^= 0x01
            (fixture.copy / "alpha.txt").write_bytes(bytes(changed))
            (fixture.copy / "gamma.txt").unlink()
            (fixture.copy / "nested/beta.txt").unlink()
            (fixture.copy / "nested/beta.txt").mkdir()
            write_bytes(fixture.copy / "extra.txt", b"extra")
            first_changed = bytearray((fixture.first / "alpha.txt").read_bytes())
            first_changed[-1] ^= 0x01
            (fixture.first / "alpha.txt").write_bytes(bytes(first_changed))
            (fixture.first / "gamma.txt").unlink()
            result = run_script(fixture.both_args())
            self.assertEqual(result.returncode, 1)
            lines = stdout_lines(result)
            self.assertEqual(
                lines,
                [
                    "FAIL copy line 1: hash-differs",
                    "FAIL first line 1: hash-differs",
                    "FAIL copy line 2: not-a-file",
                    "FAIL copy line 3: missing",
                    "FAIL first line 3: missing",
                    "FAIL copy: not-listed 1",
                    SUMMARY_FAIL.format(n=3, k=6),
                ],
            )
            leak_names = [
                *fixture.secrets(),
                "extra.txt",
                digest_of(bytes(changed)),
                digest_of(bytes(first_changed)),
            ]
            self.assert_no_leak(result, leak_names)

    def test_t10_run_writes_nothing_and_reads_last_byte(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            module = load_module()
            self.assertTrue(hasattr(module, "CHUNK_SIZE"))
            chunk = int(module.CHUNK_SIZE)
            big = b"A" * (chunk + 3)
            write_bytes(fixture.copy / "big.bin", big)
            write_bytes(fixture.first / "big.bin", big)
            fixture.files["big.bin"] = big
            fixture.write_list()
            before = snapshot_trees(fixture.copy, fixture.first)
            result = run_script(fixture.both_args())
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(stdout_lines(result), [SUMMARY_OK.format(n=4)])
            after = snapshot_trees(fixture.copy, fixture.first)
            self.assertEqual(before, after)
            bad = bytearray(big)
            bad[-1] = ord("B")
            (fixture.copy / "big.bin").write_bytes(bytes(bad))
            result = run_script(fixture.both_args())
            self.assertEqual(result.returncode, 1)
            lines = stdout_lines(result)
            self.assertEqual(lines[:1], ["FAIL copy line 4: hash-differs"])
            self.assertEqual(lines[-1], SUMMARY_FAIL.format(n=4, k=1))

    def test_r1_unlisted_links_count_as_not_listed(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            target_folder = fixture.root / "outside-folder"
            target_folder.mkdir()
            target_file = fixture.root / "outside-file.txt"
            target_file.write_bytes(b"outside")
            (fixture.copy / "link-folder").symlink_to(target_folder)
            (fixture.copy / "link-file").symlink_to(target_file)
            (fixture.copy / "link-none").symlink_to(fixture.root / "missing-target")
            result = run_script(fixture.copy_args())
            self.assertEqual(result.returncode, 1)
            lines = stdout_lines(result)
            self.assertEqual(lines[:1], ["FAIL copy: not-listed 3"])
            self.assertEqual(lines[-2], SUMMARY_FAIL.format(n=3, k=1))
            self.assertEqual(lines[-1], FIRST_SKIPPED)
            self.assert_no_leak(
                result,
                [
                    *fixture.secrets(),
                    "link-folder",
                    "link-file",
                    "link-none",
                    "outside-folder",
                    "outside-file.txt",
                    "missing-target",
                    digest_of(b"outside"),
                ],
            )

    def test_r2_unreadable_folder_with_unlisted_file(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("running as a user who can read everything")
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            hidden = fixture.copy / "closed-dir"
            hidden.mkdir()
            write_bytes(hidden / "secret-extra.txt", b"secret-extra")
            hidden.chmod(0)
            try:
                result = run_script(fixture.copy_args())
            finally:
                hidden.chmod(stat.S_IRWXU)
            self.assertEqual(result.returncode, 1)
            lines = stdout_lines(result)
            self.assertEqual(lines[:1], ["FAIL copy: unreadable-folder 1"])
            self.assertEqual(lines[-2], SUMMARY_FAIL.format(n=3, k=1))
            self.assertEqual(lines[-1], FIRST_SKIPPED)
            self.assert_no_leak(
                result,
                [
                    *fixture.secrets(),
                    "closed-dir",
                    "secret-extra.txt",
                    digest_of(b"secret-extra"),
                ],
            )

    def test_r2_unreadable_folder_with_listed_file(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("running as a user who can read everything")
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            nested = fixture.copy / "nested"
            nested.chmod(0)
            try:
                result = run_script(fixture.copy_args())
            finally:
                nested.chmod(stat.S_IRWXU)
            self.assertEqual(result.returncode, 1)
            lines = stdout_lines(result)
            self.assertEqual(
                lines,
                [
                    "FAIL copy line 2: unreadable",
                    "FAIL copy: unreadable-folder 1",
                    SUMMARY_FAIL.format(n=3, k=2),
                    FIRST_SKIPPED,
                ],
            )
            self.assert_no_leak(result, fixture.secrets())

    def test_r3_copy_inside_first_through_linked_way(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            inner = fixture.first / "inner-copy"
            fixture.copy.rename(inner)
            via = fixture.root / "via-first"
            via.symlink_to(fixture.first)
            result = run_script(
                [
                    "--list",
                    str(fixture.list_path),
                    "--copy",
                    str(via / "inner-copy"),
                    "--first",
                    str(fixture.first),
                ]
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(len(result.stderr.splitlines()), 1)
            self.assertNotIn("OK", last_nonempty_line(result))
            self.assert_no_leak(
                result,
                [*fixture.secrets(), str(inner), str(via), "via-first", "inner-copy"],
            )

    def test_r3_first_inside_copy_through_linked_way(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            inner = fixture.copy / "inner-first"
            inner.mkdir()
            for relative, data in fixture.files.items():
                write_bytes(inner / relative, data)
            via = fixture.root / "via-copy"
            via.symlink_to(fixture.copy)
            result = run_script(
                [
                    "--list",
                    str(fixture.list_path),
                    "--copy",
                    str(fixture.copy),
                    "--first",
                    str(via / "inner-first"),
                ]
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(len(result.stderr.splitlines()), 1)
            self.assertNotIn("OK", last_nonempty_line(result))
            self.assert_no_leak(
                result,
                [*fixture.secrets(), str(inner), str(via), "via-copy", "inner-first"],
            )

    def test_r3_same_folder_through_linked_way(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            via = fixture.root / "via-root"
            via.symlink_to(fixture.root)
            result = run_script(
                [
                    "--list",
                    str(fixture.list_path),
                    "--copy",
                    str(via / "copy"),
                    "--first",
                    str(fixture.copy),
                ]
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(len(result.stderr.splitlines()), 1)
            self.assertNotIn("OK", last_nonempty_line(result))
            self.assert_no_leak(result, [*fixture.secrets(), str(via), "via-root"])

    def test_r3_separate_folders_through_linked_way(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            via = fixture.root / "via-root"
            via.symlink_to(fixture.root)
            result = run_script(
                [
                    "--list",
                    str(fixture.list_path),
                    "--copy",
                    str(via / "copy"),
                    "--first",
                    str(via / "first"),
                ]
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(stdout_lines(result), [SUMMARY_OK.format(n=3)])
            self.assert_no_leak(result, [*fixture.secrets(), str(via), "via-root"])

    def test_r4_empty_list_is_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            result = run_script(["--list", "", "--copy", str(fixture.copy)])
            self.assertEqual(result.returncode, 2)
            self.assertEqual(len(result.stderr.splitlines()), 1)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("OK", last_nonempty_line(result))
            self.assert_no_leak(result, fixture.secrets())

    def test_r4_empty_copy_is_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            result = run_script(["--list", str(fixture.list_path), "--copy", ""])
            self.assertEqual(result.returncode, 2)
            self.assertEqual(len(result.stderr.splitlines()), 1)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("OK", last_nonempty_line(result))
            self.assert_no_leak(result, fixture.secrets())

    def test_r4_empty_first_is_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            result = run_script(
                [
                    "--list",
                    str(fixture.list_path),
                    "--copy",
                    str(fixture.copy),
                    "--first",
                    "",
                ]
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(len(result.stderr.splitlines()), 1)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("OK", last_nonempty_line(result))
            self.assertNotIn(FIRST_SKIPPED, result.stdout + result.stderr)
            self.assert_no_leak(result, fixture.secrets())

    def _assert_exit_2_one_line(
        self, result: subprocess.CompletedProcess[str], secrets: list[str]
    ) -> None:
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(len(result.stderr.splitlines()), 1)
        self.assertEqual(result.stdout, "")
        self.assertNotIn("OK", last_nonempty_line(result))
        self.assert_no_leak(result, secrets)

    def test_r6_unenterable_empty_folder_directly_in_copy(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("running as a user who can read everything")
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            closed = fixture.copy / "empty-closed"
            closed.mkdir()
            closed.chmod(0o400)
            try:
                result = run_script(fixture.copy_args())
            finally:
                closed.chmod(stat.S_IRWXU)
            self.assertEqual(result.returncode, 1)
            lines = stdout_lines(result)
            self.assertEqual(lines[:1], ["FAIL copy: unreadable-folder 1"])
            self.assertEqual(lines[-2], SUMMARY_FAIL.format(n=3, k=1))
            self.assertEqual(lines[-1], FIRST_SKIPPED)
            self.assert_no_leak(result, [*fixture.secrets(), "empty-closed"])

    def test_r6_unenterable_empty_folder_one_level_deeper(self) -> None:
        if os.geteuid() == 0:
            self.skipTest("running as a user who can read everything")
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            closed = fixture.copy / "nested" / "empty-closed"
            closed.mkdir()
            closed.chmod(0o400)
            try:
                result = run_script(fixture.copy_args())
            finally:
                closed.chmod(stat.S_IRWXU)
            self.assertEqual(result.returncode, 1)
            lines = stdout_lines(result)
            self.assertEqual(lines[:1], ["FAIL copy: unreadable-folder 1"])
            self.assertEqual(lines[-2], SUMMARY_FAIL.format(n=3, k=1))
            self.assertEqual(lines[-1], FIRST_SKIPPED)
            self.assert_no_leak(result, [*fixture.secrets(), "empty-closed"])

    def test_r7_copy_given_twice(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            missing = fixture.root / "missing-copy"
            result = run_script(
                [
                    "--list",
                    str(fixture.list_path),
                    "--copy",
                    str(missing),
                    "--copy",
                    str(fixture.copy),
                ]
            )
            self._assert_exit_2_one_line(
                result, [*fixture.secrets(), str(missing), "missing-copy"]
            )

    def test_r7_list_given_twice(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            missing = fixture.root / "missing-list.txt"
            result = run_script(
                [
                    "--list",
                    str(missing),
                    "--list",
                    str(fixture.list_path),
                    "--copy",
                    str(fixture.copy),
                ]
            )
            self._assert_exit_2_one_line(
                result, [*fixture.secrets(), str(missing), "missing-list.txt"]
            )

    def test_r7_first_given_twice(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            missing = fixture.root / "missing-first"
            result = run_script(
                [
                    "--list",
                    str(fixture.list_path),
                    "--copy",
                    str(fixture.copy),
                    "--first",
                    str(missing),
                    "--first",
                    str(fixture.first),
                ]
            )
            self._assert_exit_2_one_line(
                result, [*fixture.secrets(), str(missing), "missing-first"]
            )

    def test_r8_hard_link_to_another_line_is_same_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            same = b"shared-bytes"
            write_bytes(fixture.copy / "alpha.txt", same)
            write_bytes(fixture.copy / "gamma.txt", same)
            write_bytes(fixture.first / "alpha.txt", same)
            write_bytes(fixture.first / "gamma.txt", same)
            fixture.files["alpha.txt"] = same
            fixture.files["gamma.txt"] = same
            fixture.write_list()
            (fixture.copy / "alpha.txt").unlink()
            os.link(fixture.first / "gamma.txt", fixture.copy / "alpha.txt")
            result = run_script(fixture.both_args())
            self.assertEqual(result.returncode, 1)
            lines = stdout_lines(result)
            self.assertEqual(
                lines,
                [
                    "FAIL copy line 1: same-file",
                    SUMMARY_FAIL.format(n=3, k=1),
                ],
            )
            self.assert_no_leak(result, fixture.secrets())

    def test_r8_equal_real_copies_stay_ok(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            same = b"shared-bytes"
            write_bytes(fixture.copy / "alpha.txt", same)
            write_bytes(fixture.copy / "gamma.txt", same)
            write_bytes(fixture.first / "alpha.txt", same)
            write_bytes(fixture.first / "gamma.txt", same)
            fixture.files["alpha.txt"] = same
            fixture.files["gamma.txt"] = same
            fixture.write_list()
            result = run_script(fixture.both_args())
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(stdout_lines(result), [SUMMARY_OK.format(n=3)])
            self.assert_no_leak(result, fixture.secrets())

    def test_r9_listed_folder_becomes_file(self) -> None:
        module = load_module()
        raw = sys.modules["check_capture_copies"]
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            spare = fixture.copy / "spare"
            spare.mkdir()
            original = os.lstat

            def flaky(
                path: str | bytes | os.PathLike[str], *, dir_fd: int | None = None
            ) -> os.stat_result:
                info = original(path, dir_fd=dir_fd)
                target = Path(os.fsdecode(path))
                if target == spare and stat.S_ISDIR(info.st_mode):
                    spare.rmdir()
                    spare.write_bytes(b"now-a-file")
                    return original(path, dir_fd=dir_fd)
                return info

            os.lstat = flaky  # type: ignore[assignment]
            try:
                extra, unreadable = raw.extra_file_count(
                    fixture.copy, set(fixture.files)
                )
            finally:
                os.lstat = original
            self.assertEqual(unreadable, 0)
            self.assertGreaterEqual(extra, 1)
            self.assertTrue(hasattr(module, "extra_file_count"))

    def test_r9_listed_folder_becomes_link(self) -> None:
        module = load_module()
        raw = sys.modules["check_capture_copies"]
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            spare = fixture.copy / "spare"
            spare.mkdir()
            original = os.lstat
            seen = {"n": 0}

            def flaky(
                path: str | bytes | os.PathLike[str], *, dir_fd: int | None = None
            ) -> os.stat_result:
                info = original(path, dir_fd=dir_fd)
                target = Path(os.fsdecode(path))
                if target == spare and stat.S_ISDIR(info.st_mode):
                    seen["n"] += 1
                    if seen["n"] == 1:
                        spare.rmdir()
                        spare.symlink_to(fixture.first)
                        return info
                    return original(path, dir_fd=dir_fd)
                return info

            os.lstat = flaky  # type: ignore[assignment]
            try:
                extra, unreadable = raw.extra_file_count(
                    fixture.copy, set(fixture.files)
                )
            finally:
                os.lstat = original
            self.assertEqual(unreadable, 0)
            self.assertGreaterEqual(extra, 1)
            self.assertTrue(hasattr(module, "extra_file_count"))

    def test_r10_unencodable_list_path_is_unreadable(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            arabic = "ملف.txt"
            data = b"alpha-bytes"
            only = fixture.root / "copy-arabic"
            only.mkdir()
            write_bytes(only / arabic, data)
            digest = digest_of(data)
            list_path = fixture.root / "arabic-hashes.txt"
            list_path.write_text(f"{digest}  {arabic}\n", encoding="utf-8")
            env = os.environ.copy()
            env["LC_ALL"] = "C"
            env["PYTHONUTF8"] = "0"
            env["PYTHONCOERCECLOCALE"] = "0"
            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    "--list",
                    str(list_path),
                    "--copy",
                    str(only),
                ],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            lines = stdout_lines(result)
            self.assertEqual(lines[:1], ["FAIL copy line 1: unreadable"])
            self.assertTrue(lines[-2].startswith("checked capture copies: 1 file(s):"))
            self.assertIn("failure(s)", lines[-2])
            self.assertEqual(lines[-1], FIRST_SKIPPED)
            self.assertNotIn("Traceback", result.stdout + result.stderr)
            self.assertNotIn("OK", result.stdout)
            self.assert_no_leak(
                result,
                [
                    *fixture.secrets(),
                    arabic,
                    digest,
                    str(only),
                    str(list_path),
                    "copy-arabic",
                    "arabic-hashes.txt",
                ],
            )

    def test_r10_removed_present_folder_is_exit_2(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            gone = fixture.root / "gone"
            gone.mkdir()
            helper = (
                "import os, sys\n"
                "gone = sys.argv[1]\n"
                "os.chdir(gone)\n"
                "os.rmdir(gone)\n"
                "os.execv(sys.executable, [sys.executable, *sys.argv[2:]])\n"
            )
            result = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    helper,
                    str(gone),
                    str(SCRIPT),
                    "--list",
                    str(fixture.list_path),
                    "--copy",
                    ".",
                    "--first",
                    str(fixture.first),
                ],
                capture_output=True,
                text=True,
            )
            self._assert_exit_2_one_line(
                result, [*fixture.secrets(), str(gone), "gone"]
            )
            self.assertNotIn("Traceback", result.stdout + result.stderr)

    def test_r11_unknown_and_shortened_arguments(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            stray = str(fixture.root / "stray-absolute")
            unknown = run_script([*fixture.copy_args(), "--other", "value-here"])
            self._assert_exit_2_one_line(
                unknown, [*fixture.secrets(), "--other", "value-here"]
            )
            self.assertNotIn("--other", unknown.stderr)
            self.assertNotIn("value-here", unknown.stderr)
            positional = run_script([*fixture.copy_args(), stray])
            self._assert_exit_2_one_line(
                positional, [*fixture.secrets(), stray, "stray-absolute"]
            )
            self.assertNotIn(stray, positional.stderr)
            shortened = run_script(
                [
                    "--firs",
                    str(fixture.first),
                    "--list",
                    str(fixture.list_path),
                    "--copy",
                    str(fixture.copy),
                ]
            )
            self._assert_exit_2_one_line(shortened, [*fixture.secrets(), "--firs"])
            self.assertNotIn("--firs", shortened.stderr)

    def test_r12_folder_name_that_cannot_be_looked_at(self) -> None:
        raw = sys.modules.get("check_capture_copies")
        if raw is None:
            load_module()
            raw = sys.modules["check_capture_copies"]
        with tempfile.TemporaryDirectory() as folder:
            fixture = CaptureCopyFixture(folder)
            nested = fixture.copy / "nested"
            original = os.lstat

            def flaky(
                path: str | bytes | os.PathLike[str], *, dir_fd: int | None = None
            ) -> os.stat_result:
                target = Path(os.fsdecode(path))
                if target == nested:
                    raise PermissionError("planted look failure")
                return original(path, dir_fd=dir_fd)

            os.lstat = flaky  # type: ignore[assignment]
            try:
                extra, unreadable = raw.extra_file_count(
                    fixture.copy, set(fixture.files)
                )
                code, lines = raw.run_check(raw.parse_args(fixture.copy_args()))
            finally:
                os.lstat = original
            self.assertEqual(extra, 0)
            self.assertEqual(unreadable, 1)
            self.assertEqual(code, 1)
            self.assertIn("FAIL copy: unreadable-folder 1", lines)

    def test_r13_mtime_alone_between_looks_is_changed(self) -> None:
        module = load_module()
        self.assertTrue(hasattr(module, "look_at"))
        self.assertTrue(hasattr(module, "inspect_listed_file"))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "changing.bin"
            path.write_bytes(b"same-size")
            original = module.look_at
            calls = {"n": 0}

            def flaky(target: Path) -> os.stat_result:
                calls["n"] += 1
                result = original(target)
                if calls["n"] == 1:
                    later = result.st_mtime + 2
                    os.utime(path, (later, later))
                return result

            module.look_at = flaky
            try:
                word = module.inspect_listed_file(Path(folder), "changing.bin")
            finally:
                module.look_at = original
            self.assertEqual(word, "changed")
            self.assertEqual(path.read_bytes(), b"same-size")


def snapshot_trees(*roots: Path) -> dict[str, tuple[bytes, int, int]]:
    snapshot: dict[str, tuple[bytes, int, int]] = {}
    for root in roots:
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            dirnames.sort()
            for name in sorted(filenames):
                path = Path(dirpath) / name
                info = path.lstat()
                key = str(path)
                if stat.S_ISLNK(info.st_mode):
                    snapshot[key] = (
                        os.readlink(path).encode(),
                        info.st_mtime_ns,
                        info.st_size,
                    )
                elif stat.S_ISREG(info.st_mode):
                    snapshot[key] = (path.read_bytes(), info.st_mtime_ns, info.st_size)
            for name in sorted(dirnames):
                path = Path(dirpath) / name
                info = path.lstat()
                snapshot[str(path)] = (b"", info.st_mtime_ns, info.st_size)
    return snapshot


if __name__ == "__main__":
    unittest.main()
