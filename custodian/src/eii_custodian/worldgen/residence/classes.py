"""One seeded housing class per invented person, with exact person counts."""

from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.streams import stream
from eii_custodian.worldgen.residence.parameters import GROUPS, HomesParameters


@dataclass(frozen=True)
class HousingClass:
    person_id: str
    housing_class: str


def _share(text: str) -> Fraction:
    if not isinstance(text, str):
        raise WorldRefusal("homes_share_invalid") from None
    try:
        share = Fraction(text)
    except (ValueError, ZeroDivisionError):
        raise WorldRefusal("homes_share_invalid") from None
    if not 0 <= share <= 1:
        raise WorldRefusal("homes_share_invalid")
    return share


def ordered[T: str | int | tuple[str, str]](
    items: Iterable[T], seed: str, name: str
) -> list[T]:
    sequence = sorted(items)
    stream(seed, name).shuffle(sequence)
    return sequence


def draw_classes(
    persons: Iterable[tuple[str, str]], parameters: HomesParameters, seed: str
) -> tuple[HousingClass, ...]:
    """Draw unknown homes first, then labour from each group's known persons."""
    people = tuple(persons)
    seen: set[str] = set()
    groups: dict[str, list[tuple[str, str]]] = {}
    for person, group in people:
        if person in seen:
            raise WorldRefusal("homes_person_duplicate")
        seen.add(person)
        if group not in GROUPS or group not in parameters.labour_accommodation_share:
            raise WorldRefusal("homes_group_unknown")
        groups.setdefault(group, []).append((person, group))

    # Persons times a dimensionless share, rounded half-even to whole persons.
    unknown_count = round(len(people) * _share(parameters.residence_not_measured))
    unknown = {
        person
        for person, _group in ordered(people, seed, "homes.v1.unknown")[:unknown_count]
    }
    classes = {
        person: "unknown" if person in unknown else "family_housing"
        for person, _group in people
    }
    for group, members in sorted(groups.items()):
        labour_count = round(
            len(members) * _share(parameters.labour_accommodation_share[group])
        )
        known = [(person, group) for person, group in members if person not in unknown]
        if labour_count > len(known):
            raise WorldRefusal("homes_class_infeasible")
        for person, _group in ordered(known, seed, f"homes.v1.class:{group}")[
            :labour_count
        ]:
            classes[person] = "labour_accommodation"
    return tuple(HousingClass(person, classes[person]) for person in sorted(classes))
