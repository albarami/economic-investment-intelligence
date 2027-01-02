"""The register history guard, exercised only on invented inputs and repositories."""

from __future__ import annotations

import gzip
import hashlib
import io
import os
import re
import subprocess
import sys
import unittest
from collections.abc import Mapping
from contextlib import redirect_stderr, redirect_stdout
from functools import partial
from itertools import product
from pathlib import Path
from types import SimpleNamespace
from typing import NamedTuple, cast
from unittest.mock import MagicMock, patch

import ci_support as support

import ci_plant_cases
import fc_register_history as history

SETTING = "EII_FC_REGISTER_FILE"
HEADER = "invented_company,latitude,longitude"
ROWS = tuple(f"Imaginary-Zyxelule-{i},-61.{i}2,-138.{i}4" for i in range(6))
OTHERS = tuple(row.replace("Zyxelule", "Qufflulo") for row in ROWS)
COUNTS = (
    "commits",
    "blobs",
    "text_blobs",
    "binary_blobs",
    "rows_used",
    "rows_short",
    "whole_file_matches",
    "content_match_blobs",
    "matched_rows",
    "name_matches",
)


def csv_bytes(rows: tuple[str, ...], header: str = HEADER) -> bytes:
    return ("\n".join((header, *rows)) + "\n").encode()


class Report(NamedTuple):
    status: int
    out: str
    err: str

    def count(self, field: str) -> int:
        match = re.search(rf"^{field}: ([0-9]+)$", self.out, re.MULTILINE)
        return int(match[1]) if match else -1


def invoke(repo: Path, settings: Mapping[str, str]) -> Report:
    out, err = io.StringIO(), io.StringIO()
    try:
        status = history.scan(repo, settings, out, err)
    except NotImplementedError:
        status = -1
    return Report(status, out.getvalue(), err.getvalue())


class Scratch:
    def __init__(self, case: unittest.TestCase) -> None:
        home, env = support.temp_home(case)
        self.repo = support.history_repo(home, env)
        self.git = partial(ci_plant_cases.git, self.repo, env)
        self.source = home / "invented" / "Quuxlume.csv"
        self.source.parent.mkdir()
        self.source.write_bytes(csv_bytes(ROWS))
        self.settings = {SETTING: str(self.source)}

    def scan(self, settings: dict[str, str] | None = None) -> Report:
        selected = self.settings if settings is None else settings
        # Even a planted ambient read can only see invented settings.
        with patch.object(os, "environ", selected):
            return invoke(self.repo, selected)

    def put(self, path: str, body: bytes) -> None:
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
        self.git("add", "--", path)

    def commit(self) -> None:
        self.git("commit", "-qm", "test: invented snapshot")

    def variants(self, rows: tuple[str, ...]) -> None:
        """Every generated combination must preserve all data rows."""
        endings = ("\r\n", "\r", "\n")
        variants = product(endings, ("  ", " \t"), ("", "\ufeff"))
        for count, (ending, padding, bom) in enumerate(variants, start=1):
            lines = ("", "  ", HEADER, "", *rows, "")
            text = bom + (padding + ending).join(lines)
            self.put(f"notes/variant-{count}", text.encode())


