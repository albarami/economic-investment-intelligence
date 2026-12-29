"""One closed card: establishments and employees by activity and size class.

`fact_id` of an entry counts establishments and `exact_fact_id` counts
employees. The second name does not mean a more exact figure here: it is kept
so that the page finds both counts of an entry under the names it knows. An
establishment is a site, not a firm, and every figure is a national survey
figure of one published table, one activity and one year (C24, MTH-87). No
band is split, joined or moved, and no sum, share or order uses the rows of
two table codes.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Self

from pydantic import Field, field_validator, model_validator

from eii_core.calc.size_reads import (
    bars,
    per_establishment,
    share_percent,
    total,
    unhoused,
    whole_count,
)
from eii_core.facts import Fact, fact_id
from eii_product.api.results import PublicResult
from eii_product.store.protocol import ReleaseStore
from eii_product.tools.make_area import ArgumentError
from eii_product.tools.market_reads import (
    _chain_or_withhold,
    _decimal,
    _fact,
    _held,
    _read,
)
from eii_product.tools.public_context_tools import ClosedInput

TOOL = "business_size_sheet"
TABLE = "pub_establishment_size"
QUERY = "size_reads_rows"
# The two counts of this card. Compensation is not read here.
INDICATORS = ("establishments", "employees")
# Only a row whose stored unit is this text gives a figure. The bulletins store
# a unit that nobody has confirmed yet: their counts are not shown.
UNIT = "count"
UNDER, OVER, ALL = "under_10", "10_or_more", "all"
# The two bands of an answer, in its order.
SIZED = (UNDER, OVER)
HOTELS = "sec_hr_size"
_BULLETIN = (
    "number-of-establishments-and-employees-by-size-of-establishment-"
    "and-main-economic-activity-"
)
_WITH = {
    "Establishments with Less than 10 Employees": UNDER,
    "Establishments with 10 Employees and More": OVER,
}
# The one closed table of the bands: for each table code of its own, the size
# texts that the table stores and the band of each. Ten employees belong to the
# upper band. A text that is not here is not read into any band.
BANDS: dict[str, dict[str, str]] = {
    HOTELS: {UNDER: UNDER, OVER: OVER},
    _BULLETIN + "two": _WITH,
    _BULLETIN + "wholesale-and-retail-trade-four-digits": _WITH,
    _BULLETIN + "social-and-personal-services-two-digits": _WITH,
    _BULLETIN + "one": _WITH,
    _BULLETIN + "transport": {
        "Establishments with <10 Employee": UNDER,
        "Establishments with 10+ Employee": OVER,
    },
    _BULLETIN + "energy": {
        "Less than 10 Employees": UNDER,
        "10 Employees and more": OVER,
    },
    # This bulletin publishes no size: it stores all sizes together.
    "establishments-employees-and-compensation-of-employees-"
    "by-economic-activity-business-services": {ALL: ALL},
}
# The registered source of each table code, by the name the release registers
# it under: the hotels table under its own name, each bulletin under the name
# of its survey family and its own. A row of a table code under any other
# source, also one registered under the same table, is not of this card.
ROW_SOURCES = {
    code: code if code == HOTELS else "est_size_act/" + code for code in BANDS
}
# `fact_id` of an entry: establishments, a whole count of sites.
ESTABLISHMENTS = "size_establishments"
# `exact_fact_id` of an entry: employees, a whole count.
EMPLOYEES = "size_employees"
# The part of a band in the pair's own total of the year, in percent.
ESTABLISHMENTS_SHARE = "size_establishments_share"
EMPLOYEES_SHARE = "size_employees_share"
# Employees for each establishment over all sizes, a ratio.
PER_ESTABLISHMENT = "size_employees_per_establishment"
# The unit of each metric of this card.
_UNITS = {
    ESTABLISHMENTS: "count",
    EMPLOYEES: "count",
    ESTABLISHMENTS_SHARE: "percent",
    EMPLOYEES_SHARE: "percent",
    PER_ESTABLISHMENT: "ratio",
}
# The qualifiers of a fact of this card: its table, activity, band and year.
_QUALIFIERS = frozenset({"table_code", "activity", "size_class", "period"})
NATIONAL = {"kind": "national"}
YEAR = re.compile(r"[1-9][0-9]{3}\Z")
# What names one stored cell: a second row for it is refused.
_CELL = ("table_code", "activity_key", "size_class", "period", "indicator")
_Row = dict[str, Any]
_Chain = tuple[str, list[dict[str, Any]], list[dict[str, Any]]]
# One figure of an entry: the name of its id, its metric, its band, its value
# and whether it is worked out.
_Figure = tuple[str, str, str, object, bool]


class SizeInput(ClosedInput):
    table_code: str | None = Field(default=None, min_length=1)
    activity: str | None = Field(default=None, min_length=1)

    @field_validator("table_code", "activity", mode="before")
    @classmethod
    def _supplied(cls, value: object) -> object:
        """A supplied null is not an absent field: only no field is every pair."""
        if value is None:
            raise ValueError("INVALID_ARGUMENT")
        return value

    @model_validator(mode="after")
    def _both_or_neither(self) -> Self:
        if (self.table_code is None) != (self.activity is None):
            raise ValueError("INVALID_ARGUMENT")
        return self


@dataclass(frozen=True)
class Bound:
    """What binds one fact to its own chain: its metric, its qualifiers and the
    one source of the rows that the card read for it."""

    metric: str
    qualifiers: Mapping[str, str]
    source: str


@dataclass(frozen=True)
class SizeResult(PublicResult):
    """The answer, with the binding of each fact by its id."""

    bindings: Mapping[str, Bound] = field(default_factory=dict)


class _FormUnknown(ValueError):
    """The stored table is not in the form this card knows."""


def _chosen(args: Mapping[str, Any]) -> tuple[str, str] | None:
    """The closed input once more, whoever calls; nothing sent is repeated.

    No field at all is every pair. A pair is both fields and no other, each a
    text that is not empty; a supplied null is not an absent field.
    """
    if not args:
        return None
    code, activity = args.get("table_code"), args.get("activity")
    if (
        set(args) != {"table_code", "activity"}
        or type(code) is not str
        or type(activity) is not str
        or not code
        or not activity
    ):
        raise ArgumentError("INVALID_ARGUMENT")
    return code, activity


def _closed(store: ReleaseStore, reason: str) -> SizeResult:
    """An answer without a pair to stand on; what was sent is not repeated."""
    return SizeResult(
        TOOL,
        "NO_DATA",
        store.release_id,
        payload={
            "table_code": None,
            "activity": None,
            "period": None,
            "entries": [{"status": "NO_DATA", "reason_key": reason}],
        },
        reason=reason,
    )


def _pairs(rows: Sequence[_Row]) -> dict[tuple[str, str], list[_Row]]:
    """The rows of each table code and activity, by table and then by activity.

    Rows are grouped by both and by nothing else. A second row for one cell, a
    period that is no year, a value that is no number and a count that is not
    whole are refused.
    """
    seen: set[tuple[str, ...]] = set()
    pairs: dict[tuple[str, str], list[_Row]] = {}
    for row in rows:
        key = tuple(str(row[name]) for name in _CELL)
        try:
            value = _decimal(row["value"])
            if row["unit"] == UNIT:
                whole_count(value)
        except ValueError:
            raise _FormUnknown from None
        if key in seen or YEAR.fullmatch(key[3]) is None:
            raise _FormUnknown
        seen.add(key)
        pairs.setdefault((key[0], key[1]), []).append({**row, "value": value})
    return dict(sorted(pairs.items()))


def _refused(code: str, rows: Sequence[_Row], chained: _Chain | None) -> str | None:
    """Why no figure of this pair may be shown, or None.

    The size texts are read by the closed table of this table code alone. The
    rows must carry the one registered source of the table code, and the whole
    checked chain of the table must name it. Only the stored unit gives a
    figure.
    """
    texts = BANDS.get(code)
    if texts is None or any(row["size_class"] not in texts for row in rows):
        return "size_class_unknown"
    own = ROW_SOURCES[code]
    if (
        chained is None
        or {str(row["source_id"]) for row in rows} != {own}
        or own not in {str(line["source_id"]) for line in chained[1]}
    ):
        return "chain_refused"
    if any(row["unit"] != UNIT for row in rows):
        return "unit_unconfirmed"
    return None


@dataclass(frozen=True)
class _Pair:
    """One table code and activity: what its rows hold, or why none is shown."""

    code: str
    activity: str
    reason: str | None
    # The bands of its size entries: the two bands, or all sizes alone.
    bands: tuple[str, ...]
    # Each year from the first to the last that the pair holds.
    years: tuple[str, ...]
    # The stored count of each indicator, by year and band.
    cells: Mapping[str, Mapping[str, Mapping[str, Decimal]]]

    def complete(self, year: str) -> bool:
        """Both indicators for both bands, or both for all sizes alone."""
        held = self.cells.get(year, {})
        return all(set(held.get(band, {})) == set(INDICATORS) for band in self.bands)

    @property
    def newest(self) -> str | None:
        """The newest complete year, or None."""
        return next((y for y in reversed(self.years) if self.complete(y)), None)

    def gap(self, year: str | None) -> str | None:
        """Why a year has no figure, or None when it is complete."""
        if year is None:
            return "period_incomplete"
        if year not in self.cells:
            return "not_published"
        return None if self.complete(year) else "period_incomplete"

    def count(self, year: str, indicator: str, band: str = ALL) -> Decimal:
        """The stored count of a band, or the exact sum of the pair's bands."""
        held = self.cells[year]
        if band in held:
            return held[band][indicator]
        return total([held[part][indicator] for part in self.bands])


