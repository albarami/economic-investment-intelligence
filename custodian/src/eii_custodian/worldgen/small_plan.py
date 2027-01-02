"""Plan smaller targets without drawing records or opening inputs."""

import json
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction

from eii_custodian.worldgen.calibration.values import (
    CalibrationTable,
    WorkforceCell,
)
from eii_custodian.worldgen.residence.margins import KINDS
from eii_custodian.worldgen.residence.people import PeopleInputs
from eii_custodian.worldgen.small_targets import (
    _refuse,
    _whole,
    small_total,
    split_cells,
    split_whole,
)


@dataclass(frozen=True, slots=True, repr=False)
class SmallPlan:
    """Internal targets and removed source rows; never print their values."""

    table: CalibrationTable
    people: PeopleInputs
    lost_rows: tuple[int, ...]

    def __repr__(self) -> str:
        return "SmallPlan()"


def _total(counts: dict[str, int]) -> int:
    """Validate whole-person targets before summing, including empty maps."""
    if type(counts) is not dict or any(type(key) is not str for key in counts):
        _refuse("SMALL_SHAPE")
    for count in counts.values():
        _whole(count)
    return sum(counts.values())


def _cell_key(cell: WorkforceCell) -> str:
    """Unambiguous text of the stock's four sort fields; no source row number.

    A fraction canonicalises equal Decimal amounts without context rounding.
    """
    if any(
        type(value) is not str
        for value in (cell.occupation_group, cell.activity, cell.size_band)
    ) or (
        type(cell.salary_level_qar) is not Decimal
        or not cell.salary_level_qar.is_finite()
    ):
        _refuse("SMALL_SHAPE")
    return json.dumps(
        (
            cell.occupation_group,
            cell.activity,
            cell.size_band,
            str(Fraction(cell.salary_level_qar)),
        ),
        ensure_ascii=False,
        separators=(",", ":"),
    )


def small_plan(
    table: CalibrationTable, people: PeopleInputs, factor: Fraction
) -> SmallPlan:
    """Reduce only job and resident targets, by decision 0326 items 1 to 6.

    Covered is a run result: the run hands its own count in later. Census,
    electricity, exponent and labour weights remain the handed objects.
    """
    if type(factor) is Fraction and factor == 1:
        return SmallPlan(table, people, ())
    # Delegate factor admission even before inspecting either handed object.
    small_total(0, factor, required=False)
    keys = tuple(_cell_key(cell) for cell in table.workforce)
    if len(set(keys)) != len(keys):
        _refuse("SMALL_SHAPE")
    weights = {
        key: cell.employees for key, cell in zip(keys, table.workforce, strict=True)
    }
    # Units: whole jobs -> whole jobs. Only small_total applies the factor.
    jobs = small_total(_total(weights), factor, required=True)
    counts, removed = split_cells(
        jobs,
        weights,
        dict.fromkeys(keys, table.declared_format.min_employees),
        upper=None,
        order=None,
    )
    workforce = tuple(
        replace(cell, employees=counts[key])
        for key, cell in zip(keys, table.workforce, strict=True)
        if counts[key]
    )
    lost_rows = tuple(
        dict.fromkeys(
            cell.row
            for key, cell in zip(keys, table.workforce, strict=True)
            if key in removed and cell.employees > 0
        )
    )
    # Units: residents and employed are separate whole-person margins.
    residents = split_whole(
        small_total(_total(people.residents), factor, required=True),
        people.residents,
        order=None,
    )
    if (
        type(people.capacities) is not dict
        or people.capacities.keys() != residents.keys()
        or people.employed.keys() != residents.keys()
    ):
        _refuse("SMALL_SHAPE")
    capacities = {}
    for municipality, count in residents.items():
        if _total(people.capacities[municipality]) != people.residents[municipality]:
            _refuse("SMALL_SHAPE")
        capacities[municipality] = split_whole(
            count, people.capacities[municipality], order=KINDS
        )
    full_employed = _total(people.employed)
    employed, _ = split_cells(
        small_total(full_employed, factor, required=full_employed > 0),
        people.employed,
        None,
        upper=residents,
        order=None,
    )
    return SmallPlan(
        replace(table, workforce=workforce),
        replace(
            people,
            residents=residents,
            employed=employed,
            capacities=capacities,
            covered=None,
        ),
        lost_rows,
    )
