"""Computed-entry provenance only; no computed payload or build invocation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from eii_custodian.worldgen.calibration.manifest import PublicAnchor
from eii_custodian.worldgen.calibration.values import _hidden
from eii_custodian.worldgen.sealed import refuse, valid_hash

_TEXT_FIELDS = frozenset({"key", "computed_by", "computed_version", "unit"})
_ENTRY_FIELDS = _TEXT_FIELDS | {"sources", "reviewed_list_sha256", "result_sha256"}
_SOURCE_TEXT = frozenset(
    {"source_id", "file_key", "publisher", "dataset", "licence", "retrieved_on"}
)
_SOURCE_FIELDS = _SOURCE_TEXT | {"sha256"}


@dataclass(frozen=True, slots=True, repr=False)
class ComputedEntryRecord:
    """Handed method metadata and digests; never the computed result itself."""

    key: str
    computed_by: str
    computed_version: str
    unit: str
    sources: tuple[PublicAnchor, ...]
    reviewed_list_sha256: str
    result_sha256: str

    def __repr__(self) -> str:
        return _hidden("ComputedEntryRecord")


def encode_computed_entries(value: object) -> list[dict[str, Any]] | str:
    """Verify handed anchors before projecting their public attribution only."""
    if type(value) is str and value == "absent":
        return "absent"
    if type(value) is not tuple:
        refuse("RECORD_SHAPE")
    entries = []
    for row in value:
        if type(row) is not ComputedEntryRecord or type(row.sources) is not tuple:
            refuse("RECORD_SHAPE")
        sources = []
        for anchor in row.sources:
            if type(anchor) is not PublicAnchor:
                refuse("RECORD_SHAPE")
            failed = False
            try:
                anchor.verify()
            except Exception:
                failed = True
            if failed:
                # Outside the handler: even a damaged receipt has no error chain.
                refuse("RECORD_BINDING")
            sources.append({key: getattr(anchor, key) for key in _SOURCE_FIELDS})
        entries.append(
            {
                **{key: getattr(row, key) for key in _TEXT_FIELDS},
                "sources": sources,
                "reviewed_list_sha256": row.reviewed_list_sha256,
                "result_sha256": row.result_sha256,
            }
        )
    return entries


def _rows(value: Any, fields: frozenset[str]) -> list[dict[str, Any]]:
    if type(value) is not list or not value:
        refuse("RECORD_SHAPE")
    for row in value:
        if type(row) is not dict or set(row) != fields:
            refuse("RECORD_SHAPE")
    return value


def _texts(row: dict[str, Any], fields: frozenset[str]) -> None:
    if any(type(row[key]) is not str or not row[key].strip() for key in fields):
        refuse("RECORD_SHAPE")


def _unique(rows: list[dict[str, Any]], *keys: str) -> None:
    if len({tuple(row[key] for key in keys) for row in rows}) != len(rows):
        refuse("RECORD_SHAPE")


def _source(row: dict[str, Any], public_hashes: set[str]) -> None:
    _texts(row, _SOURCE_TEXT)
    if row["file_key"].split("/")[0] != row["source_id"]:
        refuse("RECORD_SHAPE")
    if not valid_hash(row["sha256"]):
        refuse("RECORD_DIGEST")
    failed = False
    try:
        failed = (
            date.fromisoformat(row["retrieved_on"]).isoformat() != row["retrieved_on"]
        )
    except ValueError:
        failed = True
    if failed:
        refuse("RECORD_SHAPE")
    if row["sha256"] not in public_hashes:
        refuse("RECORD_BINDING")


def validate_computed_entries(document: dict[str, Any]) -> None:
    """Check byte-visible rules and normalize order; no payload is available here."""
    value = document["computed_entries"]
    if type(value) is str and value == "absent":
        return
    entries = _rows(value, _ENTRY_FIELDS)
    public = document["public_files"]
    if type(public) is not list:
        refuse("RECORD_BINDING")
    public_hashes = {row[1] for row in public}
    for row in entries:
        _texts(row, _TEXT_FIELDS)
        reviewed = row["reviewed_list_sha256"]
        if not valid_hash(row["result_sha256"]) or not (
            (type(reviewed) is str and reviewed == "absent") or valid_hash(reviewed)
        ):
            refuse("RECORD_DIGEST")
        if reviewed != "absent" and reviewed not in public_hashes:
            refuse("RECORD_BINDING")
        sources = _rows(row["sources"], _SOURCE_FIELDS)
        for source in sources:
            _source(source, public_hashes)
        # Two files may hold the same bytes; their registry keys tell them apart.
        _unique(sources, "file_key")
        row["sources"] = sorted(
            sources, key=lambda source: (source["source_id"], source["file_key"])
        )
    _unique(entries, "key")
    document["computed_entries"] = sorted(entries, key=lambda row: row["key"])
