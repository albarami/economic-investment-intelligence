"""One closed card: monthly users of public transport by mode, for the country.

A figure is the monthly users of one mode as the publisher counts them, and
nothing more is known of what one count is. No figure here is read as anything
else, none is divided by anything, and none exists for a station, a line, an
hour or a road: the table holds one count for a mode and a month of the whole
country. A row that the build marked as far from the months beside it keeps
that mark, and so does every sum and change that holds it; no word gives a
cause.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal, get_args

from pydantic import field_validator

from eii_core.calc.market_reads import months_between, year_of
from eii_core.calc.transit_reads import (
    bars,
    change_percent,
    month,
    total,
    users,
    year_before,
)
from eii_core.facts import Fact, fact_id
from eii_product.api.results import PublicResult
from eii_product.store.protocol import ReleaseStore
from eii_product.tools.make_area import ArgumentError
from eii_product.tools.market_reads import (
    _chain_or_withhold,
    _fact,
    _held,
    _missing,
    _read,
)
from eii_product.tools.public_context_tools import ClosedInput

TOOL = "transit_sheet"
TABLE = "pub_transit_monthly"
# The one registered source of the table, by the name the release registers it
# under. Every row read must carry it, and so must the chain of every fact.
ROW_SOURCE = "transit_monthly"
QUERY = "transit_reads_months"
Mode = Literal["bus", "metro", "tram"]
MODES: tuple[str, ...] = get_args(Mode)
# The qualifier of a sum over the three modes.
ALL_MODES = "all"
# Monthly users as the publisher counts them (`count`): one mode in one month,
# or the three modes of one month together.
USERS_METRIC = "transit_users"
# The same users over the twelve months of one calendar year (`count`).
YEAR_METRIC = "transit_users_year"
# The last month against the same month one year before (`percent`).
CHANGE_METRIC = "transit_users_change"
# The one word for a row that the build marked; also the caveat of its facts.
FLAG = "far_from_neighbours"
INCOMPLETE = "period_incomplete"
NOT_PUBLISHED = "not_published"
NO_EARLIER = "no_earlier_month"
REFUSED = "chain_refused"
# The qualifiers of a fact of this card: its mode and its period.
_QUALIFIERS = frozenset({"mode", "period"})
_METRIC = {
    "all_modes": USERS_METRIC,
    "mode": USERS_METRIC,
    "month": USERS_METRIC,
    "year": YEAR_METRIC,
    "change": CHANGE_METRIC,
}
# The lines whose figure is worked out from several rows. A month of one mode
# is the stored count itself.
_WORKED_OUT = frozenset({"all_modes", "year", "change"})
# The lines that carry a bar: each kind has one scale of its own.
_SCALES = ("all_modes", "mode", "month", "year")
# The mark of a row, as the stored query hands it over.
_MARKS = {"true": True, "false": False}
_YEAR = re.compile(r"[1-9][0-9]{3}")
_Chain = tuple[str, list[dict[str, Any]], list[dict[str, Any]]]
# What a line holds: its exact figure and whether a marked row is in it, or the
# reason for no figure.
_Outcome = tuple[Decimal, bool] | str


class TransitInput(ClosedInput):
    mode: Mode | None = None

    @field_validator("mode", mode="before")
    @classmethod
    def _supplied(cls, value: object) -> object:
        """A supplied null is not an absent field: only no field is every mode."""
        if value is None:
            raise ValueError("INVALID_ARGUMENT")
        return value


@dataclass(frozen=True)
class TransitResult(PublicResult):
    """The answer, with the qualifiers that bind each fact to its identity."""

    # The qualifiers of each fact, by its id: mode and period.
    bindings: Mapping[str, Mapping[str, str]] = field(default_factory=dict)


class _FormUnknown(ValueError):
    """The stored table is not in the form this card knows."""


@dataclass(frozen=True)
class _Cell:
    """One stored row: its count, its mark, and whether its source is the card's."""

    users: Decimal
    flagged: bool
    own: bool


_Cells = dict[tuple[str, str], _Cell]


@dataclass(frozen=True)
class _Line:
    """One line of the answer: its kind, its mode or none, its period, what it
    holds, and for the change the month it is set against."""

    kind: str
    mode: str | None
    period: str
    outcome: _Outcome
    against: str | None = None


