"""Read an explicitly selected S2-T01 receipt; copy confirmed fields only."""

from __future__ import annotations

import csv
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from eii_custodian.publicdata.fetch.private_use import receipt_licence_disagreement
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.fetch.relabels import ReceiptRelabelError, relabel_receipt
from eii_custodian.publicdata.fetch.snapshots import read_snapshot


def selected_body(
    cache: Path, entry: Entry, digest: str
) -> tuple[bytes, dict[str, object]]:
    """No latest-file search and no network; bind the body to its exact receipt."""
    if re.fullmatch(r"[a-f0-9]{64}", digest) is None:
        raise ValueError("invalid selected hash")
    selected = read_snapshot(cache / entry.key, digest)
    body, receipt = selected.body, selected.sidecar
    if not isinstance(receipt, dict):
        raise ValueError("selected receipt mismatch")
    try:
        receipt = relabel_receipt(entry, receipt)
    except ReceiptRelabelError as exc:
        raise ValueError("selected receipt mismatch") from exc
    expected = {
        "sha256": selected.sha256,
        "key": entry.key,
        "source_id": entry.source_id,
        "slug": entry.slug,
        "licence_id": entry.licence_id,
        "licence_basis": entry.licence_basis,
        "release_tables": list(entry.release_tables),
        "switched_off": False,
    }
    if any(
        receipt_licence_disagreement(entry, receipt)
        if key == "licence_id"
        else receipt.get(key) != value
        for key, value in expected.items()
    ):
        raise ValueError("selected receipt mismatch")
    for key in ("publisher", "retrieved_utc", "licence_id", "fetch_url"):
        value = receipt.get(key)
        if not isinstance(value, str) or not value.strip():
            raise ValueError("incomplete receipt")
    return body, receipt


def selected_source(
    cache: Path, entry: Entry, digest: str
) -> tuple[list[dict[str, object]], dict[str, object]]:
    """Decode JSON rows after the shared selected body/receipt checks."""
    body, receipt = selected_body(cache, entry, digest)
    rows = json.loads(body, parse_float=Decimal)
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("source must contain rows")
    return rows, receipt


def parse_rows(
    entry: Entry, rows: Sequence[dict[str, object]], field_map: Mapping[str, str]
) -> list[dict[str, object]]:
    """Rename fields without converting values; unknown fields fail the whole table.

    Generic exact-copy helper. The confirmed export adapter below additionally
    checks nullable types and the closed source-to-contract mapping.
    """
    columns = dict(entry.columns)
    if not columns:
        raise ValueError("unconfirmed source columns")
    if set(field_map) != set(columns) or len(set(field_map.values())) != len(field_map):
        raise ValueError("incomplete or duplicate field mapping")
    result = []
    for row in rows:
        if set(row) != set(columns):
            raise ValueError(
                "unknown or missing source fields: "
                + ",".join(sorted(set(row) ^ set(columns)))
            )
        for key, kind in columns.items():
            value = row[key]
            valid = {
                "string": isinstance(value, str),
                "integer": type(value) is int,
                "number": type(value) in (int, Decimal),
            }
            if not valid[kind]:
                raise ValueError("source field type mismatch")
        copied = {target: row[source] for source, target in field_map.items()}
        if entry.source_id in {"wage_occ", "wage_act"}:
            if "table_code" in copied:
                raise ValueError("table identity comes from the source registry")
            copied["table_code"] = entry.source_id
        result.append(copied)
    return result


