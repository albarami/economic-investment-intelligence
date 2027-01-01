"""Structural rules of document 03 that the column registry does not carry alone."""

import json
import re
from typing import Any

from eii_custodian.conformance.constants import (
    FORBIDDEN_RELEASE_COLUMNS,
    PUBLIC_SPLIT_TABLES,
    SEX_GENDER_COLUMNS,
)
from eii_custodian.conformance.identifiers import holds_identifier
from eii_custodian.conformance.models import ReleaseDependencies
from eii_custodian.conformance.release_tables import PROTECTED, REGISTRY, SIMULATED
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]
Json = dict[str, Any]

# Document 03 section 8, including the fidelity report and the travel-time matrix.
REQUIRED_ARTEFACTS = (
    "artefacts/attacker_view_audit.json",
    "artefacts/attacker_view_public_totals.json",
    "artefacts/reports/closure_report.json",
    "artefacts/reports/attacker_view_audit_report.json",
    "artefacts/reports/attack_report.json",
    "artefacts/reports/survival_detail_report.json",
    "artefacts/reports/fidelity_report.json",
    "artefacts/scene/two_shapes.json",
    "artefacts/scene/complement.json",
    "artefacts/scene/injection.json",
    "artefacts/travel_time_matrix.parquet",
)
# Document 03 names these partitions and adopts the catalogue of document 06 section 4.4.
PARTITIONS = frozenset(
    {
        "rp_all_count",
        "rp_all_money",
        "rp_all_quartile",
        "rp_housing_count",
        "op_res_quartile",
        "ha_home",
        "wp_all_count",
        "wp_all_money",
        "wp_all_quartile",
        "wp_site_count",
        "op_work_quartile",
        "ha_work_count",
        "or_register_count",
        "px_base",
        "fl_r7",
    }
)
_MEASURE_NONE = frozenset({"home_area_share", "outlet_register"})
SPAN = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])/[0-9]{4}-(0[1-9]|1[0-2])$")
_PAIR = re.compile(r"^[a-z][a-z0-9_]*=[^\s=;]+$")
_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")
_BREAKDOWNS = frozenset(
    {
        "none",
        "band",
        "housing_class",
        "occupation_group_by_band",
        "home_municipality",
        "side_count_type",
        "activity_class_by_size_band",
        "cohort",
        "company_row",
    }
)
_REGISTRATION_CELLS = frozenset(
    {
        ("register_company_list", "registration_number"),
        ("pub_register_company", "registration_number"),
        ("pub_register_snapshot", "registration_number"),
    }
)
_PROTECTED_NAMES = frozenset(
    column.name.casefold()
    for table in REGISTRY.values()
    if table.release_class in {"protected", "simulated"}
    for column in table.columns
)


def structural_rules(
    kind: str,
    tables: dict[str, tuple[Row, ...]],
    manifest: Json,
    metadata: dict[str, dict[str, str]],
    dependencies: ReleaseDependencies,
    tally: Tally,
    metadata_pairs: dict[str, tuple[tuple[str, str], ...]] | None = None,
) -> None:
    """Rules this pass adds on top of the column registry."""
    artefact_inventory(kind, manifest, tally)
    source_identity(manifest, tally)
    identifier_text(manifest, metadata, tally, metadata_pairs)
    public_only_guard(kind, tables, tally)
    register_containment(tables, dependencies, tally)
    registration_in_release(tables, dependencies, tally)
    activity_nodes(tables, tally)
    placements(tables, tally)
    flow_units(tables, tally)
    breakdown_form(tables, tally)
    lineage_form(tables, tally)
    lineage_coverage(manifest, tables, tally)
    zone_reference(tables, tally)
    window_span(manifest, tables.get("rules_version", ()), tally)
    for name, meta in metadata.items():
        geometry_metadata(name, meta, tally)


def further_column(column: str, tally: Tally) -> None:
    """A further column on an open Public table (DAT-74, DAT-83, DAT-141)."""
    folded = column.casefold()
    parts = set(folded.split("_"))
    if folded in _PROTECTED_NAMES:
        tally.once("DAT-74", "PROTECTED_COLUMN")
    if parts & SEX_GENDER_COLUMNS or folded in SEX_GENDER_COLUMNS:
        tally.once("DAT-141", "NAME_PART")
    if parts & FORBIDDEN_RELEASE_COLUMNS or folded in FORBIDDEN_RELEASE_COLUMNS:
        tally.once("DAT-83", "FORBIDDEN_NAME")
    if "name" in parts:
        tally.once("DAT-83", "PERSON_NAME")


