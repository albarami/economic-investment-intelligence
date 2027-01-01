"""One closed card: the published visits of health centres and of museums.

A figure is what the publisher printed: the patient visits of a health centre
in a year, the visitors of a museum or exhibition in a month. A cell that the
publisher left without a number has no row: it is missing and never nought.
The card adds no venues together, and the two kinds never stand in one answer.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import Field, field_validator

from eii_core.calc.visit_reads import (
    change_percent,
    last_years,
    months_of,
    newest_complete_year,
    scale_end,
    visit_bar,
    visit_order,
    year_before,
    year_sum,
    years_between,
)
from eii_core.facts import Fact, fact_id
from eii_product.api.results import PublicResult
from eii_product.store.protocol import ReleaseStore
from eii_product.tools.fact_builder import VISIT_LABELS, build_published
from eii_product.tools.make_area import ArgumentError
from eii_product.tools.market_reads import (
    _chain_or_withhold,
    _held,
    _missing,
    _read,
)
from eii_product.tools.public_context_tools import ClosedInput

TOOL = "visits_sheet"
TABLE = "pub_venue_visits"
# The registered source of each kind of venue. Both stand under the one table,
# and a figure of one kind never rests on the source of the other.
SOURCE_HEALTH = "visits_phcc/phcc-patient-visits-by-health-center-and-region"
SOURCE_MUSEUM = "visits_museum/visitors-of-museums-and-exhibition-by-month-and-museum"
# `fact_id` of a figure: a whole count of visits as the publisher printed it,
# or the exact sum of the twelve published months of one year.
VISITS_METRIC = "venue_visits"
# `fact_id` of a change: one year against the year directly before it, in
# whole percent, rounded once, half up, from the exact counts.
CHANGE_METRIC = "venue_visits_change"
# The two units of the facts of this card, each with its own metric.
_METRIC_OF_UNIT = {"count": VISITS_METRIC, "percent": CHANGE_METRIC}
# The qualifiers of a fact of this card: what was counted, and its period.
_QUALIFIERS = frozenset({"indicator", "period"})
STORED_UNIT = "visits"
KEY_MAX = 64
# A museum shows the months of this many of its calendar years that hold a row.
MONTH_YEARS = 3
INCOMPLETE = "period_incomplete"
UNPUBLISHED = "not_published"
NO_EARLIER = "no_earlier_year"
REFUSED = "chain_refused"
# The publisher may give the same venue under another spelling (the fifteen
# museum keys of the open item on venue identity). No entry names which one,
# and no series is joined.
NOTE = "name_may_continue"
MAY_CONTINUE = frozenset(
    f"venue:visits_museum:{number}"
    for number in (1, 2, 3, 4, 5, 6, 12, 13, 17, 18, 21, 22, 27, 30, 31)
)
_YEAR = re.compile(r"[1-9][0-9]{3}")
_MONTH = re.compile(r"[1-9][0-9]{3}-(?:0[1-9]|1[0-2])")
# The form of a venue key in the contract: a word of its publication, then the
# number of the venue in the reviewed list of names.
_KEY = re.compile(r"venue:([a-z0-9_]+):([1-9][0-9]{0,5})")


@dataclass(frozen=True)
class _Form:
    """What the table holds for one kind of venue, and the one source of it.

    `word` stands in the venue keys only; `source` is the registered key.
    """

    venue_kind: str
    indicator: str
    word: str
    source: str
    monthly: bool


# The closed pairing of a kind with its stored kind, its indicator, its source
# and the form of its keys and periods.
FORMS: dict[str, _Form] = {
    "health_centres": _Form(
        "health_centre", "patient_visits", "visits_phcc", SOURCE_HEALTH, False
    ),
    "museums": _Form(
        "museum_or_exhibition", "visitors", "visits_museum", SOURCE_MUSEUM, True
    ),
}
_WORDS = frozenset(form.word for form in FORMS.values())


class VisitsInput(ClosedInput):
    kind: Literal["health_centres", "museums"]
    venue_key: str | None = Field(default=None, min_length=1, max_length=KEY_MAX)

    @field_validator("venue_key", mode="before")
    @classmethod
    def _supplied(cls, value: object) -> object:
        """A supplied null is not an absent field: only no field is every venue."""
        if value is None:
            raise ValueError("INVALID_ARGUMENT")
        return value


@dataclass(frozen=True)
class VisitsResult(PublicResult):
    """The answer, with the one source that the rows of its facts carry."""

    source_id: str | None = None


class _FormUnknown(ValueError):
    """The stored table is not in the form this card knows."""


@dataclass
class _Venue:
    """One venue as its rows give it: the names of its newest row, the figure
    of each period, and the periods whose row carries another source."""

    key: str
    number: int
    venue_kind: str
    name_en: str = ""
    name_ar: str | None = None
    region: str | None = None
    newest: str = ""
    values: dict[str, int] = field(default_factory=dict)
    foreign: set[str] = field(default_factory=set)


@dataclass(frozen=True)
class _Line:
    """One line of the answer: its kind, its venue, its period, and the exact
    figure or the reason for none."""

    kind: str
    site: _Venue
    period: str
    outcome: int | str
    against: str | None = None


def _number(key: object, form: _Form) -> int | None:
    """The number of a venue key of this kind; None when the key is not in the
    form of the contract, or carries the word of the other kind's publication."""
    found = _KEY.fullmatch(key) if type(key) is str else None
    if found is None or found[1] in _WORDS - {form.word}:
        return None
    return int(found[2])


