"""The closed point read: the zones that hold the point of one area identifier.

A person's choice alone calls it; no model is offered it. The identifier encodes
a position, so nothing here puts it, or the point, into a result or an error.
"""

from collections.abc import Mapping
from dataclasses import replace
from typing import Any, cast

from eii_core.calc.point_reads import (
    NO_COVERAGE,
    SourceRef,
    ZoneFeature,
    multipart_zone_of_point,
)
from eii_product.api.public_layers import (
    LayerRead,
    _arabic_name,
    polygon_fields,
    segments,
)
from eii_product.api.release import _project_sources
from eii_product.api.results import PublicResult
from eii_product.store.protocol import ReleaseStore
from eii_product.tools.areas import INVALID_ARGUMENT, parse_area_id
from eii_product.tools.make_area import (
    RELEASE_MODE,
    ArgumentError,
    MakeAreaContext,
    decode_area,
)

POINT_KEY = "point_context"
ZONE_TABLE = "zone"
QUERY_NAMES = (
    "make_area_grid_cells",
    "make_area_municipalities",
    "public_release_manifest",
    "layer_zone_geometry",
    "public_lineage_for_table",
    "sector_facts_sources",
)


def point_context(
    store: ReleaseStore, area_id: str, context: MakeAreaContext
) -> PublicResult:
    """Reproduce the pin through ``decode_area``, then read its holding zones."""
    if "shape_id" in parse_area_id(area_id, store.release_id):
        raise ArgumentError(INVALID_ARGUMENT)
    # The point layers of an area answer are not part of this read.
    decoded = decode_area(
        store, area_id, replace(context, point_snapshot=None, public_points=None)
    )
    if decoded.status == RELEASE_MODE:
        raise ValueError("not_public")
    if decoded.status != "OK" or decoded.payload is None:
        reason = "outside_land" if decoded.status == "OUT_OF_SCOPE" else decoded.reason
        return PublicResult(POINT_KEY, decoded.status, store.release_id, reason=reason)
    point = cast(Mapping[str, Any], decoded.payload["record"])["request"]["point"]
    payload = _zones(store, float(point["latitude"]), float(point["longitude"]))
    covered = payload["zone"]["state"] != NO_COVERAGE
    return PublicResult(
        POINT_KEY,
        "OK" if covered else "NO_DATA",
        store.release_id,
        payload,
        reason=None if covered else "missing_input",
    )


def _zones(store: ReleaseStore, latitude: float, longitude: float) -> dict[str, Any]:
    """Every zone row is checked, also one that does not hold the point."""
    read = LayerRead(store, POINT_KEY)
    rows = read.rows(ZONE_TABLE, "layer_zone_geometry")
    credits = _credits(read, rows)
    outlines: dict[str, dict[str, Any]] = {}
    zones = []
    for row in rows:
        key = "zone:" + row["zone_code"]
        fields = _fields(row["geometry"])
        source = SourceRef(
            row["source_id"], str(credits[row["source_id"]]["retrieved_on"]), None
        )
        zones.append(
            ZoneFeature(key, row["name_en"], row["name_ar"], _parts(fields), source)
        )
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
        if str(error) == "feature_key_duplicate":
            raise ValueError("duplicate_feature_key") from None
        raise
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


def _credits(read: LayerRead, rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """The registry row of each cited source, from the table's checked chain.

    A declared table needs its chain even without rows; only a sealed omission
    has none.
    """
    if ZONE_TABLE not in read.declared:
        return {}
    credits: dict[str, dict[str, Any]] = {}
    for source_id in (None, *sorted({row["source_id"] for row in rows})):
        checked = read.checked(ZONE_TABLE, source_id)
        if isinstance(checked, str):
            raise ValueError(checked)
        credits = {source["source_id"]: source for source in checked[1]}
    return credits


def _fields(geometry: Any) -> dict[str, Any]:
    """The outline as the layers send it; one reason for whatever breaks it."""
    try:
        return polygon_fields(geometry)
    except Exception:
        raise ValueError("source_geometry_invalid") from None


def _parts(fields: Mapping[str, Any]) -> tuple[Any, ...]:
    """Each polygon with its holes, turned from longitude first to latitude first."""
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