# Lead-confirmed shapes, S2-T03 continuation; document 03 contract columns.
# UNRESOLVED entries are evidence only and can never become a contract value.
FIELD_MAP: dict[str, dict[str, tuple[str, str]]] = {
    "lic_active": {
        "lbldy": ("pub_licence_active", "municipality_code"),
        "rmz_lnsht_ltjry": ("pub_licence_active", "activity_code"),
        "lnsht_ltjry": ("pub_licence_active", "activity_name_ar"),
        "dd_lrkhs_lnsht": ("pub_licence_active", "active_count"),
    },
    "lic_cancelled": {
        "year": ("pub_licence_cancelled", "period"),
        "month": ("pub_licence_cancelled", "period"),
        "lbldy": ("pub_licence_cancelled", "municipality_code"),
        "business_activity_code": ("pub_licence_cancelled", "activity_code"),
        "sm_lnsht_ltjry": ("pub_licence_cancelled", "EVIDENCE_ONLY:activity_name_ar"),
        "number_of_canceled_certificates": ("pub_licence_cancelled", "cancelled_count"),
        "municipality": ("pub_licence_cancelled", "EVIDENCE_ONLY:municipality_en"),
    },
    "lic_issued": {
        "year": ("pub_licence_issued", "period"),
        "month": ("pub_licence_issued", "period"),
        "lbldy": ("pub_licence_issued", "municipality_code"),
        "business_activity_code": ("pub_licence_issued", "activity_code"),
        "sm_lnsht_ltjry": ("pub_licence_issued", "EVIDENCE_ONLY:activity_name_ar"),
        "number_of_issued_certificates": ("pub_licence_issued", "issued_count"),
        "municipality": ("pub_licence_issued", "EVIDENCE_ONLY:municipality_en"),
    },
    "cus_imp_2025": {
        "year": ("pub_customs_import", "period"),
        "quarter": ("pub_customs_import", "period"),
        "lrb": ("pub_customs_import", "period"),
        "month": ("pub_customs_import", "period"),
        "harmonized_system_code": ("pub_customs_import", "tariff_code"),
        "details": ("pub_customs_import", "description_en"),
        "ltfsyl": ("pub_customs_import", "description_ar"),
        "country_of_origin": ("pub_customs_import", "origin_iso3"),
        "dwl_lmnsh": ("pub_customs_import", "origin_iso3"),
        "quantity": ("pub_customs_import", "quantity"),
        "weight_in_kilograms": ("pub_customs_import", "weight_kg"),
        "value_in_qatari_riyals": ("pub_customs_import", "value_qar"),
    },
    "cus_imp_2019": {
        "lsn_year": ("pub_customs_import", "period"),
        "lrb_quarter": ("pub_customs_import", "period"),
        "lshhr_month": ("pub_customs_import", "period"),
        "hs8": ("pub_customs_import", "tariff_code"),
        "ltfsyl": ("pub_customs_import", "description_ar"),
        "details": ("pub_customs_import", "description_en"),
        "dwl_lmnsh": ("pub_customs_import", "origin_iso3"),
        "country_of_origin": ("pub_customs_import", "origin_iso3"),
        "quantity": ("pub_customs_import", "quantity"),
        "weight_kg": ("pub_customs_import", "weight_kg"),
        "value_qr": ("pub_customs_import", "value_qar"),
    },
    "sec_hr_ind": {
        "year": ("pub_sector_accounts", "period"),
        "activity_code": ("pub_sector_accounts", "activity_code"),
        "main_economic_activity": ("pub_sector_accounts", "activity_code:label_en"),
        "lnsht_lqtsdy_lry_ysy": ("pub_sector_accounts", "activity_code:label_ar"),
        "operating_surplus_value_in_1_000_qr": (
            "pub_sector_accounts",
            "value:operating_surplus",
        ),
        "compensation_of_employees_value_in_1_000_qr": (
            "pub_sector_accounts",
            "value:compensation",
        ),
        "value_added_per_worker_qr": (
            "pub_sector_accounts",
            "value:value_added_per_worker",
        ),
        "productivity_of_employee_qr": (
            "pub_sector_accounts",
            "value:productivity_of_employee",
        ),
        "percentage_of_intermediate_services_to_output": (
            "pub_sector_accounts",
            "value:services_share",
        ),
        "percentage_of_intermediate_goods_to_output": (
            "pub_sector_accounts",
            "value:goods_share",
        ),
        "average_annual_wage_qr": ("pub_sector_accounts", "value:average_annual_wage"),
    },
    "sec_hr_goods": {
        "year": ("pub_sector_accounts", "period"),
        "activity_code": ("pub_sector_accounts", "activity_code"),
        "type_of_commodity": ("pub_sector_accounts", "indicator"),
        "nw_lsl": ("pub_sector_accounts", "indicator:label_ar"),
        "main_economic_activity": ("pub_sector_accounts", "activity_code:label_en"),
        "lnsht_lqtsdy_lry_ysy": ("pub_sector_accounts", "activity_code:label_ar"),
        "estimates_of_intermediate_goods_value_value_in_1_000_qr": (
            "pub_sector_accounts",
            "value:intermediate_goods",
        ),
    },
    "sec_hr_serv": {
        "year": ("pub_sector_accounts", "period"),
        "activity_code": ("pub_sector_accounts", "activity_code"),
        "main_economic_activity": ("pub_sector_accounts", "activity_code:label_en"),
        "lnsht_lqtsdy_lry_ysy": ("pub_sector_accounts", "activity_code:label_ar"),
        "type_of_service": ("pub_sector_accounts", "indicator"),
        "nw_lkhdm": ("pub_sector_accounts", "indicator:label_ar"),
        "estimates_of_intermediate_services_value_value_in_1_000_qr": (
            "pub_sector_accounts",
            "value:intermediate_services",
        ),
    },
    "sec_hr_size": {
        "year": ("pub_sector_accounts", "period"),
        "activity_code": ("pub_sector_accounts", "activity_code"),
        "main_economic_activity": ("pub_sector_accounts", "activity_code:label_en"),
        "lnsht_lqtsdy_lry_ysy": ("pub_sector_accounts", "activity_code:label_ar"),
        "size_of_establishment": ("pub_sector_accounts", "indicator"),
        "hjm_lmnsh": ("pub_sector_accounts", "indicator:label_ar"),
        "number_of_employees": ("pub_sector_accounts", "value:employees"),
        "number_of_establishments": ("pub_sector_accounts", "value:establishments"),
    },
    "wage_occ": {
        "year": ("pub_wage_table", "period"),
        "gender": ("pub_wage_table", "breakdown_key"),
        "lnw": ("pub_wage_table", "breakdown_key:label_ar"),
        "occupation": ("pub_wage_table", "breakdown_key"),
        "lmhn": ("pub_wage_table", "breakdown_key:label_ar"),
        "paid_employment_workers": ("pub_wage_table", "value:paid_workers"),
        "monthly_average_wage_qr": ("pub_wage_table", "value:monthly_average_wage"),
    },
    "wage_act": {
        "year": ("pub_wage_table", "period"),
        "gender": ("pub_wage_table", "breakdown_key"),
        "lnw": ("pub_wage_table", "breakdown_key:label_ar"),
        "economic_activity": ("pub_wage_table", "breakdown_key"),
        "lnsht_lqtsdy": ("pub_wage_table", "breakdown_key:label_ar"),
        "paid_employment_workers": ("pub_wage_table", "value:paid_workers"),
        "monthly_average_wage_qr": ("pub_wage_table", "value:monthly_average_wage"),
    },
    "util_elec": {
        "year": ("pub_zone_utility", "period"),
        "zone_number": ("pub_zone_utility", "zone_code"),
        "value": ("pub_zone_utility", "value"),
    },
    "util_water": {
        "year": ("pub_zone_utility", "period"),
        "zone_number": ("pub_zone_utility", "zone_code"),
        "value": ("pub_zone_utility", "value"),
    },
    "wage_sector": {
        "year": ("pub_wage_table", "period"),
        "gender": ("pub_wage_table", "breakdown_key"),
        "lnw": ("pub_wage_table", "breakdown_key:label_ar"),
        "sector": ("pub_wage_table", "breakdown_key"),
        "lqt": ("pub_wage_table", "breakdown_key:label_ar"),
        "paid_employment_workers": ("pub_wage_table", "value:paid_workers"),
        "monthly_average_wage_qr": ("pub_wage_table", "value:monthly_average_wage"),
    },
    "wage_bands_priv": {
        "year": ("pub_wage_table", "period"),
        "wage_group": ("pub_wage_table", "breakdown_key"),
        "fy_l_jr": ("pub_wage_table", "breakdown_key:label_ar"),
        "number_of_occupations": ("pub_wage_table", "value:occupations"),
        "percentage": ("pub_wage_table", "value:share_of_occupations"),
    },
    "sec_hr_comp_occ": {
        "year": ("pub_wage_table", "period"),
        "type_of_compensation": ("pub_wage_table", "breakdown_key"),
        "nw_lt_wyd": ("pub_wage_table", "breakdown_key:label_ar"),
        "occupation": ("pub_wage_table", "breakdown_key"),
        "lmhn": ("pub_wage_table", "breakdown_key:label_ar"),
        "compensation_of_employees_value_in_1_000_qr": (
            "pub_wage_table",
            "value:compensation",
        ),
    },
    "hotel_segment": {
        "segment": ("pub_hotel_monthly", "star_class"),
        "date": ("pub_hotel_monthly", "period"),
        "occupancy_rate": ("pub_hotel_monthly", "value:occupancy"),
        "average_daily_rate": ("pub_hotel_monthly", "value:adr"),
        "revenue_per_available_room": ("pub_hotel_monthly", "value:revpar"),
        "supply": ("pub_hotel_monthly", "value:supply"),
        "demand": ("pub_hotel_monthly", "value:demand"),
        # No contract column. Same form as a label column: named, not stored.
        "sample_properties": ("pub_hotel_monthly", "indicator:label_sample_properties"),
        "sample_rooms": ("pub_hotel_monthly", "indicator:label_sample_rooms"),
        "census_properties": (
            "pub_hotel_monthly",
            "indicator:label_census_properties",
        ),
        "census_rooms": ("pub_hotel_monthly", "indicator:label_census_rooms"),
    },
    "cpi_group": {
        "year": ("pub_price_index", "period"),
        "month": ("pub_price_index", "period"),
        "lshhr": ("pub_price_index", "period:label_ar"),
        "group_code": ("pub_price_index", "group_code"),
        "group": ("pub_price_index", "group_code:label_en"),
        "lmjmw": ("pub_price_index", "group_code:label_ar"),
        "cpi_index": ("pub_price_index", "index_value"),
    },
    "transit_monthly": {
        "year": ("pub_transit_monthly", "period"),
        "month": ("pub_transit_monthly", "period"),
        "lshhr": ("pub_transit_monthly", "period"),
        "public_transport_buses": ("pub_transit_monthly", "riders:bus"),
        "doha_metro": ("pub_transit_monthly", "riders:metro"),
        "lusail_tram": ("pub_transit_monthly", "riders:tram"),
    },
}
NULLABLE = {
    "lic_cancelled": ("year", "month"),
    "cus_imp_2025": ("country_of_origin", "dwl_lmnsh"),
    "cus_imp_2019": ("dwl_lmnsh", "country_of_origin"),
}


