"""The home of each mover at the employer before the last (decision 0243 item 1).

The December sites are read and never changed, and `pairs` (what `months.movers`
returns) decides alone who gets a former home. A former employer that houses
people in December gives one of its sites. For the others, sites are opened by the
rules of the December sites. That such sites once stood is an assumption.
"""

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from types import MappingProxyType

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.residence.classes import ordered
from eii_custodian.worldgen.residence.margins import Capacities
from eii_custodian.worldgen.residence.months import LABOUR
from eii_custodian.worldgen.residence.parameters import HomesParameters
from eii_custodian.worldgen.residence.sites import (
    Site,
    check_sites,
    employer_limit,
    place_sites,
)

FORMER_STREAM = "homes.v1.former_site:"

Pairs = Mapping[str, tuple[str, str]]


@dataclass(frozen=True, repr=False)
class FormerHomes:
    """The former site of each mover, and the sites that December does not hold."""

    homes: Mapping[str, Site]
    opened: tuple[Site, ...]

    def __repr__(self) -> str:
        return "FormerHomes()"


def without_a_site(pairs: Pairs, sites: Iterable[Site]) -> tuple[tuple[str, str], ...]:
    """The movers whose former employer houses nobody in December, with it."""
    housed = {employer for site in sites for _person, employer in site.persons}
    return tuple(
        (person, pairs[person][0])
        for person in sorted(pairs)
        if pairs[person][0] not in housed
    )


def former_homes(
    pairs: Pairs,
    sites: Iterable[Site],
    totals: Mapping[str, object],
    land_cells: Mapping[str, Sequence[int]],
    parameters: HomesParameters,
    seed: str,
) -> FormerHomes:
    """One former site for every mover, with the former employer.

    `totals` spreads the persons of `without_a_site` over the zones, as
    `margins.zone_labour_totals` gives it for their count.
    """
    december = tuple(sites)
    lone = without_a_site(pairs, december)
    last = max((site.number for site in december), default=0)
    opened = tuple(
        replace(site, number=last + site.number)
        for site in place_sites(lone, totals, land_cells, parameters, seed)
    )
    homes = {person: site for site in opened for person, _employer in site.persons}
    held: dict[str, dict[int, Site]] = {}
    for site in december:
        for _person, employer in site.persons:
            held.setdefault(employer, {})[site.number] = site
    for person in sorted(pairs.keys() - homes.keys()):
        choice = held[pairs[person][0]]
        first, *_others = ordered(choice, seed, FORMER_STREAM + person)
        homes[person] = choice[first]
    result = FormerHomes(
        MappingProxyType({person: homes[person] for person in sorted(homes)}), opened
    )
    check_former(result, pairs, december, totals, land_cells, parameters, seed)
    return result


def check_former(
    result: FormerHomes,
    pairs: Pairs,
    sites: Iterable[Site],
    totals: Mapping[str, object],
    land_cells: Mapping[str, Sequence[int]],
    parameters: HomesParameters,
    seed: str,
) -> None:
    """Recount finished former homes from the movers and the December sites."""
    december = tuple(sites)
    lone = without_a_site(pairs, december)
    check_sites(result.opened, lone, totals, land_cells, parameters, seed)
    known = {site.number: site for site in (*december, *result.opened)}
    if len(known) != len(december) + len(result.opened):
        raise WorldRefusal("homes_former_site")
    if result.homes.keys() != pairs.keys():
        raise WorldRefusal("homes_former_person")
    for person, site in result.homes.items():
        if known.get(site.number) != site:
            raise WorldRefusal("homes_former_site")
        if site.cell not in land_cells.get(site.zone, ()):
            raise WorldRefusal("homes_former_cell")
        if pairs[person][0] not in {employer for _person, employer in site.persons}:
            raise WorldRefusal("homes_former_employer")


def check_assigned(
    result: FormerHomes,
    stale: Iterable[str],
    pairs: Pairs,
    sites: Iterable[Site],
    zones: Mapping[str, str],
    capacities: Capacities,
    parameters: HomesParameters,
) -> int:
    """F14 and the December margins once the stale movers stand at the former site.

    A site counts the employer that houses the person there: for a stale mover the
    former one. The number returned is of the sites that would be above the limit
    if a stale mover were counted with the last employer instead.
    """
    limit = employer_limit(parameters)
    kept = frozenset(stale)
    if not kept <= result.homes.keys():
        raise WorldRefusal("homes_former_person")
    housed: dict[int, set[str]] = {}
    joined: dict[int, set[str]] = {}
    people: Counter[str] = Counter()
    for site in sites:
        for person, employer in site.persons:
            home = result.homes[person] if person in kept else site
            if home.zone not in zones:
                raise WorldRefusal("homes_former_zone")
            people[zones[home.zone]] += 1
            former = pairs[person][0] if person in kept else employer
            housed.setdefault(home.number, set()).add(former)
            joined.setdefault(home.number, set()).add(employer)
    if any(len(employers) > limit for employers in housed.values()):
        raise WorldRefusal("homes_site_groups")
    for municipality, count in people.items():
        if municipality not in capacities or count > capacities[municipality][LABOUR]:
            raise WorldRefusal("homes_former_margin")
    return sum(len(employers) > limit for employers in joined.values())
