"""Closed reads of listed places and districts; published inputs only."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import TYPE_CHECKING, Any, Literal, cast

from pydantic import BaseModel, Field, field_validator

from eii_core.calc.place_reads import bar_lengths, district_members, order_members
from eii_core.calc.scan_places import number
from eii_core.facts import Fact
from eii_product.api.results import PublicResult
from eii_product.store.protocol import ReleaseStore
from eii_product.tools.area_outline import CircleOutline, PolygonOutline, covers
from eii_product.tools.areas import canonical_json
from eii_product.tools.make_area import ArgumentError

if TYPE_CHECKING:
    from eii_product.api.public_layers import LayerRead

type Kind = Literal[
    "cafes",
    "restaurants",
    "food_shops",
    "hotels",
    "clothes_shops",
    "shopping_malls",
    "banks",
    "pharmacies",
    "gyms",
]
KINDS: dict[Kind, tuple[str, ...]] = {
    "cafes": ("cafe", "coffee_shop"),
    "restaurants": ("restaurant", "fast_food_restaurant"),
    "food_shops": ("food_and_beverage_store", "convenience_store", "superstore"),
    "hotels": ("hotel",),
    "clothes_shops": ("fashion_and_apparel_store",),
    "shopping_malls": ("shopping_mall",),
    "banks": ("bank_or_credit_union",),
    "pharmacies": ("pharmacy_and_drug_store",),
    "gyms": ("gym",),
}
CAVEATS = ("open_listings_incomplete",)
METHOD_VERSION = "place-reads-v1"


class ListedNearInput(BaseModel, strict=True, extra="forbid"):
    kind: Kind
    area_id: str


class DistrictCompareInput(BaseModel, strict=True, extra="forbid"):
    districts: list[str] = Field(min_length=1, max_length=4)
    kind: Kind | None = None

    @field_validator("districts")
    @classmethod
    def unique(cls, keys: list[str]) -> list[str]:
        if len(keys) != len(set(keys)):
            raise ValueError("INVALID_ARGUMENT")
        return keys

    @field_validator("kind", mode="before")
    @classmethod
    def named_kind(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("INVALID_ARGUMENT")
        return value


@dataclass(frozen=True)
class ReadBinding:
    metric: str
    qualifiers: Mapping[str, str] = field(default_factory=dict)
    inputs: tuple[tuple[str, str], ...] = ()
    method: str = ""


@dataclass(frozen=True)
class PlaceResult(PublicResult):
    bindings: Mapping[str, ReadBinding] = field(default_factory=dict)


def runtime_ref(binding: ReadBinding) -> str:
    return (
        "lin_pub_place_read_"
        + hashlib.sha256(
            canonical_json(
                {
                    "metric": binding.metric,
                    "inputs": binding.inputs,
                    "method": binding.method,
                }
            )
        ).hexdigest()
    )


def _require(ctx: LayerRead, table: str) -> None:
    checked = ctx.checked(table, None)
    if isinstance(checked, str):
        raise ValueError(checked)


def _inputs(ctx: LayerRead, *tables: str) -> tuple[tuple[str, str], ...]:
    result: list[tuple[str, str]] = []
    for table in tables:
        held = ctx.table_chain(table)
        if isinstance(held, ValueError):
            raise held
        result.extend((table, row["source_id"]) for row in held[1])
        ctx.credit(held[2])
    return tuple(dict.fromkeys(result))


def _directory(ctx: LayerRead) -> tuple[str | None, bool]:
    """The one edition of the whole directory, and whether a row of it, of any
    kind and in any place, is still unreviewed: then it gives no count at all.
    Where it holds no row it cannot say 0 either, because what it lacks was
    not looked at."""
    from eii_product.api.public_layers import count_unknown
    from eii_product.tools.public_context_tools import read

    rows = read(ctx.store, "place_reads_editions")
    editions = {row["source_release"] for row in rows}
    if len(editions) > 1:
        raise ValueError("period_ambiguous")
    return next(iter(editions), None), count_unknown("pub_place", rows)


def _asked(ctx: LayerRead, kind: Kind) -> list[dict[str, Any]]:
    """Every row of the asked kind, shown or not: a count is asked of these."""
    return ctx.rows("pub_place", "place_reads_places", category=list(KINDS[kind]))


def _shown(
    ctx: LayerRead, rows: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], tuple[tuple[str, str], ...]]:
    from eii_product.api.public_layers import _showcase_checks, ordinary_fact

    checks = _showcase_checks(ctx, [("pub_place", row) for row in rows])
    shown = []
    for row in rows:
        fact = ordinary_fact(
            ctx, "pub_place", row, row["place_id"], checks.get(row["place_id"])
        )
        if fact is not None:
            shown.append({**row, "_listing_fact": fact})
    tables = (
        ("pub_place", "pub_place_verification")
        if any(checks.values())
        else ("pub_place",)
    )
    return shown, _inputs(ctx, *tables)


def _missing() -> dict[str, Any]:
    return {"status": "NO_DATA", "reason_key": "missing_input"}


def _no_count(
    ctx: LayerRead, payload: dict[str, Any], bindings: dict[str, ReadBinding]
) -> PlaceResult:
    """The list of a directory that gives no count: its table is not released,
    or a row of it is unreviewed. It has no member, no edition, no source and
    no fact."""
    payload["entries"] = [{"entry": "count", **_missing()}]
    return _finish(ctx, "listed_near", payload, bindings)


def _calculated(
    ctx: LayerRead,
    bindings: dict[str, ReadBinding],
    tool: str,
    metric: str,
    amount: int,
    unit: str,
    period: str,
    code: str,
    qualifiers: Mapping[str, str],
    inputs: tuple[tuple[str, str], ...],
) -> Fact:
    from eii_product.tools.fact_builder import LABELS

    binding = ReadBinding(
        metric,
        dict(qualifiers),
        inputs,
        f"eii_product.tools.place_reads.{tool}@{METHOD_VERSION}",
    )
    base = ctx.fact(
        "pub_place",
        metric,
        amount,
        unit,
        period,
        code,
        qualifiers,
        CAVEATS,
        labels=LABELS[metric],
    )
    if base is None:
        raise ValueError("chain_refused")
    result = Fact.model_validate(
        {
            **base.model_dump(),
            "lineage_ref": runtime_ref(binding),
            "evidence_status": "inferred"
            if metric == "place_distance_metres"
            else "observed",
        }
    )
    ctx.facts[result.fact_id] = result
    bindings[result.fact_id] = binding
    return result


def _members(
    ctx: LayerRead,
    rows: list[dict[str, Any]],
    centre: tuple[float, float] | None,
    bindings: dict[str, ReadBinding],
    period: str,
    inputs: tuple[tuple[str, str], ...],
    kind: Kind,
    code: str,
) -> list[dict[str, Any]]:
    from eii_product.api.public_layers import _arabic_name, segments

    result = []
    for row, metres in order_members(rows, centre):
        identifier = row["place_id"]
        name_fact = row["_listing_fact"]
        ctx.facts[name_fact.fact_id] = name_fact
        entry = dict(
            entry="place",
            id=identifier,
            name_segments=segments(row["name"], identifier),
            name_ar=_arabic_name(row, identifier),
            category=row["category"],
            position=[float(row["lon"]), float(row["lat"])],
            status="OK",
        )
        if metres is not None:
            fact = _calculated(
                ctx,
                bindings,
                "listed_near",
                "place_distance_metres",
                metres,
                "metres",
                period,
                "place:" + identifier,
                {"category": kind, "origin": code.removeprefix("feature:listed-")},
                inputs,
            )
            entry["fact_id"] = fact.fact_id
        result.append(entry)
    return result


def _finish(
    ctx: LayerRead,
    tool: str,
    payload: dict[str, Any],
    bindings: dict[str, ReadBinding],
) -> PlaceResult:
    for fact in ctx.facts.values():
        bindings.setdefault(
            fact.fact_id,
            ReadBinding(
                "place_listing"
                if fact.unit in {"published_text", "calendar_date"}
                else "district_residents"
            ),
        )
    return PlaceResult(
        tool,
        "OK" if ctx.facts else "NO_DATA",
        ctx.store.release_id,
        {**payload, "sources": list(ctx.sources.values())},
        tuple(ctx.facts.values()),
        caveat_keys=CAVEATS,
        reason=None if ctx.facts else "missing_input",
        bindings=bindings,
    )


def listed_near(
    store: ReleaseStore,
    args: Mapping[str, Any],
    outline: CircleOutline | PolygonOutline,
    centre: tuple[float, float] | None,
) -> PlaceResult:
    from eii_product.api.public_layers import LayerRead

    ctx = LayerRead(store, "public_places")
    kind = args["kind"]
    payload: dict[str, Any] = {
        "kind": kind,
        "categories": list(KINDS[kind]),
        "edition": None,
    }
    bindings: dict[str, ReadBinding] = {}
    if "pub_place" not in ctx.declared:
        return _no_count(ctx, payload, bindings)
    _require(ctx, "pub_place")
    edition, unreviewed = _directory(ctx)
    if unreviewed:
        return _no_count(ctx, payload, bindings)
    inside = [
        row for row in _asked(ctx, kind) if covers(outline, row["lat"], row["lon"])
    ]
    payload["edition"] = edition
    rows, inputs = _shown(ctx, inside)
    # Facts of source rows outside the accepted outline never travel in the card.
    ctx.facts.clear()
    code = "feature:listed-" + hashlib.sha256(args["area_id"].encode()).hexdigest()
    count = _calculated(
        ctx,
        bindings,
        "listed_near",
        "listed_place_count",
        len(rows),
        "count",
        edition or "published",
        code,
        {"category": kind},
        inputs,
    )
    payload["entries"] = [
        {"entry": "count", "status": "OK", "fact_id": count.fact_id},
        *_members(
            ctx, rows, centre, bindings, edition or "published", inputs, kind, code
        ),
    ]
    return _finish(ctx, "listed_near", payload, bindings)


def _residents(ctx: LayerRead, key: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    from eii_product.tools.fact_builder import LABELS

    found = [
        row
        for row in rows
        if row["district_key"] == key and row["indicator"] == "residents"
    ]
    if not found:
        return _missing()
    row = max(found, key=lambda row: row["period"])
    if sum(other["period"] == row["period"] for other in found) != 1:
        raise ValueError("period_ambiguous")
    if row["unit"] != "persons":
        raise ValueError("number_invalid")
    amount = number(row["value"])
    fact = ctx.fact(
        "pub_census_district",
        "district_residents",
        amount,
        "count",
        row["period"],
        "district:" + key,
        source_id=row["source_id"],
        caveats=(),
        labels=LABELS["district_residents"],
    )
    if fact is None:
        raise ValueError("chain_refused")
    return {"status": "OK", "period": row["period"], "fact_id": fact.fact_id}


def _selected_districts(
    rows: list[dict[str, Any]],
    districts: list[dict[str, Any]],
    asked: list[str],
) -> list[dict[str, Any]]:
    groups = district_members(rows, districts)
    return [{**row, "_district_key": key} for key in asked for row in groups[key]]


def _bars(ctx: LayerRead, entries: list[dict[str, Any]]) -> None:
    for measure in ("residents", "listed"):
        values = [
            cast(Decimal | int, ctx.facts[e[measure]["fact_id"]].value)
            if measure in e and "fact_id" in e[measure]
            else None
            for e in entries
        ]
        for entry, length in zip(entries, bar_lengths(values), strict=True):
            if length is not None:
                entry[measure]["bar"] = length


def district_compare(store: ReleaseStore, args: Mapping[str, Any]) -> PlaceResult:
    from eii_product.api.public_layers import LayerRead
    from eii_product.tools.public_context_tools import read

    ctx = LayerRead(store, "public_places")
    bindings: dict[str, ReadBinding] = {}
    payload: dict[str, Any] = {"entries": []}
    if "district" not in ctx.declared:
        return _finish(ctx, "district_compare", payload, bindings)
    districts = ctx.rows("district", "layer_district_geometry")
    by_key = {row["district_key"]: row for row in districts}
    if any(key not in by_key for key in args["districts"]):
        raise ArgumentError("INVALID_ARGUMENT")
    _require(ctx, "district")
    for key in by_key:
        checked = ctx.checked("district", by_key[key]["source_id"])
        if isinstance(checked, str):
            raise ValueError(checked)
        ctx.credit(checked[1])
    census = []
    if "pub_census_district" in ctx.declared:
        _require(ctx, "pub_census_district")
        census = read(store, "place_reads_census", district_key=args["districts"])
    kind = args.get("kind")
    groups = None
    edition = None
    inputs: tuple[tuple[str, str], ...] = ()
    if kind is not None and "pub_place" in ctx.declared:
        _require(ctx, "pub_place")
        edition, unreviewed = _directory(ctx)
        if not unreviewed:
            asked = _selected_districts(_asked(ctx, kind), districts, args["districts"])
            shown, source_inputs = _shown(ctx, asked)
            groups = {
                key: [row for row in shown if row["_district_key"] == key]
                for key in args["districts"]
            }
            ctx.facts.clear()
            inputs = (*source_inputs, *_inputs(ctx, "district"))
    entries = []
    for key in args["districts"]:
        row = by_key[key]
        entry = dict(
            entry="district",
            district_key=key,
            name_en=row["name_en"],
            name_ar=row["name_ar"],
            residents=_residents(ctx, key, census),
        )
        if kind is not None:
            entry["listed"] = _missing()
            entry["members"] = []
            if groups is not None:
                count = _calculated(
                    ctx,
                    bindings,
                    "district_compare",
                    "listed_place_count",
                    len(groups[key]),
                    "count",
                    edition or "published",
                    "district:" + key,
                    {"category": kind},
                    inputs,
                )
                entry["listed"] = {"status": "OK", "fact_id": count.fact_id}
                entry["members"] = _members(
                    ctx,
                    groups[key],
                    None,
                    bindings,
                    edition or "published",
                    inputs,
                    kind,
                    "district:" + key,
                )
        entries.append(entry)
    _bars(ctx, entries)
    payload["entries"] = entries
    return _finish(ctx, "district_compare", payload, bindings)