def artefact_inventory(kind: str, manifest: Json, tally: Tally) -> None:
    """Section 8: only the named artefact paths, and a protected release has each one."""
    raw = manifest.get("artefacts")
    if not isinstance(raw, list):
        return
    found: set[str] = set()
    for item in raw:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            continue
        path = str(item["path"])
        found.add(path)
        if path not in REQUIRED_ARTEFACTS:
            tally.once("DAT-81", "ARTEFACT_PATH")
        if kind == "public_only" and path == "artefacts/travel_time_matrix.parquet":
            tally.once("DAT-81", "ARTEFACT_PATH")
    if kind == "protected" and set(REQUIRED_ARTEFACTS) - found:
        tally.once("DAT-81", "ARTEFACT_MISSING")


def source_identity(manifest: Json, tally: Tally) -> None:
    """A source sha256 is 64 lowercase hex digits and retrieved_on is a date."""
    raw = manifest.get("sources")
    if not isinstance(raw, list):
        return
    for item in raw:
        if not isinstance(item, dict):
            continue
        digest = item.get("sha256")
        if "sha256" in item and (
            not isinstance(digest, str) or _SHA.fullmatch(digest) is None
        ):
            tally.once("DAT-80", "SOURCE_SHA")
        retrieved = item.get("retrieved_on")
        if "retrieved_on" in item and (
            not isinstance(retrieved, str) or not _real_date(retrieved)
        ):
            tally.once("DAT-80", "SOURCE_DATE")


def identifier_walk(value: object, tally: Tally) -> None:
    if isinstance(value, str):
        if holds_identifier(value):
            tally.once("DAT-83", "IDENTIFIER_IN_RELEASE")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(key, str) and holds_identifier(key):
                tally.once("DAT-83", "IDENTIFIER_IN_RELEASE")
            identifier_walk(item, tally)
        return
    if isinstance(value, list):
        for item in value:
            identifier_walk(item, tally)


def identifier_text(
    manifest: Json,
    metadata: dict[str, dict[str, str]],
    tally: Tally,
    metadata_pairs: dict[str, tuple[tuple[str, str], ...]] | None = None,
) -> None:
    """The old and address prefixes are refused in the manifest and in Parquet metadata."""
    identifier_walk(manifest, tally)
    pairs_by_table = [tuple(values.items()) for values in metadata.values()]
    pairs_by_table.extend((metadata_pairs or {}).values())
    for pairs in pairs_by_table:
        for key, value in pairs:
            if holds_identifier(key) or holds_identifier(value):
                tally.once("DAT-83", "IDENTIFIER_IN_RELEASE")
                return


def public_only_guard(
    kind: str, tables: dict[str, tuple[Row, ...]], tally: Tally
) -> None:
    """A public-only release has no row derived from a protected input."""
    if kind != "public_only":
        return
    for row in tables.get("release_unit", ()):
        if row.get("status") == "withheld" or row.get("suppression_reason_code", ""):
            tally.once("DAT-70", "PUBLIC_ONLY_PROTECTED")
    if tables.get("survival_report"):
        tally.once("DAT-70", "PUBLIC_ONLY_PROTECTED")
    for row in tables.get("fact_lineage", ()):
        if row.get("table_name", "") in PROTECTED | SIMULATED:
            tally.once("DAT-70", "PUBLIC_ONLY_PROTECTED")
    for rows in tables.values():
        for row in rows:
            if row.get("suppression_reason_code", ""):
                tally.once("DAT-70", "PUBLIC_ONLY_PROTECTED")
                return


def register_containment(
    tables: dict[str, tuple[Row, ...]],
    dependencies: ReleaseDependencies,
    tally: Tally,
) -> None:
    """A register number is refused in every text cell outside the three number columns."""
    numbers = _numbers(tables, dependencies)
    if not numbers:
        return
    for name, rows in tables.items():
        for row in rows:
            for column, value in row.items():
                if (name, column) in _REGISTRATION_CELLS or value == "":
                    continue
                folded = value.casefold()
                if any(number in folded for number in numbers):
                    tally.once("DAT-101", "REGISTER_CODE")
                    return


def registration_in_release(
    tables: dict[str, tuple[Row, ...]],
    dependencies: ReleaseDependencies,
    tally: Tally,
) -> None:
    """A company-list number is one of the release's own pub_register_company rows."""
    if dependencies.register_numbers is None:
        return
    released = {
        row.get("registration_number", "")
        for row in tables.get("pub_register_company", ())
    }
    for row in tables.get("register_company_list", ()):
        if row.get("registration_number", "") not in released:
            tally.once("DAT-140", "REGISTRATION_ABSENT")