def _pair(
    code: str, activity: str, rows: Sequence[_Row], chained: _Chain | None
) -> _Pair:
    reason = _refused(code, rows, chained)
    texts = BANDS.get(code, {})
    held = sorted({str(row["period"]) for row in rows})
    cells: dict[str, dict[str, dict[str, Decimal]]] = {}
    if reason != "size_class_unknown":
        for row in rows:
            band = cells.setdefault(str(row["period"]), {}).setdefault(
                texts[row["size_class"]], {}
            )
            band[str(row["indicator"])] = row["value"]
    return _Pair(
        code,
        activity,
        reason,
        (ALL,) if set(texts.values()) == {ALL} else SIZED,
        tuple(str(year) for year in range(int(held[0]), int(held[-1]) + 1)),
        cells,
    )


class _Sheet:
    """The facts, the bindings and the bars of one answer."""

    def __init__(self, store: ReleaseStore, chained: _Chain | None) -> None:
        self.store = store
        self.chained = chained
        self.facts: dict[str, Fact] = {}
        self.bindings: dict[str, Bound] = {}
        # The entries with a bar, each with its exact count of establishments.
        self.scaled: list[tuple[dict[str, object], Decimal]] = []

    def _made(self, pair: _Pair, year: str, figure: _Figure) -> Fact | None:
        """One fact with its whole chain, or None without one."""
        if self.chained is None:
            return None
        _, metric, band, value, worked = figure
        lineage_ref, lines, sources = self.chained
        return _fact(
            value=value,
            unit=_UNITS[metric],
            metric_key=metric,
            period=year,
            geography=NATIONAL,
            qualifiers={
                "table_code": pair.code,
                "activity": pair.activity,
                "size_class": band,
            },
            store=self.store,
            lineage_ref=lineage_ref,
            lines=lines,
            sources=sources,
            calculated=worked,
            caveats=("named_table",),
        )

    def entry(
        self,
        base: dict[str, object],
        pair: _Pair,
        reason: str | None,
        figures: Sequence[_Figure] = (),
        scale: Decimal | None = None,
    ) -> dict[str, object]:
        """One entry: withheld with its reason and no number, or every one of
        its figures as a fact. A figure without its chain withholds the entry."""
        made: list[tuple[_Figure, Fact]] = []
        for figure in () if reason is not None else figures:
            fact = self._made(pair, str(base["period"]), figure)
            if fact is None:
                reason = "chain_refused"
                break
            made.append((figure, fact))
        if reason is not None:
            return {**base, "status": "NO_DATA", "reason_key": reason}
        entry = {**base, "status": "OK"}
        for (name, metric, band, _, _), fact in made:
            entry[name] = fact.fact_id
            self.facts[fact.fact_id] = fact
            self.bindings[fact.fact_id] = Bound(
                metric,
                {
                    "table_code": pair.code,
                    "activity": pair.activity,
                    "size_class": band,
                    "period": fact.period,
                },
                ROW_SOURCES[pair.code],
            )
        if scale is not None:
            self.scaled.append((entry, scale))
        return entry

    def scale(self) -> None:
        """One scale for the whole answer: it ends at the largest count of
        establishments of the entries that are shown."""
        lengths = bars([count for _, count in self.scaled])
        for (entry, _), length in zip(self.scaled, lengths, strict=True):
            entry["bar"] = length


