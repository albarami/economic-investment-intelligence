"""Backward monthly employment spells from the December stock.

A mover keeps the occupation group, a new job copies a December job of the
same company, and a month is drawn again when its placement cannot close.
"""

from __future__ import annotations

from collections import Counter, deque
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from typing import Any

from eii_custodian.worldgen.calibration.values import WorkerGroups
from eii_custodian.worldgen.employment.constants import (
    FIRST_GENERATED_MONTH,
    HALVING_DIVISOR,
    JANUARY_WINDOW_GROWTH,
    MONTH_ATTEMPTS,
    MONTHS_PER_YEAR,
    STOCK_YEAR,
    WINDOW_MONTHS,
)
from eii_custodian.worldgen.employment.gender import (
    ABSENT_GENDER,
    PreparedGender,
    draw_gender,
)
from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.employment.inputs import FlowRates, WorldRefusal
from eii_custodian.worldgen.employment.stock import (
    DECEMBER_SPELL_COLUMNS,
    StockResult,
    _select_nationality_group,
    validate_stock,
    whole_number_weights,
)
from eii_custodian.worldgen.employment.streams import stream

SPELL_STREAMS = (
    "spell_starts",
    "spell_jobs",
    "spell_movers",
    "spell_nationality",
    "spell_gender",
)


@dataclass(frozen=True)
class Flow:
    month: int
    stock: int
    starts: int
    openings: int
    ends: int
    movers: int


@dataclass(frozen=True)
class FlowTable:
    flows: tuple[Flow, ...]
    added_in_december: int
    starts_above_rate: tuple[tuple[int, int], ...]


@dataclass(frozen=True, repr=False)
class CompanyMonths:
    legal_entity: str
    section: str | None
    first: int | None
    last: int | None
    registration_number: str

    def __repr__(self) -> str:
        return "CompanyMonths()"


@dataclass(frozen=True, repr=False)
class Spell:
    row: Mapping[str, str]
    place: str
    first: int
    last: int | None


@dataclass(frozen=True, repr=False)
class SpellWalk:
    spells: tuple[Spell, ...]
    flows: tuple[Flow, ...]
    state: Mapping[str, Any]
    companies_without_date: int
    added_in_december: int
    starts_above_rate: tuple[tuple[int, int], ...]
    months_drawn_again: int

    @property
    def january_start_unknown(self) -> bool:
        return True

    def __repr__(self) -> str:
        return "SpellWalk()"

    def __str__(self) -> str:
        return "SpellWalk()"


def _chain(
    january: int, openings: Mapping[int, int], rates: FlowRates
) -> tuple[list[int], list[int], list[int], tuple[tuple[int, int], ...]]:
    stocks = [0] * (WINDOW_MONTHS + 1)
    starts = [0] * (WINDOW_MONTHS + 1)
    ends = [0] * (WINDOW_MONTHS + 1)
    excess = []
    stocks[1] = january
    for month in range(1, WINDOW_MONTHS):
        previous = stocks[max(month - 1, 1)]
        ends[month] = round(rates.leaver * previous)
        rate_starts = round(rates.joiner * stocks[month])
        opening = openings.get(month + 1, 0)
        starts[month + 1] = max(rate_starts, opening)
        if opening > rate_starts:
            excess.append((month + 1, opening - rate_starts))
        stocks[month + 1] = stocks[month] - ends[month] + starts[month + 1]
        if stocks[month + 1] < 0:
            raise WorldRefusal("stock_below_zero")
    return stocks, starts, ends, tuple(excess)


def _january_search_limit(size: int, leaver: Fraction) -> int:
    """Largest January that can still end at or below the December stock.

    Each stock is at most January plus every start, so each of the 23 months
    ends at most the leaver rate times that sum, plus one half.
    December is then at least (1 - 23 l) January minus 23/2, so a January
    above (December + 23/2) / (1 - 23 l) ends above the December stock.
    """
    steps = WINDOW_MONTHS - 1
    bound = (Fraction(size) + Fraction(steps, HALVING_DIVISOR)) / (1 - steps * leaver)
    return bound.numerator // bound.denominator