def activity_nodes(tables: dict[str, tuple[Row, ...]], tally: Tally) -> None:
    """outlet_register.activity_node_id is an activity_class graph node."""
    nodes = {
        row.get("node_id", "")
        for row in tables.get("graph_node", ())
        if row.get("node_type") == "activity_class"
    }
    for row in tables.get("outlet_register", ()):
        if row.get("activity_node_id", "") not in nodes:
            tally.once("DAT-141", "ACTIVITY_NODE")


def placements(tables: dict[str, tuple[Row, ...]], tally: Tally) -> None:
    """Partition names, the access-score cell and the exact access-score reason code."""
    for row in tables.get("release_unit", ()):
        if row.get("partition_id", "") not in PARTITIONS:
            tally.once("DAT-73", "PARTITION_ID")
    units = {row.get("unit_id", ""): row for row in tables.get("release_unit", ())}
    for row in tables.get("access_score", ()):
        unit = units.get(row.get("unit_id", ""))
        if (
            unit is None
            or unit.get("partition_id") != "px_base"
            or unit.get("status") != "published"
        ):
            tally.once("DAT-151", "ACCESS_UNIT")
        code = row.get("suppression_reason_code", "")
        if row.get("status") == "withheld" and code != "BELOW_PANEL_MINIMUM":
            tally.once("DAT-138", "REASON_WHEN_WITHHELD")
        elif row.get("status") != "withheld" and code:
            tally.once("DAT-138", "PUBLISHED_HAS_CODE")
    for row in tables.get("home_area_share", ()):
        home = units.get(row.get("home_unit_id", ""))
        if (
            home is None
            or home.get("unit_kind") != "municipality"
            or home.get("partition_id") != "ha_home"
        ):
            tally.once("DAT-127", "HOME_UNIT")


def flow_units(tables: dict[str, tuple[Row, ...]], tally: Tally) -> None:
    """DAT-72/73: both flow endpoints are published municipality/r7 intersections."""
    units = {row.get("unit_id", ""): row for row in tables.get("release_unit", ())}
    grid = {row.get("cell", ""): row for row in tables.get("grid_cell", ())}
    members: dict[str, set[str]] = {}
    for row in tables.get("unit_member", ()):
        members.setdefault(row.get("unit_id", ""), set()).add(row.get("cell", ""))
    cell_units: dict[str, set[str]] = {}
    root_units: dict[tuple[str, str], set[str]] = {}
    root_cells: dict[tuple[str, str], set[str]] = {}
    for cell, row in grid.items():
        root = (row.get("municipality_code", ""), row.get("parent_r7", ""))
        root_cells.setdefault(root, set()).add(cell)
    for unit_id, unit in units.items():
        if unit.get("partition_id") != "fl_r7":
            continue
        cells = members.get(unit_id, set())
        for cell in cells:
            cell_units.setdefault(cell, set()).add(unit_id)
        roots = {
            (grid[cell].get("municipality_code", ""), grid[cell].get("parent_r7", ""))
            for cell in cells
            if cell in grid
        }
        if len(roots) == 1:
            root = next(iter(roots))
            if root[0] == unit.get("municipality_code"):
                root_units.setdefault(root, set()).add(unit_id)
    if any(len(owners) > 1 for owners in cell_units.values()):
        tally.once("DAT-73", "FLOW_MEMBER_SHARED")
    elif any(len(owners) > 1 for owners in root_units.values()):
        tally.once("DAT-73", "FLOW_INTERSECTION_DUPLICATE")
    endpoints = {
        row.get(field, "")
        for name in ("flow_hourly", "flow_split")
        for row in tables.get(name, ())
        for field in ("origin_unit_id", "destination_unit_id")
    }
    for unit_id in sorted(endpoints):
        endpoint = units.get(unit_id)
        if endpoint is None:
            # The existing reference checks name absent units for both tables.
            continue
        if endpoint.get("partition_id") != "fl_r7":
            tally.once("DAT-73", "FLOW_PARTITION")
            continue
        if endpoint.get("status") != "published":
            tally.once("DAT-72", "UNIT_WITHHELD")
            continue
        if endpoint.get("resolution") != "7":
            tally.once("DAT-73", "FLOW_RESOLUTION")
            continue
        if not endpoint.get("municipality_code"):
            tally.once("DAT-73", "FLOW_MUNICIPALITY")
            continue
        cells = members.get(unit_id, set())
        member_root = _flow_member_root(endpoint, cells, grid, tally)
        # A duplicate intersection already has its own refusal above.
        if (
            member_root is not None
            and len(root_units.get(member_root, ())) == 1
            and cells != root_cells.get(member_root, set())
        ):
            tally.once("DAT-73", "FLOW_INTERSECTION_INCOMPLETE")