def scenario(case: unittest.TestCase, shape: int, *, clean: bool = False) -> Scratch:
    scratch = Scratch(case)
    git = scratch.git
    rows = OTHERS if clean else ROWS
    body = csv_bytes(rows)
    name = "QuuxlumeExtra.csv" if clean else scratch.source.name
    if shape == 1:
        original = f"data/fc_register/{name}"
        scratch.put(original, body)
        scratch.commit()
        (scratch.repo / "docs").mkdir()
        git("mv", original, "docs/notes.csv")
    elif shape == 2:
        scratch.put(f"tools/{Path(name).stem}.txt", body)
    elif shape == 3:
        scratch.put("old/forgotten", body)
        scratch.commit()
        git("rm", "-q", "old/forgotten")
    elif shape == 4:
        edited = ("Altered-Xypple,-62.8,-135.1", "Altered-Wyzz,-63.4,-136.1")
        scratch.put("other", csv_bytes((*edited, *rows[2:-1]), "other_header"))
    elif shape == 5:
        scratch.put("former", body)
        scratch.commit()
        previous = git("rev-parse", "HEAD")
        git("rm", "-q", "former")
        git("commit", "--amend", "--allow-empty", "-qm", "test: amend")
        case.assertNotIn(previous, git("rev-list", "--all"))
        case.assertIn(previous, git("rev-list", "--reflog"))
        return scratch
    elif shape == 6:
        git("switch", "-qc", "orphaned")
        scratch.put(name, body)
        scratch.commit()
        previous = git("rev-parse", "HEAD")
        git("switch", "-q", "main")
        git("branch", "-D", "orphaned")
        git("reflog", "expire", "--expire=all", "--all")
        case.assertNotIn(previous, git("rev-list", "--all", "--reflog"))
        case.assertIn("unreachable commit " + previous, git("fsck", "--unreachable"))
        return scratch
    elif shape == 7:
        loose = scratch.repo / "untracked"
        loose.write_bytes(body)
        oid = git("hash-object", "-w", loose.name)
        loose.unlink()
        case.assertIn("unreachable blob " + oid, git("fsck", "--unreachable"))
        return scratch
    elif shape == 8:
        git("switch", "-qc", "other")
        git("commit", "--allow-empty", "-qm", "test: side parent")
        git("switch", "-q", "main")
        git("merge", "--no-ff", "--no-commit", "other")
        scratch.put(name, body)
        scratch.commit()
        parents = git("rev-list", "--parents", "-1", "HEAD").split()[1:]
        case.assertEqual(len(parents), 2)
        for parent in parents:
            case.assertEqual(git("ls-tree", "-r", parent, "--", name), "")
        return scratch
    elif shape == 9:
        scratch.source.write_bytes(b"\xef\xbb\xbf \r\n" + csv_bytes(ROWS))
        scratch.variants(rows)
    elif shape == 11:
        short = "X" * 15
        boundary = "Y" * 16
        full = csv_bytes((*ROWS, boundary, short, "tiny"))
        scratch.source.write_bytes(full)
        scratch.put("short", csv_bytes((*OTHERS, "tiny", short)))
        scratch.put("nul", b"\0" + full)
        scratch.put("undecodable", b"\xff" + full)
        scratch.put("archive.gz", gzip.compress(full, mtime=0))
    else:
        raise AssertionError("unknown invented history")
    scratch.commit()
    return scratch