def _interval_december(
    low: int, high: int, openings: Mapping[int, int], rates: FlowRates
) -> tuple[int, int] | None:
    """Least and greatest December of the month rule over January low..high."""
    stocks_low = [0] * (WINDOW_MONTHS + 1)
    stocks_high = [0] * (WINDOW_MONTHS + 1)
    stocks_low[1] = low
    stocks_high[1] = high
    for month in range(1, WINDOW_MONTHS):
        previous_low = stocks_low[max(month - 1, 1)]
        previous_high = stocks_high[max(month - 1, 1)]
        ends_low = round(rates.leaver * previous_low)
        ends_high = round(rates.leaver * previous_high)
        starts_low = max(
            round(rates.joiner * stocks_low[month]), openings.get(month + 1, 0)
        )
        starts_high = max(
            round(rates.joiner * stocks_high[month]), openings.get(month + 1, 0)
        )
        stocks_low[month + 1] = stocks_low[month] - ends_high + starts_low
        stocks_high[month + 1] = stocks_high[month] - ends_low + starts_high
        if stocks_high[month + 1] < 0:
            return None
        if stocks_low[month + 1] < 0:
            stocks_low[month + 1] = 0
    return stocks_low[WINDOW_MONTHS], stocks_high[WINDOW_MONTHS]


def _window_unfit(
    low: int, high: int, size: int, openings: Mapping[int, int], rates: FlowRates
) -> int | None:
    """None: every January in low..high ends above size. -1: one ends at or below it.

    Any other answer is the first January that the month rule refuses.
    """
    for january in range(low, high + 1):
        try:
            if _chain(january, openings, rates)[0][WINDOW_MONTHS] <= size:
                return -1
        except WorldRefusal:
            return january
    return None


def _high_leaver_limit(size: int, openings: Mapping[int, int], rates: FlowRates) -> int:
    """A January end when 23 times the leaver rate is not below 1.

    The bound of `_january_search_limit` needs a leaver rate below 1 in 23, which
    every rate of document 05 is. Above it no bound is proved: this walks each
    January and ends after two windows, each about twice as wide as the one
    before, in which every December ends above the stock. A January beyond them
    that fits again would not be seen.
    """
    limit = max(1, size)
    while True:
        wider = limit * JANUARY_WINDOW_GROWTH
        widest = wider * JANUARY_WINDOW_GROWTH
        first = _window_unfit(limit, wider, size, openings, rates)
        if first is not None and first >= 0:
            return first
        if first is None:
            second = _window_unfit(wider + 1, widest, size, openings, rates)
            if second is not None and second >= 0:
                return second
            if second is None:
                return widest
        limit = wider


def _choose_january(size: int, openings: Mapping[int, int], rates: FlowRates) -> int:
    """January whose months end at the largest December not above size.

    Among several January stocks with that same December, the largest is taken.
    """
    steps = WINDOW_MONTHS - 1
    if steps * rates.leaver < 1:
        limit = _january_search_limit(size, rates.leaver)
    else:
        limit = _high_leaver_limit(size, openings, rates)
    best_end = -1
    best_january = 0
    pending = [(0, limit)]
    while pending:
        low, high = pending.pop()
        bounds = _interval_december(low, high, openings, rates)
        if bounds is None:
            if low == high:
                _chain(low, openings, rates)
            else:
                middle = (low + high) // HALVING_DIVISOR
                pending.append((low, middle))
                pending.append((middle + 1, high))
            continue
        ended_low, ended_high = bounds
        if ended_low > size:
            # The interval underestimates December, so every January in the
            # range ends above the December stock and none of them can fit.
            continue
        if best_end >= 0 and ended_high < best_end:
            # The interval overestimates December, so every January in the
            # range ends below the best December already found and cannot
            # reduce the number added, nor tie it.
            continue
        if low == high:
            ended = _chain(low, openings, rates)[0][WINDOW_MONTHS]
            if ended <= size and (
                ended > best_end or (ended == best_end and low >= best_january)
            ):
                best_end = ended
                best_january = low
            continue
        middle = (low + high) // HALVING_DIVISOR
        pending.append((low, middle))
        pending.append((middle + 1, high))
    return best_january


