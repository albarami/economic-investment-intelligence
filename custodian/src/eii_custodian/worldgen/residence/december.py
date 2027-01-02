"""Join the finished homes parts, without reading a source or making a new rule.

December and earlier-only persons run independently. Their seeds are hashes of
one run seed and distinct fixed purpose labels, never of population contents.
Each part retains its own stream names; former-site placement gets a third seed
so its call of place_sites cannot reuse either population's site draw. The stale
selection alone keeps the original seed, as monthly_homes requires when it later
consumes these homes. December margins and worker counts exclude earlier people.
"""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from fractions import Fraction

from eii_custodian.worldgen.employment.constants import WINDOW_MONTHS
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.spells import Spell, SpellWalk
from eii_custodian.worldgen.employment.streams import seed_digest
from eii_custodian.worldgen.population_weights import BaseWeights
from eii_custodian.worldgen.residence.classes import draw_classes
from eii_custodian.worldgen.residence.families import (
    SortReport,
    family_slots,
    sort_homes,
)
from eii_custodian.worldgen.residence.former import check_assigned, former_homes
from eii_custodian.worldgen.residence.margins import (
    Capacities,
    yield_to_total,
    zone_labour_totals,
)
from eii_custodian.worldgen.residence.months import (
    LABOUR,
    UNKNOWN,
    DecemberHome,
    PreviousHome,
    movers,
    stale_movers,
)
from eii_custodian.worldgen.residence.parameters import HomesParameters
from eii_custodian.worldgen.residence.public import (
    EligibleCells,
    GatheringMapping,
    Gatherings,
    Occupations,
    Prices,
)
from eii_custodian.worldgen.residence.sites import (
    Site,
    SiteReport,
    place_sites,
    site_report,
)

FAMILY = "family_housing"
CLASSES = (FAMILY, LABOUR, UNKNOWN)


@dataclass(frozen=True, repr=False)
class HomesSources:
    """Typed, already-read source results. No path or reader is admitted here."""

    occupations: Occupations
    zone_municipalities: Mapping[str, str]
    gatherings: Gatherings
    gathering_mapping: GatheringMapping
    capacities: Capacities
    base_weights: BaseWeights
    cell_districts: Mapping[int, str | None]
    prices: Prices
    eligible_cells: EligibleCells

    def __repr__(self) -> str:
        return "HomesSources()"


@dataclass(frozen=True, repr=False)
class PopulationReport:
    """Whole persons, whole sites, exact persons/site, and the sorting exclusions."""

    persons: int
    persons_by_class: Mapping[str, int]
    yielded_by_group: Mapping[str, int]
    sites: SiteReport
    one_empty_gathering_count: int
    both_empty_gathering_count: int
    absent_gathering_zone_count: int
    sort: SortReport

    def __repr__(self) -> str:
        return "PopulationReport()"


@dataclass(frozen=True, repr=False)
class DecemberReport:
    december: PopulationReport
    earlier: PopulationReport
    movers: int
    stale: int
    without_room: int

    def __repr__(self) -> str:
        return "DecemberReport()"


@dataclass(frozen=True, repr=False)
class DecemberHomes:
    """HandedHomes field names, plus December-only counts for place_residents.

    `december` holds each person's last-employer home, including earlier-only
    persons. `worker_homes` counts the December residents after stale assignment;
    unknown persons take family capacity without losing their unknown class.
    """

    december: tuple[DecemberHome, ...]
    previous: tuple[PreviousHome, ...]
    report: DecemberReport
    worker_homes: Mapping[tuple[str, str, int], int]

    def __repr__(self) -> str:
        return "DecemberHomes()"


def _last_spells(walk: SpellWalk) -> dict[str, Spell]:
    """Reject overlap and changing groups, which the handed-home parts do not see.

    A missing or foreign group is handed to draw_classes, whose existing closed
    homes_group_unknown refusal governs it. The one new code covers a walk that
    cannot describe one non-overlapping, constant-group history per person.
    """
    by_person: dict[str, list[Spell]] = {}
    for spell in walk.spells:
        by_person.setdefault(spell.row["person_id"], []).append(spell)
    last = {}
    for person, spells in sorted(by_person.items()):
        ordered = sorted(spells, key=lambda s: s.first)
        end = 0
        group = ordered[0].row.get("occupation_group", "")
        for spell in ordered:
            finish = WINDOW_MONTHS if spell.last is None else spell.last
            if (
                not 1 <= spell.first <= finish <= WINDOW_MONTHS
                or spell.first <= end
                or spell.row.get("occupation_group", "") != group
            ):
                raise WorldRefusal("homes_walk_invalid")
            end = finish
        last[person] = ordered[-1]
    return last


