"""Closed cards for imports, licences, licence changes and hotel months."""

from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any, Literal

from pydantic import Field

from eii_core.calc.facts import SourceChain
from eii_core.calc.market_reads import (
    OCCUPANCY_SCALE,
    WINDOW_MONTHS,
    add_exact,
    bar_length,
    complete_years,
    dated_period,
    in_headings,
    million_half_up,
    month_of,
    months_between,
    months_ending,
    newest_shared_period,
    origin_split,
    year_of,
)
from eii_core.facts import Fact
from eii_product.api.results import PublicResult
from eii_product.store.protocol import ReleaseStore
from eii_product.tools.fact_builder import build_published
from eii_product.tools.make_area import ArgumentError
from eii_product.tools.public_context_tools import ClosedInput

GOODS: dict[str, tuple[str, ...]] = {
    "medical_equipment": ("9018", "9019", "9020", "9021", "9022"),
}
TRADES: dict[str, tuple[str, ...]] = {
    "medical_equipment": ("4649501", "4773032"),
    "food_shops": ("745870",),
    "cafes": ("5630111", "1000145"),
    "restaurants": ("5610101",),
}
MARKET_TABLES = {
    "imports_sheet": ("pub_customs_import",),
    "licence_table": ("pub_licence_active",),
    "hotel_sheet": ("pub_hotel_monthly", "pub_hotels_municipality"),
    "licence_changes": ("pub_licence_issued", "pub_licence_cancelled"),
}


class ImportsInput(ClosedInput):
    goods: Literal["medical_equipment"]


class LicenceInput(ClosedInput):
    trade: Literal["medical_equipment", "food_shops", "cafes", "restaurants"]
    municipality_code: str | None = Field(default=None, min_length=1)


class HotelInput(ClosedInput):
    indicator: Literal["occupancy", "adr", "revpar"]


def _read(store: ReleaseStore, name: str, **params: object) -> list[dict[str, Any]]:
    from eii_product.tools.public_context_tools import read

    return read(store, name, **params)  # type: ignore[arg-type]


def _chain(
    store: ReleaseStore, table: str
) -> tuple[SourceChain, list[dict[str, Any]], list[dict[str, Any]]]:
    from eii_product.tools.public_context_tools import chain

    return chain(store, table)


def _held(store: ReleaseStore) -> set[str]:
    return {row["table_name"] for row in _read(store, "public_release_manifest")}


def _missing(tool: str, store: ReleaseStore) -> PublicResult:
    return PublicResult(
        tool,
        "NO_DATA",
        store.release_id,
        payload={"entries": [{"status": "NO_DATA", "reason_key": "missing_input"}]},
        reason="missing_input",
    )


def _decimal(value: object) -> Decimal:
    if type(value) is Decimal:
        return value
    if type(value) is int:
        return Decimal(value)
    raise ValueError("number_required")


def _fact(
    *,
    value: object,
    unit: str,
    metric_key: str,
    period: str,
    geography: Mapping[str, str],
    qualifiers: Mapping[str, str],
    store: ReleaseStore,
    lineage_ref: str,
    lines: Sequence[Mapping[str, object]],
    sources: Sequence[Mapping[str, object]],
    calculated: bool,
    caveats: tuple[str, ...] = (),
) -> Fact | None:
    keys = (("calculated",) if calculated else ()) + caveats
    return build_published(
        value=value,
        unit=unit,
        metric_key=metric_key,
        period=period,
        geography=geography,
        release_id=store.release_id,
        lineage_ref=lineage_ref,
        lineage_rows=lines,
        source_rows=sources,
        qualifiers=qualifiers,
        caveat_keys=keys,
    )


def _chain_or_withhold(
    store: ReleaseStore, table: str
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]] | None:
    lines = _read(store, "public_lineage_for_table", table_name=table)
    if not lines:
        raise ValueError("missing_input")
    try:
        source, checked, sources = _chain(store, table)
    except ValueError:
        return None
    return source.lineage_ref, checked, sources


def run_market(store: ReleaseStore, tool: str, args: Mapping[str, Any]) -> PublicResult:
    held = _held(store)
    needed = MARKET_TABLES[tool]
    if tool == "hotel_sheet":
        if "pub_hotel_monthly" not in held:
            return _missing(tool, store)
    elif tool == "licence_changes":
        if needed[0] not in held or needed[1] not in held:
            return _missing(tool, store)
    elif needed[0] not in held:
        return _missing(tool, store)
    if tool == "imports_sheet":
        return _imports(store, args)
    if tool == "licence_table":
        return _licences(store, args)
    if tool == "licence_changes":
        return _licence_changes(store, args, names_held="pub_licence_active" in held)
    return _hotels(store, args, facilities_held="pub_hotels_municipality" in held)


