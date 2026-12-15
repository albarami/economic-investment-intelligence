"""S3-T12 box 4: the published grid's sex split names its stored source.

Distinct publisher, title, licence and retrieval date are written into the
grid source row before the release is loaded. After that load, no stored row
is changed. The chain and the lineage route are compared with that row, read
by this test's own select. Each sex-split fact's period and sex are compared
with the stored grid rows for the requested area.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator, Mapping
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from product.tests.public_http_support import Client
from public_release_fixture import build_fixture
from test_live_public_release_load import _RecordingPostgres

from eii_core.calc.facts import SourceChain
from eii_core.manifest import canonical_json, release_hash
from eii_product.api.app import create_app
from eii_product.api.startup import developer_policy
from eii_product.ledger.local import LocalLedger
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.loader import _parquet_rows, run_load
from eii_product.store.registry import PACKAGED
from eii_product.store.release_check import check_release, manifest_rows
from eii_product.tools.area_outline import covers, read_outline
from eii_product.tools.public_context_tools import chain

GRID_TABLE = "pub_pop_agesex_grid"
GRID_SOURCE_ID = "worldpop_qat_agesex"
GRID_PUBLISHER = "SYN-grid-publisher"
GRID_TITLE = "SYN-grid-title"
GRID_LICENCE = "SYN-grid-licence"
GRID_RETRIEVED = date(2024, 7, 19)
_SCHEMA_KEY = "eii_logical_schema"
_SOURCE_FIELDS = ("publisher", "title", "licence", "retrieved_on")
_COVERING_RING = (
    [0.5, 0.5],
    [2.5, 0.5],
    [2.5, 2.5],
    [0.5, 2.5],
    [0.5, 0.5],
)
_SOURCE_SQL = (
    "SELECT source_id, kind, publisher, title, url, licence, "
    "retrieved_on, sha256 FROM source_registry WHERE source_id = ?"
)
_GRID_SQL = "SELECT age_band, sex, period, lat, lon FROM pub_pop_agesex_grid"


def _quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _retrieval_text(stored: object) -> str:
    if type(stored) is not date:
        raise AssertionError("stored retrieval is not a date")
    return stored.isoformat()


def _stored_text(value: object) -> str:
    """Return a stored category unchanged. A non-string is a read fault."""
    if type(value) is not str:
        raise AssertionError("stored category is not text")
    return value


def _coordinate(value: object) -> Decimal | float | int:
    if type(value) in (Decimal, float, int):
        return value
    raise AssertionError("stored coordinate is not a number")


def _assign_grid_source(sources: object) -> None:
    """Put distinct invented citation fields on the grid source only."""
    if type(sources) is not list:
        raise AssertionError("source list missing")
    matched = [
        row
        for row in sources
        if type(row) is dict and row.get("source_id") == GRID_SOURCE_ID
    ]
    if len(matched) != 1:
        raise AssertionError("grid source row missing")
    grid = matched[0]
    grid["publisher"] = GRID_PUBLISHER
    grid["title"] = GRID_TITLE
    grid["licence"] = GRID_LICENCE
    grid["retrieved_on"] = GRID_RETRIEVED.isoformat()
    fields = tuple(grid[name] for name in _SOURCE_FIELDS)
    if len(set(fields)) != len(fields):
        raise AssertionError("grid source fields are not distinct")
    for other in sources:
        if type(other) is not dict or other.get("source_id") == GRID_SOURCE_ID:
            continue
        for name in _SOURCE_FIELDS:
            if grid[name] == other.get(name):
                raise AssertionError("grid source field collides")


def _schema_text(connection: object, path: Path) -> str:
    execute = getattr(connection, "execute", None)
    if execute is None:
        raise AssertionError("parquet reader missing")
    rows = execute(
        "SELECT value FROM parquet_kv_metadata("
        + _quote(str(path))
        + ") WHERE key = "
        + _quote(_SCHEMA_KEY)
    ).fetchall()
    if len(rows) != 1:
        raise AssertionError("source schema missing")
    value = rows[0][0]
    if type(value) is bytes:
        value = value.decode("utf-8")
    if type(value) is not str or not value:
        raise AssertionError("source schema missing")
    return value


def _rewrite_registry(path: Path) -> str:
    """Rewrite the grid source columns in the registry file before load."""
    import duckdb

    staged = path.with_suffix(".parquet.stamp")
    connection = duckdb.connect()
    try:
        schema = _schema_text(connection, path)
        connection.execute(
            "CREATE TABLE stamped AS SELECT * FROM read_parquet("
            + _quote(str(path))
            + ")"
        )
        connection.execute(
            "UPDATE stamped SET publisher = ?, title = ?, licence = ?, "
            "retrieved_on = ? WHERE source_id = ?",
            [GRID_PUBLISHER, GRID_TITLE, GRID_LICENCE, GRID_RETRIEVED, GRID_SOURCE_ID],
        )
        found = connection.execute(
            "SELECT count(*) FROM stamped WHERE source_id = ? AND publisher = ? "
            "AND title = ? AND licence = ? AND retrieved_on = ?",
            [
                GRID_SOURCE_ID,
                GRID_PUBLISHER,
                GRID_TITLE,
                GRID_LICENCE,
                GRID_RETRIEVED,
            ],
        ).fetchone()
        if found != (1,):
            raise AssertionError("grid source row was not stamped")
        connection.execute(
            "COPY stamped TO "
            + _quote(str(staged))
            + " (FORMAT PARQUET, KV_METADATA {"
            + _SCHEMA_KEY
            + ": "
            + _quote(schema)
            + "})"
        )
    finally:
        connection.close()
    staged.replace(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _stamp_grid_source(folder: Path) -> None:
    """Stamp the grid source, then recompute the release hashes before load."""
    manifest_path = folder / "manifest.json"
    document = json.loads(manifest_path.read_text(encoding="utf-8"))
    if type(document) is not dict:
        raise AssertionError("manifest missing")
    _assign_grid_source(document.get("sources"))
    digest = _rewrite_registry(folder / "tables" / "source_registry.parquet")
    tables = document.get("tables")
    if type(tables) is not list:
        raise AssertionError("table list missing")
    matched = [
        entry
        for entry in tables
        if type(entry) is dict and entry.get("name") == "source_registry"
    ]
    if len(matched) != 1:
        raise AssertionError("source registry entry missing")
    matched[0]["sha256"] = digest
    document["release_id"] = release_hash(document)
    manifest_path.write_text(canonical_json(document), encoding="utf-8")


def _stored_rows(
    path: Path, sql: str, params: tuple[object, ...] = ()
) -> list[dict[str, object]]:
    """Read stored rows with this test's select, not a product query."""
    import duckdb

    connection = duckdb.connect(str(path), read_only=True)
    try:
        cursor = connection.execute(sql, list(params))
        description = cursor.description
        if description is None:
            raise AssertionError("stored read has no columns")
        names = tuple(str(column[0]) for column in description)
        return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]
    finally:
        connection.close()


