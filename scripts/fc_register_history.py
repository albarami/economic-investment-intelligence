"""Check locally retained Git history against one CSV without disclosing its contents."""

from __future__ import annotations

import hashlib
import io
import os
import re
import stat
import subprocess
import sys
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from subprocess import Popen
from threading import Timer
from typing import IO, TextIO

ROOT = Path(__file__).resolve().parents[1]
MAX_FILE_BYTES = 256 * 1024 * 1024
MIN_ROW_CHARS = 16
GIT_TIMEOUT_SECONDS = 120
REFS = ("--all", "--reflog")
# Do not pass the file setting, Git overrides, trace destinations or credentials.
GIT_ENV = {
    "LC_ALL": "C",
    "GIT_NO_REPLACE_OBJECTS": "1",
    "GIT_NO_LAZY_FETCH": "1",
    "GIT_ALLOW_PROTOCOL": "",
    "GIT_OPTIONAL_LOCKS": "0",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": os.devnull,
}


class Refusal(Exception):
    """Only fixed reason codes may cross the reporting boundary."""


@dataclass
class Counts:
    """The entire public report, in display order. No file or object identifiers."""

    commits: int = 0
    blobs: int = 0
    text_blobs: int = 0
    binary_blobs: int = 0
    rows_used: int = 0
    rows_short: int = 0
    whole_file_matches: int = 0
    content_match_blobs: int = 0
    matched_rows: int = 0
    name_matches: int = 0

    def report(self, out: TextIO) -> int:
        for name, count in asdict(self).items():
            print(f"{name}: {count}", file=out)
        failed = any(
            (
                self.whole_file_matches,
                self.content_match_blobs,
                self.matched_rows,
                self.name_matches,
            )
        )
        print("RESULT: FAILED" if failed else "RESULT: PASSED", file=out)
        return int(failed)


def _identity(info: os.stat_result) -> tuple[int, ...]:
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _read_csv(value: str) -> bytes:
    """Check the opened object independently of the final path lookup."""
    if not isinstance(value, str) or not value.endswith(".csv"):
        raise Refusal("fc_path_refused")
    path = Path(value)
    try:
        if any(parent.is_symlink() for parent in path.parents):
            raise Refusal("fc_path_refused")
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode):
                raise Refusal("fc_path_refused")
            if before.st_size > MAX_FILE_BYTES:
                raise Refusal("fc_too_large")
            body = os.read(fd, MAX_FILE_BYTES + 1)
            after = os.fstat(fd)
        finally:
            os.close(fd)
    except (OSError, ValueError):
        raise Refusal("fc_path_refused") from None
    try:
        current = path.lstat()
    except OSError:
        raise Refusal("fc_changed") from None
    if (
        _identity(before) != _identity(after)
        or _identity(before) != _identity(current)
        or len(body) != before.st_size
    ):
        raise Refusal("fc_changed")
    return body


def _row_key(row: str) -> bytes | None:
    if len(row) < MIN_ROW_CHARS:
        return None
    return hashlib.sha256(row.encode()).digest()


def _rows(body: bytes) -> Iterator[bytes | None] | None:
    """Return None for binary data and one key (None if short) per data line."""
    if b"\0" in body:
        return None
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None
    # Universal newlines cover CRLF, CR and LF without listing every line.
    lines = filter(None, (line.rstrip() for line in io.StringIO(text, newline=None)))
    next(lines, None)
    return (_row_key(line) for line in lines)


def _reference(body: bytes, counts: Counts) -> set[bytes]:
    keys: set[bytes] = set()
    for key in _rows(body) or ():
        if key is None:
            counts.rows_short += 1
        else:
            counts.rows_used += 1
            keys.add(key)
    if not counts.rows_used and not counts.rows_short:
        raise Refusal("fc_no_rows")
    return keys


def _match(blob: bytes, body: bytes, keys: set[bytes], counts: Counts) -> None:
    counts.blobs += 1
    if blob == body:
        counts.whole_file_matches += 1
    rows = _rows(blob)
    if rows is None:
        counts.binary_blobs += 1
        return
    counts.text_blobs += 1
    matches = sum(key in keys for key in rows)
    if matches:
        counts.content_match_blobs += 1
        counts.matched_rows += matches


