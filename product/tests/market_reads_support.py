"""Invented stores and rows for the three country-question cards."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from eii_product.assistant.playbooks.engine import UnregisteredShapes
from eii_product.store.protocol import (
    EngineName,
    QueryResult,
    StoreHealth,
    StoreRefusal,
)
from eii_product.store.registry import PACKAGED, require_query
from eii_product.tools.make_area import MakeAreaContext

RELEASE = "ab" * 32
SOURCE_A = "SYN-cus-a"
SOURCE_B = "SYN-cus-b"
SOURCE_LIC = "SYN-lic"
SOURCE_HOTEL = "SYN-hotel"
SOURCE_FAC = "SYN-fac"
M1 = "SYN-m1"
M2 = "SYN-m2"
M3 = "SYN-m3"
AR_A = "اختبار-أ"
AR_B = "اختبار-ب"
MONTHS = tuple(f"{month:02d}" for month in range(1, 13))
ORIGINS_2025 = (
    ("USA", Decimal("3000000.00")),
    ("DEU", Decimal("2000000.00")),
    ("CHN", Decimal("1500000.00")),
    ("MEX", Decimal("1400000.00")),
    ("GBR", Decimal("1300000.00")),
    ("CHE", Decimal("1200000.00")),
    ("JPN", Decimal("1100000.00")),
    ("ITA", Decimal("1000000.00")),
    ("IRL", Decimal("900000.00")),
    ("KOR", Decimal("800000.00")),
    ("VNM", Decimal("700000.00")),
    ("FRA", Decimal("600000.00")),
)


def context() -> MakeAreaContext:
    return MakeAreaContext(
        RELEASE,
        "public_only",
        None,
        PACKAGED,
        UnregisteredShapes(),
        Path("."),
        hosting_off=frozenset(),
    )


def source_row(source_id: str, sha: str) -> dict[str, Any]:
    return {
        "source_id": source_id,
        "kind": "public_dataset",
        "publisher": "SYN-publisher",
        "title": "SYN-dataset-" + source_id,
        "url": "https://invented.invalid/" + source_id,
        "licence": "SYN-licence",
        "licence_basis": "dataset",
        "terms_words": "SYN-terms",
        "terms_read_on": "2026-01-02",
        "retrieved_on": date(2026, 1, 2),
        "sha256": sha,
    }


def lineage_row(table: str, source_id: str) -> dict[str, Any]:
    return {
        "lineage_id": "lin_" + table,
        "table_name": table,
        "source_id": source_id,
        "input_class": "public",
        "transform": "invented.read@v1",
    }


def customs_row(
    tariff: str,
    origin: str,
    period: str,
    value: Decimal,
    source_id: str,
) -> dict[str, Any]:
    return {
        "tariff_code": tariff,
        "description_en": "SYN-goods",
        "description_ar": "سلعة",
        "origin_iso3": origin,
        "period": period,
        "value_qar": value,
        "weight_kg": None,
        "quantity": None,
        "quantity_unit": None,
        "source_id": source_id,
    }


def complete_year_rows(
    year: str, tariff: str, origin: str, monthly: Decimal, source_id: str
) -> list[dict[str, Any]]:
    return [
        customs_row(tariff, origin, f"{year}-{month}", monthly, source_id)
        for month in MONTHS
    ]


def t1_customs() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    rows.extend(
        complete_year_rows("2024", "901811110", "USA", Decimal("1000000.00"), SOURCE_A)
    )
    rows.extend(
        complete_year_rows("2024", "901911110", "DEU", Decimal("500000.00"), SOURCE_A)
    )
    for origin, monthly in ORIGINS_2025:
        rows.extend(
            complete_year_rows("2025", "901800000001", origin, monthly, SOURCE_B)
        )
    rows.append(
        customs_row("901800000001", "USA", "2025-01", Decimal("0.50"), SOURCE_B)
    )
    for month in MONTHS[:8]:
        rows.append(
            customs_row(
                "901800000001", "USA", f"2026-{month}", Decimal("100.00"), SOURCE_B
            )
        )
    rows.append(
        customs_row("901711110", "USA", "2025-01", Decimal("999999.00"), SOURCE_B)
    )
    rows.append(
        customs_row("902311110", "USA", "2025-01", Decimal("888888.00"), SOURCE_B)
    )
    return rows


def licence_row(
    activity: str, name: str, municipality: str, period: str, count: int
) -> dict[str, Any]:
    return {
        "municipality_code": municipality,
        "activity_code": activity,
        "activity_name_ar": name,
        "period": period,
        "active_count": count,
        "source_id": SOURCE_LIC,
    }


def hotel_row(
    period: str, star: str, indicator: str, value: Decimal, unit: str
) -> dict[str, Any]:
    return {
        "period": period,
        "star_class": star,
        "indicator": indicator,
        "value": value,
        "unit": unit,
        "source_id": SOURCE_HOTEL,
    }


def facility_row(
    municipality: str, year: str, facility_type: str, count: int
) -> dict[str, Any]:
    return {
        "municipality_code": municipality,
        "period": year,
        "facility_type": facility_type,
        "facility_count": count,
        "source_id": SOURCE_FAC,
    }


def municipality_row(code: str) -> dict[str, Any]:
    return {
        "municipality_code": code,
        "name_en": "SYN-" + code,
        "name_ar": "بلدية",
        "geometry": b"\x00",
        "source_id": "SYN-muni",
    }


def base_tables() -> dict[str, list[dict[str, Any]]]:
    tables: dict[str, list[dict[str, Any]]] = {
        "pub_customs_import": t1_customs(),
        "pub_licence_active": [
            licence_row("4649501", AR_A, M1, "2025-05", 11),
            licence_row("4773032", AR_B, M1, "2025-05", 7),
            licence_row("4773032", AR_B, M2, "2025-05", 3),
            licence_row("745870", "أغذية", M1, "2025-05", 4),
        ],
        "pub_hotel_monthly": [
            hotel_row("2024-01", "SYN-3star", "occupancy", Decimal("55.50"), "percent"),
            hotel_row("2024-03", "SYN-3star", "occupancy", Decimal("60.00"), "percent"),
            hotel_row("2024-01", "SYN-5star", "occupancy", Decimal("70.00"), "percent"),
            hotel_row("2024-01", "SYN-3star", "adr", Decimal("188.84"), "QAR"),
            hotel_row("2024-02", "SYN-3star", "adr", Decimal("190.00"), "QAR"),
            hotel_row("2024-01", "SYN-3star", "revpar", Decimal("104.81"), "QAR"),
        ],
        "pub_hotels_municipality": [
            facility_row(M1, "2023", "Hotels", 9),
            facility_row(M1, "2024", "Hotels", 12),
            facility_row(M1, "2024", "Hotel Apartments", 5),
            facility_row(M2, "2024", "Hotels", 2),
            facility_row(M2, "2024", "Hotel Apartments", 1),
        ],
        "municipality": [
            municipality_row(M1),
            municipality_row(M2),
            municipality_row(M3),
        ],
        "fact_lineage": [
            lineage_row("pub_customs_import", SOURCE_A),
            lineage_row("pub_customs_import", SOURCE_B),
            lineage_row("pub_licence_active", SOURCE_LIC),
            lineage_row("pub_hotel_monthly", SOURCE_HOTEL),
            lineage_row("pub_hotels_municipality", SOURCE_FAC),
            lineage_row("municipality", "SYN-muni"),
        ],
        "source_registry": [
            source_row(SOURCE_A, "11" * 32),
            source_row(SOURCE_B, "22" * 32),
            source_row(SOURCE_LIC, "33" * 32),
            source_row(SOURCE_HOTEL, "44" * 32),
            source_row(SOURCE_FAC, "55" * 32),
            source_row("SYN-muni", "66" * 32),
        ],
    }
    tables["release_manifest"] = [
        {
            "release_id": RELEASE,
            "table_name": name,
            "provenance_class": "public",
            "file": name + ".parquet",
            "sha256": "77" * 32,
            "row_count": len(rows),
            "schema_sha256": "88" * 32,
            "release_kind": "public_only",
            "release_contract_version": "v1",
            "build_id": "SYN-build",
            "built_at": "2026-01-02T00:00:00Z",
            "code_version": "v1",
            "rules_version_id": "v1",
            "engine_versions": "invented",
            "fc_register_sha256": None,
        }
        for name, rows in sorted(tables.items())
    ]
    return tables


class InventedStore:
    """In-memory named reads of invented Public tables."""

    def __init__(
        self,
        tables: dict[str, list[dict[str, Any]]] | None = None,
        engine: EngineName = "embedded",
    ) -> None:
        self.tables = base_tables() if tables is None else tables
        self.engine = engine
        self.release_id = RELEASE

    def ping(self, timeout_s: float) -> StoreHealth:
        raise AssertionError("unexpected store probe")

    def close(self) -> None:
        raise AssertionError("unexpected store close")

    def fetch(self, query: object, params: Mapping[str, Any]) -> QueryResult:
        spec = require_query(PACKAGED, query)
        name = spec.name
        if name == "public_release_manifest":
            rows = list(self.tables["release_manifest"])
            rows.sort(key=lambda row: row["table_name"])
        elif name == "public_lineage_for_table":
            rows = [
                row
                for row in self.tables["fact_lineage"]
                if row["table_name"] == params["table_name"]
            ]
            rows.sort(key=lambda row: (row["lineage_id"], row["source_id"]))
        elif name == "sector_facts_lineage":
            rows = [
                row
                for row in self.tables["fact_lineage"]
                if row["lineage_id"] == params["lineage"]
            ]
            rows.sort(key=lambda row: (row["lineage_id"], row["source_id"]))
        elif name == "sector_facts_sources":
            wanted = set(params["sources"])
            rows = [
                row
                for row in self.tables["source_registry"]
                if row["source_id"] in wanted
            ]
            rows.sort(key=lambda row: row["source_id"])
        elif name == "market_reads_customs":
            rows = [
                row
                for row in self.tables.get("pub_customs_import", [])
                if params["first"] <= str(row["tariff_code"]) < params["beyond"]
            ]
            rows.sort(
                key=lambda row: (row["period"], row["origin_iso3"], row["tariff_code"])
            )
        elif name == "market_reads_licences":
            codes = set(params["activity_codes"])
            rows = [
                row
                for row in self.tables.get("pub_licence_active", [])
                if row["activity_code"] in codes
            ]
            rows.sort(
                key=lambda row: (
                    row["activity_code"],
                    row["municipality_code"],
                    row["period"],
                )
            )
        elif name == "market_reads_hotel_months":
            rows = [
                row
                for row in self.tables.get("pub_hotel_monthly", [])
                if row["indicator"] == params["indicator"]
            ]
            rows.sort(key=lambda row: (row["star_class"], row["period"]))
        elif name == "market_reads_hotel_facilities":
            rows = list(self.tables.get("pub_hotels_municipality", []))
            rows.sort(
                key=lambda row: (
                    row["municipality_code"],
                    row["period"],
                    row["facility_type"],
                )
            )
        elif name == "market_reads_municipalities":
            rows = list(self.tables.get("municipality", []))
            rows.sort(key=lambda row: row["municipality_code"])
        elif name == "market_reads_licence_issued":
            codes = set(params["activity_codes"])
            rows = [
                row
                for row in self.tables.get("pub_licence_issued", [])
                if row["activity_code"] in codes
            ]
            rows.sort(
                key=lambda row: (
                    row["activity_code"],
                    row["municipality_code"],
                    row["period"],
                )
            )
        elif name == "market_reads_licence_cancelled":
            codes = set(params["activity_codes"])
            rows = [
                {
                    **row,
                    "bulk_month": "true" if row["bulk_month"] else "false",
                }
                for row in self.tables.get("pub_licence_cancelled", [])
                if row["activity_code"] in codes
            ]
            rows.sort(
                key=lambda row: (
                    row["activity_code"],
                    row["municipality_code"],
                    row["period"],
                )
            )
        elif name == "market_reads_licence_issued_span":
            rows = [
                {
                    "municipality_code": str(row["municipality_code"]),
                    "activity_code": str(row["activity_code"]),
                    "period": str(row["period"]),
                }
                for row in self.tables.get("pub_licence_issued", [])
            ]
            rows.sort(
                key=lambda row: (
                    row["municipality_code"],
                    row["activity_code"],
                    row["period"],
                )
            )
        elif name == "market_reads_licence_cancelled_span":
            rows = [
                {
                    "municipality_code": str(row["municipality_code"]),
                    "activity_code": str(row["activity_code"]),
                    "period": str(row["period"]),
                }
                for row in self.tables.get("pub_licence_cancelled", [])
            ]
            rows.sort(
                key=lambda row: (
                    row["municipality_code"],
                    row["activity_code"],
                    row["period"],
                )
            )
        else:
            raise StoreRefusal("unknown query")
        names = tuple(column.name for column in spec.returns)
        projected = tuple(tuple(row[column] for column in names) for row in rows)
        return QueryResult(names, projected)


def facts_by_id(result: Any) -> dict[str, Any]:
    return {fact.fact_id: fact for fact in result.facts}
