"""Fixed Public construction read on in-memory release projections (DAT-147)."""

import json
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal
from typing import Any

from eii_core.calc.apportion import Lineage, Result, Row, apportion
from eii_core.calc.shape_overlap import (
    Geography,
    MultiPolygonShape,
    PolygonShape,
    shape_overlap,
)
from eii_core.calc.source_geometry import validate_source_geometry
from eii_core.facts import PERMIT_AREA_LINEAGE, Fact, fact_id, validate_chain
from eii_product.api.public_layers import METRICS, segments
from eii_product.api.release import _project_sources
from eii_product.api.results import wire_fact

_LAYER = "construction_pipeline"
_METRIC = METRICS[_LAYER]


@dataclass(frozen=True)
class CreditedLineage(Lineage):
    """C18 input with the source registry fields needed by the Evidence drawer."""

    url: str
    kind: str
    licence_basis: str
    terms_words: str
    terms_read_on: str


@dataclass(frozen=True)
class ReleasedPermit:
    """One released document_count at the published grain of section 7.3."""

    municipality_code: str
    period: str
    document_type: str
    permit_type: str
    building_type: str
    document_count: int
    lineage: CreditedLineage
    table: str
    split: str = "total"
    provenance: str = "public"


def read_construction_pipeline(
    shape: PolygonShape | MultiPolygonShape,
    geographies: tuple[Geography, ...],
    rows: tuple[ReleasedPermit, ...],
    *,
    area_id: str,
    release_id: str,
) -> dict[str, Any]:
    """Read the supplied permit series without selecting by intersection size."""
    # C18 keeps misses in its source tuple. DAT-147 can name only one.
    if rows[1:]:
        return {"status": "REFUSED", "reason": "multiple_municipalities"}
    if any(row.document_type != "building_permit" for row in rows):
        return {"status": "REFUSED", "reason": "document_type"}
    overlaps = shape_overlap(shape, geographies)
    matches = [
        (row, geo, overlap)
        for row in rows
        for geo, overlap in zip(geographies, overlaps, strict=True)
        if overlap.code == row.municipality_code
    ]
    if rows and (not matches or matches[1:]):
        return {"status": "REFUSED", "reason": "municipality_boundary"}
    inputs = tuple(
        Row(
            overlap.code,
            "official",
            row.table,
            _METRIC,
            Decimal(row.document_count),
            overlap.area_m2,
            overlap.intersection_m2,
            row.lineage,
            overlap.geometry_lineage,
            provenance=row.provenance,
            split=row.split,
        )
        for row, _, overlap in matches
    )
    result = apportion(inputs, area_id)
    if result.status == "APPORTIONED":
        permit, boundary, _ = matches[0]
        return _resolved_layer(shape, boundary, permit, result, release_id)
    return {"status": result.status}


def _resolved_layer(
    shape: PolygonShape | MultiPolygonShape,
    boundary: Geography,
    permit: ReleasedPermit,
    result: Result,
    release_id: str,
) -> dict[str, Any]:
    """Resolve both the published and the runtime chain before emitting either."""
    if not isinstance(boundary.lineage, CreditedLineage):
        return {"status": "REFUSED", "reason": "credit_missing"}

    published = permit.lineage
    sources = [_source(published), _source(boundary.lineage)]
    official_ref = "lin_" + permit.table
    lines = []
    for ref, method, version, source_ids in (
        (
            official_ref,
            published.method,
            published.method_version,
            [published.source_id],
        ),
        (
            PERMIT_AREA_LINEAGE,
            result.method,
            result.method_version,
            [s["source_id"] for s in sources],
        ),
    ):
        transform = (
            "eii_core.calc.apportion.apportion"
            if ref == PERMIT_AREA_LINEAGE
            else method
        )
        links = [
            dict(
                lineage_id=ref,
                table_name=permit.table,
                source_id=source_id,
                input_class="public",
                transform=f"{transform}@{version}",
            )
            for source_id in source_ids
        ]
        problem = validate_chain(ref, links, sources, require_credit=True)
        if problem:
            return {"status": "REFUSED", "reason": problem}
        lines.append(
            dict(
                lineageId=ref,
                releaseId=release_id,
                tableName=permit.table,
                method=method,
                methodVersion=version,
                sourceIds=source_ids,
                inputClasses=["public"],
            )
        )
    registry = dict(
        releases=[dict(releaseId=release_id)],
        tables=[dict(releaseId=release_id, tableName=permit.table)],
        facts=_bindings(permit, release_id, official_ref, result),
        lineages=lines,
        sources=[s.model_dump() for s in _project_sources(sources)],
    )
    return _layer(shape, boundary, permit, result, registry)