def flow_table(size: int, openings: Mapping[int, int], rates: FlowRates) -> FlowTable:
    low_chain = _chain(0, openings, rates)
    if low_chain[0][WINDOW_MONTHS] > size:
        raise WorldRefusal("january_size")
    if size:
        _chain(max(1, size), openings, rates)
    january = _choose_january(size, openings, rates)
    stocks, starts, ends, excess = _chain(january, openings, rates)
    added = size - stocks[WINDOW_MONTHS]
    starts[WINDOW_MONTHS] += added
    stocks[WINDOW_MONTHS] = size
    movers = [0] * (WINDOW_MONTHS + 1)
    for month in range(1, WINDOW_MONTHS):
        movers[month] = round(rates.mover_share * ends[month])
        if movers[month] > starts[month + 1]:
            raise WorldRefusal("movers_above_joiners")
    flows = tuple(
        Flow(
            month,
            stocks[month],
            starts[month],
            openings.get(month, 0),
            ends[month],
            movers[month],
        )
        for month in range(1, WINDOW_MONTHS + 1)
    )
    return FlowTable(flows, added, excess)


@dataclass(slots=True, repr=False)
class _Current:
    row: dict[str, str]
    place: str
    last: int | None


@dataclass(frozen=True, slots=True)
class _Attempt:
    stay: tuple[int, ...]
    starters: list[int]
    ended: list[int]
    moves: list[tuple[int, int]]
    free: set[int]


def _stands_all_months(company: CompanyMonths) -> bool:
    return (company.first is None or company.first <= 1) and (
        company.last is None or company.last >= WINDOW_MONTHS
    )


def _draw_month(
    month: int,
    current: list[_Current],
    companies: Mapping[str, CompanyMonths],
    flow: Flow,
    next_flow: Flow,
    starts_rng: Any,
    jobs_rng: Any,
    movers_rng: Any,
) -> _Attempt | None:
    opening = [
        index
        for index, job in enumerate(current)
        if companies[job.row["establishment_id"]].first == month + 1
    ]
    opening_set = set(opening)
    rest = [index for index in range(len(current)) if index not in opening_set]
    needed = next_flow.starts - len(opening)
    if needed < 0 or needed > len(rest):
        return None
    drawn = starts_rng.sample(rest, needed)
    drawn_set = set(drawn)
    stay = tuple(index for index in rest if index not in drawn_set)
    if flow.ends < len(drawn):
        remaining = Counter(current[index].row["establishment_id"] for index in stay)
        registered = [
            index
            for index in drawn
            if (companies[current[index].row["establishment_id"]].first or 0)
            >= FIRST_GENERATED_MONTH
        ]
        protected = []
        seen = set(registered)
        protected_companies = set()
        for index in drawn:
            company = current[index].row["establishment_id"]
            if (
                index not in seen
                and not remaining[company]
                and company not in protected_companies
            ):
                protected.append(index)
                seen.add(index)
                protected_companies.add(company)
        ordered = (
            registered + protected + [index for index in drawn if index not in seen]
        )
        ended = ordered[: flow.ends]
    else:
        pool = [
            index
            for index in stay
            if _stands_all_months(companies[current[index].row["establishment_id"]])
        ]
        copies = flow.ends - len(drawn)
        if copies > len(pool):
            return None
        ended = drawn + jobs_rng.sample(pool, copies)
    have = Counter(job.row["establishment_id"] for job in current)
    now = Counter(current[index].row["establishment_id"] for index in stay)
    now.update(current[index].row["establishment_id"] for index in ended)
    for company, count in have.items():
        bounds = companies[company]
        first = max(bounds.first or 1, 1)
        if first <= month and not now[company]:
            return None
        if FIRST_GENERATED_MONTH <= first <= month and now[company] != count:
            return None
    starters = opening + drawn
    movers_rng.shuffle(starters)
    buckets: dict[str, dict[str, deque[int]]] = {}
    for index in ended:
        job = current[index]
        legal = companies[job.row["establishment_id"]].legal_entity
        buckets.setdefault(job.row["occupation_group"], {}).setdefault(
            legal, deque()
        ).append(index)
    free = set(ended)
    moves: list[tuple[int, int]] = []
    for starter in starters:
        if len(moves) == flow.movers:
            break
        job = current[starter]
        legal = companies[job.row["establishment_id"]].legal_entity
        bucket = buckets.get(job.row["occupation_group"], {})
        other = next((candidate for candidate in bucket if candidate != legal), None)
        if other is None:
            continue
        target = bucket[other].popleft()
        if not bucket[other]:
            del bucket[other]
        free.remove(target)
        moves.append((starter, target))
    if len(moves) != flow.movers:
        return None
    return _Attempt(stay, starters, ended, moves, free)


