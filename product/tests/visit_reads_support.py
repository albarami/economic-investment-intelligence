"""Invented stores and rows for the visits card. Every venue and figure is invented."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from product.tests.market_reads_support import (
    InventedStore,
    base_tables,
    lineage_row,
    source_row,
)

from eii_product.store.protocol import QueryResult
from eii_product.store.registry import PACKAGED, require_query

TABLE = "pub_venue_visits"
QUERY = "visit_reads_venues"
# The names that the registry gives the two publications of this table. Their
# publisher, title, address, hash and every figure here are invented.
SOURCE_HEALTH = "visits_phcc/phcc-patient-visits-by-health-center-and-region"
SOURCE_MUSEUM = "visits_museum/visitors-of-museums-and-exhibition-by-month-and-museum"
YEARS = ("2020", "2021", "2022", "2023", "2024")
AR_CENTRE = "مركز-اختبار"


def centre(number: int) -> str:
    return f"venue:visits_phcc:{number}"


def museum(number: int) -> str:
    return f"venue:visits_museum:{number}"


def centre_row(number: int, year: str, value: int, **changes: Any) -> dict[str, Any]:
    """The one row of a health centre in one year."""
    row = {
        "venue_key": centre(number),
        "venue_kind": "health_centre",
        "name_en": f"SYN-centre-{number}",
        "name_ar": AR_CENTRE,
        "region": "SYN-region",
        "place_id": None,
        "period": year,
        "indicator": "patient_visits",
        "value": value,
        "unit": "visits",
        "source_id": SOURCE_HEALTH,
    }
    return {**row, **changes}


def museum_row(number: int, month: str, value: int, **changes: Any) -> dict[str, Any]:
    """The one row of a museum in one month. The publisher gives no region,
    and this invented one has no Arabic name."""
    row = {
        "venue_key": museum(number),
        "venue_kind": "museum_or_exhibition",
        "name_en": f"SYN-museum-{number}",
        "name_ar": None,
        "region": None,
        "place_id": None,
        "period": month,
        "indicator": "visitors",
        "value": value,
        "unit": "visits",
        "source_id": SOURCE_MUSEUM,
    }
    return {**row, **changes}


def museum_year(
    number: int, year: str, months: int | Sequence[int | None], **changes: Any
) -> list[dict[str, Any]]:
    """The rows of one museum in one year: one figure for every month, or one
    for each month in turn; None leaves that month without a row."""
    values = [months] * 12 if isinstance(months, int) else list(months)
    assert len(values) == 12
    return [
        museum_row(number, f"{year}-{index:02d}", value, **changes)
        for index, value in enumerate(values, start=1)
        if value is not None
    ]


# Four health centres, five years. 2024: 2000 ends the scale; 202 and 201 both
# have the bar 101 (201 / 2000 is 100.5, half up); two centres hold 201.
T1_CENTRES: dict[int, tuple[int, ...]] = {
    1: (1000, 1100, 1200, 1300, 2000),
    2: (4000, 400, 800, 200, 201),
    3: (3000, 3100, 3200, 3300, 202),
    10: (700, 710, 720, 730, 201),
}
# Four museums, five years, one figure a month. 2024: 402 a month is 4824;
# 10, 20, ... 120 is 780; 65 a month is 780 as well; 5 a month is 60.
T1_MUSEUMS: dict[int, dict[str, int | tuple[int, ...]]] = {
    3: {"2020": 200, "2021": 250, "2022": 300, "2023": 400, "2024": 402},
    7: {
        "2020": 100,
        "2021": 110,
        "2022": 120,
        "2023": 130,
        "2024": tuple(range(10, 130, 10)),
    },
    8: {"2020": 50, "2021": 60, "2022": 70, "2023": 80, "2024": 65},
    20: {"2020": 10, "2021": 10, "2022": 10, "2023": 10, "2024": 5},
}


def t1_centres(**changes: Any) -> list[dict[str, Any]]:
    return [
        centre_row(number, year, value, **changes)
        for number, values in T1_CENTRES.items()
        for year, value in zip(YEARS, values, strict=True)
    ]


def t1_museums(**changes: Any) -> list[dict[str, Any]]:
    return [
        row
        for number, years in T1_MUSEUMS.items()
        for year, months in years.items()
        for row in museum_year(number, year, months, **changes)
    ]


def t1_rows() -> list[dict[str, Any]]:
    return [*t1_centres(), *t1_museums()]


def visit_tables(
    rows: list[dict[str, Any]] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    tables = base_tables()
    tables[TABLE] = t1_rows() if rows is None else rows
    # One table, two publications: both stand in its chain.
    tables["fact_lineage"].extend(
        [lineage_row(TABLE, SOURCE_MUSEUM), lineage_row(TABLE, SOURCE_HEALTH)]
    )
    tables["source_registry"].extend(
        [source_row(SOURCE_MUSEUM, "9a" * 32), source_row(SOURCE_HEALTH, "9b" * 32)]
    )
    manifest = dict(tables["release_manifest"][0])
    manifest.update(table_name=TABLE, file=TABLE + ".parquet")
    tables["release_manifest"].append(manifest)
    return tables


class VisitStore(InventedStore):
    """The invented store with the packaged query of the visits card."""

    def __init__(
        self,
        tables: dict[str, list[dict[str, Any]]] | None = None,
        engine: str = "embedded",
    ) -> None:
        super().__init__(visit_tables() if tables is None else tables, engine)
        self.asked: list[tuple[str, dict[str, Any]]] = []

    def fetch(self, query: object, params: dict[str, Any]) -> QueryResult:
        spec = require_query(PACKAGED, query)
        self.asked.append((spec.name, dict(params)))
        if spec.name != QUERY:
            return super().fetch(query, params)
        rows = sorted(
            self.tables.get(TABLE, []),
            key=lambda row: (row["venue_key"], row["period"], row["indicator"]),
        )
        names = tuple(column.name for column in spec.returns)
        return QueryResult(
            names, tuple(tuple(row[column] for column in names) for row in rows)
        )


def store_with(rows: list[dict[str, Any]], **kwargs: Any) -> VisitStore:
    return VisitStore(visit_tables(rows), **kwargs)
