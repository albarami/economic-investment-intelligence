"""Hash-first handed homes inputs; reviewed meanings stay separate from counts."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import tempfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb
from shapely import from_wkb
from shapely.geometry import Point
from shapely.strtree import STRtree

import h3
from eii_custodian.publicdata.frame.checks import FrameError
from eii_custodian.publicdata.frame.layers import COUNTS, layer_rows
from eii_custodian.publicdata.review.cache_fixture import read_parquet
from eii_custodian.worldgen.employment.inputs import WorldRefusal

GATHERING_FIELDS = COUNTS["census_zone_lab"]
OCCUPATION_COLUMNS = {
    "1": "Legislators_Senior_Officials_An",
    "2": "Professionals",
    "3": "Technicians_And_Associate_Profe",
    "4": "Clerks",
    "5": "Service_Workers_And_Shop_And_Ma",
    "6": "Skilled_Agricultural_And_Fisher",
    "7": "Craft_And_Related_Trades_Worker",
    "8": "Plant_And_Machine_Operators_And",
    "9": "Elementary_Occupations",
}
MAPPING_COLUMNS = (
    "size",
    "source_field",
    "unit",
    "disjoint",
    "basis",
    "evidence",
    "proposed_by",
    "read_by",
    "read_on",
)
LAND_COLUMNS = (
    "source_layer",
    "zoning_code",
    "published_designation",
    "designation_source",
    "class",
    "proposed_by",
    "read_by",
    "read_on",
)
PRICE_COLUMNS = frozenset(
    {
        "district_key",
        "municipality_code",
        "period",
        "property_type",
        "deal_count",
        "median_price_per_m2",
        "as_of",
    }
)
LAND_CLASSES = frozenset({"eligible", "not_eligible", "unclassified"})
LAND_LAYERS = frozenset({"Zoning", "Khor_Wakra_Zoning"})


@dataclass(frozen=True)
class Prices:
    calculated_median_price_per_m2: Mapping[str, Decimal]
    missing_district_count: int
    period: str
    property_type: str
    sha256: str


@dataclass(frozen=True)
class Gatherings:
    counts: Mapping[str, Mapping[str, int | None]]
    one_empty_count: int
    both_empty_count: int
    absent_zone_count: int
    sha256: str


@dataclass(frozen=True)
class Occupations:
    counts: Mapping[str, Mapping[str, int | None]] = field(repr=False)
    empty_count: int
    absent_zone_count: int
    sha256: str


@dataclass(frozen=True)
class GatheringMapping:
    source_fields: Mapping[str, str]
    rows: tuple[dict[str, str], ...] = field(repr=False)
    sha256: str


@dataclass(frozen=True)
class LandUse:
    classes: Mapping[tuple[str, str], str]
    rows: tuple[dict[str, str], ...] = field(repr=False)
    sha256: str


@dataclass(frozen=True)
class EligibleCells:
    by_zone: Mapping[str, tuple[int, ...]]
    unclassified_count: int
    uncovered_count: int
    not_eligible_count: int


def _body(path: Path, expected: str, missing: str, changed: str) -> bytes:
    try:
        body = path.read_bytes()
    except OSError:
        raise WorldRefusal(missing) from None
    if hashlib.sha256(body).hexdigest() != expected:
        raise WorldRefusal(changed)
    return body


def _csv(
    body: bytes, columns: tuple[str, ...], code: str
) -> tuple[dict[str, str], ...]:
    try:
        reader = csv.reader(io.StringIO(body.decode("utf-8")), strict=True)
        header = next(reader)
        if len(header) != len(columns) or set(header) != set(columns):
            raise WorldRefusal(code)
        rows = []
        for values in reader:
            if len(values) != len(header):
                raise WorldRefusal(code)
            row = dict(zip(header, values, strict=True))
            if any(
                not value if key == "zoning_code" else not value.strip()
                for key, value in row.items()
            ):
                raise WorldRefusal(code)
            rows.append(row)
        return tuple(rows)
    except (ValueError, csv.Error, StopIteration):
        raise WorldRefusal(code) from None


def read_prices(
    path: Path,
    expected_sha256: str,
    districts: Iterable[str],
    period: str,
    property_type: str,
) -> Prices:
    """Select the handed period/type only; this project's median is calculated."""
    body = _body(path, expected_sha256, "homes_prices_missing", "homes_prices_hash")
    try:
        rows = _price_rows(body)
    except (ValueError, OSError, duckdb.Error):
        raise WorldRefusal("homes_prices_shape") from None
    wanted = set(districts)
    seen: set[tuple[str, str, str]] = set()
    prices: dict[str, Decimal] = {}
    for row in rows:
        if set(row) != PRICE_COLUMNS:
            raise WorldRefusal("homes_prices_shape")
        key = (row["district_key"], row["period"], row["property_type"])
        if any(not isinstance(value, str) or not value for value in key) or key in seen:
            raise WorldRefusal("homes_prices_shape")
        seen.add(key)
        deals, median = row["deal_count"], row["median_price_per_m2"]
        if type(deals) is not int or deals < 0:
            raise WorldRefusal("homes_prices_shape")
        if (median is None) != (deals == 0):
            raise WorldRefusal("homes_prices_shape")
        if median is not None and (
            not isinstance(median, Decimal) or not median.is_finite() or median <= 0
        ):
            raise WorldRefusal("homes_prices_shape")
        if (
            key[0] in wanted
            and key[1:] == (period, property_type)
            and median is not None
        ):
            prices[key[0]] = median
    return Prices(
        dict(sorted(prices.items())),
        len(wanted - prices.keys()),
        period,
        property_type,
        expected_sha256,
    )


