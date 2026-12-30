"""Accommodation sites of invented labour-accommodation workers."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import NoReturn

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.residence.classes import ordered
from eii_custodian.worldgen.residence.parameters import HomesParameters

SITE_STREAM = "homes.v1.site"
CELL_STREAM = "homes.v1.site_cell:"


@dataclass(frozen=True, repr=False)
class Site:
    number: int
    zone: str
    cell: int
    persons: tuple[tuple[str, str], ...]

    def __repr__(self) -> str:
        return "Site()"

    def __str__(self) -> str:
        return "Site()"


@dataclass(frozen=True)
class SiteReport:
    sites: int
    persons: int
    mean: Fraction | None
    target: str


def _refuse(code: str) -> NoReturn:
    raise WorldRefusal(code) from None


def _whole(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            parsed = int(value)
        except ValueError:
            return None
        if str(parsed) != value:
            return None
        return parsed
    return None


def _parameter(text: object) -> int:
    if not isinstance(text, str):
        _refuse("homes_site_parameter")
    parsed = _whole(text)
    if parsed is None or parsed < 1:
        _refuse("homes_site_parameter")
    return parsed


def _limits(parameters: HomesParameters) -> tuple[int, int]:
    return (
        _parameter(parameters.employers_per_accommodation),
        _parameter(parameters.accommodation_site_size),
    )


def site_limits(parameters: HomesParameters) -> tuple[int, int]:
    """The most employer groups (SYN-31, F14) and the most persons of one site."""
    return _limits(parameters)


def _total(value: object) -> int:
    parsed = _whole(value)
    if parsed is None or parsed < 0:
        _refuse("homes_site_totals")
    return parsed


def _labour_map(labour: Iterable[tuple[str, str]]) -> dict[str, str]:
    handed: dict[str, str] = {}
    for person, employer in labour:
        if person in handed:
            _refuse("homes_site_person")
        handed[person] = employer
    return handed


def _zone_totals(totals: Mapping[str, object]) -> dict[str, int]:
    return {zone: _total(totals[zone]) for zone in totals}


def _cells_of(land_cells: Mapping[str, Sequence[int]], zone: str) -> tuple[int, ...]:
    if zone not in land_cells:
        return ()
    cells = tuple(land_cells[zone])
    if any(type(cell) is not int for cell in cells):
        _refuse("homes_site_cell")
    return cells


def _need_cells(
    zone_totals: Mapping[str, int], land_cells: Mapping[str, Sequence[int]]
) -> None:
    for zone, total in zone_totals.items():
        if total > 0 and not _cells_of(land_cells, zone):
            _refuse("homes_zone_no_cell")


def _sequence(handed: Mapping[str, str], seed: str) -> list[tuple[str, str]]:
    grouped: dict[str, list[str]] = {}
    for person, employer in handed.items():
        grouped.setdefault(employer, []).append(person)
    rows: list[tuple[str, str]] = []
    for employer in ordered(tuple(grouped), seed, SITE_STREAM):
        for person in sorted(grouped[employer]):
            rows.append((person, employer))
    return rows


def _fill(
    rows: Sequence[tuple[str, str]],
    zone_totals: Mapping[str, int],
    land_cells: Mapping[str, Sequence[int]],
    limit: int,
    size: int,
    seed: str,
) -> tuple[Site, ...]:
    sites: list[Site] = []
    cursor = 0
    number = 1
    for zone in sorted(zone_totals):
        remaining = zone_totals[zone]
        if remaining == 0:
            continue
        cells = ordered(_cells_of(land_cells, zone), seed, CELL_STREAM + zone)
        zone_index = 0
        while remaining > 0:
            held: list[tuple[str, str]] = []
            employers: set[str] = set()
            while remaining > 0 and len(held) < size:
                person, employer = rows[cursor]
                if employer not in employers and len(employers) == limit:
                    break
                held.append((person, employer))
                employers.add(employer)
                cursor = cursor + 1
                remaining = remaining - 1
            cell = cells[zone_index % len(cells)]
            sites.append(Site(number, zone, cell, tuple(held)))
            number = number + 1
            zone_index = zone_index + 1
    return tuple(sites)


def check_sites(
    sites: Iterable[Site],
    labour: Iterable[tuple[str, str]],
    totals: Mapping[str, object],
    land_cells: Mapping[str, Sequence[int]],
    parameters: HomesParameters,
    seed: str,
) -> None:
    """Recount a finished set of sites without placing them again."""
    del seed
    limit, size = _limits(parameters)
    zone_totals = _zone_totals(totals)
    handed = _labour_map(labour)
    if sum(zone_totals.values()) != len(handed):
        _refuse("homes_site_totals")
    _need_cells(zone_totals, land_cells)
    seen: dict[str, str] = {}
    zone_count = {zone: 0 for zone in zone_totals}
    for site in sites:
        employers = {employer for _person, employer in site.persons}
        if len(employers) > limit:
            _refuse("homes_site_groups")
        if not site.persons or len(site.persons) > size:
            _refuse("homes_site_size")
        if type(site.cell) is not int or site.cell not in _cells_of(
            land_cells, site.zone
        ):
            _refuse("homes_site_cell")
        if site.zone not in zone_count:
            _refuse("homes_site_totals")
        zone_count[site.zone] = zone_count[site.zone] + len(site.persons)
        for person, employer in site.persons:
            if person in seen or person not in handed or handed[person] != employer:
                _refuse("homes_site_person")
            seen[person] = employer
    if set(seen) != set(handed):
        _refuse("homes_site_person")
    if zone_count != zone_totals:
        _refuse("homes_site_totals")


def place_sites(
    labour: Iterable[tuple[str, str]],
    totals: Mapping[str, object],
    land_cells: Mapping[str, Sequence[int]],
    parameters: HomesParameters,
    seed: str,
) -> tuple[Site, ...]:
    """Place labour persons at sites; shuffled input gives the same sites."""
    limit, size = _limits(parameters)
    zone_totals = _zone_totals(totals)
    handed = _labour_map(labour)
    if sum(zone_totals.values()) != len(handed):
        _refuse("homes_site_totals")
    _need_cells(zone_totals, land_cells)
    placed = _fill(_sequence(handed, seed), zone_totals, land_cells, limit, size, seed)
    check_sites(placed, labour, totals, land_cells, parameters, seed)
    return placed


def site_report(sites: Sequence[Site], parameters: HomesParameters) -> SiteReport:
    """Measured mean site size, with the manifest target held apart."""
    persons = sum(len(site.persons) for site in sites)
    count = len(sites)
    mean = None if count == 0 else Fraction(persons, count)
    return SiteReport(count, persons, mean, parameters.accommodation_site_size)
