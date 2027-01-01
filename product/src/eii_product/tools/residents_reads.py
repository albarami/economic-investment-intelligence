"""One closed card of the three published municipality resident tables."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, cast

from pydantic import Field, ValidationError, field_validator

from eii_core.calc.residents_reads import (
    age_entries,
    no_data,
    repeated_since,
    shown_bars,
    survey_entries,
)
from eii_core.facts import Fact
from eii_product.api.results import PublicResult
from eii_product.store.parity import ParityCase
from eii_product.store.protocol import ReleaseStore
from eii_product.tools.fact_builder import build_published
from eii_product.tools.make_area import ArgumentError
from eii_product.tools.market_reads import _chain_or_withhold, _held, _missing, _read
from eii_product.tools.public_context_tools import ClosedInput

PUBLICATIONS = (
    ("pub_population_municipality", "sector_facts_residents_all", "country_year"),
    ("pub_population_age", "residents_reads_age", "age"),
    ("pub_population_age_sex", "residents_reads_age_sex", "age_sex"),
)
TABLE_OF_KIND = {
    "country_year": "pub_population_municipality",
    "municipality": "pub_population_municipality",
    "year": "pub_population_municipality",
    "age": "pub_population_age",
    "age_sex": "pub_population_age_sex",
}


@dataclass(frozen=True)
class ResidentsResult(PublicResult):
    """Private contribution sources, keyed by figure rather than lineage."""

    sources: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


class ResidentsInput(ClosedInput):
    municipality_code: str | None = Field(default=None, min_length=1)

    @field_validator("municipality_code", mode="before")
    @classmethod
    def supplied_code(cls, value: object) -> object:
        if type(value) is not str:
            raise ValueError("INVALID_ARGUMENT")
        return value


def residents_parity_cases(municipality_code: str) -> tuple[ParityCase, ...]:
    return (
        ParityCase("residents_sheet", ()),
        ParityCase("residents_sheet", (("municipality_code", municipality_code),)),
    )


def _qualifiers(entry: Mapping[str, Any]) -> dict[str, str]:
    return {
        "source_table": TABLE_OF_KIND[str(entry["kind"])],
        **{
            key: str(entry[key])
            for key in ("period", "age_group", "sex")
            if key in entry
        },
    }


def card_bindings(
    result: PublicResult,
) -> list[tuple[Fact, str, dict[str, str], tuple[str, ...]]]:
    """Bind the third reference, the share, as strictly as the count reference."""
    entries = cast(list[dict[str, Any]], (result.payload or {}).get("entries", []))
    bound = []
    for fact in result.facts:
        entry = next(
            (
                e
                for e in entries
                if fact.fact_id in (e.get("fact_id"), e.get("share_fact_id"))
            ),
            None,
        )
        sources = (
            result.sources.get(fact.fact_id, ())
            if isinstance(result, ResidentsResult)
            else ()
        )
        if entry is None or not sources:
            raise ValueError("chain_refused")
        metric = "residents_share" if fact.unit == "percent" else "residents_count"
        bound.append((fact, metric, _qualifiers(entry), sources))
    return bound


def _contributions(
    entry: Mapping[str, Any],
    rows: list[dict[str, Any]],
    chosen: str | None,
    municipalities: list[str],
    *,
    share: bool,
) -> tuple[str, ...]:
    """Only amounts in this sum, or the table-local total of its share.

    A zero is still an operand. Year selection, ranking and bar scale supply
    no amounts to this figure and therefore no sources here.
    """
    municipality = entry.get("municipality_code") or chosen
    places = [municipality] if municipality else municipalities
    return tuple(
        sorted(
            {
                row["source_id"]
                for row in rows
                if row["municipality_code"] in places
                and row["period"] == entry["period"]
                and (
                    share
                    or all(
                        row[key] == entry[key]
                        for key in ("age_group", "sex")
                        if key in entry
                    )
                )
            }
        )
    )


def figure_source_reason(own: tuple[str, ...], declared: list[str]) -> str | None:
    """A figure needs its own files, all declared for its table."""
    if not own or not set(own) <= set(declared):
        return "source_missing"
    return None


def _emit(
    store: ReleaseStore,
    table: str,
    raw: list[dict[str, Any]],
    chosen: str | None,
    rows: list[dict[str, Any]],
    municipalities: list[str],
    bindings: dict[str, tuple[str, ...]],
) -> tuple[list[dict[str, Any]], list[Fact]]:
    try:
        evidence = _chain_or_withhold(store, table)
    except ValueError:
        evidence = None
    entries: list[dict[str, Any]] = []
    facts: list[Fact] = []
    for row in raw:
        if "value" not in row:
            entries.append(row)
            continue
        base = {
            key: value for key, value in row.items() if key not in ("value", "share")
        }
        municipality = row.get("municipality_code") or chosen
        geography = (
            {"kind": "public", "public_code": "municipality:" + municipality}
            if municipality is not None
            else {"kind": "national"}
        )
        caveats = (
            ["calculated"]
            if row["kind"] != "municipality" and row["kind"] != "year"
            else []
        )
        if municipality is not None:
            caveats.append("whole_municipality")
        emitted: list[Fact] = []
        contributions: dict[str, tuple[str, ...]] = {
            slot: _contributions(
                row, rows, chosen, municipalities, share=slot == "share"
            )
            for slot in ("value", "share")
            if slot in row
        }
        source_reason = None
        if evidence is not None:
            ref, lines, sources = evidence
            declared = [
                line["source_id"] for line in lines if line["table_name"] == table
            ]
            for slot, metric, unit in (
                ("value", "residents_count", "count"),
                ("share", "residents_share", "percent"),
            ):
                if slot not in row:
                    continue
                source_reason = figure_source_reason(contributions[slot], declared)
                if source_reason is not None:
                    break
                fact = build_published(
                    value=row[slot],
                    unit=unit,
                    metric_key=metric,
                    period=row["period"],
                    geography=geography,
                    release_id=store.release_id,
                    lineage_ref=ref,
                    lineage_rows=lines,
                    source_rows=sources,
                    qualifiers=_qualifiers(row),
                    caveat_keys=tuple(
                        dict.fromkeys(
                            [*caveats, *(["calculated"] if slot == "share" else [])]
                        )
                    ),
                )
                if fact is not None:
                    emitted.append(fact)
        if not emitted or ("share" in row and len(emitted) != 2):
            entries.append(
                {
                    **{
                        k: v
                        for k, v in base.items()
                        if k not in ("bar", "from_age", "to_age")
                    },
                    "status": "NO_DATA",
                    "reason_key": source_reason or "chain_refused",
                }
            )
            continue
        entries.append(
            {
                **base,
                "status": "OK",
                "fact_id": emitted[0].fact_id,
                **({"share_fact_id": emitted[1].fact_id} if "share" in row else {}),
            }
        )
        facts.extend(emitted)
        for fact, slot in zip(emitted, contributions, strict=True):
            bindings[fact.fact_id] = contributions[slot]
    return shown_bars(raw, entries), facts


def run_residents(store: ReleaseStore, args: Mapping[str, Any]) -> PublicResult:
    try:
        chosen = ResidentsInput.model_validate(args).municipality_code
    except ValidationError:
        raise ArgumentError("INVALID_ARGUMENT") from None
    municipalities = [
        r["municipality_code"] for r in _read(store, "market_reads_municipalities")
    ]
    if chosen is not None and chosen not in municipalities:
        raise ArgumentError("INVALID_ARGUMENT")
    held = _held(store)
    if not any(table in held for table, _, _ in PUBLICATIONS):
        return _missing("residents_sheet", store)
    periods = []
    since = []
    entries = []
    facts = []
    bindings: dict[str, tuple[str, ...]] = {}
    for table, query, kind in PUBLICATIONS:
        if table not in held:
            periods.append("")
            since.append("")
            entries.append(
                no_data(
                    "year" if chosen and kind == "country_year" else kind,
                    "missing_input",
                )
            )
            continue
        rows = _read(store, query)
        first = ""
        if kind == "country_year":
            try:
                period, raw = survey_entries(rows, municipalities, chosen)
            except ValueError:
                period, raw = (
                    "",
                    [no_data("year" if chosen else kind, "table_form_unknown")],
                )
        else:
            places, split = [chosen] if chosen else municipalities, kind == "age_sex"
            period, raw = age_entries(rows, places, sex=split)
            if period:
                first = repeated_since(rows, places, period, sex=split)
        part, emitted = _emit(store, table, raw, chosen, rows, municipalities, bindings)
        periods.append(period)
        since.append(first)
        entries.extend(part)
        facts.extend(emitted)
    return ResidentsResult(
        "residents_sheet",
        "OK" if facts else "NO_DATA",
        store.release_id,
        payload=dict(
            municipality_code=chosen,
            period=periods[0],
            age_period=periods[1],
            sex_period=periods[2],
            age_since=since[1],
            sex_since=since[2],
            entries=entries,
        ),
        facts=tuple(facts),
        reason=None if facts else "missing_input",
        sources=bindings,
    )
