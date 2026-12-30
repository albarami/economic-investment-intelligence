"""Invented municipality publications; never read held data."""

from typing import Any

from product.tests.market_reads_support import (
    M1,
    M2,
    M3,
    InventedStore,
    base_tables,
    context,
    lineage_row,
    source_row,
)

from eii_product.store.protocol import QueryResult
from eii_product.store.registry import PACKAGED, require_query
from eii_product.tools.public_context_tools import CARD_MODELS, run_card

TABLES = (
    "pub_population_municipality",
    "pub_population_age",
    "pub_population_age_sex",
)
MUNICIPALITIES = (M1, M2, M3)
AGES = ("0", "1 - 9", "10 - 79", "80 +")


def population_tables() -> dict[str, list[dict[str, Any]]]:
    tables = base_tables()
    tables[TABLES[0]] = [
        dict(
            municipality_code=code,
            period=str(year),
            indicator="residents",
            value=value,
            unit="persons",
            source_id="SYN-pop-survey",
        )
        for year, offset in zip(range(2020, 2026), (0, 10, 20, 30, 40, 50), strict=True)
        for code, value in ((M1, 100 + offset), (M2, 200 + offset), (M3, 300 + offset))
    ]
    tables[TABLES[1]] = [
        dict(
            municipality_code=code,
            period=str(year),
            age_group=age,
            indicator="residents",
            value=value,
            unit="persons",
            source_id="SYN-pop-age",
        )
        for year in (2023, 2024)
        for code in MUNICIPALITIES
        for age, value in zip(AGES, (1, 2, 3, 154), strict=True)
    ]
    tables[TABLES[2]] = [
        dict(
            municipality_code=code,
            period=str(year),
            age_group=age,
            sex=sex,
            indicator="residents",
            value=value,
            unit="persons",
            source_id="SYN-pop-sex",
        )
        for year in (2022, 2023)
        for code in MUNICIPALITIES
        for age in AGES
        for sex, value in (("female", 7), ("male", 13))
    ]
    for index, (table, source) in enumerate(
        zip(TABLES, ("SYN-pop-survey", "SYN-pop-age", "SYN-pop-sex"), strict=True)
    ):
        tables["fact_lineage"].append(lineage_row(table, source))
        tables["source_registry"].append(source_row(source, str(index + 1) * 64))
        tables["release_manifest"].append(
            dict(tables["release_manifest"][0], table_name=table)
        )
    return tables


class ResidentsStore(InventedStore):
    def __init__(self, tables=None, engine="embedded"):
        super().__init__(population_tables() if tables is None else tables, engine)

    def fetch(self, query, params):
        spec = require_query(PACKAGED, query)
        table = {
            "sector_facts_residents_all": TABLES[0],
            "residents_reads_age": TABLES[1],
            "residents_reads_age_sex": TABLES[2],
        }.get(spec.name)
        if table is None:
            return super().fetch(query, params)
        rows = [r for r in self.tables.get(table, []) if r["indicator"] == "residents"]
        rows.sort(key=lambda row: tuple(row[key] for key in spec.order))
        names = tuple(column.name for column in spec.returns)
        return QueryResult(
            names, tuple(tuple(row[key] for key in names) for row in rows)
        )


def answer(store=None, **args):
    parsed = CARD_MODELS["residents_sheet"].model_validate(args)
    return run_card(
        store or ResidentsStore(),
        "residents_sheet",
        parsed.model_dump(exclude_none=True),
        context(),
    )


def entries(result, kind):
    return [r for r in result.payload["entries"] if r["kind"] == kind]


def values(result, rows, key="fact_id"):
    facts = {f.fact_id: f for f in result.facts}
    return [facts[row[key]].value for row in rows]