def _totals(
    sheet: _Sheet, pair: _Pair, base: dict[str, object], *, bar: bool
) -> dict[str, object]:
    """All sizes together in the year of the entry: establishments, employees."""
    year = base["period"]
    reason = pair.reason or pair.gap(None if year is None else str(year))
    if reason is not None or year is None:
        return sheet.entry(base, pair, reason)
    sites = pair.count(str(year), "establishments")
    staff = pair.count(str(year), "employees")
    if unhoused(sites, staff):
        return sheet.entry(base, pair, "no_denominator")
    worked = pair.bands == SIZED
    return sheet.entry(
        base,
        pair,
        None,
        [
            ("fact_id", ESTABLISHMENTS, ALL, int(sites), worked),
            ("exact_fact_id", EMPLOYEES, ALL, int(staff), worked),
        ],
        sites if bar else None,
    )


def _size(sheet: _Sheet, pair: _Pair, band: str) -> dict[str, object]:
    """One band in the newest complete year, with its part in both totals."""
    year = pair.newest
    base: dict[str, object] = {"kind": "size", "band": band, "period": year}
    reason = pair.reason or pair.gap(year)
    if reason is not None or year is None:
        return sheet.entry(base, pair, reason)
    sites = pair.count(year, "establishments", band)
    staff = pair.count(year, "employees", band)
    sites_share = share_percent(sites, pair.count(year, "establishments"))
    staff_share = share_percent(staff, pair.count(year, "employees"))
    if sites_share is None or staff_share is None or unhoused(sites, staff):
        return sheet.entry(base, pair, "no_denominator")
    return sheet.entry(
        base,
        pair,
        None,
        [
            ("fact_id", ESTABLISHMENTS, band, int(sites), False),
            ("exact_fact_id", EMPLOYEES, band, int(staff), False),
            (
                "establishments_share_fact_id",
                ESTABLISHMENTS_SHARE,
                band,
                sites_share,
                True,
            ),
            ("employees_share_fact_id", EMPLOYEES_SHARE, band, staff_share, True),
        ],
        sites,
    )


