"""Family-home slots and within-group wage sorting on invented inputs."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction

from eii_custodian.worldgen.calibration.fit import (
    PASS,
    CalibrationFitError,
    corr_cmp,
    f15_check,
)
from eii_custodian.worldgen.employment.allocation import controlled_round
from eii_custodian.worldgen.employment.constants import FIT_PAIR
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.streams import stream
from eii_custodian.worldgen.population_weights import SOURCE, BaseWeight, BaseWeights
from eii_custodian.worldgen.residence.classes import HousingClass
from eii_custodian.worldgen.residence.margins import Capacities, _spread
from eii_custodian.worldgen.residence.parameters import HomesParameters
from eii_custodian.worldgen.residence.public import Occupations, Prices

Moments = tuple[Fraction, Fraction, Fraction]
CLASSES = frozenset({"family_housing", "labour_accommodation", "unknown"})
# Decision 0243 item 2: the one price selection that the sorting may read.
PRICE_SELECTION = ("2025", "residential")


@dataclass(frozen=True)
class Slot:
    zone: str
    occupation_group: str
    cell: int = field(repr=False)


@dataclass(frozen=True)
class Home:
    person_id: str = field(repr=False)
    cell: int = field(repr=False)


@dataclass(frozen=True)
class SortReport:
    pair_count: int
    unknown_count: int
    without_reference_count: int
    without_district_count: int
    without_median_count: int


@dataclass(frozen=True)
class SortedHomes:
    homes: tuple[Home, ...] = field(repr=False)
    report: SortReport


@dataclass(frozen=True)
class _Pair:
    person_id: str = field(repr=False)
    group: str
    slot: Slot = field(repr=False)
    wage: Fraction = field(repr=False)
    price: Fraction = field(repr=False)


def _own[K, V](handed: Mapping[K, V], reason: str) -> dict[K, V]:
    """A copy of its own, so that what is checked is also what is used.

    A mapping that cannot be read is refused by code, outside the handler: its
    own error can hold the key of a person.
    """
    try:
        return dict(handed)
    except (KeyError, TypeError, ValueError):
        pass
    raise WorldRefusal(reason)


def _class_map(
    rows: tuple[HousingClass, ...], person_groups: Mapping[str, str]
) -> dict[str, str]:
    people: dict[str, str] = {}
    for row in rows:
        if row.person_id in people:
            raise WorldRefusal("homes_person_set")
        people[row.person_id] = row.housing_class
    if people.keys() != person_groups.keys():
        raise WorldRefusal("homes_person_set")
    if not CLASSES.issuperset(people.values()):
        raise WorldRefusal("homes_class_infeasible")
    return people


def _check_weights(rows: tuple[BaseWeight, ...]) -> None:
    """Refuse a handed weight before a conversion could repeat it in a text."""
    if any(
        type(row.cell) is not int
        or not isinstance(row.weight, Decimal)
        or not row.weight.is_finite()
        or row.weight < 0
        for row in rows
    ):
        raise WorldRefusal("homes_weights_shape")
    if len({row.cell for row in rows}) != len(rows):
        raise WorldRefusal("homes_weights_shape")


def _occupation_counts(
    occupations: Occupations, zones: Sequence[str], groups: Sequence[str]
) -> dict[str, dict[str, int]]:
    """Each count read once: absent or empty is nought, no other text or number."""
    handed = _own(occupations.counts, "homes_occupation_shape")
    result: dict[str, dict[str, int]] = {}
    for zone in zones:
        row = _own(handed.get(zone, {}), "homes_occupation_shape")
        result[zone] = {}
        for group in groups:
            count = row.get(group)
            if count is None:
                count = 0
            if type(count) is not int or count < 0:
                raise WorldRefusal("homes_occupation_shape")
            result[zone][group] = count
    return result


def _check_sorting_inputs(
    selection: tuple[str, str],
    medians: Mapping[str, Decimal],
    pay_reference: Mapping[str, Fraction],
) -> None:
    """Refuse another price selection, and a value that is no number, by code only."""
    if selection != PRICE_SELECTION or any(
        not isinstance(median, Decimal) or not median.is_finite() or median <= 0
        for median in medians.values()
    ):
        raise WorldRefusal("homes_prices_shape")
    if any(not isinstance(pay, Fraction) for pay in pay_reference.values()):
        raise WorldRefusal("homes_pay_shape")


def family_slots(
    classes: Iterable[HousingClass],
    person_groups: Mapping[str, str],
    labour_zones: Mapping[str, str],
    occupations: Occupations,
    zone_municipalities: Mapping[str, str],
    capacities: Capacities,
    base_weights: BaseWeights,
    parameters: HomesParameters,
    seed: str,
) -> tuple[Slot, ...]:
    """Fix group, zone, municipal and cell totals before any person is sorted."""
    class_rows, weight_rows = tuple(classes), tuple(base_weights.rows)
    person_groups = _own(person_groups, "homes_person_set")
    labour_zones = _own(labour_zones, "homes_person_set")
    zone_municipalities = _own(zone_municipalities, "homes_family_margin")
    family_capacity = {
        municipality: _own(row, "homes_family_margin").get("family_housing")
        for municipality, row in _own(capacities, "homes_family_margin").items()
    }
    zones = sorted(zone_municipalities)
    groups = sorted(set(person_groups.values()))
    occupation_counts = _occupation_counts(occupations, zones, groups)

    kinds = _class_map(class_rows, person_groups)
    labour = {
        person for person, kind in kinds.items() if kind == "labour_accommodation"
    }
    if labour_zones.keys() != labour or not zone_municipalities.keys() >= set(
        labour_zones.values()
    ):
        raise WorldRefusal("homes_person_set")
    if (
        parameters.within_zone_weight_source != "agesex_collapsed"
        or base_weights.provenance.source_id != SOURCE
    ):
        raise WorldRefusal("homes_grid_source")
    _check_weights(weight_rows)

    totals = Counter(person_groups.values())
    family = Counter(
        person_groups[person]
        for person, kind in kinds.items()
        if kind in {"family_housing", "unknown"}
    )
    labour_counts = Counter(
        (person_groups[person], zone) for person, zone in labour_zones.items()
    )
    matrix: list[tuple[Fraction, ...]] = []
    for group in groups:
        weights = {zone: Fraction(occupation_counts[zone][group]) for zone in zones}
        denominator = sum(weights.values(), Fraction(0))
        if family[group] and not denominator:
            raise WorldRefusal("homes_occupation_weight_zero")
        raw = {
            zone: max(
                Fraction(0),
                Fraction(totals[group]) * weights[zone] / denominator
                - labour_counts[group, zone],
            )
            if denominator
            else Fraction(0)
            for zone in zones
        }
        raw_total = sum(raw.values(), Fraction(0))
        matrix.append(
            tuple(
                raw[zone] * family[group] / raw_total if raw_total else Fraction(0)
                for zone in zones
            )
        )

    column_sums = {
        zone: sum((matrix[index][column] for index in range(len(groups))), Fraction(0))
        for column, zone in enumerate(zones)
    }
    zone_totals = _spread(sum(family.values()), column_sums)
    rounded = controlled_round(
        tuple(matrix),
        tuple(family[group] for group in groups),
        tuple(zone_totals[zone] for zone in zones),
    )
    municipal = Counter(
        {
            municipality: sum(
                rounded[group_index][zone_index]
                for group_index in range(len(groups))
                for zone_index, zone in enumerate(zones)
                if zone_municipalities[zone] == municipality
            )
            for municipality in set(zone_municipalities.values())
        }
    )
    for municipality, count in municipal.items():
        limit = family_capacity.get(municipality)
        if type(limit) is not int or count > limit:
            raise WorldRefusal("homes_family_margin")

    slots: list[Slot] = []
    for zone_index, zone in enumerate(zones):
        count = zone_totals[zone]
        cell_weights = {
            str(row.cell): Fraction(row.weight)
            for row in sorted(weight_rows, key=lambda row: row.cell)
            if row.zone == zone
        }
        if count and not sum(cell_weights.values(), Fraction(0)):
            raise WorldRefusal("homes_zone_weight_zero")
        cell_counts = _spread(count, cell_weights)
        cells = [
            int(cell) for cell, number in cell_counts.items() for _ in range(number)
        ]
        stream(seed, f"homes.v1.slot:{zone}").shuffle(cells)
        cursor = 0
        for group_index, group in enumerate(groups):
            following = cursor + rounded[group_index][zone_index]
            slots.extend(Slot(zone, group, cell) for cell in cells[cursor:following])
            cursor = following
    return tuple(slots)


def _starting_assignments(
    slots: Iterable[Slot],
    kinds: Mapping[str, str],
    person_groups: Mapping[str, str],
    seed: str,
) -> dict[str, Slot]:
    expected = Counter(
        person_groups[person]
        for person, kind in kinds.items()
        if kind in {"family_housing", "unknown"}
    )
    by_group: dict[str, list[Slot]] = {group: [] for group in expected}
    for slot in slots:
        if slot.occupation_group not in expected:
            raise WorldRefusal("homes_person_set")
        by_group[slot.occupation_group].append(slot)
    if any(len(by_group[group]) != count for group, count in expected.items()):
        raise WorldRefusal("homes_person_set")
    assignments: dict[str, Slot] = {}
    for group in sorted(expected):
        people = sorted(
            person
            for person, kind in kinds.items()
            if kind in {"family_housing", "unknown"} and person_groups[person] == group
        )
        stream(seed, f"homes.v1.family:{group}").shuffle(people)
        group_slots = sorted(by_group[group], key=lambda slot: (slot.zone, slot.cell))
        for person, slot in zip(people, group_slots, strict=True):
            assignments[person] = slot
    return assignments


def _exchange(
    start: Mapping[str, Slot], ordered: Sequence[_Pair], count: int
) -> dict[str, Slot]:
    assignments = dict(start)
    selected = ordered[:count]
    for group in sorted({pair.group for pair in selected}):
        members = [pair for pair in selected if pair.group == group]
        by_wage = sorted(members, key=lambda pair: (pair.wage, pair.person_id))
        by_price = sorted(
            members,
            key=lambda pair: (pair.price, pair.slot.zone, pair.slot.cell),
        )
        for wage_pair, price_pair in zip(by_wage, by_price, strict=True):
            assignments[wage_pair.person_id] = price_pair.slot
    return assignments


def _values(
    pairs: Sequence[_Pair],
    assignments: Mapping[str, Slot],
    price_by_cell: Mapping[int, Fraction],
) -> tuple[list[Fraction], list[Fraction]]:
    ordered = sorted(pairs, key=lambda pair: pair.person_id)
    return (
        [pair.wage for pair in ordered],
        [price_by_cell[assignments[pair.person_id].cell] for pair in ordered],
    )


def sort_homes(
    slots: Iterable[Slot],
    classes: Iterable[HousingClass],
    person_groups: Mapping[str, str],
    pay_reference: Mapping[str, Fraction],
    cell_districts: Mapping[int, str | None],
    prices: Prices,
    parameters: HomesParameters,
    seed: str,
) -> SortedHomes:
    """Sort only eligible family pairs within their group, then apply F15."""
    # Handed sources end first: what they change on the way is copied after it.
    class_rows, materialized = tuple(classes), tuple(slots)
    person_groups = _own(person_groups, "homes_person_set")
    pay_reference = _own(pay_reference, "homes_pay_shape")
    cell_districts = _own(cell_districts, "homes_frame_cell")
    medians = _own(prices.calculated_median_price_per_m2, "homes_prices_shape")
    kinds = _class_map(class_rows, person_groups)
    _check_sorting_inputs((prices.period, prices.property_type), medians, pay_reference)
    if any(slot.cell not in cell_districts for slot in materialized):
        raise WorldRefusal("homes_frame_cell")
    start = _starting_assignments(materialized, kinds, person_groups, seed)
    counts: Counter[str] = Counter()
    pairs: list[_Pair] = []
    price_by_cell: dict[int, Fraction] = {}
    for person, slot in sorted(start.items()):
        if kinds[person] == "unknown":
            counts["unknown_count"] += 1
            continue
        if person not in pay_reference:
            counts["without_reference_count"] += 1
            continue
        district = cell_districts[slot.cell]
        if district is None:
            counts["without_district_count"] += 1
            continue
        median = medians.get(district)
        if median is None:
            counts["without_median_count"] += 1
            continue
        price = Fraction(median)
        pairs.append(
            _Pair(person, person_groups[person], slot, pay_reference[person], price)
        )
        price_by_cell[slot.cell] = price
    counts["pair_count"] = len(pairs)
    report = SortReport(
        **{name: counts[name] for name in SortReport.__dataclass_fields__}
    )
    if not start:
        return SortedHomes((), report)

    ordered = sorted(pairs, key=lambda pair: pair.person_id)
    stream(seed, "homes.v1.sort").shuffle(ordered)

    def evaluate(count: int) -> Moments:
        return _integer_moments(
            *_values(pairs, _exchange(start, ordered, count), price_by_cell)
        )

    reached: Mapping[str, Slot] | None = None
    try:
        target = Fraction(parameters.wage_sorting)
        selected = _nearest_count(evaluate, len(ordered), target)
        assignments = _exchange(start, ordered, selected)
        wages, values = _values(pairs, assignments, price_by_cell)
        if f15_check(wages, values, target) == PASS:
            reached = assignments
    except (CalibrationFitError, ValueError, ZeroDivisionError):
        reached = None
    # Raised outside the handler, so that the refusal keeps no context.
    if reached is None:
        raise WorldRefusal("homes_sort_unreached")
    return SortedHomes(
        tuple(Home(person, reached[person].cell) for person in sorted(start)),
        report,
    )


def _doubled_ranks(values: Sequence[Fraction]) -> list[int]:
    order = sorted(range(len(values)), key=lambda index: values[index])
    ranks = [0] * len(values)
    index = 0
    while index < len(order):
        following = index
        while (
            following + 1 < len(order)
            and values[order[following + 1]] == values[order[index]]
        ):
            following += 1
        for position in range(index, following + 1):
            ranks[order[position]] = index + following + FIT_PAIR
        index = following + 1
    return ranks


def _integer_moments(wages: Sequence[Fraction], prices: Sequence[Fraction]) -> Moments:
    """Pearson moments of doubled mid-ranks, wholly in exact arithmetic."""
    if len(wages) != len(prices) or len(wages) < FIT_PAIR:
        raise CalibrationFitError("FIT_UNDEFINED")
    wage_ranks, price_ranks = _doubled_ranks(wages), _doubled_ranks(prices)
    wage_mean = Fraction(sum(wage_ranks), len(wage_ranks))
    price_mean = Fraction(sum(price_ranks), len(price_ranks))
    sxy = sum(
        (
            (wage - wage_mean) * (price - price_mean)
            for wage, price in zip(wage_ranks, price_ranks, strict=True)
        ),
        Fraction(0),
    )
    sxx = sum(((wage - wage_mean) ** FIT_PAIR for wage in wage_ranks), Fraction(0))
    syy = sum(((price - price_mean) ** FIT_PAIR for price in price_ranks), Fraction(0))
    return sxy, sxx, syy


def _radical_sum_sign(a: Fraction, p: Fraction, b: Fraction, q: Fraction) -> int:
    """Sign of b*sqrt(p) + a*sqrt(q), using exact arithmetic only."""
    if a >= 0 and b >= 0:
        return int(a > 0 or b > 0)
    if a <= 0 and b <= 0:
        return -int(a < 0 or b < 0)
    lhs, rhs = b * b * p, a * a * q
    comparison = (lhs > rhs) - (lhs < rhs)
    return comparison if b >= 0 else -comparison


def _distance_cmp(below: Moments, above: Moments, target: Fraction) -> int:
    """Compare target-below with above-target without taking a square root."""
    a, p = below[0], below[1] * below[FIT_PAIR]
    b, q = above[0], above[1] * above[FIT_PAIR]
    left_sign = (target > 0) - (target < 0)
    right_sign = _radical_sum_sign(a, p, b, q)
    if left_sign >= 0 and right_sign < 0:
        return 1
    if left_sign < 0 and right_sign >= 0:
        return -1
    left = FIT_PAIR * FIT_PAIR * target * target * p * q - b * b * p - a * a * q
    right_squared = FIT_PAIR * FIT_PAIR * a * a * b * b * p * q
    right_negative = a * b < 0
    if left >= 0 and right_negative:
        comparison = 1
    elif left < 0 and not right_negative:
        comparison = -1
    else:
        comparison = (left * left > right_squared) - (left * left < right_squared)
        if left < 0 and right_negative:
            comparison = -comparison
    return comparison if left_sign >= 0 else -comparison


def _coefficient_cmp(left: Moments, right: Moments) -> int:
    a, p = left[0], left[1] * left[FIT_PAIR]
    b, q = right[0], right[1] * right[FIT_PAIR]
    if a >= 0 and b < 0:
        return 1
    if a < 0 and b >= 0:
        return -1
    lhs, rhs = a * a * q, b * b * p
    comparison = (lhs > rhs) - (lhs < rhs)
    return comparison if a >= 0 else -comparison


def _nearest_count(
    evaluate: Callable[[int], Moments], count: int, target: Fraction
) -> int:
    """Find the crossing by integer bisection, then compare its two neighbours."""
    if corr_cmp(*evaluate(0), target) >= 0:
        return 0
    low, high = 0, count
    while high - low > 1:
        middle = (low + high) // FIT_PAIR
        if corr_cmp(*evaluate(middle), target) >= 0:
            high = middle
        else:
            low = middle
    if corr_cmp(*evaluate(count), target) < 0:
        selected = count
    else:
        selected = (
            low if _distance_cmp(evaluate(low), evaluate(high), target) <= 0 else high
        )
    candidate = evaluate(selected)
    low, high = 0, selected
    while low < high:
        middle = (low + high) // FIT_PAIR
        if _coefficient_cmp(evaluate(middle), candidate) >= 0:
            high = middle
        else:
            low = middle + 1
    return low