def mapping_gaps(source: str) -> tuple[str, ...]:
    """Known absent values use nulls and coverage reports, never fabricated fields."""
    return ()


def confirmed_rows(
    entry: Entry, rows: Sequence[dict[str, object]]
) -> list[dict[str, object]]:
    """Check every row, naming every unknown, missing or retyped field."""
    mapping = FIELD_MAP[entry.source_id]
    columns = dict(entry.columns)
    if set(columns) != set(mapping):
        raise ValueError(
            entry.source_id
            + " registry fields: "
            + ",".join(sorted(set(columns) ^ set(mapping)))
        )
    for row in rows:
        if set(row) != set(mapping):
            raise ValueError(
                entry.source_id
                + " source fields: "
                + ",".join(sorted(set(row) ^ set(mapping)))
            )
        for field, kind in columns.items():
            value = row[field]
            if value is None and field in NULLABLE.get(entry.source_id, ()):
                continue
            valid = {
                "string": isinstance(value, str),
                "integer": type(value) is int,
                "number": type(value) in (int, Decimal),
            }
            if not valid[kind]:
                raise ValueError(entry.source_id + " field type: " + field)
            if (
                entry.source_id in {"lic_cancelled", "lic_issued"}
                and field == "year"
                and not (entry.source_id == "lic_cancelled" and value == "")
            ):
                if (
                    not isinstance(value, str)
                    or re.fullmatch(r"[0-9]{4}", value) is None
                ):
                    raise ValueError(entry.source_id + " year: four digits required")
    return [dict(row) for row in rows]


