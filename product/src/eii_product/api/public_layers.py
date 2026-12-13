"""Fixed Public layer reads. Classes and hero eligibility come only from core."""

import re
from collections.abc import Mapping
from decimal import Decimal
from typing import Any, cast

from eii_core.calc.facts import CalculationFact
from eii_core.calc.firms_per_tower import CLASS_KEYS
from eii_core.calc.layer_classes import equal_count_classes
from eii_core.calc.public_methods import AnnualEnergy, reliability, zone_momentum
from eii_core.calc.source_geometry import validate_source_geometry
from eii_core.facts import Fact, fact_id, validate_chain
from eii_product.api.results import wire_fact
from eii_product.store.protocol import ReleaseStore
from eii_product.tools.make_area import PublicPoint
from eii_product.tools.public_context_tools import chain, read
from eii_product.tools.sector_facts import Context, Inputs

PUBLIC_LAYER_KEYS = (
    "public_places",
    "land_prices",
    "rail_plan",
    "health_centres",
    "zoning",
    "commercial_points",
    "address_points",
    "parcels",
    "landmarks",
    "fdi_projects",
    "property_prices",
    "night_lights",
    "zone_electricity_growth",
)
# The same closed point/listing set the browser filters. Source-geography
# layers (including point-shaped rail features) never enter this snapshot.
PUBLIC_POINT_LAYER_KEYS = (
    "public_places",
    "commercial_points",
    "address_points",
    "landmarks",
    "fdi_projects",
)


def public_point_snapshot(store: ReleaseStore) -> Mapping[str, tuple[PublicPoint, ...]]:
    """Use the serving release's fixed reads and exact emitted feature IDs.

    Called only after successful make_area validation/geometry. No request may
    supply these points, and a read refusal propagates through the result boundary.
    """
    result = {}
    for key in PUBLIC_POINT_LAYER_KEYS:
        body = read_layer(store, key)
        features = body["payload"]["layers"][0]["features"]
        result[key] = tuple(
            (
                feature["feature_id"],
                Decimal(str(feature["position"][1])),
                Decimal(str(feature["position"][0])),
            )
            for feature in features
            if feature["geometry_kind"] == "point" and "position" in feature
        )
    return result


TABLES = {
    "public_places": "pub_place",
    "land_prices": "pub_land_price",
    "rail_plan": "pub_rail_plan",
    "health_centres": "pub_health_centre",
    "zoning": "pub_zoning",
    "commercial_points": "pub_poi_comm",
    "address_points": "pub_address_point",
    "parcels": "pub_parcel",
    "landmarks": "gazetteer",
    "fdi_projects": "fdi_projects",
    "property_prices": "pub_property_sale",
    "night_lights": "pub_night_lights",
    "zone_electricity_growth": "pub_zone_utility",
}
METRICS = {
    "public_places": "place_listing",
    "land_prices": "guide_price_class",
    "rail_plan": "rail_feature",
    "health_centres": "health_centre_name",
    "zoning": "permitted_use",
    "commercial_points": "poi_category",
    "address_points": "address_zone",
    "parcels": "parcel_area",
    "landmarks": "landmark_name",
    "fdi_projects": "fdi_company",
    "property_prices": "district_sale",
    "night_lights": "radiance_class",
    "zone_electricity_growth": "electricity_growth_class",
}


def segments(value: str, record: str) -> list[dict[str, str]]:
    # Published strings with digits are references, never silently stripped names.
    if any(c.isdecimal() for c in value):
        return [
            {
                "kind": "reference",
                "referenceKind": "published_text",
                "value": value,
                "recordId": record,
            }
        ]
    return [{"kind": "plain", "text": value}]


def announced_kind(value: str) -> str:
    """Copy the source precision; do not invent a missing month or day."""
    patterns = (
        ("calendar_year", r"[1-9][0-9]{3}"),
        ("calendar_month", r"[1-9][0-9]{3}-(?:0[1-9]|1[0-2])"),
        (
            "calendar_date",
            r"[1-9][0-9]{3}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])",
        ),
    )
    for kind, pattern in patterns:
        if re.fullmatch(pattern, value):
            return kind
    raise ValueError("announced_invalid")


def source_geometry(value: str) -> dict[str, Any]:
    """Decode without dropping, reordering or simplifying source vertices."""
    import shapely

    shape = shapely.from_wkb(bytes.fromhex(value))
    interface = shape.__geo_interface__

    def lists(item: Any) -> Any:
        return (
            [lists(child) for child in item]
            if isinstance(item, (tuple, list))
            else item
        )

    geometry = {
        "type": interface["type"],
        "coordinates": lists(interface["coordinates"]),
    }
    return validate_source_geometry(geometry)


