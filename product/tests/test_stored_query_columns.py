"""Every stored query is planned against a release that the builder wrote.

A hand-made table can hold a column that the builder never writes. Here the
licence tables come from the series stage, the producer and the release build;
the release writer writes every other table with the columns of document 03.
"""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

import duckdb
import pytest
import sqlglot
from licence_release_fixture import SERIES_TABLES, build_licence_release
from public_release_fixture import build_fixture
from sqlglot.optimizer.scope import Scope, traverse_scope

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


def undeclared(queries) -> dict[str, list[tuple[str, str]]]:
    """Columns a query reads that its own contract does not name (document 08).

    A column written without its table is named with an empty table, also when a
    contract holds its name: with two tables nobody can tell here whose it is.
    """
    found: dict[str, list[tuple[str, str]]] = {}
    for spec in queries:
        tree = sqlglot.parse_one(spec.text, read="postgres")
        named = {
            (table.name, column.name)
            for table in spec.tables
            for column in table.columns
        }
        used = set()
        for scope in traverse_scope(tree):
            for column in scope.expression.find_all(sqlglot.exp.Column):
                if column.find_ancestor(sqlglot.exp.Select) is not scope.expression:
                    continue
                table = referenced_table(scope, column)
                if table is not None:
                    used.add((table, column.name))
        if used - named:
            found[spec.name] = sorted(used - named)
    return found


def referenced_table(scope: Scope, column: sqlglot.exp.Column) -> str | None:
    """Resolve locally, then in enclosing scopes of a correlated subquery.

    Step and derived-table outputs have no direct contract column; their own
    SELECTs are checked separately. An unqualified or unresolved name stays bare.
    """
    if not column.table:
        return ""
    current: Scope | None = scope
    while current is not None:
        selected = current.selected_sources.get(column.table)
        if selected is not None:
            source = selected[1]
            return source.name if isinstance(source, sqlglot.exp.Table) else None
        current = current.parent if current.can_be_correlated else None
    return ""


def unused_tables(queries) -> dict[str, list[str]]:
    """Contract tables not read as physical sources in their own query."""
    found: dict[str, list[str]] = {}
    for spec in queries:
        tree = sqlglot.parse_one(spec.text, read="postgres")
        read = {
            source.name
            for scope in traverse_scope(tree)
            for _, source in scope.selected_sources.values()
            if isinstance(source, sqlglot.exp.Table)
        }
        unused = {table.name for table in spec.tables} - read
        if unused:
            found[spec.name] = sorted(unused)
    return found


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


def test_every_contract_names_the_columns_its_query_reads() -> None:
    assert undeclared(PACKAGED.queries) == {}


@pytest.mark.parametrize("name", ["residents_reads_age", "residents_reads_age_sex"])
def test_a_column_left_out_of_a_contract_is_found(name) -> None:
    spec = next(query for query in PACKAGED.queries if query.name == name)
    table = spec.tables[0]
    assert "source_id" in {column.name for column in table.columns}
    short = replace(
        table, columns=tuple(c for c in table.columns if c.name != "source_id")
    )
    planted = replace(spec, tables=(short, *spec.tables[1:]))
    assert undeclared([planted]) == {name: [(table.name, "source_id")]}


@pytest.mark.parametrize(
    "sql,bare",
    [
        ("SELECT not_declared FROM pub_population_age", ["not_declared"]),
        ("SELECT source_id FROM pub_population_age", ["source_id"]),
        (
            "SELECT a.source_id, not_declared FROM pub_population_age AS a "
            "JOIN pub_population_age_sex AS b ON b.source_id = a.source_id",
            ["not_declared"],
        ),
        (
            "WITH step AS (SELECT not_declared AS source_id FROM pub_population_age) "
            "SELECT step.source_id FROM step",
            ["not_declared"],
        ),
        (
            "SELECT a.source_id AS shown FROM pub_population_age AS a ORDER BY shown",
            ["shown"],
        ),
        ("SELECT a.source_id AS shown FROM pub_population_age AS a", []),
    ],
    ids=["undeclared", "declared", "two-tables", "step", "output-name", "control"],
)
def test_a_column_without_its_table_is_named(sql, bare) -> None:
    specs = {query.name: query for query in PACKAGED.queries}
    age, both = specs["residents_reads_age"], specs["residents_reads_age_sex"]
    planted = replace(age, text=sql, tables=(age.tables[0], both.tables[0]))
    found = undeclared([planted])
    assert found == ({age.name: [("", name) for name in bare]} if bare else {})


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