MONTHS = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)
# L-2714 item 2, as amended by L-2715 item 2: the publisher's base is 2018
# through the June 2026 release. A later period is price_index_base_unconfirmed.
PRICE_INDEX_BASE_PERIOD = "2018"
PRICE_INDEX_BASE_LAST_MONTH = "2026-06"
CPI_MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)
MONTH_FIELDS = {
    "transit_monthly": "month",
    "cus_imp_2025": "month",
    "cus_imp_2019": "lshhr_month",
    "lic_cancelled": "month",
    "lic_issued": "month",
    "cpi_group": "month",
}


def source_period(source: str, year: object, month: object) -> str | None:
    """Source-specific forms confirmed by ruling L-203, R1; no guessed dates."""
    if source == "lic_cancelled" and (year in (None, "") or month is None):
        if year not in (None, "") and re.fullmatch(r"[0-9]{4}", str(year)) is None:
            raise ValueError("lic_cancelled year: four digits required")
        if month is not None and (
            type(month) is not int or not 1 <= int(str(month)) <= 12
        ):
            raise ValueError("lic_cancelled month: integer month required")
        return None
    if re.fullmatch(r"[0-9]{4}", str(year)) is None:
        raise ValueError(source + " year: four digits required")
    field = MONTH_FIELDS[source]
    if source == "cpi_group":
        if month not in CPI_MONTHS:
            raise ValueError(source + " " + field + ": English month label required")
        number = CPI_MONTHS.index(str(month)) + 1
    elif source == "transit_monthly":
        if month not in MONTHS:
            raise ValueError(source + " " + field + ": English month name required")
        number = MONTHS.index(str(month)) + 1
    elif source == "cus_imp_2019":
        if (
            type(month) not in (int, Decimal)
            or not Decimal(str(month)).is_finite()
            or Decimal(str(month)) != Decimal(str(month)).to_integral_value()
        ):
            raise ValueError(source + " " + field + ": zero fraction required")
        number = int(Decimal(str(month)))
    else:
        if type(month) is not int:
            raise ValueError(source + " " + field + ": integer required")
        number = int(str(month))
    if not 1 <= number <= 12:
        raise ValueError(source + " " + field + ": outside month range")
    return f"{year}-{number:02}"


