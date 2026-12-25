"""Exact whole-person capacities and capped, gathering-weighted labour margins."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from fractions import Fraction

from eii_custodian.worldgen.employment.constants import HOUSING_POINTS_SCALE
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.residence.classes import HousingClass, _ordered
from eii_custodian.worldgen.residence.parameters import GROUPS, HomesParameters
from eii_custodian.worldgen.residence.public import (
    GatheringMapping,
    Gatherings,
    gathering_sizes,
)

KINDS = ("family_housing", "labour_accommodation", "institution")
Capacities = Mapping[str, Mapping[str, int]]


def _spread(count: int, weights: Mapping[str, Fraction]) -> dict[str, int]:
    """Largest remainder in whole persons; insertion order resolves equal parts."""
    if count == 0:
        return dict.fromkeys(weights, 0)
    denominator = sum(weights.values(), Fraction(0))
    exact = {key: count * weight / denominator for key, weight in weights.items()}
    whole = {key: value.numerator // value.denominator for key, value in exact.items()}
    order = sorted(exact, key=lambda key: -(exact[key] - whole[key]))
    for key in order[: count - sum(whole.values())]:
        whole[key] += 1
    return whole


def housing_capacities(
    totals: Mapping[str, int],
    census_counts: Capacities,
    drift_points: str,
) -> dict[str, dict[str, int]]:
    """Census-night shares of all residents, with one points-to-share conversion."""
    try:
        delta = Fraction(drift_points) / HOUSING_POINTS_SCALE
    except (ValueError, ZeroDivisionError):
        raise WorldRefusal("housing_share_out_of_range") from None
    if totals.keys() != census_counts.keys():
        raise WorldRefusal("housing_share_out_of_range")
    result = {}
    for municipality, total in sorted(totals.items()):
        counts = census_counts[municipality]
        if (
            set(counts) != set(KINDS)
            or type(total) is not int
            or total < 0
            or any(type(value) is not int or value < 0 for value in counts.values())
            or sum(counts.values()) == 0
        ):
            raise WorldRefusal("housing_share_out_of_range")
        shares = {kind: Fraction(counts[kind], sum(counts.values())) for kind in KINDS}
        shares["labour_accommodation"] += delta
        shares["family_housing"] -= delta
        if any(share < 0 or share > 1 for share in shares.values()):
            raise WorldRefusal("housing_share_out_of_range")
        result[municipality] = _spread(total, shares)
    return result


@dataclass(frozen=True)
class YieldResult:
    classes: tuple[HousingClass, ...] = field(repr=False)
    yielded_total: int
    yielded_by_group: Mapping[str, int]


def yield_to_total(
    classes: Iterable[HousingClass],
    person_groups: Mapping[str, str],
    capacities: Capacities,
    seed: str,
) -> YieldResult:
    """Yield excess labour proportionally; unknown persons use the family margin."""
    rows = tuple(classes)
    people = {row.person_id: row.housing_class for row in rows}
    if len(people) != len(rows):
        raise WorldRefusal("homes_person_duplicate")
    if people.keys() != person_groups.keys():
        raise WorldRefusal("homes_person_set")
    if any(group not in GROUPS for group in person_groups.values()):
        raise WorldRefusal("homes_group_unknown")
    if any(
        kind not in {"family_housing", "labour_accommodation", "unknown"}
        for kind in people.values()
    ):
        raise WorldRefusal("homes_class_infeasible")
    labour: dict[str, list[tuple[str, str]]] = {
        group: [] for group in sorted(set(person_groups.values()))
    }
    for row in rows:
        if row.housing_class == "labour_accommodation":
            group = person_groups[row.person_id]
            labour[group].append((row.person_id, group))
    count = sum(len(members) for members in labour.values())
    yielded = max(
        0, count - sum(row["labour_accommodation"] for row in capacities.values())
    )
    by_group = _spread(
        yielded, {group: Fraction(len(members)) for group, members in labour.items()}
    )
    for group, members in labour.items():
        ordered = _ordered(members, seed, f"homes.v1.yield:{group}")
        for person, _group in ordered[: by_group[group]]:
            people[person] = "family_housing"
    family = sum(kind in {"family_housing", "unknown"} for kind in people.values())
    if family > sum(row["family_housing"] for row in capacities.values()):
        raise WorldRefusal("homes_family_margin")
    return YieldResult(
        tuple(HousingClass(person, people[person]) for person in sorted(people)),
        yielded,
        by_group,
    )


@dataclass(frozen=True)
class LabourTotals:
    totals: Mapping[str, int]
    weights: Mapping[str, Fraction]


def _factor(text: str) -> Fraction:
    try:
        factor = Fraction(text)
    except (ValueError, ZeroDivisionError):
        raise WorldRefusal("invalid_calibration") from None
    if factor < 0:
        raise WorldRefusal("invalid_calibration")
    return factor


def _capped_spread(
    count: int,
    weights: Mapping[str, Fraction],
    capacities: Capacities,
) -> dict[str, int]:
    """Fix every overflowing municipality together, then spread the residual."""
    active = {key: weight for key, weight in weights.items() if weight > 0}
    result: dict[str, int] = {}
    remaining = count
    while remaining:
        if not active:
            raise WorldRefusal("homes_labour_margin")
        proposed = _spread(remaining, active)
        over = {
            key
            for key in active
            if proposed[key] > capacities[key]["labour_accommodation"]
        }
        if not over:
            result.update(proposed)
            break
        for key in sorted(over):
            result[key] = capacities[key]["labour_accommodation"]
            remaining -= result[key]
        active = {key: weight for key, weight in active.items() if key not in over}
    return result


def zone_labour_totals(
    count: int,
    zones: Mapping[str, str],
    gatherings: Gatherings,
    mapping: GatheringMapping,
    capacities: Capacities,
    parameters: HomesParameters,
) -> LabourTotals:
    """Gatherings times persons/gathering are weights, not published person counts."""
    if type(count) is not int or count < 0:
        raise WorldRefusal("homes_labour_margin")
    small = _factor(parameters.persons_per_small_gathering)
    large = _factor(parameters.persons_per_large_gathering)
    sizes = gathering_sizes(gatherings, mapping)
    weights = {}
    for zone in sorted(zones):
        a, b = sizes.get(zone, (None, None))
        weights[zone] = (0 if a is None else a) * small + (
            0 if b is None else b
        ) * large
    totals = dict.fromkeys(weights, 0)
    if count == 0:
        return LabourTotals(totals, weights)
    if not any(weights.values()):
        raise WorldRefusal("homes_zone_weight_zero")
    if {zones[zone] for zone, weight in weights.items() if weight} - set(capacities):
        raise WorldRefusal("homes_labour_margin")
    municipal = {
        key: sum(
            (weight for zone, weight in weights.items() if zones[zone] == key),
            Fraction(0),
        )
        for key in sorted(capacities)
    }
    placed = _capped_spread(count, municipal, capacities)
    for municipality, total in placed.items():
        local = {
            zone: weight
            for zone, weight in weights.items()
            if zones[zone] == municipality
        }
        totals.update(_spread(total, local))
    return LabourTotals(totals, weights)