def _cells(rows: Sequence[Mapping[str, Any]]) -> _Cells:
    """Every stored row by month and mode; a table of another form is refused
    whole: an unknown mode, a second row, another period, another count."""
    cells: _Cells = {}
    for row in rows:
        mode, mark = row["mode"], row["anomaly_flag"]
        try:
            key = (month(row["period"]), mode)
            count = users(row["riders"])
        except ValueError:
            raise _FormUnknown from None
        if type(mode) is not str or mode not in MODES:
            raise _FormUnknown
        if type(mark) is not str or mark not in _MARKS:
            raise _FormUnknown
        if key in cells:
            raise _FormUnknown
        cells[key] = _Cell(count, _MARKS[mark], row["source_id"] == ROW_SOURCE)
    return cells


def _figure(cells: _Cells, keys: Sequence[tuple[str, str]], missing: str) -> _Outcome:
    """The exact sum of the named rows and whether one of them is marked.

    A row that is not there gives the reason `missing` and no figure; a row
    under another source than the card's withholds the figure.
    """
    held = [cells[key] for key in keys if key in cells]
    if len(held) != len(keys):
        return missing
    if not all(cell.own for cell in held):
        return REFUSED
    return total(cell.users for cell in held), any(cell.flagged for cell in held)


def _change(
    cells: _Cells, chosen: str | None, modes: Sequence[str], last: str
) -> _Line:
    """The last month against the same month one year before, in percent."""
    against = year_before(last)
    now = _figure(cells, [(last, mode) for mode in modes], NO_EARLIER)
    then = _figure(cells, [(against, mode) for mode in modes], NO_EARLIER)
    outcome: _Outcome
    if isinstance(now, str) or isinstance(then, str):
        outcome = NO_EARLIER if NO_EARLIER in (now, then) else REFUSED
    else:
        percent = change_percent(then[0], now[0])
        outcome = (
            NO_EARLIER if percent is None else (Decimal(percent), now[1] or then[1])
        )
    return _Line("change", chosen, last, outcome, against)


def _lines(cells: _Cells, chosen: str | None) -> tuple[str, str, list[_Line]]:
    """The first and the last month of the table and every line, in its order."""
    held = sorted({period for period, _ in cells})
    first, last = held[0], held[-1]
    span = months_between(first, last)
    modes = MODES if chosen is None else (chosen,)
    lines: list[_Line] = []
    if chosen is None:
        for period in span:
            keys = [(period, mode) for mode in MODES]
            lines.append(
                _Line("all_modes", None, period, _figure(cells, keys, INCOMPLETE))
            )
        for mode in MODES:
            found = _figure(cells, [(last, mode)], NOT_PUBLISHED)
            lines.append(_Line("mode", mode, last, found))
    else:
        for period in span:
            found = _figure(cells, [(period, chosen)], NOT_PUBLISHED)
            lines.append(_Line("month", chosen, period, found))
    for year in sorted({year_of(period) for period in span}):
        keys = [
            (period, mode)
            for period in months_between(year + "-01", year + "-12")
            for mode in modes
        ]
        lines.append(_Line("year", chosen, year, _figure(cells, keys, INCOMPLETE)))
    lines.append(_change(cells, chosen, modes, last))
    return first, last, lines


def _lengths(lines: Sequence[_Line]) -> dict[int, int]:
    """The bar of each line with a figure, by its place: one scale for each
    kind of line, which ends at the largest figure of that kind."""
    out: dict[int, int] = {}
    for kind in _SCALES:
        shown = [
            (place, line.outcome[0])
            for place, line in enumerate(lines)
            if line.kind == kind and not isinstance(line.outcome, str)
        ]
        lengths = bars([figure for _, figure in shown])
        out.update(zip((place for place, _ in shown), lengths, strict=True))
    return out


def _closed(store: ReleaseStore, chosen: str | None, reason: str) -> TransitResult:
    return TransitResult(
        TOOL,
        "NO_DATA",
        store.release_id,
        payload={
            "mode": chosen,
            "first": "",
            "last": "",
            "entries": [{"status": "NO_DATA", "reason_key": reason}],
        },
        reason=reason,
    )


def _chosen(args: Mapping[str, Any]) -> str | None:
    """The closed input once more, whoever calls; nothing sent is repeated.

    No field at all is every mode. A supplied null is not an absent field.
    """
    mode = args.get("mode")
    if set(args) - {"mode"} or (
        "mode" in args and not (type(mode) is str and mode in MODES)
    ):
        raise ArgumentError("INVALID_ARGUMENT")
    return mode


def _own_chain(store: ReleaseStore) -> _Chain | None:
    """The checked chain of the table, when it names the source of this card."""
    chained = _chain_or_withhold(store, TABLE)
    if chained is None or ROW_SOURCE not in {
        str(line["source_id"]) for line in chained[1]
    }:
        return None
    return chained


