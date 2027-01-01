"""A seeded public_only fixture built by the release writer."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest import mock
from urllib.parse import quote

from eii_core.calc.public_series import C2_CALENDAR, bulk_months
from eii_core.manifest import CATALOGUE, ColumnSpec, by_name
from eii_core.source_chain import SOURCE_KEYS
from eii_custodian.release import public_only
from eii_custodian.release.public_only import TableWrite, write_public_only

SEED = 15
RECONCILED_PUBLIC_TABLES = (
    "pub_completions_ext",
    "pub_coverage_ext",
    "pub_fdi_stats",
    "pub_hotel_ext",
    "pub_jobseekers",
    "pub_price_ext",
    "pub_survey_ext",
    "pub_talent_ext",
    "pub_trade_ext",
    "pub_utilities_ext",
    "pub_investqa_page",
    "pub_comtrade_trade",
    "pub_baci_trade",
    "pub_baci_country",
    "pub_baci_product",
    "pub_gravity_bilateral",
    "pub_gravity_country",
    "pub_atlas_country_product_year",
    "pub_atlas_country_partner_product_year",
    "pub_atlas_cpy_country",
    "pub_atlas_cpy_product",
    "pub_atlas_cppy_country",
    "pub_atlas_cppy_product",
    "pub_wdi_benchmark",
    "pub_unctad_fdi_benchmark",
    "pub_weo_benchmark",
    "pub_ilostat_benchmark",
)
MARKER = "INVENTED-"
SOURCE_ID = "src-invented"
# The page names a municipality only by a code of the published list.
MUNICIPALITY_CODE = "1"
SOURCE_SHA = "ab" * 32
SOURCE_TITLE = f"{MARKER}dataset"
SOURCE_PUBLISHER = f"{MARKER}publisher"
SOURCE_URL = "https://invented.invalid/page"
SOURCE_LICENCE = f"{MARKER}licence"
SOURCE_BASIS = f"{MARKER}basis"
SOURCE_RETRIEVED = "2026-01-02"
SOURCE_TERMS_WORDS = "INVENTED terms of this receipt"
SOURCE_TERMS_READ_ON = "2026-04-05"
LINEAGE_TRANSFORM = "invented.module.hold@v1"
# Invented wage value (decimal(33,17)): sixteen digits before the point and
# seventeen after, so a store that keeps only six places differs from it.
WAGE_TABLE = "pub_wage_table"
# The two publications of the pay table, by the names the release registers
# them under: pay by occupation, which the rows of the cards release carry, and
# pay by activity. Their publisher, title, address and figures are invented.
PAY_SOURCE = "wage_occ"
PAY_OTHER_SOURCE = "wage_act"
# The size table of hotels and restaurants, by the name the release registers
# its publication under. Its publisher, title, address and figures are invented.
SIZE_TABLE = "pub_establishment_size"
SIZE_SOURCE = "sec_hr_size"
# The table of monthly public transport users and its one publication, by the
# name the release registers it under. Every figure of it here is invented.
TRANSIT_TABLE = "pub_transit_monthly"
TRANSIT_SOURCE = "transit_monthly"
TRANSIT_MODES = (("bus", 1000, 10), ("metro", 5000, 100), ("tram", 200, 1))
# The nine groups of the published occupation table, for the cards release.
PAY_GROUPS = (
    "Clerks",
    "Craft and Related Trades Workers",
    "Elementary Occupations",
    "Legislators, Senior Officials and Managers",
    "Plant and Machine Operators and Assemblers",
    "Professionals",
    "Service Workers and Shop and Market Sales Workers",
    "Skilled Agricultural and Fishery Workers",
    "Technicians and Associate Professionals",
)
# The table of visits has one publication for each kind of venue (visits card).
VISITS_TABLE = "pub_venue_visits"
VISITS_MUSEUM_SOURCE = (
    "visits_museum/visitors-of-museums-and-exhibition-by-month-and-museum"
)
VISITS_HEALTH_SOURCE = "visits_phcc/phcc-patient-visits-by-health-center-and-region"
WAGE_COLUMN = "value"
WAGE_RAW = Decimal("9876543210123456.98765432101234567")
# Document 04 names access_score_grid on the worldpop_qat_2020 registry row, so
# DAT-70 holds the table. Graph tables are not part of this fixture.
HOLD_ACCESS_SCORE_GRID = True
_FRAME_AND_LINEAGE = frozenset(
    {"grid_cell", "district", "source_registry", "fact_lineage"}
)
# Document 03: BACI columns and source chain, Gravity and Atlas columns
# and source chain, and S2-T26 offline benchmark contract. Invented rows only.
_SUPPLEMENTAL_COLUMNS = (
    (
        ("pub_baci_trade",),
        "`source_version`, `hs_revision` string; `year` int; `exporter_code`, `importer_code`, `hs_code`, `value` string; `quantity` string (Y); `value_unit`, `quantity_unit`, `currency`, `valuation_basis`, `quantity_status`, `source_id`, `member_sha256` string",
    ),
    (
        ("pub_baci_country",),
        "`source_version`, `country_code`, `source_id`, `source_name` string; `iso3` string (Y)",
    ),
    (
        ("pub_baci_product",),
        "`source_version`, `hs_revision`, `hs_code`, `source_id`, `source_description` string",
    ),
    (
        ("pub_gravity_bilateral",),
        "`source_version`, `hs_revision`, `hs_detail` string; `year` int; `origin_code`, `destination_code` string; `distance` string (Y); `distance_unit`, `distance_status` string; `gdp_origin` string (Y); `gdp_origin_unit`, `gdp_origin_status` string; `gdp_destination` string (Y); `gdp_destination_unit`, `gdp_destination_status`, `contig`, `common_language`, `colonial_link`, `trade_agreement`, `source_id`, `member_sha256` string",
    ),
    (
        ("pub_gravity_country",),
        "`source_id`, `source_version`, `country_code`, `source_name` string",
    ),
    (
        ("pub_atlas_country_product_year",),
        "`source_version`, `grain` string; `year` int; `country_code`, `product_code`, `measure_key` string; `finished_measure` string (Y); `measure_unit`, `measure_status`, `hs_revision`, `hs_detail`, `source_id`, `member_sha256` string",
    ),
    (
        ("pub_atlas_country_partner_product_year",),
        "`source_version`, `grain` string; `year` int; `reporter_code`, `partner_code`, `product_code`, `measure_key` string; `finished_measure` string (Y); `measure_unit`, `measure_status`, `hs_revision`, `hs_detail`, `source_id`, `member_sha256` string",
    ),
    (
        ("pub_atlas_cpy_country", "pub_atlas_cppy_country"),
        "`source_version`, `grain`, `country_code`, `source_name`, `source_id`, `member_sha256` string",
    ),
    (
        ("pub_atlas_cpy_product", "pub_atlas_cppy_product"),
        "`source_version`, `grain`, `hs_revision`, `product_code`, `source_description`, `source_id`, `member_sha256` string",
    ),
    (
        (
            "pub_wdi_benchmark",
            "pub_unctad_fdi_benchmark",
            "pub_weo_benchmark",
            "pub_ilostat_benchmark",
        ),
        "`source_id`, `source_version`, `country_code`, `indicator_code`, `dimension_key`, `frequency`, `period`, `unit` string; `currency` string (Y); `scale` string; `price_basis` string (Y); `publisher_status` string; `historical_value`, `publisher_estimate_value`, `publisher_forecast_value`, `unclassified_value` string (Y); `value_status`, `source_flags`, `receipt_sha256`, `source_row_key` string",
    ),
)
_CONTRACTS = Path(__file__).resolve().parents[2] / "docs" / "03_DATA_CONTRACTS.md"
_NAME_EXACT = frozenset(
    {
        "attribution",
        "buying_entity",
        "company",
        "fsq_place_id",
        "place_id",
        "publisher",
        "title",
        "title_ar",
        "title_en",
    }
)


def included_names() -> tuple[str, ...]:
    """Catalogue order of the tables this fixture writes."""
    names: list[str] = []
    for table in CATALOGUE:
        if table.manifest_class == "public":
            if table.name == "access_score_grid" and not HOLD_ACCESS_SCORE_GRID:
                continue
            names.append(table.name)
        elif table.name in _FRAME_AND_LINEAGE:
            names.append(table.name)
    return tuple(names)


def missing_public(names: Sequence[str]) -> str | None:
    """The first public catalogue table absent from names."""
    held = set(names)
    for table in CATALOGUE:
        if table.manifest_class != "public":
            continue
        if table.name == "access_score_grid" and not HOLD_ACCESS_SCORE_GRID:
            continue
        if table.name not in held:
            return table.name
    return None


def forbidden_name(names: Sequence[str]) -> str | None:
    """A protected, simulated or privacy-written table in names."""
    for name in names:
        table = by_name(name)
        if table is None:
            continue
        if (
            table.manifest_class in {"protected", "simulated"}
            or table.writer == "privacy"
        ):
            return name
    return None


def unmarked_name(tables: Sequence[TableWrite]) -> str | None:
    """A name-like value that does not start with the invented marker."""
    for table in tables:
        for row in table.rows:
            for column in table.columns:
                if not _name_like(column.name):
                    continue
                value = row[column.name]
                if type(value) is str and not value.startswith(MARKER):
                    return value
    return None


def unknown_source(tables: Sequence[TableWrite]) -> str | None:
    """A source_id that is not a source_registry row."""
    registered: set[object] = set()
    for table in tables:
        if table.name == "source_registry":
            registered.update(row["source_id"] for row in table.rows)
    for table in tables:
        for row in table.rows:
            if "source_id" not in row:
                continue
            if row["source_id"] not in registered:
                value = row["source_id"]
                return value if type(value) is str else "unknown"
    return None


def fixture_tables() -> tuple[TableWrite, ...]:
    """Every fixture table, with invented rows."""
    parsed = _column_index()
    tables: list[TableWrite] = []
    for name in included_names():
        columns = list(parsed[name])
        catalogue = by_name(name)
        if (
            catalogue is not None
            and catalogue.manifest_class == "public"
            and all(column.name != "source_id" for column in columns)
        ):
            columns.append(ColumnSpec("source_id", "string", False))
        if name == "pub_property_quarter":
            columns = [
                ColumnSpec(
                    column.name,
                    column.logical_type,
                    True
                    if column.name in {"land_deal_count", "price_basis"}
                    else column.nullable,
                    column.geometry_type,
                    column.srid,
                )
                for column in columns
            ]
        rows = _rows(name, tuple(columns))
        tables.append(TableWrite(name, tuple(columns), rows))
    return tuple(tables)


def flagged_cancellations(
    rows: Sequence[Mapping[str, object]],
) -> tuple[dict[str, object], ...]:
    """Cancelled-licence rows whose flags the core computes from these rows.

    A placeholder period of a generic invented row becomes a real month.
    """
    dated = [
        {**row, "period": row["period"] if row["period"] in C2_CALENDAR else "2024-09"}
        for row in rows
    ]
    months: dict[str, Decimal] = {}
    for row in dated:
        month = str(row["period"])
        count = Decimal(str(row["cancelled_count"]))
        months[month] = months.get(month, Decimal(0)) + count
    flagged = bulk_months(months)
    return tuple({**row, "bulk_month": row["period"] in flagged} for row in dated)


def release_ready(tables: Sequence[TableWrite]) -> tuple[TableWrite, ...]:
    """The same tables, with the cancelled-licence rows a release build accepts."""
    return tuple(
        TableWrite(table.name, table.columns, flagged_cancellations(table.rows))
        if table.name == "pub_licence_cancelled"
        else table
        for table in tables
    )


def _opening_map(table: TableWrite) -> TableWrite:
    """The generic fixture's coincident points lie outside the invented tile.

    Each named point holds an invented Arabic name beside its English one,
    except one centre, whose row publishes none. The line publishes none.
    The ten invented districts keep their price outlines apart, so that a
    press on the land meets the outline of district a alone.
    """
    if table.name == SIZE_TABLE:
        # Only the opening uses the restaurant choice of the closed page.
        return TableWrite(
            table.name,
            table.columns,
            tuple({**row, "activity_key": "561"} for row in table.rows),
        )
    if table.name == "pub_census_zone":
        # The unit that the build writes; a press on the map reads the residents.
        return TableWrite(
            table.name,
            table.columns,
            tuple({**row, "unit": "persons"} for row in table.rows),
        )
    if table.name == "pub_land_price":
        # The generic row of ``fixture_tables`` names none of the ten districts.
        return TableWrite(
            table.name,
            table.columns,
            tuple(
                {**row, "geometry": _land_price_outline(str(row["district_key"]))}
                if str(row["district_key"])[-1] in _LAND_PRICE_DISTRICTS
                else row
                for row in table.rows
            ),
        )
    if table.name not in {"pub_health_centre", "pub_rail_plan"}:
        return table
    from shapely.geometry import Point, shape

    row = dict(table.rows[0])
    if table.name == "pub_health_centre":
        row.update(
            feature_kind="centre",
            name_en="INVENTED-Aster",
            name_ar="مركز مخترع",
            geometry=Point(0.015, -0.009).wkb,
        )
        alone = {
            **row,
            "feature_key": "fea-bcdefabcdefabcdf",
            "name_en": "INVENTED-Birch",
            "name_ar": None,
            "geometry": Point(-0.003, -0.025).wkb,
        }
        return TableWrite(table.name, table.columns, (row, alone))
    row.update(
        feature_kind="planned_station",
        name_en="INVENTED-Orbit",
        name_ar="محطة مخترعة",
        geometry=Point(0.036, 0.009).wkb,
    )
    line = {
        **row,
        "feature_kind": "line",
        "feature_key": "fea-abcdefabcdefabce",
        "name_en": "INVENTED-Arc",
        "name_ar": None,
        "geometry": shape(
            {
                "type": "LineString",
                "coordinates": [
                    (-0.014, 0.025),
                    (0.021, 0.023),
                    (0.036, 0.009),
                    (0.043, -0.018),
                ],
            }
        ).wkb,
    }
    return TableWrite(table.name, table.columns, (row, line))


def build_fixture(
    destination: Path,
    *,
    playbook: bool = False,
    cards: bool = False,
    resolver: bool = False,
    scan_places: bool = False,
    s3_opening: bool = False,
    artefacts: tuple[dict[str, str], ...] = (),
    wage_raw: bool = False,
    point_zones: bool = False,
    change: Callable[[tuple[TableWrite, ...]], tuple[TableWrite, ...]] | None = None,
) -> str:
    """Build the fixture release. Only the S3 opening omits the deferred C37 source.

    ``wage_raw`` gives the one ``pub_wage_table`` row the invented value
    ``WAGE_RAW``, which uses all 17 places of decimal(33,17); every other
    table and every other caller keeps the default rows. ``point_zones`` gives
    the ``cards`` release the zones and the zone chain of ``POINT_ZONES``,
    and the invented centres and planned stations of the point reads.
    ``change`` is given all the tables and returns those that are written.
    """
    resolver = resolver or scan_places or s3_opening
    sources = (
        _cards_sources(scan_places=scan_places, resolver=resolver)
        if cards or resolver
        else _manifest_sources()
    )
    tables = (
        _resolve_tables(scan_places=scan_places)
        if resolver
        else _cards_tables()
        if cards
        else _playbook_tables()
        if playbook
        else fixture_tables()
    )
    if wage_raw:
        tables = tuple(_with_wage_raw(table) for table in tables)
    if point_zones:
        sources = _with_sources(sources, _zone_sources())
        tables = tuple(_with_point_zones(table) for table in tables)
    if change is not None:
        tables = change(tables)
    if s3_opening:
        sources = tuple(s for s in sources if s["source_id"] != "busy_besttime")
        tables = tuple(
            TableWrite(
                table.name,
                table.columns,
                tuple(r for r in table.rows if r["source_id"] != "busy_besttime"),
            )
            if table.name in {"source_registry", "fact_lineage"}
            else _opening_map(table)
            for table in tables
            if table.name != "pub_venue_busyness"
        )
    return write_public_only(
        destination, _scalars(), sources, tables, artefacts=artefacts
    )


@contextmanager
def typed_empty_geometry() -> Iterator[None]:
    """Write files that keep the type of a geometry column without rows.

    By default the writer's engine drops that type, and the loader cannot open
    the table. The product's tests reach the writer only through this module.
    """
    plain = public_only._copy_sql

    def typed(*args: Any) -> str:
        return plain(*args, extra="GEOPARQUET_VERSION 'BOTH'")

    with mock.patch.object(public_only, "_copy_sql", typed):
        yield


def _with_wage_raw(table: TableWrite) -> TableWrite:
    """The wage table with ``WAGE_RAW`` in its value column; any other table as is."""
    if table.name != WAGE_TABLE:
        return table
    return TableWrite(
        table.name,
        table.columns,
        tuple({**row, WAGE_COLUMN: WAGE_RAW} for row in table.rows),
    )


def _ring(west: float, south: float, east: float, north: float) -> list[list[float]]:
    """A closed box, longitude first, counter-clockwise."""
    return [[west, south], [east, south], [east, north], [west, north], [west, south]]


ZONE_SOURCE = "src-invented-zones"
# Invented zones on the land square of 0 to 3 degrees: the source and the parts,
# each part an outer ring with its holes (RFC 7946 order). ``a`` is a ring with
# an island in its hole. It shares an edge with ``b`` and a corner with ``c``;
# ``c`` and ``d`` overlap; the two parts of ``e`` meet at one corner. The other
# three lie off the land.
POINT_ZONES: dict[str, tuple[str, list[list[list[list[float]]]]]] = {
    "a": (
        ZONE_SOURCE,
        [
            [_ring(0.0, 0.0, 1.0, 1.0), _ring(0.25, 0.25, 0.75, 0.75)[::-1]],
            [_ring(0.375, 0.375, 0.625, 0.625)],
        ],
    ),
    "b": (SOURCE_ID, [[_ring(1.0, 0.0, 2.0, 1.0)]]),
    "c": (ZONE_SOURCE, [[_ring(1.0, 1.0, 2.0, 2.0)]]),
    "d": (SOURCE_ID, [[_ring(1.5, 1.5, 2.5, 2.5)]]),
    "e": (SOURCE_ID, [[_ring(0.0, 2.0, 0.5, 2.5)], [_ring(0.5, 2.5, 1.0, 3.0)]]),
    "floor": (SOURCE_ID, [[_ring(5.0, 5.0, 6.0, 6.0)]]),
    "zero": (SOURCE_ID, [[_ring(6.0, 5.0, 7.0, 6.0)]]),
    "missing": (SOURCE_ID, [[_ring(7.0, 5.0, 8.0, 6.0)]]),
}

# Invented centres and stations around the point-read query (0.515625, 0.140625).
# Distances are unrounded spherical metres; shown metres are half-even.
POINT_QUERY = (0.515625, 0.140625)
POINT_TIE_N = "fea-c0a1c0a1c0a1c0a1"
POINT_TIE_S = "fea-c0b2c0b2c0b2c0b2"
POINT_SHOWN = "fea-c0c3c0c3c0c3c0c3"
POINT_MID = "fea-c0d4c0d4c0d4c0d4"
POINT_EDGE = "fea-c0e5c0e5c0e5c0e5"
POINT_OUT = "fea-c0f6c0f6c0f6c0f6"
POINT_CATCH = "fea-c107c107c107c107"
POINT_ST_N = "fea-d0a1d0a1d0a1d0a1"
POINT_ST_S = "fea-d0b2d0b2d0b2d0b2"
POINT_ST_LINE = "fea-d0c3d0c3d0c3d0c3"
POINT_EDGE_LON = 0.1451217839109971
POINT_CENTRES: dict[str, tuple[str, str, float, float]] = {
    POINT_TIE_N: ("centre", SOURCE_ID, 0.516625, 0.140625),
    POINT_TIE_S: ("centre", ZONE_SOURCE, 0.514625, 0.140625),
    POINT_SHOWN: ("centre", SOURCE_ID, 0.515625, 0.1416251),
    POINT_MID: ("centre", SOURCE_ID, 0.515625, 0.143625),
    POINT_EDGE: ("centre", SOURCE_ID, 0.515625, POINT_EDGE_LON - 1e-7),
    POINT_OUT: ("centre", ZONE_SOURCE, 0.515625, POINT_EDGE_LON + 1e-7),
    POINT_CATCH: ("catchment", SOURCE_ID, 0.515625, 0.140625),
}
POINT_STATIONS: dict[str, tuple[str, str, float, float]] = {
    POINT_ST_N: ("planned_station", SOURCE_ID, 0.516625, 0.140625),
    POINT_ST_S: ("planned_station", SOURCE_ID, 0.514625, 0.140625),
    POINT_ST_LINE: ("line", SOURCE_ID, 0.515625, 0.140625),
}


def _zone_sources() -> tuple[dict[str, str], ...]:
    """A zone source of its own date, and the roads source a routed area cites."""
    return (
        {
            **_source_record(),
            "licence_basis": "portal_terms",
            "publisher": "INVENTED zone publisher",
            "retrieved_on": "2026-02-03",
            "sha256": "cd" * 32,
            "source_id": ZONE_SOURCE,
            "title": "INVENTED zone dataset",
        },
        next(
            s for s in _cards_sources(scan_places=True) if s["source_id"] == "roads_osm"
        ),
    )


def _with_sources(
    rows: tuple[Any, ...], added: tuple[dict[str, Any], ...]
) -> tuple[Any, ...]:
    """The rows and each added source that they do not hold yet."""
    held = {row["source_id"] for row in rows}
    return (*rows, *(row for row in added if row["source_id"] not in held))


def _point_health_rows(base: Mapping[str, object]) -> tuple[dict[str, object], ...]:
    """Centres around the query, one catchment, and one centre of the other source."""
    from shapely.geometry import Point, box

    rows = []
    for key, (kind, source_id, lat, lon) in POINT_CENTRES.items():
        geometry = (
            box(lon - 0.01, lat - 0.01, lon + 0.01, lat + 0.01).wkb
            if kind == "catchment"
            else Point(lon, lat).wkb
        )
        rows.append(
            {
                **base,
                "feature_key": key,
                "feature_kind": kind,
                "name_en": "INVENTED-" + key,
                "name_ar": None,
                "period": None,
                "geometry": geometry,
                "source_id": source_id,
            }
        )
    return tuple(rows)


def _point_rail_rows(base: Mapping[str, object]) -> tuple[dict[str, object], ...]:
    """Two tied planned stations and one planned line that is never a station."""
    from shapely.geometry import Point, shape

    rows = []
    for key, (kind, source_id, lat, lon) in POINT_STATIONS.items():
        geometry = (
            shape(
                {
                    "type": "LineString",
                    "coordinates": [(lon, lat), (lon + 0.01, lat)],
                }
            ).wkb
            if kind == "line"
            else Point(lon, lat).wkb
        )
        rows.append(
            {
                **base,
                "feature_key": key,
                "feature_kind": kind,
                "name_en": "INVENTED-" + key,
                "name_ar": None,
                "geometry": geometry,
                "source_id": source_id,
            }
        )
    return tuple(rows)


def _with_point_zones(table: TableWrite) -> TableWrite:
    """The zone table, its two chain lines and their sources; others as they are."""
    from shapely.geometry import shape

    rows = table.rows
    if table.name == "pub_land_price":
        rows = tuple(
            {**row, "geometry": _land_price_outline(str(row["district_key"]))}
            for row in rows
        )
    elif table.name == "pub_health_centre":
        rows = _point_health_rows(rows[0])
    elif table.name == "pub_rail_plan":
        rows = _point_rail_rows(rows[0])
    elif table.name == "zone":
        rows = tuple(
            {
                **rows[0],
                "zone_code": "INVENTED-zone-" + key,
                "name_en": "INVENTED-zone-" + key,
                "name_ar": "منطقة مخترعة " + key,
                "geometry": shape(
                    {"type": "Polygon", "coordinates": parts[0]}
                    if len(parts) == 1
                    else {"type": "MultiPolygon", "coordinates": parts}
                ).wkb,
                "source_id": source_id,
            }
            for key, (source_id, parts) in POINT_ZONES.items()
        )
    elif table.name == "fact_lineage":
        extra = []
        for table_name in ("pub_health_centre", "pub_rail_plan"):
            held = next(row for row in rows if row["table_name"] == table_name)
            extra.append({**held, "source_id": ZONE_SOURCE})
        rows = (
            *rows,
            *extra,
            *(
                {
                    **rows[0],
                    "lineage_id": "lin_zone",
                    "table_name": "zone",
                    "source_id": source_id,
                    "input_class": "public",
                    "transform": LINEAGE_TRANSFORM,
                }
                for source_id in (SOURCE_ID, ZONE_SOURCE)
            ),
        )
    elif table.name == "source_registry":
        rows = _with_sources(
            rows,
            tuple(
                {
                    **rows[0],
                    **source,
                    "retrieved_on": date.fromisoformat(source["retrieved_on"]),
                    "terms_words": "INVENTED zone terms",
                    "terms_read_on": "2026-01-20",
                }
                for source in _zone_sources()
            ),
        )
    return TableWrite(table.name, table.columns, rows)


def _scalars() -> dict[str, object]:
    return {
        "build_id": "build-invented",
        "built_at": "2026-01-02T00:00:00Z",
        "code_version": "invented-code",
        "engine_versions": {
            "duckdb": "2.0.0",
            "postgis_target": "3.6",
            "python": "3.14",
        },
        "release_contract_version": "release.v1",
        "release_kind": "public_only",
        "rules_version_id": "invented-rules",
    }


def source_receipts() -> tuple[dict[str, str], ...]:
    """Invented receipt terms the fixture writes onto source_registry."""
    return (
        {
            "source_id": SOURCE_ID,
            "terms_words": SOURCE_TERMS_WORDS,
            "terms_read_on": SOURCE_TERMS_READ_ON,
        },
    )


def invented_terms_release(
    folder: Path,
    *,
    omit: str | None = None,
    null: str | None = None,
    empty: str | None = None,
) -> None:
    """Write a small invented release, omitting or invalidating one terms field."""
    source = _source_record()
    terms: dict[str, object] = {
        "terms_words": SOURCE_TERMS_WORDS,
        "terms_read_on": SOURCE_TERMS_READ_ON,
    }
    if empty is not None:
        terms[empty] = ""
    if null is not None:
        terms[null] = None
    if omit is not None:
        del terms[omit]
    row: dict[str, object] = dict(source)
    row.update(terms)
    row["kind"] = "public_dataset"
    columns = [ColumnSpec(key, "string", False) for key in SOURCE_KEYS]
    columns.extend(ColumnSpec(name, "string", True) for name in terms if name != "kind")
    columns.append(ColumnSpec("kind", "string", False))
    census = TableWrite(
        "pub_census_national",
        (
            ColumnSpec("period", "string", False),
            ColumnSpec("indicator", "string", False),
            ColumnSpec("value", "decimal(18,4)", False),
            ColumnSpec("unit", "string", False),
            ColumnSpec("source_id", "string", False),
        ),
        (
            {
                "indicator": "INVENTED-indicator",
                "period": "2020",
                "source_id": SOURCE_ID,
                "unit": "persons",
                "value": Decimal("1.2500"),
            },
        ),
    )
    registry = TableWrite("source_registry", tuple(columns), (row,))
    lineage = TableWrite(
        "fact_lineage",
        (
            ColumnSpec("lineage_id", "string", False),
            ColumnSpec("source_id", "string", False),
            ColumnSpec("table_name", "string", False),
            ColumnSpec("transform", "string", False),
        ),
        (
            {
                "lineage_id": "lin_pub_census_national",
                "source_id": SOURCE_ID,
                "table_name": "pub_census_national",
                "transform": LINEAGE_TRANSFORM,
            },
        ),
    )
    write_public_only(folder, _scalars(), (source,), (census, registry, lineage))


def _manifest_sources() -> tuple[dict[str, str], ...]:
    return (_source_record(),)


def _source_record() -> dict[str, str]:
    """One invented source. No field is a value of a real source."""
    return {
        "licence": SOURCE_LICENCE,
        "licence_basis": SOURCE_BASIS,
        "publisher": SOURCE_PUBLISHER,
        "retrieved_on": SOURCE_RETRIEVED,
        "sha256": SOURCE_SHA,
        "source_id": SOURCE_ID,
        "title": SOURCE_TITLE,
        "url": SOURCE_URL,
    }


def _rows(
    name: str, columns: tuple[ColumnSpec, ...]
) -> tuple[Mapping[str, object], ...]:
    if name == "grid_cell":
        return (_grid_row(columns, 0), _grid_row(columns, 1))
    if name == "fact_lineage":
        return _lineage_rows(columns)
    return (_one_row(name, columns),)


def _lineage_rows(columns: tuple[ColumnSpec, ...]) -> tuple[Mapping[str, object], ...]:
    rows: list[dict[str, object]] = []
    for name in included_names():
        catalogue = by_name(name)
        if catalogue is None or catalogue.manifest_class != "public":
            continue
        row = _one_row("fact_lineage", columns)
        row["input_class"] = "public"
        row["lineage_id"] = f"lin_{name}"
        row["source_id"] = SOURCE_ID
        row["table_name"] = name
        row["transform"] = LINEAGE_TRANSFORM
        rows.append(row)
    return tuple(rows)


def _grid_row(columns: tuple[ColumnSpec, ...], index: int) -> dict[str, object]:
    row = _one_row("grid_cell", columns)
    row["cell"] = 9 if index == 0 else 8
    if index == 1:
        row["district_key"] = None
    return row


def _one_row(name: str, columns: tuple[ColumnSpec, ...]) -> dict[str, object]:
    row: dict[str, object] = {}
    for column in columns:
        row[column.name] = _value(name, column)
    if "municipality_code" in row:
        row["municipality_code"] = MUNICIPALITY_CODE
    if name == "pub_place":
        row["display_context"] = "outside"
    if name == "pub_place_fsq":
        row["name_ar"] = None
        row["date_closed"] = None
    if name == "pub_land_price":
        row["geometry"] = _square()
        row["outline_meets_district"] = True
        row["guide_price_low"] = None
        row["guide_price_high"] = None
    if name == "source_registry":
        row["source_id"] = SOURCE_ID
        row["title"] = SOURCE_TITLE
        row["publisher"] = SOURCE_PUBLISHER
        row["attribution"] = f"{MARKER}attribution"
        row["url"] = SOURCE_URL
        row["licence"] = SOURCE_LICENCE
        row["licence_basis"] = SOURCE_BASIS
        row["sha256"] = SOURCE_SHA
        row["retrieved_on"] = date.fromisoformat(SOURCE_RETRIEVED)
        row["terms_words"] = SOURCE_TERMS_WORDS
        row["terms_read_on"] = SOURCE_TERMS_READ_ON
    if name == "fact_lineage":
        row["source_id"] = SOURCE_ID
        row["lineage_id"] = "lin_invented"
        row["input_class"] = "public"
    return row


def _value(name: str, column: ColumnSpec) -> object:
    if column.name == "source_id":
        return SOURCE_ID
    if column.name == "busyness_index":
        return 40
    if _name_like(column.name):
        return f"{MARKER}{name}-{column.name}"
    logical = column.logical_type
    if logical in {"int", "cell"}:
        return SEED
    if logical.startswith("decimal("):
        return Decimal("1.2500")
    if logical == "bool":
        return True
    if logical == "date":
        return date(2026, 1, 2)
    if logical == "geometry":
        return _point()
    if column.name == "sha256":
        return "cd" * 32
    return f"v-{name}-{column.name}"


def _name_like(name: str) -> bool:
    if name == "table_name":
        return False
    if name in _NAME_EXACT:
        return True
    return name == "name" or name.startswith("name_") or name.endswith("_name")


def _square() -> bytes:
    from shapely.geometry import Polygon

    return Polygon([(0, 0), (3, 0), (3, 3), (0, 3), (0, 0)]).wkb


# The point tests press RING and NORTH near (0.52, 0.14) on the point-zones
# release, and the browser tests press the land of the opening release. District
# a keeps the shared square there; every other district's price outline sits in
# the far corner so that such a place holds one price outline.
_LAND_PRICE_DISTRICTS = "abcdefghij"
_PRESS_PRICE_DISTRICT = "a"
_AWAY_PRICE_ORIGIN = 2.2
_AWAY_PRICE_STEP = 0.05


def _land_price_outline(district_key: str) -> bytes:
    """The published price outline of one invented district."""
    from shapely.geometry import box

    key = district_key[-1]
    if key == _PRESS_PRICE_DISTRICT:
        return _square()
    index = _LAND_PRICE_DISTRICTS.index(key)
    x0 = _AWAY_PRICE_ORIGIN + (index * _AWAY_PRICE_STEP)
    return box(
        x0,
        _AWAY_PRICE_ORIGIN,
        x0 + _AWAY_PRICE_STEP,
        _AWAY_PRICE_ORIGIN + _AWAY_PRICE_STEP,
    ).wkb


def _point() -> bytes:
    import struct

    return struct.pack("<BI2d", 1, 1, 1.0, 2.0)


def _column_index() -> dict[str, tuple[ColumnSpec, ...]]:
    text = _CONTRACTS.read_text(encoding="utf-8")
    start = text.index("### 7.3 Columns")
    end = text.index("The following closed lists", start)
    found: dict[str, tuple[ColumnSpec, ...]] = {}
    for line in text[start:end].splitlines():
        if not line.startswith("| `"):
            continue
        parts = [part.strip() for part in line.strip().strip("|").split("|")]
        names = [item.strip() for item in parts[0].replace("`", "").split(",")]
        columns = tuple(_columns(parts[1]))
        for name in names:
            found[name.strip()] = columns
    for table_names, cell in _SUPPLEMENTAL_COLUMNS:
        columns = tuple(_columns(cell))
        for name in table_names:
            found[name] = columns
    return found


def _columns(cell: str) -> list[ColumnSpec]:
    if "Release columns:" in cell:
        cell = cell.split("Release columns:", 1)[1]
    specs: list[ColumnSpec] = []
    seen: set[str] = set()
    for segment in _split_semi(cell):
        if (
            re.search(r"as (non-null )?int", segment)
            and re.search(r"as (nullable )?string", segment)
            and "fields" in segment
        ):
            groups = _as_clauses(segment)
        else:
            groups = _segment_columns(segment)
        for column_name, logical, nullable in groups:
            if column_name in seen:
                continue
            seen.add(column_name)
            if logical == "geometry":
                specs.append(
                    ColumnSpec(column_name, logical, nullable, "Geometry", 4326)
                )
            else:
                specs.append(ColumnSpec(column_name, logical, nullable))
    return specs


def _segment_columns(segment: str) -> list[tuple[str, str, bool]]:
    text = segment
    if not text.startswith("`") and ":" in text:
        text = text.split(":", 1)[1]
    groups: list[tuple[str, str, bool]] = []
    while text.strip():
        names, text = _take_names(text)
        if not names:
            break
        logical, nullable, text = _take_type(text)
        if "a column of the other kind of row is null" in segment:
            nullable = True
        for column_name in names:
            groups.append((column_name, logical, nullable))
        text = text.lstrip()
        if text.startswith(","):
            text = text[1:]
        elif text.startswith("and "):
            text = text[4:]
    return groups


def _as_clauses(segment: str) -> list[tuple[str, str, bool]]:
    int_match = re.search(r"as (non-null )?int", segment)
    assert int_match is not None
    int_part, rest = segment[: int_match.start()], segment[int_match.end() :]
    int_nullable = int_match.group(1) is None
    int_names = re.findall(r"`([a-z][a-z0-9_]*)`", int_part.split("fields", 1)[-1])
    str_part = re.split(r"as (?:nullable )?string", rest, maxsplit=1)[0]
    str_names = re.findall(r"`([a-z][a-z0-9_]*)`", str_part)
    return [(name, "int", int_nullable) for name in int_names] + [
        (name, "string", True) for name in str_names
    ]


def _take_names(text: str) -> tuple[list[str], str]:
    names: list[str] = []
    while True:
        text = text.lstrip()
        match = re.match(r"`([a-z][a-z0-9_]*)`", text)
        if match is None:
            break
        names.append(match.group(1))
        text = text[match.end() :].lstrip()
        if text.startswith("("):
            after = _skip_paren(text).lstrip()
            if after.startswith(",") or after.startswith("and "):
                text = after
            else:
                break
        if text.startswith(","):
            text = text[1:]
            continue
        if text.startswith("and "):
            text = text[4:]
            continue
        break
    return names, text


def _take_type(text: str) -> tuple[str, bool, str]:
    text = text.lstrip()
    nullable = False
    match = re.match(r"decimal\([0-9]+,[0-9]+\)", text)
    if match:
        logical = match.group(0)
        text = text[match.end() :]
    else:
        match = re.match(r"(int|bool|date|cell|geometry|string|timestamp|Cnt)\b", text)
        if match:
            word = match.group(1)
            logical = "int" if word == "Cnt" else word
            text = text[match.end() :]
        else:
            logical = "string"
    text = text.lstrip()
    if text.startswith("("):
        inner, text = _paren_inner(text)
        if re.search(r"\bY\b", inner):
            nullable = True
    return logical, nullable, text


def _paren_inner(text: str) -> tuple[str, str]:
    depth = 0
    for index, char in enumerate(text):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return text[1:index], text[index + 1 :]
    return "", ""


def _skip_paren(text: str) -> str:
    _inner, rest = _paren_inner(text)
    return rest


def _split_semi(cell: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for char in cell:
        if char == "(":
            depth += 1
        elif char == ")":
            depth = max(0, depth - 1)
        if char == ";" and depth == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(char)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _playbook_frames() -> tuple[TableWrite, ...]:
    """Invented frame and empty graph inputs for the Public no-data journey."""
    parsed = _column_index()
    import struct

    tables = []
    ring = ((0.0, 0.0), (3.0, 0.0), (3.0, 3.0), (0.0, 3.0), (0.0, 0.0))
    polygon = struct.pack("<BIII", 1, 3, 1, len(ring)) + b"".join(
        struct.pack("<2d", *point) for point in ring
    )
    for name in ("zone", "municipality", "gazetteer"):
        columns = parsed[name]
        row = _one_row(name, columns)
        if "geometry" in row:
            row["geometry"] = polygon
        if name == "gazetteer":
            row.update(place_key="INVENTED-pin", aliases=None, cell=None)
        tables.append(TableWrite(name, columns, (row,)))
    fields = {
        "graph_node": (
            "node_id",
            "node_type",
            "code",
            "label_en",
            "label_ar",
            "provenance",
            "source_id",
        ),
        "graph_edge": (
            "edge_id",
            "edge_type",
            "from_node_id",
            "to_node_id",
            "provenance",
            "basis",
            "period",
            "attr_unit",
            "attr_unit_2",
            "source_id",
        ),
    }
    for name, names in fields.items():
        columns = tuple(
            ColumnSpec(
                key,
                "string",
                key in {"period", "attr_unit", "attr_unit_2", "source_id"},
            )
            for key in names
        )
        if name == "graph_edge":
            columns += tuple(
                ColumnSpec(key, "decimal(18,4)", True)
                for key in ("attr_value", "attr_value_2")
            )
        tables.append(TableWrite(name, columns, ()))
    return tuple(tables)


def _playbook_tables() -> tuple[TableWrite, ...]:
    tables = []
    for table in fixture_tables():
        if table.name == "pub_sector_accounts":
            rows = []
            for indicator, value, unit in (
                ("employees:INVENTED-size", 200, "count"),
                ("productivity_of_employee", 200000, "QAR"),
                ("compensation", 6000, "QAR_thousand"),
                ("operating_surplus", 8000, "QAR_thousand"),
                ("goods_share", 40, "percent"),
                ("services_share", 30, "percent"),
            ):
                row = _one_row(table.name, table.columns)
                row.update(
                    activity_code="INVENTED-activity",
                    period="2025",
                    indicator=indicator,
                    value=Decimal(value),
                    unit=unit,
                )
                rows.append(row)
            table = TableWrite(table.name, table.columns, tuple(rows))
        tables.append(table)
    return tuple(tables) + _playbook_frames()


_RESIDENTIAL_SOURCE = "prop_resi_units/weekly-residential-units-sales-bulletin"
_CARD_CREDITS = {
    SOURCE_ID: ("dataset", SOURCE_TERMS_WORDS, SOURCE_TERMS_READ_ON),
    _RESIDENTIAL_SOURCE: ("dataset", "INVENTED bulletin terms", "2025-12-02"),
    "ntl_blackmarble": ("portal_terms", "terms to be read", "pending"),
    "busy_besttime": ("provider_terms", "INVENTED provider terms", "2025-12-03"),
    "worldpop_qat_agesex": ("owner_decision", "INVENTED grid terms", "2025-11-04"),
    PAY_SOURCE: ("dataset", "INVENTED pay by occupation terms", "2025-12-04"),
    PAY_OTHER_SOURCE: ("dataset", "INVENTED pay by activity terms", "2025-12-05"),
    SIZE_SOURCE: ("dataset", "INVENTED size table terms", "2025-12-06"),
    TRANSIT_SOURCE: ("dataset", "INVENTED transport users terms", "2025-12-06"),
}


_CARD_CREDITS.update(
    {
        VISITS_MUSEUM_SOURCE: (
            "dataset",
            "INVENTED museum visitors terms",
            "2025-12-06",
        ),
        VISITS_HEALTH_SOURCE: (
            "dataset",
            "INVENTED patient visits terms",
            "2025-12-07",
        ),
    }
)
# _distance requires this source id. Its citation is entirely invented.
_SCAN_CREDITS = {"roads_osm": ("dataset", "INVENTED roads terms", "2024-08-19")}
_VIEW_CREDITS = {
    "gis_landmarks": ("portal_terms", "INVENTED gazetteer terms", "2025-03-11"),
    "src-activity-spine": ("owner_decision", "INVENTED spine terms", "pending"),
}
_VIEW_SOURCE_TEXT = {
    SIZE_SOURCE: ("INVENTED-survey office", "INVENTED-hotels and restaurants"),
    TRANSIT_SOURCE: ("INVENTED-transport office", "INVENTED-monthly users"),
    "gis_landmarks": ("INVENTED gazetteer publisher", "INVENTED gazetteer dataset"),
    "src-activity-spine": ("INVENTED spine publisher", "INVENTED spine dataset"),
    "roads_osm": ("INVENTED roads publisher", "INVENTED roads dataset"),
}


def _credits(
    *, scan_places: bool = False, resolver: bool = False
) -> dict[str, tuple[str, str, str]]:
    extra = dict(_VIEW_CREDITS) if resolver else {}
    if scan_places or resolver:
        extra.update(_SCAN_CREDITS)
    return {**_CARD_CREDITS, **extra}


def _cards_sources(
    *, scan_places: bool = False, resolver: bool = False
) -> tuple[dict[str, str], ...]:
    rows = []
    for key, (basis, _, _) in _credits(
        scan_places=scan_places, resolver=resolver
    ).items():
        publisher, title = _VIEW_SOURCE_TEXT.get(
            key,
            (
                SOURCE_PUBLISHER if key == SOURCE_ID else MARKER + key,
                SOURCE_TITLE if key == SOURCE_ID else MARKER + key,
            ),
        )
        rows.append(
            {
                **_source_record(),
                "source_id": key,
                "title": title,
                "publisher": publisher,
                "licence_basis": basis,
            }
        )
    return tuple(rows)


def _resolve_tables(*, scan_places: bool = False) -> tuple[TableWrite, ...]:
    """Opt-in bilingual gazetteer and spine; all inputs remain invented."""
    tables = []
    for table in _cards_tables(scan_places=scan_places, resolver=True):
        rows = table.rows
        if table.name == "gazetteer":
            base = dict(rows[0])
            rows = (
                {
                    **base,
                    "name_en": "INVENTED-Garden",
                    "name_ar": "حديقة مخترعة",
                    "aliases": "INVENTED-Garden alias;INVENTED-pair",
                    "source_id": "gis_landmarks",
                },
                {
                    **base,
                    "place_key": "district:INVENTED-null",
                    "kind": "district",
                    "name_en": "INVENTED-Court",
                    "name_ar": "ساحة مخترعة",
                    "aliases": "INVENTED-pair",
                    "lon": Decimal("2.5"),
                    "lat": Decimal("2.5"),
                    "cell": None,
                    "source_id": "src-activity-spine",
                },
                {
                    **base,
                    "place_key": "INVENTED-outside",
                    "name_en": "INVENTED-Outside",
                    "name_ar": "خارج مخترع",
                    "aliases": None,
                    "lon": Decimal("4"),
                    "lat": Decimal("4"),
                    "cell": None,
                    "source_id": "gis_landmarks",
                },
            )
        elif table.name == "graph_node":
            rows = tuple(
                {
                    "node_id": key,
                    "node_type": kind,
                    "code": code,
                    "label_en": en,
                    "label_ar": ar,
                    "provenance": "public",
                    "source_id": "src-activity-spine"
                    if kind == "activity"
                    else SOURCE_ID,
                }
                for key, kind, code, en, ar in (
                    (
                        "activity:INVENTED-craft",
                        "activity",
                        "INVENTED-code",
                        "INVENTED-Craft",
                        "حرفة مخترعة",
                    ),
                    (
                        "isic:INVENTED-craft",
                        "isic_class",
                        "INVENTED-class",
                        "INVENTED-Class",
                        "فئة مخترعة",
                    ),
                    (
                        "category:INVENTED-craft",
                        "place_category",
                        "INVENTED-category",
                        "INVENTED-Category",
                        "صنف مخترع",
                    ),
                    # As the activities of a release are named: the official
                    # Arabic name, an empty English name and no class.
                    (
                        "activity:INVENTED-arabic-only",
                        "activity",
                        "INVENTED-arabic-code",
                        "",
                        "نشاط مخترع",
                    ),
                )
            )
        elif table.name == "graph_edge":
            rows = tuple(
                {
                    "edge_id": key,
                    "edge_type": kind,
                    "from_node_id": origin,
                    "to_node_id": target,
                    "provenance": "public",
                    "basis": "INVENTED-basis",
                    "period": None,
                    "attr_unit": None,
                    "attr_unit_2": None,
                    "source_id": SOURCE_ID,
                    "attr_value": None,
                    "attr_value_2": None,
                }
                for key, kind, origin, target in (
                    (
                        "INVENTED-classified",
                        "classified_as",
                        "activity:INVENTED-craft",
                        "isic:INVENTED-craft",
                    ),
                    (
                        "INVENTED-listed",
                        "listed_as",
                        "isic:INVENTED-craft",
                        "category:INVENTED-craft",
                    ),
                )
            )
        elif table.name == "fact_lineage":
            rows = tuple(
                {**row, "source_id": "gis_landmarks"}
                if row["table_name"] == "gazetteer"
                else row
                for row in rows
            )
            gazetteer_line = next(
                row for row in rows if row["table_name"] == "gazetteer"
            )
            graph_line = next(
                (row for row in rows if row["table_name"] == "graph_node"),
                None,
            )
            extra = [
                {
                    **dict(gazetteer_line),
                    "source_id": "src-activity-spine",
                }
            ]
            if graph_line is None:
                extra.append(
                    {
                        **dict(rows[0]),
                        "lineage_id": "lin_graph_node",
                        "table_name": "graph_node",
                        "source_id": SOURCE_ID,
                        "input_class": "public",
                        "transform": LINEAGE_TRANSFORM,
                    }
                )
                graph_line = extra[-1]
            extra.append({**dict(graph_line), "source_id": "src-activity-spine"})
            extra.extend(
                {
                    **dict(rows[0]),
                    "lineage_id": "lin_" + name,
                    "table_name": name,
                    "source_id": SOURCE_ID,
                    "input_class": "public",
                    "transform": LINEAGE_TRANSFORM,
                }
                for name in ("graph_edge", "zone")
                if not any(row["table_name"] == name for row in rows)
            )
            rows = (*rows, *extra)
        if scan_places:
            rows = _scan_rows(table.name, rows)
        tables.append(TableWrite(table.name, table.columns, rows))
    return tuple(tables)


def _scan_rows(
    name: str, rows: tuple[Mapping[str, object], ...]
) -> tuple[Mapping[str, object], ...]:
    """Link the two placeholders to one place in the registered SYN-food case."""
    place = "INVENTED-scan-venue"
    if name == "graph_node":
        return (
            *rows,
            dict(
                rows[0],
                node_id="place_category:SYN-food",
                node_type="place_category",
                code="SYN-food",
                label_en="INVENTED-Food",
                label_ar="طعام مخترع",
            ),
        )
    if name == "pub_place":
        return (
            *rows,
            dict(
                rows[0],
                place_id=place,
                name=place,
                name_ar=None,
                category="SYN-food",
                confidence=Decimal("0.9000"),
                source_release=rows[0]["source_release"],
                source_provider=SOURCE_PUBLISHER,
                licence=SOURCE_LICENCE,
                merged_ids=None,
                display_context="showcase",
            ),
        )
    if name == "pub_place_verification":
        return (
            dict(
                rows[0],
                place_id=place,
                status="verified_open",
                reviewer_role="INVENTED-reviewer",
                verification_link=SOURCE_URL,
            ),
        )
    if name == "pub_venue_visits":
        return (
            dict(
                rows[0],
                place_id=place,
                venue_key="venue:invented:1",
                venue_kind="museum_or_exhibition",
                name_en=place,
                name_ar=None,
                region=None,
                period="2025-12",
                indicator="visitors",
                unit="visits",
            ),
        )
    if name == "fact_lineage":
        return (
            *rows,
            dict(
                rows[0],
                lineage_id="lin_road_link_scan_places_distance",
                table_name="road_link",
                source_id="roads_osm",
                transform="eii_core.calc.scan_places.route_metres@v1",
            ),
        )
    return rows


def invented_register_cards() -> tuple[dict[str, object], ...]:
    """Two source shapes checked by the register validator before store projection."""
    import h3
    from eii_custodian.publicdata.registers.contracts import (
        CARD_COLUMNS,
        REGISTRY_KEYS,
        SCHEMAS,
    )
    from eii_custodian.publicdata.registers.provenance import Frame
    from eii_custodian.publicdata.registers.validate import validate_release

    # All-zero stand-ins for the two distinct numeric key grammars.
    commerce: dict[str, object] = {
        name: MARKER + name
        if SCHEMAS["establishments"].get(name, "").startswith("text")
        else None
        for name in CARD_COLUMNS
    }
    commerce_cell, centre_cell = (
        h3.str_to_int(h3.latlng_to_cell(value, value, 9)) for value in (1.5, 2.0)
    )
    commerce.update(
        name_ar="INVENTED-منشأة",
        name_en="INVENTED-Company 7",
        registration_issue_date="2024-01-02",
        registration_expiry_date="2027-01-03",
        licence_issue_date="2024-02-04",
        licence_expiry_date="2027-02-05",
        branches=None,
        zone="03",
        lon=1.5,
        lat=1.5,
        registration_number="0/000",
        tax_registered="yes",
        tax_registration_number="INVENTED-tax-6",
        tax_classification_year="2025",
        capital_qar=0,
        street_number="04",
        building_number="INVENTED-5",
        block_en="06",
        block_ar="07",
        registered_cell=commerce_cell,
        source_id="biz_register",
    )
    centre: dict[str, object] = dict.fromkeys(CARD_COLUMNS)
    centre.update(
        name_en="INVENTED-Centre",
        name_ar="INVENTED-مركز",
        licence_status="INVENTED-status",
        lon=2.0,
        lat=2.0,
        registration_number="00000",
        registered_address="INVENTED-Tower 9",
        event="INVENTED-notice",
        notice_expiration_date="2026-05-06",
        registered_cell=centre_cell,
        source_id="fc_register",
    )
    rows = (commerce, centre)
    validate_release(
        {"pub_register_company": rows, "pub_register_snapshot": ()},
        Frame(frozenset({commerce_cell, centre_cell})),
    )
    return tuple({**r, "source_id": REGISTRY_KEYS[str(r["source_id"])]} for r in rows)


def _register_card_columns() -> tuple[ColumnSpec, ...]:
    # The section 7.3 summary names only four columns. Supplement only the
    # cards variant with the register projection's full ordered schema.
    from eii_custodian.publicdata.registers.contracts import CARD_COLUMNS

    types = {
        "lon": "decimal(15,12)",
        "lat": "decimal(15,12)",
        "capital_qar": "int",
        "registered_cell": "cell",
    }
    return tuple(
        ColumnSpec(
            name,
            types.get(name, "string"),
            name not in {"registration_number", "source_id"},
        )
        for name in CARD_COLUMNS
    )


def _cards_tables(
    *, scan_places: bool = False, resolver: bool = False
) -> tuple[TableWrite, ...]:
    """S3-T22 invented card/layer inputs; opt-in, never a real source read."""
    from shapely.geometry import Polygon

    import h3

    cells = [h3.str_to_int(h3.latlng_to_cell(lat, lat, 9)) for lat in (1, 1.5, 2, 2.9)]
    centres = [h3.cell_to_latlng(h3.int_to_str(cell)) for cell in cells]
    square = _square()
    built = []
    for table in _playbook_tables():

        def row(base: TableWrite = table, /, **values: object) -> dict[str, object]:
            return {**_one_row(base.name, base.columns), **values}

        rows: Sequence[Mapping[str, object]] = table.rows
        if table.name == "source_registry":
            rows = []
            for source in _cards_sources(scan_places=scan_places, resolver=resolver):
                values: dict[str, object] = dict(source)
                values["retrieved_on"] = date.fromisoformat(source["retrieved_on"])
                values["kind"] = "public_dataset"
                _, words, read_on = _credits(
                    scan_places=scan_places, resolver=resolver
                )[source["source_id"]]
                rows.append(row(**values, terms_words=words, terms_read_on=read_on))
        elif table.name == "fact_lineage":
            source_for = {
                "pub_property_resi": _RESIDENTIAL_SOURCE,
                "pub_night_lights": "ntl_blackmarble",
                "pub_venue_busyness": "busy_besttime",
                "pub_pop_agesex_grid": "worldpop_qat_agesex",
                WAGE_TABLE: PAY_SOURCE,
                SIZE_TABLE: SIZE_SOURCE,
                TRANSIT_TABLE: TRANSIT_SOURCE,
            }
            rows = [
                {
                    **item,
                    "source_id": source_for.get(str(item["table_name"]), SOURCE_ID),
                    "lineage_id": "lin_pub_parcel_invented_suffix"
                    if item["table_name"] == "pub_parcel"
                    else item["lineage_id"],
                }
                for item in rows
            ]
            # The pay table has two publications; both stand in its chain.
            rows.extend(
                [
                    {**item, "source_id": PAY_OTHER_SOURCE}
                    for item in rows
                    if item["table_name"] == WAGE_TABLE
                ]
            )
            # The table of visits has one publication for each kind of venue;
            # both stand in its chain, the museums' first.
            rows = [
                {**item, "source_id": VISITS_MUSEUM_SOURCE}
                if item["table_name"] == VISITS_TABLE
                else item
                for item in rows
            ]
            rows.extend(
                [
                    {**item, "source_id": VISITS_HEALTH_SOURCE}
                    for item in rows
                    if item["table_name"] == VISITS_TABLE
                ]
            )
            rows.extend(
                row(
                    lineage_id="lin_" + name,
                    table_name=name,
                    source_id=SOURCE_ID,
                    input_class="public",
                    transform=LINEAGE_TRANSFORM,
                )
                for name in ("district", "pub_census_district")
                if not any(item["table_name"] == name for item in rows)
            )
            rows.append(
                row(
                    lineage_id="lin_gazetteer",
                    table_name="gazetteer",
                    source_id=SOURCE_ID,
                    input_class="public",
                    transform=LINEAGE_TRANSFORM,
                )
            )
            rows.append(
                row(
                    lineage_id="lin_municipality",
                    table_name="municipality",
                    source_id=SOURCE_ID,
                    input_class="public",
                    transform=LINEAGE_TRANSFORM,
                )
            )
        elif table.name in {
            "pub_population_municipality",
            "pub_population_age",
            "pub_population_age_sex",
        }:
            # Newly read municipality publications need valid invented cells.
            # Other fixture families keep their existing neutral placeholders.
            sexes: tuple[str | None, ...] = (
                ("female", "male")
                if table.name == "pub_population_age_sex"
                else (None,)
            )
            rows = []
            for sex in sexes:
                values = dict(
                    municipality_code=table.rows[0]["municipality_code"],
                    period="2024",
                    indicator="residents",
                    value=Decimal(13 if sex == "male" else 7),
                    unit="persons",
                    source_id=SOURCE_ID,
                )
                if table.name != "pub_population_municipality":
                    values["age_group"] = "0 +"
                if sex is not None:
                    values["sex"] = sex
                rows.append(row(**values))
        elif table.name == "pub_building_permits":
            rows = [
                row(
                    municipality_code=MUNICIPALITY_CODE,
                    period="2023-12",
                    document_type="building_permit",
                    permit_type="New Building",
                    building_type="all",
                    document_count=180,
                )
            ]
        elif table.name == "gazetteer":
            rows = [
                row(
                    place_key="INVENTED-landmark-a",
                    kind="landmark",
                    lon=Decimal("1.0"),
                    lat=Decimal("1.0"),
                    cell=cells[0],
                )
            ]
        elif table.name == "pub_register_company":
            # One invented company at a frame cell and one whose location
            # does not resolve. Leave every unpopulated card field null.
            table = TableWrite(table.name, _register_card_columns(), ())
            empty: dict[str, object] = dict.fromkeys(c.name for c in table.columns)
            empty["source_id"] = SOURCE_ID
            rows = [
                dict(
                    empty,
                    name_ar="INVENTED-منشأة",
                    registration_number="INVENTED-register-a",
                    registered_cell=cells[1],
                    establishment_nationality="INVENTED-nationality",
                ),
                dict(
                    empty,
                    registration_number="INVENTED-register-b",
                    registered_cell=None,
                    establishment_nationality=None,
                ),
            ]
        elif table.name == "grid_cell":
            rows = [
                row(
                    cell=cell,
                    resolution=9,
                    parent_r7=h3.str_to_int(h3.cell_to_parent(h3.int_to_str(cell), 7)),
                    geometry=Polygon(
                        [
                            (lon, lat)
                            for lat, lon in h3.cell_to_boundary(h3.int_to_str(cell))
                        ]
                    ).wkb,
                )
                for cell in cells
            ]
        elif table.name == "pub_night_lights":
            rows = [
                row(
                    cell=cell,
                    period="2026-03",
                    radiance=Decimal(value),
                    source_id="ntl_blackmarble",
                )
                for cell, value in zip(
                    cells, ("4.0000", "7.0000", "10.0000", "5.0000"), strict=True
                )
            ]
            rows.append(
                row(
                    cell=cells[0],
                    period="2026-02",
                    radiance=Decimal("3.0000"),
                    source_id="ntl_blackmarble",
                )
            )
        elif table.name == "pub_pop_agesex_grid":
            rows = [
                row(
                    grid_key=f"INVENTED-grid-{i}",
                    lat=Decimal(str(lat)).quantize(Decimal("0.000001")),
                    lon=Decimal(str(lon)).quantize(Decimal("0.000001")),
                    age_band=band,
                    sex=sex,
                    people=Decimal(10),
                    period="2025",
                    source_id="worldpop_qat_agesex",
                )
                for i, (lat, lon) in enumerate(centres)
                for band in ("a00_14", "a15_64")
                for sex in ("female", "male")
            ]
        elif table.name == "pub_customs_import":
            rows = [
                row(
                    tariff_code="901800000",
                    origin_iso3="USA",
                    period=f"2024-{month:02d}",
                    value_qar=Decimal("1000000.00"),
                    source_id=SOURCE_ID,
                )
                for month in range(1, 13)
            ]
        elif table.name == WAGE_TABLE:
            # One complete invented year of the occupation table, for the pay card.
            rows = [
                row(
                    table_code="wage_occ",
                    period="2024",
                    breakdown_key=f"gender={cell}&occupation={quote(group, safe='')}",
                    indicator=indicator,
                    value=Decimal(value),
                    unit=unit,
                    source_id=PAY_SOURCE,
                )
                for group in PAY_GROUPS
                for cell, workers, pay in (("Females", 10, 4000), ("Males", 30, 6000))
                for indicator, value, unit in (
                    ("paid_workers", workers, "persons"),
                    ("monthly_average_wage", pay, "QAR"),
                )
            ]
        elif table.name == SIZE_TABLE:
            # One complete invented year of the size table of hotels and
            # restaurants, for the business size card.
            rows = [
                row(
                    table_code=SIZE_SOURCE,
                    activity_key="INVENTED-activity",
                    size_class=band,
                    period="2024",
                    indicator=indicator,
                    value=Decimal(value),
                    unit="count",
                    source_id=SIZE_SOURCE,
                )
                for band, sites, staff in (
                    ("under_10", 30, 90),
                    ("10_or_more", 10, 310),
                )
                for indicator, value in (
                    ("establishments", sites),
                    ("employees", staff),
                )
            ]
        elif table.name == TRANSIT_TABLE:
            # Fourteen invented months of the three modes, for the transit card:
            # one whole year, one change against a year before, one marked row.
            rows = [
                row(
                    period=f"{2024 + index // 12}-{index % 12 + 1:02d}",
                    mode=mode,
                    riders=start + step * index,
                    anomaly_flag=(index, mode) == (6, "tram"),
                    source_id=TRANSIT_SOURCE,
                )
                for index in range(14)
                for mode, start, step in TRANSIT_MODES
            ]
        elif table.name == VISITS_TABLE:
            # Invented venues of both kinds, for the visits card: two museums
            # with the twelve months of one year, two health centres by year.
            rows = [
                row(
                    venue_key=f"venue:invented:{number}",
                    venue_kind="museum_or_exhibition",
                    name_en=f"{MARKER}museum-{number}",
                    name_ar=None,
                    region=None,
                    place_id=None,
                    period=f"2024-{month:02d}",
                    indicator="visitors",
                    value=visitors,
                    unit="visits",
                    source_id=VISITS_MUSEUM_SOURCE,
                )
                for number, visitors in ((1, 300), (2, 120))
                for month in range(1, 13)
            ]
            rows += [
                row(
                    venue_key=f"venue:invented:{number}",
                    venue_kind="health_centre",
                    name_en=f"{MARKER}centre-{number}",
                    name_ar=f"{MARKER}centre-{number}",
                    region=f"{MARKER}region",
                    place_id=None,
                    period=year,
                    indicator="patient_visits",
                    value=visits,
                    unit="visits",
                    source_id=VISITS_HEALTH_SOURCE,
                )
                for number, year, visits in (
                    (11, "2023", 4000),
                    (11, "2024", 4100),
                    (12, "2024", 900),
                )
            ]
        elif table.name == "pub_licence_active":
            rows = [
                row(
                    municipality_code=MUNICIPALITY_CODE,
                    activity_code=activity,
                    activity_name_ar="INVENTED-licence-" + activity,
                    period="2025-05",
                    active_count=count,
                    source_id=SOURCE_ID,
                )
                for activity, count in (("4649501", 11), ("4773032", 7))
            ]
        elif table.name == "pub_licence_issued":
            rows = [
                row(
                    municipality_code=MUNICIPALITY_CODE,
                    activity_code=activity,
                    period=period,
                    issued_count=count,
                    source_id=SOURCE_ID,
                )
                for activity, months in (
                    ("4649501", (("2025-03", 3), ("2025-04", 0), ("2025-05", 5))),
                    ("4773032", (("2025-05", 2),)),
                )
                for period, count in months
            ]
        elif table.name == "pub_licence_cancelled":
            rows = [
                row(
                    municipality_code=MUNICIPALITY_CODE,
                    activity_code=activity,
                    period=period,
                    cancelled_count=count,
                    bulk_month=False,
                    source_id=SOURCE_ID,
                )
                for activity, months in (
                    ("4649501", (("2025-03", 2), ("2025-04", 4), ("2025-05", 1))),
                    ("4773032", (("2025-05", 3),)),
                )
                for period, count in months
            ]
        elif table.name == "pub_hotel_monthly":
            rows = [
                row(
                    period="2024-01",
                    star_class="INVENTED-3star",
                    indicator="occupancy",
                    value=Decimal("55.50"),
                    unit="percent",
                    source_id=SOURCE_ID,
                )
            ]
        elif table.name == "pub_hotels_municipality":
            rows = [
                row(
                    municipality_code=MUNICIPALITY_CODE,
                    period="2024",
                    facility_type="Hotels",
                    facility_count=12,
                    source_id=SOURCE_ID,
                )
            ]
        elif table.name == "pub_venue_busyness":
            days = (
                "monday",
                "tuesday",
                "wednesday",
                "thursday",
                "friday",
                "saturday",
                "sunday",
            )
            rows = [
                row(
                    place_id="INVENTED-venue-a",
                    day_of_week=day,
                    hour=hour,
                    busyness_index=40,
                    retrieved_on=date(2026, 1, 2),
                    provider_updated_on=date(2026, 1, 1),
                    source_id="busy_besttime",
                )
                for day in days
                for hour in range(24)
                if (day, hour) != ("friday", 3)
            ]
        elif table.name == "pub_place":
            rows = [
                row(
                    place_id="INVENTED-venue-" + key,
                    name="INVENTED-venue-" + key,
                    display_context="outside",
                    confidence=Decimal("0.9000"),
                    lon=Decimal("1.0"),
                    lat=Decimal("1.0"),
                    cell=cells[0],
                )
                for key in ("a", "b")
            ]
        elif table.name == "zone":
            rows = [
                row(
                    zone_code="INVENTED-zone-" + key,
                    name_en="INVENTED-zone-" + key,
                    name_ar="INVENTED-zone-" + key,
                    geometry=square,
                )
                for key in ("a", "b", "c", "d", "e", "floor", "zero", "missing")
            ]
        elif table.name == "pub_zone_utility":
            rows = [
                row(
                    zone_code="INVENTED-zone-" + key,
                    period=period,
                    utility="electricity",
                    value=Decimal(value),
                    unit="kWh",
                    partial_year=False,
                )
                for key, baseline, end in (
                    ("a", 1000000, 1100000),
                    ("b", 1000000, 1200000),
                    ("c", 1000000, 1300000),
                    ("d", 1000000, 1400000),
                    ("e", 1000000, 1500000),
                    ("floor", 400000, 600000),
                    ("zero", 0, 100000),
                )
                for period, value in (("2021", baseline), ("2025", end))
            ]
        elif table.name == "district":
            rows = [
                row(
                    district_key="INVENTED-district-" + key,
                    name_en="INVENTED-district-" + key,
                    name_ar="INVENTED-district-" + key,
                    geometry=square,
                )
                for key in "abcdefghij"
            ]
        elif table.name == "pub_land_price":
            rows = [
                row(
                    district_key="INVENTED-district-" + key,
                    use_category="invented_commercial",
                    period="2025",
                    guide_price=Decimal(value),
                    price_basis="per_ft2",
                )
                for key, value in zip(
                    "abcdefghij", (1, 2, 2, 3, 5, 8, 8, 8, 13, 21), strict=True
                )
            ]
            rows += [
                row(
                    district_key="INVENTED-district-" + key,
                    use_category="invented_residential",
                    period="2025",
                    guide_price=Decimal(value),
                    price_basis="per_ft2",
                )
                for key, value in (("a", 50), ("j", 30))
            ]
            rows.append(
                row(
                    district_key="INVENTED-district-a",
                    use_category="invented_range",
                    period="2025",
                    guide_price=None,
                    guide_price_low=Decimal("300.00"),
                    guide_price_high=Decimal("400.00"),
                    price_basis="per_ft2",
                )
            )
        elif table.name == "pub_rail_plan":
            rows = [
                row(feature_key="fea-abcdefabcdefabcd", feature_kind="planned_station")
            ]
        elif table.name == "pub_accident_zone":
            # S3-T12: invented source zones; an older year, a zero count and a
            # zone without a reviewed crosswalk (never zero, never placed).
            rows = [
                row(
                    source_zone=source_zone,
                    period=period,
                    zone_code=None if code is None else "INVENTED-zone-" + code,
                    accident_count=count,
                    coverage_key="counted" if code else "geography_missing",
                )
                for source_zone, period, code, count in (
                    ("51", "2023", "a", 9),
                    ("51", "2024", "a", 5),
                    ("52", "2024", "b", 0),
                    ("53", "2024", None, None),
                )
            ]
        elif table.name == "pub_health_centre":
            rows = [
                row(
                    feature_key="fea-bcdefabcdefabcde",
                    feature_kind="centre",
                    period=None,
                )
            ]
        elif table.name == "pub_zoning":
            rows = [
                row(
                    feature_key="fea-cdefabcdefabcdef",
                    geometry=square,
                    permitted_uses='{"use":"INVENTED-use"}',
                    height_rule="{}",
                    setback_rule="{}",
                )
            ]
        elif table.name == "pub_parcel":
            rows = [row(feature_key="fea-defabcdefabcdefa", geometry=square)]
        elif table.name == "pub_property_sale":
            rows = [
                row(
                    district_key="INVENTED-district-" + district,
                    period=year,
                    property_type=use,
                    deal_count=count,
                    median_price_per_m2=Decimal(price),
                )
                for district, year, use, count, price in (
                    ("a", "2024", "استخدام افتراضي ألف", 3, "41.25"),
                    ("a", "2024", "استخدام افتراضي باء", 4, "42.50"),
                    ("a", "2025", "استخدام افتراضي ألف", 5, "43.75"),
                    ("a", "2025", "استخدام افتراضي باء", 6, "44.25"),
                    ("b", "2024", "استخدام افتراضي ألف", 7, "45.50"),
                    ("b", "2024", "استخدام افتراضي باء", 8, "46.75"),
                    ("b", "2025", "استخدام افتراضي ألف", 9, "47.25"),
                    ("b", "2025", "استخدام افتراضي باء", 10, "48.50"),
                )
            ]
            rows.append(
                row(
                    district_key="INVENTED-district-a",
                    period="2023",
                    property_type="استخدام افتراضي ألف",
                    deal_count=0,
                    median_price_per_m2=None,
                    as_of=None,
                )
            )
        elif table.name == "pub_property_quarter":
            rows = [
                row(
                    district_key="INVENTED-district-a",
                    period="2025-Q1",
                    use_key="invented_commercial",
                    unit_type="all",
                    median_price_per_ft2=Decimal("40.00"),
                    land_deal_count=1,
                    land_median_price_per_ft2=Decimal("30.00"),
                    median_price=None,
                    price_basis=None,
                )
            ]
        elif table.name == "pub_property_resi":
            # The producer retains the bulletin's source_key and adds source_id.
            columns = (*table.columns, ColumnSpec("source_key", "string", False))
            table = TableWrite(table.name, columns, ())
            rows = [
                row(
                    table,
                    district_key="INVENTED-district-" + district,
                    period=month,
                    unit_type=unit,
                    deal_count=count,
                    median_price=Decimal(price) if price is not None else None,
                    price_basis=basis,
                    source_key=_RESIDENTIAL_SOURCE,
                    source_id=_RESIDENTIAL_SOURCE,
                )
                for district, month, unit, count, price, basis in (
                    ("a", "2025-11", "residential_unit", 11, "51.25", "per_m2"),
                    ("b", "2025-11", "residential_unit", 12, "52.50", "per_m2"),
                    ("a", "2025-12", "residential_unit", 13, "53.75", "per_m2"),
                    ("b", "2025-12", "residential_unit", 14, "54.25", "per_m2"),
                    ("a", "2025-11", "unit_invented", 15, "55.50", "per_m2"),
                    ("b", "2025-11", "unit_invented", 16, "56.75", "per_m2"),
                    ("a", "2025-12", "unit_invented", 17, "57.25", "per_m2"),
                    ("b", "2025-12", "unit_invented", 18, "58.50", "per_m2"),
                    ("a", "2025-10", "residential_unit", 19, "610.00", "per_unit"),
                    ("b", "2025-10", "residential_unit", 0, None, "per_m2"),
                )
            ]
        elif table.name in {"pub_poi_comm", "pub_address_point", "pub_place_fsq"}:
            rows = [
                row(
                    cell=cells[0],
                    lon=Decimal("1.0"),
                    lat=Decimal("1.0"),
                    **(
                        {"source_release": "2025-01-10"}
                        if table.name == "pub_place_fsq"
                        else {}
                    ),
                )
            ]
        elif table.name == "fdi_projects":
            rows = [
                row(
                    project_key="fdi_abcdefabcdefabcd",
                    announced="2025-01-02",
                    project_year=2025,
                    project_month=0,
                    capex_currency="USD",
                    capex_unit="Mn USD",
                    lat=Decimal("1.0"),
                    lng=Decimal("1.0"),
                    tags='["INVENTED-tag"]',
                )
            ]
        built.append(TableWrite(table.name, table.columns, tuple(rows)))
    return tuple(built)
