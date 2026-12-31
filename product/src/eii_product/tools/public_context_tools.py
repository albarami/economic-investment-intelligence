"""Closed card runners: named release reads, exact outlines, existing calculators."""

import re
from collections.abc import Mapping
from typing import Any, Literal, cast

from pydantic import BaseModel, ConfigDict, Field

from eii_core.calc.facts import NoData, SourceChain
from eii_core.facts import Fact, validate_chain
from eii_core.grid import cell_centre
from eii_core.reasons import closed_code
from eii_product.api.results import PublicResult
from eii_product.store.protocol import Param, ReleaseStore
from eii_product.store.registry import PACKAGED
from eii_product.tools.area_outline import read_outline
from eii_product.tools.areas import parse_area_id
from eii_product.tools.make_area import MakeAreaContext, MakeAreaResult, decode_area
from eii_product.tools.place_reads import (
    DistrictCompareInput,
    ListedNearInput,
    district_compare,
    listed_near,
)
from eii_product.tools.public_context import (
    DAYS,
    read_night_lights,
    read_population_age_sex,
    read_venue_busyness,
)


class ClosedInput(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class NightInput(ClosedInput):
    area_id: str
    month_key: str = Field(pattern=r"^[1-9][0-9]{3}-(0[1-9]|1[0-2])$")


class PopulationInput(ClosedInput):
    area_id: str
    split: Literal["none", "sex"]


class VenueInput(ClosedInput):
    place_keys: list[str] = Field(min_length=1, max_length=10)
    weekday: (
        Literal[
            "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"
        ]
        | None
    ) = None


# Public record keys may start with a digit; membership still comes from pub_place.
PLACE_KEY = re.compile(r"(?!(?:[0-9]{8}|[0-9]{11})\Z)[A-Za-z0-9][A-Za-z0-9-]*\Z")
CARD_MODELS: dict[str, type[BaseModel]] = {
    "listed_near": ListedNearInput,
    "district_compare": DistrictCompareInput,
    "night_lights": NightInput,
    "population_age_sex": PopulationInput,
    "venue_busyness": VenueInput,
}


def _bind_market_cards() -> None:
    from eii_product.tools.market_reads import HotelInput, ImportsInput, LicenceInput

    CARD_MODELS["imports_sheet"] = ImportsInput
    CARD_MODELS["licence_table"] = LicenceInput
    CARD_MODELS["hotel_sheet"] = HotelInput
    CARD_MODELS["licence_changes"] = LicenceInput


_bind_market_cards()


def _bind_residents_card() -> None:
    from eii_product.tools.residents_reads import ResidentsInput

    CARD_MODELS["residents_sheet"] = ResidentsInput


_bind_residents_card()


def _bind_pay_card() -> None:
    from eii_product.tools.pay_reads import PayInput

    CARD_MODELS["pay_sheet"] = PayInput


_bind_pay_card()


def _bind_size_card() -> None:
    from eii_product.tools.size_reads import SizeInput

    CARD_MODELS["business_size_sheet"] = SizeInput


_bind_size_card()


def _bind_transit_card() -> None:
    from eii_product.tools.transit_reads import TransitInput

    CARD_MODELS["transit_sheet"] = TransitInput


_bind_transit_card()


def _bind_visits_card() -> None:
    from eii_product.tools.visit_reads import VisitsInput

    CARD_MODELS["visits_sheet"] = VisitsInput


_bind_visits_card()


def read(store: ReleaseStore, name: str, **params: Param) -> list[dict[str, Any]]:
    result = store.fetch(PACKAGED.lookup(name), params)
    return [dict(zip(result.columns, row, strict=True)) for row in result.rows]


def chain(
    store: ReleaseStore, table: str
) -> tuple[SourceChain, list[dict[str, Any]], list[dict[str, Any]]]:
    lines = read(store, "public_lineage_for_table", table_name=table)
    refs = {r["lineage_id"] for r in lines}
    if len(refs) != 1:
        raise ValueError("lineage_ambiguous" if refs else "missing_input")
    ref = next(iter(refs))
    sources = read(
        store,
        "sector_facts_sources",
        sources=list(dict.fromkeys(r["source_id"] for r in lines)),
    )
    broken = validate_chain(ref, lines, sources)
    if broken is not None:
        raise ValueError(closed_code(broken, "chain_refused"))
    line = next(r for r in lines if r["table_name"] == table)
    return source_chain(lines, sources, line["source_id"]), lines, sources


def source_chain(
    lines: list[dict[str, Any]], sources: list[dict[str, Any]], source_id: str
) -> SourceChain:
    """The record of one source that the checked lines of a table name."""
    line = next((r for r in lines if r["source_id"] == source_id), None)
    if line is None:
        raise ValueError("source_missing")
    src = next(r for r in sources if r["source_id"] == source_id)
    method, version = line["transform"].rsplit("@", 1)
    return SourceChain(
        line["lineage_id"],
        line["table_name"],
        method,
        version,
        src["publisher"],
        src["title"],
        src["url"],
        src["licence"],
        str(src["retrieved_on"]),
        src["sha256"],
    )


def run_card(
    store: ReleaseStore, tool: str, args: Mapping[str, Any], context: MakeAreaContext
) -> PublicResult | MakeAreaResult:
    if tool == "residents_sheet":
        from eii_product.tools.residents_reads import run_residents

        return run_residents(store, args)
    if tool in {"imports_sheet", "licence_table", "hotel_sheet", "licence_changes"}:
        from eii_product.tools.market_reads import run_market

        return run_market(store, tool, args)
    if tool == "pay_sheet":
        from eii_product.tools.pay_reads import run_pay

        return run_pay(store, args)
    if tool == "business_size_sheet":
        from eii_product.tools.size_reads import run_size

        return run_size(store, args)
    if tool == "transit_sheet":
        from eii_product.tools.transit_reads import run_transit

        return run_transit(store, args)
    if tool == "visits_sheet":
        from eii_product.tools.visit_reads import run_visits

        return run_visits(store, args)
    if tool == "district_compare":
        return district_compare(store, args)
    if tool == "venue_busyness":
        if "busyness" in context.hosting_off:
            return PublicResult(
                tool, "OUT_OF_SCOPE", store.release_id, reason="hosting_off_source"
            )
        return venue(store, args)
    parse_area_id(args["area_id"], store.release_id)
    decoded = decode_area(store, args["area_id"], context)
    if decoded.status != "OK":
        return PublicResult(
            tool, decoded.status, store.release_id, reason=decoded.reason
        )
    if decoded.payload is None:
        raise ValueError("missing_input")
    outline = read_outline(decoded.payload["outline"])
    if tool == "listed_near":
        record = cast(dict[str, Any], decoded.payload["record"])
        point = record["request"].get("point")
        centre = (
            None
            if point is None
            else (float(point["latitude"]), float(point["longitude"]))
        )
        return listed_near(store, args, outline, centre)
    table = "pub_night_lights" if tool == "night_lights" else "pub_pop_agesex_grid"
    if tool == "population_age_sex" and table not in {
        row["table_name"] for row in read(store, "public_release_manifest")
    }:
        # A sealed omission has neither rows nor lineage. Present tables still
        # require their complete chain below; missing lineage is not NO_DATA.
        return PublicResult(
            tool,
            "NO_DATA",
            store.release_id,
            payload={"entries": [{"status": "NO_DATA", "reason_key": "missing_input"}]},
            reason="missing_input",
        )
    source, lines, sources = chain(store, table)
    common = dict(
        area=outline,
        area_id=args["area_id"],
        source=source,
        release_id=store.release_id,
        lineage_rows=lines,
        source_rows=sources,
    )
    facts: list[Fact] = []
    entries: list[dict[str, object]] = []
    if tool == "night_lights":
        rows = read(store, "night_lights_cells", month_key=args["month_key"])
        if rows:
            # One file a month: the value rests on the file of the month read.
            common["source"] = source_chain(lines, sources, rows[0]["source_id"])
        centres = {
            r["cell"]: cell_centre(r["cell"])
            for r in read(store, "make_area_grid_cells")
        }
        fact = read_night_lights(
            rows, centres=centres, period=args["month_key"], **common
        )
        if isinstance(fact, Fact):
            facts.append(fact)
        else:
            entries.append(
                {
                    "status": "NO_DATA",
                    "reason_key": closed_code(fact.reason, "missing_input"),
                }
            )
    else:
        rows = read(store, "population_age_sex_rows")
        bands = read(store, "population_age_sex_bands")
        for band in bands:
            sexes: tuple[Literal["female", "male"] | None, ...] = (
                ("female", "male") if args["split"] == "sex" else (None,)
            )
            for sex in sexes:
                bound = read_population_age_sex(
                    rows,
                    period=band["period"],
                    age_band=band["age_band"],
                    sex=sex,
                    **common,
                )
                if not isinstance(bound, NoData):
                    facts.append(bound.fact)
                    entries.append(
                        {
                            "fact_id": bound.fact.fact_id,
                            "age_band": band["age_band"],
                            "sex": sex or "none",
                        }
                    )
                else:
                    entries.append(
                        {
                            "status": "NO_DATA",
                            "reason_key": closed_code(bound.reason, "missing_input"),
                        }
                    )
    return PublicResult(
        tool,
        "OK" if facts else "NO_DATA",
        store.release_id,
        payload={"entries": entries},
        facts=tuple(facts),
        reason=next(
            (str(entry["reason_key"]) for entry in entries if "reason_key" in entry),
            None,
        ),
    )


def venue(store: ReleaseStore, args: Mapping[str, Any]) -> PublicResult:
    # The point and layer readers import this module, so share their reason lazily.
    from eii_product.tools.point_here import NOT_RELEASED

    places = {r["place_id"] for r in read(store, "venue_busyness_places")}
    if any(key not in places for key in args["place_keys"]):
        return PublicResult(
            "venue_busyness", "OUT_OF_SCOPE", store.release_id, reason="unlisted_place"
        )
    table = "pub_venue_busyness"
    if table not in {
        row["table_name"] for row in read(store, "public_release_manifest")
    }:
        return PublicResult(
            "venue_busyness", "NO_DATA", store.release_id, reason=NOT_RELEASED
        )
    rows = read(store, "venue_busyness_rows", place_keys=args["place_keys"])
    source, lines, sources = chain(store, table)
    facts = []
    entries = []
    for place in dict.fromkeys(args["place_keys"]):
        for day in DAYS if args.get("weekday") is None else (args["weekday"],):
            for hour in range(24):
                result = read_venue_busyness(
                    rows,
                    place_id=place,
                    day=day,
                    hour=hour,
                    source=source,
                    release_id=store.release_id,
                    lineage_rows=lines,
                    source_rows=sources,
                )
                fact = result.fact
                entry = {
                    "place_key": place,
                    "weekday": day,
                    "hour": str(hour),
                    "status": "NO_DATA",
                    "reason_key": result.reason,
                    "retrieved_on": result.retrieved_on,
                    "provider_updated_on": result.provider_updated_on,
                }
                if isinstance(fact, Fact):
                    facts.append(fact)
                    entry.update(status="OK", fact_id=fact.fact_id)
                entries.append(entry)
    return PublicResult(
        "venue_busyness",
        "OK" if facts else "NO_DATA",
        store.release_id,
        payload={"entries": entries},
        facts=tuple(facts),
        table=table,
    )
