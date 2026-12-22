"""Exact wage storage before query-result normalisation, with no server."""

from decimal import Decimal
from unittest.mock import MagicMock

import duckdb
import pytest
from public_release_fixture import _column_index, _scalars

from eii_core.manifest import ColumnSpec
from eii_product.store import loader
from eii_product.store.registry import PACKAGED
from eii_product.store.release_check import CheckedRelease

TABLE = "pub_wage_table"
SHARE = Decimal("12.34567890123456789")


def wage_columns():
    query = PACKAGED.get("sector_facts_wages")
    table = next(item for item in query.tables if item.name == TABLE)
    return tuple(ColumnSpec(c.name, c.type_name, c.nullable) for c in table.columns)


def test_wage_value_matches_release_contract():
    released = next(c for c in _column_index()[TABLE] if c.name == "value")
    stored = next(c for c in wage_columns() if c.name == "value")
    assert stored == released
    assert stored.logical_type == "decimal(33,17)"


@pytest.fixture
def wage_release(tmp_path):
    columns = wage_columns()
    entry = dict(
        name=TABLE,
        file="wages.parquet",
        row_count=1,
        provenance_class="public",
        schema_sha256="ab" * 32,
        sha256="cd" * 32,
    )
    document = dict(_scalars(), release_id="ef" * 32, tables=[entry])
    row = (
        "wage_bands_priv",
        "2026",
        "wage_group=INVENTED",
        "share_of_occupations",
        SHARE,
        "percent",
        "INVENTED-source",
    )
    target = loader._sql_literal(tmp_path / entry["file"])
    with duckdb.connect() as writer:
        writer.execute(loader._create_table("main", TABLE, columns))
        writer.execute(f'INSERT INTO "{TABLE}" VALUES (?, ?, ?, ?, ?, ?, ?)', row)
        writer.execute(f'COPY "{TABLE}" TO {target} (FORMAT PARQUET)')
    return CheckedRelease(tmp_path, document, {TABLE: columns})


def test_duckdb_wage_readback(wage_release):
    path = wage_release.folder / loader.PARTIAL_READER
    stored = loader._stage_embedded(wage_release, path)
    assert stored[TABLE][0]["value"].as_tuple() == SHARE.as_tuple()


def test_postgres_wage_numeric_copy_and_readback(wage_release):
    columns = wage_release.schemas[TABLE]
    ddl = loader._create_table("staging", TABLE, columns)
    assert '"value" numeric(33,17) NOT NULL' in ddl
    connection = MagicMock(stand_in=False)
    cursor = connection.cursor.return_value
    copy = cursor.copy.return_value.__enter__.return_value
    loader._stage_postgres(connection, wage_release, "staging", "gis")
    cursor.execute.assert_any_call(ddl, None)
    bound = copy.write_row.call_args_list[0].args[0]
    assert bound[4].as_tuple() == SHARE.as_tuple()
    cursor.fetchall.side_effect = [[bound], []]
    stored = loader._read_postgres(connection, wage_release, "staging", "gis")
    assert stored[TABLE][0]["value"].as_tuple() == SHARE.as_tuple()