def _layer(
    shape: PolygonShape | MultiPolygonShape,
    boundary: Geography,
    permit: ReleasedPermit,
    result: Result,
    registry: dict[str, Any],
) -> dict[str, Any]:
    """Place the official and inferred figures on their respective polygons."""
    parts = (shape,) if isinstance(shape, PolygonShape) else shape.parts
    published, allocated = registry["facts"]
    official = _feature(published["fact"], boundary.parts, permit.municipality_code)
    drawn = _feature(allocated["fact"], parts, result.apportioned_from[0])
    drawn.update(
        apportioned_from=result.apportioned_from[0],
        evidence_status=result.evidence_status,
        method_id=f"{result.method}@{result.method_version}",
    )
    official["evidence_status"] = "observed"
    return {
        "status": "ok",
        "registry": registry,
        "payload": {
            "layers": [
                dict(
                    key=_LAYER,
                    visible=True,
                    source_chain_fact_id=official["fact_id"],
                    source_id=permit.lineage.source_id,
                    features=[official, drawn],
                )
            ],
            "selected_feature_id": drawn["feature_id"],
            "gazetteer_points": [],
            "sources": [
                dict(
                    source,
                    attribution=segments(source["datasetOrPage"], source["sourceId"]),
                    publisher=segments(source["publisher"], source["sourceId"]),
                )
                for source in registry["sources"]
            ],
        },
    }


def _source(lineage: CreditedLineage) -> dict[str, Any]:
    """Recover the registry fields from the supplied release projection."""
    return dict(
        asdict(lineage),
        title=lineage.page,
        retrieved_on=date.fromisoformat(lineage.retrieved),
    )


def _bindings(
    permit: ReleasedPermit,
    release: str,
    official_ref: str,
    result: Result,
) -> list[dict[str, Any]]:
    """Bind both counts to the same published period and document grain."""
    qualifiers = {
        "source_table": permit.table,
        "breakdown_key": json.dumps(
            [permit.document_type, permit.permit_type, permit.building_type],
            separators=(",", ":"),
            ensure_ascii=False,
        ),
    }

    def bind(
        geography: dict[str, str],
        value: int | None,
        ref: str,
        status: str,
        caveats: list[str],
    ) -> dict[str, Any]:
        fact = Fact.model_validate(
            dict(
                fact_id=fact_id(
                    release_id=release,
                    metric_key=_METRIC,
                    geography=geography,
                    period=permit.period,
                    qualifiers=qualifiers,
                ),
                value=value,
                unit="count",
                period=permit.period,
                geography=geography,
                provenance=result.provenance,
                input_classes=["public"],
                evidence_status=status,
                reliability="not_applicable",
                coverage_keys=[],
                caveat_keys=caveats,
                label_en="Building permits",
                label_ar="رخص البناء",
                lineage_ref=ref,
                release_id=release,
            )
        )
        return dict(fact=wire_fact(fact), metricKey=_METRIC, presentation="ordinary")

    official = {"kind": "public", "public_code": permit.municipality_code}
    area = {
        "kind": result.geography_kind,
        "area_id": result.area_shape,
        "apportioned_from": result.apportioned_from[0],
    }
    return [
        bind(official, permit.document_count, official_ref, "observed", []),
        bind(
            area,
            result.value,
            PERMIT_AREA_LINEAGE,
            result.evidence_status,
            [result.caveat],
        ),
    ]


def _feature(
    fact: dict[str, Any], parts: tuple[PolygonShape, ...], code: str
) -> dict[str, Any]:
    """Preserve each ring and part in GeoJSON longitude-latitude order."""
    polygons = [
        [[[lon, lat] for lat, lon in ring] for ring in part.rings] for part in parts
    ]
    geometry = (
        {"type": "MultiPolygon", "coordinates": polygons}
        if polygons[1:]
        else {"type": "Polygon", "coordinates": polygons[0]}
    )
    return dict(
        feature_id="permit-" + fact["fact_id"],
        fact_id=fact["fact_id"],
        metric_key=_METRIC,
        provenance=fact["provenance"],
        subject="statistic",
        geometry_kind="fill",
        geography_code=code,
        geometry=validate_source_geometry(geometry),
    )