def derive_spells(
    december: StockResult,
    companies: Mapping[str, CompanyMonths],
    rates: FlowRates,
    groups: WorkerGroups,
    *,
    seed: str,
    gender: PreparedGender = ABSENT_GENDER,
) -> SpellWalk:
    if december.sidecar["gender"]["status"] != gender.status:
        raise WorldRefusal("GENDER_COVERAGE_MISMATCH")
    if any(
        company.last is not None and 1 <= company.last < WINDOW_MONTHS
        for company in companies.values()
    ):
        raise WorldRefusal("closing_company")
    openings: Counter[int] = Counter()
    for row in december.stock:
        first = companies[row["establishment_id"]].first
        if first is not None and first >= FIRST_GENERATED_MONTH:
            openings[first] += 1
    table = flow_table(len(december.stock), openings, rates)
    starts_rng = stream(seed, "spell_starts")
    jobs_rng = stream(seed, "spell_jobs")
    movers_rng = stream(seed, "spell_movers")
    nationality_rng = stream(seed, "spell_nationality")
    gender_rng = stream(seed, "spell_gender")
    sequence = IdentifierSequence(
        seed, "P", dict(december.sidecar["continuation"]["P"])
    )
    integer_weights = whole_number_weights(groups.weights)
    current = [_Current(dict(row), row["person_id"], None) for row in december.stock]
    completed: list[Spell] = []
    redrawn = 0
    for month in range(WINDOW_MONTHS - 1, 0, -1):
        flow = table.flows[month - 1]
        for _attempt in range(MONTH_ATTEMPTS):
            drawn = _draw_month(
                month,
                current,
                companies,
                flow,
                table.flows[month],
                starts_rng,
                jobs_rng,
                movers_rng,
            )
            if drawn is not None:
                break
        else:
            raise WorldRefusal("month_unplaced")
        redrawn += _attempt
        for index in drawn.starters:
            job = current[index]
            completed.append(Spell(job.row, job.place, month + 1, job.last))
        moved = {target: starter for starter, target in drawn.moves}
        next_current = [current[index] for index in drawn.stay]
        for target in drawn.ended:
            original = current[target]
            row = dict(original.row)
            if target in moved:
                row["gender"] = current[moved[target]].row["gender"]
                row["person_id"] = current[moved[target]].row["person_id"]
                row["nationality_group"] = current[moved[target]].row[
                    "nationality_group"
                ]
            else:
                row["person_id"] = sequence.next()
                row["gender"] = draw_gender(
                    gender,
                    row["occupation_group"],
                    companies[row["establishment_id"]].section or "",
                    gender_rng,
                )
                draw = nationality_rng.randrange(sum(integer_weights))
                row["nationality_group"] = _select_nationality_group(
                    groups.keys, integer_weights, draw
                )
            next_current.append(_Current(row, original.place, month))
        current = next_current
    completed.extend(Spell(job.row, job.place, 1, job.last) for job in current)
    ordered = tuple(
        sorted(
            completed,
            key=lambda spell: (
                spell.row["person_id"],
                spell.first,
                spell.row["establishment_id"],
                spell.place,
            ),
        )
    )
    walk = SpellWalk(
        ordered,
        table.flows,
        sequence.state(),
        sum(company.first is None for company in companies.values()),
        table.added_in_december,
        table.starts_above_rate,
        redrawn,
    )
    check_spells(walk, december, companies, gender=gender)
    return walk


