"""One collapsed-grid placement step, using the existing generators."""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from eii_custodian.worldgen.all_residents import PlacedResidents, place_residents
from eii_custodian.worldgen.employment.constants import WINDOW_MONTHS
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.population_weights import (
    Provenance,
    base_weights,
    read_parameters,
    read_weights,
)
from eii_custodian.worldgen.residence.months import UNKNOWN, MonthlyHomes
from eii_custodian.worldgen.residence.parameters import HomesParameters
from eii_custodian.worldgen.residence.people import (
    PeopleInputs,
    PeopleTable,
    people_table,
)


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class ResidentCellsInputs:
    calibration_manifest: Path
    cache: Path
    frame: list[dict[str, object]]
    people: PeopleInputs
    labour_cells: Mapping[str, tuple[int, ...]]
    parameters: HomesParameters
    homes: MonthlyHomes

    def __repr__(self) -> str:
        return "ResidentCellsInputs()"


@dataclass(frozen=True, slots=True, repr=False)
class ResidentCells:
    placed: PlacedResidents
    provenance: Provenance
    left_out_count: int
    left_out_weight: Decimal
    missing_cell: int
    unknown_class: int

    def __repr__(self) -> str:
        return "ResidentCells()"


def _fixed_workers(
    homes: MonthlyHomes, zones: Mapping[int, str]
) -> tuple[dict[tuple[str, str, int], int], int, int]:
    """Count persons once in the final month, using their December home only."""
    workers: Counter[tuple[str, str, int]] = Counter()
    missing_cell = 0
    unknown_class = 0
    for person, spans in homes.months.items():
        if not any(first <= WINDOW_MONTHS <= last for first, last in spans):
            continue
        if person not in homes.homes:
            raise WorldRefusal("resident_cells_home")
        home = homes.homes[person]
        if home.cell is not None and home.cell not in zones:
            raise WorldRefusal("resident_cells_frame")
        missing_cell += home.cell is None
        unknown_class += home.housing_class == UNKNOWN
        if home.cell is None or home.housing_class == UNKNOWN:
            continue
        workers[zones[home.cell], home.housing_class, home.cell] += 1
    return dict(sorted(workers.items())), missing_cell, unknown_class


def _check_totals(
    table: PeopleTable,
    placed: PlacedResidents,
    workers: Mapping[tuple[str, str, int], int],
    zones: Mapping[int, str],
) -> None:
    """Independently recount whole persons by zone/housing and by fixed cell."""
    expected: Counter[tuple[str, str]] = Counter()
    actual: Counter[tuple[str, str]] = Counter()
    by_cell: Counter[tuple[str, str, int]] = Counter()
    for target in table.counts:
        expected[target.zone, target.housing] += target.people
    for row in placed.counts:
        if (
            zones.get(row.cell) != row.zone
            or type(row.people) is not int
            or row.people < 0
        ):
            raise WorldRefusal("resident_cells_total")
        actual[row.zone, row.housing] += row.people
        by_cell[row.zone, row.housing, row.cell] += row.people
    if actual != expected:
        raise WorldRefusal("resident_cells_total")
    if any(by_cell[key] < count for key, count in workers.items()):
        raise WorldRefusal("resident_cells_total")


def resident_cells(inputs: ResidentCellsInputs) -> ResidentCells:
    """Join the existing readers, people table and placement without a new draw.

    Grid weights are dimensionless; every other count is whole persons except
    left_out_count, which counts grid points. Missing-cell and unknown-class
    counts are independent reasons, so a person can appear in both.
    """
    if inputs.parameters.within_zone_weight_source != "agesex_collapsed":
        raise WorldRefusal("resident_cells_grid")
    parameters = read_parameters(inputs.calibration_manifest)
    weights = base_weights(read_weights(inputs.cache, parameters), inputs.frame)
    table = people_table(inputs.people)
    zones = {int(str(row["cell"])): str(row["zone_code"]) for row in inputs.frame}
    workers, missing_cell, unknown_class = _fixed_workers(inputs.homes, zones)
    placed = place_residents(table, weights, inputs.labour_cells, workers)
    _check_totals(table, placed, workers, zones)
    return ResidentCells(
        placed,
        weights.provenance,
        weights.left_out_count,
        weights.left_out_weight,
        missing_cell,
        unknown_class,
    )
