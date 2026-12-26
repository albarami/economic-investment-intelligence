"""The closed point read: holding zones and the evidence near one chosen point.

A person's choice alone calls it; no model is offered it. The identifier encodes
a position, so nothing here puts it, or the point, into a result or an error.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from functools import lru_cache
from typing import TYPE_CHECKING, Any, cast

from eii_core.calc.point_reads import (
    CENTRE,
    NO_COVERAGE,
    PLANNED_STATION,
    PointFeature,
    SourceRef,
    ZoneFeature,
    centres_within_reach,
    multipart_zone_of_point,
    nearest_health_centre,
    nearest_planned_rail_station,
)
from eii_core.facts import Fact, fact_id
from eii_product.api.public_layers import (
    LayerRead,
    _arabic_name,
    polygon_fields,
    segments,
    source_geometry,
)
from eii_product.api.release import _project_sources
from eii_product.api.results import PublicResult
from eii_product.store.protocol import ReleaseStore
from eii_product.tools.areas import (
    INVALID_ARGUMENT,
    parse_area_id,
    require_own_spelling,
)
from eii_product.tools.make_area import (
    RELEASE_MODE,
    ArgumentError,
    MakeAreaContext,
    decode_area,
)
from eii_product.tools.point_facts import (
    count_fact,
    distance_fact,
    holding_multiples,
)

if TYPE_CHECKING:
    from eii_product.tools.point_here import HereContext

POINT_KEY = "point_context"
ZONE_TABLE = "zone"
HEALTH_TABLE = "pub_health_centre"
RAIL_TABLE = "pub_rail_plan"
# The shapes that each kind of feature has in the release; the layers of the
# public source say which. A position is read only of a kind that is a point.
_OUTLINE = frozenset({"Polygon", "MultiPolygon"})
HEALTH_SHAPES = {CENTRE: frozenset({"Point"}), "catchment": _OUTLINE}
RAIL_SHAPES = {
    PLANNED_STATION: frozenset({"Point"}),
    "line": frozenset({"LineString", "MultiLineString"}),
    "protection_zone": _OUTLINE,
}
QUERY_NAMES = (
    "make_area_grid_cells",
    "public_release_manifest",
    "layer_zone_geometry",
    "layer_health_centres",
    "layer_rail_plan",
    "sector_facts_utility",
    "sector_facts_utility_national",
    "public_lineage_for_table",
    "sector_facts_lineage",
    "sector_facts_sources",
)
_KEY_DUPLICATE = {
    "feature_key_duplicate": "duplicate_feature_key",
    "feature_kind_invalid": "input_type_invalid",
    "period_ambiguous": "period mismatch",
    "position_invalid": "coordinate_invalid",
}


def point_context(
    store: ReleaseStore,
    area_id: str,
    context: MakeAreaContext,
    *,
    here: HereContext | None = None,
) -> PublicResult:
    """Reproduce the pin, then read zones, centres, stations and multiples;
    with ``here``, also what the release holds at the spot, beside them."""
    parsed = parse_area_id(area_id, store.release_id)
    if "shape_id" in parsed:
        raise ArgumentError(INVALID_ARGUMENT)
    require_own_spelling(parsed)
    decoded = decode_area(
        store, area_id, replace(context, point_snapshot=None, public_points=None)
    )
    if decoded.status == RELEASE_MODE:
        raise ValueError("not_public")
    if decoded.status != "OK" or decoded.payload is None:
        reason = "outside_land" if decoded.status == "OUT_OF_SCOPE" else decoded.reason
        return PublicResult(POINT_KEY, decoded.status, store.release_id, reason=reason)
    point = cast(Mapping[str, Any], decoded.payload["record"])["request"]["point"]
    latitude, longitude = float(point["latitude"]), float(point["longitude"])
    mode, cutoff = area_id.split("/")[2:4]
    built = _answer(store, area_id, latitude, longitude, mode, int(cutoff))
    slots = [built["payload"][key] for key in ("zone", "nearest", "station")]
    if here is not None:
        part, facts = here.part(
            store,
            area_id,
            context,
            cast(Mapping[str, object], decoded.payload["outline"]),
            (latitude, longitude),
            built["payload"]["zone"],
        )
        built["payload"]["here"] = part
        built["facts"] += facts
        slots += [slot for key, slot in part.items() if key != "order"]
    covered = (
        any(slot["state"] != NO_COVERAGE for slot in slots)
        or built["payload"]["series"] != []
    )
    return PublicResult(
        POINT_KEY,
        "OK" if covered else "NO_DATA",
        store.release_id,
        built["payload"],
        facts=tuple(built["facts"]),
        reason=None if covered else "missing_input",
        caveat_keys=("your_inputs",) if built["facts"] else (),
    )


def _answer(
    store: ReleaseStore,
    area_id: str,
    latitude: float,
    longitude: float,
    mode: str,
    cutoff: int,
) -> dict[str, Any]:
    read = LayerRead(store, POINT_KEY)
    zones = _zones(read, latitude, longitude)
    health_rows, health_credits, health_looked = _service_rows(
        read, HEALTH_TABLE, "layer_health_centres", HEALTH_SHAPES
    )
    rail_rows, rail_credits, rail_looked = _service_rows(
        read, RAIL_TABLE, "layer_rail_plan", RAIL_SHAPES
    )
    query = (latitude, longitude)
    try:
        nearest = nearest_health_centre(
            query, [row for row in health_rows if row.feature_kind == CENTRE]
        )
        station = nearest_planned_rail_station(
            query, [row for row in rail_rows if row.feature_kind == PLANNED_STATION]
        )
        within = (
            centres_within_reach(
                query,
                [row for row in health_rows if row.feature_kind == CENTRE],
                cutoff,
            )
            if mode == "distance"
            else None
        )
    except ValueError as error:
        raise ValueError(_closed(error)) from None
    facts: dict[str, Fact] = {}
    nearest_slot = _nearest_slot(
        nearest, health_rows, health_credits, store, area_id, "centre_distance", facts
    )
    station_slot = _nearest_slot(
        station, rail_rows, rail_credits, store, area_id, "station_distance", facts
    )
    within_slot = (
        None
        if within is None
        else _within_slot(within, health_credits, store, area_id, facts)
    )
    multiple, series, c9_facts = holding_multiples(store, zones["zone"]["outlines"])
    for fact in c9_facts:
        facts[fact.fact_id] = fact
    # The publisher of every row that was looked at, also of one that did
    # not win; each slot above keeps the credit of its own winners.
    sources = _merged_sources(
        zones["sources"],
        _credit_list(health_credits, health_looked),
        _credit_list(rail_credits, rail_looked),
    )
    payload = {
        "zone": zones["zone"],
        "nearest": nearest_slot,
        "within": within_slot,
        "station": station_slot,
        "multiple": multiple,
        "series": series,
        "sources": sources,
    }
    return {"payload": payload, "facts": list(facts.values())}


def _zones(read: LayerRead, latitude: float, longitude: float) -> dict[str, Any]:
    """Every zone row is checked, also one that does not hold the point."""
    rows = _keyed(read.rows(ZONE_TABLE, "layer_zone_geometry"), "zone_code")
    credits = _credits(read, ZONE_TABLE, rows)
    outlines: dict[str, dict[str, Any]] = {}
    zones = []
    for row in rows:
        key = "zone:" + row["zone_code"]
        fields, parts = _outline(row["geometry"])
        source = SourceRef(
            row["source_id"], str(credits[row["source_id"]]["retrieved_on"]), None
        )
        zones.append(ZoneFeature(key, row["name_en"], row["name_ar"], parts, source))
        arabic = _arabic_name(row, key)
        outlines[key] = {
            "feature_id": key,
            "name_segments": segments(row["name_en"], key),
            **({} if arabic is None else {"name_ar": arabic}),
            **fields,
            "source_id": source.source_id,
            "retrieval_date": source.retrieval_date,
        }
    try:
        found = multipart_zone_of_point((latitude, longitude), zones)
    except ValueError as error:
        raise ValueError(_closed(error)) from None
    return {
        "zone": {
            "state": found.state,
            "reason": found.reason,
            "shared_edge": found.shared_edge,
            "outlines": [outlines[key] for key in found.keys],
        },
        "sources": [
            record.model_dump()
            for record in _project_sources(
                [credits[source.source_id] for source in found.sources]
            )
        ],
    }


def _service_rows(
    read: LayerRead,
    table: str,
    query: str,
    shapes: Mapping[str, frozenset[str]],
) -> tuple[list[PointFeature], dict[str, dict[str, Any]], list[SourceRef]]:
    """The centres or stations, the credits, and the source of every row.

    Every row is checked: its kind, its source and the shape that its kind may
    have. A line or an outline stays in the credits and has no position.
    """
    rows = _keyed(read.rows(table, query), "feature_key")
    credits = _credits(read, table, rows)
    features = []
    looked = []
    for row in rows:
        kind = row["feature_kind"]
        if kind not in shapes:
            raise ValueError("input_type_invalid")
        source_id = row["source_id"]
        if type(source_id) is not str or source_id not in credits:
            raise ValueError("source_missing")
        position = _position(row["geometry"], shapes[kind], rail=table == RAIL_TABLE)
        period = row["period"] if "period" in row else None
        source = SourceRef(source_id, str(credits[source_id]["retrieved_on"]), period)
        looked.append(source)
        if position is None:
            continue
        features.append(
            PointFeature(
                row["feature_key"],
                row["name_en"],
                row["name_ar"],
                *position,
                source,
                kind,
            )
        )
    return features, credits, looked


def _keyed(rows: list[dict[str, Any]], field: str) -> list[dict[str, Any]]:
    """The rows, unless the key of one of them is blank text."""
    if any(type(row[field]) is str and row[field].strip() == "" for row in rows):
        raise ValueError("chain_refused")
    return rows


@lru_cache(maxsize=8192)
def _feature(geometry: str, rail: bool) -> dict[str, Any]:
    """One centre, station or line, decoded once; the stored text is the key."""
    return source_geometry(geometry, rail_plan=rail)


def _position(
    geometry: object, allowed: frozenset[str], *, rail: bool
) -> tuple[float, float] | None:
    """The position of a point; None of a line or an outline that is allowed."""
    if type(geometry) is not str:
        raise ValueError("source_geometry_invalid")
    try:
        decoded = _feature(geometry, rail)
    except Exception:
        raise ValueError("source_geometry_invalid") from None
    if decoded["type"] not in allowed:
        raise ValueError("source_geometry_invalid")
    if decoded["type"] != "Point":
        return None
    lon, lat = decoded["coordinates"]
    return float(lat), float(lon)


def _own_name(row: PointFeature) -> dict[str, Any]:
    """The feature's own published name; a missing one stays missing.

    A record identifier in the place of the name is no name.
    """
    english = row.name_en if row.name_en != row.key else None
    arabic = _arabic_name({"name_ar": row.name_ar}, row.key)
    return {
        "name_segments": segments(english, row.key) if english else None,
        **({} if arabic is None else {"name_ar": arabic}),
    }


def _nearest_slot(
    found: Any,
    rows: Sequence[PointFeature],
    credits: Mapping[str, dict[str, Any]],
    store: ReleaseStore,
    area_id: str,
    metric: str,
    facts: dict[str, Fact],
) -> dict[str, Any]:
    ids = []
    names = []
    by_key = {row.key: row for row in rows}
    for key in found.keys:
        row = by_key[key]
        fact = distance_fact(store, area_id, metric, key, found, row)
        facts[fact.fact_id] = fact
        ids.append(fact.fact_id)
        names.append(_own_name(row))
    return {
        "state": found.state,
        "reason": found.reason,
        "keys": list(found.keys),
        "names": names,
        "fact_ids": ids,
        "sources": _credit_list(credits, found.sources),
    }


def _within_slot(
    found: Any,
    credits: Mapping[str, dict[str, Any]],
    store: ReleaseStore,
    area_id: str,
    facts: dict[str, Fact],
) -> dict[str, Any]:
    items = []
    count_id = None
    if found.state != NO_COVERAGE:
        count = count_fact(store, area_id, found)
        facts[count.fact_id] = count
        count_id = count.fact_id
        for key, _unrounded, shown in found.items:
            metric_fact = facts.get(
                fact_id(
                    release_id=store.release_id,
                    metric_key="centre_distance",
                    geography={"kind": "area_shape", "area_id": area_id},
                    period=found.period,
                    qualifiers={"feature_key": key},
                )
            )
            if metric_fact is None:
                metric_fact = distance_fact(
                    store,
                    area_id,
                    "centre_distance",
                    key,
                    found,
                    None,
                    metres=shown,
                )
                facts[metric_fact.fact_id] = metric_fact
            items.append({"key": key, "fact_id": metric_fact.fact_id})
    return {
        "state": found.state,
        "reason": found.reason,
        "count_fact_id": count_id,
        "items": items,
        "sources": _credit_list(credits, found.sources),
    }


def _credits(
    read: LayerRead, table: str, rows: list[dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    if table not in read.declared:
        return {}
    credits: dict[str, dict[str, Any]] = {}
    for source_id in (None, *sorted({row["source_id"] for row in rows})):
        checked = read.checked(table, source_id)
        if isinstance(checked, str):
            raise ValueError(checked)
        credits = {source["source_id"]: source for source in checked[1]}
    return credits


def _credit_list(
    credits: Mapping[str, dict[str, Any]], sources: Sequence[SourceRef]
) -> list[dict[str, Any]]:
    ordered = []
    seen: set[str] = set()
    for source in sources:
        if source.source_id in seen or source.source_id not in credits:
            continue
        seen.add(source.source_id)
        ordered.append(credits[source.source_id])
    return [record.model_dump() for record in _project_sources(ordered)]


def _merged_sources(*groups: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[str, Mapping[str, Any]] = {}
    for group in groups:
        for record in group:
            merged.setdefault(str(record["sourceId"]), record)
    return [dict(merged[key]) for key in sorted(merged)]


def _fields(geometry: Any) -> dict[str, Any]:
    try:
        return polygon_fields(geometry)
    except Exception:
        raise ValueError("source_geometry_invalid") from None


def _outline(geometry: Any) -> tuple[dict[str, Any], tuple[Any, ...]]:
    """The wire form of one stored outline, and its parts for the point read."""
    try:
        return _decoded(geometry)
    except Exception:
        raise ValueError("source_geometry_invalid") from None


@lru_cache(maxsize=2048)
def _decoded(geometry: str) -> tuple[dict[str, Any], tuple[Any, ...]]:
    """Decoded and checked once: the stored text is the key, so a changed
    outline is read anew. No reader changes what is kept."""
    fields = polygon_fields(geometry)
    return fields, _parts(fields)


def _parts(fields: Mapping[str, Any]) -> tuple[Any, ...]:
    if "ring" in fields:
        polygons = [[fields["ring"]]]
    elif fields["geometry"]["type"] == "Polygon":
        polygons = [fields["geometry"]["coordinates"]]
    else:
        polygons = fields["geometry"]["coordinates"]
    return tuple(
        tuple(tuple((lat, lon) for lon, lat in ring) for ring in polygon)
        for polygon in polygons
    )


def _closed(error: ValueError) -> str:
    text = str(error)
    return _KEY_DUPLICATE.get(text, text)