def _imports(store: ReleaseStore, args: Mapping[str, Any]) -> PublicResult:
    headings = GOODS[str(args["goods"])]
    chained = _chain_or_withhold(store, "pub_customs_import")
    # The store hands over the run of codes from the first heading to the last;
    # the core picks the headings themselves.
    rows = [
        row
        for row in _read(
            store,
            "market_reads_customs",
            first=min(headings),
            beyond=str(int(max(headings)) + 1),
        )
        if in_headings(str(row["tariff_code"]), headings)
    ]
    months: dict[str, set[str]] = {}
    for row in rows:
        months.setdefault(year_of(str(row["period"])), set()).add(
            month_of(str(row["period"]))
        )
    years = complete_years(months)
    last = years[-1] if years else ""
    entries: list[dict[str, object]] = []
    facts: list[Fact] = []
    year_exact: dict[str, Decimal] = {}
    origin_exact: dict[str, Decimal] = {}
    for year in years:
        total = Decimal("0.00")
        by_origin: dict[str, Decimal] = {}
        for row in rows:
            if year_of(str(row["period"])) != year:
                continue
            value = _decimal(row["value_qar"])
            total = add_exact(total, value)
            origin = str(row["origin_iso3"])
            by_origin[origin] = add_exact(by_origin.get(origin, Decimal("0.00")), value)
        year_exact[year] = total
        if year == last:
            origin_exact = by_origin
    scale = max([*year_exact.values(), *origin_exact.values()], default=Decimal("0"))
    if origin_exact:
        top, others = origin_split(origin_exact)
        scale = max(scale, others, *(value for _, value in top))
    geography = {"kind": "national"}
    goods = str(args["goods"])

    def emit_amount(
        kind: str,
        period: str,
        exact: Decimal,
        extra: dict[str, object],
        qualifiers: dict[str, str],
    ) -> None:
        if chained is None:
            entries.append(
                {
                    **extra,
                    "kind": kind,
                    "period": period,
                    "status": "NO_DATA",
                    "reason_key": "chain_refused",
                }
            )
            return
        lineage_ref, lines, sources = chained
        exact_fact = _fact(
            value=exact,
            unit="qar",
            metric_key="customs_import_qar",
            period=period,
            geography=geography,
            qualifiers=qualifiers,
            store=store,
            lineage_ref=lineage_ref,
            lines=lines,
            sources=sources,
            calculated=True,
        )
        million_fact = _fact(
            value=million_half_up(exact),
            unit="qar_million",
            metric_key="customs_import_million",
            period=period,
            geography=geography,
            qualifiers={**qualifiers, "measure": "million"},
            store=store,
            lineage_ref=lineage_ref,
            lines=lines,
            sources=sources,
            calculated=True,
        )
        if exact_fact is None or million_fact is None:
            entries.append(
                {
                    **extra,
                    "kind": kind,
                    "period": period,
                    "status": "NO_DATA",
                    "reason_key": "chain_refused",
                }
            )
            return
        facts.extend((exact_fact, million_fact))
        entries.append(
            {
                **extra,
                "kind": kind,
                "period": period,
                "status": "OK",
                "fact_id": million_fact.fact_id,
                "exact_fact_id": exact_fact.fact_id,
                "bar": bar_length(exact, scale),
            }
        )

    for year in sorted(months):
        if year in years:
            emit_amount("year", year, year_exact[year], {}, {"goods": goods})
        else:
            held_months = sorted(months[year])
            entries.append(
                {
                    "kind": "partial",
                    "period": year,
                    "first": held_months[0],
                    "last": held_months[-1],
                    "status": "NO_DATA",
                    "reason_key": "period_incomplete",
                }
            )
    if last and origin_exact:
        top, others = origin_split(origin_exact)
        for origin, exact in top:
            emit_amount(
                "origin",
                last,
                exact,
                {"origin": origin},
                {"goods": goods, "origin": origin},
            )
        emit_amount("others", last, others, {}, {"goods": goods, "origin": "others"})
    status = "OK" if facts else "NO_DATA"
    return PublicResult(
        "imports_sheet",
        status,
        store.release_id,
        payload={
            "goods": goods,
            "headings": list(headings),
            "period": last,
            "entries": entries,
        },
        facts=tuple(facts),
        reason=None if facts else "missing_input",
    )


