"""Lead-only live parity for stored structured-address search; no live offline IO.

Invented controls only. The app schema must be absent; transactional DDL is
rolled back, then absence is checked in a separate short connection. No service
is started, and no engine failure can skip a case or select a fallback.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eii_product.api.address_search import (
    INDEX_DDL,
    AddressIndex,
    AddressQuery,
    AddressResult,
    AddressRow,
    Reader,
    StoredAddressSearch,
    prepare_read,
)
from preflight_database import DbTarget
from store_spike_fixture import database_target
from store_spike_normalise import SpikeRefusal

if TYPE_CHECKING:
    import duckdb
    import psycopg

LINEAGE = {
    "source_id": "gis_address",
    "source_sha256": "a" * 64,
    "retrieved_on": "2000-01-01",
    "terms_read_on": "1999-12-31",
    "licence_basis": "owner_decision",
    "decision_record": "0026",
    "publisher": "SYN-invented-fixture-publisher",
    "terms_words": "SYN-invented-offline-control; no public acquisition",
}
# These triples are invented test controls, never acquired from a public file.
CASES = (
    ("exact-match", AddressQuery("900001", "900002", "900003")),
    ("no-match", AddressQuery("900001", "900002", "900004")),
    ("subtypes", AddressQuery("900001", "900002", "900005")),
    ("candidate-cap", AddressQuery("900001", "900002", "900006")),
    ("decimal-exact", AddressQuery("900001", "900002", "900007")),
)
ROWS = tuple(
    AddressRow(
        key,
        "900001",
        "900002",
        building,
        subtype,
        Decimal("1.123456"),
        Decimal("2.654321"),
        **LINEAGE,
    )
    for key, building, subtype in (
        ("fea-SYN-exact", "900003", None),
        ("fea-SYN-subtype-a", "900005", None),
        ("fea-SYN-subtype-b", "900005", "2"),
        *((f"fea-SYN-cap-{letter}", "900006", None) for letter in "fedcba"),
        ("fea-SYN-decimal", "900007", None),
    )
)
FIXTURE_BYTES = json.dumps(
    [asdict(row) for row in ROWS],
    default=str,
    ensure_ascii=False,
    sort_keys=True,
    separators=(",", ":"),
).encode("utf-8")
CREATE_TABLE = (
    "CREATE TABLE app.pub_address_point (feature_key VARCHAR,zone_number VARCHAR,"
    "street_number VARCHAR,building_number VARCHAR,building_subtype VARCHAR,"
    "lon DECIMAL(9,6),lat DECIMAL(9,6))"
)
SCHEMA_PRESENT = "SELECT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'app')"


class ParityRefusal(ValueError):
    """Application-owned fixed refusal, never a driver diagnostic."""


class ParityMismatch(ValueError):
    """Only closed case names may enter this diagnostic."""


def row_values(row: AddressRow) -> tuple[object, ...]:
    return (
        row.feature_key,
        row.zone_number,
        row.street_number,
        row.building_number,
        row.building_subtype,
        row.lon,
        row.lat,
    )


VALUES = tuple(row_values(row) for row in ROWS)


@contextmanager
def duck_fixture(*, diverge: bool = False) -> Iterator[duckdb.DuckDBPyConnection]:
    """Isolated file; close the writer before the locked read-only reader."""
    import duckdb

    with tempfile.TemporaryDirectory(prefix="address-parity-") as scratch:
        path = Path(scratch) / "control.duckdb"
        writer = duckdb.connect(str(path))
        try:
            writer.execute("CREATE SCHEMA app")
            writer.execute(CREATE_TABLE)
            writer.execute(INDEX_DDL)
            writer.executemany(
                "INSERT INTO app.pub_address_point VALUES (?,?,?,?,?,?,?)", VALUES
            )
            if diverge:
                writer.execute(
                    "UPDATE app.pub_address_point SET lon = ? WHERE feature_key = ?",
                    (Decimal("1.123457"), ROWS[0].feature_key),
                )
        finally:
            writer.close()
        reader = duckdb.connect(str(path), read_only=True)
        try:
            reader.execute("SET enable_external_access = false")
            reader.execute("SET lock_configuration = true")
            yield reader
        finally:
            reader.close()


def connect_postgres(target: DbTarget) -> psycopg.Connection[tuple[object, ...]]:
    import psycopg

    return psycopg.connect(
        host=target.host,
        port=target.port,
        dbname=target.database,
        user=target.user,
        password=target.password,
        connect_timeout=5,
    )


def prove_cleanup(target: DbTarget) -> None:
    connection = connect_postgres(target)
    try:
        connection.execute("SET LOCAL statement_timeout = '5s'")
        if connection.execute(SCHEMA_PRESENT).fetchall() != [(False,)]:
            raise ParityRefusal("cleanup not proved")
    finally:
        try:
            connection.rollback()
        finally:
            connection.close()


@contextmanager
def postgres_fixture(
    target: DbTarget,
) -> Iterator[psycopg.Connection[tuple[object, ...]]]:
    """One fixture transaction, always rolled back, never touch an existing app."""
    connection = connect_postgres(target)
    cleanup_needed = True
    try:
        connection.execute("SET LOCAL statement_timeout = '5s'")
        if connection.execute(SCHEMA_PRESENT).fetchall() != [(False,)]:
            cleanup_needed = False
            raise ParityRefusal("target schema present")
        connection.execute("CREATE SCHEMA app")
        connection.execute(CREATE_TABLE)
        connection.execute(INDEX_DDL)
        with connection.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO app.pub_address_point VALUES (%s,%s,%s,%s,%s,%s,%s)",
                VALUES,
            )
        yield connection
    finally:
        try:
            try:
                connection.rollback()
            finally:
                connection.close()
        finally:
            if cleanup_needed:
                prove_cleanup(target)


def reader(
    connection: duckdb.DuckDBPyConnection | psycopg.Connection[tuple[object, ...]],
) -> Reader:
    def read(sql: str, values: tuple[str, str, str]) -> Sequence[Sequence[object]]:
        return connection.execute(sql, values).fetchall()

    return read


def compare_case(name: str, *results: AddressResult) -> None:
    if any(result != results[0] for result in results[1:]):
        raise ParityMismatch(f"{name} differs")


def run_live(target: DbTarget, *, diverge: bool) -> dict[str, object]:
    import duckdb
    import psycopg

    with postgres_fixture(target) as pg, duck_fixture() as duck:
        postgres = StoredAddressSearch("postgres", reader(pg), LINEAGE)
        embedded = StoredAddressSearch("embedded", reader(duck), LINEAGE)
        index = AddressIndex(ROWS)
        baseline = index.search(CASES[0][1])
        for name, query in CASES:
            left = postgres.search(query)
            compare_case(name, left, embedded.search(query), index.search(query))
            if name == "exact-match":
                baseline = left
        evidence = {
            "fixture_sha256": hashlib.sha256(FIXTURE_BYTES).hexdigest(),
            "case_count": len(CASES),
            "duckdb": duckdb.__version__,
            "psycopg": psycopg.__version__,
            "postgresql_server_version": pg.info.server_version,
            **{
                f"{engine}_read_sha256": hashlib.sha256(
                    prepare_read(engine, CASES[0][1])[0].encode("utf-8")
                ).hexdigest()
                for engine in ("postgres", "embedded")
            },
        }
        if diverge:
            with duck_fixture(diverge=True) as changed:
                compare_case(
                    CASES[0][0],
                    baseline,
                    StoredAddressSearch("embedded", reader(changed), LINEAGE).search(
                        CASES[0][1]
                    ),
                )
            raise ParityRefusal("divergence was not detected")
    return evidence


def main(args: Sequence[str], environ: Mapping[str, str]) -> int:
    if list(args) not in ([], ["--diverge"]):
        print("FAIL address-parity: usage: live_address_parity.py [--diverge]")
        return 2
    try:
        target = database_target(environ)
    except SpikeRefusal as error:
        print(f"FAIL address-parity: {error}")
        return 1
    except Exception:
        print("FAIL address-parity: engine operation failed")
        return 1
    try:
        evidence = run_live(target, diverge=bool(args))
    except ParityMismatch as error:
        print(f"FAIL address-parity: {error}")
        return 3
    except ParityRefusal as error:
        print(f"FAIL address-parity: {error}")
        return 1
    except ImportError:
        print("FAIL address-parity: driver missing; install the engine group")
        return 1
    except Exception:
        print("FAIL address-parity: engine operation failed")
        return 1
    print("PASS address-parity: both engines match")
    print(json.dumps(evidence, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:], os.environ))