def _venues(rows: list[dict[str, Any]], wanted: _Form) -> dict[str, _Venue]:
    """The venues of one kind. Every row of the table is checked, of either
    kind: one row in a form that this card does not know ends the answer."""
    forms = {form.venue_kind: form for form in FORMS.values()}
    found: dict[str, _Venue] = {}
    for row in rows:
        form = forms.get(row["venue_kind"])
        key, period, value = row["venue_key"], row["period"], row["value"]
        number = None if form is None else _number(key, form)
        if (
            form is None
            or number is None
            or row["indicator"] != form.indicator
            or row["unit"] != STORED_UNIT
            or type(value) is not int
            or value < 0
            or type(period) is not str
            or (_MONTH if form.monthly else _YEAR).fullmatch(period) is None
            or type(row["name_en"]) is not str
        ):
            raise _FormUnknown
        venue = found.setdefault(key, _Venue(key, number, form.venue_kind))
        if venue.venue_kind != form.venue_kind or period in venue.values:
            # One key under both kinds, or a second row for a venue and period.
            raise _FormUnknown
        venue.values[period] = value
        if row["source_id"] != form.source:
            venue.foreign.add(period)
        if period >= venue.newest:
            venue.newest = period
            venue.name_en, venue.name_ar = row["name_en"], row["name_ar"]
            venue.region = row["region"]
    return {k: v for k, v in found.items() if v.venue_kind == wanted.venue_kind}


def _figure(venue: _Venue, period: str, form: _Form) -> int | str:
    """The figure of one venue in one year or month, or the reason for none.

    A year of a museum is the exact sum of its twelve months and nothing less.
    A row under another source than the one of its kind has no chain.
    """
    whole_year = form.monthly and _YEAR.fullmatch(period) is not None
    periods = months_of(period) if whole_year else (period,)
    held = [month for month in periods if month in venue.values]
    if not held:
        return UNPUBLISHED
    if len(held) < len(periods):
        return INCOMPLETE
    if venue.foreign.intersection(periods):
        return REFUSED
    total = year_sum(venue.values, period) if whole_year else venue.values[period]
    return INCOMPLETE if total is None else total


def _listing(venues: Mapping[str, _Venue], form: _Form) -> tuple[str, list[_Line]]:
    """Every venue of the kind for one and the same year, in the order of the
    exact figures; the year is the newest that the kind can be compared in."""
    held = {key: venue.values for key, venue in venues.items()}
    if form.monthly:
        year = newest_complete_year(held) or ""
    else:
        year = max(period for values in held.values() for period in values)
    outcomes = {
        key: _figure(venue, year, form) if year else INCOMPLETE
        for key, venue in venues.items()
    }
    ordered = visit_order(
        {key: None if isinstance(o, str) else o for key, o in outcomes.items()},
        {key: venue.number for key, venue in venues.items()},
    )
    return year, [_Line("venue", venues[key], year, outcomes[key]) for key in ordered]