def _stored_source(path: Path) -> dict[str, object]:
    rows = _stored_rows(path, _SOURCE_SQL, (GRID_SOURCE_ID,))
    if len(rows) != 1:
        raise AssertionError("stored grid source missing")
    return rows[0]


def _inside_grid(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    outline = read_outline(
        {
            "type": "Polygon",
            "coordinates": [
                [[Decimal(str(lon)), Decimal(str(lat))] for lon, lat in _COVERING_RING]
            ],
        }
    )
    return [
        row
        for row in rows
        if covers(outline, _coordinate(row["lat"]), _coordinate(row["lon"]))
    ]


def _assert_chain(built: SourceChain, stored: Mapping[str, object]) -> None:
    assert built.publisher == stored["publisher"]
    assert built.dataset == stored["title"]
    assert built.url == stored["url"]
    assert built.licence == stored["licence"]
    assert built.retrieved == _retrieval_text(stored["retrieved_on"])
    assert built.sha256 == stored["sha256"]


def _assert_lineage_source(
    source: Mapping[str, object], stored: Mapping[str, object]
) -> None:
    assert source["sourceId"] == stored["source_id"]
    assert source["kind"] == stored["kind"]
    assert source["publisher"] == stored["publisher"]
    assert source["datasetOrPage"] == stored["title"]
    assert source["licenceOrTerms"] == stored["licence"]
    assert source["retrievalDate"] == _retrieval_text(stored["retrieved_on"])
    assert source["sha256"] == stored["sha256"]


def _area_id(client: Client) -> str:
    shape = client.post(
        "/api/areas/shapes",
        json={"geometry": {"type": "Polygon", "coordinates": [_COVERING_RING]}},
    ).json()["shape_id"]
    made = client.post("/api/tools/make_area", json={"shape_id": shape})
    assert made.status_code == 200
    return str(made.json()["payload"]["area_id"])


@pytest.fixture
def grid_service(tmp_path: Path) -> Iterator[tuple[Client, EmbeddedStore, Path]]:
    """Mounted invented release whose grid source was stamped before load."""
    folder = tmp_path / "release"
    build_fixture(folder, cards=True)
    _stamp_grid_source(folder)
    checked = check_release(folder)
    loaded = {
        entry["name"]: _parquet_rows(
            folder / entry["file"], checked.schemas[entry["name"]]
        )
        for entry in checked.document["tables"]
    }
    loaded["release_manifest"] = manifest_rows(checked.document)
    connection = _RecordingPostgres(
        loaded, names=tuple(loaded), columns=checked.schemas
    )
    assert (
        run_load(
            folder,
            host="invented.invalid",
            port=1,
            database="INVENTED",
            connect=lambda **_kw: connection,
        )
        == 0
    )
    identity = checked.document["release_id"]
    if type(identity) is not str:
        raise AssertionError("release id missing")
    store = EmbeddedStore(folder / "release.duckdb", identity, PACKAGED)
    ledger = LocalLedger(tmp_path / "ledger.sqlite")
    app = create_app(
        Path("product/tests/fixtures/tiles"),
        store=store,
        ledger=ledger,
        fc_setting_reader=lambda: None,
        release_dir=folder,
        startup_policy=developer_policy(folder),
    )
    try:
        yield Client(app), store, folder / "release.duckdb"
    finally:
        ledger.close()
        store.close()


def test_grid_sex_source_chain_is_the_stored_row(
    grid_service: tuple[Client, EmbeddedStore, Path],
) -> None:
    """Sex-split grid facts are Public and name the unaltered stored rows."""
    client, store, database = grid_service
    stored = _stored_source(database)
    built, _lines, _sources = chain(store, GRID_TABLE)
    _assert_chain(built, stored)
    area = _area_id(client)
    response = client.post(
        "/api/tools/population_age_sex",
        json={"area_id": area, "split": "sex"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "OK"
    inside = _inside_grid(_stored_rows(database, _GRID_SQL))
    stored_by_period: dict[str, set[str]] = {}
    for row in inside:
        stored_by_period.setdefault(_stored_text(row["period"]), set()).add(
            _stored_text(row["sex"])
        )
    entries = [entry for entry in body["payload"]["entries"] if entry.get("fact_id")]
    facts = {fact["fact_id"]: fact for fact in body["facts"]}
    assert entries
    assert set(facts) == {entry["fact_id"] for entry in entries}
    returned_by_period: dict[str, set[str]] = {}
    for entry in entries:
        fact = facts[entry["fact_id"]]
        assert fact["provenance"] == "public"
        age_band = entry["age_band"]
        if type(age_band) is not str:
            raise AssertionError("returned age band is not text")
        periods = {
            _stored_text(row["period"])
            for row in inside
            if _stored_text(row["age_band"]) == age_band
        }
        assert len(periods) == 1
        stored_period = next(iter(periods))
        assert fact["period"] == stored_period
        sex = entry["sex"]
        if type(sex) is not str:
            raise AssertionError("returned sex is not text")
        assert sex in stored_by_period[stored_period]
        returned_by_period.setdefault(fact["period"], set()).add(sex)
        lineage = client.get("/api/facts/" + fact["fact_id"] + "/lineage")
        assert lineage.status_code == 200
        projected = lineage.json()
        assert projected["binding"]["metricKey"] == "population_grid_people"
        assert projected["binding"]["qualifiers"]["sex"] == sex
        matched = [
            source
            for source in projected["sources"]
            if source["sourceId"] == stored["source_id"]
        ]
        assert len(matched) == 1
        _assert_lineage_source(matched[0], stored)
    assert returned_by_period == stored_by_period