def _licences(store: ReleaseStore, args: Mapping[str, Any]) -> PublicResult:
    trade = str(args["trade"])
    activities = TRADES[trade]
    municipalities = [
        row["municipality_code"] for row in _read(store, "market_reads_municipalities")
    ]
    chosen = args.get("municipality_code")
    if chosen is not None:
        if chosen not in municipalities:
            raise ArgumentError("INVALID_ARGUMENT")
        municipalities = [str(chosen)]
    chained = _chain_or_withhold(store, "pub_licence_active")
    rows = _read(store, "market_reads_licences", activity_codes=list(activities))
    periods_by_activity = []
    for activity in activities:
        periods_by_activity.append(
            {str(row["period"]) for row in rows if row["activity_code"] == activity}
        )
    period = newest_shared_period(periods_by_activity) or (
        max((str(row["period"]) for row in rows), default="")
    )
    names = {
        str(row["activity_code"]): str(row["activity_name_ar"])
        for row in rows
        if period == "" or str(row["period"]) == period
    }
    entries: list[dict[str, object]] = []
    facts: list[Fact] = []
    for activity in activities:
        name = names.get(activity, "")
        for municipality in municipalities:
            match = next(
                (
                    row
                    for row in rows
                    if row["activity_code"] == activity
                    and row["municipality_code"] == municipality
                    and str(row["period"]) == period
                ),
                None,
            )
            base = {
                "kind": "licences",
                "activity_code": activity,
                "name_ar": name if match is None else str(match["activity_name_ar"]),
                "municipality_code": municipality,
            }
            if match is None:
                entries.append(
                    {**base, "status": "NO_DATA", "reason_key": "not_published"}
                )
                continue
            if chained is None:
                entries.append(
                    {**base, "status": "NO_DATA", "reason_key": "chain_refused"}
                )
                continue
            lineage_ref, lines, sources = chained
            fact = _fact(
                value=int(match["active_count"]),
                unit="count",
                metric_key="active_count",
                period=period,
                geography={
                    "kind": "public",
                    "public_code": "municipality:" + municipality,
                },
                qualifiers={"activity": activity},
                store=store,
                lineage_ref=lineage_ref,
                lines=lines,
                sources=sources,
                calculated=False,
            )
            if fact is None:
                entries.append(
                    {**base, "status": "NO_DATA", "reason_key": "chain_refused"}
                )
                continue
            facts.append(fact)
            entries.append({**base, "status": "OK", "fact_id": fact.fact_id})
    return PublicResult(
        "licence_table",
        "OK" if facts else "NO_DATA",
        store.release_id,
        payload={"trade": trade, "period": period, "entries": entries},
        facts=tuple(facts),
    )


def _count(value: object) -> int:
    if type(value) is int:
        return value
    raise ValueError("number_required")


def _sum_counts(values: Sequence[int]) -> int:
    total = Decimal(0)
    for value in values:
        total = add_exact(total, Decimal(value))
    return int(total)


def _bulk(value: object) -> bool:
    return value is True or value == "true"


def _names(
    store: ReleaseStore, activities: Sequence[str], held: bool
) -> dict[str, str]:
    if not held:
        return {}
    names: dict[str, str] = {}
    for row in _read(store, "market_reads_licences", activity_codes=list(activities)):
        names.setdefault(str(row["activity_code"]), str(row["activity_name_ar"]))
    return names


def _window_from(
    issued_span: Sequence[Mapping[str, Any]],
    cancelled_span: Sequence[Mapping[str, Any]],
) -> tuple[str, str, tuple[str, ...]] | None:
    issued = {
        str(row["period"]) for row in issued_span if dated_period(str(row["period"]))
    }
    cancelled = {
        str(row["period"]) for row in cancelled_span if dated_period(str(row["period"]))
    }
    if not issued or not cancelled:
        return None
    last = min(max(issued), max(cancelled))
    months = months_ending(last, WINDOW_MONTHS)
    return months[0], last, months


def _index(
    rows: Sequence[Mapping[str, Any]], count_key: str
) -> dict[tuple[str, str, str], dict[str, Any]]:
    out: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in rows:
        period = str(row["period"])
        if not dated_period(period):
            continue
        out[(str(row["activity_code"]), str(row["municipality_code"]), period)] = {
            "count": _count(row[count_key]),
            "bulk": _bulk(row.get("bulk_month")),
        }
    return out