def _change(venue: _Venue, years: Mapping[str, int | str]) -> _Line:
    """The last year with a figure against the year directly before it.

    A published year whose rows have no chain is still the last year: its
    change is withheld, and no earlier year stands in its place.
    """
    figured = [
        year
        for year, outcome in years.items()
        if not isinstance(outcome, str) or outcome == REFUSED
    ]
    if not figured:
        return _Line("change", venue, "", NO_EARLIER, "")
    last = figured[-1]
    before = year_before(last)
    now, earlier = years[last], years.get(before, UNPUBLISHED)
    if isinstance(now, str) or isinstance(earlier, str):
        reason = REFUSED if REFUSED in (now, earlier) else NO_EARLIER
        return _Line("change", venue, last, reason, before)
    percent = change_percent(now, earlier)
    outcome = NO_EARLIER if percent is None else percent
    return _Line("change", venue, last, outcome, before)


def _series(venue: _Venue, form: _Form) -> list[_Line]:
    """One venue: each calendar year from its first to its last, for a museum
    each month of its last calendar years that hold a row, then the change."""
    periods = sorted(venue.values)
    years = {
        year: _figure(venue, year, form)
        for year in years_between(periods[0][:4], periods[-1][:4])
    }
    lines = [_Line("year", venue, year, outcome) for year, outcome in years.items()]
    if form.monthly:
        lines.extend(
            _Line("month", venue, month, _figure(venue, month, form))
            for year in last_years(periods, MONTH_YEARS)
            for month in months_of(year)
        )
    return [*lines, _change(venue, years)]


def _closed(store: ReleaseStore, kind: str, reason: str) -> VisitsResult:
    return VisitsResult(
        TOOL,
        "NO_DATA",
        store.release_id,
        payload={
            "kind": kind,
            "venue_key": None,
            "first": "",
            "last": "",
            "period": "",
            "entries": [{"status": "NO_DATA", "reason_key": reason}],
        },
        reason=reason,
    )


def _request(args: Mapping[str, Any]) -> tuple[str, str | None]:
    """The closed input once more, whoever calls; nothing sent is repeated.

    The kind is required. No venue key is every venue of the kind; a supplied
    null is not an absent field.
    """
    kind, key = args.get("kind"), args.get("venue_key")
    if (
        set(args) - {"kind", "venue_key"}
        or not (type(kind) is str and kind in FORMS)
        or ("venue_key" in args and not (type(key) is str and 0 < len(key) <= KEY_MAX))
    ):
        raise ArgumentError("INVALID_ARGUMENT")
    return kind, key


def _built(
    store: ReleaseStore,
    chained: tuple[str, list[dict[str, Any]], list[dict[str, Any]]],
    form: _Form,
    line: _Line,
) -> Fact | None:
    """The fact of one line, or None without a whole chain."""
    lineage_ref, lines, sources = chained
    change = line.kind == "change"
    metric = CHANGE_METRIC if change else VISITS_METRIC
    summed = form.monthly and line.kind in {"venue", "year"}
    return build_published(
        value=line.outcome,
        unit="percent" if change else "count",
        metric_key=metric,
        period=line.period,
        geography={"kind": "public", "public_code": "place:" + line.site.key},
        release_id=store.release_id,
        lineage_ref=lineage_ref,
        lineage_rows=lines,
        source_rows=sources,
        qualifiers={"indicator": form.indicator},
        caveat_keys=("calculated",) if change or summed else (),
        labels=VISIT_LABELS[metric, form.indicator],
    )


def _head(line: _Line, listed: bool) -> dict[str, object]:
    """The fields of an entry that come before its status."""
    venue = line.site
    if listed:
        return {
            "kind": line.kind,
            "venue_key": venue.key,
            "name_en": venue.name_en,
            "name_ar": venue.name_ar,
            "region": venue.region,
            "period": line.period,
        }
    head: dict[str, object] = {"kind": line.kind, "period": line.period}
    if line.against is not None:
        head["against"] = line.against
    return head


