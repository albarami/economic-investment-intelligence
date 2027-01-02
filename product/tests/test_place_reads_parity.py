"""Real embedded execution and PostgreSQL adapter with an independent recording driver.

No PostgreSQL service is started. This proves offline adapter/envelope parity,
not execution by a live PostgreSQL engine.
"""

import json
from contextlib import closing
from dataclasses import replace

import pytest
from product.tests.point_here_http_support import fsq_building as fsq_building
from product.tests.test_mounted_release_http import load_cards
from product.tests.test_place_reads import (
    CAFE,
    COFFEE,
    FOOD,
    cafe,
    district_tables,
    listed,
)
from product.tests.test_tools_http import CardStore
from product.tests.test_tools_http import service as service
from public_release_fixture import (
    _cards_sources,
    _cards_tables,
    _scalars,
    write_public_only,
)

from eii_product.api.area_context import AreaContextFactory
from eii_product.api.results import wire_fact
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.postgres import PostgresStore
from eii_product.store.registry import PACKAGED, bind
from eii_product.tools.make_area import make_area
from eii_product.tools.public_context_tools import run_card
from eii_product.tools.registry import public_card_descriptors, tool_keys


class RecordingDriver:
    """Project invented rows independently; accept only registered PostgreSQL SQL."""

    autocommit = True

    def __init__(self, store, queries):
        from eii_product.store.parity import sample_params

        self.store = store
        self.named_sql = {
            bind(spec, sample_params(spec), "postgres", postgis_schema='"public"')[
                0
            ].strip(): spec
            for spec in PACKAGED.queries
            if spec.name in queries
        }
        self.calls = []

    def cursor(self):
        return RecordingCursor(self)

    def close(self):
        pass


class RecordingCursor:
    def __init__(self, driver):
        self.driver = driver
        self.rows = []
        self.description = None

    def execute(self, sql, params=None):
        if "pg_catalog.pg_extension" in sql:
            self.rows = [("public",)]
        elif "set_config" in sql:
            self.rows = [(params[0],)]
        elif sql in {"BEGIN READ ONLY", "COMMIT", "ROLLBACK"}:
            self.rows = []
        else:
            spec = self.driver.named_sql[sql.strip()]
            self.driver.calls.append(spec.name)
            result = self.driver.store.fetch(PACKAGED.lookup(spec.name), params)
            self.rows = list(result.rows)
            self.description = tuple((name,) for name in result.columns)

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def close(self):
        pass


def envelope(result):
    return json.dumps(
        {
            "tool": result.tool,
            "status": result.status,
            "release_id": result.release_id,
            "payload": result.payload,
            "facts": [wire_fact(fact) for fact in result.facts],
            "caveat_keys": result.caveat_keys,
            "reason": result.reason,
        },
        sort_keys=True,
        ensure_ascii=False,
    )


@pytest.mark.parametrize(
    "name, params",
    [
        ("layer_public_places_fsq", {}),
        (
            "point_here_places_fsq",
            {"fsq_place_id": ["INVENTED-open", "INVENTED-closed"]},
        ),
        ("scan_places_fsq", {}),
        ("place_reads_places", {"category_ids": [CAFE]}),
    ],
)
def test_fsq_open_rows_match_on_both_adapters(fsq_building, name, params):
    _, embedded, _, rows = fsq_building
    # The recording driver projects the expected rows independently of the SQL.
    held = rows["pub_place_fsq"]
    assert len(held) == 3
    recorded = CardStore()
    recorded.tables["pub_place_fsq"] = [r for r in held if r["date_closed"] is None]
    driver = RecordingDriver(recorded, {name})
    query = PACKAGED.lookup(name)
    actual = embedded.fetch(query, params)
    with closing(PostgresStore(driver, embedded.release_id, PACKAGED)) as postgres:
        expected = postgres.fetch(query, params)
    assert driver.calls == [name]
    assert [row[0] for row in actual.rows] == ["INVENTED-open"]
    assert actual == expected
    assert "p.date_closed IS NULL" in next(iter(driver.named_sql))


@pytest.mark.parametrize("tool", ["listed_near", "district_compare"])
def test_t10_adapter_parity_compares_the_whole_answer(service, tmp_path, tool):
    assert tool in tool_keys()
    _client, _ledger, memory, _calls = service
    keys = district_tables(memory)
    memory.tables["pub_place"] = [cafe(memory)]
    memory.tables["pub_place_fsq"] = [
        listed(memory, "INVENTED-pair", category_ids=FOOD + ";" + COFFEE),
        listed(memory, "INVENTED-single"),
        listed(memory, "INVENTED-other", category_ids=FOOD),
    ]
    tables = tuple(
        replace(table, rows=tuple(memory.tables[table.name]))
        for table in _cards_tables()
    )
    sources = list(_cards_sources())
    sample = sources[0]
    extra = next(
        row
        for row in memory.tables["source_registry"]
        if row["source_id"] == "INVENTED-border-source"
    )
    sources.append({key: str(extra[key]) for key in sample})
    folder = tmp_path / "invented-release"
    identity = write_public_only(folder, _scalars(), tuple(sources), tables)
    _folder, _identity, rows = load_cards(folder, identity)
    recorded = CardStore()
    recorded.release_id = identity
    recorded.tables = rows
    descriptors = {
        descriptor.key: descriptor for descriptor in public_card_descriptors(None)
    }
    queries = set(descriptors[tool].queries)
    # make_area is setup, not an unowned read made by district_compare.
    queries.update({"make_area_grid_cells", "make_area_municipalities"})
    driver = RecordingDriver(recorded, queries)
    postgres = PostgresStore(driver, identity, PACKAGED)
    embedded = EmbeddedStore(folder / "release.duckdb", identity, PACKAGED)
    try:
        results = []
        for store in (embedded, postgres):
            context = AreaContextFactory(identity, None).for_session(None)
            made = make_area(
                store,
                {"latitude": 1, "longitude": 1, "mode": "distance", "cutoff": 500},
                context,
            )
            assert made.status == "OK"
            args = (
                {"area_id": made.payload["area_id"], "kind": "cafes"}
                if tool == "listed_near"
                else {"districts": keys, "kind": "cafes"}
            )
            result = run_card(store, tool, args, context)
            assert result.status == "OK" and result.facts
            assert {
                fact.geography["public_code"]
                for fact in result.facts
                if fact.unit == "calendar_date"
            } == {"place:INVENTED-pair", "place:INVENTED-single"}
            results.append(result)
        from eii_product.tools.public_context_tools import read

        for wanted, expected in (
            ([], []),
            ([CAFE], ["INVENTED-single"]),
            ([CAFE, FOOD + ";" + COFFEE], ["INVENTED-pair", "INVENTED-single"]),
        ):
            found = [
                read(store, "place_reads_places", category_ids=wanted)
                for store in (embedded, postgres)
            ]
            assert found[0] == found[1]
            assert [r["fsq_place_id"] for r in found[0]] == expected
        assert envelope(results[0]) == envelope(results[1])
        assert {"place_reads_places", "place_reads_editions"} <= set(driver.calls)
        if tool == "district_compare":
            assert "place_reads_census" in driver.calls
    finally:
        embedded.close()
        postgres.close()