def polygon_fields(value: str) -> dict[str, Any]:
    geometry = source_geometry(value)
    # Keep the existing simple-ring wire shape byte-identical. The closed
    # geometry member represents holes and every part when a ring cannot.
    if geometry["type"] == "Polygon":
        ring, *holes = geometry["coordinates"]
        if not holes:
            return {"ring": ring}
    if geometry["type"] not in ("Polygon", "MultiPolygon"):
        raise ValueError("source_geometry_invalid")
    return {"geometry": geometry}


class LayerRead:
    def __init__(self, store: ReleaseStore, key: str):
        self.store = store
        self.key = key
        self.facts: dict[str, Fact] = {}
        self.sources: dict[str, dict[str, Any]] = {}

    def fact(
        self,
        table: str,
        metric: str,
        value: Any,
        unit: str,
        period: str,
        code: str,
        qualifiers: Mapping[str, str] | None = None,
        caveats: tuple[str, ...] = (),
        source_id: str | None = None,
    ) -> Fact | None:
        try:
            source, lines, sources = chain(self.store, table)
        except ValueError:
            return None
        if validate_chain(source.lineage_ref, lines, sources) is not None:
            return None
        if source_id is not None and source_id not in {
            line["source_id"] for line in lines if line["table_name"] == table
        }:
            return None
        geography = {"kind": "public", "public_code": code}
        identifier = fact_id(
            release_id=self.store.release_id,
            metric_key=metric,
            geography=geography,
            period=period,
            qualifiers=qualifiers or {},
        )
        fact = Fact.model_validate(
            dict(
                fact_id=identifier,
                value=value,
                unit=unit,
                period=period,
                geography=geography,
                provenance="public",
                input_classes=["public"],
                evidence_status="observed",
                reliability=reliability(None),
                coverage_keys=[],
                caveat_keys=list(caveats),
                label_en="Published layer value",
                label_ar="قيمة الطبقة المنشورة",
                lineage_ref=source.lineage_ref,
                release_id=self.store.release_id,
            )
        )
        self.facts[fact.fact_id] = fact
        for src in sources:
            self.sources[src["source_id"]] = {
                "sourceId": src["source_id"],
                "attribution": segments(src["title"], src["source_id"]),
                "publisher": segments(src["publisher"], src["source_id"]),
                "datasetOrPage": src["title"],
                "licenceOrTerms": src["licence"],
                "retrievalDate": str(src["retrieved_on"]),
            }
        return fact

    def feature(
        self, identifier: str, fact: Fact, metric: str, **fields: Any
    ) -> dict[str, Any]:
        return dict(
            feature_id=identifier,
            metric_key=metric,
            provenance="public",
            fact_id=fact.fact_id,
            subject="statistic",
            geometry_kind="fill",
            **fields,
        )

    def response(self, features: list[dict[str, Any]], **fields: Any) -> dict[str, Any]:
        if self.key in {"night_lights", "land_prices", "zone_electricity_growth"}:
            if any(feature.get("class_id") not in CLASS_KEYS for feature in features):
                raise ValueError("class_missing")
            for group in fields.get("class_breaks", []):
                if set(group) != {"group_key", "breaks"} or any(
                    set(band) != {"class_id", "fact_id"} for band in group["breaks"]
                ):
                    raise ValueError("class_break_invalid")
        layer = dict(
            key=self.key,
            visible=True,
            source_chain_fact_id=next(iter(self.facts), ""),
            source_id=next(iter(self.sources), ""),
            features=features,
            **fields,
        )
        payload: dict[str, Any] = {
            "layers": [layer],
            "sources": list(self.sources.values()),
            "gazetteer_points": [],
        }
        return {
            "status": "ok" if features else "NO_DATA",
            "facts": [wire_fact(f) for f in self.facts.values()],
            "coverage_report": {"counts": {}},
            "payload": payload,
        }


def class_group(
    features: list[dict[str, Any]], facts: Mapping[str, Fact], group: str | None
) -> dict[str, Any]:
    classes = equal_count_classes(
        [
            (f["feature_id"], cast(Decimal | int, facts[f["fact_id"]].value))
            for f in features
        ]
    )
    by = {f["feature_id"]: f for f in features}
    for f in features:
        f["class_id"] = classes.classes[f["feature_id"]]
    return {
        "group_key": group,
        "breaks": [
            {"class_id": b.class_key, "fact_id": by[b.boundary_key]["fact_id"]}
            for b in classes.breaks
        ],
    }


