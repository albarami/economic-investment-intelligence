"""Invented stores and rows for the business size card. Every figure is invented."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from product.tests.market_reads_support import (
    InventedStore,
    base_tables,
    lineage_row,
    source_row,
)

from eii_product.store.protocol import QueryResult
from eii_product.store.registry import PACKAGED, require_query

TABLE = "pub_establishment_size"
QUERY = "size_reads_rows"
# The table codes that the release registers: the hotels and restaurants table
# and the seven bulletins, each under the publisher's own name of the bulletin.
HOTELS = "sec_hr_size"
_STEM = (
    "number-of-establishments-and-employees-by-size-of-establishment-"
    "and-main-economic-activity-"
)
TWO = _STEM + "two"
TRADE = _STEM + "wholesale-and-retail-trade-four-digits"
TRANSPORT = _STEM + "transport"
SOCIAL = _STEM + "social-and-personal-services-two-digits"
ENERGY = _STEM + "energy"
ONE = _STEM + "one"
SERVICES = (
    "establishments-employees-and-compensation-of-employees-"
    "by-economic-activity-business-services"
)
_WITH = (
    "Establishments with Less than 10 Employees",
    "Establishments with 10 Employees and More",
)
# The stored size texts of each table code, written out by hand: the text for
# fewer than ten employees first, then the text for ten employees and more.
WORDS: dict[str, tuple[str, str]] = {
    HOTELS: ("under_10", "10_or_more"),
    TWO: _WITH,
    TRADE: _WITH,
    SOCIAL: _WITH,
    ONE: _WITH,
    TRANSPORT: (
        "Establishments with <10 Employee",
        "Establishments with 10+ Employee",
    ),
    ENERGY: ("Less than 10 Employees", "10 Employees and more"),
}
CODES = (*WORDS, SERVICES)
# One year of a pair with sizes: establishments and employees of the band of
# fewer than ten, then of the band of ten and more. None leaves the rows out.
Band = tuple[int | None, int | None]
Year = tuple[Band | None, Band | None]


def source_of(code: str) -> str:
    """The name that the registry gives the publication of one table code."""
    return code if code == HOTELS else "est_size_act/" + code


def size_row(
    code: str,
    activity: str,
    size: str,
    year: str,
    indicator: str,
    value: int | Decimal,
    *,
    unit: str = "count",
    source: str | None = None,
) -> dict[str, Any]:
    return {
        "table_code": code,
        "activity_key": activity,
        "size_class": size,
        "period": year,
        "indicator": indicator,
        "value": Decimal(value),
        "unit": unit,
        "source_id": source_of(code) if source is None else source,
    }


def cell_rows(
    code: str, activity: str, size: str, year: str, cell: Band | None, **kwargs: Any
) -> list[dict[str, Any]]:
    """The establishments row and the employees row of one size and year."""
    rows: list[dict[str, Any]] = []
    for indicator, value in zip(
        ("establishments", "employees"), cell or (None, None), strict=True
    ):
        if value is not None:
            rows.append(
                size_row(code, activity, size, year, indicator, value, **kwargs)
            )
    return rows


def band_rows(
    code: str, activity: str, year: str, cells: Year, **kwargs: Any
) -> list[dict[str, Any]]:
    """Both bands of one year, under the stored texts of the table code."""
    rows: list[dict[str, Any]] = []
    for text, cell in zip(WORDS[code], cells, strict=True):
        rows.extend(cell_rows(code, activity, text, year, cell, **kwargs))
    return rows


# T1, worked out by hand. Hotels and restaurants, activity 561, five years. In
# 2022 the larger band holds 49 of 400 establishments (12.25 percent) and the
# activity 4900 employees in 400 establishments (12.25 for each): both halves.
T1_SIZES: dict[tuple[str, str], dict[str, Year]] = {
    (HOTELS, "561"): {
        "2018": ((300, 900), (100, 3100)),
        "2019": ((400, 1200), (100, 3300)),
        "2020": ((280, 800), (80, 2400)),
        "2021": ((320, 1000), (80, 3000)),
        "2022": ((351, 1470), (49, 3430)),
    },
    (HOTELS, "551"): {
        "2021": ((10, 40), (5, 500)),
        "2022": ((12, 50), (6, 610)),
    },
    # The two bands of this pair add up to the totals of the fixture of MTH-87.
    (HOTELS, "SYN-87"): {"2022": ((155, 790), (5, 1210))},
    # The same activity code as the hotels table holds, with other values.
    (TWO, "561"): {"2021": ((7, 30), (3, 70))},
    # 2020 has no row at all.
    (TWO, "SYN-10"): {
        "2019": ((20, 60), (5, 140)),
        "2021": ((25, 75), (5, 125)),
    },
}
# The bulletin without sizes: establishments and employees of all sizes.
T1_ALL: dict[tuple[str, str], dict[str, Band]] = {
    (SERVICES, "SYN-69"): {"2020": (40, 500), "2021": (50, 625)},
}


def sized(
    table: dict[tuple[str, str], dict[str, Year]], **kwargs: Any
) -> list[dict[str, Any]]:
    return [
        row
        for (code, activity), years in table.items()
        for year, cells in years.items()
        for row in band_rows(code, activity, year, cells, **kwargs)
    ]


def t1_rows() -> list[dict[str, Any]]:
    """Three tables. The bulletins carry `count` here, as on the day their unit
    is confirmed; the compensation rows are never read by the card."""
    rows = sized(T1_SIZES)
    for (code, activity), years in T1_ALL.items():
        for year, cell in years.items():
            rows.extend(cell_rows(code, activity, "all", year, cell))
            rows.append(size_row(code, activity, "all", year, "compensation", 7777701))
    return rows


def size_tables(
    rows: list[dict[str, Any]] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    tables = base_tables()
    tables[TABLE] = t1_rows() if rows is None else rows
    # Every publication of the table stands in its chain. In the order of the
    # keys the hotels table comes last: the first source is never its own.
    for index, code in enumerate(CODES):
        tables["fact_lineage"].append(lineage_row(TABLE, source_of(code)))
        tables["source_registry"].append(
            source_row(source_of(code), f"{index + 10:02d}" * 32)
        )
    manifest = dict(tables["release_manifest"][0])
    manifest.update(table_name=TABLE, file=TABLE + ".parquet")
    tables["release_manifest"].append(manifest)
    return tables


class SizeStore(InventedStore):
    """The invented store with the packaged size query; `leaky` forgets the
    indicators and hands over the compensation rows as well."""

    def __init__(
        self,
        tables: dict[str, list[dict[str, Any]]] | None = None,
        engine: str = "embedded",
        *,
        leaky: bool = False,
    ) -> None:
        super().__init__(size_tables() if tables is None else tables, engine)
        self.leaky = leaky
        self.asked: list[tuple[str, dict[str, Any]]] = []

    def fetch(self, query: object, params: dict[str, Any]) -> QueryResult:
        spec = require_query(PACKAGED, query)
        self.asked.append((spec.name, dict(params)))
        if spec.name != QUERY:
            return super().fetch(query, params)
        wanted = set(params["indicators"])
        rows = [
            row
            for row in self.tables.get(TABLE, [])
            if self.leaky or row["indicator"] in wanted
        ]
        rows.sort(
            key=lambda row: (
                row["table_code"],
                row["activity_key"],
                row["size_class"],
                row["period"],
                row["indicator"],
            )
        )
        names = tuple(column.name for column in spec.returns)
        return QueryResult(
            names, tuple(tuple(row[column] for column in names) for row in rows)
        )


def store_with(rows: list[dict[str, Any]], **kwargs: Any) -> SizeStore:
    return SizeStore(size_tables(rows), **kwargs)


def without(rows: list[dict[str, Any]], **match: str) -> list[dict[str, Any]]:
    """The rows without those that hold every given field value."""
    return [
        row
        for row in rows
        if not all(row[field] == value for field, value in match.items())
    ]
