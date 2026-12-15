"""S3-T12 box 4 fix: the published grid's sex split names its stored source.

The card reads the source through ``chain``. The lineage route reads that
same stored row again. Publisher, title, licence and retrieval date on the
grid source are distinct from each other and from every other source.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from datetime import date
from pathlib import Path

import pytest
from product.tests.public_http_support import Client
from public_release_fixture import build_fixture
from test_live_public_release_load import _RecordingPostgres

from eii_core.calc.facts import SourceChain
from eii_product.api.app import create_app
from eii_product.api.release import MountedRelease
from eii_product.api.startup import developer_policy
from eii_product.ledger.local import LocalLedger
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.loader import _parquet_rows, run_load
from eii_product.store.protocol import Param, QueryResult, StoreHealth
from eii_product.store.registry import PACKAGED
from eii_product.store.release_check import check_release, manifest_rows
from eii_product.tools.public_context_tools import chain, read

GRID_TABLE = "pub_pop_agesex_grid"
GRID_SOURCE_ID = "worldpop_qat_agesex"
GRID_PUBLISHER = "SYN-grid-publisher"
GRID_TITLE = "SYN-grid-title"
GRID_LICENCE = "SYN-grid-licence"
GRID_RETRIEVED = date(2024, 7, 19)
_COVERING_RING = (
    [0.5, 0.5],
    [2.5, 0.5],
    [2.5, 2.5],
    [0.5, 2.5],
    [0.5, 0.5],
)
_SEX = frozenset({"female", "male"})


class DistinctGridStore:
    """Embedded release whose grid source columns cannot be swapped."""

    def __init__(self, inner: EmbeddedStore) -> None:
        self._inner = inner
        self.engine = inner.engine
        self.release_id = inner.release_id

    def fetch(self, query: object, params: Mapping[str, Param]) -> QueryResult:
        """Return store rows, with the grid source fields made distinct."""
        result = self._inner.fetch(query, params)
        names = result.columns
        if "source_id" not in names or "publisher" not in names:
            return result
        source_at = names.index("source_id")
        rows: list[tuple[object, ...]] = []
        for row in result.rows:
            if row[source_at] != GRID_SOURCE_ID:
                rows.append(row)
                continue
            values = dict(zip(names, row, strict=True))
            values["publisher"] = GRID_PUBLISHER
            values["title"] = GRID_TITLE
            values["licence"] = GRID_LICENCE
            values["retrieved_on"] = GRID_RETRIEVED
            rows.append(tuple(values[name] for name in names))
        return QueryResult(names, tuple(rows))

    def ping(self, timeout_s: float) -> StoreHealth:
        """Answer through the embedded store."""
        return self._inner.ping(timeout_s)

    def close(self) -> None:
        """Close the embedded file."""
        self._inner.close()


def _align_mounted_source(mount: MountedRelease) -> None:
    """Keep the mounted registry copy equal to the distinct grid source."""
    matched = [
        row
        for row in mount.rows["source_registry"]
        if row.get("source_id") == GRID_SOURCE_ID
    ]
    if len(matched) != 1:
        raise AssertionError("grid source row missing")
    matched[0]["publisher"] = GRID_PUBLISHER
    matched[0]["title"] = GRID_TITLE
    matched[0]["licence"] = GRID_LICENCE
    matched[0]["retrieved_on"] = GRID_RETRIEVED


def _retrieval_text(stored: object) -> str:
    if type(stored) is not date:
        raise AssertionError("stored retrieval is not a date")
    return stored.isoformat()


def _stored_grid_source(store: DistinctGridStore) -> dict[str, object]:
    """Read the grid table's source row from the store."""
    lines = read(store, "public_lineage_for_table", table_name=GRID_TABLE)
    line = next(item for item in lines if item["table_name"] == GRID_TABLE)
    sources = read(store, "sector_facts_sources", sources=[str(line["source_id"])])
    return next(item for item in sources if item["source_id"] == line["source_id"])


def _assert_stored_fields(
    *,
    publisher: str,
    title: str,
    licence: str,
    retrieved: str,
    stored: Mapping[str, object],
) -> None:
    """Compare one chain to the stored source columns, field by field."""
    assert publisher == stored["publisher"]
    assert title == stored["title"]
    assert licence == stored["licence"]
    assert retrieved == _retrieval_text(stored["retrieved_on"])


def _area_id(client: Client) -> str:
    shape = client.post(
        "/api/areas/shapes",
        json={"geometry": {"type": "Polygon", "coordinates": [_COVERING_RING]}},
    ).json()["shape_id"]
    made = client.post("/api/tools/make_area", json={"shape_id": shape})
    assert made.status_code == 200
    return str(made.json()["payload"]["area_id"])


@pytest.fixture
def grid_service(tmp_path: Path) -> Iterator[tuple[Client, DistinctGridStore]]:
    """Mounted invented release with a distinct stored grid source."""
    folder = tmp_path / "release"
    identity = build_fixture(folder, cards=True)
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
    store = DistinctGridStore(
        EmbeddedStore(folder / "release.duckdb", identity, PACKAGED)
    )
    ledger = LocalLedger(tmp_path / "ledger.sqlite")
    app = create_app(
        Path("product/tests/fixtures/tiles"),
        store=store,
        ledger=ledger,
        fc_setting_reader=lambda: None,
        release_dir=folder,
        startup_policy=developer_policy(folder),
    )
    mount = app.state.release_mount
    if not isinstance(mount, MountedRelease):
        raise AssertionError("grid card has no mounted release")
    _align_mounted_source(mount)
    try:
        yield Client(app), store
    finally:
        ledger.close()
        store.close()


def test_grid_sex_source_chain_is_the_stored_row(
    grid_service: tuple[Client, DistinctGridStore],
) -> None:
    """Sex-split grid facts are Public and name the stored source row."""
    client, store = grid_service
    area = _area_id(client)
    response = client.post(
        "/api/tools/population_age_sex",
        json={"area_id": area, "split": "sex"},
    )
    assert response.status_code == 200
    built, _lines, _sources = chain(store, GRID_TABLE)
    stored = _stored_grid_source(store)
    _assert_chain(built, stored)
    body = response.json()
    assert body["status"] == "OK"
    sex_entries = [
        entry
        for entry in body["payload"]["entries"]
        if entry.get("sex") in _SEX and entry.get("fact_id")
    ]
    facts = {fact["fact_id"]: fact for fact in body["facts"]}
    assert sex_entries
    assert set(facts) == {entry["fact_id"] for entry in sex_entries}
    for entry in sex_entries:
        fact = facts[entry["fact_id"]]
        assert fact["provenance"] == "public"
        lineage = client.get("/api/facts/" + fact["fact_id"] + "/lineage")
        assert lineage.status_code == 200
        projected = lineage.json()
        assert projected["binding"]["metricKey"] == "population_grid_people"
        assert projected["binding"]["qualifiers"]["sex"] == entry["sex"]
        matched = [
            source
            for source in projected["sources"]
            if source["sourceId"] == stored["source_id"]
        ]
        assert len(matched) == 1
        source = matched[0]
        _assert_stored_fields(
            publisher=source["publisher"],
            title=source["datasetOrPage"],
            licence=source["licenceOrTerms"],
            retrieved=source["retrievalDate"],
            stored=stored,
        )


def _assert_chain(built: SourceChain, stored: Mapping[str, object]) -> None:
    _assert_stored_fields(
        publisher=built.publisher,
        title=built.dataset,
        licence=built.licence,
        retrieved=built.retrieved,
        stored=stored,
    )