def _flow_member_root(
    unit: Row, cells: set[str], grid: dict[str, Row], tally: Tally
) -> tuple[str, str] | None:
    """A flow unit has members in the grid, all inside its municipality and parent."""
    if not cells:
        tally.once("DAT-73", "FLOW_MEMBERS_EMPTY")
        return None
    if any(cell not in grid for cell in cells):
        tally.once("DAT-73", "FLOW_MEMBER_ABSENT")
        return None
    municipality = unit["municipality_code"]
    if any(grid[cell].get("municipality_code") != municipality for cell in cells):
        tally.once("DAT-73", "FLOW_MEMBER_MUNICIPALITY")
        return None
    parents = {grid[cell].get("parent_r7", "") for cell in cells}
    if len(parents) != 1 or "" in parents:
        tally.once("DAT-73", "FLOW_MEMBER_PARENT")
        return None
    return municipality, next(iter(parents))


def breakdown_form(tables: dict[str, tuple[Row, ...]], tally: Tally) -> None:
    """A public breakdown is canonical, and each dimension is declared on its source."""
    sources = {
        row.get("source_id", ""): row for row in tables.get("source_registry", ())
    }
    for name, rows in tables.items():
        if name not in PUBLIC_SPLIT_TABLES:
            continue
        for row in rows:
            value = row.get("breakdown_key", "")
            if value == "" or value == "ALL":
                continue
            parts = value.split(";")
            if any(_PAIR.fullmatch(part) is None for part in parts):
                tally.once("DAT-141", "BREAKDOWN_FORM")
                continue
            declared = _declared_dimensions(sources.get(row.get("source_id", "")))
            for part in parts:
                if part.split("=", 1)[0] not in declared:
                    tally.once("DAT-141", "BREAKDOWN_DECLARED")


def lineage_form(tables: dict[str, tuple[Row, ...]], tally: Tally) -> None:
    """Home-family fields follow Protected. A protected input is never class public."""
    for row in tables.get("fact_lineage", ()):
        table_name = row.get("table_name", "")
        home_family = table_name in PROTECTED
        if home_family and row.get("input_class") == "public":
            tally.once("DAT-71", "LINEAGE_CLASS")
        partition = row.get("partition_id", "")
        breakdown = row.get("breakdown", "")
        role = row.get("family_role", "")
        if home_family and not _home_family(partition, breakdown, role):
            tally.once("DAT-71", "LINEAGE_FORM")
        if not home_family and (partition != "" or breakdown != "" or role != ""):
            tally.once("DAT-71", "LINEAGE_FORM")
        measure = row.get("measure", "")
        if _has_measure(table_name):
            if measure not in {"net", "basic"}:
                tally.once("DAT-71", "LINEAGE_FORM")
        elif measure:
            tally.once("DAT-71", "LINEAGE_FORM")


def lineage_coverage(
    manifest: Json, tables: dict[str, tuple[Row, ...]], tally: Tally
) -> None:
    """Every listed table has a lineage row, and every source id is registered."""
    listed = _listed_names(manifest)
    lineage = tables.get("fact_lineage", ())
    covered = {row.get("table_name", "") for row in lineage}
    if any(name not in covered for name in listed):
        tally.once("DAT-105", "LINEAGE_ABSENT")
    if any(row.get("table_name", "") not in listed for row in lineage):
        tally.once("DAT-105", "LINEAGE_TABLE")
    registered = {row.get("source_id", "") for row in tables.get("source_registry", ())}
    if any(row.get("source_id", "") not in registered for row in lineage):
        tally.once("DAT-105", "SOURCE_REFERENCE")
    for name, rows in tables.items():
        table = REGISTRY.get(name)
        if table is None or table.release_class != "public":
            continue
        for row in rows:
            source = row.get("source_id", "")
            if source != "" and source not in registered:
                tally.once("DAT-105", "SOURCE_REFERENCE")


def _listed_names(manifest: Json) -> frozenset[str]:
    raw = manifest.get("tables")
    if not isinstance(raw, list):
        return frozenset()
    return frozenset(
        item["name"]
        for item in raw
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    )


def _home_family(partition: str, breakdown: str, role: str) -> bool:
    return partition != "" and role != "" and breakdown in _BREAKDOWNS


def zone_reference(tables: dict[str, tuple[Row, ...]], tally: Tally) -> None:
    """zone_type.zone_code is a zone of the zone table (DAT-152)."""
    codes = {row.get("zone_code", "") for row in tables.get("zone", ())}
    for row in tables.get("zone_type", ()):
        if row.get("zone_code", "") not in codes:
            tally.once("DAT-152", "ZONE_REFERENCE")


