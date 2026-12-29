"""Invented stores and rows for the national pay card. Every figure is invented."""

from __future__ import annotations

from decimal import Decimal
from typing import Any
from urllib.parse import quote

from product.tests.market_reads_support import (
    InventedStore,
    base_tables,
    lineage_row,
    source_row,
)

from eii_product.store.protocol import QueryResult
from eii_product.store.registry import PACKAGED, require_query

TABLE = "pub_wage_table"
# The names that the release gives the two publications of this table. Their
# publisher, title, address, hash and every figure here are invented.
SOURCE_OCC = "wage_occ"
SOURCE_ACT = "wage_act"
YEARS = ("2020", "2021", "2022", "2023", "2024", "2025")
# The nine published labels, by the key of the card.
LABELS = {
    "clerks": "Clerks",
    "craft_trades": "Craft and Related Trades Workers",
    "elementary": "Elementary Occupations",
    "managers": "Legislators, Senior Officials and Managers",
    "machine_operators": "Plant and Machine Operators and Assemblers",
    "professionals": "Professionals",
    "service_sales": "Service Workers and Shop and Market Sales Workers",
    "agriculture_fishery": "Skilled Agricultural and Fishery Workers",
    "technicians": "Technicians and Associate Professionals",
}
FIRST = ("Females", "Female")
SECOND = ("Males", "Male")
# One cell: workers and pay of the first label, workers and pay of the second.
Cell = tuple[int | None, int | str | None, int | None, int | str | None]


def breakdown(first_label: str, occupation_label: str) -> str:
    return (
        "gender="
        + quote(first_label, safe="")
        + "&occupation="
        + quote(occupation_label, safe="")
    )


def wage_rows(
    year: str,
    slot_label: str,
    occupation_label: str,
    workers: int | None,
    pay: int | str | None,
    *,
    code: str = "wage_occ",
    source: str = SOURCE_OCC,
) -> list[dict[str, Any]]:
    """The count row and the pay row of one cell; None leaves a row out."""
    key = breakdown(slot_label, occupation_label)
    rows: list[dict[str, Any]] = []
    if workers is not None:
        rows.append(
            {
                "table_code": code,
                "period": year,
                "breakdown_key": key,
                "indicator": "paid_workers",
                "value": Decimal(workers),
                "unit": "persons",
                "source_id": source,
            }
        )
    if pay is not None:
        rows.append(
            {
                "table_code": code,
                "period": year,
                "breakdown_key": key,
                "indicator": "monthly_average_wage",
                "value": Decimal(pay),
                "unit": "QAR",
                "source_id": source,
            }
        )
    return rows


# 2020: two groups at 2000.9 (ten workers each), six at 2000.4 (five each) and
# one group of five workers at 2000 whose first cell holds nought workers.
T1_2020: dict[str, Cell] = {
    "managers": (1, 2000, 9, 2001),
    "professionals": (1, 2000, 9, 2001),
    "technicians": (3, 2000, 2, 2001),
    "clerks": (3, 2000, 2, 2001),
    "service_sales": (3, 2000, 2, 2001),
    "craft_trades": (3, 2000, 2, 2001),
    "machine_operators": (3, 2000, 2, 2001),
    "elementary": (3, 2000, 2, 2001),
    "agriculture_fishery": (0, None, 5, 2000),
}
# 2021 to 2024: every group alike; the ninth group has nought in its first cell.
T1_ALIKE: dict[str, tuple[int, int, int, int]] = {
    "2021": (10, 3000, 30, 5000),
    "2022": (20, 4000, 20, 6000),
    "2023": (10, 4100, 10, 6100),
    "2024": (5, 4200, 15, 6200),
}
T1_2025: dict[str, Cell] = {
    "managers": (10, 30000, 30, 34000),
    "professionals": (20, 15000, 20, 17001),
    "technicians": (10, 9000, 40, 10000),
    "clerks": (30, 7000, 10, 6000),
    "service_sales": (25, 4000, 75, 4400),
    "agriculture_fishery": (0, None, 8, 2500),
    "craft_trades": (1, 3000, 2, 3001),
    "machine_operators": (5, 2800, 95, 3200),
    "elementary": (40, 1800, 160, 2050),
}


def t1_cells() -> dict[str, dict[str, Cell]]:
    cells: dict[str, dict[str, Cell]] = {"2020": dict(T1_2020), "2025": dict(T1_2025)}
    for year, (w1, p1, w2, p2) in T1_ALIKE.items():
        cells[year] = {
            key: (
                (0, None, w2, p2) if key == "agriculture_fishery" else (w1, p1, w2, p2)
            )
            for key in LABELS
        }
    return cells


def rows_of(cells: dict[str, dict[str, Cell]], **kwargs: Any) -> list[dict[str, Any]]:
    """Rows of a whole table. Odd years write the second form of each label."""
    rows: list[dict[str, Any]] = []
    for year in sorted(cells):
        form = int(year) % 2
        for key, (w1, p1, w2, p2) in cells[year].items():
            label = LABELS[key]
            if year == "2021":
                # Letter case and doubled spaces do not make another label.
                label = "  ".join(label.upper().split(" "))
            rows.extend(wage_rows(year, FIRST[form], label, w1, p1, **kwargs))
            rows.extend(wage_rows(year, SECOND[form], label, w2, p2, **kwargs))
    return rows


