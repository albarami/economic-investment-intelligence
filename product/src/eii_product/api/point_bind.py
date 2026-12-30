"""Closed helpers of one point read: its Facts' bindings and its verified rows."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, cast

from eii_core.calc.point_here import newest_period
from eii_core.calc.point_reads import (
    PERIOD_ABSENT,
    SourceRef,
    ZoneFeature,
    multipart_zone_of_point,
)
from eii_core.facts import Fact
from eii_core.manifest import ColumnSpec, by_name
from eii_product.store.parity import TracingStore
from eii_product.store.protocol import Param, QueryResult, ReleaseStore
from eii_product.store.registry import QueryName
from eii_product.store.release_check import (
    RELEASE_MANIFEST_KEY,
    _sort_token,
    digest_rows,
    digest_value,
)
from eii_product.tools.plot_index import PLOT_READS, TableIndex

UTILITY_TABLE = "pub_zone_utility"
_LAYERS = {
    "layer_zone_geometry": "zone",
    "layer_health_centres": "pub_health_centre",
    "layer_rail_plan": "pub_rail_plan",
}
# The reads of the part ``here`` that take a whole table.
_HERE_WHOLE = {
    "layer_district_geometry": "district",
    "point_here_municipalities": "municipality",
}
# Its reads by key: the table and the column that the keys are asked of.
_HERE_KEYED = {
    "point_here_sales": ("pub_property_sale", "district_key"),
    "point_here_census_district": ("pub_census_district", "district_key"),
    "point_here_census_zone": ("pub_census_zone", "zone_code"),
    "point_here_licences": ("pub_licence_active", "municipality_code"),
    "point_here_permits": ("pub_building_permits", "municipality_code"),
    "point_here_population": ("pub_population_municipality", "municipality_code"),
    "point_here_places": ("pub_place", "place_id"),
    "point_here_places_fsq": ("pub_place_fsq", "fsq_place_id"),
}
# Its reads of the two large tables, which the index verifies row by row.
_INDEXED = {query: table for table, query in PLOT_READS.items()}
# The tables whose rows the mounted release holds for this comparison.
POINT_TABLES = (
    *_LAYERS.values(),
    UTILITY_TABLE,
    *_HERE_WHOLE.values(),
    "pub_land_price",
    *(table for table, _column in _HERE_KEYED.values()),
)
# The answer to "is this land" of every area tool; no row of it is a credit.
_LAND_CELLS = "make_area_grid_cells"
# The types of the values that a store hands over. Two equal values of one of
# these types are one scalar of a digest; two equal times can be two.
_PLAIN = frozenset({type(None), int, Decimal, str, date})


@dataclass(frozen=True)
class StoreRead:
    """One read of the tool, exactly as the store answered it."""

    name: str
    params: Mapping[str, Param]
    result: QueryResult


class PointReads(TracingStore):
    """The store of one request, which keeps every read for the comparison."""

    def __init__(self, inner: ReleaseStore) -> None:
        super().__init__(inner, [])
        self.reads: list[StoreRead] = []

    def fetch(self, query: QueryName, params: Mapping[str, Param]) -> QueryResult:
        result = super().fetch(query, params)
        self.reads.append(StoreRead(query.name, dict(params), result))
        return result


def refuse_other_rows(
    reads: Sequence[StoreRead],
    rows: Mapping[str, Sequence[Mapping[str, Any]]],
    columns: Mapping[str, Sequence[ColumnSpec]],
    plots: Mapping[str, TableIndex] | None = None,
) -> None:
    """Refuse the answer unless every row read is the verified release's own."""
    for read in reads:
        if read.name == _LAND_CELLS:
            continue
        indexed = read.name in _INDEXED
        table, expected = (
            (_INDEXED[read.name], ()) if indexed else _verified(read, rows)
        )
        names = read.result.columns
        types = {column.name: column for column in columns.get(table, ())}
        # The derived completeness and outline relation columns are text.
        specs = [types.get(name) or ColumnSpec(name, "string", True) for name in names]
        entry = by_name(table)
        key = RELEASE_MANIFEST_KEY if entry is None else entry.key
        key = tuple(name for name in key if name in names)
        found = [dict(zip(names, row, strict=True)) for row in read.result.rows]
        try:
            same = (
                _indexed_rows(read, found, specs, key, (plots or {}).get(table))
                if indexed
                else _equal_rows(found, expected, specs, key)
                or digest_rows(found, specs, key) == digest_rows(expected, specs, key)
            )
        except Exception:
            same = False
        if not same:
            raise ValueError("chain_refused")