def _price_rows(body: bytes) -> tuple[dict[str, Any], ...]:
    rows = read_parquet(body)
    if not rows:
        # The shared row reader drops the column names of an empty table.
        # Inspect only a copy of the same admitted bytes, never reread the input.
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "prices.parquet"
            path.write_bytes(body)
            with duckdb.connect() as connection:
                columns = connection.read_parquet(str(path)).columns
        if set(columns) != PRICE_COLUMNS:
            raise WorldRefusal("homes_prices_shape")
    return rows


def read_gatherings(
    path: Path, expected_sha256: str, zones: Iterable[str]
) -> Gatherings:
    body = _body(
        path, expected_sha256, "homes_gatherings_missing", "homes_gatherings_hash"
    )
    try:
        rows = layer_rows("census_zone_lab", json.loads(body))
    except (ValueError, TypeError, KeyError, FrameError):
        raise WorldRefusal("homes_gatherings_shape") from None
    wanted = set(zones)
    counts: dict[str, dict[str, int | None]] = {}
    one_empty = both_empty = 0
    for row in rows:
        zone = str(row["ZONE_NO"])
        if zone in counts:
            raise WorldRefusal("homes_gatherings_shape")
        if zone not in wanted:
            raise WorldRefusal("homes_gatherings_zone")
        values = {field: row[field] for field in GATHERING_FIELDS}
        if any(value is not None and value < 0 for value in values.values()):
            raise WorldRefusal("homes_gatherings_mapping")
        empty = sum(value is None for value in values.values())
        one_empty += int(empty == 1)
        both_empty += int(empty == len(GATHERING_FIELDS))
        counts[zone] = values
    return Gatherings(
        dict(sorted(counts.items())),
        one_empty,
        both_empty,
        len(wanted - counts.keys()),
        expected_sha256,
    )


def employed_total(counts: Iterable[int | None]) -> int | None:
    """The count of persons without a group: the nine employed ones, or none."""
    total = 0
    for count in counts:
        if count is None:
            return None
        total += count
    return total


def read_occupations(
    path: Path, expected_sha256: str, zones: Iterable[str]
) -> Occupations:
    """Read the nine employed counts; unmapped assumes their complete sum.

    A missing count has no weight. The published ``Other`` column never enters
    the unmapped weight of this build.
    """
    body = _body(
        path,
        expected_sha256,
        "homes_occupation_missing",
        "homes_occupation_hash",
    )
    try:
        rows = layer_rows("census_zone_occ", json.loads(body))
    except (ValueError, TypeError, KeyError, FrameError):
        raise WorldRefusal("homes_occupation_shape") from None
    wanted = set(zones)
    counts: dict[str, dict[str, int | None]] = {}
    empty_count = 0
    for row in rows:
        zone = str(row["ZONE_NO"])
        if zone in counts:
            raise WorldRefusal("homes_occupation_shape")
        if zone not in wanted:
            raise WorldRefusal("homes_occupation_zone")
        values = {group: row[column] for group, column in OCCUPATION_COLUMNS.items()}
        if any(
            row[column] is not None and row[column] < 0
            for column in COUNTS["census_zone_occ"]
        ):
            raise WorldRefusal("homes_occupation_shape")
        empty_count += sum(value is None for value in values.values())
        values["unmapped"] = employed_total(values.values())
        counts[zone] = values
    return Occupations(
        {zone: counts[zone] for zone in sorted(counts)},
        empty_count,
        len(wanted - counts.keys()),
        expected_sha256,
    )


