"""Parsers and release rows for the GIS centre layers.

`frame.geometry.release_rows` writes only the frame's own boundary tables and
refuses every other source. These rows encode section 1.2 WKB from coordinates
the request asked for in EPSG:4326. A geometry whose answer is not wkid 4326
fails closed; this module does not project.
"""

from __future__ import annotations

import functools
import hashlib
import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_EVEN, Decimal
from typing import Any
from urllib.parse import urlsplit

from shapely.geometry import shape
from shapely.geometry.base import BaseGeometry

from eii_custodian.publicdata.additions.common import Coverage
from eii_custodian.publicdata.fetch.allowlist import canonical_https, host_of
from eii_custodian.publicdata.fetch.kinds import prepare
from eii_custodian.publicdata.fetch.private_use import (
    PRIVATE_USE_MARKER,
    REGISTRY_FIELD,
    released_licence_id,
)
from eii_custodian.publicdata.fetch.registry import HELD_LAYERS, Entry
from eii_custodian.publicdata.fetch.report import pin_share_line
from eii_custodian.publicdata.fetch.transport import Transport
from eii_custodian.publicdata.frame.gazetteer import reviewed_points
from eii_custodian.publicdata.frame.grid import ownership_index, point_cell

CONTEXT_ROLE = (
    "street centre lines with class and names; no flow, volume, "
    "speed or direction field"
)
_MONEY = Decimal("0.01")
_COORD = Decimal("0.000001")
_MILLIS = 1000
_PRICE = re.compile(r"^(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?$")
_PRICE_RANGE = re.compile(rf"({_PRICE.pattern[1:-1]})-({_PRICE.pattern[1:-1]})")
_PRICE_FIELDS = (
    "ResidentialPrices",
    "ResidentialCityCenter",
    "ResidentialPriceFlats",
    "ResidentialPriceVillas",
    "CommercialPrices",
)
_USE_FIELDS = (
    "LU_ENG",
    "LU_ARB",
    "P_COM_SHOP",
    "P_COM_OFF",
    "P_RES_VIL",
    "P_RES_APA",
    "P_RES_HOT",
)
_HEIGHT_FIELDS = ("HEIGHT", "HEIGHTS")
_SETBACK_FIELDS = (
    "SET_NOW_FR",
    "SET_NOW_RE",
    "SET_NOW_S1",
    "SET_NOW_S2",
    "SET_W_FR",
    "SET_W_RE",
    "SET_W_S1",
    "SET_W_S2",
)
_SERVICE_YEAR = re.compile(r"(?<!\d)\d{4}(?!\d)")
_RAIL_KIND = {2: "planned_station", 0: "line", 1: "protection_zone"}
_RAIL_GEOM = {2: "point", 0: "line", 1: "polygon"}
# The kind of a health row and the source whose service its layer must name.
_HEALTH = {"point": ("centre", "gis_phcc"), "polygon": ("catchment", "gis_phcc_areas")}
# A held layer's receipt keeps every value of its holder's receipt but these,
# which are the held row's own identity and declaration.
_HELD_OWN = ("key", "source_id", "title_en", "fetch_url", "landing_url", "columns")
_BANNED = frozenset(
    {
        "pin",
        "objectid",
        "objectid_1",
        "parcel_number",
        "water_no",
        "electricity_no",
        "qtel_id",
        "globalid",
        "qars",
        "emp_num",
        "surveyed_by",
        "job",
        "gfcode",
        "remarks",
        "comments",
        "available",
        "availability",
        "approved",
        "approval",
        "permit",
        "rent",
        "operational",
        "operates",
        "operational_date",
        "pdarea",
    }
)


class LayerError(ValueError):
    """A GIS layer cannot be turned into release rows."""

    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(detail)


@dataclass(frozen=True)
class ParsedLayer:
    """One fetched layer, still carrying in-build fields such as PIN."""

    layer_id: int
    layer_name: str
    geometry: str
    features: tuple[dict[str, object], ...]


