"""Read-only blocking handoff for the selected accident snapshot."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal, NoReturn
from urllib.parse import parse_qs, urlsplit

from .assembly import AssemblyError
from .assembly_reports import require_complete
from .fetch.partitions import PartitionError, load_partition_spans
from .fetch.resume import RUN_NAME
from .fetch.snapshots import SnapshotError, read_snapshot, reviewed_selections

_Reason = Literal[
    "accident_spans_unconfirmed",
    "accident_selection_missing",
    "accident_receipt_invalid",
    "accident_partition_year",
    "accident_partition_span",
    "accident_partition_hash",
    "accident_partition_count",
    "accident_plan_changed",
    "accident_assembly_unbound",
    "accident_assembly_unsuccessful",
    "accident_assembly_unconsumed",
    "accident_build_incomplete",
]


class AccidentStartRefused(Exception):
    """A closed reason; the consumer must not read the accident table."""

    def __init__(self, reason: _Reason) -> None:
        super().__init__(reason)


def _refuse(reason: _Reason) -> NoReturn:
    raise AccidentStartRefused(reason) from None


def _requests(value: object) -> list[dict[str, Any]]:
    if (
        not isinstance(value, list)
        or len(value) < 3
        or any(
            not isinstance(row, dict)
            or not {"url", "sha256", "bytes", "row_count"} <= row.keys()
            for row in value
        )
    ):
        _refuse("accident_receipt_invalid")
    return value


def _years(pages: list[dict[str, Any]], spans: dict[int, tuple[int, int]]) -> list[int]:
    years: list[int] = []
    for page in pages:
        try:
            url = page["url"]
            where = (
                parse_qs(urlsplit(url).query, keep_blank_values=True).get("where", [])
                if isinstance(url, str)
                else []
            )
        except ValueError:
            where = []
        match = (
            re.fullmatch(r"year\(accident_year\)=([0-9]{4})", where[0])
            if len(where) == 1
            else None
        )
        if match is None:
            _refuse("accident_partition_year")
        years.append(int(match[1]))
    if len(set(years)) != len(years) or set(years) != set(spans):
        _refuse("accident_partition_year")
    return years


def _page_checks(
    pages: list[dict[str, Any]], years: list[int], spans: dict[int, tuple[int, int]]
) -> None:
    for page, year in zip(pages, years, strict=True):
        size = page["bytes"]
        low, high = spans[year]
        if type(size) is not int or not low <= size <= high:
            _refuse("accident_partition_span")
    hashes: set[str] = set()
    for page in pages:
        digest = page["sha256"]
        if (
            not isinstance(digest, str)
            or re.fullmatch(r"[0-9a-f]{64}", digest) is None
            or digest in hashes
        ):
            _refuse("accident_partition_hash")
        hashes.add(digest)


def _counts(requests: list[dict[str, Any]], body: bytes) -> None:
    meta, plan, pages = requests[0], requests[1], requests[2:]
    if any(
        type(page["row_count"]) is not int or page["row_count"] <= 0 for page in pages
    ):
        _refuse("accident_partition_count")
    if type(plan["row_count"]) is not int or plan["row_count"] != len(pages):
        _refuse("accident_plan_changed")
    try:
        rows = json.loads(body)
    except (ValueError, UnicodeError):
        _refuse("accident_partition_count")
    total = sum(page["row_count"] for page in pages)
    if (
        not isinstance(rows, list)
        or type(meta["row_count"]) is not int
        or meta["row_count"] != total
        or len(rows) != total
    ):
        _refuse("accident_partition_count")


def _record(path: Path, reason: _Reason) -> dict[str, Any]:
    try:
        value = json.loads(path.read_bytes())
    except (OSError, ValueError):
        _refuse(reason)
    if not isinstance(value, dict):
        _refuse(reason)
    return value


def _assembly(cache: Path, identity: str) -> None:
    record = _record(
        cache / "assembly/reviewed_selections.json", "accident_assembly_unbound"
    )
    selected = record.get("selected")
    if not isinstance(selected, dict) or selected.get("accident") != identity:
        _refuse("accident_assembly_unbound")
    audit = _record(
        cache / "assembly/final_audit.json", "accident_assembly_unsuccessful"
    )
    try:
        require_complete(audit)
    except (AssemblyError, AttributeError, TypeError):
        _refuse("accident_assembly_unsuccessful")
    consumed = [row for row in audit["completeness"] if row.get("id") == "accident"]
    if len(consumed) != 1 or consumed[0].get("state") != "in use":
        _refuse("accident_assembly_unconsumed")
    run = _record(cache / RUN_NAME, "accident_build_incomplete")
    if run.get("state") != "complete":
        _refuse("accident_build_incomplete")


def accident_start_check(cache: Path) -> dict[str, object]:
    """Enforce decision 0098 item 4's blocking accident handoff check.

    S3-T12#11 calls this before it reads the accident table. Only the reviewed
    spans, named selected snapshot and same-cache assembly records are read;
    this function performs no scan, network request or write.
    """
    try:
        spans = load_partition_spans()
    except PartitionError:
        _refuse("accident_spans_unconfirmed")
    try:
        identity = reviewed_selections(cache).get("accident")
    except SnapshotError:
        _refuse("accident_selection_missing")
    if identity is None:
        _refuse("accident_selection_missing")
    try:
        snapshot = read_snapshot(cache / "accident", identity)
        body = snapshot.body
    except (SnapshotError, OSError):
        _refuse("accident_receipt_invalid")
    if (
        snapshot.sidecar.get("source_id") != "accident"
        or snapshot.sidecar.get("key") != "accident"
    ):
        _refuse("accident_receipt_invalid")
    requests = _requests(snapshot.sidecar.get("requests"))
    years = _years(requests[2:], spans)
    _page_checks(requests[2:], years, spans)
    _counts(requests, body)
    _assembly(cache, identity)
    return {
        "identity": identity,
        "sha256": snapshot.sha256,
        "retrieved_utc": snapshot.sidecar.get("retrieved_utc"),
        "years": sorted(years),
        "state": "start_allowed",
    }