@pytest.mark.parametrize(
    "sql,expected",
    [
        (
            "SELECT a.missing FROM pub_population_age a UNION ALL "
            "SELECT a.source_id FROM pub_population_age_sex a",
            [("pub_population_age", "missing")],
        ),
        (
            "SELECT a.source_id FROM pub_population_age a UNION ALL "
            "SELECT a.missing FROM pub_population_age_sex a",
            [("pub_population_age_sex", "missing")],
        ),
        (
            "SELECT a.source_id FROM pub_population_age a UNION ALL "
            "SELECT a.source_id FROM pub_population_age_sex a",
            [],
        ),
        (
            "WITH step AS (SELECT a.source_id FROM pub_population_age a) "
            "SELECT step.missing FROM pub_population_age_sex step",
            [("pub_population_age_sex", "missing")],
        ),
        (
            "WITH step AS (SELECT a.source_id FROM pub_population_age a) "
            "SELECT step.source_id FROM pub_population_age_sex step",
            [],
        ),
        (
            "SELECT a.missing FROM pub_population_age a WHERE EXISTS ("
            "WITH pub_population_age AS ("
            "SELECT b.source_id FROM pub_population_age_sex b) "
            "SELECT c.source_id FROM pub_population_age c)",
            [("pub_population_age", "missing")],
        ),
        (
            "SELECT a.source_id FROM pub_population_age a WHERE EXISTS ("
            "WITH pub_population_age AS ("
            "SELECT b.source_id FROM pub_population_age_sex b) "
            "SELECT c.source_id FROM pub_population_age c)",
            [],
        ),
        (
            "SELECT a.source_id FROM pub_population_age a WHERE EXISTS ("
            "SELECT b.source_id FROM pub_population_age_sex b "
            "WHERE b.source_id = a.missing)",
            [("pub_population_age", "missing")],
        ),
        (
            "SELECT a.source_id FROM pub_population_age a WHERE EXISTS ("
            "SELECT b.source_id FROM pub_population_age_sex b "
            "WHERE b.source_id = a.source_id)",
            [],
        ),
        (
            "WITH step AS (SELECT a.source_id FROM pub_population_age a) "
            "SELECT a.source_id FROM pub_population_age_sex a JOIN step "
            "ON step.source_id = a.source_id",
            [],
        ),
    ],
    ids=[
        "alias-first",
        "alias-second",
        "alias-control",
        "step-alias",
        "step-alias-control",
        "step-table",
        "step-table-control",
        "correlated",
        "correlated-control",
        "step-reference-control",
    ],
)
def test_column_names_resolve_in_their_select(sql, expected) -> None:
    specs = {query.name: query for query in PACKAGED.queries}
    age, both = specs["residents_reads_age"], specs["residents_reads_age_sex"]
    planted = replace(age, text=sql, tables=(age.tables[0], both.tables[0]))
    assert undeclared([planted]) == ({age.name: expected} if expected else {})


def test_every_contract_table_is_read_by_its_query() -> None:
    assert unused_tables(PACKAGED.queries) == {}


@pytest.mark.parametrize(
    "sql,expected",
    [
        (
            "SELECT a.source_id FROM pub_population_age a",
            ["pub_population_age_sex"],
        ),
        (
            "SELECT a.source_id AS pub_population_age_sex FROM pub_population_age a "
            "-- pub_population_age_sex",
            ["pub_population_age_sex"],
        ),
        (
            "SELECT 'pub_population_age_sex' FROM pub_population_age",
            ["pub_population_age_sex"],
        ),
        (
            "WITH pub_population_age_sex AS ("
            "SELECT a.source_id FROM pub_population_age a) "
            "SELECT step.source_id FROM pub_population_age_sex step",
            ["pub_population_age_sex"],
        ),
        (
            "SELECT pub_population_age_sex.source_id "
            "FROM pub_population_age pub_population_age_sex",
            ["pub_population_age_sex"],
        ),
        (
            "WITH step AS (SELECT a.source_id FROM pub_population_age a) "
            "SELECT b.source_id FROM pub_population_age_sex b JOIN step "
            "ON b.source_id = step.source_id",
            [],
        ),
        (
            "SELECT a.source_id FROM pub_population_age a WHERE EXISTS ("
            "SELECT b.source_id FROM pub_population_age_sex b)",
            [],
        ),
    ],
    ids=[
        "unused",
        "comment-output",
        "string",
        "step",
        "alias",
        "step-control",
        "subquery-control",
    ],
)
def test_an_unused_contract_table_is_found(sql, expected) -> None:
    specs = {query.name: query for query in PACKAGED.queries}
    age, both = specs["residents_reads_age"], specs["residents_reads_age_sex"]
    planted = replace(age, text=sql, tables=(age.tables[0], both.tables[0]))
    assert unused_tables([planted]) == ({age.name: expected} if expected else {})


@pytest.mark.parametrize(
    "sql,expected",
    [
        (
            "SELECT step.missing FROM pub_population_age step WHERE EXISTS ("
            "WITH step AS (SELECT b.source_id FROM pub_population_age_sex b) "
            "SELECT step.source_id FROM step)",
            [("pub_population_age", "missing")],
        ),
        (
            "SELECT step.source_id FROM pub_population_age step WHERE EXISTS ("
            "WITH step AS (SELECT b.source_id FROM pub_population_age_sex b) "
            "SELECT step.source_id FROM step)",
            [],
        ),
        (
            "SELECT a.source_id FROM pub_population_age a WHERE EXISTS ("
            "SELECT a.missing FROM pub_population_age_sex a)",
            [("pub_population_age_sex", "missing")],
        ),
        (
            "SELECT a.source_id FROM pub_population_age a WHERE EXISTS ("
            "SELECT a.source_id FROM pub_population_age_sex a)",
            [],
        ),
    ],
    ids=[
        "nested-step-alias",
        "nested-step-alias-control",
        "shadowed-alias",
        "shadowed-alias-control",
    ],
)
def test_nested_names_resolve_in_their_select(sql, expected) -> None:
    specs = {query.name: query for query in PACKAGED.queries}
    age, both = specs["residents_reads_age"], specs["residents_reads_age_sex"]
    planted = replace(age, text=sql, tables=(age.tables[0], both.tables[0]))
    assert undeclared([planted]) == ({age.name: expected} if expected else {})