# The other publication of the table: pay by activity. Its labels are invented
# and hold what the release writes with a percent sign: a space, a comma, an
# ampersand, an equals sign and the percent sign itself.
ACTIVITIES = (
    "SYN-Alphaworks, retail & repair",
    "SYN-Betaworks = 50% hire",
    "SYN-Gammaworks",
)
# Three years of the other table. Each holds the paid workers of the first
# table in that year (170, 175, 581); pay may carry a part of a riyal, and one
# cell of nought workers has no pay.
OTHER_CELLS: dict[str, dict[str, Cell]] = {
    "2023": {ACTIVITIES[0]: (70, 50000, 100, 60000)},
    "2024": {
        ACTIVITIES[0]: (10, "4000.5", 40, "6000.5"),
        ACTIVITIES[1]: (25, "3000.5", 50, "5200.5"),
        ACTIVITIES[2]: (0, None, 50, "6998.5"),
    },
    "2025": {
        ACTIVITIES[0]: (81, "5000.5", 200, 8000),
        ACTIVITIES[1]: (100, 4008, 200, 7000),
    },
}


def other_key(activity: str, slot_label: str) -> str:
    """The key as the release writes it: its names in sorted order."""
    return (
        "economic_activity="
        + quote(activity, safe="")
        + "&gender="
        + quote(slot_label, safe="")
    )


def other_rows(
    cells: dict[str, dict[str, Cell]] | None = None,
    *,
    code: str = SOURCE_ACT,
    source: str = SOURCE_ACT,
) -> list[dict[str, Any]]:
    """Rows of the other table. Odd years write the second form of each label."""
    rows: list[dict[str, Any]] = []
    cells = OTHER_CELLS if cells is None else cells
    for year in sorted(cells):
        form = int(year) % 2
        for activity, (w1, p1, w2, p2) in cells[year].items():
            for labels, workers, pay in ((FIRST, w1, p1), (SECOND, w2, p2)):
                key = other_key(activity, labels[form])
                rows.extend(
                    {**row, "breakdown_key": key}
                    for row in wage_rows(
                        year,
                        labels[form],
                        activity,
                        workers,
                        pay,
                        code=code,
                        source=source,
                    )
                )
    return rows


def pay_tables(
    rows: list[dict[str, Any]] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    tables = base_tables()
    tables[TABLE] = rows_of(t1_cells()) if rows is None else rows
    # The table has two sources; the first in the order of the keys is not ours.
    tables["fact_lineage"].extend(
        [lineage_row(TABLE, SOURCE_ACT), lineage_row(TABLE, SOURCE_OCC)]
    )
    tables["source_registry"].extend(
        [source_row(SOURCE_ACT, "99" * 32), source_row(SOURCE_OCC, "aa" * 32)]
    )
    manifest = dict(tables["release_manifest"][0])
    manifest.update(table_name=TABLE, file=TABLE + ".parquet")
    tables["release_manifest"].append(manifest)
    return tables


class PayStore(InventedStore):
    """The invented store with the packaged wage query; `leaky` forgets the code."""

    def __init__(
        self,
        tables: dict[str, list[dict[str, Any]]] | None = None,
        engine: str = "embedded",
        *,
        leaky: bool = False,
    ) -> None:
        super().__init__(pay_tables() if tables is None else tables, engine)
        self.leaky = leaky
        self.asked: list[tuple[str, dict[str, Any]]] = []

    def fetch(self, query: object, params: dict[str, Any]) -> QueryResult:
        spec = require_query(PACKAGED, query)
        self.asked.append((spec.name, dict(params)))
        if spec.name != "sector_facts_wages":
            return super().fetch(query, params)
        periods = set(params["periods"])
        rows = [
            row
            for row in self.tables.get(TABLE, [])
            if (self.leaky or row["table_code"] == params["table_code"])
            and row["period"] in periods
        ]
        rows.sort(
            key=lambda row: (
                row["table_code"],
                row["period"],
                row["breakdown_key"],
                row["indicator"],
            )
        )
        names = tuple(column.name for column in spec.returns)
        return QueryResult(
            names, tuple(tuple(row[column] for column in names) for row in rows)
        )


class BothStore(PayStore):
    """The invented store that holds both published tables of pay."""

    def __init__(self, engine: str = "embedded") -> None:
        super().__init__(pay_tables(rows_of(t1_cells()) + other_rows()), engine)


def without(
    rows: list[dict[str, Any]],
    *,
    year: str,
    key: str,
    slot: int | None = None,
    indicator: str | None = None,
) -> list[dict[str, Any]]:
    """The rows without those of one group, cell or measure of one year."""
    form = int(year) % 2
    wanted = {
        breakdown(labels[form], label)
        for index, labels in enumerate((FIRST, SECOND))
        if slot is None or slot == index
        for label in (LABELS[key], "  ".join(LABELS[key].upper().split(" ")))
    }
    return [
        row
        for row in rows
        if not (
            row["period"] == year
            and row["breakdown_key"] in wanted
            and (indicator is None or row["indicator"] == indicator)
        )
    ]
