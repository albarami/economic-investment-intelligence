"""One kept copy of a handed-over source, read within its confirmed bound.

The rules of the index and the receipt are those of read_snapshot, which hashes
a body of any size and by its name. Here nothing is opened before its name is
checked, no link is followed, and the body is measured and hashed through one
open file, never past the bound. The folder of the copy is opened once and each
name is opened from the folder above it, so an exchanged folder leads nowhere
else. An index row or a receipt with a second name on the disk is refused: it
could be a body under another name. The module only reads.
"""

from __future__ import annotations

import hashlib
import os
import re
import stat
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path

from eii_custodian.publicdata.fetch.bounded import CHUNK_BYTES
from eii_custodian.publicdata.fetch.snapshots import utc
from eii_custodian.worldgen.sealed import json_object, valid_hash

_EXTENSION = re.compile(r"[a-z][a-z0-9.]*")
_SHARED = ("source_id", "key", "retrieved_utc", "source_modified", "sha256", "bytes")
_FOLDER = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC
_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC


@dataclass(frozen=True, repr=False)
class HeldCopy:
    """The names and the hashes of one whole copy, taken from its open files."""

    receipt: str
    body: str
    index_sha256: str
    receipt_sha256: str
    body_sha256: str


@contextmanager
def _opened(
    name: str | Path, flags: int, above: int | None = None
) -> Iterator[tuple[int, os.stat_result]]:
    handle = os.open(name, flags, dir_fd=above)
    try:
        yield handle, os.fstat(handle)
    finally:
        os.close(handle)


@contextmanager
def _regular(root: int, relative: str) -> Iterator[tuple[int, os.stat_result]]:
    """The open file and its state; a link or another kind of file refuses."""
    day, name = relative.split("/")
    with (
        _opened(day, _FOLDER | os.O_NOFOLLOW, root) as (folder, _state),
        _opened(name, _FLAGS, folder) as (handle, info),
    ):
        if not stat.S_ISREG(info.st_mode):
            raise ValueError
        yield handle, info


def _digest(handle: int, size: int) -> str:
    """The hash of exactly size bytes; a file that grew or shrank refuses."""
    result = hashlib.sha256()
    left = size
    while left and (chunk := os.read(handle, min(left, CHUNK_BYTES))):
        result.update(chunk)
        left -= len(chunk)
    if left or os.fstat(handle).st_size != size:
        raise ValueError
    return result.hexdigest()


def _bytes(handle: int, size: int) -> bytes:
    """Exactly size bytes; a file that grew or shrank refuses."""
    body = b""
    while len(body) < size and (chunk := os.read(handle, size - len(body))):
        body += chunk
    if len(body) != size or os.fstat(handle).st_size != size:
        raise ValueError
    return body


def _paper(root: int, relative: str) -> tuple[dict[str, object], str]:
    """The object of an index row or a receipt, and the hash of its bytes."""
    with _regular(root, relative) as (handle, info):
        if info.st_nlink != 1:
            raise ValueError
        body = _bytes(handle, info.st_size)
    # A name that stands twice refuses: the last value would win unseen.
    return json_object(body, "RECORD_BINDING"), hashlib.sha256(body).hexdigest()


def _names(row: dict[str, object], identity: str) -> tuple[str, str]:
    """The names of the body and the receipt, as the writer forms them."""
    day = utc(row["retrieved_utc"]).date().isoformat()
    body_day = utc(str(row.get("body_date", day)) + "T00:00:00Z").date().isoformat()
    extension = row["extension"]
    if not valid_hash(row["sha256"]) or type(extension) is not str:
        raise ValueError
    body = f"{body_day}/{row['sha256']}.{extension}"
    receipt = f"{day}/{identity}.meta.json"
    if (
        _EXTENSION.fullmatch(extension) is None
        or (row["path"], row["receipt"], row["identity"]) != (body, receipt, identity)
        or body == receipt
    ):
        raise ValueError
    return body, receipt


def _whole(root: int, identity: str, key: str, bound: int) -> HeldCopy | None:
    if not valid_hash(identity):
        return None
    row, index_hash = _paper(root, f"index/{identity}.json")
    if row["key"] != key:
        return None
    body, receipt = _names(row, identity)
    side, receipt_hash = _paper(root, receipt)
    if receipt_hash != row["receipt_sha256"] or type(row["bytes"]) is not int:
        return None
    if any(side.get(name) != row.get(name) for name in _SHARED):
        return None
    with _regular(root, body) as (handle, info):
        size = info.st_size
        if size > bound or size != row["bytes"]:
            return None
        body_hash = _digest(handle, size)
    if body_hash != row["sha256"]:
        return None
    return HeldCopy(receipt, body, index_hash, receipt_hash, body_hash)


def held_copy(folder: Path, identity: str, key: str, bound: int) -> HeldCopy | None:
    """The copy when it is whole, carries this key and keeps within the bound.

    Whoever records the copy takes the hashes from here and opens no name again.
    """
    try:
        with _opened(folder, _FOLDER) as (root, _state):
            return _whole(root, identity, key, bound)
    except Exception:  # missing, unreadable, shapeless or changed while read
        return None


def held_file(root: Path | int, relative: str) -> bytes | None:
    """The bytes of one plain file below this folder, read through one opening.

    The folder is a path, or a folder that the caller holds open.
    A link on the way or at the end, a second name of the file, another kind of
    file and a file that changes its size give nothing.
    """
    *folders, name = relative.split("/")
    flags = _FOLDER | os.O_NOFOLLOW
    try:
        with ExitStack() as held:
            start = (".", flags, root) if isinstance(root, int) else (root, flags)
            above, _state = held.enter_context(_opened(*start))
            for folder in folders:
                above, _state = held.enter_context(_opened(folder, flags, above))
            handle, info = held.enter_context(_opened(name, _FLAGS, above))
            if stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                return _bytes(handle, info.st_size)
    except (OSError, ValueError):
        pass
    return None


def held_selections(data: Path) -> dict[str, str]:
    """The reviewed selection of the cache below this folder, read while held.

    An absent, linked, shared or shapeless selection gives none. The cache, the
    selection and the folder above them are opened without following a link.
    """
    try:
        with _opened(data, _FOLDER | os.O_NOFOLLOW) as (root, _state):
            row, _hash = _paper(root, "public_cache/snapshot_pins.json")
    except Exception:
        return {}
    chosen = {key: str(value) for key, value in row.items() if valid_hash(value)}
    return chosen if len(chosen) == len(row) else {}


def held_within(folder: Path, identity: str, key: str, bound: int) -> bool:
    """The copy is whole, carries this key, and its body is within the bound."""
    return held_copy(folder, identity, key, bound) is not None


def held_names(root: Path, relative: str) -> tuple[str, ...]:
    """The names in one folder below this one. A link on the way gives none."""
    flags = _FOLDER | os.O_NOFOLLOW
    try:
        with ExitStack() as held:
            above, _state = held.enter_context(_opened(root, flags))
            for folder in relative.split("/"):
                above, _state = held.enter_context(_opened(folder, flags, above))
            return tuple(sorted(os.listdir(above)))
    except OSError:
        return ()