def _fact_of(store: ReleaseStore, chained: _Chain, line: _Line) -> Fact | None:
    """The fact of one line with a figure, or None without a whole chain."""
    if isinstance(line.outcome, str):
        return None
    figure, flagged = line.outcome
    lineage_ref, lines, sources = chained
    return _fact(
        value=int(figure),
        unit="percent" if line.kind == "change" else "count",
        metric_key=_METRIC[line.kind],
        period=line.period,
        geography={"kind": "national"},
        qualifiers={"mode": line.mode or ALL_MODES},
        store=store,
        lineage_ref=lineage_ref,
        lines=lines,
        sources=sources,
        calculated=line.kind in _WORKED_OUT,
        caveats=(FLAG,) if flagged else (),
    )


def _entry(line: _Line) -> dict[str, object]:
    """What every entry of a line says, with or without a figure."""
    entry: dict[str, object] = {"kind": line.kind}
    if line.kind != "all_modes":
        entry["mode"] = line.mode
    entry["period"] = line.period
    if line.against is not None:
        entry["against"] = line.against
    return entry


def run_transit(store: ReleaseStore, args: Mapping[str, Any]) -> PublicResult:
    chosen = _chosen(args)
    if TABLE not in _held(store):
        return _missing(TOOL, store)
    try:
        cells = _cells(_read(store, QUERY))
    except _FormUnknown:
        return _closed(store, chosen, "table_form_unknown")
    chained = _own_chain(store)
    if not cells:
        return _closed(store, chosen, "missing_input")
    first, last, lines = _lines(cells, chosen)
    lengths = _lengths(lines)
    facts: dict[str, Fact] = {}
    bindings: dict[str, dict[str, str]] = {}
    entries: list[dict[str, object]] = []
    for place, line in enumerate(lines):
        fact = None if chained is None else _fact_of(store, chained, line)
        if fact is None:
            reason = line.outcome if isinstance(line.outcome, str) else REFUSED
            entries.append({**_entry(line), "status": "NO_DATA", "reason_key": reason})
            continue
        facts[fact.fact_id] = fact
        bindings[fact.fact_id] = {
            "mode": line.mode or ALL_MODES,
            "period": line.period,
        }
        entry = {
            **_entry(line),
            "status": "OK",
            "fact_id": fact.fact_id,
            "flag": FLAG if FLAG in fact.caveat_keys else None,
        }
        if place in lengths:
            entry["bar"] = lengths[place]
        entries.append(entry)
    return TransitResult(
        TOOL,
        "OK" if facts else "NO_DATA",
        store.release_id,
        payload={"mode": chosen, "first": first, "last": last, "entries": entries},
        facts=tuple(facts.values()),
        reason=None if facts else next(str(entry["reason_key"]) for entry in entries),
        bindings=bindings,
    )


def metric_of(fact: Fact) -> str | None:
    """The metric that the unit of a fact and the form of its period give it:
    a count of a year, a count of a month, or a change in percent of a month."""
    if _YEAR.fullmatch(fact.period) is not None:
        return YEAR_METRIC if fact.unit == "count" else None
    try:
        month(fact.period)
    except ValueError:
        return None
    return {"count": USERS_METRIC, "percent": CHANGE_METRIC}.get(fact.unit)


def own_binding(fact: Fact, metric: str, qualifiers: Mapping[str, str]) -> bool:
    """Whether a binding is the one of this fact and of no other.

    Exactly the mode and the period: the mode is one of the card's or the word
    for all of them, the period is the fact's own, the metric is the one that
    the unit and the period of the fact give, the fact is national; and the
    identity that DAT-93 gives them is the identity of the fact.
    """
    mode = qualifiers.get("mode", "")
    if (
        set(qualifiers) != _QUALIFIERS
        or mode not in (*MODES, ALL_MODES)
        or qualifiers.get("period") != fact.period
        or metric != metric_of(fact)
        or fact.geography != {"kind": "national"}
    ):
        return False
    return fact.fact_id == fact_id(
        release_id=fact.release_id,
        metric_key=metric,
        geography=fact.geography,
        period=fact.period,
        qualifiers={"mode": mode},
    )


def transit_bindings(result: PublicResult) -> list[tuple[Fact, dict[str, object]]]:
    """Each fact of an answer with its metric and its qualifiers; an answer that
    does not name them, or a fact in a unit or a period that is not of this
    card, is refused."""
    bound = getattr(result, "bindings", {})
    out: list[tuple[Fact, dict[str, object]]] = []
    for fact in result.facts:
        qualifiers = bound.get(fact.fact_id)
        metric = metric_of(fact)
        if qualifiers is None or metric is None:
            raise ValueError("chain_refused")
        out.append((fact, {"metricKey": metric, "qualifiers": dict(qualifiers)}))
    return out
