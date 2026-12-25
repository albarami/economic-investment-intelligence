"""Reviewed register words. A real build refuses at the first unlisted word."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from eii_custodian.worldgen.employment.inputs import WorldRefusal

HEADER = (
    "field",
    "source",
    "published",
    "public_source",
    "value",
    "status",
    "reviewed_on",
)
FIELDS = frozenset(
    {"registration_status", "licence_status", "establishment_nationality"}
)
SOURCES = frozenset({"biz_register", "fc_register"})
STATUSES = frozenset({"mapped", "no_value", "unsettled"})
STATUS_VALUES = frozenset({"active", "suspended", "cancelled"})
STATUS_FIELDS = frozenset({"registration_status", "licence_status"})


def fold_word(text: str) -> str:
    """Trim, fold case and collapse inner spaces; no other likeness."""
    return " ".join(text.casefold().split())


@dataclass(frozen=True, repr=False)
class WordRow:
    field: str
    source: str
    published: str
    public_source: str
    value: str | None
    status: str
    reviewed_on: str


@dataclass(frozen=True, repr=False)
class RegisterWords:
    rows: tuple[WordRow, ...] = ()

    def lookup(self, field: str, source: str, published: str) -> WordRow | None:
        wanted = fold_word(published)
        for row in self.rows:
            if row.field == field and row.source == source and row.published == wanted:
                return row
        return None


def read_register_words(path: Path) -> RegisterWords:
    """Read the reviewed table. Refusals disclose no published word or path."""
    try:
        handle = path.open(newline="", encoding="utf-8")
    except OSError:
        raise WorldRefusal("register_words_unreadable") from None
    with handle:
        reader = csv.reader(handle)
        header = tuple(next(reader, ()))
        if header != HEADER:
            raise WorldRefusal("register_words_header")
        parsed: list[WordRow] = []
        seen: set[tuple[str, str, str]] = set()
        for raw in reader:
            if not raw or all(cell.strip() == "" for cell in raw):
                continue
            parsed.append(_row(raw, seen))
    return RegisterWords(tuple(parsed))


def _row(raw: list[str], seen: set[tuple[str, str, str]]) -> WordRow:
    padded = [*raw, *("" for _ in HEADER)][: len(HEADER)]
    field, source, published, public_source, value, status, reviewed_on = (
        cell.strip() for cell in padded
    )
    if field not in FIELDS:
        raise WorldRefusal("register_words_field")
    if source not in SOURCES:
        raise WorldRefusal("register_words_source")
    if status not in STATUSES:
        raise WorldRefusal("register_words_status")
    if status == "unsettled" and field != "establishment_nationality":
        raise WorldRefusal("register_words_unsettled")
    if status == "no_value" and field not in STATUS_FIELDS:
        raise WorldRefusal("register_words_no_value")
    if not public_source:
        raise WorldRefusal("register_words_public_source")
    try:
        date.fromisoformat(reviewed_on)
    except ValueError:
        raise WorldRefusal("register_words_date") from None
    mapped = value if value else None
    if status == "mapped":
        if mapped is None:
            raise WorldRefusal("register_words_value")
        if field in STATUS_FIELDS and mapped not in STATUS_VALUES:
            raise WorldRefusal("register_words_value")
    elif mapped is not None:
        raise WorldRefusal("register_words_value")
    folded = fold_word(published)
    key = (field, source, folded)
    if not folded or key in seen:
        raise WorldRefusal("register_words_duplicate")
    seen.add(key)
    return WordRow(field, source, folded, public_source, mapped, status, reviewed_on)