def run_visits(store: ReleaseStore, args: Mapping[str, Any]) -> PublicResult:
    kind, chosen = _request(args)
    form = FORMS[kind]
    if TABLE not in _held(store):
        return _missing(TOOL, store)
    try:
        venues = _venues(_read(store, "visit_reads_venues"), form)
    except _FormUnknown:
        return _closed(store, kind, "table_form_unknown")
    if chosen is not None and chosen not in venues:
        # Not a key of this kind in the table: refused, and nothing is repeated.
        raise ArgumentError("INVALID_ARGUMENT")
    if not venues:
        return _closed(store, kind, "missing_input")
    chained = _chain_or_withhold(store, TABLE)
    if chained is not None and form.source not in {
        str(line["source_id"]) for line in chained[1]
    }:
        # The checked chain of the table does not name the source of this kind.
        chained = None
    if chosen is None:
        year, lines = _listing(venues, form)
        held = [period for venue in venues.values() for period in venue.values]
    else:
        year, lines = "", _series(venues[chosen], form)
        held = list(venues[chosen].values)
    # One scale for the venues, one for the years, one for the months.
    ends = {
        scale: scale_end(
            line.outcome
            for line in lines
            if line.kind == scale and not isinstance(line.outcome, str)
        )
        for scale in ("venue", "year", "month")
    }
    facts: dict[str, Fact] = {}
    entries: list[dict[str, object]] = []
    for line in lines:
        entry = _head(line, chosen is None)
        note = NOTE if line.site.key in MAY_CONTINUE else None
        fact = (
            None
            if isinstance(line.outcome, str) or chained is None
            else _built(store, chained, form, line)
        )
        if isinstance(line.outcome, str) or fact is None:
            reason = line.outcome if isinstance(line.outcome, str) else REFUSED
            entries.append(
                {**entry, "status": "NO_DATA", "reason_key": reason, "note": note}
            )
            continue
        facts[fact.fact_id] = fact
        entry.update(status="OK", fact_id=fact.fact_id)
        if line.kind != "change":
            entry["bar"] = visit_bar(line.outcome, ends[line.kind])
        entries.append({**entry, "note": note})
    return VisitsResult(
        TOOL,
        "OK" if facts else "NO_DATA",
        store.release_id,
        payload={
            "kind": kind,
            "venue_key": chosen,
            "first": min(held),
            "last": max(held),
            "period": year,
            "entries": entries,
        },
        facts=tuple(facts.values()),
        reason=None if facts else str(entries[0]["reason_key"]),
        source_id=form.source if facts else None,
    )


def own_visit(
    fact: Fact, metric: str, qualifiers: Mapping[str, str], source: str
) -> bool:
    """Whether a binding is the one of this fact and of no other.

    Exactly the indicator and the period; the unit is the one of the metric;
    the period is the fact's own; the source is the registered one of the kind
    that the indicator belongs to, and the place is a venue of that kind; and
    the identity that DAT-93 gives them is the identity of the fact.
    """
    form = next(
        (f for f in FORMS.values() if f.indicator == qualifiers.get("indicator")),
        None,
    )
    place = fact.geography.get("public_code", "")
    if (
        form is None
        or set(qualifiers) != _QUALIFIERS
        or source != form.source
        or _METRIC_OF_UNIT.get(fact.unit) != metric
        or qualifiers.get("period") != fact.period
        or not place.startswith("place:")
        or _number(place.removeprefix("place:"), form) is None
    ):
        return False
    try:
        identity = fact_id(
            release_id=fact.release_id,
            metric_key=metric,
            geography=fact.geography,
            period=fact.period,
            qualifiers={"indicator": form.indicator},
        )
    except ValueError:
        return False
    return identity == fact.fact_id


def visit_bindings(result: PublicResult) -> list[tuple[Fact, dict[str, object]]]:
    """Each fact of an answer with its metric, the indicator of the answer's
    kind, the period of its own entry and the source that the answer names; an
    answer that does not name them, a fact without an entry or a fact in a unit
    that is not one of the two of this card is refused."""
    payload = result.payload or {}
    form = FORMS.get(str(payload.get("kind")))
    listed = payload.get("entries")
    entries = {
        entry.get("fact_id"): entry
        for entry in (listed if isinstance(listed, list) else [])
        if isinstance(entry, dict)
    }
    own = getattr(result, "source_id", None)
    out: list[tuple[Fact, dict[str, object]]] = []
    for fact in result.facts:
        entry = entries.get(fact.fact_id)
        metric = _METRIC_OF_UNIT.get(fact.unit)
        if own is None or form is None or entry is None or metric is None:
            raise ValueError("chain_refused")
        out.append(
            (
                fact,
                {
                    "metricKey": metric,
                    "qualifiers": {
                        "indicator": form.indicator,
                        "period": str(entry.get("period")),
                    },
                    "rowSourceId": own,
                },
            )
        )
    return out
