"""Every stored query is planned against a release that the builder wrote.

A hand-made table can hold a column that the builder never writes. Here the
licence tables come from the series stage, the producer and the release build;
the release writer writes every other table with the columns of document 03.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import duckdb
import pytest
from licence_release_fixture import SERIES_TABLES, build_licence_release
from public_release_fixture import build_fixture

from eii_product.store.loader import build_reader
from eii_product.store.registry import PACKAGED, bind, sample_params
from eii_product.store.release_check import check_release

# The only tables a query may name that a release may not hold, with the reason.
# A query on another absent table, or on an absent column, is a fault.
ABSENT_TABLES = {
    "pub_accident_zone": "written only when an accident snapshot is selected",
    "pub_pop_agesex_grid": "held back by the producer's closed deferral (D29)",
    "pub_register_company": "written only when the register files are supplied",
    "pub_venue_busyness": "held back while its source stays unconfirmed (C37)",
}


def sweep(connection: duckdb.DuckDBPyConnection) -> tuple[set[str], dict[str, str]]:
    """Plan every query; return the allowed absent tables and the faults."""
    held = {
        name
        for (name,) in connection.execute(
            "SELECT table_name FROM information_schema.tables"
        ).fetchall()
    }
    absent: set[str] = set()
    faults: dict[str, str] = {}
    for spec in PACKAGED.queries:
        missing = {table.name for table in spec.tables} - held
        if missing and missing <= ABSENT_TABLES.keys():
            absent |= missing
            continue
        sql, bound = bind(spec, sample_params(spec), "embedded")
        try:
            connection.execute("EXPLAIN " + sql, bound).fetchall()
        except duckdb.Error as error:
            faults[spec.name] = str(error).splitlines()[0]
    return absent, faults


@pytest.fixture(scope="module")
def reader(tmp_path_factory):
    whole = tmp_path_factory.mktemp("whole-release")
    build_fixture(whole, resolver=True)
    built = tmp_path_factory.mktemp("built-release")
    build_licence_release(tmp_path_factory.mktemp("built-cache") / "cache", built)
    path = tmp_path_factory.mktemp("reader") / "release.duckdb"
    build_reader(check_release(whole), path)
    files = {
        entry["name"]: built / entry["file"]
        for entry in check_release(built).document["tables"]
    }
    with duckdb.connect(str(path)) as connection:
        for name in SERIES_TABLES:
            connection.execute(f'DROP TABLE "{name}"')
            connection.execute(
                f'CREATE TABLE "{name}" AS SELECT * FROM read_parquet(?)',
                [str(files[name])],
            )
    return path


def _planted(reader: Path, folder: Path, *plants: str):
    """Sweep a copy, so that no plant reaches another test."""
    copy = folder / "planted.duckdb"
    shutil.copyfile(reader, copy)
    with duckdb.connect(str(copy)) as connection:
        for plant in plants:
            connection.execute(plant)
        return sweep(connection)


def test_every_stored_query_finds_its_columns_in_a_built_release(reader) -> None:
    assert len(PACKAGED.queries) > 100
    with duckdb.connect(str(reader), read_only=True) as connection:
        absent, faults = sweep(connection)
    assert faults == {}
    assert absent == set()


@pytest.mark.parametrize(
    "plant,query",
    [
        (
            "ALTER TABLE pub_licence_cancelled DROP COLUMN bulk_month",
            "sector_facts_bulk_months",
        ),
        ("DROP TABLE municipality", "market_reads_municipalities"),
    ],
    ids=["column", "unlisted-table"],
)
def test_an_absent_column_or_unlisted_table_is_a_fault(
    reader, tmp_path, plant, query
) -> None:
    absent, faults = _planted(reader, tmp_path, plant)
    assert query in faults
    assert absent == set()


def test_only_a_listed_table_may_be_absent(reader, tmp_path) -> None:
    absent, faults = _planted(
        reader, tmp_path, *(f'DROP TABLE "{name}"' for name in ABSENT_TABLES)
    )
    assert faults == {}
    assert absent == set(ABSENT_TABLES)
