"""Invented stores and rows for the public-transport card. Every figure is invented."""

from __future__ import annotations

from typing import Any

from product.tests.market_reads_support import (
    InventedStore,
    base_tables,
    lineage_row,
    source_row,
)

from eii_product.store.protocol import QueryResult
from eii_product.store.registry import PACKAGED, require_query

TABLE = "pub_transit_monthly"
QUERY = "transit_reads_months"
# The name that the release gives the one publication of this table. Its
# publisher, title, address, hash and every figure here are invented.
SOURCE = "transit_monthly"
MODES = ("bus", "metro", "tram")
# Twenty-six months: January 2024 to February 2026.
MONTHS = tuple(f"{2024 + index // 12}-{index % 12 + 1:02d}" for index in range(26))
FIRST, LAST, EARLIER = MONTHS[0], MONTHS[25], MONTHS[13]
# Month by month from January 2024: a bus count of 1000 and ten more each month,
# a metro count of 5000 and a hundred more, a tram count of 200 and one more.
START = {"bus": 1000, "metro": 5000, "tram": 200}
STEP = {"bus": 10, "metro": 100, "tram": 1}
# Four counts leave that rule, so that the change of the last month is exactly
# minus 12.5 percent for the bus and plus 12.5 percent for the tram.
SET = {
    (EARLIER, "bus"): 1000,
    (LAST, "bus"): 875,
    (EARLIER, "tram"): 200,
    (LAST, "tram"): 225,
}
Counts = dict[tuple[str, str], int]


def t1_counts() -> Counts:
    """The users of each mode and month of the hand-worked table."""
    return {
        (month, mode): SET.get((month, mode), START[mode] + STEP[mode] * index)
        for index, month in enumerate(MONTHS)
        for mode in MODES
    }


def transit_rows(
    counts: Counts,
    *,
    flagged: frozenset[tuple[str, str]] = frozenset(),
    source: str = SOURCE,
) -> list[dict[str, Any]]:
    """One stored row for each count; `flagged` names the rows the build marked."""
    return [
        {
            "period": month,
            "mode": mode,
            "riders": riders,
            "anomaly_flag": (month, mode) in flagged,
            "source_id": source,
        }
        for (month, mode), riders in counts.items()
    ]


def transit_tables(
    rows: list[dict[str, Any]] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    tables = base_tables()
    tables[TABLE] = transit_rows(t1_counts()) if rows is None else rows
    tables["fact_lineage"].append(lineage_row(TABLE, SOURCE))
    tables["source_registry"].append(source_row(SOURCE, "bb" * 32))
    manifest = dict(tables["release_manifest"][0])
    manifest.update(table_name=TABLE, file=TABLE + ".parquet")
    tables["release_manifest"].append(manifest)
    return tables


class TransitStore(InventedStore):
    """The invented store with the packaged query of the card."""

    def __init__(
        self,
        tables: dict[str, list[dict[str, Any]]] | None = None,
        engine: str = "embedded",
    ) -> None:
        super().__init__(transit_tables() if tables is None else tables, engine)
        self.asked: list[tuple[str, dict[str, Any]]] = []

    def fetch(self, query: object, params: dict[str, Any]) -> QueryResult:
        spec = require_query(PACKAGED, query)
        self.asked.append((spec.name, dict(params)))
        if spec.name != QUERY:
            return super().fetch(query, params)
        # The stored query hands the mark over as a word, as both engines do.
        words = {True: "true", False: "false"}
        rows = [
            {**row, "anomaly_flag": words.get(row["anomaly_flag"], row["anomaly_flag"])}
            for row in self.tables.get(TABLE, [])
        ]
        rows.sort(key=lambda row: (str(row["period"]), str(row["mode"])))
        names = tuple(column.name for column in spec.returns)
        return QueryResult(
            names, tuple(tuple(row[column] for column in names) for row in rows)
        )


def store_with(rows: list[dict[str, Any]], engine: str = "embedded") -> TransitStore:
    return TransitStore(transit_tables(rows), engine)