def _equal_rows(
    found: Sequence[Mapping[str, Any]],
    expected: Sequence[Mapping[str, Any]],
    specs: Sequence[ColumnSpec],
    key: Sequence[str],
) -> bool:
    """Whether the rows read are the verified rows themselves: as many, and in
    the order that a digest gives them each value equal and of the same plain
    type. A yes needs no digest, because the mounted rows were digested when
    they were mounted. A no decides nothing, and a failure here is a no: the
    two digests are then made, as before."""
    try:
        columns = {spec.name: spec for spec in specs}

        def order(row: Mapping[str, Any]) -> tuple[tuple[int, str, str], ...]:
            return tuple(
                _sort_token(digest_value(row.get(name), columns[name])) for name in key
            )

        return len(found) == len(expected) and all(
            type(value) is type(held := right.get(name))
            and type(value) in _PLAIN
            and value == held
            for left, right in zip(
                sorted(found, key=order), sorted(expected, key=order), strict=True
            )
            for name, value in left.items()
        )
    except Exception:
        return False


def _indexed_rows(
    read: StoreRead,
    found: Sequence[Mapping[str, Any]],
    specs: Sequence[ColumnSpec],
    key: Sequence[str],
    index: TableIndex | None,
) -> bool:
    """Whether a read by key answered every key asked, each with the row that
    the index digested of the verified table: none missing, added or changed."""
    if index is None:
        return False
    asked = sorted(str(value) for value in cast(Sequence[str], read.params[key[0]]))
    if sorted(str(row[key[0]]) for row in found) != asked:
        return False
    return all(
        digest_rows([row], specs, key) == index.digests.get(str(row[key[0]]))
        for row in found
    )


def _verified(
    read: StoreRead, rows: Mapping[str, Sequence[Mapping[str, Any]]]
) -> tuple[str, Sequence[Mapping[str, Any]]]:
    """The table of one named read and the rows it must have answered."""
    name, params = read.name, read.params
    if name == "public_release_manifest":
        return "release_manifest", rows["release_manifest"]
    if name == "point_here_land_prices":
        return "pub_land_price", _verified_prices(rows.get("pub_land_price", ()))
    for whole in (_LAYERS, _HERE_WHOLE):
        if name in whole:
            return whole[name], rows.get(whole[name], ())
    if name in _HERE_KEYED:
        table, column = _HERE_KEYED[name]
        keys = set(cast(Sequence[str], params[column]))
        return table, [
            row
            for row in rows.get(table, ())
            if row[column] in keys
            and (table != "pub_place_fsq" or row["date_closed"] is None)
        ]
    if name in {"sector_facts_utility", "sector_facts_utility_national"}:
        chosen = _utility(rows.get(UTILITY_TABLE, ()), params["periods"])
        national = name == "sector_facts_utility_national"
        return UTILITY_TABLE, _national(chosen) if national else chosen
    for query, table, field, wanted in (
        ("public_lineage_for_table", "fact_lineage", "table_name", "table_name"),
        ("sector_facts_lineage", "fact_lineage", "lineage_id", "lineage"),
        ("sector_facts_sources", "source_registry", "source_id", "sources"),
    ):
        if name == query:
            value: Any = params[wanted]
            asked = [value] if isinstance(value, str) else value
            return table, [row for row in rows[table] if row[field] in asked]
    raise ValueError("chain_refused")


def _verified_prices(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            **row,
            "outline_relation": "meets"
            if row["outline_meets_district"]
            else "disjoint",
        }
        for row in rows
    ]