def _emit_count(
    *,
    store: ReleaseStore,
    facts: list[Fact],
    chained: tuple[str, list[dict[str, Any]], list[dict[str, Any]]] | None,
    value: int,
    metric_key: str,
    period: str,
    municipality: str,
    activity: str,
    series: str,
    calculated: bool,
    incomplete: bool,
) -> str | None:
    if chained is None:
        return None
    lineage_ref, lines, sources = chained
    caveats = ("licence_activity_not_firm",) + (
        ("openings_incomplete",) if incomplete else ()
    )
    fact = _fact(
        value=value,
        unit="count",
        metric_key=metric_key,
        period=period,
        geography={"kind": "public", "public_code": "municipality:" + municipality},
        qualifiers={"activity": activity, "series": series},
        store=store,
        lineage_ref=lineage_ref,
        lines=lines,
        sources=sources,
        calculated=calculated,
        caveats=caveats,
    )
    if fact is None:
        return None
    facts.append(fact)
    return fact.fact_id


def _licence_changes(
    store: ReleaseStore, args: Mapping[str, Any], *, names_held: bool
) -> PublicResult:
    trade = str(args["trade"])
    activities = TRADES[trade]
    municipalities = [
        row["municipality_code"] for row in _read(store, "market_reads_municipalities")
    ]
    chosen = args.get("municipality_code")
    if chosen is not None:
        if chosen not in municipalities:
            raise ArgumentError("INVALID_ARGUMENT")
        municipalities = [str(chosen)]
    issued_span = _read(store, "market_reads_licence_issued_span")
    cancelled_span = _read(store, "market_reads_licence_cancelled_span")
    issued_rows = _read(
        store, "market_reads_licence_issued", activity_codes=list(activities)
    )
    cancelled_rows = _read(
        store, "market_reads_licence_cancelled", activity_codes=list(activities)
    )
    names = _names(store, activities, names_held)
    issued_chain = _chain_or_withhold(store, "pub_licence_issued")
    cancelled_chain = _chain_or_withhold(store, "pub_licence_cancelled")
    window = _window_from(issued_span, cancelled_span)
    if window is None:
        return _missing("licence_changes", store)
    first, last, months = window
    covered = {str(row["activity_code"]) for row in issued_span}
    issued = _index(issued_rows, "issued_count")
    cancelled = _index(cancelled_rows, "cancelled_count")
    entries: list[dict[str, object]] = []
    facts: list[Fact] = []
    month_jobs: list[tuple[str, str]] = []
    for activity in activities:
        published = activity in covered
        name = names.get(activity, "")
        for municipality in municipalities:
            month_jobs.append((activity, municipality))
            shared = [
                month
                for month in months
                if (activity, municipality, month) in issued
                and (activity, municipality, month) in cancelled
            ]
            cancelled_months = [
                month
                for month in months
                if (activity, municipality, month) in cancelled
            ]
            missing = [month for month in months if month not in shared]
            base = {
                "activity_code": activity,
                "name_ar": name,
                "municipality_code": municipality,
                "first": first,
                "last": last,
            }
            if not published:
                entries.append(
                    {
                        **base,
                        "kind": "issued_total",
                        "months": [],
                        "missing": list(months),
                        "basis": "cancelled_only",
                        "status": "NO_DATA",
                        "reason_key": "openings_not_published_for_activity",
                    }
                )
                _emit_total(
                    store,
                    entries,
                    facts,
                    cancelled_chain,
                    base,
                    "cancelled_total",
                    cancelled,
                    cancelled_months,
                    [month for month in months if month not in cancelled_months],
                    "cancelled_only",
                    "cancelled_total",
                    "cancelled",
                    False,
                )
                _emit_without_bulk(
                    store,
                    entries,
                    facts,
                    cancelled_chain,
                    base,
                    cancelled,
                    cancelled_months,
                    months,
                    "cancelled_only",
                )
                continue
            if not shared:
                for kind, basis in (
                    ("issued_total", "shared"),
                    ("cancelled_total", "shared"),
                ):
                    entries.append(
                        {
                            **base,
                            "kind": kind,
                            "months": [],
                            "missing": list(months),
                            "basis": basis,
                            "status": "NO_DATA",
                            "reason_key": "no_shared_month",
                        }
                    )
                continue
            _emit_total(
                store,
                entries,
                facts,
                issued_chain,
                base,
                "issued_total",
                issued,
                shared,
                missing,
                "shared",
                "issued_total",
                "issued",
                True,
            )
            _emit_total(
                store,
                entries,
                facts,
                cancelled_chain,
                base,
                "cancelled_total",
                cancelled,
                shared,
                missing,
                "shared",
                "cancelled_total",
                "cancelled",
                False,
            )
            _emit_without_bulk(
                store,
                entries,
                facts,
                cancelled_chain,
                base,
                cancelled,
                shared,
                months,
                "shared",
            )
    if chosen is not None:
        for series, kind, table, chain, incomplete in (
            ("issued", "issued_month", issued, issued_chain, True),
            ("cancelled", "cancelled_month", cancelled, cancelled_chain, False),
        ):
            for activity, municipality in month_jobs:
                published_vals = [
                    table[(activity, municipality, month)]["count"]
                    for month in months
                    if (activity, municipality, month) in table
                ]
                scale = Decimal(max(published_vals) if published_vals else 0)
                for month in months:
                    entry: dict[str, object] = {
                        "kind": kind,
                        "activity_code": activity,
                        "municipality_code": municipality,
                        "period": month,
                        "series": series,
                    }
                    row = table.get((activity, municipality, month))
                    if row is None:
                        entries.append(
                            {
                                **entry,
                                "status": "NO_DATA",
                                "reason_key": "not_published",
                            }
                        )
                        continue
                    if kind == "cancelled_month":
                        entry["bulk"] = bool(row["bulk"])
                    fact_id = _emit_count(
                        store=store,
                        facts=facts,
                        chained=chain,
                        value=row["count"],
                        metric_key=(
                            "issued_count" if series == "issued" else "cancelled_count"
                        ),
                        period=month,
                        municipality=municipality,
                        activity=activity,
                        series=series,
                        calculated=False,
                        incomplete=incomplete,
                    )
                    if fact_id is None:
                        entries.append(
                            {
                                **entry,
                                "status": "NO_DATA",
                                "reason_key": "chain_refused",
                            }
                        )
                    else:
                        entries.append(
                            {
                                **entry,
                                "status": "OK",
                                "fact_id": fact_id,
                                "bar": bar_length(Decimal(row["count"]), scale),
                            }
                        )
    return PublicResult(
        "licence_changes",
        "OK" if facts else "NO_DATA",
        store.release_id,
        payload={
            "trade": trade,
            "first": first,
            "last": last,
            "entries": entries,
        },
        facts=tuple(facts),
        reason=None if facts else "missing_input",
    )