def _ratio(sheet: _Sheet, pair: _Pair) -> dict[str, object]:
    """Employees for each establishment over all sizes, newest complete year."""
    year = pair.newest
    base: dict[str, object] = {"kind": "per_establishment", "period": year}
    reason = pair.reason or pair.gap(year)
    if reason is not None or year is None:
        return sheet.entry(base, pair, reason)
    value = per_establishment(
        pair.count(year, "employees"), pair.count(year, "establishments")
    )
    if value is None:
        return sheet.entry(base, pair, "no_denominator")
    return sheet.entry(
        base, pair, None, [("fact_id", PER_ESTABLISHMENT, ALL, value, True)]
    )


def _sheet_of(sheet: _Sheet, pair: _Pair) -> list[dict[str, object]]:
    """The entries of a chosen pair: its bands, its years, then its ratio."""
    if pair.bands == SIZED:
        entries = [_size(sheet, pair, band) for band in SIZED]
    else:
        # All sizes alone: one entry says that no size is published.
        entries = [
            sheet.entry(
                {"kind": "size", "band": ALL, "period": pair.newest},
                pair,
                pair.reason or "no_size_published",
            )
        ]
    entries.extend(
        _totals(sheet, pair, {"kind": "year", "period": year}, bar=True)
        for year in pair.years
    )
    entries.append(_ratio(sheet, pair))
    return entries