@dataclass(frozen=True)
class LayerRead:
    """Features from one source, or the check that loaded nothing."""

    layers: tuple[ParsedLayer, ...]
    failure: str | None


@dataclass(frozen=True)
class PinShare:
    """How many address points lie inside the parcel of the same PIN."""

    inside: int
    total: int
    line: str


@dataclass(frozen=True)
class HealthRows:
    """Health rows and the coverage note the build report carries."""

    rows: tuple[dict[str, object], ...]
    coverage: tuple[Coverage, ...]


@dataclass(frozen=True)
class _LandmarkBody:
    """The stored landmark content its lm- key is taken from."""

    name_en: str
    name_ar: str
    lon: Decimal
    lat: Decimal


def read_layer(entry: Entry, transport: Transport) -> LayerRead:
    """Page one declared source. A refusal returns no layers."""
    prepared = prepare(entry, transport, _no_sleep)
    if prepared.failure is not None:
        return LayerRead((), prepared.failure.check)
    return LayerRead(_parse_body(prepared.body), None)


def require_release_columns(rows: Sequence[Mapping[str, Any]]) -> None:
    """Refuse a release column that is an identifier, a rent or an approval."""
    for row in rows:
        for name in row:
            if name.casefold() in _BANNED:
                raise LayerError(f"release column {name}")


def pattern_class(value: object) -> str:
    """Show a string's shape: digits as 9, letters as a, other marks kept."""
    if not isinstance(value, str):
        return "not-a-string"
    chars: list[str] = []
    for char in value:
        if char.isdigit():
            chars.append("9")
        elif char.isalpha():
            chars.append("a")
        else:
            chars.append(char)
    return "".join(chars)


def parse_guide_price(field: str, value: object) -> Decimal:
    """Turn a plain numeric string into a decimal. Anything else fails closed."""
    if not isinstance(value, str) or _PRICE.fullmatch(value) is None:
        raise LayerError(f"{field}: {pattern_class(value)}")
    amount = Decimal(value.replace(",", ""))
    return amount.quantize(_MONEY, rounding=ROUND_HALF_EVEN)


def _guide_price_columns(field: str, value: object) -> dict[str, Decimal | None]:
    """Keep one QAR/ft² price or both published bounds, at the same scale.

    The publisher writes the higher bound first; either order is read (0259).
    """
    match = _PRICE_RANGE.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        return {
            "guide_price": parse_guide_price(field, value),
            "guide_price_low": None,
            "guide_price_high": None,
        }
    low, high = sorted(parse_guide_price(field, part) for part in match.groups())
    if low == high:
        raise LayerError("guide_price_range_order")
    return {"guide_price": None, "guide_price_low": low, "guide_price_high": high}


def land_price_missing(features: list[dict[str, object]]) -> list[dict[str, object]]:
    """Count source districts with a published null, separately for each use."""
    return [
        {
            "reason": "price_not_published",
            "use_category": field,
            "count": len(
                {
                    _attributes(feature)["DIST_NO"]
                    for feature in features
                    if _attributes(feature)[field] is None
                }
            ),
        }
        for field in _PRICE_FIELDS
    ]


