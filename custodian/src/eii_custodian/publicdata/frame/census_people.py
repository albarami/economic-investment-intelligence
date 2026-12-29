"""Census-night people by municipality, year and household type.

The two source splits are summed before a row is kept. Repeated years are
compared cell by cell before that sum. The table never carries a split.
"""

import math
from collections import defaultdict
from collections.abc import Container
from decimal import Decimal
from pathlib import Path
from typing import Any

from eii_custodian.publicdata.fetch.registry import Entry

from .checks import FrameError
from .crosswalk import municipality_keys

TABLE = "pub_census_night_people"
UNIT = "persons"
SOURCE = "census_hh_type_2020"
HOUSEHOLD_TYPES = ("households", "labour_camps", "public_housing")
LOADED_YEARS = ("2015", "2020")
UNEXPLAINED_YEAR = "2014"
REPEATED_YEARS = {
    "2016": "2015",
    "2017": "2015",
    "2018": "2015",
    "2019": "2015",
    "2021": "2020",
    "2022": "2020",
    "2023": "2020",
}
TYPE_MAP = {
    ("Households", "أسر"): "households",
    ("Labor Camps", "تجمعات عمالية"): "labour_camps",
    ("Public Housing", "مساكن عامة"): "public_housing",
}
# Closed English labels of the source split; Arabic twins stay paired, unnamed.
SPLIT_LABELS = frozenset({"Females", "Males"})
FIELDS = {
    "year": str,
    "place_of_residency_on_census_night": str,
    "mkn_ltwjd_lyl_lt_dd": str,
    "type_of_household": str,
    "nw_lsr": str,
    "gender": str,
    "lnw": str,
}
PLACE_FIELDS = (
    "place_of_residency_on_census_night",
    "mkn_ltwjd_lyl_lt_dd",
)
ZONE_NO_PEOPLE = ("census_zone_hh", "census_zone_lab")
ROW_SHAPE = f"{SOURCE}: row shape refused"


def _year(value: str) -> str:
    if value in LOADED_YEARS or value == UNEXPLAINED_YEAR or value in REPEATED_YEARS:
        return value
    raise FrameError(f"{SOURCE}: year {value} refused")


def _household(english: str, arabic: str) -> str:
    closed = TYPE_MAP.get((english, arabic))
    if closed is None:
        raise FrameError(f"{SOURCE}: household type refused")
    return closed


def _split(english: str, arabic: str) -> str:
    if english not in SPLIT_LABELS or not arabic:
        raise FrameError(f"{SOURCE}: split refused")
    return english


def count_of(value: Any) -> int:
    """A finite whole count that is not negative, as int or a whole Decimal."""
    if value is None or value == "":
        raise FrameError(f"{SOURCE}: empty value")
    if type(value) is bool:
        raise FrameError(f"{SOURCE}: truth value")
    if type(value) is str:
        raise FrameError(f"{SOURCE}: text value")
    if type(value) is float:
        if not math.isfinite(value):
            raise FrameError(f"{SOURCE}: not finite")
        raise FrameError(f"{SOURCE}: fraction of a person")
    if type(value) is Decimal:
        if not value.is_finite():
            raise FrameError(f"{SOURCE}: not finite")
        if value != value.to_integral_value():
            raise FrameError(f"{SOURCE}: fraction of a person")
        try:
            value = int(value)
        except (OverflowError, ValueError):
            raise FrameError(f"{SOURCE}: not finite") from None
    if type(value) is not int:
        raise FrameError(f"{SOURCE}: text value")
    if value < 0:
        raise FrameError(f"{SOURCE}: negative value")
    return value


def _count(value: Any) -> int:
    return count_of(value)


