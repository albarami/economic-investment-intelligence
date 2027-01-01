"""Refuse a table of the release with an empty or a repeated declared key.

The rule is the release checker's (DAT-75), over the same keys. Until
now only tests called the checker, so the build let such rows through (OI-593). The
checker itself is not imported: loading it runs code that a release writer may not run.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Mapping
from datetime import date
from decimal import Decimal

from eii_core.manifest import CATALOGUE, canonical_json
from eii_custodian.release.public_only import TableWrite

KEYS = {table.name: table.key for table in CATALOGUE}


# The publishers' own files give these rows: their keys are settled in OI-592 and
# OI-593. Each row is one that the release before holds, in every column. A row more,
# a row less or one changed value is refused until it was looked at and counted again.
# Each entry: how many rows, and one hash of them all.
KNOWN_ROWS: dict[str, tuple[int, str]] = {
    # 126 rows in 63 pairs of one key with two different values, and 373 rows
    # without an origin or a code.
    "pub_customs_import": (
        499,
        "ffea6318cf79cbc0ba3e2f6b2a166a4582f9af7b3d63a434041b5cc57e2cc294",
    ),
    # Rows without a date.
    "pub_licence_cancelled": (
        1221,
        "441aa805892435094b4cf59c8b292f361ffb5f79c4b19bbb71c3398e6cfd18c0",
    ),
}


def _text(value: object) -> object:
    """One value in one form, whichever writer decoded it."""
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    return value.isoformat() if isinstance(value, date) else value


def known_rows(rows: list[Mapping[str, object]]) -> tuple[int, str]:
    """Count and hash whole rows; their order does not matter."""
    lines = sorted(
        canonical_json({name: _text(value) for name, value in row.items()})
        for row in rows
    )
    text = "\n".join(lines).encode()
    return len(lines), hashlib.sha256(text).hexdigest()


def refuse_key_faults(table: TableWrite) -> None:
    """Hold every row of a table against the key that its contract declares."""
    key = KEYS[table.name]
    if not key or not set(key) <= {column.name for column in table.columns}:
        raise ValueError("column_mismatch")
    parts = [
        tuple("" if row[name] is None else str(row[name]) for name in key)
        for row in table.rows
    ]
    uses = Counter(parts)
    empty = {part for part in uses if not all(text.strip() for text in part)}
    faulty = [
        row
        for row, part in zip(table.rows, parts, strict=True)
        if part in empty or uses[part] > 1
    ]
    if not faulty:
        return
    known = KNOWN_ROWS.get(table.name)
    if known is not None and known_rows(faulty) == known:
        return
    raise ValueError("null_not_allowed" if empty else "duplicate_key")
