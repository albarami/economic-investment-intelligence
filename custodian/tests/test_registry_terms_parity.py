"""Bind document 04's terms record and quotations to their own registry keys."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.test_publicdata_registry import terms_words_absent_from_pack

from eii_custodian.publicdata.fetch.registry import (
    TERMS_WORDS_PENDING,
    Entry,
    load_registry,
)

HEADING = "### Registry terms record (S2-T21 row T)"
ALL_KEYS = "all rows of the source"


@dataclass(frozen=True)
class Record:
    source_id: str
    keys_cell: str
    date: str
    basis: str
    quotation: str
    date_kind: str

    def covers(self, entry: Entry) -> bool:
        keys = re.findall(r"`([^`]+)`", self.keys_cell)
        return self.source_id == entry.source_id and (
            self.keys_cell == ALL_KEYS or entry.key in keys
        )


def _table_rows(text: str) -> list[list[str]]:
    return [
        [cell.strip() for cell in line.split("|")[1:-1]]
        for line in text.splitlines()
        if line.startswith("|") and line.endswith("|")
    ]


def _keyed_rows(text: str) -> list[list[str]]:
    return [
        cells
        for cells in _table_rows(text)
        if cells and re.fullmatch(r"`[^`]+`", cells[0])
    ]


def _records(pack: str) -> list[Record]:
    _, found, section = pack.partition(HEADING + "\n")
    if not found:
        return []
    section = re.split(r"\n#{1,6} ", section, maxsplit=1)[0]
    records = []
    for cells in _table_rows(section):
        if (
            cells
            == [
                "source_id",
                "Registry keys covered",
                "Read on",
                "Basis",
                "Publisher words quoted in",
                "Date kind",
            ]
            or cells == ["---"] * 6
        ):
            continue
        assert len(cells) == 6, "terms record must have six cells"
        assert re.fullmatch(r"`[^`]+`", cells[0]), (
            "terms record source must be backticked"
        )
        records.append(Record(cells[0].strip("`"), *cells[1:]))
    return records


@pytest.fixture(scope="module")
def pack() -> str:
    path = repository_root(Path(__file__)) / "docs" / "04_PUBLIC_DATA_PACK.md"
    return path.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def entries() -> tuple[Entry, ...]:
    return load_registry()


def test_n1_each_entry_has_exactly_one_record(
    pack: str, entries: tuple[Entry, ...]
) -> None:
    records = _records(pack)
    triples = [(r.source_id, r.date, r.basis) for r in records]
    assert len(triples) == len(set(triples)), "N1: duplicate source/date/basis row"
    failures = [e.key for e in entries if sum(r.covers(e) for r in records) != 1]
    assert not failures, ("N1: entry must have exactly one record", failures)


def test_n2_date_and_basis_equal_registry(
    pack: str, entries: tuple[Entry, ...]
) -> None:
    records = _records(pack)
    assert records, "N2: terms record table missing"
    failures = [
        e.key
        for e in entries
        for r in records
        if r.covers(e)
        and (r.date, r.basis) != (e.terms_read_on, f"`{e.licence_basis}`")
    ]
    assert not failures, ("N2: registry date/basis mismatch", failures)


def test_n3_words_are_quoted_under_their_own_key(
    pack: str, entries: tuple[Entry, ...]
) -> None:
    rows = _keyed_rows(pack)
    failures = [
        e.key
        for e in entries
        if e.terms_words != TERMS_WORDS_PENDING
        and not any(
            terms_words_absent_from_pack((e,), " | ".join(row[1:])) == ()
            for row in rows
            if row[0] in {f"`{e.key}`", f"`{e.source_id}`"}
        )
    ]
    assert not failures, ("N3: terms absent from own keyed quotation", failures)


def test_n4_markers_and_date_kinds(pack: str, entries: tuple[Entry, ...]) -> None:
    records = _records(pack)
    assert records, "N4: terms record table missing"
    for e in entries:
        for r in records:
            if not r.covers(e):
                continue
            if e.terms_words != TERMS_WORDS_PENDING:
                assert r.date_kind == "read", ("N4: non-marker date kind", e.key)
                assert r.quotation != "marker", ("N4: non-marker quotation", e.key)
                continue
            assert r.quotation == "marker", ("N4: marker quotation", e.key)
            if e.terms_read_on == "pending":
                assert r.date_kind == "pending", ("N4: pending date kind", e.key)
            else:
                kind, separator, citation = r.date_kind.partition(";")
                if kind == "undetermined":
                    searched, unresolved, _ = citation.partition(
                        "unresolved; see OPEN_ITEMS"
                    )
                    prefix, has_search, records_read = searched.strip().partition(
                        "searched "
                    )
                    assert (
                        separator
                        and not prefix
                        and has_search
                        and records_read.strip(" ;")
                    ), ("N4: searched records missing", e.key)
                    assert unresolved, ("N4: unresolved marker missing", e.key)
                else:
                    assert kind in {"decision date", "check date"}, (
                        "N4: date kind",
                        e.key,
                    )
                    assert separator and citation.strip(), (
                        "N4: dated record citation",
                        e.key,
                    )


def test_n5_no_unknown_source_or_key(pack: str, entries: tuple[Entry, ...]) -> None:
    records = _records(pack)
    assert records, "N5: terms record table missing"
    by_key = {e.key: e.source_id for e in entries}
    for r in records:
        assert r.source_id in by_key.values(), ("N5: unknown source", r.source_id)
        if r.keys_cell == ALL_KEYS:
            continue
        assert re.fullmatch(r"`[^`]+`(?:, `[^`]+`)*", r.keys_cell), "N5: keys syntax"
        keys = re.findall(r"`([^`]+)`", r.keys_cell)
        assert len(keys) == len(set(keys)), "N5: duplicate key"
        for key in keys:
            assert key in by_key, ("N5: unknown key", key)
            assert by_key[key] == r.source_id, (
                "N5: key belongs to another source",
                key,
            )