class RegisterHistory(unittest.TestCase):
    def test_t01_rename(self) -> None:
        result = scenario(self, 1).scan()
        self.assertEqual(result.count("whole_file_matches"), 1)
        self.assertEqual(result.count("name_matches"), 1)
        self.assertEqual(result.status, 1)

    def test_t02_move_and_resuffix(self) -> None:
        result = scenario(self, 2).scan()
        self.assertEqual(result.count("name_matches"), 1)
        self.assertEqual(result.count("whole_file_matches"), 1)
        self.assertEqual(result.status, 1)

    def test_t03_deleted(self) -> None:
        result = scenario(self, 3).scan()
        self.assertEqual(result.count("whole_file_matches"), 1)
        self.assertEqual(result.status, 1)

    def test_t04_edited(self) -> None:
        result = scenario(self, 4).scan()
        self.assertEqual(result.count("content_match_blobs"), 1)
        self.assertEqual(result.count("matched_rows"), 3)
        self.assertEqual(result.count("whole_file_matches"), 0)
        self.assertEqual(result.count("name_matches"), 0)
        self.assertEqual(result.status, 1)

    def test_t05_reflog_only(self) -> None:
        result = scenario(self, 5).scan()
        self.assertEqual(result.count("whole_file_matches"), 1)
        self.assertEqual(result.count("commits"), 4)
        self.assertEqual(result.status, 1)

    def test_t06_unreachable_commit(self) -> None:
        result = scenario(self, 6).scan()
        self.assertEqual(result.count("whole_file_matches"), 1)
        self.assertEqual(result.count("commits"), 3)
        self.assertEqual(result.count("name_matches"), 1)
        self.assertEqual(result.status, 1)

    def test_t07_unreachable_blob(self) -> None:
        result = scenario(self, 7).scan()
        self.assertEqual(result.count("whole_file_matches"), 1)
        self.assertEqual(result.count("commits"), 2)
        self.assertEqual(result.status, 1)

    def test_t08_merge_only(self) -> None:
        result = scenario(self, 8).scan()
        self.assertEqual(result.count("whole_file_matches"), 1)
        self.assertEqual(result.count("name_matches"), 1)
        self.assertEqual(result.status, 1)

    def test_t09_crlf_and_trailing_spaces(self) -> None:
        result = scenario(self, 9).scan()
        self.assertEqual(result.count("content_match_blobs"), 12)
        self.assertEqual(result.count("matched_rows"), 12 * len(ROWS))
        self.assertEqual(result.count("whole_file_matches"), 0)
        self.assertEqual(result.count("name_matches"), 0)
        self.assertEqual(result.status, 1)

    def test_t10_clean(self) -> None:
        for shape in range(1, 10):
            with self.subTest(shape=shape):
                result = scenario(self, shape, clean=True).scan()
                self.assertEqual(result.status, 0)
                self.assertEqual(result.err, "")
                self.assertTrue(result.out.endswith("RESULT: PASSED\n"))
                for field in COUNTS[-4:]:
                    self.assertEqual(result.count(field), 0, field)

    def test_t11_short_and_binary(self) -> None:
        result = scenario(self, 11).scan()
        self.assertEqual(result.count("rows_short"), 2)
        self.assertEqual(result.count("rows_used"), len(ROWS) + 1)
        self.assertEqual(result.count("binary_blobs"), 3)
        self.assertEqual(result.count("text_blobs"), 5)
        self.assertEqual(result.count("blobs"), 8)
        for field in COUNTS[-4:]:
            self.assertEqual(result.count(field), 0, field)
        self.assertEqual(result.status, 0)

    def test_t12_counts_and_booleans_only(self) -> None:
        for shape in range(1, 12):
            with self.subTest(shape=shape):
                s = scenario(self, 1 if shape == 10 else shape, clean=shape == 10)
                result = s.scan()
                lines = result.out.split("\n")
                self.assertEqual(result.err, "")
                self.assertEqual(len(lines), len(COUNTS) + 2)
                self.assertEqual(lines[-1], "")
                for field, line in zip(COUNTS, lines[:-2], strict=True):
                    self.assertTrue(re.fullmatch(r"[a-z_]+: [0-9]+", line))
                    self.assertEqual(line.partition(":")[0], field)
                self.assertTrue(re.fullmatch(r"RESULT: (PASSED|FAILED)", lines[-2]))
                source = s.source.read_bytes()
                private = [
                    str(s.source),
                    str(s.repo),
                    s.source.name,
                    s.source.stem,
                    hashlib.sha256(source).hexdigest(),
                    *(
                        line
                        for line in source.decode("utf-8-sig").splitlines()
                        if line.strip()
                    ),
                    *(row.partition(",")[0] for row in ROWS),
                    *(hashlib.sha256(row.encode()).hexdigest() for row in ROWS),
                ]
                self.assertFalse(
                    any(value in result.out + result.err for value in private)
                )
                failed = any(result.count(field) for field in COUNTS[-4:])
                self.assertEqual(
                    lines[-2], "RESULT: FAILED" if failed else "RESULT: PASSED"
                )
                self.assertEqual(result.status, int(failed))

    def test_t13_refusals(self) -> None:
        s = Scratch(self)
        wrong = s.source.with_suffix(".txt")
        wrong.write_bytes(csv_bytes(ROWS))
        link = s.source.with_name("link.csv")
        link.symlink_to(s.source)
        alias = s.source.parent.with_name("alias")
        alias.symlink_to(s.source.parent)
        pipe = s.source.with_name("pipe.csv")
        os.mkfifo(pipe)
        for label, value in (
            ("wrong type", cast(str, 1)),
            ("suffix", str(wrong)),
            ("link", str(link)),
            ("parent", str(alias / s.source.name)),
            ("nonregular", str(pipe)),
            ("absent path", str(s.source.with_name("absent.csv"))),
            ("bad path", "bad\0.csv"),
        ):
            with self.subTest(reason="fc_path_refused", case=label):
                self.assertEqual(s.scan({SETTING: value}), (2, "", "fc_path_refused\n"))

        for label, settings in (("absent", {}), ("empty", {SETTING: ""})):
            with self.subTest(reason="fc_setting_missing", case=label):
                self.assertEqual(s.scan(settings), (2, "", "fc_setting_missing\n"))

        with self.subTest(reason="fc_too_large"):
            with patch.object(
                history, "MAX_FILE_BYTES", len(csv_bytes(ROWS)) - 1, create=True
            ):
                self.assertEqual(s.scan(), (2, "", "fc_too_large\n"))

        for field in ("st_dev", "st_ino", "st_size", "st_mtime_ns"):
            with self.subTest(reason="fc_changed", field=field):
                before = s.source.stat()
                changed = SimpleNamespace(
                    **{
                        name: getattr(before, name) + int(name == field)
                        for name in dir(before)
                        if name.startswith("st_")
                        and isinstance(getattr(before, name), int)
                    }
                )
                with patch.object(os, "fstat", side_effect=[before, changed]):
                    self.assertEqual(s.scan(), (2, "", "fc_changed\n"))

        with self.subTest(reason="fc_changed", case="short read"):
            read = os.read

            def truncated(fd: int, size: int) -> bytes:
                data = read(fd, size)
                return data[:-1] if data == csv_bytes(ROWS) else data

            with patch.object(os, "read", truncated):
                self.assertEqual(s.scan(), (2, "", "fc_changed\n"))
        with self.subTest(reason="fc_changed", case="path replaced"):
            with patch.object(Path, "lstat", return_value=wrong.stat()):
                self.assertEqual(s.scan(), (2, "", "fc_changed\n"))
        with self.subTest(reason="fc_changed", case="path vanished"):
            with patch.object(Path, "lstat", side_effect=FileNotFoundError):
                self.assertEqual(s.scan(), (2, "", "fc_changed\n"))

        with self.subTest(reason="git_failed", case="exit"):
            original = s.repo
            s.repo = original / "absent"
            self.assertEqual(s.scan(), (2, "", "git_failed\n"))
            s.repo = original
        with self.subTest(reason="git_failed", case="launch"):
            with patch.object(subprocess, "run", side_effect=OSError):
                self.assertEqual(s.scan(), (2, "", "git_failed\n"))
        with self.subTest(reason="git_failed", case="timeout"):
            with patch.object(
                subprocess, "run", side_effect=subprocess.TimeoutExpired("git", 1)
            ):
                self.assertEqual(s.scan(), (2, "", "git_failed\n"))
        for label, body in (
            ("empty", b""),
            ("header", b"\xef\xbb\xbf \r\nheader\r \n\t\n"),
            ("invalid", b"\xff" + csv_bytes(ROWS)),
            ("nul", b"\0" + csv_bytes(ROWS)),
        ):
            with self.subTest(reason="fc_no_rows", case=label):
                s.source.write_bytes(body)
                self.assertEqual(s.scan(), (2, "", "fc_no_rows\n"))

    def test_t14_one_read_only(self) -> None:
        s = Scratch(self)
        s.source.with_name("nearby.csv").write_bytes(csv_bytes(OTHERS))
        program = """
import os
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from test_fc_register_history import SETTING, invoke

source, repo = map(Path, sys.argv[2:])
opened = []
batches = []
def audit(event, args):
    if event == 'open' and not isinstance(args[0], int):
        path = Path(os.fsdecode(args[0])).resolve()
        if path.is_relative_to(source.parent):
            opened.append((path == source, bool(args[2] & os.O_NOFOLLOW)))
    if event == 'subprocess.Popen':
        _, command, _, env = args
        if 'cat-file' in command and '--batch' in command:
            batches.append(1)
        if (env.get('GIT_NO_REPLACE_OBJECTS') != '1' or env.get('LC_ALL') != 'C'
                or SETTING in env or env.get('GIT_ALLOW_PROTOCOL') != ''):
            raise SystemExit('git-environment')
sys.addaudithook(audit)
result = invoke(repo, {SETTING: str(source)})
print(len(opened), opened == [(True, True)], len(batches), result.status)
"""
        child = subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                "-c",
                program,
                str(Path(__file__).parent),
                str(s.source),
                str(s.repo),
            ],
            env=s.settings,
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
        self.assertEqual(child.stdout, "1 True 1 0\n")
        self.assertEqual(child.stderr, "")

    def test_t15_environment(self) -> None:
        s = Scratch(self)
        with patch.object(os, "environ", s.settings):
            self.assertEqual(invoke(s.repo, {}), (2, "", "fc_setting_missing\n"))

    def test_t16_arguments(self) -> None:
        s = Scratch(self)
        for args in ([], ["other"], ["scan", "more"], ["scan"]):
            with (
                self.subTest(args=args),
                patch.object(history, "ROOT", s.repo, create=True),
                patch.object(os, "environ", s.settings),
            ):
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    try:
                        code = history.main(args)
                    except NotImplementedError:
                        code = -1
                if args == ["scan"]:
                    self.assertEqual(code, 0)
                    self.assertEqual(err.getvalue(), "")
                    self.assertTrue(out.getvalue().endswith("RESULT: PASSED\n"))
                else:
                    self.assertEqual(code, 2)
                    self.assertEqual(out.getvalue(), "")
                    self.assertEqual(
                        err.getvalue(), "usage: fc_register_history.py scan\n"
                    )

    def test_t17_name_alone(self) -> None:
        s = Scratch(self)
        s.put("odd\nfolder/QUUXLUME.draft.bin", csv_bytes(OTHERS))
        s.put("Quuxlume/near-Quuxlume.csv", csv_bytes(OTHERS))
        s.commit()
        result = s.scan()
        self.assertEqual(result.count("name_matches"), 1)
        self.assertEqual(result.count("content_match_blobs"), 0)
        self.assertEqual(result.count("whole_file_matches"), 0)
        self.assertEqual(result.status, 1)

    def test_t18_tagged_blob(self) -> None:
        s = Scratch(self)
        oid = s.git("hash-object", "-w", str(s.source))
        s.git("tag", "only-blob", oid)
        self.assertNotIn(oid, s.git("fsck", "--unreachable"))
        result = s.scan()
        self.assertEqual(result.count("whole_file_matches"), 1)
        self.assertEqual(result.status, 1)

    def test_t19_batch_refusals(self) -> None:
        s = Scratch(self)
        for fault in (
            "missing",
            "other object",
            "wrong type",
            "negative size",
            "truncated",
            "delimiter",
            "exit",
        ):
            with (
                self.subTest(reason="git_failed", case=fault),
                patch.object(history, "Popen", create=True) as start,
            ):
                batch = start.return_value.__enter__.return_value
                batch.wait.return_value = int(fault == "exit")

                def reply(problem: str = fault, process: MagicMock = batch) -> bytes:
                    oid: bytes = process.stdin.write.call_args.args[0].strip()
                    headers = {
                        "missing": oid + b" missing\n",
                        "other object": b"0" * len(oid) + b" blob 2\n",
                        "wrong type": oid + b" tree 2\n",
                        "negative size": oid + b" blob -1\n",
                    }
                    return headers.get(problem, oid + b" blob 2\n")

                batch.stdout.readline.side_effect = reply
                batch.stdout.read.side_effect = lambda size, f=fault: (
                    (b"x" if f == "truncated" else b"ok")
                    if size == 2
                    else (b"!" if f == "delimiter" else b"\n")
                )
                self.assertEqual(s.scan(), (2, "", "git_failed\n"))

    def test_t20_row_multiplicity_and_boundary(self) -> None:
        s = Scratch(self)
        boundary = "Y" * 16
        s.source.write_bytes(csv_bytes((*ROWS, boundary, boundary)))
        s.put("same", csv_bytes((*OTHERS, boundary, boundary)))
        s.put("different", csv_bytes((*OTHERS, boundary)))
        s.commit()
        result = s.scan()
        self.assertEqual(result.count("rows_used"), len(ROWS) + 2)
        self.assertEqual(result.count("matched_rows"), 3)
        self.assertEqual(result.count("content_match_blobs"), 2)
        self.assertEqual(result.status, 1)

    def test_t21_short_only_whole_file(self) -> None:
        s = Scratch(self)
        short = csv_bytes(tuple(f"Zz{i},-1,-2" for i in range(5)))
        s.source.write_bytes(short)
        s.put("no-long-lines", short)
        s.commit()
        result = s.scan()
        self.assertEqual(result.count("rows_short"), 5)
        self.assertEqual(result.count("whole_file_matches"), 1)
        self.assertEqual(result.count("content_match_blobs"), 0)
        self.assertEqual(result.status, 1)