def _checked_rows(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    checked = []
    for record in records:
        if not isinstance(record, dict):
            raise FrameError(ROW_SHAPE)
        missing = (FIELDS.keys() | {"value"}) - record.keys()
        unknown = record.keys() - (FIELDS.keys() | {"value"})
        if missing or unknown:
            raise FrameError(ROW_SHAPE)
        for name, kind in FIELDS.items():
            if type(record[name]) is not kind:
                raise FrameError(ROW_SHAPE)
        year = _year(record["year"])
        closed = _household(record["type_of_household"], record["nw_lsr"])
        split = _split(record["gender"], record["lnw"])
        checked.append(
            {
                "year": year,
                "place_en": record["place_of_residency_on_census_night"],
                "place_ar": record["mkn_ltwjd_lyl_lt_dd"],
                "household_type": closed,
                "split": split,
                "split_ar": record["lnw"],
                "value": _count(record["value"]),
            }
        )
    return checked


def _pair_arabic(rows: list[dict[str, Any]]) -> None:
    english_to_arabic: dict[str, str] = {}
    arabic_to_english: dict[str, str] = {}
    for row in rows:
        english, arabic = row["split"], row["split_ar"]
        if english in english_to_arabic and english_to_arabic[english] != arabic:
            raise FrameError(f"{SOURCE}: split refused")
        if arabic in arabic_to_english and arabic_to_english[arabic] != english:
            raise FrameError(f"{SOURCE}: split refused")
        english_to_arabic[english] = arabic
        arabic_to_english[arabic] = english
    if set(english_to_arabic) != SPLIT_LABELS:
        raise FrameError(f"{SOURCE}: split refused")


def _cells(
    rows: list[dict[str, Any]],
) -> dict[tuple[str, str, str, str], int]:
    cells: dict[tuple[str, str, str, str], int] = {}
    for row in rows:
        key = (
            row["year"],
            row["municipality_code"],
            row["household_type"],
            row["split"],
        )
        if key in cells:
            raise FrameError(f"{SOURCE}: repeated split cell")
        cells[key] = row["value"]
    return cells


def _require_both_splits(
    cells: dict[tuple[str, str, str, str], int], year: str
) -> None:
    places_types = {
        (place, kind) for found, place, kind, _split in cells if found == year
    }
    for place, kind in places_types:
        present = {
            split
            for found, found_place, found_kind, split in cells
            if found == year and found_place == place and found_kind == kind
        }
        if present != SPLIT_LABELS:
            raise FrameError(f"{SOURCE}: split refused")


def _compare_repeat(
    cells: dict[tuple[str, str, str, str], int], year: str, earlier: str
) -> None:
    current = {
        (place, kind, split): value
        for (found, place, kind, split), value in cells.items()
        if found == year
    }
    previous = {
        (place, kind, split): value
        for (found, place, kind, split), value in cells.items()
        if found == earlier
    }
    if current != previous:
        raise FrameError(f"{SOURCE}: year {year} refused")


def _complete_year(
    cells: dict[tuple[str, str, str, str], int], places: set[str], year: str
) -> None:
    _require_both_splits(cells, year)
    for place in places:
        for kind in HOUSEHOLD_TYPES:
            for split in SPLIT_LABELS:
                if (year, place, kind, split) not in cells:
                    raise FrameError(f"{SOURCE}: missing cell")


def _complete_loaded(
    cells: dict[tuple[str, str, str, str], int], places: set[str]
) -> None:
    for year in LOADED_YEARS:
        _complete_year(cells, places, year)


def people_rows(
    entry: Entry,
    records: list[dict[str, Any]],
    names: list[dict[str, str]],
    retrieved: str,
    report_file: Path | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Read invented or cached census-night rows into the Public table."""
    if entry.skip_reason or TABLE not in entry.release_tables:
        raise FrameError(f"{SOURCE}: invalid release source for {TABLE}")
    if not retrieved:
        raise FrameError(f"{SOURCE}: missing retrieval date")
    if not isinstance(records, list):
        raise FrameError(f"{SOURCE}: expected list")
    checked = _checked_rows(records)
    _pair_arabic(checked)
    keys = municipality_keys(SOURCE, records, PLACE_FIELDS, names, report_file)
    for row, municipality_code in zip(checked, keys, strict=True):
        row["municipality_code"] = municipality_code
    cells = _cells(checked)
    years = {row["year"] for row in checked}
    report: list[str] = []
    places = {row["municipality_code"] for row in checked}
    if places != {name["municipality_code"] for name in names}:
        raise FrameError(f"{SOURCE}: missing cell")
    _complete_loaded(cells, places)
    if UNEXPLAINED_YEAR not in years:
        raise FrameError(f"{SOURCE}: year {UNEXPLAINED_YEAR} refused")
    _complete_year(cells, places, UNEXPLAINED_YEAR)
    report.append(f"{SOURCE}: {UNEXPLAINED_YEAR} year not explained by the source")
    for year, earlier in REPEATED_YEARS.items():
        if year not in years:
            raise FrameError(f"{SOURCE}: year {year} refused")
        _require_both_splits(cells, year)
        _compare_repeat(cells, year, earlier)
        report.append(f"{SOURCE}: {year} repeats an earlier year")
    summed: dict[tuple[str, str, str], int] = defaultdict(int)
    seen_keys: set[tuple[str, str, str]] = set()
    for year in LOADED_YEARS:
        if year not in years:
            raise FrameError(f"{SOURCE}: missing cell")
        for code in places:
            for kind in HOUSEHOLD_TYPES:
                total = 0
                for split in SPLIT_LABELS:
                    total += cells[(year, code, kind, split)]
                key = (code, year, kind)
                if key in seen_keys:
                    raise FrameError(f"{SOURCE}: repeated cell")
                seen_keys.add(key)
                summed[key] = total
    rows = [
        {
            "municipality_code": code,
            "period": year,
            "household_type": kind,
            "value": Decimal(value),
            "unit": UNIT,
            "source_id": SOURCE,
        }
        for (code, year, kind), value in sorted(summed.items())
    ]
    return rows, report


def validate_people_table(
    tables: dict[str, list[dict[str, Any]]], known: set[str]
) -> None:
    if TABLE not in tables:
        raise FrameError(f"{TABLE}: missing table")
    fields_needed = {
        "municipality_code",
        "period",
        "household_type",
        "value",
        "unit",
        "source_id",
    }
    seen: set[tuple[str, str, str]] = set()
    for row in tables[TABLE]:
        if set(row) != fields_needed:
            raise FrameError(f"{TABLE}: census night columns")
        if row["household_type"] not in HOUSEHOLD_TYPES:
            raise FrameError(f"{TABLE}: household type refused")
        if row["unit"] != UNIT:
            raise FrameError(f"{TABLE}: unit")
        if row["period"] not in LOADED_YEARS:
            raise FrameError(f"{TABLE}: year")
        key = (row["municipality_code"], row["period"], row["household_type"])
        if key in seen:
            raise FrameError(f"{TABLE}: repeated cell")
        seen.add(key)
        if row["municipality_code"] not in known:
            raise FrameError(f"{TABLE}: unknown geography key")
        if row["source_id"] != SOURCE:
            raise FrameError(f"{TABLE}: source")


def zone_people_report(read: Container[str]) -> list[str]:
    """One sentence for each zone source that was read; none for one that was not."""
    return [
        f"{source}: gives no table of people; unit not stated"
        for source in ZONE_NO_PEOPLE
        if source in read
    ]
