"""Private run evidence inside the custodian plane, never a release artefact.

This record differs from run to run. Keep it outside every folder compared by
compare_builds: it is no part of build identity. Each step needs a fresh process
interpreter; VmHWM is the highest resident memory since that process began, not
an increment attributable to a function. The caller supplies a monotonic clock
in whole nanoseconds and the Linux process status text, with no ambient defaults.
The caller owns each feed bundle and keeps its files unchanged during measurement.
No measurements, locations or digests are emitted to logs or exception messages.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from eii_custodian.conformance.constants import CONTRACT_TABLES
from eii_custodian.conformance.feed_hash import FeedHashRefusal, verified_tables
from eii_custodian.conformance.readers import ParquetReader, ReadFailure, csv_batches
from eii_custodian.worldgen.employment.constants import RUN_KIB_BYTES, RUN_MEMORY_FIELDS
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.sealed import (
    SealedWorldError,
    canonical,
    valid_hash,
    write_new_file,
)

_FEED_REASONS = frozenset(
    {
        "UNKNOWN_CONTRACT",
        "CONTRACT_MISMATCH",
        "MISSING_FILE",
        "EXTRA_FILE",
        "MANIFEST_INVALID",
        "HASH_MISMATCH",
        "PATH_OUTSIDE_BUNDLE",
        "VAULT_PATH",
        "LINK",
    }
)
REFUSALS = frozenset(
    {
        "RUN_SHAPE",
        "RUN_BATCH_SIZE",
        "RUN_READ",
        "RUN_FORMAT",
        "RUN_ROW_COUNT",
        "RUN_BOOLEAN",
        "RUN_INTEGER",
        "RUN_NEGATIVE",
        "RUN_STATUS",
        "RUN_MEMORY_MISSING",
        "RUN_MEMORY_DUPLICATE",
        "RUN_MEMORY_FORMAT",
        "RUN_MEMORY_UNIT",
        "RUN_MEMORY_INTEGER",
        "RUN_PROCESS_USED",
        "RUN_CLOCK_BACKWARD",
        "RUN_JSON",
        "RUN_DUPLICATE_KEY",
        "RUN_KEYS_EXTRA",
        "RUN_KEYS_MISSING",
        "RUN_VERSION",
        "RUN_DIGEST",
        "RUN_CONTRACT_UNKNOWN",
        "RUN_CONTRACT_DUPLICATE",
        "RUN_CONTRACT_MISSING",
        "RUN_CONTRACT_ORDER",
        "RUN_TABLE_UNKNOWN",
        "RUN_TABLE_DUPLICATE",
        "RUN_TABLE_MISSING",
        "RUN_TABLE_ORDER",
        "RUN_WRITE",
        *("RUN_FEED_" + reason for reason in _FEED_REASONS),
    }
)


class RunRecordError(WorldRefusal):
    """A closed word only; no source exception or caller value is retained."""

    def __init__(self, code: str) -> None:
        super().__init__(
            code if type(code) is str and code in REFUSALS else "RUN_SHAPE"
        )


class _PrivateEvidence:
    __slots__ = ()

    def __repr__(self) -> str:
        return "<private run evidence>"


@dataclass(frozen=True, slots=True, repr=False)
class TableRecord(_PrivateEvidence):
    name: str
    rows: int
    bytes: int


@dataclass(frozen=True, slots=True, repr=False)
class StepRecord(_PrivateEvidence):
    contract: str
    elapsed_ns: int
    highest_memory_bytes: int
    tables: tuple[TableRecord, ...]


@dataclass(frozen=True, slots=True, repr=False)
class RunRecord(_PrivateEvidence):
    input_record_sha256: str
    steps: tuple[StepRecord, ...]
    body: bytes


def _whole(value: object) -> int:
    if type(value) is not int:
        raise RunRecordError("RUN_BOOLEAN" if type(value) is bool else "RUN_INTEGER")
    if value < 0:
        raise RunRecordError("RUN_NEGATIVE")
    return value


def measure_bundle(
    bundle: Path, contract: str, *, batch_size: int
) -> tuple[TableRecord, ...]:
    """Count read rows in bounded pieces; sizes refer to those same verified files."""
    if type(batch_size) is not int or batch_size <= 0:
        raise RunRecordError("RUN_BATCH_SIZE")
    reason = "RUN_READ"
    try:
        verified = verified_tables(bundle, contract)
        result = []
        with ParquetReader() as reader:
            for item in sorted(
                verified, key=lambda item: CONTRACT_TABLES[contract].index(item.name)
            ):
                name = item.name
                declared = _whole(item.row_count)
                if item.path.suffix not in {".csv", ".parquet"}:
                    raise RunRecordError("RUN_FORMAT")
                stream = (
                    reader.batches(item.path, batch_size)
                    if item.path.suffix == ".parquet"
                    else csv_batches(item.path, batch_size)
                )
                count = 0
                with closing(stream):
                    next(stream)  # Header and physical types are not rows.
                    for batch in stream:
                        count += len(batch)
                if count != declared:
                    raise RunRecordError("RUN_ROW_COUNT")
                result.append(TableRecord(name, count, item.path.stat().st_size))
        return tuple(result)
    except RunRecordError:
        raise
    except FeedHashRefusal as error:
        reason = (
            "RUN_FEED_" + error.reason if error.reason in _FEED_REASONS else "RUN_READ"
        )
    except (OSError, ReadFailure, ValueError, RuntimeError):
        pass
    # Outside handlers: a reader exception can retain rows and private paths.
    raise RunRecordError(reason)


def memory_bytes(status: str) -> int:
    """Linux VmHWM in kB (KiB) becomes bytes; never substitute VmRSS."""
    if type(status) is not str:
        raise RunRecordError("RUN_STATUS")
    lines = [
        line.partition(":")[-1]
        for line in status.splitlines()
        if line.partition(":")[0] == "VmHWM"
    ]
    if not lines:
        raise RunRecordError("RUN_MEMORY_MISSING")
    if len(lines) != 1:
        raise RunRecordError("RUN_MEMORY_DUPLICATE")
    fields = lines[0].split()
    if len(fields) != RUN_MEMORY_FIELDS:
        raise RunRecordError("RUN_MEMORY_FORMAT")
    if fields[-1] != "kB":
        raise RunRecordError("RUN_MEMORY_UNIT")
    if re.fullmatch(r"[0-9]+", fields[0]) is None:
        raise RunRecordError("RUN_MEMORY_INTEGER")
    try:
        value = int(fields[0])
    except ValueError:
        pass
    else:
        return value * RUN_KIB_BYTES
    raise RunRecordError("RUN_MEMORY_INTEGER")


_step_used = False


def run_step(
    contract: str,
    build: Callable[[], Path],
    *,
    clock_ns: Callable[[], int],
    status_text: Callable[[], str],
    batch_size: int,
) -> StepRecord:
    """Consume this process once, even on failure. Never retain a failed result.

    Time and high-water memory are sampled immediately after feed production,
    before the separate row-count walk. The build's own exception propagates
    unchanged, without reading the end clock or process state.
    """
    global _step_used
    if _step_used:
        raise RunRecordError("RUN_PROCESS_USED")
    _step_used = True
    start_ns = _whole(clock_ns())
    bundle = build()
    end_ns = _whole(clock_ns())
    if end_ns < start_ns:
        raise RunRecordError("RUN_CLOCK_BACKWARD")
    highest_memory_bytes = memory_bytes(status_text())
    tables = measure_bundle(bundle, contract, batch_size=batch_size)
    return StepRecord(contract, end_ns - start_ns, highest_memory_bytes, tables)


def _keys(value: object, expected: set[str]) -> dict[str, Any]:
    if type(value) is not dict:
        raise RunRecordError("RUN_SHAPE")
    if set(value) - expected:
        raise RunRecordError("RUN_KEYS_EXTRA")
    if expected - set(value):
        raise RunRecordError("RUN_KEYS_MISSING")
    return value


def _pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in items:
        if key in result:
            raise RunRecordError("RUN_DUPLICATE_KEY")
        result[key] = value
    return result


def _json(body: bytes) -> dict[str, Any]:
    if type(body) is not bytes:
        raise RunRecordError("RUN_SHAPE")
    reason = "RUN_JSON"
    try:
        value = json.loads(body, object_pairs_hook=_pairs)
    except RunRecordError:
        reason = "RUN_DUPLICATE_KEY"
    except (ValueError, UnicodeError, RecursionError):
        pass
    else:
        return _keys(value, {"version", "input_record_sha256", "steps"})
    raise RunRecordError(reason)


def _members(
    value: object, expected: tuple[str, ...], key: str, kind: str
) -> list[dict[str, Any]]:
    if type(value) is not list or any(type(item) is not dict for item in value):
        raise RunRecordError("RUN_SHAPE")
    names: list[str] = []
    for item in value:
        if key not in item:
            raise RunRecordError("RUN_KEYS_MISSING")
        name = item[key]
        if type(name) is not str or name not in expected:
            raise RunRecordError("RUN_" + kind + "_UNKNOWN")
        if name in names:
            raise RunRecordError("RUN_" + kind + "_DUPLICATE")
        names.append(name)
    if set(names) != set(expected):
        raise RunRecordError("RUN_" + kind + "_MISSING")
    if tuple(names) != expected:
        raise RunRecordError("RUN_" + kind + "_ORDER")
    return value


def _table(value: object) -> TableRecord:
    item = _keys(value, {"name", "rows", "bytes"})
    return TableRecord(item["name"], _whole(item["rows"]), _whole(item["bytes"]))


def _step(value: object) -> StepRecord:
    item = _keys(value, {"contract", "elapsed_ns", "highest_memory_bytes", "tables"})
    tables = _members(
        item["tables"], CONTRACT_TABLES[item["contract"]], "name", "TABLE"
    )
    return StepRecord(
        item["contract"],
        _whole(item["elapsed_ns"]),
        _whole(item["highest_memory_bytes"]),
        tuple(_table(table) for table in tables),
    )


def read_record(body: bytes) -> RunRecord:
    """Read the closed, fixed-order document; retain only canonical JSON bytes."""
    item = _json(body)
    if _whole(item["version"]) != 1:
        raise RunRecordError("RUN_VERSION")
    if not valid_hash(item["input_record_sha256"]):
        raise RunRecordError("RUN_DIGEST")
    entries = _members(item["steps"], tuple(CONTRACT_TABLES), "contract", "CONTRACT")
    steps = tuple(_step(entry) for entry in entries)
    return RunRecord(item["input_record_sha256"], steps, canonical(item))


def make_record(input_record_sha256: str, steps: tuple[StepRecord, ...]) -> RunRecord:
    """Bind already measured steps to the unsigned input record's SHA-256."""
    return read_record(
        canonical(
            {
                "version": 1,
                "input_record_sha256": input_record_sha256,
                "steps": [
                    {
                        "contract": step.contract,
                        "elapsed_ns": step.elapsed_ns,
                        "highest_memory_bytes": step.highest_memory_bytes,
                        "tables": [
                            {
                                "name": table.name,
                                "rows": table.rows,
                                "bytes": table.bytes,
                            }
                            for table in step.tables
                        ],
                    }
                    for step in steps
                ],
            }
        )
    )


def write_record(destination: Path, record: RunRecord) -> None:
    """Create only; delegate no-follow/exclusive output to the existing writer."""
    checked = read_record(record.body)
    if checked != record:
        raise RunRecordError("RUN_SHAPE")
    try:
        write_new_file(destination, checked.body)
    except SealedWorldError:
        pass
    else:
        return
    raise RunRecordError("RUN_WRITE")