def _emit_without_bulk(
    store: ReleaseStore,
    entries: list[dict[str, object]],
    facts: list[Fact],
    chained: tuple[str, list[dict[str, Any]], list[dict[str, Any]]] | None,
    base: Mapping[str, object],
    table: dict[tuple[str, str, str], dict[str, Any]],
    counted: Sequence[str],
    months: Sequence[str],
    basis: str,
) -> None:
    """Add the total without the flagged months, if any month is flagged."""
    activity = str(base["activity_code"])
    municipality = str(base["municipality_code"])
    bulk = [m for m in counted if table[(activity, municipality, m)]["bulk"]]
    if not bulk:
        return
    kept = [month for month in counted if month not in bulk]
    _emit_total(
        store,
        entries,
        facts,
        chained,
        {**base, "bulk_months": bulk},
        "cancelled_without_bulk",
        table,
        kept,
        [month for month in months if month not in kept],
        basis,
        "cancelled_without_bulk",
        "cancelled",
        False,
    )


def _emit_total(
    store: ReleaseStore,
    entries: list[dict[str, object]],
    facts: list[Fact],
    chained: tuple[str, list[dict[str, Any]], list[dict[str, Any]]] | None,
    base: Mapping[str, object],
    kind: str,
    table: dict[tuple[str, str, str], dict[str, Any]],
    added: Sequence[str],
    missing: Sequence[str],
    basis: str,
    metric_key: str,
    series: str,
    incomplete: bool,
) -> None:
    activity = str(base["activity_code"])
    municipality = str(base["municipality_code"])
    payload = {
        **dict(base),
        "kind": kind,
        "months": list(added),
        "missing": list(missing),
        "basis": basis,
        "series": series,
    }
    if not added:
        entries.append(
            {**payload, "status": "NO_DATA", "reason_key": "no_shared_month"}
        )
        return
    total = _sum_counts(
        [table[(activity, municipality, month)]["count"] for month in added]
    )
    fact_id = _emit_count(
        store=store,
        facts=facts,
        chained=chained,
        value=total,
        metric_key=metric_key,
        period=str(base["last"]),
        municipality=municipality,
        activity=activity,
        series=series,
        calculated=True,
        incomplete=incomplete,
    )
    if fact_id is None:
        entries.append({**payload, "status": "NO_DATA", "reason_key": "chain_refused"})
        return
    entries.append({**payload, "status": "OK", "fact_id": fact_id})


