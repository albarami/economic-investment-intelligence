"""Invented further tables as handed bytes, with the declaration the reader demands."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

DECLARATION = "declared_format.json"
# The period and the paid population of the invented requests. An entry that
# names neither gets these, so a carried case without them meets no period or
# population gap of its own making beside the gap that it asks for.
PERIOD = "2018"
POPULATION = "invented_paid"
NOT_HANDED_SHA256 = hashlib.sha256(b"an invented table that is not handed").hexdigest()


def table_bytes(header: Sequence[str], rows: Sequence[Sequence[str]]) -> bytes:
    """One invented table as the bytes of its CSV text."""
    text = io.StringIO(newline="")
    writer = csv.writer(text)
    writer.writerow(header)
    writer.writerows(rows)
    return text.getvalue().encode()


def completed(
    raw: Mapping[str, object],
    tables: Mapping[str, bytes],
    *,
    period: str = PERIOD,
    population: str = POPULATION,
) -> bytes:
    """The declaration as bytes; an entry keeps every field that it names.

    An entry without `sha256` gets the digest of the bytes handed for its role,
    and one without `period` or `population` gets the invented ones, because the
    reader refuses an entry that lacks any of the three.
    """
    payload = dict(raw)
    entries = payload.get("further_tables")
    if isinstance(entries, list):
        payload["further_tables"] = [
            _completed_entry(entry, tables, period, population) for entry in entries
        ]
    return json.dumps(payload).encode()


def _completed_entry(
    entry: object, tables: Mapping[str, bytes], period: str, population: str
) -> object:
    if not isinstance(entry, dict):
        return entry
    item = dict(entry)
    data = tables.get(str(item.get("role")))
    digest = NOT_HANDED_SHA256 if data is None else hashlib.sha256(data).hexdigest()
    item.setdefault("sha256", digest)
    item.setdefault("period", period)
    item.setdefault("population", population)
    return item


def declaration_bytes(
    entries: Sequence[Mapping[str, object]],
    tables: Mapping[str, bytes],
    *,
    period: str = PERIOD,
    population: str = POPULATION,
) -> bytes:
    """A whole invented declaration of `entries`, completed for `tables`."""
    raw = {
        "min_companies": 1,
        "min_employees": 1,
        "salary_rounding_unit": "1",
        "further_tables": [dict(entry) for entry in entries],
    }
    return completed(raw, tables, period=period, population=population)


def handed_further(
    folder: Path, *, period: str = PERIOD, population: str = POPULATION
) -> tuple[dict[str, bytes], bytes]:
    """Read the declared tables of a test folder; hand over their bytes by role.

    A declared table that the folder does not hold is not handed. The second
    value is the folder's declaration, completed for the handed bytes.
    """
    raw = json.loads((folder / DECLARATION).read_bytes())
    tables: dict[str, bytes] = {}
    for entry in raw.get("further_tables", []):
        path = folder / entry["file"]
        if path.is_file():
            tables[entry["role"]] = path.read_bytes()
    return tables, completed(raw, tables, period=period, population=population)


class Recorded(Mapping[str, bytes]):
    """Handed tables that note every look-up in `seen`."""

    def __init__(self, tables: Mapping[str, bytes], seen: list[str]) -> None:
        self._tables = tables
        self._seen = seen

    def __getitem__(self, role: str) -> bytes:
        self._seen.append("item")
        return self._tables[role]

    def __iter__(self) -> Iterator[str]:
        self._seen.append("iter")
        return iter(self._tables)

    def __len__(self) -> int:
        self._seen.append("len")
        return len(self._tables)

    def __contains__(self, role: object) -> bool:
        self._seen.append("contains")
        return role in self._tables
