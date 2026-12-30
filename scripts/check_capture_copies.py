#!/usr/bin/env python3
"""Compare a second copy of dated captures with a list of hashes.

Run from any folder:

    python3 scripts/check_capture_copies.py --list FILE --copy FOLDER
    python3 scripts/check_capture_copies.py --list FILE --copy FOLDER --first FOLDER

The list is UTF-8 text in the form that ``sha256sum`` prints: 64 lower-case
hexadecimal characters, two blanks, a relative path, one line feed. The
script takes the list and the folders as arguments and knows no place by
itself.

This check makes no copy, repairs nothing, does not say that the list is
whole, and does not say that the captures are right. It only reads.

Exit code 0 means every listed file is present as a regular file with the
listed hash, and the copy holds no other file. The last lines are
``checked capture copies: N file(s): OK`` and, without ``--first``,
``first place not looked at``. Exit code 1 means at least one failure:
each listed-file failure is ``FAIL <place> line <n>: <word>``, extra files
in the copy are ``FAIL copy: not-listed <count>``, a folder under the copy
that cannot be listed, looked at or entered is
``FAIL copy: unreadable-folder <count>``. A listed folder that is no longer
a folder is counted as not-listed. A copy file that is the same file on disk
as any listed file read in the first place is ``same-file``. The summary is
``checked capture copies: N file(s): K failure(s)``.
Exit code 2 means a usage error or a refused list or folder; one line goes
to standard error. A repeated, unknown or shortened argument is refused.
Neither stream prints a path, a file name or a hash.

Only the Python standard library is used.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import stat
import sys
from dataclasses import dataclass
from pathlib import Path

CHUNK_SIZE = 65536
HASH_LEN = 64
LINE_SEP = "  "
PLACE_COPY = "copy"
PLACE_FIRST = "first"
HEX_DIGITS = frozenset("0123456789abcdef")
OPEN_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)


class UsageError(Exception):
    """A refusal that ends the run with exit 2."""


@dataclass(frozen=True)
class FileExam:
    """The outcome of looking at one listed path under one folder."""

    word: str | None
    digest: str | None
    identity: tuple[int, int] | None


def look_at(path: Path) -> os.stat_result:
    """Return the no-follow status of one path."""
    return os.lstat(path)


def one_argument(values: list[str] | None, *, required: bool) -> str | None:
    if not values:
        if required:
            raise UsageError("missing argument")
        return None
    if len(values) != 1:
        raise UsageError("invalid argument")
    if values[0] == "":
        raise UsageError("empty argument")
    return values[0]


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="check_capture_copies.py",
        add_help=False,
        allow_abbrev=False,
        exit_on_error=False,
    )
    parser.add_argument("--list", dest="list_path", metavar="FILE", action="append")
    parser.add_argument("--copy", dest="copy_path", metavar="FOLDER", action="append")
    parser.add_argument("--first", dest="first_path", metavar="FOLDER", action="append")
    try:
        parsed, unknown = parser.parse_known_args(argv)
    except argparse.ArgumentError as exc:
        raise UsageError("invalid argument") from exc
    if unknown:
        raise UsageError("invalid argument")
    return argparse.Namespace(
        list_path=one_argument(parsed.list_path, required=True),
        copy_path=one_argument(parsed.copy_path, required=True),
        first_path=one_argument(parsed.first_path, required=False),
    )


def given_folder(raw: str, place: str) -> Path:
    path = Path(raw)
    try:
        info = look_at(path)
    except OSError as exc:
        raise UsageError(f"{place} folder cannot be read") from exc
    if stat.S_ISLNK(info.st_mode):
        raise UsageError(f"{place} folder is a link")
    if not stat.S_ISDIR(info.st_mode):
        raise UsageError(f"{place} is not a folder")
    return path


def real_folder(path: Path, place: str) -> str:
    try:
        return os.path.realpath(path, strict=True)
    except OSError as exc:
        raise UsageError(f"{place} folder cannot be read") from exc


def folders_overlap(copy: Path, first: Path) -> bool:
    copy_real = real_folder(copy, PLACE_COPY)
    first_real = real_folder(first, PLACE_FIRST)
    if copy_real == first_real:
        return True
    prefix_copy = copy_real.rstrip(os.sep) + os.sep
    prefix_first = first_real.rstrip(os.sep) + os.sep
    return first_real.startswith(prefix_copy) or copy_real.startswith(prefix_first)


def read_list_bytes(path: Path) -> bytes:
    try:
        info = look_at(path)
    except OSError as exc:
        raise UsageError("list cannot be read") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise UsageError("list is not a regular file")
    try:
        with path.open("rb") as handle:
            return handle.read()
    except OSError as exc:
        raise UsageError("list cannot be read") from exc


def path_is_refused(relative: str) -> bool:
    if relative == "" or relative.startswith("/") or "\\" in relative:
        return True
    if any(ord(char) < 32 or ord(char) == 127 for char in relative):
        return True
    parts = relative.split("/")
    return any(part in {"", ".", ".."} for part in parts)


def parse_list(raw: bytes) -> list[tuple[int, str, str]]:
    if raw == b"":
        raise UsageError("empty list")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise UsageError("list is not utf-8") from exc
    if not text.endswith("\n"):
        line_no = text.count("\n") + 1
        raise UsageError(f"list line {line_no}: missing line feed")
    entries: list[tuple[int, str, str]] = []
    seen: set[str] = set()
    for line_no, line in enumerate(text.split("\n")[:-1], start=1):
        if "\r" in line:
            raise UsageError(f"list line {line_no}: carriage return")
        if len(line) < HASH_LEN + len(LINE_SEP) + 1:
            raise UsageError(f"list line {line_no}: wrong line")
        digest = line[:HASH_LEN]
        separator = line[HASH_LEN : HASH_LEN + len(LINE_SEP)]
        relative = line[HASH_LEN + len(LINE_SEP) :]
        if separator != LINE_SEP or any(char not in HEX_DIGITS for char in digest):
            raise UsageError(f"list line {line_no}: wrong line")
        if path_is_refused(relative):
            raise UsageError(f"list line {line_no}: refused path")
        if relative in seen:
            raise UsageError(f"list line {line_no}: path twice")
        seen.add(relative)
        entries.append((line_no, digest, relative))
    if not entries:
        raise UsageError("empty list")
    return entries


def component_paths(root: Path, relative: str) -> list[Path]:
    current = root
    paths: list[Path] = []
    for part in relative.split("/"):
        current = current / part
        paths.append(current)
    return paths


def walk_listed_path(root: Path, relative: str) -> str | Path:
    paths = component_paths(root, relative)
    for index, path in enumerate(paths):
        try:
            info = os.lstat(path)
        except FileNotFoundError:
            return "missing"
        except (OSError, UnicodeError):
            return "unreadable"
        last = index == len(paths) - 1
        if stat.S_ISLNK(info.st_mode):
            return "not-a-file"
        if last:
            if not stat.S_ISREG(info.st_mode):
                return "not-a-file"
        elif not stat.S_ISDIR(info.st_mode):
            return "not-a-file"
    return paths[-1]


def hash_regular_file(path: Path) -> FileExam:
    try:
        before = look_at(path)
    except OSError:
        return FileExam("unreadable", None, None)
    if stat.S_ISLNK(before.st_mode) or not stat.S_ISREG(before.st_mode):
        return FileExam("not-a-file", None, None)
    try:
        fd = os.open(path, OPEN_FLAGS)
    except FileNotFoundError:
        return FileExam("missing", None, None)
    except OSError:
        return FileExam("unreadable", None, None)
    hasher = hashlib.sha256()
    try:
        opened = os.fstat(fd)
        if (opened.st_dev, opened.st_ino) != (before.st_dev, before.st_ino):
            return FileExam("changed", None, None)
        while True:
            piece = os.read(fd, CHUNK_SIZE)
            if piece == b"":
                break
            hasher.update(piece)
    except OSError:
        return FileExam("unreadable", None, None)
    finally:
        os.close(fd)
    try:
        after = look_at(path)
    except OSError:
        return FileExam("unreadable", None, None)
    if (
        before.st_size != after.st_size
        or before.st_mtime_ns != after.st_mtime_ns
        or before.st_ino != after.st_ino
        or before.st_dev != after.st_dev
    ):
        return FileExam("changed", None, None)
    identity = (after.st_dev, after.st_ino)
    return FileExam(None, hasher.hexdigest(), identity)


def examine_listed_file(root: Path, relative: str) -> FileExam:
    walked = walk_listed_path(root, relative)
    if isinstance(walked, str):
        return FileExam(walked, None, None)
    return hash_regular_file(walked)


def inspect_listed_file(root: Path, relative: str) -> str | None:
    """Return a failure word, or None when the path is a stable regular file."""
    return examine_listed_file(root, relative).word


def link_is_named_by_list(relative: str, listed: set[str]) -> bool:
    if relative in listed:
        return True
    prefix = relative + "/"
    return any(item.startswith(prefix) for item in listed)


def folder_can_be_entered(path: Path) -> bool:
    return os.access(path, os.X_OK, follow_symlinks=False)


def extra_file_count(root: Path, listed: set[str]) -> tuple[int, int]:
    extra = 0
    unreadable_folders = 0
    kept_folders: list[Path] = []
    entered_folders: set[Path] = set()

    def on_walk_error(_error: OSError) -> None:
        nonlocal unreadable_folders
        unreadable_folders += 1

    for dirpath, dirnames, filenames in os.walk(
        root, followlinks=False, onerror=on_walk_error
    ):
        current = Path(dirpath)
        entered_folders.add(current)
        kept: list[str] = []
        for name in dirnames:
            child = current / name
            try:
                info = os.lstat(child)
            except (OSError, UnicodeError):
                unreadable_folders += 1
                continue
            if stat.S_ISLNK(info.st_mode):
                relative = child.relative_to(root).as_posix()
                if not link_is_named_by_list(relative, listed):
                    extra += 1
                continue
            if not stat.S_ISDIR(info.st_mode):
                extra += 1
                continue
            if not folder_can_be_entered(child):
                unreadable_folders += 1
                continue
            kept.append(name)
            kept_folders.append(child)
        dirnames[:] = kept
        for name in filenames:
            child = current / name
            relative = child.relative_to(root).as_posix()
            if relative not in listed:
                extra += 1
    for folder in kept_folders:
        if folder in entered_folders:
            continue
        try:
            info = os.lstat(folder)
        except (OSError, UnicodeError):
            unreadable_folders += 1
            continue
        if stat.S_ISLNK(info.st_mode):
            relative = folder.relative_to(root).as_posix()
            if not link_is_named_by_list(relative, listed):
                extra += 1
            continue
        if not stat.S_ISDIR(info.st_mode):
            extra += 1
            continue
        unreadable_folders += 1
    return extra, unreadable_folders


def word_for_exam(exam: FileExam, expected: str) -> str | None:
    if exam.word is not None:
        return exam.word
    if exam.digest != expected:
        return "hash-differs"
    return None


def line_failures(
    copy_exam: FileExam,
    first_exam: FileExam | None,
    line_no: int,
    digest: str,
    first_identities: set[tuple[int, int]],
) -> list[str]:
    failures: list[str] = []
    copy_word = word_for_exam(copy_exam, digest)
    first_word = word_for_exam(first_exam, digest) if first_exam is not None else None
    if (
        copy_word is None
        and first_exam is not None
        and copy_exam.identity is not None
        and copy_exam.identity in first_identities
    ):
        copy_word = "same-file"
    if copy_word is not None:
        failures.append(f"FAIL {PLACE_COPY} line {line_no}: {copy_word}")
    if first_word is not None:
        failures.append(f"FAIL {PLACE_FIRST} line {line_no}: {first_word}")
    return failures


def run_check(args: argparse.Namespace) -> tuple[int, list[str]]:
    copy = given_folder(args.copy_path, PLACE_COPY)
    first = (
        given_folder(args.first_path, PLACE_FIRST)
        if args.first_path is not None
        else None
    )
    if first is not None and folders_overlap(copy, first):
        raise UsageError("one folder inside the other")
    entries = parse_list(read_list_bytes(Path(args.list_path)))
    listed = {relative for _, _, relative in entries}
    failures: list[str] = []
    first_exams: list[FileExam | None] = []
    first_identities: set[tuple[int, int]] = set()
    if first is not None:
        for _line_no, digest, relative in entries:
            first_exam = examine_listed_file(first, relative)
            first_exams.append(first_exam)
            if (
                first_exam.word is None
                and first_exam.digest == digest
                and first_exam.identity is not None
            ):
                first_identities.add(first_exam.identity)
    else:
        first_exams = [None] * len(entries)
    for index, (line_no, digest, relative) in enumerate(entries):
        copy_exam = examine_listed_file(copy, relative)
        first_for_line = first_exams[index]
        failures.extend(
            line_failures(copy_exam, first_for_line, line_no, digest, first_identities)
        )
    extra, unreadable_folders = extra_file_count(copy, listed)
    if extra:
        failures.append(f"FAIL copy: not-listed {extra}")
    if unreadable_folders:
        failures.append(f"FAIL copy: unreadable-folder {unreadable_folders}")
    count = len(entries)
    if failures:
        lines = [
            *failures,
            f"checked capture copies: {count} file(s): {len(failures)} failure(s)",
        ]
        code = 1
    else:
        lines = [f"checked capture copies: {count} file(s): OK"]
        code = 0
    if first is None:
        lines.append("first place not looked at")
    return code, lines


def main(argv: list[str] | None = None) -> int:
    try:
        args = parse_args(argv)
        code, lines = run_check(args)
    except UsageError as exc:
        print(f"check_capture_copies.py: {exc}", file=sys.stderr)
        return 2
    for line in lines:
        print(line)
    return code


if __name__ == "__main__":
    sys.exit(main())