def _spread(
    count: int, sources: HomesSources, parameters: HomesParameters
) -> Mapping[str, int]:
    return zone_labour_totals(
        count,
        sources.zone_municipalities,
        sources.gatherings,
        sources.gathering_mapping,
        sources.capacities,
        parameters,
    ).totals


def _population(
    people: Mapping[str, Spell],
    pay: Mapping[str, Fraction],
    sources: HomesSources,
    parameters: HomesParameters,
    seed: str,
) -> tuple[tuple[DecemberHome, ...], tuple[Site, ...], PopulationReport]:
    if not people:
        return (
            (),
            (),
            PopulationReport(
                0,
                dict.fromkeys(CLASSES, 0),
                {},
                site_report((), parameters),
                0,
                0,
                0,
                SortReport(0, 0, 0, 0, 0),
            ),
        )
    groups = {
        person: spell.row.get("occupation_group", "")
        for person, spell in people.items()
    }
    drawn = draw_classes(groups.items(), parameters, seed)
    yielded = yield_to_total(drawn, groups, sources.capacities, seed)
    classes = yielded.classes
    labour = tuple(
        (row.person_id, people[row.person_id].row["establishment_id"])
        for row in classes
        if row.housing_class == LABOUR
    )
    sites = place_sites(
        labour,
        _spread(len(labour), sources, parameters),
        sources.eligible_cells.by_zone,
        parameters,
        seed,
    )
    labour_zones = {
        person: site.zone for site in sites for person, _employer in site.persons
    }
    slots = family_slots(
        classes,
        groups,
        labour_zones,
        sources.occupations,
        sources.zone_municipalities,
        sources.capacities,
        sources.base_weights,
        parameters,
        seed,
    )
    sorted_homes = sort_homes(
        slots,
        classes,
        groups,
        {person: pay[person] for person in people if person in pay},
        sources.cell_districts,
        sources.prices,
        parameters,
        seed,
    )
    cells = {person: site.cell for site in sites for person, _employer in site.persons}
    cells.update((home.person_id, home.cell) for home in sorted_homes.homes)
    homes = tuple(
        DecemberHome(row.person_id, cells[row.person_id], "resolved", row.housing_class)
        for row in classes
    )
    counts = Counter(row.housing_class for row in classes)
    report = PopulationReport(
        len(people),
        {kind: counts[kind] for kind in CLASSES},
        yielded.yielded_by_group,
        site_report(sites, parameters),
        sources.gatherings.one_empty_count,
        sources.gatherings.both_empty_count,
        sources.gatherings.absent_zone_count,
        sorted_homes.report,
    )
    return homes, sites, report


def december_homes(
    walk: SpellWalk,
    pay: Mapping[str, Fraction],
    sources: HomesSources,
    parameters: HomesParameters,
    seed: str,
) -> DecemberHomes:
    """One resolved home per person, former homes per mover, no source I/O."""
    last = _last_spells(walk)
    current = {
        person: spell
        for person, spell in last.items()
        if (spell.last or WINDOW_MONTHS) == WINDOW_MONTHS
    }
    earlier = {person: spell for person, spell in last.items() if person not in current}
    homes, sites, report = _population(
        current,
        pay,
        sources,
        parameters,
        seed_digest(seed, "december_homes:december").hex(),
    )
    old_homes, _old_sites, old_report = _population(
        earlier,
        pay,
        sources,
        parameters,
        seed_digest(seed, "december_homes:earlier").hex(),
    )
    december = tuple(sorted((*homes, *old_homes), key=lambda home: home.person_id))
    pairs = movers(walk, december)
    stale = stale_movers(pairs, parameters, seed)
    former = former_homes(
        pairs,
        stale,
        sites,
        lambda count: _spread(count, sources, parameters),
        sources.eligible_cells.by_zone,
        parameters,
        seed_digest(seed, "december_homes:former").hex(),
    )
    check_assigned(
        former,
        stale,
        pairs,
        sites,
        sources.zone_municipalities,
        sources.capacities,
        parameters,
    )
    previous = tuple(
        PreviousHome(person, site.cell, "resolved")
        for person, site in sorted(former.homes.items())
    )
    zone_of = {row.cell: row.zone for row in sources.base_weights.rows}
    zone_of.update(
        (cell, zone)
        for zone, cells in sources.eligible_cells.by_zone.items()
        for cell in cells
    )
    workers: Counter[tuple[str, str, int]] = Counter()
    for home in homes:
        cell = (
            former.homes[home.person_id].cell if home.person_id in stale else home.cell
        )
        # Both parts produce whole cells. No unresolved cell is manufactured here.
        assert cell is not None
        workers[
            zone_of[cell], LABOUR if home.housing_class == LABOUR else FAMILY, cell
        ] += 1
    return DecemberHomes(
        december,
        previous,
        DecemberReport(report, old_report, len(pairs), len(stale), len(former.crowded)),
        dict(sorted(workers.items())),
    )
