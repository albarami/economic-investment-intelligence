"""The home of each mover at the employer before the last (decision 0243 item 1).

The December sites are read and never changed, and `pairs` (what `months.movers`
returns) decides alone who gets a former home. Only a stale mover who works in
December really lives there then. Such a person is placed so that no site gets more
employer groups than SYN-31 allows, counted by the employers of December and by the
former ones, and no more persons than its size. One order of the former employer's
December sites is drawn for each mover; the first that has room is taken, nothing is
drawn again, and who is placed stays. A mover for whom none has room, or whose former
employer houses nobody in December, gets a separate previous site by the same rules.
That such sites once stood is an assumption.
"""

from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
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
    place_sites,
    site_limits,
)

FORMER_STREAM = "homes.v1.former_site:"

Pairs = Mapping[str, tuple[str, str]]
# The persons of each zone for a count of persons, as `margins.zone_labour_totals`.
Spread = Callable[[int], Mapping[str, object]]


@dataclass(frozen=True, repr=False)
class FormerHomes:
    """The former site of each mover, and the sites that December does not hold.

    `crowded` are the stale movers for whom no December site of the former
    employer had room.
    """

    homes: Mapping[str, Site]
    opened: tuple[Site, ...]
    crowded: frozenset[str]

    def __repr__(self) -> str:
        return "FormerHomes()"


class _Living:
    """Who lives at each December site once the stale movers have left it.

    Only the employers of December are held. A mover's former employer has people
    of its own at the site, so the former ones never pass the limit there.
    """

    def __init__(
        self, sites: Iterable[Site], leaving: Collection[str], limits: tuple[int, int]
    ) -> None:
        self.limits = limits
        self.persons: Counter[int] = Counter()
        self.groups: dict[int, set[str]] = {}
        for site in sites:
            for person, employer in site.persons:
                if person not in leaving:
                    self.add(site.number, employer)

    def add(self, number: int, employer: str) -> None:
        self.persons[number] += 1
        self.groups.setdefault(number, set()).add(employer)

    def room(self, number: int, employer: str) -> bool:
        limit, size = self.limits
        there = self.groups.get(number, set()) | {employer}
        return self.persons[number] < size and len(there) <= limit


def without_a_site(pairs: Pairs, sites: Iterable[Site]) -> tuple[tuple[str, str], ...]:
    """The movers whose former employer houses nobody in December, with it."""
    housed = {employer for site in sites for _person, employer in site.persons}
    return tuple(
        (person, pairs[person][0])
        for person in sorted(pairs)
        if pairs[person][0] not in housed
    )


def _in_december(stale: Iterable[str], pairs: Pairs, sites: Iterable[Site]) -> set[str]:
    chosen = set(stale)
    if not chosen <= pairs.keys():
        raise WorldRefusal("homes_former_person")
    return chosen & {person for site in sites for person, _employer in site.persons}


def _choices(pairs: Pairs, sites: Iterable[Site], seed: str) -> dict[str, list[Site]]:
    """The December sites of each mover's former employer, in the drawn order."""
    held: dict[str, dict[int, Site]] = {}
    for site in sites:
        for _person, employer in site.persons:
            held.setdefault(employer, {})[site.number] = site
    choices = {}
    for person in sorted(pairs):
        found = held.get(pairs[person][0], {})
        numbers = [str(number) for number in found]
        drawn = ordered(numbers, seed, FORMER_STREAM + person)
        choices[person] = [found[int(number)] for number in drawn]
    return choices


def _paired(persons: Iterable[str], pairs: Pairs) -> list[tuple[str, str]]:
    """Both employers of a mover as one group, so that a site limits each of them."""
    return [(person, " ".join(pairs[person])) for person in sorted(persons)]


def former_homes(
    pairs: Pairs,
    stale: Iterable[str],
    sites: Iterable[Site],
    spread: Spread,
    land_cells: Mapping[str, Sequence[int]],
    parameters: HomesParameters,
    seed: str,
) -> FormerHomes:
    """One former site for every mover, with the former employer.

    `stale` is the choice of `months.stale_movers`; it is taken as it is.
    """
    december = tuple(sites)
    chosen = frozenset(stale)
    living_there = _in_december(chosen, pairs, december)
    living = _Living(december, living_there, site_limits(parameters))
    homes: dict[str, Site] = {}
    crowded: set[str] = set()
    for person, choice in _choices(pairs, december, seed).items():
        if person in living_there:
            last = pairs[person][1]
            free = [site for site in choice if living.room(site.number, last)]
            if free:
                homes[person] = free[0]
                living.add(free[0].number, last)
            elif choice:
                crowded.add(person)
        elif choice:
            homes[person] = choice[0]
    apart = _paired(pairs.keys() - homes.keys(), pairs)
    after = max((site.number for site in december), default=0)
    opened = tuple(
        replace(
            site,
            number=after + site.number,
            persons=tuple((person, pairs[person][0]) for person, _both in site.persons),
        )
        for site in place_sites(apart, spread(len(apart)), land_cells, parameters, seed)
    )
    homes |= {person: site for site in opened for person, _employer in site.persons}
    result = FormerHomes(
        MappingProxyType({person: homes[person] for person in sorted(homes)}),
        opened,
        frozenset(crowded),
    )
    check_former(result, pairs, chosen, december, spread, land_cells, parameters, seed)
    return result