@dataclass(frozen=True)
class Municipality:
    """S2-T02 boundary-frame input: official code and exact adm1_name1 text."""

    code: str
    name_ar: str


def country_crosswalk(*, aliases: Path | None = None) -> dict[str, str | None]:
    """ISO reference plus explicit source aliases; unmatched names stay null."""
    root = Path(__file__).resolve().parents[4] / "publicdata/review"
    with (root / "country_iso3.csv").open(newline="", encoding="utf-8") as stream:
        countries: dict[str, str | None] = {
            row["name_en"]: row["iso3"] for row in csv.DictReader(stream)
        }
    codes = set(countries.values())
    alias_path = root / "country_aliases.csv" if aliases is None else aliases
    with alias_path.open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            if not row["iso3"]:
                if row.get("reason") not in {
                    "ambiguous",
                    "no_code_in_reference",
                    "not_a_country",
                    "part_of_a_country",
                }:
                    raise ValueError("country alias: invalid unattributed reason")
            elif row["iso3"] not in codes:
                raise ValueError("country alias: absent reference code")
            if row["name_en"] in countries:
                raise ValueError("country alias: repeated country name")
            countries[row["name_en"]] = row["iso3"] or None
    return countries


def customs_code(source: str, value: object) -> str | None:
    """Restore only the explicitly authorised dropped leading zero (R2)."""
    field = "hs8" if source == "cus_imp_2019" else "harmonized_system_code"
    text = str(value)
    if source == "cus_imp_2019":
        if not isinstance(value, str) or re.fullmatch(r"[0-9]{8}", text) is None:
            raise ValueError(
                source + " " + field + ": expected eight digits; lengths require review"
            )
        return text
    if type(value) is not int or re.fullmatch(r"[0-9]+", text) is None:
        raise ValueError(source + " " + field + ": integer code required")
    if len(text) == 1:
        return None
    if len(text) not in (11, 12):
        raise ValueError(source + " " + field + ": unexpected code length")
    return text.zfill(12)


# B13 (plan r3 section 3): the one closed tuple of series refusal words. The
# word travels on the exception; no line or record ever reads its text or type.
SERIES_REFUSALS = (
    "municipality_frame_not_supplied",
    "unmapped_municipality_spelling",
    "municipality_names_refused",
    "selected_input_refused",
)
# The committed review folder that holds municipality_names.csv (S2-T02).
MUNICIPALITY_NAMES_REVIEW = Path(__file__).resolve().parents[4] / "publicdata/review"


class SeriesRefused(ValueError):
    """A refusal of the series build carrying one word of SERIES_REFUSALS."""

    def __init__(self, word: str, message: str) -> None:
        if word not in SERIES_REFUSALS:
            raise ValueError("series_refusal_unknown")
        self.word = word
        super().__init__(message)


def _bind(names: dict[str, str], name: str, code: str) -> None:
    if names.get(name, code) != code:
        raise SeriesRefused(
            "municipality_names_refused", "municipality names: one name, two codes"
        )
    names[name] = code


def municipality_names(frame: Sequence[Municipality]) -> dict[str, str]:
    """Frame names, then the reviewed spellings of the names file.

    Keys are compared after ``normalise_name`` (whitespace only). The reviewed
    spellings are read by ``load_municipality_names`` with the names file's own
    codes; a spelling counts only for a code of this frame (the check of the
    file's codes against the built frame stays in ``frame/live.py``).
    """
    from eii_custodian.publicdata.frame.checks import FrameError
    from eii_custodian.publicdata.frame.crosswalk import (
        load_municipality_names,
        normalise_name,
        read_csv,
    )

    names: dict[str, str] = {}
    for item in frame:
        _bind(names, normalise_name(item.name_ar), item.code)
    codes = {item.code for item in frame}
    folder = MUNICIPALITY_NAMES_REVIEW
    try:
        csv_rows = read_csv(folder / "municipality_names.csv")
        own = {row["municipality_code"] for row in csv_rows}
        reviewed = load_municipality_names(folder, own)
    except (FrameError, OSError, KeyError, ValueError, csv.Error):
        # PO-S2-101: the closed word only; an OSError's path never rides along.
        word = "municipality_names_refused"
        raise SeriesRefused(word, word) from None
    for row in reviewed:
        if row["municipality_code"] in codes:
            _bind(names, row["name"], row["municipality_code"])
    return names
