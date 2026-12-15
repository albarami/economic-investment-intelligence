"""Invented FC company rows for the unmounted name reader."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import duckdb

from eii_product.store.embedded import EmbeddedStore
from eii_product.store.registry import PACKAGED

RELEASE = "ab" * 32
SHA = "cd" * 32
SOURCE = "fc_register/file"
LICENCE = "Invented terms"
RETRIEVED = date(2026, 1, 15)
METHOD = "Production.register_tables@1"
ENGLISH = "Invented Beta 2"
ARABIC = "بيت 4"
OTHER = "Invented Alpha 1"
LABEL = "Invented Gamma"
OTHER_LANGUAGE = "عربي موجود"
EXTERNAL = "External card 7"
ARABIC_INDIC = "Invented House \u0661"
EASTERN_INDIC = "Invented House \u06f1"
MIXED_DIGIT = "Invented House 4\u0662"
COUNT_YEAR = "2024"
COUNT_CODE = "place:invented-tower"
COUNT_VALUE = 4

Company = tuple[str, str | None, str | None, str, int | None]


def default_companies() -> tuple[Company, ...]:
    """The invented register rows the name tests share."""
    return (
        ("INV-FC-ALPHA", OTHER, "الفا 2", SOURCE, 15),
        ("INV-FC-BETA", ENGLISH, ARABIC, SOURCE, 15),
        ("INV-FC-BLANK", None, OTHER_LANGUAGE, SOURCE, 15),
        ("INV-FC-GAMMA", LABEL, "جاما", SOURCE, None),
        ("INV-FC-PAD", " Invented Pad 3", "حشوة 6", SOURCE, 15),
        ("INV-FC-SPACE", "   ", "مسافة 5", SOURCE, 15),
        ("INV-FC-ARABIC-INDIC", ARABIC_INDIC, "بيت", SOURCE, 15),
        ("INV-FC-EASTERN", EASTERN_INDIC, "بيت", SOURCE, 15),
        ("INV-FC-MIXED", MIXED_DIGIT, "بيت", SOURCE, 15),
        ("INV-BIZ-ONE", "Commerce 9", "تجارة 8", "biz_register", 15),
    )


def _insert_companies(
    connection: duckdb.DuckDBPyConnection, rows: Sequence[Company]
) -> None:
    connection.execute(
        """
        CREATE TABLE pub_register_company (
            registration_number VARCHAR NOT NULL,
            name_en VARCHAR,
            name_ar VARCHAR,
            source_id VARCHAR NOT NULL,
            registered_cell BIGINT
        )
        """
    )
    connection.executemany(
        "INSERT INTO pub_register_company VALUES (?, ?, ?, ?, ?)",
        list(rows),
    )


def _insert_manifest(connection: duckdb.DuckDBPyConnection) -> None:
    connection.execute(
        """
        CREATE TABLE release_manifest (
            release_id VARCHAR, table_name VARCHAR, provenance_class VARCHAR,
            file VARCHAR, sha256 VARCHAR, row_count BIGINT, schema_sha256 VARCHAR,
            release_kind VARCHAR, release_contract_version VARCHAR, build_id VARCHAR,
            built_at VARCHAR, code_version VARCHAR, rules_version_id VARCHAR,
            engine_versions VARCHAR, fc_register_sha256 VARCHAR
        )
        """
    )
    connection.execute(
        "INSERT INTO release_manifest VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            RELEASE,
            "pub_register_company",
            "public",
            "invented.parquet",
            SHA,
            1,
            SHA,
            "public_only",
            "v1",
            "invented-build",
            "2026-01-15T00:00:00Z",
            "invented",
            "invented-rules",
            "invented-engine",
            SHA,
        ],
    )


def _insert_lineage(
    connection: duckdb.DuckDBPyConnection,
    *,
    present: bool,
    source_id: str,
) -> None:
    connection.execute(
        """
        CREATE TABLE fact_lineage (
            lineage_id VARCHAR, table_name VARCHAR, source_id VARCHAR,
            input_class VARCHAR, transform VARCHAR
        )
        """
    )
    if not present:
        return
    connection.execute(
        "INSERT INTO fact_lineage VALUES (?, ?, ?, ?, ?)",
        [
            "lin_pub_register_company",
            "pub_register_company",
            source_id,
            "public",
            METHOD,
        ],
    )


def _insert_source(
    connection: duckdb.DuckDBPyConnection,
    *,
    source_id: str,
    licence: str | None,
    retrieved: date | None,
    digest: str | None,
) -> None:
    connection.execute(
        """
        CREATE TABLE source_registry (
            source_id VARCHAR, kind VARCHAR, publisher VARCHAR, title VARCHAR,
            url VARCHAR, licence VARCHAR, licence_basis VARCHAR, terms_words VARCHAR,
            terms_read_on VARCHAR, retrieved_on DATE, sha256 VARCHAR
        )
        """
    )
    connection.execute(
        "INSERT INTO source_registry VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            source_id,
            "public_dataset",
            "Invented Publisher",
            "Invented FC register",
            "https://invented.invalid/fc",
            licence,
            "dataset",
            "INVENTED terms of this receipt",
            "2026-04-05",
            retrieved,
            digest,
        ],
    )


@contextmanager
def open_store(
    tmp_path: Path,
    *,
    companies: Sequence[Company] | None = None,
    lineage_source: str = SOURCE,
    lineage: bool = True,
    licence: str | None = LICENCE,
    retrieved: date | None = RETRIEVED,
    digest: str | None = SHA,
    database_name: str = "fc-name.duckdb",
) -> Iterator[EmbeddedStore]:
    """One invented release database, closed when the caller finishes."""
    path = tmp_path / database_name
    connection = duckdb.connect(str(path))
    _insert_companies(
        connection, default_companies() if companies is None else companies
    )
    _insert_manifest(connection)
    _insert_lineage(connection, present=lineage, source_id=lineage_source)
    _insert_source(
        connection,
        source_id=lineage_source,
        licence=licence,
        retrieved=retrieved,
        digest=digest,
    )
    connection.close()
    store = EmbeddedStore(path, RELEASE, PACKAGED)
    try:
        yield store
    finally:
        store.close()