def assign_feature_keys(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    """Assign fea- keys from the release columns. Ties gain _2, _3, and so on."""
    seen: dict[str, int] = {}
    keyed: list[dict[str, object]] = []
    for row in rows:
        body = {key: item for key, item in row.items() if key != "feature_key"}
        digest = hashlib.sha256(_canonical(body)).hexdigest()
        grouped = "-".join(digest[index : index + 4] for index in range(0, 16, 4))
        base = f"fea-{grouped}"
        seen[base] = seen.get(base, 0) + 1
        suffix = "" if seen[base] == 1 else f"_{seen[base]}"
        keyed.append({**body, "feature_key": base + suffix})
    return keyed


def land_price_rows(
    features: list[dict[str, object]],
    service_name: str,
    *,
    as_of: str,
) -> list[dict[str, object]]:
    """One guide-price row per published price field. The field name is the use.

    The period is the one year of the service's own name; a service name
    without exactly one year is refused (J22).
    """
    period = _service_year(service_name)
    rows: list[dict[str, object]] = []
    for feature in features:
        attributes = _attributes(feature)
        district = _district_key(attributes)
        for field in _PRICE_FIELDS:
            served = attributes.get(field)
            if field in attributes and served is None:
                continue
            row: dict[str, object] = {
                "district_key": district,
                "period": period,
                "use_category": field,
                **_guide_price_columns(field, served),
                "price_basis": "per_ft2",
            }
            row["as_of"] = as_of
            rows.append(row)
    require_release_columns(rows)
    return rows


def address_rows(
    features: list[dict[str, object]], grid: list[dict[str, object]]
) -> list[dict[str, object]]:
    """Address points. PIN stays out of the release."""
    owned = _lazy_owned(grid)
    rows: list[dict[str, object]] = []
    for feature in features:
        attributes = _attributes(feature)
        lon, lat = _lon_lat(feature)
        row: dict[str, object] = {
            "zone_number": _digits(attributes.get("ZONE_NO")),
            "street_number": _digits(attributes.get("STREET_NO")),
            "building_number": _digits(attributes.get("BUILDING_NO")),
            "building_subtype": _optional_digits(attributes.get("BUILDING_NO_SUBTYPE")),
            "survey_date": _survey_date(attributes.get("SURVEYED_DATE")),
            "lon": lon,
            "lat": lat,
        }
        if point_cell(float(lon), float(lat), owned()) is None:
            # R1: a point outside the frame grid is left out, never refused
            # (328 of 163,860 live points), after every field check above;
            # the count is written after go-live.
            continue
        row["cell"] = _cell(lon, lat, owned)
        rows.append(row)
    keyed = assign_feature_keys(rows)
    require_release_columns(keyed)
    return keyed


def parcel_rows(features: list[dict[str, object]]) -> list[dict[str, object]]:
    """Parcels. Area is SHAPE.AREA. PIN stays out of the release."""
    rows: list[dict[str, object]] = []
    for feature in features:
        attributes = _attributes(feature)
        rows.append(
            {
                "area_m2": _money(attributes.get("SHAPE.AREA")),
                "start_date": _calendar_date(attributes.get("STARTDATE")),
                "end_date": _survey_date(attributes.get("ENDDATE")),
                "geometry": geometry_wkb(_geometry(feature), "polygon"),
            }
        )
    keyed = assign_feature_keys(rows)
    require_release_columns(keyed)
    return keyed


def zoning_rows(layers: list[dict[str, object]]) -> list[dict[str, object]]:
    """Zoning as published. A null use is not filled from another feature."""
    rows: list[dict[str, object]] = []
    for layer in layers:
        name = layer.get("layer_name")
        if not isinstance(name, str):
            raise LayerError("layer name")
        detailed = name == "Khor_Wakra_Zoning"
        for feature in _feature_list(layer.get("features")):
            attributes = _attributes(feature)
            if detailed:
                permitted: object = _published(attributes, _USE_FIELDS)
                height: object = _published(attributes, _HEIGHT_FIELDS)
                setbacks: object = _published(attributes, _SETBACK_FIELDS)
                code = attributes.get("ZONING_COD")
            else:
                permitted = None
                height = None
                setbacks = None
                code = attributes.get("ZONING")
            if code is None and ("ZONING_COD" if detailed else "ZONING") in attributes:
                # R1: a feature served with a null zoning code (1 of 190,289) is
                # left out, never filled from another feature.
                continue
            if not isinstance(code, str):
                raise LayerError("zoning_code")
            rows.append(
                {
                    "zoning_code": code,
                    "permitted_uses": permitted,
                    "height_rule": height,
                    "setback_rule": setbacks,
                    "source_layer": name,
                    "geometry": geometry_wkb(_geometry(feature), "polygon"),
                }
            )
    keyed = assign_feature_keys(rows)
    require_release_columns(keyed)
    return keyed


def rail_rows(layers: list[dict[str, object]]) -> list[dict[str, object]]:
    """Rail plan rows. No column says a line or a station operates."""
    rows: list[dict[str, object]] = []
    for layer in layers:
        layer_id = layer.get("layer_id")
        if isinstance(layer_id, bool) or not isinstance(layer_id, int):
            raise LayerError("rail layer")
        if layer_id not in _RAIL_KIND:
            raise LayerError("rail layer")
        kind = _RAIL_GEOM[layer_id]
        for feature in _feature_list(layer.get("features")):
            attributes = _attributes(feature)
            rows.append(
                {
                    "feature_kind": _RAIL_KIND[layer_id],
                    "name_en": _optional_text(_rail_name_en(layer_id, attributes)),
                    "name_ar": _optional_text(_rail_name_ar(layer_id, attributes)),
                    "geometry": geometry_wkb(_geometry(feature), kind),
                }
            )
    keyed = assign_feature_keys(rows)
    require_release_columns(keyed)
    return keyed


def health_rows(
    layers: list[dict[str, object]], services: Mapping[str, str]
) -> HealthRows:
    """Health centres and catchments. The layers publish no period (J22).

    ``period`` is null and a ``period_not_published`` coverage note counts
    the rows for the build report. ``services`` maps each source key to its
    service path: a row names the source whose service its layer was read
    from, and a layer whose shape and service disagree is refused. The source
    is added after the feature keys, so every key stays as it was.
    """
    rows: list[dict[str, object]] = []
    sources: list[str] = []
    for layer in layers:
        name = layer.get("layer_name")
        geometry = layer.get("geometry")
        if not isinstance(name, str) or geometry not in {"point", "polygon"}:
            raise LayerError("health layer")
        kind, source = _HEALTH[str(geometry)]
        if source not in services or layer.get("service_path") != services[source]:
            raise LayerError("health_layer_service")
        for feature in _feature_list(layer.get("features")):
            attributes = _attributes(feature)
            rows.append(
                {
                    "feature_kind": kind,
                    "name_en": _optional_text(
                        attributes.get("HC_NAME", attributes.get("ENAME"))
                    ),
                    "name_ar": _optional_text(
                        attributes.get("A_HC_NAME", attributes.get("ANAME"))
                    ),
                    "period": None,
                    "geometry": geometry_wkb(_geometry(feature), str(geometry)),
                }
            )
            sources.append(source)
    keyed = [
        {**row, "source_id": source}
        for row, source in zip(assign_feature_keys(rows), sources, strict=True)
    ]
    require_release_columns(keyed)
    coverage = (Coverage("period_not_published", len(keyed)),) if keyed else ()
    return HealthRows(tuple(keyed), coverage)


def health_source(kind: object) -> str | None:
    """The source a health row of ``kind`` names, or None for no known kind."""
    return dict(_HEALTH.values()).get(kind) if isinstance(kind, str) else None


def _held_service(
    row: Entry, path: str, host: str, layers: Sequence[Mapping[str, object]]
) -> None:
    """Refuse unless the body holds the service ``path`` once, at ``row``'s address.

    The address is the host of the receipt and the path of the layer. A layer
    without a feature is still a layer; an absent or a repeated one is refused.
    """
    found = sum(1 for layer in layers if layer.get("service_path") == path)
    if found != 1:
        raise LayerError("held_layer_missing" if found == 0 else "held_layer_repeated")
    try:
        address = canonical_https(host, path, ())
    except ValueError:
        raise LayerError("held_layer_address") from None
    if row.url != address:
        raise LayerError("held_layer_address")


def held_layer_receipt(
    entry: Entry,
    holder: Entry,
    receipt: Mapping[str, Any],
    layers: Sequence[Mapping[str, object]],
) -> dict[str, Any]:
    """The receipt of a held layer: its holder's receipt under its own identity.

    The title and the address are the held row's own. The licence, its basis,
    the terms, the retrieval time and the hash are the holder's receipt's and
    never the registry's. The hash is the hash of the one held body, which
    holds every layer of both rows, so it is true of both. A held row has no
    receipt file, so it is outside the marker's closed list: its licence is the
    one the holder's receipt releases, written without the marker. Nothing is
    filled: a receipt of another row, a missing value, a missing or repeated
    layer or an address that the receipt and the layer do not give is refused.
    The body holds the service of each of the two rows exactly once, and the
    address of each row is the one that the host of the receipt and the path
    of its layer give.
    """
    from eii_custodian.publicdata.fetch.receipts import sidecar_for

    if HELD_LAYERS.get(entry.key, ("", ""))[0] != holder.key or (
        receipt.get("key"),
        receipt.get("source_id"),
    ) != (holder.key, holder.source_id):
        raise LayerError("held_layer_receipt")
    licence = released_licence_id(receipt, None)
    if not isinstance(licence, str) or licence.strip() in {"", PRIVATE_USE_MARKER}:
        raise LayerError("held_layer_licence_id")
    for name in ("retrieved_utc", "sha256"):
        if not isinstance(receipt.get(name), str) or not receipt[name].strip():
            raise LayerError("held_layer_" + name)
    host = host_of(str(receipt.get("fetch_url", "")))
    _held_service(entry, HELD_LAYERS[entry.key][1], host, layers)
    try:
        holder_path = urlsplit(holder.url).path
    except ValueError:
        raise LayerError("held_layer_address") from None
    _held_service(holder, holder_path, host, layers)
    own = sidecar_for(
        entry,
        digest=receipt["sha256"],
        nbytes=0,
        fetch_url=entry.url,
        fetch_host=host,
        retrieved_utc=receipt["retrieved_utc"],
        publisher="",
        source_modified="",
        row_count=None,
        terms_sha256="",
    )
    held = {**receipt, **{name: own[name] for name in _HELD_OWN}, "licence_id": licence}
    held.pop(REGISTRY_FIELD, None)
    return held


def poi_rows(
    features: list[dict[str, object]], grid: list[dict[str, object]]
) -> list[dict[str, object]]:
    """Commercial points. The layer publishes no category."""
    owned = _lazy_owned(grid)
    rows: list[dict[str, object]] = []
    for feature in features:
        attributes = _attributes(feature)
        lon, lat = _lon_lat(feature)
        rows.append(
            {
                "name": _required_text(attributes.get("ENAME")),
                "name_ar": _optional_text(attributes.get("ANAME")),
                "category": None,
                "lon": lon,
                "lat": lat,
                "cell": _cell(lon, lat, owned),
            }
        )
    keyed = assign_feature_keys(rows)
    require_release_columns(keyed)
    return keyed


def landmark_rows(
    features: list[dict[str, object]], grid: list[dict[str, object]]
) -> list[dict[str, Any]]:
    """Landmark names enter the gazetteer only through reviewed_points.

    The ``lm-`` key is content-based (J24): the canonical JSON of the stored
    name and point, never the input order.
    """
    prepared: list[_LandmarkBody] = []
    owned = _lazy_owned(grid)
    for feature in features:
        attributes = _attributes(feature)
        lon, lat = _lon_lat(feature)
        body = _LandmarkBody(
            name_en=_required_text(attributes.get("ENAME")),
            name_ar=_required_text(attributes.get("ANAME")),
            lon=lon,
            lat=lat,
        )
        if point_cell(float(lon), float(lat), owned()) is None:
            # R1: a landmark outside the frame grid is left out, never refused
            # (41 live points), after its name checks; the count is written
            # after go-live.
            continue
        prepared.append(body)
    keyed = _landmark_keys(prepared)
    specifications: list[dict[str, Any]] = []
    points: dict[tuple[str, str], dict[str, Any]] = {}
    for key, body in keyed:
        specifications.append(
            {
                "place_key": key,
                "kind": "landmark",
                "arabic_review": "pending native review",
                "source_id": "gis_landmarks",
                "record_key": key,
                "name_en": body.name_en,
                "name_ar": body.name_ar,
                "aliases": None,
            }
        )
        points[("gis_landmarks", key)] = {
            "lon": float(body.lon),
            "lat": float(body.lat),
        }
    frame_grid = _frame_grid(grid)
    if not specifications:
        return []
    rows = reviewed_points(specifications, points, frame_grid, stored=owned())
    require_release_columns(rows)
    return rows


def _landmark_keys(
    bodies: list[_LandmarkBody],
) -> list[tuple[str, _LandmarkBody]]:
    """Assign lm- keys by content in canonical order; ties gain _2, and so on."""
    seen: dict[str, int] = {}
    keyed: list[tuple[str, _LandmarkBody]] = []
    for body in sorted(bodies, key=_landmark_canonical):
        digest = hashlib.sha256(_landmark_canonical(body)).hexdigest()
        grouped = "-".join(digest[index : index + 4] for index in range(0, 16, 4))
        base = f"lm-{grouped}"
        seen[base] = seen.get(base, 0) + 1
        suffix = "" if seen[base] == 1 else f"_{seen[base]}"
        keyed.append((base + suffix, body))
    return keyed


def _landmark_canonical(body: _LandmarkBody) -> bytes:
    """The canonical content a landmark's lm- key is taken from."""
    return _canonical(
        {
            "name_en": body.name_en,
            "name_ar": body.name_ar,
            "lon": body.lon,
            "lat": body.lat,
        }
    )


def address_parcel_share(
    addresses: list[dict[str, object]], parcels: list[dict[str, object]]
) -> PinShare:
    """Share of address points inside the parcel polygon of the same PIN."""
    by_pin: dict[object, list[BaseGeometry]] = {}
    for parcel in parcels:
        pin = _attributes(parcel).get("PIN")
        by_pin.setdefault(pin, []).append(geometry_shape(_geometry(parcel), "polygon"))
    inside = 0
    for address in addresses:
        pin = _attributes(address).get("PIN")
        point = geometry_shape(_geometry(address), "point")
        if any(polygon.covers(point) for polygon in by_pin.get(pin, [])):
            inside += 1
    total = len(addresses)
    return PinShare(inside, total, pin_share_line(inside, total))


def context_tables() -> dict[str, list[dict[str, object]]]:
    """Street centre lines have no release table."""
    return {}


def land_price_outline(feature: dict[str, object]) -> BaseGeometry:
    """Read the published outline only after the district join succeeds."""
    return geometry_shape(_geometry(feature), "polygon")


def geometry_wkb(geometry: dict[str, object], kind: str) -> bytes:
    """Encode one EPSG:4326 geometry as WKB."""
    return geometry_shape(geometry, kind).wkb


def geometry_shape(geometry: dict[str, object], kind: str) -> BaseGeometry:
    """Build a shapely geometry. The answer must already be wkid 4326."""
    if not _wkid_4326(geometry):
        raise LayerError("spatial_reference")
    if kind == "point":
        return shape(
            {
                "type": "Point",
                "coordinates": [
                    _number(geometry.get("x")),
                    _number(geometry.get("y")),
                ],
            }
        )
    if kind == "line":
        paths = _paths(geometry.get("paths"))
        if len(paths) == 1:
            return shape({"type": "LineString", "coordinates": paths[0]})
        return shape({"type": "MultiLineString", "coordinates": paths})
    if kind == "polygon":
        rings = _paths(geometry.get("rings"))
        return _polygon_parts(rings)
    raise LayerError("geometry")


def _cut_ring(ring: list[tuple[float, float]]) -> list[list[tuple[float, float]]]:
    """Close each loop on its exact return vertex, keeping the first edge order."""
    if ring[0] != ring[-1]:
        raise LayerError("geometry")
    active: dict[tuple[float, float], int] = {}
    walk: list[int] = []
    loops: dict[int, list[tuple[float, float]]] = {}
    for index, point in enumerate(ring):
        if point in active:
            start = active[point]
            visits = walk[start:]
            loops[visits[0]] = [ring[i] for i in visits] + [point]
            for i in visits:
                del active[ring[i]]
            del walk[start:]
        active[point] = len(walk)
        walk.append(index)
    return [loops[i] for i in sorted(loops)]


def _polygon_parts(rings: list[list[tuple[float, float]]]) -> BaseGeometry:
    """The source walks shells clockwise and can list a hole before its shell."""
    from shapely.geometry import Polygon

    from eii_core.shapes import _signed_area, exact_point

    parts = []
    sizes = []
    holes = []
    for ring in rings:
        for loop in _cut_ring(ring):
            # The exact area helper takes latitude first, the source longitude.
            area = _signed_area([exact_point(y, x) for x, y in loop])
            if area == 0:
                raise LayerError("geometry")
            loop.reverse()
            if area > 0:
                holes.append(loop)
            else:
                parts.append([loop])
                sizes.append(-area)

    if holes:
        shells = [Polygon(part[0]) for part in parts]
        for hole in holes:
            polygon = Polygon(hole)
            covering = [i for i, shell in enumerate(shells) if shell.covers(polygon)]
            if not covering:
                raise LayerError("geometry")
            owner = min(covering, key=sizes.__getitem__)
            parts[owner].append(hole)

    if len(parts) == 1:
        return shape({"type": "Polygon", "coordinates": parts[0]})
    return shape({"type": "MultiPolygon", "coordinates": parts})


def _no_sleep(_seconds: float) -> None:
    return None


def _parse_body(body: bytes) -> tuple[ParsedLayer, ...]:
    try:
        loaded = json.loads(body.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError) as error:
        raise LayerError("layer body") from error
    if not isinstance(loaded, dict):
        raise LayerError("layer body")
    layers = loaded.get("layers")
    if not isinstance(layers, list):
        raise LayerError("layer body")
    parsed: list[ParsedLayer] = []
    for layer in layers:
        if not isinstance(layer, dict):
            raise LayerError("layer body")
        layer_id = layer.get("layer_id")
        name = layer.get("layer_name")
        geometry = layer.get("geometry")
        if (
            isinstance(layer_id, bool)
            or not isinstance(layer_id, int)
            or not isinstance(name, str)
            or not isinstance(geometry, str)
        ):
            raise LayerError("layer body")
        parsed.append(
            ParsedLayer(
                layer_id, name, geometry, tuple(_feature_list(layer.get("features")))
            )
        )
    return tuple(parsed)


def _published(attributes: dict[str, object], names: tuple[str, ...]) -> str:
    payload = {name: attributes.get(name) for name in names}
    return json.dumps(payload, sort_keys=True, ensure_ascii=False)


def _service_year(service_name: str) -> str:
    """The year of the service's own name; it must hold exactly one year."""
    years = _SERVICE_YEAR.findall(service_name)
    if len(years) != 1:
        raise LayerError("service name year")
    return str(years[0])


def _district_key(attributes: dict[str, object]) -> str:
    left = attributes.get("DIST_NO")
    right = attributes.get("District_No")
    if left != right or isinstance(left, bool) or not isinstance(left, int):
        raise LayerError("district numbers differ")
    return str(left)


def _rail_name_en(layer_id: int, attributes: dict[str, object]) -> object:
    if layer_id == 2:
        return attributes.get("STATION_NAME_ENGLISH")
    if layer_id == 0:
        return attributes.get("TRACK_NAME")
    return None


def _rail_name_ar(layer_id: int, attributes: dict[str, object]) -> object:
    if layer_id == 2:
        return attributes.get("STATION_NAME_ARABIC")
    return None


def _attributes(feature: dict[str, object]) -> dict[str, object]:
    found = _text_map(feature.get("attributes"))
    if found is None:
        raise LayerError("attributes")
    return found


def _geometry(feature: dict[str, object]) -> dict[str, object]:
    found = _text_map(feature.get("geometry"))
    if found is None:
        raise LayerError("geometry")
    return found


def _feature_list(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        raise LayerError("features")
    rows: list[dict[str, object]] = []
    for item in value:
        found = _text_map(item)
        if found is None:
            raise LayerError("features")
        rows.append(found)
    return rows


def _text_map(value: object) -> dict[str, object] | None:
    if not isinstance(value, dict):
        return None
    result: dict[str, object] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            return None
        result[key] = item
    return result


def _calendar_date(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise LayerError("date")
    return datetime.fromtimestamp(value // _MILLIS, UTC).date().isoformat()


def _survey_date(value: object) -> str | None:
    # A served date before 1970 is an impossible entry (one address row carries
    # year 201; 63 parcel end dates carry the 1900-01-01 placeholder); it is left
    # blank instead of refusing the whole layer. A parcel START date stays strict.
    if isinstance(value, int) and not isinstance(value, bool) and value < 0:
        return None
    return _calendar_date(value)


def _digits(value: object) -> str:
    if isinstance(value, bool) or not isinstance(value, int):
        raise LayerError("number")
    return str(value)


def _optional_digits(value: object) -> str | None:
    if value is None:
        return None
    return _digits(value)


def _required_text(value: object) -> str:
    if not isinstance(value, str) or value == "":
        raise LayerError("text")
    return value


def _optional_text(value: object) -> str | None:
    if value is None:
        return None
    return _required_text(value)


def _money(value: object) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise LayerError("area")
    return Decimal(str(value)).quantize(_MONEY, rounding=ROUND_HALF_EVEN)


def _lon_lat(feature: dict[str, object]) -> tuple[Decimal, Decimal]:
    geometry = _geometry(feature)
    if not _wkid_4326(geometry):
        raise LayerError("spatial_reference")
    return _coordinate(geometry.get("x")), _coordinate(geometry.get("y"))


def _coordinate(value: object) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise LayerError("coordinate")
    return Decimal(str(value)).quantize(_COORD, rounding=ROUND_HALF_EVEN)


def _lazy_owned(grid: list[dict[str, object]]) -> Callable[[], frozenset[int]]:
    """Build the ownership index at the first point lookup, then reuse it.

    Once per layer, not once per point (R1: 164k address points against 72k
    cells was about 35 minutes of rebuilding). A batch with no point never
    builds it, and a grid refusal comes at the first lookup, where it came
    before, so results and refusal order are unchanged.
    """
    return functools.cache(lambda: ownership_index(_frame_grid(grid)))


def _cell(lon: Decimal, lat: Decimal, owned: Callable[[], frozenset[int]]) -> int:
    found = point_cell(float(lon), float(lat), owned())
    if found is None:
        raise LayerError("cell")
    return found


def _frame_grid(grid: list[dict[str, object]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in grid:
        cell = row.get("cell")
        if isinstance(cell, bool) or not isinstance(cell, int):
            raise LayerError("cell")
        rows.append({"cell": cell})
    return rows


def _number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise LayerError("coordinate")
    return float(value)


def _paths(value: object) -> list[list[tuple[float, float]]]:
    if not isinstance(value, list) or not value:
        raise LayerError("geometry")
    return [_ring(item) for item in value]


def _ring(value: object) -> list[tuple[float, float]]:
    if not isinstance(value, list) or len(value) < 2:
        raise LayerError("geometry")
    points: list[tuple[float, float]] = []
    for pair in value:
        if not isinstance(pair, list) or len(pair) < 2:
            raise LayerError("geometry")
        points.append((_number(pair[0]), _number(pair[1])))
    return points


def _wkid_4326(geometry: dict[str, object]) -> bool:
    reference = geometry.get("spatialReference")
    if not isinstance(reference, dict):
        return False
    wkid = reference.get("wkid")
    return isinstance(wkid, int) and not isinstance(wkid, bool) and wkid == 4326


def _canonical(value: object) -> bytes:
    return json.dumps(
        _canon(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _canon(value: object) -> object:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, bytes):
        return value.hex()
    if isinstance(value, dict):
        return {str(key): _canon(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_canon(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise LayerError("feature key value")