def _git(root: Path, *args: str, revisions: bytes = b"") -> bytes:
    """Keep NUL-delimited paths and process errors out of the text streams."""
    return subprocess.run(
        ["git", "-C", str(root), *args],
        input=revisions,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=GIT_ENV,
        timeout=GIT_TIMEOUT_SECONDS,
        check=True,
    ).stdout


def _stem(name: str) -> str:
    return name.rsplit("/", 1)[-1].partition(".")[0].casefold()


def _inventory(root: Path, name: str, counts: Counts) -> set[bytes]:
    """Walk commits once per source, unifying their identities before counting."""
    commits: set[bytes] = set()
    # Empty stdin makes an empty reflog a valid empty revision set.
    for ref in REFS:
        commits.update(_git(root, "rev-list", ref, "--stdin").splitlines())
    lost = _git(root, "fsck", "--connectivity-only", "--unreachable")
    unreachable = re.findall(rb"(?m)^unreachable commit ([0-9a-f]+)$", lost)
    blobs = set(re.findall(rb"(?m)^unreachable blob ([0-9a-f]+)$", lost))
    commits.update(unreachable)
    counts.commits = len(commits)

    # Include refs directly too. A tag can target a blob without any commit.
    objects = _git(
        root,
        "rev-list",
        "--objects",
        "--no-object-names",
        "--filter=object:type=blob",
        "--filter-provided-objects",
        *REFS,
        "--stdin",
        revisions=b"\n".join(commits),
    )
    blobs.update(objects.splitlines())

    paths = _git(
        root,
        "log",
        *REFS,
        "-m",
        "--root",
        "--name-only",
        "--no-renames",
        "--no-ext-diff",
        "--no-textconv",
        "--no-show-signature",
        "--format=",
        "-z",
        "--stdin",
        revisions=b"\n".join(unreachable),
    )
    wanted = _stem(name)
    # A path changed repeatedly or added against two parents counts once.
    counts.name_matches = len(
        {
            path
            for path in paths.split(b"\0")
            if path and _stem(os.fsdecode(path)) == wanted
        }
    )
    return blobs


def _read_blob(stream: IO[bytes], oid: bytes) -> bytes:
    """Require the requested blob, its exact length and the batch delimiter."""
    header = re.fullmatch(rb"([0-9a-f]+) blob ([0-9]+)\n", stream.readline())
    if header is None or header[1] != oid:
        raise Refusal("git_failed")
    size = int(header[2])
    blob = stream.read(size)
    if len(blob) != size or stream.read(1) != b"\n":
        raise Refusal("git_failed")
    return blob


def _scan_blobs(
    root: Path, blobs: set[bytes], body: bytes, keys: set[bytes], counts: Counts
) -> None:
    """Bound one batch process, including blocked pipe reads, without buffering history."""
    with Popen(
        ["git", "-C", str(root), "cat-file", "--batch"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=GIT_ENV,
    ) as batch:
        assert batch.stdin is not None and batch.stdout is not None
        timer = Timer(GIT_TIMEOUT_SECONDS, batch.kill)
        timer.start()
        try:
            for oid in blobs:
                batch.stdin.write(oid + b"\n")
                batch.stdin.flush()
                _match(_read_blob(batch.stdout, oid), body, keys, counts)
            batch.stdin.close()
            if batch.wait() != 0:
                raise Refusal("git_failed")
        finally:
            timer.cancel()
            if batch.poll() is None:
                batch.kill()


def scan(root: Path, environ: Mapping[str, str], out: TextIO, err: TextIO) -> int:
    """Print results only after a complete scan. Never echo a process or OS error."""
    counts = Counts()
    try:
        setting = environ.get("EII_FC_REGISTER_FILE", "")
        if not setting:
            raise Refusal("fc_setting_missing")
        body = _read_csv(setting)
        keys = _reference(body, counts)
        blobs = _inventory(root, setting, counts)
        _scan_blobs(root, blobs, body, keys, counts)
    except Refusal as refusal:
        print(refusal, file=err)
        return 2
    except (OSError, subprocess.SubprocessError, ValueError, OverflowError):
        print("git_failed", file=err)
        return 2
    return counts.report(out)


def main(argv: Sequence[str]) -> int:
    if list(argv) != ["scan"]:
        print("usage: fc_register_history.py scan", file=sys.stderr)
        return 2
    return scan(ROOT, os.environ, sys.stdout, sys.stderr)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