def read_gathering_mapping(path: Path, expected_sha256: str) -> GatheringMapping:
    code = "homes_gatherings_mapping"
    rows = _csv(_body(path, expected_sha256, code, code), MAPPING_COLUMNS, code)
    if len(rows) != len(GATHERING_FIELDS) or {row["size"] for row in rows} != {
        "small",
        "large",
    }:
        raise WorldRefusal(code)
    if {row["source_field"] for row in rows} != set(GATHERING_FIELDS):
        raise WorldRefusal(code)
    for row in rows:
        if row["unit"] != "gatherings":
            raise WorldRefusal(code)
        if row["disjoint"] != "yes":
            raise WorldRefusal(code)
        if row["basis"] not in {"published", "inference"}:
            raise WorldRefusal(code)
        if row["proposed_by"] == row["read_by"]:
            raise WorldRefusal(code)
    return GatheringMapping(
        {row["size"]: row["source_field"] for row in rows},
        tuple(sorted(rows, key=lambda row: row["size"], reverse=True)),
        expected_sha256,
    )


def gathering_sizes(
    gatherings: Gatherings,
    mapping: GatheringMapping,
) -> dict[str, tuple[int | None, int | None]]:
    """Size meanings come exclusively from the reviewed mapping, not field spelling."""
    return {
        zone: (row[mapping.source_fields["small"]], row[mapping.source_fields["large"]])
        for zone, row in sorted(gatherings.counts.items())
    }


def read_land_use(path: Path, expected_sha256: str) -> LandUse:
    body = _body(path, expected_sha256, "homes_land_use_missing", "homes_land_use_hash")
    rows = _csv(body, LAND_COLUMNS, "homes_land_use_shape")
    classes: dict[tuple[str, str], str] = {}
    for row in rows:
        key = (row["source_layer"], row["zoning_code"])
        if key in classes:
            raise WorldRefusal("homes_land_use_shape")
        if row["source_layer"] not in LAND_LAYERS or row["class"] not in LAND_CLASSES:
            raise WorldRefusal("homes_land_use_shape")
        if row["proposed_by"] == row["read_by"]:
            raise WorldRefusal("homes_land_use_shape")
        classes[key] = row["class"]
    return LandUse(
        classes,
        tuple(sorted(rows, key=lambda row: (row["source_layer"], row["zoning_code"]))),
        expected_sha256,
    )


def eligible_cells(
    cells: Mapping[int, str],
    areas: Iterable[tuple[str, str, bytes]],
    land_use: LandUse,
) -> EligibleCells:
    """Use an STRtree for centre coverage; agreeing overlaps count once."""
    polygons, classes = [], []
    for layer, code, outline in areas:
        if (layer, code) not in land_use.classes:
            raise WorldRefusal("homes_land_use_unknown")
        polygons.append(from_wkb(outline))
        classes.append(land_use.classes[(layer, code)])
    tree = STRtree(polygons)
    by_zone: dict[str, list[int]] = {zone: [] for zone in sorted(set(cells.values()))}
    unclassified = uncovered = not_eligible = 0
    for cell, zone in sorted(cells.items()):
        lat, lon = h3.cell_to_latlng(h3.int_to_str(cell))
        centre = Point(lon, lat)
        matched = {
            classes[index]
            for index in tree.query(centre)
            if polygons[index].covers(centre)
        }
        if len(matched) > 1:
            raise WorldRefusal("homes_land_use_conflict")
        if not matched:
            uncovered += 1
        elif "eligible" in matched:
            by_zone[zone].append(cell)
        elif "unclassified" in matched:
            unclassified += 1
        else:
            not_eligible += 1
    return EligibleCells(
        {zone: tuple(values) for zone, values in by_zone.items()},
        unclassified,
        uncovered,
        not_eligible,
    )