def _hotels(
    store: ReleaseStore, args: Mapping[str, Any], *, facilities_held: bool
) -> PublicResult:
    indicator = str(args["indicator"])
    chained = _chain_or_withhold(store, "pub_hotel_monthly")
    rows = _read(store, "market_reads_hotel_months", indicator=indicator)
    classes = sorted({str(row["star_class"]) for row in rows})
    entries: list[dict[str, object]] = []
    facts: list[Fact] = []
    values: list[Decimal] = []
    pending: list[tuple[dict[str, object], Decimal | None]] = []
    for star in classes:
        class_rows = [row for row in rows if str(row["star_class"]) == star]
        periods = sorted({str(row["period"]) for row in class_rows})
        if not periods:
            continue
        by_period = {str(row["period"]): row for row in class_rows}
        for period in months_between(periods[0], periods[-1]):
            row = by_period.get(period)
            entry: dict[str, object] = {
                "kind": "month",
                "period": period,
                "star_class": star,
            }
            if row is None:
                pending.append(
                    (
                        {**entry, "status": "NO_DATA", "reason_key": "missing_input"},
                        None,
                    )
                )
                continue
            value = _decimal(row["value"])
            values.append(value)
            pending.append((entry, value))
    # A published occupancy can pass 100 percent; the scale then ends at it.
    least = OCCUPANCY_SCALE if indicator == "occupancy" else Decimal("0")
    scale = max([least, *values])
    unit = "percent" if indicator == "occupancy" else "qar"
    metric = {
        "occupancy": "hotel_occupancy",
        "adr": "hotel_adr",
        "revpar": "hotel_revpar",
    }[indicator]
    for pending_entry, pending_value in pending:
        if pending_value is None:
            entries.append(pending_entry)
            continue
        entry = pending_entry
        value = pending_value
        if chained is None:
            entries.append(
                {**entry, "status": "NO_DATA", "reason_key": "chain_refused"}
            )
            continue
        lineage_ref, lines, sources = chained
        fact = _fact(
            value=value,
            unit=unit,
            metric_key=metric,
            period=str(entry["period"]),
            geography={"kind": "national"},
            qualifiers={"indicator": indicator, "star_class": str(entry["star_class"])},
            store=store,
            lineage_ref=lineage_ref,
            lines=lines,
            sources=sources,
            calculated=False,
        )
        if fact is None:
            entries.append(
                {**entry, "status": "NO_DATA", "reason_key": "chain_refused"}
            )
            continue
        facts.append(fact)
        entries.append(
            {
                **entry,
                "status": "OK",
                "fact_id": fact.fact_id,
                "bar": bar_length(value, scale),
            }
        )
    if facilities_held:
        fac_chain = _chain_or_withhold(store, "pub_hotels_municipality")
        fac_rows = _read(store, "market_reads_hotel_facilities")
        newest = max((str(row["period"]) for row in fac_rows), default="")
        for row in fac_rows:
            if str(row["period"]) != newest:
                continue
            base = {
                "kind": "facilities",
                "municipality_code": str(row["municipality_code"]),
                "facility_type": str(row["facility_type"]),
                "period": newest,
            }
            if fac_chain is None:
                entries.append(
                    {**base, "status": "NO_DATA", "reason_key": "chain_refused"}
                )
                continue
            lineage_ref, lines, sources = fac_chain
            fact = _fact(
                value=int(row["facility_count"]),
                unit="count",
                metric_key="facilities",
                period=newest,
                geography={
                    "kind": "public",
                    "public_code": "municipality:" + str(row["municipality_code"]),
                },
                qualifiers={"facility_type": str(row["facility_type"])},
                store=store,
                lineage_ref=lineage_ref,
                lines=lines,
                sources=sources,
                calculated=False,
            )
            if fact is None:
                entries.append(
                    {**base, "status": "NO_DATA", "reason_key": "chain_refused"}
                )
                continue
            facts.append(fact)
            entries.append({**base, "status": "OK", "fact_id": fact.fact_id})
    return PublicResult(
        "hotel_sheet",
        "OK" if facts else "NO_DATA",
        store.release_id,
        payload={"indicator": indicator, "entries": entries},
        facts=tuple(facts),
    )