def company_months(
    registers: Any, identifiers: Mapping[str, tuple[str, str]]
) -> dict[str, CompanyMonths]:
    result = {}
    for row in registers.rows:
        key = row.source + ":" + row.key
        establishment, legal = identifiers[key]
        first = None
        if row.registration_issue_date:
            issued = date.fromisoformat(row.registration_issue_date)
            first = (issued.year - (STOCK_YEAR - 1)) * MONTHS_PER_YEAR + issued.month
        result[establishment] = CompanyMonths(legal, row.section, first, None, row.key)
    return result


def check_spells(
    walk: SpellWalk,
    december: StockResult,
    companies: Mapping[str, CompanyMonths],
    *,
    gender: PreparedGender = ABSENT_GENDER,
) -> None:
    months: list[list[Mapping[str, str]]] = [[] for _ in range(WINDOW_MONTHS)]
    company_counts: dict[str, Counter[int]] = {}
    person_gender: dict[str, str] = {}
    for spell in walk.spells:
        person = spell.row["person_id"]
        value = spell.row["gender"]
        if person_gender.setdefault(person, value) != value:
            raise WorldRefusal("GENDER_COVERAGE_MISMATCH")
        company = spell.row["establishment_id"]
        bounds = companies[company]
        end = spell.last or WINDOW_MONTHS
        if spell.first < max(bounds.first or 1, 1):
            raise WorldRefusal("spell_before_registration")
        if bounds.last is not None and end > bounds.last:
            raise WorldRefusal("spell_after_cancellation")
        counts = company_counts.setdefault(company, Counter())
        for month in range(spell.first, end + 1):
            months[month - 1].append(spell.row)
            counts[month] += 1
    for company, counts in company_counts.items():
        bounds = companies[company]
        for month in range(
            max(bounds.first or 1, 1), (bounds.last or WINDOW_MONTHS) + 1
        ):
            if not counts[month]:
                raise WorldRefusal("generated_company_month")

    def order(row: Mapping[str, str]) -> tuple[str, ...]:
        return tuple(row[key] for key in DECEMBER_SPELL_COLUMNS)

    if tuple(sorted(months[-1], key=order)) != tuple(sorted(december.stock, key=order)):
        raise WorldRefusal("december_moved")
    register_keys = {
        establishment: company.registration_number
        for establishment, company in companies.items()
    }
    for rows in months:
        validate_stock(
            tuple(rows),
            register_keys,
            gender_status=gender.status,
            gender_declaration=gender.declaration,
        )
    _check_accounts(walk, [len(rows) for rows in months])


def _check_accounts(walk: SpellWalk, stocks: list[int]) -> None:
    """Each month's rows, starts, ends and movers are the counts of the walk.

    A person's later spell starts in the month after the earlier one ends.
    """
    starts: Counter[int] = Counter()
    ends: Counter[int] = Counter()
    movers: Counter[int] = Counter()
    ended: dict[str, int] = {}
    for spell in sorted(walk.spells, key=lambda spell: spell.first):
        person = spell.row["person_id"]
        end = spell.last or WINDOW_MONTHS
        if person in ended:
            if spell.first != ended[person] + 1:
                raise WorldRefusal("person_months")
            movers[ended[person]] += 1
        ended[person] = end
        starts[spell.first] += 1
        ends[end] += spell.last is not None
    if tuple(flow.month for flow in walk.flows) != tuple(range(1, WINDOW_MONTHS + 1)):
        raise WorldRefusal("month_account")
    for flow, stock in zip(walk.flows, stocks, strict=True):
        begun = starts[flow.month] if flow.month > 1 else flow.starts
        found = (stock, begun, ends[flow.month], movers[flow.month])
        if found != (flow.stock, flow.starts, flow.ends, flow.movers):
            raise WorldRefusal("month_account")
