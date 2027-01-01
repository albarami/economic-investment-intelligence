"""One home for each person in every month of an open spell (decision 0243 item 1).

The December homes are handed in; how they are chosen is no part of this module.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from eii_custodian.worldgen.employment.constants import WINDOW_MONTHS
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.spells import SpellWalk
from eii_custodian.worldgen.residence.classes import _share, ordered
from eii_custodian.worldgen.residence.parameters import HomesParameters

STALE_STREAM = "homes.v1.stale"
LABOUR = "labour_accommodation"
UNKNOWN = "unknown"

Spans = tuple[tuple[int, int], ...]


@dataclass(frozen=True, repr=False)
class DecemberHome:
    """The handed home of one person: base cell, cell status and housing class."""

    person_id: str
    cell: int | None
    status: str
    housing_class: str

    def __repr__(self) -> str:
        return "DecemberHome()"


@dataclass(frozen=True, repr=False)
class PreviousHome:
    """The handed home of one mover at the employer before the last."""

    person_id: str
    cell: int | None
    status: str

    def __repr__(self) -> str:
        return "PreviousHome()"


@dataclass(frozen=True, repr=False)
class HomeRow:
    """One person in one month: the cell and the class that stand in all months."""

    month: int
    person_id: str
    cell: int | None
    status: str
    housing_class: str

    def __repr__(self) -> str:
        return "HomeRow()"


@dataclass(frozen=True, repr=False)
class HomesReport:
    """Counts kept inside the build; the printed form shows none of them.

    `rows_by_month` counts rows of the feed, month by month. Every other count is
    of persons, each once, however many months the person is present; the shares
    of the feed check are over rows, so neither kind stands in for the other.
    """

    rows_by_month: tuple[int, ...]
    movers: int
    stale: int
    coinciding: int
    unknown_class: int
    unresolved: int

    def __repr__(self) -> str:
        return "HomesReport()"


@dataclass(frozen=True, repr=False)
class MonthlyHomes:
    """The open months and the one home of each person, persons in order."""

    months: Mapping[str, Spans]
    homes: Mapping[str, DecemberHome]
    previous: Mapping[str, PreviousHome]
    stale: frozenset[str]
    report: HomesReport

    def __repr__(self) -> str:
        return "MonthlyHomes()"

    def rows(self, month: int) -> list[HomeRow]:
        """One row for each person with an open spell in the month, and no other."""
        return [
            self._row(month, person)
            for person in self.months
            if any(first <= month <= last for first, last in self.months[person])
        ]

    def _row(self, month: int, person: str) -> HomeRow:
        home = self.homes[person]
        kept = self.previous[person] if person in self.stale else home
        return HomeRow(month, person, kept.cell, kept.status, home.housing_class)


def _mistyped(item: object, kind: type) -> bool:
    """True unless the item is exactly its type with a text or cell in each field."""
    if type(item) is not kind:
        return True
    values = dict(vars(item))
    cell = values.pop("cell")
    return (cell is not None and type(cell) is not int) or any(
        type(text) is not str for text in values.values()
    )


def _keyed[Home: (DecemberHome, PreviousHome)](
    items: Iterable[Home], kind: type[Home]
) -> dict[str, Home]:
    """The handed homes by person; a wrong type or a doubled person refuses."""
    keyed: dict[str, Home] = {}
    for item in items:
        if _mistyped(item, kind):
            raise WorldRefusal("homes_month_type")
        if item.person_id in keyed:
            raise WorldRefusal("homes_person_duplicate")
        keyed[item.person_id] = item
    return keyed


def _walked(walk: SpellWalk) -> dict[str, list[tuple[int, int, str]]]:
    """First month, last month and employer of every spell, by person in order."""
    walked: dict[str, list[tuple[int, int, str]]] = {}
    for spell in walk.spells:
        walked.setdefault(spell.row["person_id"], []).append(
            (spell.first, spell.last or WINDOW_MONTHS, spell.row["establishment_id"])
        )
    return {person: sorted(walked[person]) for person in sorted(walked)}


def _last_two(spells: list[tuple[int, int, str]]) -> tuple[str, str] | None:
    """The employer before the last and the last, when the window holds two."""
    *_, (_first, _last, last) = spells
    earlier = [employer for _first, _last, employer in spells if employer != last]
    return (earlier[-1], last) if earlier else None


def _movers(
    walked: Mapping[str, list[tuple[int, int, str]]],
    homes: Mapping[str, DecemberHome],
) -> dict[str, tuple[str, str]]:
    moved: dict[str, tuple[str, str]] = {}
    for person, spells in walked.items():
        pair = _last_two(spells)
        if pair is not None and homes[person].housing_class == LABOUR:
            moved[person] = pair
    return moved


def _handed(
    walked: Mapping[str, list[tuple[int, int, str]]], homes: Iterable[DecemberHome]
) -> dict[str, DecemberHome]:
    """One December home for each person of the walk, and for nobody else."""
    handed = _keyed(homes, DecemberHome)
    if any(person not in handed for person in walked):
        raise WorldRefusal("homes_month_home_missing")
    if any(person not in walked for person in handed):
        raise WorldRefusal("homes_month_person_unknown")
    return handed


def movers(
    walk: SpellWalk, homes: Iterable[DecemberHome]
) -> dict[str, tuple[str, str]]:
    """Each person in labour accommodation with more than one employer, once.

    The value names the employer before the last and the last employer of the
    window: the home at the first of the two is the one to hand in as previous.
    """
    walked = _walked(walk)
    return _movers(walked, _handed(walked, homes))


def stale_movers(
    moved: Iterable[str], parameters: HomesParameters, seed: str
) -> frozenset[str]:
    """The movers who keep the previous home: the share of them, half to even.

    The seeded stream of this module draws them, and no cell is read for it.
    """
    drawn = ordered(moved, seed, STALE_STREAM)
    return frozenset(drawn[: round(_share(parameters.address_staleness) * len(drawn))])


def _counted(
    months: Mapping[str, Spans],
    handed: Mapping[str, DecemberHome],
    before: Mapping[str, PreviousHome],
    stale: frozenset[str],
) -> HomesReport:
    by_month = [0] * WINDOW_MONTHS
    for spans in months.values():
        for month in {m for first, last in spans for m in range(first, last + 1)}:
            by_month[month - 1] += 1
    coinciding = sum(
        home.cell is not None and home.cell == handed[person].cell
        for person, home in before.items()
    )
    kept = [before[person] if person in stale else handed[person] for person in months]
    return HomesReport(
        rows_by_month=tuple(by_month),
        movers=len(before),
        stale=len(stale),
        coinciding=coinciding,
        unknown_class=sum(home.housing_class == UNKNOWN for home in handed.values()),
        unresolved=sum(home.cell is None for home in kept),
    )


def monthly_homes(
    walk: SpellWalk,
    homes: Iterable[DecemberHome],
    previous: Iterable[PreviousHome],
    parameters: HomesParameters,
    seed: str,
) -> MonthlyHomes:
    """Set the stale homes among the movers and keep one home for all months.

    `stale_movers` says who is stale.
    """
    walked = _walked(walk)
    handed = _handed(walked, homes)
    before = _keyed(previous, PreviousHome)
    moved = _movers(walked, handed)
    if any(person not in before for person in moved):
        raise WorldRefusal("homes_month_previous_missing")
    if any(person not in moved for person in before):
        raise WorldRefusal("homes_month_previous_unexpected")
    stale = stale_movers(moved, parameters, seed)
    months = {
        person: tuple((first, last) for first, last, _employer in spells)
        for person, spells in walked.items()
    }
    return MonthlyHomes(
        months=months,
        homes=handed,
        previous=before,
        stale=stale,
        report=_counted(months, handed, before, stale),
    )