def check_former(
    result: FormerHomes,
    pairs: Pairs,
    stale: Iterable[str],
    sites: Iterable[Site],
    spread: Spread,
    land_cells: Mapping[str, Sequence[int]],
    parameters: HomesParameters,
    seed: str,
) -> None:
    """Recount finished former homes from the movers and the December sites."""
    december = tuple(sites)
    if result.homes.keys() != pairs.keys():
        raise WorldRefusal("homes_former_person")
    known = {site.number: site for site in (*december, *result.opened)}
    if len(known) != len(december) + len(result.opened):
        raise WorldRefusal("homes_former_site")
    for person, site in result.homes.items():
        if known.get(site.number) != site:
            raise WorldRefusal("homes_former_site")
        if type(site.cell) is not int or site.cell not in land_cells.get(site.zone, ()):
            raise WorldRefusal("homes_former_cell")
        if pairs[person][0] not in {employer for _person, employer in site.persons}:
            raise WorldRefusal("homes_former_employer")
    lone = {person for person, _employer in without_a_site(pairs, december)}
    apart = [
        (person, pairs[person][0]) for person in sorted(lone | set(result.crowded))
    ]
    check_sites(result.opened, apart, spread(len(apart)), land_cells, parameters, seed)
    _check_places(result, pairs, stale, december, parameters, seed)


def _check_places(
    result: FormerHomes,
    pairs: Pairs,
    stale: Iterable[str],
    december: tuple[Site, ...],
    parameters: HomesParameters,
    seed: str,
) -> None:
    """Every mover has the first place of the drawn order that had room, in turn."""
    living_there = _in_december(stale, pairs, december)
    living = _Living(december, living_there, site_limits(parameters))
    for person, choice in _choices(pairs, december, seed).items():
        former, last = pairs[person]
        due: Site | None = None
        for site in choice:
            if person not in living_there or living.room(site.number, last):
                due = site
                break
        if (person in result.crowded) != (bool(choice) and due is None):
            raise WorldRefusal("homes_former_crowded")
        if due is None:
            # Such a mover lives at an opened site, among its own persons.
            if (person, former) not in result.homes[person].persons:
                raise WorldRefusal("homes_former_order")
            continue
        if result.homes[person] != due:
            raise WorldRefusal("homes_former_order")
        if person in living_there:
            living.add(due.number, last)


def check_assigned(
    result: FormerHomes,
    stale: Iterable[str],
    pairs: Pairs,
    sites: Iterable[Site],
    zones: Mapping[str, str],
    capacities: Capacities,
    parameters: HomesParameters,
) -> None:
    """F14, the site size and the December margins once the stale movers have moved.

    A site is counted twice: by the employer of December, who pays the person, and
    by the employer at whose site a stale mover stays. Neither may pass the limit.
    """
    limit, size = site_limits(parameters)
    kept = frozenset(stale)
    if not kept <= result.homes.keys():
        raise WorldRefusal("homes_former_person")
    joined: dict[int, set[str]] = {}
    housed: dict[int, set[str]] = {}
    persons: Counter[int] = Counter()
    people: Counter[str] = Counter()
    for site in sites:
        for person, employer in site.persons:
            home = result.homes[person] if person in kept else site
            if home.zone not in zones:
                raise WorldRefusal("homes_former_zone")
            people[zones[home.zone]] += 1
            persons[home.number] += 1
            former = pairs[person][0] if person in kept else employer
            joined.setdefault(home.number, set()).add(employer)
            housed.setdefault(home.number, set()).add(former)
    if any(len(employers) > limit for employers in joined.values()):
        raise WorldRefusal("homes_site_groups")
    if any(len(employers) > limit for employers in housed.values()):
        raise WorldRefusal("homes_former_groups")
    if any(count > size for count in persons.values()):
        raise WorldRefusal("homes_site_size")
    for municipality, count in people.items():
        if municipality not in capacities or count > capacities[municipality][LABOUR]:
            raise WorldRefusal("homes_former_margin")
