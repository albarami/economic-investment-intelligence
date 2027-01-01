"""What the release holds at the pressed spot: the part ``here`` of the point read.

Finest first: the building, the plot, the zoning, the listed places, the
district and the municipality. Every figure stays on its own geography and
keeps its own date. What the release does not hold has a state, a reason and
no figure. Nothing here puts the point, or its identifier, into a text.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from typing import Any

from pydantic import ValidationError

from eii_core.calc.point_here import (
    TableBoxes,
    box_of,
    holding,
    listed_nearest_first,
    newest_period,
    newest_total,
)
from eii_core.calc.point_reads import (
    PERIOD_ABSENT,
    PointFeature,
    SourceRef,
    ZoneFeature,
    multipart_zone_of_point,
)
from eii_core.calc.public_methods import price_per_square_metre
from eii_core.facts import Fact
from eii_core.layer_text import (
    _PUBLISHED_TEXT_WITHHELD_REASONS,
    _published_text_reason,
)
from eii_core.reasons import closed_code
from eii_product.api.building_heights import ReleasedBuildingHeights
from eii_product.api.public_layers import (
    GUIDE_BOUNDS,
    MONTH_KEY,
    LayerRead,
    _arabic_name,
    _sale_features,
    guide_range,
    segments,
)
from eii_product.api.release import _project_sources
from eii_product.store.protocol import ReleaseStore
from eii_product.tools.fact_builder import STORED_UNITS
from eii_product.tools.make_area import (
    MakeAreaContext,
    PublicPoint,
    _point_feature_ids,
)
from eii_product.tools.plot_index import PlotIndex, outline_parts
from eii_product.tools.point_context import (
    POINT_KEY,
    _closed,
    _credits,
    _keyed,
    _outline,
)
from eii_product.tools.point_facts import place_fact

# The slot keys in the order in which the page shows them, finest first. The
# keys that the part does not hold name the present slots of the answer.
ORDER = (
    "building",
    "plot",
    "zoning",
    "places",
    "land_price",
    "district",
    "nearest",
    "station",
    "municipality",
    "multiple",
)
LISTED_LIMIT = 50
# The named reads of this part, beside those of the present slots.
HERE_QUERY_NAMES = (
    "layer_district_geometry",
    "point_here_municipalities",
    "point_here_land_prices",
    "point_here_sales",
    "point_here_census_district",
    "point_here_census_zone",
    "point_here_licences",
    "point_here_permits",
    "point_here_population",
    "point_here_places",
    "point_here_places_fsq",
    "point_here_parcels",
    "point_here_zoning",
)
COVERED, NONE_HERE, NO_COVERAGE, PREPARING = (
    "covered",
    "none_here",
    "no_coverage",
    "preparing",
)
NOT_RELEASED = "table_not_released"
PLACE_LAYER = "public_places"
# Each place table: its read by key, its key column and the column of its kind.
PLACE_TABLES = {
    "pub_place": ("point_here_places", "place_id", "category"),
    "pub_place_fsq": ("point_here_places_fsq", "fsq_place_id", "category_labels"),
}
# A sale row without a positive deal count has no figure; it is no broken chain.
_ROW_WITHOUT_FIGURE = "sale_count_missing"
Credit = tuple[str, str | None]
# The places of the four facts of one range in its entry, by the land layer's own
# table: both ends per square metre, then both as published per square foot.
RANGE_IDS = tuple(bound[at] for at in (0, 2) for bound in GUIDE_BOUNDS)


@dataclass(frozen=True)
class HereContext:
    """What the serving process holds beside the store: the index of the two
    large tables, the released outlines of buildings, and the positions of the
    listed rows whose display context is unproven; each may be absent. Without
    the last no count of a directory is known, and none is given."""

    index: PlotIndex | None
    heights: ReleasedBuildingHeights | None
    unproven: Callable[[], Mapping[str, tuple[PublicPoint, ...]]] | None = None

    def part(
        self,
        store: ReleaseStore,
        area_id: str,
        context: MakeAreaContext,
        outline: Mapping[str, object],
        point: tuple[float, float],
        zone: Mapping[str, Any],
    ) -> tuple[dict[str, Any], list[Fact]]:
        """The slots of this spot and their Facts, the present slots untouched."""
        spot = _Spot(self, store, area_id, point)
        layers = (
            context.public_points
            if context.point_snapshot is None
            else context.point_snapshot()
        )
        shown = None if layers is None else layers.get(PLACE_LAYER, ())
        inside = _point_feature_ids(layers, outline)
        reach = None if inside is None else set(inside.get(PLACE_LAYER, ()))
        building, within = spot.building(shown)
        unknown = set() if reach is None else self.unknown(outline)
        places, listed = spot.places(reach, within, unknown)
        building["places"], building["more"] = (
            listed[:LISTED_LIMIT],
            len(listed) > LISTED_LIMIT,
        )
        building["sources"] = spot.records(
            {(item["table"], item["source_id"]) for item in building["places"]}
        )
        zones = [str(item["feature_id"]) for item in zone["outlines"]]
        districts = spot.read.rows("district", "layer_district_geometry")
        part = {
            "order": list(ORDER),
            "building": building,
            "plot": spot.outlines("pub_parcel", "no_parcel_here", spot.parcel),
            "zoning": spot.outlines("pub_zoning", "no_zoning_here", spot.zoning),
            "places": places,
            "land_price": spot.land_price(
                districts, spot.read.rows("pub_land_price", "point_here_land_prices")
            ),
            "district": spot.district(zones, districts),
            "municipality": spot.municipality(),
        }
        return part, list(spot.read.facts.values())

    def unknown(self, outline: Mapping[str, object]) -> set[str]:
        """The directories whose count is unknown at this spot. ``pub_place``
        while any row of it, in any place, is unreviewed: also 0 would hide
        what was not looked at. Another directory where a row of its own that
        is left out lies inside the reach: the number would be too low."""
        if self.unproven is None:
            return set(PLACE_TABLES)
        unproven = self.unproven()
        held = _point_feature_ids(unproven, outline) or {}
        return {
            table
            for table, points in unproven.items()
            if held.get(table) or (points and table == "pub_place")
        }


@lru_cache(maxsize=2)
def _building_boxes(
    heights: ReleasedBuildingHeights,
) -> tuple[TableBoxes, dict[str, tuple[Any, ...]]]:
    """The box and the outline of every released building, made at first use."""
    parts = {
        str(item["building_key"]): tuple(
            (tuple((lat, lon) for lon, lat in ring),) for ring in item["footprint"]
        )
        for item in heights.buildings
    }
    return TableBoxes.of((key, box_of(value)) for key, value in parts.items()), parts


def _holding(
    point: tuple[float, float], outlines: Sequence[tuple[str, tuple[Any, ...]]]
) -> tuple[str, ...]:
    """The keys of the outlines that hold the point: edge included, with every
    part and every hole. Only the keys are taken of this read."""
    zones = [
        ZoneFeature(key, None, None, parts, SourceRef(key, PERIOD_ABSENT, None))
        for key, parts in outlines
    ]
    try:
        return multipart_zone_of_point(point, zones).keys
    except ValueError as error:
        raise ValueError(_closed(error)) from None


def _slot(
    state: str,
    reason: str | None,
    keys: Iterable[str] = (),
    fact_ids: Iterable[str] = (),
    sources: Iterable[dict[str, Any]] = (),
    **more: Any,
) -> dict[str, Any]:
    return {
        "state": state,
        "reason": reason,
        "keys": list(keys),
        "fact_ids": list(fact_ids),
        "sources": list(sources),
        **more,
    }


def _part(state: str, reason: str | None, **more: Any) -> dict[str, Any]:
    return {"state": state, "reason": reason, **more}


class _Spot:
    """One press: its reads, its Facts and the credits of its slots."""

    def __init__(
        self,
        here: HereContext,
        store: ReleaseStore,
        area_id: str,
        point: tuple[float, float],
    ) -> None:
        self.here = here
        self.store = store
        self.area_id = area_id
        self.point = point
        self.read = LayerRead(store, POINT_KEY)

    # --- Facts and credits ---------------------------------------------------

    def fact(self, table: str, *args: Any, **kwargs: Any) -> Fact:
        """A published figure with the chain of its table, or the refusal of
        that chain: a figure without its own chain is never sent."""
        fact = self.read.fact(table, *args, **kwargs)
        if fact is None:
            raise ValueError(self.read.withheld[-1]["reason_key"])
        return fact

    def records(self, used: Iterable[Credit]) -> list[dict[str, Any]]:
        """The registry record of each source used, each checked on the chain
        of its table. A table without a named source gives its whole chain."""
        pairs = set(used)
        held: dict[str, dict[str, Any]] = {}
        for table in sorted({table for table, _source in pairs}):
            named = sorted(s for name, s in pairs if name == table and s is not None)
            credits = _credits(
                self.read, table, [{"source_id": source} for source in named]
            )
            whole = (table, None) in pairs
            held.update(
                {key: row for key, row in credits.items() if whole or key in named}
            )
        return [
            record.model_dump()
            for record in _project_sources([held[key] for key in sorted(held)])
        ]

    # --- The building and the listed places ----------------------------------

    def building(
        self, shown: Sequence[tuple[str, Any, Any]] | None
    ) -> tuple[dict[str, Any], set[str]]:
        """The released outline that holds the point, and the identifiers of the
        shown places whose published position lies inside it."""
        caveat: dict[str, Any] = {"caveat_keys": ["listed_by_published_position"]}
        heights = self.here.heights
        if heights is None:
            return _slot(NO_COVERAGE, "outlines_not_released", **caveat), set()
        boxes, parts = _building_boxes(heights)
        candidates = holding(boxes, *self.point)
        keys = _holding(self.point, [(key, parts[key]) for key in candidates])
        if not keys:
            return _slot(NONE_HERE, "no_outline_here", **caveat), set()
        within: set[str] = set()
        for key in keys:
            box = TableBoxes.of([(key, box_of(parts[key]))])
            for identifier, latitude, longitude in shown or ():
                position = (float(latitude), float(longitude))
                if holding(box, *position) and _holding(position, [(key, parts[key])]):
                    within.add(identifier)
        return _slot(COVERED, None, keys, **caveat), within

    def places(
        self, reach: set[str] | None, within: set[str], unknown: Collection[str]
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        """The listed places inside the reach, nearest first, each table with a
        count of its own; and the rows of the places inside the building. A
        table whose count is unknown is left out of the slot whole: no count,
        no item, no distance and no credit; the building keeps its shown rows."""
        caveat: dict[str, Any] = {
            "caveat_keys": ["open_listings_incomplete"],
            "counts": [],
            "items": [],
        }
        tables = [name for name in PLACE_TABLES if name in self.read.declared]
        if not tables:
            return _slot(NO_COVERAGE, NOT_RELEASED, **caveat), []
        if reach is None:
            return _slot(NO_COVERAGE, "places_snapshot_absent", **caveat), []
        counted = [name for name in tables if name not in unknown]
        wanted = sorted(
            identifier.removeprefix(PLACE_LAYER + ":") for identifier in reach | within
        )
        features: dict[str, list[PointFeature]] = {}
        rows: dict[str, tuple[str, dict[str, Any]]] = {}
        inside: list[dict[str, Any]] = []
        seen: set[str] = set()
        for table in tables:
            query, column, _kind = PLACE_TABLES[table]
            found = self.read.rows(table, query, **{column: wanted}) if wanted else []
            credits = _credits(self.read, table, found)
            features[table] = []
            for row in found:
                identifier = PLACE_LAYER + ":" + str(row[column])
                # The map names a place by its identifier alone. Two rows of
                # one identifier cannot say which of them the map shows, so
                # neither is listed: a row that the map withholds stays out.
                if identifier in seen:
                    raise ValueError("duplicate_feature_key")
                seen.add(identifier)
                if identifier in within:
                    inside.append(self._listed(table, row))
                if identifier not in reach or table in unknown:
                    continue
                key = table + "|" + str(row[column])
                rows[key] = (table, row)
                dated = str(credits[row["source_id"]]["retrieved_on"])
                features[table].append(
                    PointFeature(
                        key,
                        None,
                        None,
                        float(row["lat"]),
                        float(row["lon"]),
                        SourceRef(str(row["source_id"]), dated, None),
                    )
                )
        counts = []
        for table in counted:
            count, _nearest = listed_nearest_first(
                self.point, features[table], LISTED_LIMIT
            )
            fact = place_fact(self.store, self.area_id, table, None, count)
            self.read.facts[fact.fact_id] = fact
            counts.append({"table": table, "fact_id": fact.fact_id})
        _count, nearest = listed_nearest_first(
            self.point, [f for table in tables for f in features[table]], LISTED_LIMIT
        )
        items = []
        for key, _unrounded, shown in nearest:
            table, row = rows[key]
            item = self._listed(table, row)
            fact = place_fact(
                self.store, self.area_id, table, item["key"].split(":", 1)[1], shown
            )
            self.read.facts[fact.fact_id] = fact
            items.append({**item, "distance_fact_id": fact.fact_id})
        # Without an item, a table that is left out is a place that could not
        # be read here; "none stands here" is said only of a count that is known.
        state, reason = (
            (COVERED, None)
            if items
            else (NO_COVERAGE, "places_snapshot_absent")
            if len(counted) < len(tables)
            else (NONE_HERE, "no_listed_place_in_reach")
        )
        slot = _slot(
            state,
            reason,
            [item["key"] for item in items],
            [
                *(count["fact_id"] for count in counts),
                *(item["distance_fact_id"] for item in items),
            ],
            self.records((table, None) for table in counted),
            caveat_keys=caveat["caveat_keys"],
            counts=counts,
            items=items,
        )
        return slot, sorted(inside, key=lambda item: (item["key"], item["table"]))

    def _listed(self, table: str, row: Mapping[str, Any]) -> dict[str, Any]:
        """One listed place as its source publishes it, with no figure."""
        _query, column, kind = PLACE_TABLES[table]
        identifier = str(row[column])
        arabic = _arabic_name(row, identifier)
        return {
            "key": PLACE_LAYER + ":" + identifier,
            "table": table,
            "kind": segments(str(row[kind]), identifier),
            "name_segments": segments(str(row["name"]), identifier),
            **({} if arabic is None else {"name_ar": arabic}),
            "source_id": str(row["source_id"]),
        }

    # --- The plot and the zoning ---------------------------------------------

    def outlines(self, table: str, none_here: str, item: Any) -> dict[str, Any]:
        """Every row of one large table whose outline holds the point. The
        candidates come from the index, the rows from one read by key. A row
        that holds the point and cannot be shown is named as withheld: it is
        neither left out silently nor called an absence."""
        empty: dict[str, Any] = {"items": [], "withheld": []}
        if table not in self.read.declared:
            return _slot(NO_COVERAGE, NOT_RELEASED, **empty)
        if self.here.index is None:
            return _slot(NO_COVERAGE, "release_not_mounted", **empty)
        tables = self.here.index.tables()
        if tables is None:
            return _slot(PREPARING, "index_preparing", **empty)
        candidates = sorted(holding(tables[table].boxes, *self.point))
        query = "point_here_parcels" if table == "pub_parcel" else "point_here_zoning"
        rows = (
            _keyed(self.read.rows(table, query, feature_key=candidates), "feature_key")
            if candidates
            else []
        )
        by_key = {str(row["feature_key"]): row for row in rows}
        held = _holding(
            self.point,
            [(key, outline_parts(row["geometry"])) for key, row in by_key.items()],
        )
        made = [item(by_key[key]) for key in held]
        items = [found for found in made if not isinstance(found, str)]
        withheld = [{"reason_key": found} for found in made if isinstance(found, str)]
        if not items and withheld:
            return _slot(NO_COVERAGE, "row_withheld", items=[], withheld=withheld)
        if not items:
            return _slot(NONE_HERE, none_here, **empty)
        return _slot(
            COVERED,
            None,
            [found["key"] for found in items],
            [
                found[name]
                for found in items
                for name in ("fact_id", "area_fact_id", "start_fact_id", "end_fact_id")
                if found.get(name) is not None
            ],
            self.records((table, str(by_key[key]["source_id"])) for key in held),
            items=items,
            withheld=withheld,
        )

    def parcel(self, row: Mapping[str, Any]) -> dict[str, Any]:
        """The published area and the dates of one parcel, as the layer keys it."""
        key, table = str(row["feature_key"]), "pub_parcel"
        code, source = "feature:" + key, str(row["source_id"])
        # A parcel without a published area has no figure, and none is made.
        area = (
            None
            if row["area_m2"] is None
            else self.fact(
                table,
                "parcel_area",
                row["area_m2"],
                "square_metre",
                "published",
                code,
                source_id=source,
            ).fact_id
        )
        dates = {
            field: None
            if row[field] is None
            else self.fact(
                table,
                "parcel_date",
                str(row[field]),
                "calendar_date",
                "published",
                code,
                {"field": field},
                source_id=source,
                labels=("Parcel record date", "تاريخ سجل القطعة"),
            ).fact_id
            for field in ("start_date", "end_date")
        }
        return {
            "key": "parcels:" + key,
            "area_fact_id": area,
            "start_fact_id": dates["start_date"],
            "end_fact_id": dates["end_date"],
        }

    def zoning(self, row: Mapping[str, Any]) -> dict[str, Any] | str:
        """The published designation and rules of one zoning polygon, as the
        source's own words; or the reason for which the layer withholds it."""
        key, table = str(row["feature_key"]), "pub_zoning"
        value, unit = key, "published_text"
        if not any(c.isdecimal() for c in key):
            held = self.read.table_chain(table)
            if isinstance(held, ValueError):
                raise held
            value, unit = held[0].retrieved, "calendar_date"
        try:
            fact = self.fact(
                table,
                "permitted_use",
                value,
                unit,
                "published",
                "feature:" + key,
                source_id=str(row["source_id"]),
            )
        except ValidationError as error:
            code = _published_text_reason(error)
            if unit != "published_text" or code not in _PUBLISHED_TEXT_WITHHELD_REASONS:
                raise
            return code
        words = {
            name: row[column]
            for name, column in (
                ("zoning_code", "zoning_code"),
                ("permitted_use", "permitted_uses"),
                ("height_rule", "height_rule"),
                ("setback_rule", "setback_rule"),
            )
            if row[column] is not None
        }
        return {"key": "zoning:" + key, "fact_id": fact.fact_id, "words": words}

    # --- The district and the municipality -----------------------------------

    def _areas(self, rows: list[dict[str, Any]], field: str) -> list[dict[str, Any]]:
        rows = _keyed(rows, field)
        by_key = {str(row[field]): row for row in rows}
        if len(by_key) != len(rows):
            raise ValueError("duplicate_feature_key")
        held = _holding(
            self.point,
            [(key, _outline(row["geometry"])[1]) for key, row in by_key.items()],
        )
        return [by_key[key] for key in held]

    def _named(self, level: str, key: str, row: Mapping[str, Any]) -> dict[str, Any]:
        record = level + ":" + key
        arabic = _arabic_name(row, record)
        return {
            "key": record,
            "name_segments": segments(str(row["name_en"]), record),
            **({} if arabic is None else {"name_ar": arabic}),
        }

    def district(
        self, zones: Sequence[str], districts: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """The district that holds the point, with its own figures only."""
        if "district" not in self.read.declared:
            return _slot(NO_COVERAGE, NOT_RELEASED, areas=[])
        held = self._areas(districts, "district_key")
        if not held:
            return _slot(NONE_HERE, "no_district_here", areas=[])
        areas: list[dict[str, Any]] = []
        ids: list[str] = []
        used: set[Credit] = set()
        for row in held:
            key = str(row["district_key"])
            sales = self._sales(row, used)
            residents = self._residents(key, zones, used)
            areas.append(
                {
                    **self._named("district", key, row),
                    "sales": sales,
                    "residents": residents,
                }
            )
            for item in sales["items"]:
                ids += [item["median_fact_id"], item["count_fact_id"]]
            ids += [item["fact_id"] for item in residents["items"]]
        return _slot(
            COVERED,
            None,
            [area["key"] for area in areas],
            ids,
            self.records(used),
            areas=areas,
        )

    def land_price(
        self,
        districts: Sequence[Mapping[str, Any]],
        prices: Sequence[Mapping[str, Any]],
    ) -> dict[str, Any]:
        """Select by the published outline, including its edge, before choosing a year."""
        if not {"district", "pub_land_price"} <= self.read.declared:
            return _slot(NO_COVERAGE, NOT_RELEASED, items=[], outlines_disagree=[])
        # One order, by character code, for the answer and for its check: a
        # database may sort words by its language, and the two would differ. An
        # empty name stands first, so that the check of the rows refuses it.
        names = ("district_key", "use_category", "period")
        prices = sorted(prices, key=lambda row: [row[name] or "" for name in names])
        by_key = {row["district_key"]: row for row in districts}
        groups: dict[str, list[Mapping[str, Any]]] = {}
        for row in prices:
            groups.setdefault(row["geometry"], []).append(row)
        held = set(
            _holding(self.point, [(shape, _outline(shape)[1]) for shape in groups])
        )
        disputed = {
            row["district_key"]
            for row in prices
            if row["outline_relation"] == "disjoint"
            and (
                row["geometry"] in held
                or _holding(
                    self.point,
                    [
                        (
                            row["district_key"],
                            _outline(by_key[row["district_key"]]["geometry"])[1],
                        )
                    ],
                )
            )
        }
        warnings = [
            self._named("district", key, by_key[key]) for key in sorted(disputed)
        ]
        rows = [row for shape in held for row in groups[shape]]
        keys = {row["district_key"] for row in rows}
        if len(held) != 1 or len(keys) != 1:
            reason = "price_outlines_meet" if held else "no_price_outline_here"
            return _slot(NONE_HERE, reason, items=[], outlines_disagree=warnings)
        key = next(iter(keys))
        used: set[Credit] = set()
        part = self._prices(key, rows, used)
        ids = [
            item[field]
            for entries, fields in (
                (part["items"], ("fact_id", "published_fact_id")),
                (part.get("ranges", ()), RANGE_IDS),
            )
            for item in entries
            for field in fields
            if item[field] is not None
        ]
        name = self._named("district", key, by_key[key])
        return _slot(
            keys=[name["key"]],
            fact_ids=ids,
            sources=self.records(used),
            outlines_disagree=warnings,
            **name,
            **part,
        )

    def _prices(
        self, key: str, rows: Sequence[Mapping[str, Any]], used: set[Credit]
    ) -> dict[str, Any]:
        """The newest single prices and ranges. Keep the published unit beside
        the conversion, and both ends of a range or neither."""
        table = "pub_land_price"
        newest = newest_period(str(row["period"]) for row in rows)
        items: list[dict[str, Any]] = []
        ranges: list[dict[str, Any]] = []
        withheld: list[dict[str, str]] = []
        for row in rows:
            if row["period"] != newest:
                continue
            basis = row["price_basis"]
            if basis not in ("per_ft2", "per_m2"):
                withheld.append({"reason_key": "price_basis_unknown"})
                continue
            # Decision 0239 requires a single price alone or a complete range.
            low, high = row["guide_price_low"], row["guide_price_high"]
            single = row["guide_price"] is not None
            if (single and (low is not None or high is not None)) or (
                not single and (low is None or high is None or not 0 < low < high)
            ):
                withheld.append({"reason_key": "guide_price_form_invalid"})
                continue
            used.add((table, str(row["source_id"])))
            if row["guide_price"] is None:
                # The land layer's own function makes the four facts of a range.
                ends = guide_range(self.read, row)
                if ends is None:
                    raise ValueError(self.read.withheld[-1]["reason_key"])
                ranges.append(
                    {
                        "use_category": row["use_category"],
                        "price_basis": basis,
                        **{slot: ends.get(slot) for slot in RANGE_IDS},
                    }
                )
                continue
            code = "district:" + key
            named = {"use_category": row["use_category"], "price_basis": basis}
            # The store normalises whole decimal cells to int, not Decimal.
            price = Decimal(row["guide_price"])
            shown = self.fact(
                table,
                "guide_price_class",
                price_per_square_metre(price, basis),
                "qar_per_m2",
                row["period"],
                code,
                named,
                caveats=("calculated",) if basis == "per_ft2" else (),
                source_id=row["source_id"],
                labels=("Guide price", "سعر استرشادي"),
            )
            published = (
                self.fact(
                    table,
                    "guide_price_published",
                    row["guide_price"],
                    "qar_per_ft2",
                    row["period"],
                    code,
                    named,
                    source_id=row["source_id"],
                )
                if basis == "per_ft2"
                else None
            )
            items.append(
                {
                    **named,
                    "fact_id": shown.fact_id,
                    "published_fact_id": published.fact_id if published else None,
                }
            )
        more: dict[str, Any] = {"ranges": ranges} if ranges else {}
        if withheld:
            more["withheld"] = withheld
        if not items and not ranges and withheld:
            return _part(NO_COVERAGE, "row_withheld", items=[], **more)
        if not items and not ranges:
            return _part(NONE_HERE, "no_single_price_here", items=[])
        return _part(COVERED, None, items=items, **more)

    def _sales(self, district: Mapping[str, Any], used: set[Credit]) -> dict[str, Any]:
        """The recorded sales of the newest year that has any, by property
        type, each with its count of deals and its median, as the layer."""
        table = "pub_property_sale"
        if table not in self.read.declared:
            return _part(NO_COVERAGE, NOT_RELEASED, items=[])
        key = str(district["district_key"])
        rows = self.read.rows(table, "point_here_sales", district_key=[key])
        seen = len(self.read.withheld)
        while rows:
            newest = newest_period(str(row["period"]) for row in rows)
            features = _sale_features(
                self.read,
                {key: dict(district)},
                table,
                [row for row in rows if row["period"] == newest],
            )
            for entry in self.read.withheld[seen:]:
                if entry["reason_key"] != _ROW_WITHOUT_FIGURE:
                    raise ValueError(closed_code(entry["reason_key"], "chain_refused"))
            if features:
                used.update((table, str(item["source_id"])) for item in features)
                return _part(
                    COVERED,
                    None,
                    items=[
                        {
                            "property_type": item["class_group"],
                            "median_fact_id": item["fact_id"],
                            "count_fact_id": item["deal_count_fact_id"],
                        }
                        for item in features
                    ],
                )
            rows = [row for row in rows if row["period"] != newest]
        return _part(NONE_HERE, "no_recorded_sale_here", items=[])

    def _residents(
        self, key: str, zones: Sequence[str], used: set[Credit]
    ) -> dict[str, Any]:
        """The residents of the census: the district's own row, or else the
        rows of the zones that hold the point, each on its own geography."""
        levels = (
            ("district", "pub_census_district", "district_key", [key]),
            (
                "zone",
                "pub_census_zone",
                "zone_code",
                sorted(zone.removeprefix("zone:") for zone in zones),
            ),
        )
        if not any(table in self.read.declared for _l, table, _c, _k in levels):
            return _part(NO_COVERAGE, NOT_RELEASED, geography=None, items=[])
        for level, table, column, keys in levels:
            items = [
                {"key": level + ":" + own, "fact_id": fact.fact_id}
                for own in keys
                if (
                    fact := self._newest(
                        table,
                        "point_here_census_" + level,
                        column,
                        own,
                        "census_residents",
                        level,
                        # Arabic pending-native-review
                        ("Residents of the census", "السكان في التعداد"),
                        used,
                    )
                )
                is not None
            ]
            if items:
                return _part(COVERED, None, geography=level, items=items)
        return _part(NONE_HERE, "no_census_row_here", geography=None, items=[])

    def _newest(
        self,
        table: str,
        query: str,
        column: str,
        key: str,
        metric: str,
        level: str,
        labels: tuple[str, str],
        used: set[Credit],
    ) -> Fact | None:
        """The residents of the newest period of one geography, as stored."""
        if table not in self.read.declared:
            return None
        rows = [
            row
            for row in self.read.rows(table, query, **{column: [key]})
            if row["indicator"] == "residents"
        ]
        newest = newest_period(str(row["period"]) for row in rows)
        if newest is None:
            return None
        (row,) = [row for row in rows if row["period"] == newest]
        unit = STORED_UNITS.get(row["unit"])
        if unit is None:
            raise ValueError("input_type_invalid")
        used.add((table, str(row["source_id"])))
        return self.fact(
            table,
            metric,
            row["value"],
            unit,
            newest,
            level + ":" + key,
            {"indicator": "residents"},
            source_id=row["source_id"],
            labels=labels,
        )

    def municipality(self) -> dict[str, Any]:
        """The municipality that holds the point; each figure is of the whole
        municipality and says so."""
        caveat: dict[str, Any] = {"caveat_keys": ["whole_municipality"]}
        table = "municipality"
        if table not in self.read.declared:
            return _slot(NO_COVERAGE, NOT_RELEASED, areas=[], **caveat)
        held = self._areas(
            self.read.rows(table, "point_here_municipalities"), "municipality_code"
        )
        if not held:
            return _slot(NONE_HERE, "no_municipality_here", areas=[], **caveat)
        areas: list[dict[str, Any]] = []
        ids: list[str] = []
        used: set[Credit] = set()
        for row in held:
            code = str(row["municipality_code"])
            licences = self._licences(code, used)
            permits = self._permits(code, used)
            people = self._newest(
                "pub_population_municipality",
                "point_here_population",
                "municipality_code",
                code,
                "municipality_residents",
                "municipality",
                ("Residents of the municipality", "سكان البلدية"),
                used,
            )
            released = "pub_population_municipality" in self.read.declared
            residents = (
                _part(COVERED, None, fact_id=people.fact_id)
                if people is not None
                else _part(NONE_HERE, "no_population_row_here", fact_id=None)
                if released
                else _part(NO_COVERAGE, NOT_RELEASED, fact_id=None)
            )
            areas.append(
                {
                    **self._named("municipality", code, row),
                    "licences": licences,
                    "permits": permits,
                    "residents": residents,
                }
            )
            ids += [
                fact_id
                for fact_id in (
                    licences["fact_id"],
                    *(item["fact_id"] for item in permits["items"]),
                    residents["fact_id"],
                )
                if fact_id is not None
            ]
        return _slot(
            COVERED,
            None,
            [area["key"] for area in areas],
            ids,
            self.records(used),
            areas=areas,
            **caveat,
        )

    def _licences(self, code: str, used: set[Credit]) -> dict[str, Any]:
        """The active licences of the newest snapshot: the exact sum of the
        municipality's own rows of that snapshot, over its activities."""
        table = "pub_licence_active"
        if table not in self.read.declared:
            return _part(NO_COVERAGE, NOT_RELEASED, fact_id=None)
        rows = self.read.rows(table, "point_here_licences", municipality_code=[code])
        total = newest_total([(str(r["period"]), r["active_count"]) for r in rows])
        if total is None:
            return _part(NONE_HERE, "no_licence_row_here", fact_id=None)
        period, count = total
        fact = self.fact(
            table,
            "municipality_licences_active",
            count,
            "count",
            period,
            "municipality:" + code,
            caveats=("calculated",),
            # Arabic pending-native-review
            labels=(
                "Active licences added over all activities",
                "مجموع الرخص السارية لكل الأنشطة",
            ),
        )
        used.update(
            (table, str(row["source_id"])) for row in rows if row["period"] == period
        )
        return _part(COVERED, None, fact_id=fact.fact_id)

    def _permits(self, code: str, used: set[Credit]) -> dict[str, Any]:
        """The building permits and completion certificates of the newest
        month: each published row over all building types, none added."""
        table = "pub_building_permits"
        if table not in self.read.declared:
            return _part(NO_COVERAGE, NOT_RELEASED, items=[])
        rows = [
            row
            for row in self.read.rows(
                table, "point_here_permits", municipality_code=[code]
            )
            if MONTH_KEY.fullmatch(str(row["period"])) and row["building_type"] == "all"
        ]
        month = newest_period(str(row["period"]) for row in rows)
        if month is None:
            return _part(NONE_HERE, "no_permit_row_here", items=[])
        items = []
        for row in sorted(
            (row for row in rows if row["period"] == month),
            key=lambda row: (row["document_type"], row["permit_type"]),
        ):
            fact = self.fact(
                table,
                "municipality_permit_documents",
                row["document_count"],
                "count",
                month,
                "municipality:" + code,
                {
                    "category": row["document_type"],
                    "breakdown_key": row["permit_type"],
                },
                source_id=row["source_id"],
                labels=("Building documents issued", "وثائق البناء الصادرة"),
            )
            used.add((table, str(row["source_id"])))
            items.append(
                {
                    "document_type": row["document_type"],
                    "permit_type": row["permit_type"],
                    "fact_id": fact.fact_id,
                }
            )
        return _part(COVERED, None, items=items)
