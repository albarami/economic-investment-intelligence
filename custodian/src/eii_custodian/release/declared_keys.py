"""Refuse a table of the release with an empty or a repeated declared key.

The rule is the release checker's (DAT-75), over the same keys. Until
now only tests called the checker, so the build let such rows through (OI-593). The
checker itself is not imported: loading it runs code that a release writer may not run.
"""

from __future__ import annotations

from eii_core.manifest import CATALOGUE
from eii_custodian.release.public_only import TableWrite

KEYS = {table.name: table.key for table in CATALOGUE}
# These two hold such rows as their publishers' files give them. Their key is
# settled in OI-592 and OI-593; until then the rows are compared one by one with
# the release before, outside this build.
OPEN_KEYS = frozenset({"pub_customs_import", "pub_licence_cancelled"})


def refuse_key_faults(table: TableWrite) -> None:
    """Hold every row of a table against the key that its contract declares."""
    if table.name in OPEN_KEYS:
        return
    key = KEYS[table.name]
    if not set(key) <= {column.name for column in table.columns}:
        # The rows of such a table cannot be put in order: the loader's digest,
        # which needs the same key, refuses the whole release.
        return
    seen: set[tuple[str, ...]] = set()
    for row in table.rows:
        parts = tuple("" if row[name] is None else str(row[name]) for name in key)
        if not all(part.strip() for part in parts):
            raise ValueError("null_not_allowed")
        if parts in seen:
            raise ValueError("duplicate_key")
        seen.add(parts)