def window_span(manifest: Json, rows: tuple[Row, ...], tally: Tally) -> None:
    """window_months equals the inclusive month count of window_period."""
    window = manifest.get("window_period")
    if not isinstance(window, str) or SPAN.fullmatch(window) is None:
        return
    count = str(_month_count(window))
    for row in rows:
        if (
            row.get("parameter_set") == "shared"
            and row.get("rule_code") == "window_months"
            and row.get("value") != count
        ):
            tally.once("DAT-136", "WINDOW_MONTHS")


def geometry_metadata(name: str, meta: dict[str, str], tally: Tally) -> None:
    """A geometry column is GeoParquet 1.1 WKB in the section 1.2 CRS."""
    table = REGISTRY.get(name)
    if table is None:
        return
    columns = [column.name for column in table.columns if column.logical == "geometry"]
    if not columns:
        return
    raw = meta.get("geo")
    if raw is None:
        tally.once("DAT-82", "GEOMETRY_ENCODING")
        return
    try:
        document = json.loads(raw)
    except json.JSONDecodeError:
        tally.once("DAT-82", "GEOMETRY_ENCODING")
        return
    if not isinstance(document, dict) or document.get("version") != "1.1.0":
        tally.once("DAT-82", "GEOMETRY_ENCODING")
    listed = document.get("columns") if isinstance(document, dict) else None
    if not isinstance(listed, dict):
        tally.once("DAT-82", "GEOMETRY_ENCODING")
        return
    for column in columns:
        spec = listed.get(column)
        if not isinstance(spec, dict) or spec.get("encoding") != "WKB":
            tally.once("DAT-82", "GEOMETRY_ENCODING")
            continue
        if not _crs_ok(spec.get("crs")):
            tally.once("DAT-82", "GEOMETRY_ENCODING")


def split_units(tables: dict[str, tuple[Row, ...]], tally: Tally) -> None:
    """A split names release units, and a published split does not sit on a withheld unit."""
    units = {row.get("unit_id", ""): row for row in tables.get("release_unit", ())}
    _named_units(tables.get("presence_split", ()), ("unit_id",), units, tally)
    _named_units(
        tables.get("flow_split", ()),
        ("origin_unit_id", "destination_unit_id"),
        units,
        tally,
    )


def _named_units(
    rows: tuple[Row, ...],
    fields: tuple[str, ...],
    units: dict[str, Row],
    tally: Tally,
) -> None:
    for row in rows:
        for field in fields:
            unit = units.get(row.get(field, ""))
            if unit is None:
                tally.once("DAT-169", "UNIT_ABSENT")
            elif row.get("status") == "published" and unit.get("status") == "withheld":
                tally.once("DAT-169", "SPLIT_PARENT_WITHHELD")


def _numbers(
    tables: dict[str, tuple[Row, ...]], dependencies: ReleaseDependencies
) -> set[str]:
    numbers = {
        number.casefold() for number in (dependencies.register_numbers or ()) if number
    }
    for row in tables.get("pub_register_company", ()):
        code = row.get("registration_number", "")
        if code:
            numbers.add(code.casefold())
    return numbers


def _declared_dimensions(source: Row | None) -> set[str]:
    if source is None:
        return set()
    mapping = {"sex": "sex", "nationality": "nationality_group"}
    return {
        mapping[item]
        for item in source.get("public_splits", "").split(";")
        if item in mapping
    }


def _has_measure(name: str) -> bool:
    table = REGISTRY.get(name)
    return table is not None and any(
        column.name == "measure" for column in table.columns
    )


def _month_count(window: str) -> int:
    left, right = window.split("/")
    start = _index(left)
    end = _index(right)
    return end - start + 1


def _index(period: str) -> int:
    year, month = period.split("-")
    return int(year) * 12 + int(month)


def _real_date(text: str) -> bool:
    if _DATE.fullmatch(text) is None:
        return False
    year, month, day = (int(part) for part in text.split("-"))
    if month < 1 or month > 12 or day < 1 or day > 31:
        return False
    if month in {4, 6, 9, 11} and day > 30:
        return False
    if month == 2:
        leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        return day <= (29 if leap else 28)
    return True


def _crs_ok(crs: object) -> bool:
    if crs is None:
        return True
    if not isinstance(crs, dict):
        return False
    ident = crs.get("id")
    if not isinstance(ident, dict):
        return False
    authority = str(ident.get("authority", "")).upper()
    code = str(ident.get("code", ""))
    return (authority == "OGC" and code.upper() == "CRS84") or (
        authority == "EPSG" and code == "4326"
    )
