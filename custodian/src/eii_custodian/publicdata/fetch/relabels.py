"""Read reviewed licence corrections without rewriting immutable fetch receipts."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from .private_use import (
    PRIVATE_USE_KEYS,
    PRIVATE_USE_MARKER,
    REGISTRY_FIELD,
    receipt_licence_disagreement,
)
from .registry import Entry, load_registry, registry_path

_FIELDS = frozenset({"licence_id", "licence_basis"})
_COLUMNS = frozenset(
    {"key", "source_id", "field", "before", "after", "commit", "record"}
)


class ReceiptRelabelError(ValueError):
    """A closed table diagnostic or the existing receipt identity mismatch."""


@dataclass(frozen=True)
class ReceiptRelabel:
    key: str
    source_id: str
    field: str
    before: str
    after: str
    commit: str
    record: str


def _unique_columns(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ReceiptRelabelError("receipt_relabel_duplicate_column")
        result[key] = value
    return result


def load_receipt_relabels(
    path: Path | None = None, *, entries: Sequence[Entry] | None = None
) -> tuple[ReceiptRelabel, ...]:
    """Validate every row against today's registry, including unused rows."""
    selected = (
        path if path is not None else registry_path().with_name("receipt_relabels.json")
    )
    try:
        document = json.loads(
            selected.read_text(encoding="utf-8"), object_pairs_hook=_unique_columns
        )
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ReceiptRelabelError("receipt_relabel_unreadable") from exc
    if not isinstance(document, list):
        raise ReceiptRelabelError("receipt_relabel_root")
    registry = {
        entry.key: entry for entry in (load_registry() if entries is None else entries)
    }
    result: list[ReceiptRelabel] = []
    seen: set[tuple[str, str]] = set()
    for raw in document:
        if not isinstance(raw, dict):
            raise ReceiptRelabelError("receipt_relabel_row")
        if set(raw) - _COLUMNS:
            raise ReceiptRelabelError("receipt_relabel_unknown_column")
        if _COLUMNS - set(raw):
            raise ReceiptRelabelError("receipt_relabel_missing_column")
        if any(not isinstance(value, str) for value in raw.values()):
            raise ReceiptRelabelError("receipt_relabel_value_type")
        row = ReceiptRelabel(**raw)
        if row.field not in _FIELDS:
            raise ReceiptRelabelError("receipt_relabel_field")
        if row.key not in registry:
            raise ReceiptRelabelError("receipt_relabel_key")
        entry = registry[row.key]
        if row.source_id != entry.source_id:
            raise ReceiptRelabelError("receipt_relabel_source")
        if row.after != getattr(entry, row.field):
            raise ReceiptRelabelError("receipt_relabel_after")
        if (row.key, row.field) in seen:
            raise ReceiptRelabelError("receipt_relabel_duplicate")
        if re.fullmatch(r"[a-f0-9]{40}", row.commit) is None:
            raise ReceiptRelabelError("receipt_relabel_commit")
        if re.fullmatch(r"[0-9]{4}", row.record) is None:
            raise ReceiptRelabelError("receipt_relabel_record")
        seen.add((row.key, row.field))
        result.append(row)
    return tuple(result)


def relabel_receipt(entry: Entry, receipt: Mapping[str, Any]) -> dict[str, Any]:
    """Copy a receipt, admitting only an exact reviewed before/after tuple.

    Identity keys are immutable. Notes identify each applied table row by all
    its fields, including the reviewed commit and proposed decision record.
    """
    relabels = None
    result = dict(receipt)
    notes = []
    for field in ("source_id", "key", "licence_id", "licence_basis"):
        if field == "licence_id" and REGISTRY_FIELD in receipt:
            if reason := receipt_licence_disagreement(entry, receipt):
                raise ReceiptRelabelError(
                    f"{entry.source_id}: receipt {reason} mismatch"
                )
            continue
        expected = getattr(entry, field)
        if receipt.get(field) == expected:
            continue
        if relabels is None:
            relabels = load_receipt_relabels()
        matched = next(
            (
                row
                for row in relabels
                if row.key == entry.key
                and row.source_id == entry.source_id
                and row.field == field
                and row.before == receipt.get(field)
                and row.after == expected
            ),
            None,
        )
        if matched is None:
            raise ReceiptRelabelError(f"{entry.source_id}: receipt {field} mismatch")
        result[field] = expected
        notes.append(asdict(matched))
    if notes:
        result["receipt_relabels"] = notes
    return result


def reader_relabel_reason(entry: Entry, receipt: Mapping[str, Any], reason: str) -> str:
    """Map only the listed bare marker's legacy refusal at a reader boundary."""
    if (
        reason == f"{entry.source_id}: receipt licence_id mismatch"
        and entry.key in PRIVATE_USE_KEYS
        and receipt.get("licence_id") == PRIVATE_USE_MARKER
        and REGISTRY_FIELD not in receipt
    ):
        field = receipt_licence_disagreement(entry, receipt)
        return f"{entry.source_id}: receipt {field} mismatch"
    return reason
