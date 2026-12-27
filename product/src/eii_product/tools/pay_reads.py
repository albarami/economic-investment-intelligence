"""One closed card: national pay by group of occupations and by year.

Figures stay on facts. The published table splits every group in two; that
split is a grouping inside the calculation only and leaves this module in no
entry, qualifier, label or reason (MTH-24). A mean is the pay of the paid
workers of a group or of the country, never the pay of one person.

The other published table of pay, by activity, gives another mean for the same
year. That mean stands after the entries of the card, once a year, as a fact
under its own source for the source chain alone (MTH-22, PUB-76); its split
and its activities leave this module no more than the split of the first.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from typing import Any, Literal
from urllib.parse import unquote

from pydantic import field_validator

from eii_core.calc.pay_reads import (
    held_cell,
    pay_bar,
    pay_mean,
    pay_order,
    scale_end,
    whole_riyal,
)
from eii_core.calc.public_series import Group
from eii_core.facts import Fact, fact_id
from eii_product.api.results import PublicResult
from eii_product.store.protocol import ReleaseStore
from eii_product.tools.fact_builder import build_published
from eii_product.tools.make_area import ArgumentError
from eii_product.tools.market_reads import (
    _chain_or_withhold,
    _decimal,
    _held,
    _missing,
    _read,
)
from eii_product.tools.public_context_tools import ClosedInput

TOOL = "pay_sheet"
TABLE = "pub_wage_table"
# The table holds several published tables. The lines of this card are of this
# one alone.
TABLE_CODE = "wage_occ"
# The one publication that the rows of that table code come from, by the name
# the release registers it under. The other source of the table publishes pay
# by activity, and its means differ for the same year: no figure of this card
# may stand under it.
ROW_SOURCE = "wage_occ"
# The other published table of pay, by activity, and the one publication of its
# rows. Its mean of a year is a fact of its own for the source chain of this
# card (MTH-22, PUB-76): never a line of the card, never on its scale.
OTHER_TABLE_CODE = "wage_act"
OTHER_SOURCE = "wage_act"
ALL_ACTIVITIES = "all_activities"
# `fact_id` of an entry: the mean pay in riyals a month (`qar_per_month`), over
# both cells of a group with the workers as weights, rounded once, half up, to
# the whole riyal.
PAY_METRIC = "pay_monthly_mean"
# `exact_fact_id` of an entry: the paid workers behind that mean, a whole count.
WORKERS_METRIC = "pay_paid_workers"
ALL_OCCUPATIONS = "all_occupations"
# The two units of the facts of this card, each with its own metric.
_METRIC_OF_UNIT = {"qar_per_month": PAY_METRIC, "count": WORKERS_METRIC}
# The qualifiers of a fact of this card: its table, its group and its year.
_QUALIFIERS = frozenset({"table_code", "breakdown_key", "period"})
# The packaged wage query asks for named years; these are the years it names.
YEARS = tuple(str(year) for year in range(1990, 2100))
OccupationKey = Literal[
    "clerks",
    "craft_trades",
    "elementary",
    "managers",
    "machine_operators",
    "professionals",
    "service_sales",
    "agriculture_fishery",
    "technicians",
]
# The nine groups: the key of the card beside the label that the table prints.
OCCUPATIONS: dict[OccupationKey, str] = {
    "clerks": "Clerks",
    "craft_trades": "Craft and Related Trades Workers",
    "elementary": "Elementary Occupations",
    "managers": "Legislators, Senior Officials and Managers",
    "machine_operators": "Plant and Machine Operators and Assemblers",
    "professionals": "Professionals",
    "service_sales": "Service Workers and Shop and Market Sales Workers",
    "agriculture_fishery": "Skilled Agricultural and Fishery Workers",
    "technicians": "Technicians and Associate Professionals",
}
# The closed pairing: each table code with the one source of its rows and the
# groups and metrics that a fact of it may name. The paid workers of the other
# table are compared and never sent.
_PUBLICATIONS: dict[str, tuple[str, frozenset[str], frozenset[str]]] = {
    TABLE_CODE: (
        ROW_SOURCE,
        frozenset((*OCCUPATIONS, ALL_OCCUPATIONS)),
        frozenset((PAY_METRIC, WORKERS_METRIC)),
    ),
    OTHER_TABLE_CODE: (
        OTHER_SOURCE,
        frozenset((ALL_ACTIVITIES,)),
        frozenset((PAY_METRIC,)),
    ),
}
# The stored unit of each measure.
_MEASURES = {"paid_workers": "persons", "monthly_average_wage": "QAR"}
# The two cells of a group, by the labels that the table prints for them.
_SLOTS = {"females": 0, "female": 0, "males": 1, "male": 1}
_Cells = dict[tuple[str, int], dict[str, Decimal]]
# What a group or the country has in one year: workers and exact mean, or the
# reason for none.
_Outcome = tuple[int, Fraction] | str
INCOMPLETE = "period_incomplete"
# The entry of a year whose national total the answer itself carries.
SHOWN = ("country", "OK")
# One line of the answer: its kind, its group or none, its year, what it holds.
_Line = tuple[str, str | None, str, _Outcome]
_Chain = tuple[str, list[dict[str, Any]], list[dict[str, Any]]]


class PayInput(ClosedInput):
    occupation: OccupationKey | None = None

    @field_validator("occupation", mode="before")
    @classmethod
    def _supplied(cls, value: object) -> object:
        """A supplied null is not an absent field: only no field is the country."""
        if value is None:
            raise ValueError("INVALID_ARGUMENT")
        return value


@dataclass(frozen=True)
class PayResult(PublicResult):
    """The answer, with what binds each fact to its own chain in the release."""

    # The one source of the rows read, among the sources of the table.
    source_id: str | None = None
    # The one source of the rows of the other table, when a mean of it is sent.
    other_source_id: str | None = None
    # The qualifiers of each fact, by its id: table, group and year.
    bindings: Mapping[str, Mapping[str, str]] = field(default_factory=dict)


class _FormUnknown(ValueError):
    """The stored table is not in the form this card knows."""


def _plain(label: str) -> str:
    return " ".join(label.split()).casefold()


_KEYS = {_plain(label): key for key, label in OCCUPATIONS.items()}


def _labels(breakdown_key: str, *names: str) -> list[str]:
    """The labels of a key that holds exactly these names, in this order."""
    parts = [part.partition("=") for part in breakdown_key.split("&")]
    if [(name, sep) for name, sep, _ in parts] != [(name, "=") for name in names]:
        raise _FormUnknown
    return [_plain(unquote(label)) for _, _, label in parts]


def _cell_of(breakdown_key: str) -> tuple[str, int]:
    """The group and the cell that one row names; an unknown label is refused."""
    cell, group = _labels(breakdown_key, "gender", "occupation")
    slot, key = _SLOTS.get(cell), _KEYS.get(group)
    if slot is None or key is None:
        raise _FormUnknown
    return key, slot


def _activity_cell_of(breakdown_key: str) -> tuple[str, int]:
    """The activity and the cell that one row of the other table names.

    The release writes the names of a key in sorted order: the activity comes
    first here. This table has no closed list of its activities, so any label
    names one; a key without a label names none.
    """
    activity, cell = _labels(breakdown_key, "economic_activity", "gender")
    slot = _SLOTS.get(cell)
    if slot is None or not activity:
        raise _FormUnknown
    return activity, slot


def _cells(
    rows: list[dict[str, Any]],
    cell_of: Callable[[str], tuple[str, int]] = _cell_of,
) -> dict[str, _Cells]:
    """Both measures of every cell, by year. Rows are paired by group, cell and
    year and by nothing else; a second row for one measure of a cell is refused."""
    years: dict[str, _Cells] = {}
    for row in rows:
        indicator = str(row["indicator"])
        if _MEASURES.get(indicator) != row["unit"]:
            raise _FormUnknown
        try:
            value = _decimal(row["value"])
            # A whole count of workers, a pay of nought or more: the core checks.
            pay_mean(
                [(value, Decimal(0))]
                if indicator == "paid_workers"
                else [(Decimal(1), value)]
            )
        except ValueError:
            raise _FormUnknown from None
        cell = years.setdefault(str(row["period"]), {}).setdefault(
            cell_of(str(row["breakdown_key"])), {}
        )
        if indicator in cell:
            raise _FormUnknown
        cell[indicator] = value
    return years


def _held_cells(cells: _Cells, key: str) -> list[Group] | None:
    """The two cells of one group, or None when one of them is missing."""
    pair = [
        held_cell(
            cells.get((key, slot), {}).get("paid_workers"),
            cells.get((key, slot), {}).get("monthly_average_wage"),
        )
        for slot in sorted(set(_SLOTS.values()))
    ]
    return None if None in pair else [cell for cell in pair if cell is not None]


def _year(cells: _Cells) -> tuple[_Outcome, dict[str, _Outcome]]:
    """The country and each group in one year."""
    groups: dict[str, _Outcome] = {}
    held: list[Group] = []
    complete = True
    for key in OCCUPATIONS:
        pair = _held_cells(cells, key)
        if pair is None:
            complete = False
            groups[key] = "missing_input"
            continue
        held.extend(pair)
        groups[key] = pay_mean(pair) or "no_workers_published"
    if not complete:
        return INCOMPLETE, groups
    return pay_mean(held) or "no_workers_published", groups


def _other_year(rows: list[dict[str, Any]], total: _Outcome) -> _Outcome:
    """The other table in one year: its paid workers and their exact mean, or
    the reason for none. The reasons are asked in this order.

    A year counts only when it is whole: every row of it in the known form,
    each activity with its two cells, and as many paid workers as the card's
    own table has in that year. Without that total no mean of it is shown.
    """
    try:
        years = _cells(rows, _activity_cell_of)
    except _FormUnknown:
        return "table_form_unknown"
    if not years:
        return "not_published"
    (cells,) = years.values()
    held: list[Group] = []
    for activity in sorted({activity for activity, _ in cells}):
        pair = _held_cells(cells, activity)
        if pair is None:
            return "missing_input"
        held.extend(pair)
    outcome = pay_mean(held)
    if outcome is None or isinstance(total, str) or outcome[0] != total[0]:
        return "workers_differ"
    return outcome


def _closed(store: ReleaseStore, chosen: str | None, reason: str) -> PayResult:
    return PayResult(
        TOOL,
        "NO_DATA",
        store.release_id,
        payload={
            "table": TABLE_CODE,
            "period": None,
            "occupation": chosen,
            "entries": [{"status": "NO_DATA", "reason_key": reason}],
        },
        reason=reason,
    )


def _chosen(args: Mapping[str, Any]) -> str | None:
    """The closed input once more, whoever calls; nothing sent is repeated.

    No field at all is the country. A supplied null is not an absent field.
    """
    occupation = args.get("occupation")
    if set(args) - {"occupation"} or (
        "occupation" in args
        and not (type(occupation) is str and occupation in OCCUPATIONS)
    ):
        raise ArgumentError("INVALID_ARGUMENT")
    return occupation


def _rows(store: ReleaseStore, code: str) -> list[dict[str, Any]]:
    """The rows of one published table of pay. The store is asked for that
    table code alone, and no other row is kept: the published tables of pay
    differ and are never mixed (MTH-22)."""
    return [
        row
        for row in _read(
            store, "sector_facts_wages", table_code=code, periods=list(YEARS)
        )
        if row["table_code"] == code
    ]


def _own_chain(
    store: ReleaseStore, rows: list[dict[str, Any]]
) -> tuple[_Chain | None, str | None]:
    """The checked chain of the table and the one source of the rows read.

    The table has several sources, and this card reads one publication only:
    every row read must carry `ROW_SOURCE`, and the whole checked chain of the
    table must name it. Rows of the other source, of two sources or of an
    unknown one have no chain of their own: every entry is withheld.
    """
    chained = _chain_or_withhold(store, TABLE)
    if chained is None or not _under(chained, rows, ROW_SOURCE):
        return None, None
    return chained, ROW_SOURCE


def _under(chained: _Chain, rows: list[dict[str, Any]], source: str) -> bool:
    """Whether every row read carries this one source and the chain names it."""
    return {str(row["source_id"]) for row in rows} == {source} and source in {
        str(line["source_id"]) for line in chained[1]
    }


def _other_entries(
    store: ReleaseStore,
    chained: _Chain | None,
    totals: Mapping[str, _Outcome],
    shown: set[str],
) -> tuple[list[dict[str, object]], list[Fact]]:
    """One entry for each year of the country entries: the mean of the other
    published table, or the reason for none, with the facts of the means.

    `totals` is the country's outcome of each year and `shown` the years whose
    country figure is in the answer: beside a withheld total no mean stands.
    A fault of this table stops its own year and touches nothing else.
    """
    rows = _rows(store, OTHER_TABLE_CODE)
    entries: list[dict[str, object]] = []
    facts: list[Fact] = []
    for year, total in totals.items():
        own = [row for row in rows if str(row["period"]) == year]
        outcome = _other_year(own, total)
        fact = None
        if (
            not isinstance(outcome, str)
            and chained is not None
            and year in shown
            and _under(chained, own, OTHER_SOURCE)
        ):
            fact = _fact(
                store,
                chained,
                year,
                (OTHER_TABLE_CODE, ALL_ACTIVITIES),
                (PAY_METRIC, "qar_per_month", whole_riyal(outcome[1])),
            )
        entry: dict[str, object] = {
            "kind": "other_table",
            "table": OTHER_TABLE_CODE,
            "period": year,
        }
        if fact is None:
            reason = outcome if isinstance(outcome, str) else "chain_refused"
            entries.append({**entry, "status": "NO_DATA", "reason_key": reason})
            continue
        facts.append(fact)
        entries.append({**entry, "status": "OK", "fact_id": fact.fact_id})
    return entries, facts


def _lines(
    by_year: Mapping[str, tuple[_Outcome, dict[str, _Outcome]]], chosen: str | None
) -> tuple[str | None, list[_Line]]:
    """The newest complete year and every line of the answer, in its order."""
    complete = [y for y, (country, _) in by_year.items() if country != INCOMPLETE]
    newest = complete[-1] if complete else None
    lines: list[_Line] = [
        ("country", None, year, country) for year, (country, _) in by_year.items()
    ]
    if newest is not None:
        groups = by_year[newest][1]
        means = {k: v[1] for k, v in groups.items() if not isinstance(v, str)}
        ordered = (*pay_order(means), *sorted(k for k in groups if k not in means))
        lines.extend(("occupation", key, newest, groups[key]) for key in ordered)
    if chosen is not None:
        lines.extend(
            ("occupation_year", chosen, year, groups[chosen])
            for year, (_, groups) in by_year.items()
        )
    return newest, lines


def run_pay(store: ReleaseStore, args: Mapping[str, Any]) -> PublicResult:
    chosen = _chosen(args)
    if TABLE not in _held(store):
        return _missing(TOOL, store)
    rows = _rows(store, TABLE_CODE)
    try:
        cells = _cells(rows)
    except _FormUnknown:
        return _closed(store, chosen, "table_form_unknown")
    chained, own = _own_chain(store, rows)
    if not cells:
        return _closed(store, chosen, "missing_input")
    by_year = {y: _year(cells[y]) for y in sorted(cells)}
    newest, lines = _lines(by_year, chosen)
    # One scale for the whole answer: it ends at the largest mean of its lines.
    end = scale_end(v[1] for _, _, _, v in lines if not isinstance(v, str))
    facts: dict[str, Fact] = {}
    bindings: dict[str, dict[str, str]] = {}
    entries: list[dict[str, object]] = []
    for kind, key, year, outcome in lines:
        entry: dict[str, object] = {"kind": kind}
        if key is not None:
            entry["occupation"] = key
        entry["period"] = year
        group = key or ALL_OCCUPATIONS
        pair = (
            None
            if isinstance(outcome, str) or chained is None
            else _facts(store, chained, year, group, outcome)
        )
        if isinstance(outcome, str) or pair is None:
            reason = outcome if isinstance(outcome, str) else "chain_refused"
            entries.append({**entry, "status": "NO_DATA", "reason_key": reason})
            continue
        for fact in pair:
            facts[fact.fact_id] = fact
            bindings[fact.fact_id] = {
                "table_code": TABLE_CODE,
                "breakdown_key": group,
                "period": year,
            }
        entries.append(
            {
                **entry,
                "status": "OK",
                "fact_id": pair[0].fact_id,
                "exact_fact_id": pair[1].fact_id,
                "bar": pay_bar(outcome[1], end),
            }
        )
    # The other table comes after every entry of the card and alters none.
    other_entries, other_facts = _other_entries(
        store,
        chained,
        {year: country for year, (country, _) in by_year.items()},
        {str(e["period"]) for e in entries if (e["kind"], e["status"]) == SHOWN},
    )
    for fact in other_facts:
        facts[fact.fact_id] = fact
        bindings[fact.fact_id] = {
            "table_code": OTHER_TABLE_CODE,
            "breakdown_key": ALL_ACTIVITIES,
            "period": str(fact.period),
        }
    entries.extend(other_entries)
    return PayResult(
        TOOL,
        "OK" if facts else "NO_DATA",
        store.release_id,
        payload={
            "table": TABLE_CODE,
            "period": newest,
            "occupation": chosen,
            "entries": entries,
        },
        facts=tuple(facts.values()),
        reason=None
        if facts
        else next((str(e["reason_key"]) for e in entries), "missing_input"),
        source_id=own,
        other_source_id=OTHER_SOURCE if other_facts else None,
        bindings=bindings,
    )


def _facts(
    store: ReleaseStore,
    chained: _Chain,
    period: str,
    group: str,
    outcome: tuple[int, Fraction],
) -> tuple[Fact, Fact] | None:
    """The mean pay and the workers behind it, or None without a whole chain."""
    workers, mean = outcome
    table = (TABLE_CODE, group)
    pay = _fact(
        store, chained, period, table, (PAY_METRIC, "qar_per_month", whole_riyal(mean))
    )
    count = _fact(store, chained, period, table, (WORKERS_METRIC, "count", workers))
    return None if pay is None or count is None else (pay, count)


def _fact(
    store: ReleaseStore,
    chained: _Chain,
    period: str,
    table: tuple[str, str],
    figure: tuple[str, str, int],
) -> Fact | None:
    """One national fact of a published table of pay: its table code and group,
    then its metric, unit and value. None without a whole chain."""
    lineage_ref, lines, sources = chained
    metric, unit, value = figure
    return build_published(
        value=value,
        unit=unit,
        metric_key=metric,
        period=period,
        geography={"kind": "national"},
        release_id=store.release_id,
        lineage_ref=lineage_ref,
        lineage_rows=lines,
        source_rows=sources,
        qualifiers={"table_code": table[0], "breakdown_key": table[1]},
        caveat_keys=("calculated", "named_table"),
    )


def own_binding(
    fact: Fact, metric: str, qualifiers: Mapping[str, str], source: str
) -> bool:
    """Whether a binding is the one of this fact and of no other.

    Exactly the table, the group and the period. The closed pairing decides:
    the table code is one of the two published tables, `source` is the one
    publication of that code, the group and the metric are among those of that
    code, the period is the fact's own; and the identity that DAT-93 gives
    them is the identity of the fact. A fact of one publication under the
    source, the table code or the group of the other is refused.
    """
    code = qualifiers.get("table_code", "")
    group = qualifiers.get("breakdown_key", "")
    own, groups, metrics = _PUBLICATIONS.get(code, ("", frozenset(), frozenset()))
    if (
        set(qualifiers) != _QUALIFIERS
        or source != own
        or group not in groups
        or metric not in metrics
        or qualifiers.get("period") != fact.period
    ):
        return False
    try:
        identity = fact_id(
            release_id=fact.release_id,
            metric_key=metric,
            geography=fact.geography,
            period=fact.period,
            qualifiers={"table_code": code, "breakdown_key": group},
        )
    except ValueError:
        return False
    return identity == fact.fact_id


def pay_bindings(result: PublicResult) -> list[tuple[Fact, dict[str, object]]]:
    """Each fact of an answer with its metric, its qualifiers and the one source
    of the rows of its table code; an answer that does not name them, or a fact
    in a unit that is not one of the two of this card, is refused."""
    sources = {
        TABLE_CODE: getattr(result, "source_id", None),
        OTHER_TABLE_CODE: getattr(result, "other_source_id", None),
    }
    bound = getattr(result, "bindings", {})
    out: list[tuple[Fact, dict[str, object]]] = []
    for fact in result.facts:
        qualifiers = bound.get(fact.fact_id)
        metric = _METRIC_OF_UNIT.get(fact.unit)
        own = sources.get((qualifiers or {}).get("table_code", ""))
        if own is None or qualifiers is None or metric is None:
            raise ValueError("chain_refused")
        out.append(
            (
                fact,
                {
                    "metricKey": metric,
                    "qualifiers": dict(qualifiers),
                    "rowSourceId": own,
                },
            )
        )
    return out
