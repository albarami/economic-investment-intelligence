"""Closed helpers of one point read: its Facts' bindings and its verified rows."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, cast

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


def point_metric(fact: Fact, payload: Mapping[str, Any]) -> str:
    """The point metric of the slot that names this Fact: the count, the
    centres, the station, or ranked_ratio for a reused C9 Fact that a row of
    `multiple` names (`series` holds zone keys and names no Fact). A Fact that
    no slot names has no metric, and the whole answer is refused."""
    within = payload.get("within") or {}
    if within.get("count_fact_id") == fact.fact_id:
        return "centres_in_radius"
    nearest = payload.get("nearest") or {}
    if fact.fact_id in nearest.get("fact_ids", []):
        return "centre_distance"
    station = payload.get("station") or {}
    if fact.fact_id in station.get("fact_ids", []):
        return "station_distance"
    if any(item.get("fact_id") == fact.fact_id for item in within.get("items") or []):
        return "centre_distance"
    if any(row.get("fact_id") == fact.fact_id for row in payload.get("multiple") or []):
        return "ranked_ratio"
    raise ValueError("chain_refused")


def feature_of(fact_id: str, payload: Mapping[str, Any], metric: str) -> str:
    """The feature key bound to this distance Fact."""
    if metric == "station_distance":
        slot = payload.get("station") or {}
        keys, ids = slot.get("keys", []), slot.get("fact_ids", [])
        return str(keys[ids.index(fact_id)])
    nearest = payload.get("nearest") or {}
    if fact_id in nearest.get("fact_ids", []):
        keys, ids = nearest.get("keys", []), nearest.get("fact_ids", [])
        return str(keys[ids.index(fact_id)])
    within = payload.get("within") or {}
    for item in within.get("items") or []:
        if item.get("fact_id") == fact_id:
            return str(item["key"])
    raise ValueError("chain_refused")


def here_metrics(here: Mapping[str, Any] | None) -> dict[str, str]:
    """The metric of each Fact that the part ``here`` names, by its place there."""
    if here is None:
        return {}
    found: dict[str, str] = {}

    def put(metric: str, *fact_ids: str | None) -> None:
        found.update({key: metric for key in fact_ids if key is not None})

    for item in here["plot"]["items"]:
        put("parcel_area", item["area_fact_id"])
        put("parcel_date", item["start_fact_id"], item["end_fact_id"])
    put("permitted_use", *(item["fact_id"] for item in here["zoning"]["items"]))
    put("places_in_reach", *(item["fact_id"] for item in here["places"]["counts"]))
    put(
        "place_straight_distance",
        *(item["distance_fact_id"] for item in here["places"]["items"]),
    )
    prices = here["land_price"]["items"]
    put("guide_price_class", *(i["fact_id"] for i in prices))
    put("guide_price_published", *(i["published_fact_id"] for i in prices))
    for area in here["district"]["areas"]:
        put("district_sale", *(i["median_fact_id"] for i in area["sales"]["items"]))
        put(
            "district_sale_count",
            *(i["count_fact_id"] for i in area["sales"]["items"]),
        )
        put("census_residents", *(i["fact_id"] for i in area["residents"]["items"]))
    for area in here["municipality"]["areas"]:
        put("municipality_licences_active", area["licences"]["fact_id"])
        put(
            "municipality_permit_documents",
            *(item["fact_id"] for item in area["permits"]["items"]),
        )
        put("municipality_residents", area["residents"]["fact_id"])
    return found
