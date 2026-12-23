"""Fixed Public construction read on in-memory release projections (DAT-147)."""

import json
from collections.abc import Mapping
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
from eii_product.api.public_layers import (
    METRICS,
    MONTH_KEY,
    TABLES,
    LayerRead,
    segments,
    source_geometry,
)
from eii_product.api.release import _project_sources
from eii_product.api.results import wire_fact

_LAYER = "construction_pipeline"
_METRIC = METRICS[_LAYER]
_TABLE = TABLES[_LAYER]
_DOCUMENT_TYPE = "building_permit"
_PERMIT_TYPE = "New Building"
_BUILDING_TYPE = "all"


@dataclass(frozen=True)
class CreditedLineage(Lineage):
    """C18 input with the source registry fields needed by the Evidence drawer."""

    url: str
    kind: str
    licence_basis: str
    terms_words: str
    terms_read_on: str
    lineage_ref: str = ""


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
    if any(row.document_type != _DOCUMENT_TYPE for row in rows):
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
    official_ref = published.lineage_ref or "lin_" + permit.table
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


def _permit_fact(
    permit: ReleasedPermit,
    release: str,
    geography: dict[str, str],
    value: int | None,
    ref: str,
    status: str,
    caveats: list[str],
    provenance: str = "public",
) -> Fact:
    return Fact.model_validate(
        dict(
            fact_id=fact_id(
                release_id=release,
                metric_key=_METRIC,
                geography=geography,
                period=permit.period,
                qualifiers=_qualifiers(permit),
            ),
            value=value,
            unit="count",
            period=permit.period,
            geography=geography,
            provenance=provenance,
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


def _bindings(
    permit: ReleasedPermit,
    release: str,
    official_ref: str,
    result: Result,
) -> list[dict[str, Any]]:
    """Bind both counts to the same published period and document grain."""

    def bind(
        geography: dict[str, str],
        value: int | None,
        ref: str,
        status: str,
        caveats: list[str],
    ) -> dict[str, Any]:
        fact = _permit_fact(
            permit, release, geography, value, ref, status, caveats, result.provenance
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


def _qualifiers(permit: ReleasedPermit) -> dict[str, str]:
    return {
        "source_table": permit.table,
        "breakdown_key": json.dumps(
            [permit.document_type, permit.permit_type, permit.building_type],
            separators=(",", ":"),
            ensure_ascii=False,
        ),
    }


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


def _credited(
    ctx: LayerRead, table: str, rows: list[dict[str, Any]]
) -> dict[str, CreditedLineage]:
    """Require the row's own source to belong to its release table."""
    credits = {}
    for key in sorted({row["source_id"] for row in rows}):
        checked = ctx.checked(table, key)
        if isinstance(checked, str):
            ctx.withheld.append({"reason_key": checked})
            return {}
        chain, sources = checked
        ctx.credit(sources)
        src = next(s for s in sources if s["source_id"] == key)
        credits[key] = CreditedLineage(
            key,
            src["publisher"],
            src["title"],
            src["licence"],
            str(src["retrieved_on"]),
            src["sha256"],
            chain.method,
            chain.version,
            src["url"],
            src["kind"],
            src["licence_basis"],
            src["terms_words"],
            src["terms_read_on"],
            chain.lineage_ref,
        )
    return credits


def _polygon(rings: list[Any]) -> PolygonShape:
    return PolygonShape(
        tuple(tuple((float(y), float(x)) for x, y in ring) for ring in rings)
    )


def _boundary(row: dict[str, Any], credit: CreditedLineage) -> Geography:
    geometry = source_geometry(row["geometry"])
    parts = geometry["coordinates"]
    if geometry["type"] == "Polygon":
        parts = [parts]
    return Geography(
        "municipality:" + row["municipality_code"], tuple(map(_polygon, parts)), credit
    )


def _estimate(
    ctx: LayerRead,
    area: Mapping[str, Any],
    boundaries: tuple[Geography, ...],
    permits: dict[str, ReleasedPermit],
) -> dict[str, Any] | str:
    outline = area["outline"]
    shape = _polygon(outline["coordinates"])
    hits = [
        part for part in shape_overlap(shape, boundaries) if part.intersection_m2 > 0
    ]
    if len(hits) > 1:
        return "multiple_municipalities"
    if not hits or hits[0].code not in permits:
        return "NO_DATA"
    permit = permits[hits[0].code]
    result = read_construction_pipeline(
        shape,
        boundaries,
        (permit,),
        area_id=area["area_id"],
        release_id=ctx.store.release_id,
    )
    if result["status"] != "ok":
        raise ValueError("chain_refused")
    drawn: dict[str, Any] = result["payload"]["layers"][0]["features"][1]
    fact = Fact.model_validate(result["registry"]["facts"][1]["fact"])
    ctx.facts[fact.fact_id] = fact
    drawn.update(
        source_id=permit.lineage.source_id,
        boundary_source_id=hits[0].geometry_lineage.source_id,
    )
    return drawn


def permit_layer(
    ctx: LayerRead,
    month: str | None,
    area: Mapping[str, Any] | None,
) -> dict[str, Any]:
    rows = ctx.rows(
        _TABLE,
        "construction_pipeline_permits",
        document_type=_DOCUMENT_TYPE,
        permit_type=_PERMIT_TYPE,
        building_type=_BUILDING_TYPE,
    )
    months = sorted({r["period"] for r in rows if MONTH_KEY.fullmatch(r["period"])})
    if month is None and months:
        month = months[-1]
    if month not in months:
        return ctx.response([], months=months)
    selected = [row for row in rows if row["period"] == month]
    municipalities = ctx.rows("municipality", "construction_pipeline_municipalities")
    counts = _credited(ctx, _TABLE, selected)
    borders = _credited(ctx, "municipality", municipalities)
    if ctx.withheld or not municipalities:
        return ctx.response([])
    permits = {
        "municipality:" + r["municipality_code"]: ReleasedPermit(
            "municipality:" + r["municipality_code"],
            r["period"],
            r["document_type"],
            r["permit_type"],
            r["building_type"],
            r["document_count"],
            counts[r["source_id"]],
            _TABLE,
        )
        for r in selected
    }
    return _municipalities(ctx, municipalities, borders, permits, area, months, month)


def _municipalities(
    ctx: LayerRead,
    municipalities: list[dict[str, Any]],
    borders: dict[str, CreditedLineage],
    permits: dict[str, ReleasedPermit],
    area: Mapping[str, Any] | None,
    months: list[str],
    month: str | None,
) -> dict[str, Any]:
    """Keep every released outline even where the selected month has a gap."""
    boundaries = tuple(_boundary(r, borders[r["source_id"]]) for r in municipalities)
    features = []
    missing = []
    outlines = {}
    for boundary, row in zip(boundaries, municipalities, strict=True):
        code = boundary.code
        name = segments(row["name_en"], code)
        key = row["source_id"]
        if code in permits:
            permit = permits[code]
            fact = _permit_fact(
                permit,
                ctx.store.release_id,
                {"kind": "public", "public_code": code},
                permit.document_count,
                permit.lineage.lineage_ref,
                "observed",
                [],
            )
            ctx.facts[fact.fact_id] = fact
            feature = _feature(wire_fact(fact), boundary.parts, code)
            feature.update(
                name_segments=name,
                source_id=permit.lineage.source_id,
                boundary_source_id=key,
                evidence_status="observed",
            )
            features.append(feature)
            identifier = feature["feature_id"]
        else:
            identifier = "missing-" + code
            missing.append(
                dict(
                    feature_id=identifier,
                    name_segments=name,
                    reason_key="missing_input",
                    geometry=source_geometry(row["geometry"]),
                )
            )
        outlines[identifier] = dict(
            source_id=key,
            sha256=borders[key].sha256,
            name_ar=segments(row["name_ar"], code),
        )
    credit = boundaries[0].lineage
    fields: dict[str, Any] = dict(
        month=month,
        months=months,
        not_ranked=missing,
        boundaries=outlines,
        boundary_method=f"{credit.method}@{credit.method_version}",
    )
    selected_id = None
    if area is not None:
        result = _estimate(ctx, area, boundaries, permits)
        if isinstance(result, str):
            fields["area_reason"] = result
        else:
            features.append(result)
            selected_id = result["feature_id"]
    body = ctx.response(features, **fields)
    if selected_id:
        body["payload"]["selected_feature_id"] = selected_id
    return body