def read_layer(
    store: ReleaseStore, key: str, month_key: str | None = None
) -> dict[str, Any]:
    ctx = LayerRead(store, key)
    if key == "zone_electricity_growth":
        return hero(ctx)
    if key == "land_prices":
        return land(ctx)
    if key == "night_lights":
        months = read(store, "layer_night_lights_months")
        if month_key is None:
            # Queries return key order; the latest published string is the declared default.
            month_key = months[-1]["period"] if months else None
        rows = (
            read(store, "layer_night_lights", month_key=month_key) if month_key else []
        )
        features = []
        from h3 import get_resolution, int_to_str

        for row in rows:
            if row["radiance"] is None:
                continue
            f = ctx.fact(
                "pub_night_lights",
                "radiance_class",
                row["radiance"],
                "radiance_nw_cm2_sr",
                row["period"],
                "cell:" + str(row["cell"]),
                caveats=("night_lights_not_activity",),
                source_id=row["source_id"],
            )
            if f:
                feature = ctx.feature(
                    "night:" + str(row["cell"]),
                    f,
                    "radiance_class",
                    cell=int_to_str(row["cell"]),
                    resolution=get_resolution(int_to_str(row["cell"])),
                )
                feature["geometry_kind"] = "hex"
                features.append(feature)
        body = ctx.response(
            features,
            **(
                {"class_breaks": [class_group(features, ctx.facts, None)]}
                if features
                else {}
            ),
        )
        if features:
            body["payload"]["night"] = {
                "month": month_key,
                "direction": "higher",
                "class_id": features[0]["class_id"],
                "unit": "radiance_nw_cm2_sr",
                "caveat_key": "night_lights_not_activity",
            }
        return body
    return ordinary(ctx)


def land(ctx: LayerRead) -> dict[str, Any]:
    geometry = {
        r["district_key"]: r for r in read(ctx.store, "layer_district_geometry")
    }
    features = []
    for row in read(ctx.store, "layer_land_prices"):
        district = geometry.get(row["district_key"])
        if district is None or row["guide_price"] is None:
            continue
        identifier = (
            "land:"
            + row["use_category"]
            + ":"
            + row["district_key"].removeprefix("INVENTED-district-")
        )
        f = ctx.fact(
            "pub_land_price",
            "guide_price_class",
            row["guide_price"],
            "qar_per_ft2",
            row["period"],
            "district:" + row["district_key"],
            {"use_category": row["use_category"], "price_basis": row["price_basis"]},
            source_id=row["source_id"],
        )
        if f:
            feature = ctx.feature(
                identifier,
                f,
                "guide_price_class",
                class_group=row["use_category"],
                **polygon_fields(district["geometry"]),
                name_segments=segments(district["name_en"], identifier),
            )
            features.append(feature)
    groups = []
    for use in sorted({f["class_group"] for f in features}):
        groups.append(
            class_group(
                [f for f in features if f["class_group"] == use], ctx.facts, use
            )
        )
    return ctx.response(features, **({"class_breaks": groups} if groups else {}))


def hero(ctx: LayerRead) -> dict[str, Any]:
    calc_ctx = Context(
        ctx.store,
        Inputs(activity="INVENTED", topic="zone_momentum", geography="national"),
    )
    rows = read(ctx.store, "sector_facts_utility", periods=["2021", "2025"])
    totals = read(ctx.store, "sector_facts_utility_national", periods=["2021", "2025"])

    def energy(row: Mapping[str, Any], national: bool = False) -> AnnualEnergy:
        code = "national" if national else "zone:" + row["zone_code"]
        reading = calc_ctx.measure(row, "pub_zone_utility", "value", "kwh", code)
        return AnnualEnergy(
            code,
            {"2021": 2021, "2025": 2025}[row["period"]],
            reading.value,
            national or row["completeness"] == "complete",
            reading,
        )

    national = {r["period"]: energy(r, True) for r in totals}
    result = cast(
        dict[str, Any],
        zone_momentum([energy(r) for r in rows], national["2021"], national["2025"]),
    )
    features = []
    not_ranked = []
    for zone in read(ctx.store, "layer_zone_geometry"):
        key = "zone:" + zone["zone_code"]
        values = result["zones"].get(key)
        ratio = values.get("ranked_ratio") if isinstance(values, dict) else None
        geometry = polygon_fields(zone["geometry"])
        name = segments(zone["name_en"], key)
        if isinstance(values, dict) and values["ranked_unrounded"] is True:
            built = calc_ctx.calculated(
                cast(CalculationFact, ratio),
                qualifiers={"utility": "electricity"},
                caveats=("activity_proxy_not_population",),
            )
            if built:
                # Register its verified chain and preserve the calculator's fact unchanged.
                registered = ctx.fact(
                    "pub_zone_utility",
                    "ranked_ratio",
                    built.value,
                    built.unit,
                    built.period,
                    key,
                    {"utility": "electricity"},
                )
                if registered:
                    ctx.facts.pop(registered.fact_id)
                ctx.facts[built.fact_id] = built
                features.append(
                    ctx.feature(
                        key,
                        built,
                        "electricity_growth_class",
                        **geometry,
                        name_segments=name,
                    )
                )
        else:
            reason = (
                "below_ranking_floor"
                if isinstance(ratio, CalculationFact)
                else (
                    "missing_input"
                    if values is None
                    else getattr(values, "reason", "no_denominator")
                )
            )
            not_ranked.append(
                dict(feature_id=key, **geometry, reason_key=reason, name_segments=name)
            )
    return ctx.response(
        features,
        not_ranked=not_ranked,
        **(
            {"class_breaks": [class_group(features, ctx.facts, None)]}
            if features
            else {}
        ),
    )