def verify_price(
    store: ReleaseStore,
    area_id: str,
    rows: Mapping[str, Sequence[Mapping[str, Any]]],
    here: Mapping[str, Any],
    facts: Sequence[Fact],
) -> None:
    """Rebuild the entire slot from the verified files and the requested pin."""
    from eii_product.tools.areas import parse_area_id
    from eii_product.tools.plot_index import _stored_text
    from eii_product.tools.point_here import HereContext, _Spot

    def outlines(records: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
        return [{**r, "geometry": _stored_text(r["geometry"])} for r in records]

    pin = cast(dict[str, Any], parse_area_id(area_id, store.release_id))
    point = float(pin["latitude"]), float(pin["longitude"])
    spot = _Spot(HereContext(None, None), store, area_id, point)
    spot.read.declared = set(rows)
    prices = _verified_prices(rows.get("pub_land_price", ()))
    expected = spot.land_price(outlines(rows.get("district", ())), outlines(prices))
    # The Facts sent as prices are the rebuilt ones, no more and no fewer: every
    # sent Fact on a verified chain of the price table, or under the identifier
    # of a rebuilt price, is counted, so a price of another district is one too many.
    chains = {
        row["lineage_id"]
        for row in rows.get("fact_lineage", ())
        if row["table_name"] == "pub_land_price"
    }
    rebuilt = spot.read.facts
    priced = [f for f in facts if f.lineage_ref in chains or f.fact_id in rebuilt]
    if here.get("land_price") != expected or sorted(
        priced, key=lambda fact: fact.fact_id
    ) != sorted(rebuilt.values(), key=lambda fact: fact.fact_id):
        raise ValueError("chain_refused")


def verify_price_words(
    release_id: str,
    area_id: str,
    rows: Mapping[str, Sequence[Mapping[str, Any]]],
    prices: Mapping[str, Any],
) -> None:
    """Check the price heading, outcome, warnings and credits without the maker."""
    from eii_product.api.public_layers import _arabic_name, segments
    from eii_product.api.release import _project_sources
    from eii_product.tools.areas import parse_area_id
    from eii_product.tools.plot_index import _stored_text
    from eii_product.tools.point_context import _outline

    districts = {r["district_key"]: r for r in rows.get("district", ())}

    def named(key: str) -> dict[str, Any]:
        row = districts[key]
        code = "district:" + key
        name = {"key": code, "name_segments": segments(str(row["name_en"]), code)}
        if (arabic := _arabic_name(row, code)) is not None:
            name["name_ar"] = arabic
        return name

    heading: dict[str, Any] = {}
    warnings: list[dict[str, Any]] = []
    sources: set[str] = set()
    reason: str | None
    if "district" not in rows or "pub_land_price" not in rows:
        state, reason = "no_coverage", "table_not_released"
    else:
        pin = cast(dict[str, Any], parse_area_id(area_id, release_id))
        point = float(pin["latitude"]), float(pin["longitude"])
        records = rows["pub_land_price"]
        apart = [r for r in records if not r["outline_meets_district"]]
        # Only a disjoint district can contribute a warning from its own side.
        # Use the prepared outline of each distinct shape for both kinds of row.
        shapes = {r["geometry"] for r in records}
        shapes.update(districts[r["district_key"]]["geometry"] for r in apart)
        texts = {shape: cast(str, _stored_text(shape)) for shape in shapes}
        zones = [
            ZoneFeature(
                text,
                None,
                None,
                _outline(text)[1],
                SourceRef(text, PERIOD_ABSENT, None),
            )
            for text in texts.values()
        ]
        held = set(multipart_zone_of_point(point, zones).keys)
        inside = {s for s, text in texts.items() if text in held}
        disputed = {
            r["district_key"]
            for r in apart
            if r["geometry"] in inside
            or districts[r["district_key"]]["geometry"] in inside
        }
        warnings = [named(key) for key in sorted(disputed)]

        local = [r for r in records if r["geometry"] in inside]
        matches = {(r["district_key"], r["geometry"]) for r in local}
        if not matches:
            state, reason = "none_here", "no_price_outline_here"
        elif len(matches) > 1:
            state, reason = "none_here", "price_outlines_meet"
        else:
            ((key, _shape),) = matches
            heading = named(key)
            newest = newest_period(str(r["period"]) for r in local)
            current = [r for r in local if r["period"] == newest]
            for row in current:
                low, high = row["guide_price_low"], row["guide_price_high"]
                if row["price_basis"] in ("per_m2", "per_ft2") and (
                    low is None and high is None
                    if row["guide_price"] is not None
                    else (low is not None and high is not None and 0 < low < high)
                ):
                    sources.add(row["source_id"])
            if sources:
                state, reason = "covered", None
            elif current:
                state, reason = "no_coverage", "row_withheld"
            else:
                state, reason = "none_here", "no_single_price_here"

    registry = {r["source_id"]: r for r in rows.get("source_registry", ())}
    credits = _project_sources([dict(registry[key]) for key in sorted(sources)])
    fields = ("key", "name_segments", "name_ar")
    if (
        prices.get("state") != state
        or prices.get("reason", ...) != reason
        or prices.get("sources") != [credit.model_dump() for credit in credits]
        or prices.get("outlines_disagree") != warnings
        or prices.get("keys") != ([heading["key"]] if heading else [])
        or {k: prices[k] for k in fields if k in prices} != heading
    ):
        raise ValueError("chain_refused")


def _utility(rows: Sequence[Mapping[str, Any]], periods: Any) -> list[dict[str, Any]]:
    """The rows that the query of the multiple selects, with its derived column."""
    return [
        {**row, "completeness": "partial" if row["partial_year"] else "complete"}
        for row in rows
        if row["period"] in periods and row["utility"] == "electricity"
    ]


def _national(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The exact sum of each period; a period of nulls alone sums to null."""
    values: dict[str, list[Any]] = {}
    for row in rows:
        values.setdefault(row["period"], []).append(row["value"])
    return [
        {
            "period": period,
            "utility": "electricity",
            "value": sum(held)
            if (held := [v for v in found if v is not None])
            else None,
        }
        for period, found in values.items()
    ]


@dataclass(frozen=True)
class Named:
    """What one slot of a point answer asks of the Fact that it names: the
    metric, the table of its source line, and the geography and the qualifiers
    of its identity. None of it is read from the Fact that is checked."""

    fact_id: str
    metric: str
    table: str
    geography: Mapping[str, str]
    qualifiers: Mapping[str, str]


# The tables of the figures that the point read calculates, and of the sales.
_CENTRES, _STATIONS = _LAYERS["layer_health_centres"], _LAYERS["layer_rail_plan"]
_SALES = "pub_property_sale"


def _text(value: object) -> str:
    """Codes and identifiers in naming slots are text, never coerced to it."""
    if not isinstance(value, str):
        raise ValueError("chain_refused")
    return value


def _public(code: Any) -> dict[str, str]:
    """The geography of a published figure: the key of its own slot."""
    return {"kind": "public", "public_code": _text(code)}


def _named(
    metric: str,
    table: str,
    geography: Mapping[str, str],
    qualifiers: Mapping[str, str],
    *fact_ids: str | None,
) -> list[Named]:
    return [
        Named(_text(key), metric, table, geography, qualifiers)
        for key in fact_ids
        if key is not None
    ]


def here_slots(here: Mapping[str, Any], place: Mapping[str, str]) -> list[Named]:
    """What each slot of the part ``here`` asks of its Fact, by its place there.

    A published figure stands on the key of its own slot: its parcel, its
    zoning, its district, zone or municipality. A count or a distance of the
    listed places stands on the pressed place. The qualifiers are the slot's
    own field, table, place, use, basis, property type or document type."""
    from eii_product.api.public_layers import GUIDE_BOUNDS

    found: list[Named] = []
    for item in here["plot"]["items"]:
        at, table = (
            _public("feature:" + _text(item["key"]).removeprefix("parcels:")),
            "pub_parcel",
        )
        found += _named("parcel_area", table, at, {}, item["area_fact_id"])
        for field in ("start", "end"):
            asked = {"field": field + "_date"}
            found += _named("parcel_date", table, at, asked, item[field + "_fact_id"])
    for item in here["zoning"]["items"]:
        at = _public("feature:" + _text(item["key"]).removeprefix("zoning:"))
        found += _named("permitted_use", "pub_zoning", at, {}, item["fact_id"])
    for item in here["places"]["counts"]:
        table, asked = item["table"], {"source_table": item["table"]}
        found += _named("places_in_reach", table, place, asked, item["fact_id"])
    for item in here["places"]["items"]:
        table, key = item["table"], _text(item["key"]).partition(":")[2]
        asked = {"source_table": table, "feature_key": key}
        found += _named(
            "place_straight_distance", table, place, asked, item["distance_fact_id"]
        )
    prices = here["land_price"]
    for item in prices["items"]:
        at, table = _public(prices["key"]), "pub_land_price"
        asked = {key: item[key] for key in ("use_category", "price_basis")}
        found += _named("guide_price_class", table, at, asked, item["fact_id"])
        found += _named(
            "guide_price_published", table, at, asked, item["published_fact_id"]
        )
    for item in prices.get("ranges", ()):
        at, table = _public(prices["key"]), "pub_land_price"
        asked = {key: item[key] for key in ("use_category", "price_basis")}
        for slot, metric, original, published in GUIDE_BOUNDS:
            found += _named(metric, table, at, asked, item[slot])
            found += _named(published, table, at, asked, item[original])
    for area in here["district"]["areas"]:
        at = _public(area["key"])
        for item in area["sales"]["items"]:
            asked = {"use_category": item["property_type"], "source_table": _SALES}
            found += _named("district_sale", _SALES, at, asked, item["median_fact_id"])
            found += _named(
                "district_sale_count", _SALES, at, asked, item["count_fact_id"]
            )
        census = area["residents"]
        level = census.get("geography", "")
        if not census["items"] and level is not None:
            raise ValueError("chain_refused")
        for item in census["items"]:
            at = _public(item["key"])
            code = at["public_code"]
            if (
                level not in ("district", "zone")
                or not code.startswith(level + ":")
                or (level == "district" and code != area["key"])
            ):
                raise ValueError("chain_refused")
            table = "pub_census_" + level
            asked = {"indicator": "residents"}
            found += _named("census_residents", table, at, asked, item["fact_id"])
    for area in here["municipality"]["areas"]:
        at, table = _public(area["key"]), "pub_licence_active"
        found += _named(
            "municipality_licences_active", table, at, {}, area["licences"]["fact_id"]
        )
        for item in area["permits"]["items"]:
            asked = {
                "category": item["document_type"],
                "breakdown_key": item["permit_type"],
            }
            found += _named(
                "municipality_permit_documents",
                "pub_building_permits",
                at,
                asked,
                item["fact_id"],
            )
        found += _named(
            "municipality_residents",
            "pub_population_municipality",
            at,
            {"indicator": "residents"},
            area["residents"]["fact_id"],
        )
    return found


def named_slots(payload: Mapping[str, Any], area_id: str) -> list[Named]:
    """Each slot of a point answer that names a Fact, with what its figure must
    be: the part ``here``, the centres, the station, the count, and the ratio
    of each holding zone (``series`` holds zone keys and names no Fact).

    The count and each distance stand on the pressed place, a distance under
    the key of its feature; a ratio stands on the zone of its own row, under
    the fixed utility of the method and the first year of that row. The
    period alone is left to the Fact."""
    place = {"kind": "area_shape", "area_id": area_id}
    here = payload.get("here")
    found = here_slots(here, place) if here else []
    for part, metric, table in (
        ("nearest", "centre_distance", _CENTRES),
        ("station", "station_distance", _STATIONS),
    ):
        slot = payload.get(part) or {}
        keys = slot.get("keys", [])
        ids = slot.get("fact_ids", [])
        names = slot.get("names", [])
        if not all(isinstance(items, list) for items in (keys, ids, names)):
            raise ValueError("chain_refused")
        try:
            for key, named, _ in zip(keys, ids, names, strict=True):
                asked = {"feature_key": _text(key)}
                found.append(Named(_text(named), metric, table, place, asked))
        except ValueError:
            raise ValueError("chain_refused") from None
    within = payload.get("within") or {}
    found += _named(
        "centres_in_radius", _CENTRES, place, {}, within.get("count_fact_id")
    )
    for item in within.get("items") or []:
        asked = {"feature_key": _text(item["key"])}
        found += _named("centre_distance", _CENTRES, place, asked, item.get("fact_id"))
    for row in payload.get("multiple") or []:
        asked = {"utility": "electricity", "base_period": str(row.get("year_before"))}
        at = _public(row.get("zone_key"))
        found += _named("ranked_ratio", UTILITY_TABLE, at, asked, row.get("fact_id"))
    return found
