"""Whole-person placement from handed zone counts and relative cell weights."""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from eii_custodian.worldgen.employment.constants import RESIDENT_HOME_PARTS
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.population_weights import BaseWeight, BaseWeights
from eii_custodian.worldgen.residence.margins import KINDS, _spread
from eii_custodian.worldgen.residence.people import PeopleTable, ResidentCount

_REFUSALS = frozenset(
    {
        "placement_table",
        "placement_weights",
        "placement_cells",
        "placement_labour",
        "placement_workers",
        "placement_workers_exceed",
        "placement_no_cells",
        "placement_zero_weight",
    }
)


class PlacementError(WorldRefusal):
    def __init__(self, code: str) -> None:
        super().__init__(
            code if type(code) is str and code in _REFUSALS else "placement_input"
        )


INSTITUTION_PLACEMENT_ASSUMPTION = (
    "ASSUMED: institution placement within each zone follows family-housing weights; "
    "no public source locates institutions."
)


@dataclass(frozen=True, slots=True, repr=False)
class PlacedResident:
    zone: str
    housing: str
    cell: int
    people: int

    def __repr__(self) -> str:
        return "PlacedResident()"


@dataclass(frozen=True, slots=True, repr=False)
class PlacedResidents:
    counts: tuple[PlacedResident, ...]
    institution_people: int
    institution_note: str = INSTITUTION_PLACEMENT_ASSUMPTION

    def __repr__(self) -> str:
        return "PlacedResidents()"


def _text(value: object) -> bool:
    return type(value) is str and bool(value.strip()) and value.strip() == value


def _cell(value: object) -> bool:
    return type(value) is int and value > 0


def _totals(table: PeopleTable) -> Counter[tuple[str, str]]:
    if type(table) is not PeopleTable or type(table.counts) is not tuple:
        raise PlacementError("placement_table")
    totals: Counter[tuple[str, str]] = Counter()
    for row in table.counts:
        if (
            type(row) is not ResidentCount
            or not _text(row.zone)
            or type(row.housing) is not str
            or row.housing not in KINDS
            or type(row.people) is not int
            or row.people < 0
        ):
            raise PlacementError("placement_table")
        totals[row.zone, row.housing] += row.people
    return totals


def _weights(
    weights: BaseWeights,
) -> tuple[dict[str, dict[int, Fraction]], dict[int, str]]:
    if type(weights) is not BaseWeights or type(weights.rows) is not tuple:
        raise PlacementError("placement_weights")
    by_zone: dict[str, dict[int, Fraction]] = {}
    owners: dict[int, str] = {}
    for row in weights.rows:
        if (
            type(row) is not BaseWeight
            or not _text(row.zone)
            or not _cell(row.cell)
            or row.kind != "residence"
            or type(row.weight) is not Decimal
            or not row.weight.is_finite()
            or row.weight < 0
        ):
            raise PlacementError("placement_weights")
        if row.cell in owners:
            raise PlacementError("placement_cells")
        owners[row.cell] = row.zone
        by_zone.setdefault(row.zone, {})[row.cell] = Fraction(row.weight)
    return by_zone, owners


def _eligible(
    labour_cells: Mapping[str, tuple[int, ...]], owners: dict[int, str]
) -> dict[str, dict[int, Fraction]]:
    if not isinstance(labour_cells, Mapping):
        raise PlacementError("placement_labour")
    result = {}
    for zone, cells in labour_cells.items():
        if (
            not _text(zone)
            or type(cells) not in (tuple, list)
            or any(not _cell(cell) for cell in cells)
            or len(set(cells)) != len(cells)
        ):
            raise PlacementError("placement_labour")
        for cell in cells:
            if cell in owners and owners[cell] != zone:
                raise PlacementError("placement_cells")
            owners[cell] = zone
        result[zone] = dict.fromkeys(cells, Fraction(1))
    return result


def _workers(
    worker_homes: Mapping[tuple[str, str, int], int], owners: dict[int, str]
) -> dict[tuple[str, str], dict[int, int]]:
    if not isinstance(worker_homes, Mapping):
        raise PlacementError("placement_workers")
    result: dict[tuple[str, str], dict[int, int]] = {}
    for key, count in worker_homes.items():
        if type(key) is not tuple or len(key) != RESIDENT_HOME_PARTS:
            raise PlacementError("placement_workers")
        zone, housing, cell = key
        if (
            not _text(zone)
            or type(housing) is not str
            or housing not in KINDS
            or not _cell(cell)
            or owners.get(cell) != zone
            or type(count) is not int
            or count < 0
        ):
            raise PlacementError("placement_workers")
        result.setdefault((zone, housing), {})[cell] = count
    return result


def _distribute(
    count: int, cells: dict[int, Fraction], fixed: dict[int, int]
) -> dict[int, int]:
    remaining = count - sum(fixed.values())
    if remaining < 0:
        raise PlacementError("placement_workers_exceed")
    result = fixed.copy()
    if remaining:
        if not cells:
            raise PlacementError("placement_no_cells")
        if not any(cells.values()):
            raise PlacementError("placement_zero_weight")
        # _spread resolves ties by insertion order. Sort numerically before str keys.
        relative = {str(cell): cells[cell] for cell in sorted(cells)}
        for key, people in _spread(remaining, relative).items():
            cell = int(key)
            result[cell] = result.get(cell, 0) + people
    return result


def place_residents(
    table: PeopleTable,
    weights: BaseWeights,
    labour_cells: Mapping[str, tuple[int, ...]],
    worker_homes: Mapping[tuple[str, str, int], int],
) -> PlacedResidents:
    """Keep fixed workers; allocate only the residual in exact whole persons.

    Cell weights are dimensionless. Labour uses equal weights on eligible cells.
    Return positive rows in zone, KINDS, numeric cell order, independent of inputs.
    """
    totals = _totals(table)
    weighted, owners = _weights(weights)
    eligible = _eligible(labour_cells, owners)
    workers = _workers(worker_homes, owners)
    result: list[PlacedResident] = []
    zones = {z for z, _h in totals.keys() | workers.keys()}
    for zone in sorted(zones):
        for housing in KINDS:
            cells = (eligible if housing == "labour_accommodation" else weighted).get(
                zone, {}
            )
            allocation = _distribute(
                totals[zone, housing], cells, workers.get((zone, housing), {})
            )
            result.extend(
                PlacedResident(zone, housing, cell, n)
                for cell, n in sorted(allocation.items())
                if n
            )
    return PlacedResidents(
        tuple(result), sum(n for (_z, h), n in totals.items() if h == "institution")
    )
