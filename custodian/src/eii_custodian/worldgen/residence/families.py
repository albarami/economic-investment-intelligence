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
from eii_custodian.worldgen.employment.constants import (
    FIT_PAIR,
    PAY_CENTS_LIMIT,
    PAY_CENTS_PER_QAR,
    PRICE_CENTS_LIMIT,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.streams import stream
from eii_custodian.worldgen.intake import (
    at_door,
    entries,
    exact,
    handed_rows,
    plain_mapping,
    plain_rows,
    text,
    whole,
)
from eii_custodian.worldgen.population_weights import SOURCE, BaseWeight, BaseWeights
from eii_custodian.worldgen.residence.classes import HousingClass
from eii_custodian.worldgen.residence.margins import Capacities, _spread
from eii_custodian.worldgen.residence.parameters import (
    GROUPS,
    HomesParameters,
    sorting_target,
)
from eii_custodian.worldgen.residence.public import (
    OCCUPATION_COLUMNS,
    Occupations,
    Prices,
    employed_total,
)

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


def _plain_pay(value: Fraction) -> Fraction:
    """A pay in whole cents, above nought and within the stored money type."""
    cents = exact(value, Fraction) * PAY_CENTS_PER_QAR
    if cents.denominator != 1 or not 0 < cents < PAY_CENTS_LIMIT:
        raise ValueError
    return value


def _plain_classes(source: tuple[HousingClass, ...]) -> tuple[tuple[str, str], ...]:
    """Person and class, each read once and refused under its own code."""
    rows = plain_rows(
        source, lambda row: (row.person_id, row.housing_class), "homes_person_set"
    )
    people = plain_rows(rows, lambda row: text(row[0]), "homes_person_set")
    kinds = plain_rows(rows, lambda row: text(row[1]), "homes_class_infeasible")
    return tuple(zip(people, kinds, strict=True))


def _plain_slots(source: tuple[Slot, ...]) -> tuple[Slot, ...]:
    """Zone, group and cell, each read once. A cell lies in one zone."""
    rows = plain_rows(
        source,
        lambda row: (row.zone, row.occupation_group, row.cell),
        "homes_frame_cell",
    )
    groups = plain_rows(rows, lambda row: text(row[1]), "homes_person_set")
    places = plain_rows(
        rows, lambda row: (text(row[0]), whole(row[-1])), "homes_frame_cell"
    )
    if len(set(places)) != len({cell for _zone, cell in places}):
        raise WorldRefusal("homes_frame_cell")
    return tuple(
        Slot(zone, group, cell)
        for (zone, cell), group in zip(places, groups, strict=True)
    )


def _plain_weight(row: BaseWeight) -> tuple[str, int, Fraction]:
    """Zone, cell and weight. One that is no number has no fraction and fails."""
    weight = Fraction(exact(row.weight, Decimal))
    if weight < 0 or text(row.kind) != "residence":
        raise ValueError
    return text(row.zone), whole(row.cell), weight


def _plain_group(value: str) -> str:
    if text(value) not in GROUPS:
        raise ValueError
    return value


def _plain_count(value: int | None) -> int | None:
    return None if value is None else whole(value)


def _plain_median(value: Decimal) -> Fraction:
    """A price in whole cents, above nought and within the stored money type."""
    median = Fraction(exact(value, Decimal))
    cents = median * PAY_CENTS_PER_QAR
    if cents.denominator != 1 or not 0 < cents < PRICE_CENTS_LIMIT:
        raise ValueError
    return median


def _plain_district(value: str | None) -> str | None:
    return None if value is None else text(value)


def _plain_occupations(handed: Mapping[str, int | None]) -> dict[str, int]:
    """The weights of one zone; an empty count is nought.

    The count of persons without a group is derived from the nine others. One
    that says something else would move the family homes of those persons.
    """
    counts = plain_mapping(handed, _plain_group, _plain_count, "homes_occupation_shape")
    if counts["unmapped"] != employed_total(
        counts[group] for group in OCCUPATION_COLUMNS
    ):
        raise ValueError
    return {group: count or 0 for group, count in counts.items()}


def _plain_family_capacity(row: Mapping[str, int]) -> int | None:
    """The family places alone; a municipality without them keeps none."""
    places = entries(row).get("family_housing")
    return None if places is None else whole(places)


def _plain_target(parameters: HomesParameters) -> Fraction:
    """The sorting target, within the range that the manifest declares for it."""
    return sorting_target(
        exact(parameters.wage_sorting_range, tuple), parameters.wage_sorting
    )


def _class_map(
    rows: tuple[tuple[str, str], ...], person_groups: Mapping[str, str]
) -> dict[str, str]:
    people = dict(rows)
    if len(people) != len(rows) or people.keys() != person_groups.keys():
        raise WorldRefusal("homes_person_set")
    if not set(GROUPS).issuperset(person_groups.values()):
        raise WorldRefusal("homes_group_unknown")
    if not CLASSES.issuperset(people.values()):
        raise WorldRefusal("homes_class_infeasible")
    return people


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
    # Handed sources end first: what they change on the way is read after it.
    class_source = handed_rows(classes, "homes_person_set")
    weight_source = at_door(lambda: tuple(base_weights.rows), "homes_weights_shape")
    class_rows = _plain_classes(class_source)
    weight_rows = plain_rows(weight_source, _plain_weight, "homes_weights_shape")
    group_of = plain_mapping(person_groups, text, text, "homes_person_set")
    labour_zone_of = plain_mapping(labour_zones, text, text, "homes_person_set")
    municipality_of = plain_mapping(
        zone_municipalities, text, text, "homes_family_margin"
    )
    family_capacity = plain_mapping(
        capacities, text, _plain_family_capacity, "homes_family_margin"
    )
    occupation_counts = at_door(
        lambda: plain_mapping(
            occupations.counts, text, _plain_occupations, "homes_occupation_shape"
        ),
        "homes_occupation_shape",
    )
    grid_source = at_door(
        lambda: (
            exact(parameters.within_zone_weight_source, str),
            exact(base_weights.provenance.source_id, str),
        ),
        "homes_grid_source",
    )
    run = at_door(lambda: text(seed), "homes_seed_shape")
    zones = sorted(municipality_of)
    groups = sorted(set(group_of.values()))

    kinds = _class_map(class_rows, group_of)
    labour = {
        person for person, kind in kinds.items() if kind == "labour_accommodation"
    }
    if labour_zone_of.keys() != labour or not municipality_of.keys() >= set(
        labour_zone_of.values()
    ):
        raise WorldRefusal("homes_person_set")
    if grid_source != ("agesex_collapsed", SOURCE):
        raise WorldRefusal("homes_grid_source")
    if len({cell for _zone, cell, _weight in weight_rows}) != len(weight_rows):
        raise WorldRefusal("homes_weights_shape")
    # A row of a zone that the frame does not hold would lose its people silently.
    if any(zone not in municipality_of for zone, _cell, _weight in weight_rows):
        raise WorldRefusal("homes_weights_shape")
    if not occupation_counts.keys() <= municipality_of.keys():
        raise WorldRefusal("homes_occupation_zone")

    totals = Counter(group_of.values())
    family = Counter(
        group_of[person]
        for person, kind in kinds.items()
        if kind in {"family_housing", "unknown"}
    )
    labour_counts = Counter(
        (group_of[person], zone) for person, zone in labour_zone_of.items()
    )
    matrix: list[tuple[Fraction, ...]] = []
    for group in groups:
        weights = {
            zone: Fraction(occupation_counts.get(zone, {}).get(group, 0))
            for zone in zones
        }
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
                if municipality_of[zone] == municipality
            )
            for municipality in set(municipality_of.values())
        }
    )
    for municipality, count in municipal.items():
        limit = family_capacity.get(municipality)
        if limit is None or count > limit:
            raise WorldRefusal("homes_family_margin")

    slots: list[Slot] = []
    for zone_index, zone in enumerate(zones):
        count = zone_totals[zone]
        cell_weights = {
            str(cell): weight
            for home, cell, weight in sorted(weight_rows, key=lambda row: row[1])
            if home == zone
        }
        if count and not sum(cell_weights.values(), Fraction(0)):
            raise WorldRefusal("homes_zone_weight_zero")
        cell_counts = _spread(count, cell_weights)
        cells = [
            int(cell) for cell, number in cell_counts.items() for _ in range(number)
        ]
        stream(run, f"homes.v1.slot:{zone}").shuffle(cells)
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
    # Handed sources end first: what they change on the way is read after it.
    class_source = handed_rows(classes, "homes_person_set")
    slot_source = handed_rows(slots, "homes_person_set")
    class_rows = _plain_classes(class_source)
    slot_rows = _plain_slots(slot_source)
    group_of = plain_mapping(person_groups, text, text, "homes_person_set")
    pay_of = plain_mapping(pay_reference, text, _plain_pay, "homes_pay_shape")
    district_of = plain_mapping(
        cell_districts, whole, _plain_district, "homes_frame_cell"
    )
    selection, medians = at_door(
        lambda: (
            (exact(prices.period, str), exact(prices.property_type, str)),
            plain_mapping(
                prices.calculated_median_price_per_m2,
                text,
                _plain_median,
                "homes_prices_shape",
            ),
        ),
        "homes_prices_shape",
    )
    target = at_door(lambda: _plain_target(parameters), "homes_sort_unreached")
    run = at_door(lambda: text(seed), "homes_seed_shape")
    kinds = _class_map(class_rows, group_of)
    if selection != PRICE_SELECTION:
        raise WorldRefusal("homes_prices_shape")
    if any(slot.cell not in district_of for slot in slot_rows):
        raise WorldRefusal("homes_frame_cell")
    start = _starting_assignments(slot_rows, kinds, group_of, run)
    counts: Counter[str] = Counter()
    pairs: list[_Pair] = []
    price_by_cell: dict[int, Fraction] = {}
    for person, slot in sorted(start.items()):
        if kinds[person] == "unknown":
            counts["unknown_count"] += 1
            continue
        if person not in pay_of:
            counts["without_reference_count"] += 1
            continue
        district = district_of[slot.cell]
        if district is None:
            counts["without_district_count"] += 1
            continue
        price = medians.get(district)
        if price is None:
            counts["without_median_count"] += 1
            continue
        pairs.append(_Pair(person, group_of[person], slot, pay_of[person], price))
        price_by_cell[slot.cell] = price
    counts["pair_count"] = len(pairs)
    report = SortReport(
        **{name: counts[name] for name in SortReport.__dataclass_fields__}
    )
    if not start:
        return SortedHomes((), report)

    ordered = sorted(pairs, key=lambda pair: pair.person_id)
    stream(run, "homes.v1.sort").shuffle(ordered)

    def evaluate(count: int) -> Moments:
        return _integer_moments(
            *_values(pairs, _exchange(start, ordered, count), price_by_cell)
        )

    reached: Mapping[str, Slot] | None = None
    try:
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
