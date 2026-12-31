"""One kept copy of a handed-over source, read within its confirmed bound.

The rules of the index and the receipt are those of read_snapshot, which hashes
a body of any size and by its name. Here nothing is opened before its name is
checked, no link is followed, and the body is measured and hashed through one
open file, never past the bound. The module only reads.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from eii_custodian.publicdata.fetch.bounded import CHUNK_BYTES
from eii_custodian.publicdata.fetch.snapshots import utc
from eii_custodian.worldgen.sealed import valid_hash

_EXTENSION = re.compile(r"[a-z][a-z0-9.]*")
_SHARED = ("source_id", "key", "retrieved_utc", "source_modified", "sha256", "bytes")
_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC


@contextmanager
def _regular(folder: Path, relative: str) -> Iterator[tuple[int, int]]:
    """The open file and its size; a link or another kind of file refuses."""
    path = folder / relative
    if not path.parent.resolve().is_relative_to(folder.resolve()):
        raise ValueError
    handle = os.open(path, _FLAGS)
    try:
        info = os.fstat(handle)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError
        yield handle, info.st_size
    finally:
        os.close(handle)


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


def _paper(folder: Path, relative: str) -> tuple[dict[str, object], str]:
    """The object of an index row or a receipt, and the hash of its bytes."""
    with _regular(folder, relative) as (handle, size):
        body = b""
        while len(body) < size and (chunk := os.read(handle, size - len(body))):
            body += chunk
    value = json.loads(body)
    if type(value) is not dict:
        raise ValueError
    return value, hashlib.sha256(body).hexdigest()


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


def _whole(folder: Path, identity: str, key: str, bound: int) -> bool:
    if not valid_hash(identity):
        return False
    row, _hash = _paper(folder, f"index/{identity}.json")
    if row["key"] != key:
        return False
    body, receipt = _names(row, identity)
    side, receipt_hash = _paper(folder, receipt)
    if receipt_hash != row["receipt_sha256"] or type(row["bytes"]) is not int:
        return False
    if any(side.get(name) != row.get(name) for name in _SHARED):
        return False
    with _regular(folder, body) as (handle, size):
        if size > bound or size != row["bytes"]:
            return False
        return _digest(handle, size) == row["sha256"]


def held_within(folder: Path, identity: str, key: str, bound: int) -> bool:
    """The copy is whole, carries this key, and its body is within the bound."""
    try:
        return _whole(folder, identity, key, bound)
    except Exception:  # missing, unreadable, shapeless or changed while read
        return False