def ordinary(ctx: LayerRead) -> dict[str, Any]:
    key = ctx.key
    table = TABLES[key]
    rows = [(table, r) for r in read(ctx.store, "layer_" + key)]
    if key == "public_places":
        rows.extend(
            ("pub_place_fsq", r) for r in read(ctx.store, "layer_public_places_fsq")
        )
    districts = (
        {r["district_key"]: r for r in read(ctx.store, "layer_district_geometry")}
        if key == "property_prices"
        else {}
    )
    features = []
    for table, row in rows:
        identifier = str(
            next(
                row[k]
                for k in (
                    "place_id",
                    "fsq_place_id",
                    "feature_key",
                    "place_key",
                    "project_key",
                    "district_key",
                )
                if k in row
            )
        )
        period = row.get("period") or "published"
        value = (
            row.get("name") or row.get("name_en") or row.get("company") or identifier
        )
        unit = "published_text"
        if key == "parcels":
            value, unit = row["area_m2"], "square_metre"
        if key == "property_prices":
            value, unit = row["median_price_per_m2"], "qar_per_m2"
        if value is None:
            continue
        if unit == "published_text" and not any(c.isdecimal() for c in str(value)):
            source, _, _ = chain(ctx.store, table)
            value, unit = source.retrieved, "calendar_date"
        fact = ctx.fact(
            table,
            METRICS[key],
            value,
            unit,
            period,
            (
                "district:"
                if key == "property_prices"
                else "place:"
                if key
                in {"public_places", "commercial_points", "landmarks", "health_centres"}
                else "feature:"
            )
            + identifier,
            source_id=row["source_id"],
        )
        if fact is None:
            continue
        feature = ctx.feature(
            key + ":" + identifier,
            fact,
            METRICS[key],
            name_segments=segments(
                str(
                    row.get("name")
                    or row.get("name_en")
                    or row.get("company")
                    or identifier
                ),
                identifier,
            ),
        )
        if key == "property_prices":
            district = districts.get(row["district_key"])
            if district is None:
                continue
            feature.update(polygon_fields(district["geometry"]))
        elif "geometry" in row:
            geometry = source_geometry(row["geometry"])
            if geometry["type"] == "Point":
                feature.update(
                    geometry_kind="point",
                    subject="place",
                    position=geometry["coordinates"],
                )
            elif geometry["type"] == "LineString":
                feature.update(geometry_kind="line", path=geometry["coordinates"])
            else:
                feature.update(
                    geometry_kind="outline", **polygon_fields(row["geometry"])
                )
        else:
            feature.update(
                geometry_kind="point",
                subject="place",
                position=[
                    float(row["lng"] if key == "fdi_projects" else row["lon"]),
                    float(row["lat"]),
                ],
            )
        if key == "rail_plan" and feature["geometry_kind"] == "point":
            feature["status_key"] = "planned"
        if key == "zoning":
            feature["words"] = {"permitted_use": row["permitted_uses"]}
        if key == "address_points":
            feature["address"] = {
                k: row[k + "_number"] for k in ("zone", "street", "building")
            }
        if key == "fdi_projects":
            feature.update(
                subject="fdi_project",
                year=row["announced"][:4],
                caveat_keys=["fdi_estimates"],
                announced={
                    "referenceKind": announced_kind(row["announced"]),
                    "value": row["announced"],
                    "recordId": identifier,
                },
            )
        features.append(feature)
    body = ctx.response(features)
    if key == "fdi_projects" and ctx.sources:
        src = next(iter(ctx.sources.values()))
        body["payload"]["credits"] = {
            "publisher": src["publisher"],
            "gatherer": src["attribution"],
            "read_on": src["retrievalDate"],
            "dashboard_url": chain(ctx.store, "fdi_projects")[0].url,
        }
    return body