def run_size(store: ReleaseStore, args: Mapping[str, Any]) -> PublicResult:
    chosen = _chosen(args)
    if TABLE not in _held(store):
        return _closed(store, "missing_input")
    # The store is asked for the two counts alone, and no other row is kept.
    rows = [
        row
        for row in _read(store, QUERY, indicators=list(INDICATORS))
        if row["indicator"] in INDICATORS
    ]
    try:
        pairs = _pairs(rows)
    except _FormUnknown:
        return _closed(store, "table_form_unknown")
    if chosen is not None and chosen not in pairs:
        # A pair that the table does not hold; what was sent is not repeated.
        raise ArgumentError("INVALID_ARGUMENT")
    if not pairs:
        return _closed(store, "missing_input")
    sheet = _Sheet(store, _chain_or_withhold(store, TABLE))
    period = None
    if chosen is None:
        entries = []
        for (code, activity), part in pairs.items():
            pair = _pair(code, activity, part, sheet.chained)
            base: dict[str, object] = {
                "kind": "activity",
                "table_code": code,
                "activity": activity,
                "period": pair.newest,
            }
            entries.append(_totals(sheet, pair, base, bar=False))
    else:
        pair = _pair(*chosen, pairs[chosen], sheet.chained)
        entries, period = _sheet_of(sheet, pair), pair.newest
    sheet.scale()
    named: tuple[str | None, str | None] = chosen or (None, None)
    return SizeResult(
        TOOL,
        "OK" if sheet.facts else "NO_DATA",
        store.release_id,
        payload={
            "table_code": named[0],
            "activity": named[1],
            "period": period,
            "entries": entries,
        },
        facts=tuple(sheet.facts.values()),
        reason=None if sheet.facts else str(entries[0]["reason_key"]),
        bindings=sheet.bindings,
    )


def own_binding(fact: Fact, metric: str, qualifiers: Mapping[str, str]) -> bool:
    """Whether a binding is the one of this fact and of no other.

    Exactly the table code, the activity, the band and the period: the table
    code is one this card reads and the band one of its own, the unit is the
    one of the metric, the period is the fact's own and the fact is national;
    and the identity that DAT-93 gives them is the identity of the fact.
    """
    code = qualifiers.get("table_code", "")
    if (
        set(qualifiers) != _QUALIFIERS
        or code not in BANDS
        or qualifiers["size_class"] not in {*BANDS[code].values(), ALL}
        or _UNITS.get(metric) != fact.unit
        or qualifiers["period"] != fact.period
        or fact.geography != NATIONAL
    ):
        return False
    return fact.fact_id == fact_id(
        release_id=fact.release_id,
        metric_key=metric,
        geography=NATIONAL,
        period=fact.period,
        qualifiers={k: v for k, v in qualifiers.items() if k != "period"},
    )


def size_bindings(result: PublicResult) -> list[tuple[Fact, dict[str, object]]]:
    """Each fact of an answer with its metric, its qualifiers and the source
    that the read names for its rows; a fact that the answer does not bind is
    refused. The admission asks for the registered source by itself."""
    bound: Mapping[str, Bound] = getattr(result, "bindings", {})
    out: list[tuple[Fact, dict[str, object]]] = []
    for fact in result.facts:
        own = bound.get(fact.fact_id)
        if own is None:
            raise ValueError("chain_refused")
        out.append(
            (
                fact,
                {
                    "metricKey": own.metric,
                    "qualifiers": dict(own.qualifiers),
                    "rowSourceId": own.source,
                },
            )
        )
    return out
