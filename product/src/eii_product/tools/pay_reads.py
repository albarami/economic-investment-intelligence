"""One closed card: national pay by group of occupations and by year.

Figures stay on facts. The published table splits every group in two; that
split is a grouping inside the calculation only and leaves this module in no
entry, qualifier, label or reason (MTH-24). A mean is the pay of the paid
workers of a group or of the country, never the pay of one person.
"""

from collections.abc import Mapping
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
# The table holds several published tables. This card reads this one alone.
TABLE_CODE = "wage_occ"
# The one publication that the rows of that table code come from, by the name
# the release registers it under. The other source of the table publishes pay
# by activity, and its means differ for the same year: no figure of this card
# may stand under it.
ROW_SOURCE = "wage_occ"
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
# The stored unit of each measure.
_MEASURES = {"paid_workers": "persons", "monthly_average_wage": "QAR"}
# The two cells of a group, by the labels that the table prints for them.
_SLOTS = {"females": 0, "female": 0, "males": 1, "male": 1}
_Cells = dict[tuple[str, int], dict[str, Decimal]]
# What a group or the country has in one year: workers and exact mean, or the
# reason for none.
_Outcome = tuple[int, Fraction] | str
INCOMPLETE = "period_incomplete"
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
    # The qualifiers of each fact, by its id: table, group and year.
    bindings: Mapping[str, Mapping[str, str]] = field(default_factory=dict)


class _FormUnknown(ValueError):
    """The stored table is not in the form this card knows."""


def _plain(label: str) -> str:
    return " ".join(label.split()).casefold()


_KEYS = {_plain(label): key for key, label in OCCUPATIONS.items()}


def _cell_of(breakdown_key: str) -> tuple[str, int]:
    """The group and the cell that one row names; an unknown label is refused."""
    names = [part.partition("=") for part in breakdown_key.split("&")]
    if [(name, sep) for name, sep, _ in names] != [
        ("gender", "="),
        ("occupation", "="),
    ]:
        raise _FormUnknown
    slot = _SLOTS.get(_plain(unquote(names[0][2])))
    key = _KEYS.get(_plain(unquote(names[1][2])))
    if slot is None or key is None:
        raise _FormUnknown
    return key, slot


def _cells(rows: list[dict[str, Any]]) -> dict[str, _Cells]:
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
            _cell_of(str(row["breakdown_key"])), {}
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
    if (
        chained is None
        or {str(row["source_id"]) for row in rows} != {ROW_SOURCE}
        or ROW_SOURCE not in {str(line["source_id"]) for line in chained[1]}
    ):
        return None, None
    return chained, ROW_SOURCE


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
    # The store is asked for this table code alone, and no other row is kept:
    # the published tables of pay differ and are never mixed (MTH-22).
    rows = [
        row
        for row in _read(
            store, "sector_facts_wages", table_code=TABLE_CODE, periods=list(YEARS)
        )
        if row["table_code"] == TABLE_CODE
    ]
    try:
        cells = _cells(rows)
    except _FormUnknown:
        return _closed(store, chosen, "table_form_unknown")
    chained, own = _own_chain(store, rows)
    if not cells:
        return _closed(store, chosen, "missing_input")
    newest, lines = _lines({y: _year(cells[y]) for y in sorted(cells)}, chosen)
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
    lineage_ref, lines, sources = chained
    workers, mean = outcome

    def fact(metric: str, unit: str, value: int) -> Fact | None:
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
            qualifiers={"table_code": TABLE_CODE, "breakdown_key": group},
            caveat_keys=("calculated", "named_table"),
        )

    pay = fact(PAY_METRIC, "qar_per_month", whole_riyal(mean))
    count = fact(WORKERS_METRIC, "count", workers)
    return None if pay is None or count is None else (pay, count)


def own_binding(fact: Fact, metric: str, qualifiers: Mapping[str, str]) -> bool:
    """Whether a binding is the one of this fact and of no other.

    Exactly the table, the group and the period: the table is the one this
    card reads, the group is one of its keys, the period is the fact's own; and
    the identity that DAT-93 gives them is the identity of the fact.
    """
    group = qualifiers.get("breakdown_key", "")
    if (
        set(qualifiers) != _QUALIFIERS
        or qualifiers.get("table_code") != TABLE_CODE
        or group not in (*OCCUPATIONS, ALL_OCCUPATIONS)
        or qualifiers.get("period") != fact.period
    ):
        return False
    try:
        identity = fact_id(
            release_id=fact.release_id,
            metric_key=metric,
            geography=fact.geography,
            period=fact.period,
            qualifiers={"table_code": TABLE_CODE, "breakdown_key": group},
        )
    except ValueError:
        return False
    return identity == fact.fact_id


def pay_bindings(result: PublicResult) -> list[tuple[Fact, dict[str, object]]]:
    """Each fact of an answer with its metric, its qualifiers and the one source
    of its rows; an answer that does not name them, or a fact in a unit that is
    not one of the two of this card, is refused."""
    own = getattr(result, "source_id", None)
    bound = getattr(result, "bindings", {})
    out: list[tuple[Fact, dict[str, object]]] = []
    for fact in result.facts:
        qualifiers = bound.get(fact.fact_id)
        metric = _METRIC_OF_UNIT.get(fact.unit)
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
