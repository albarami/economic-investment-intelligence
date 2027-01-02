"""Work size bands of a small world again; decision 0326 item 2.

Pooled cells, with `*` as activity or as size band, refuse with `SMALL_SHAPE`
when the factor is below one. Those cells are dealt out later by the jobs that
the named cells have in each band, and a move would change that deal.
"""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

from eii_custodian.worldgen.calibration.values import CalibrationTable, WorkforceCell
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.stock import _band
from eii_custodian.worldgen.small_targets import _refuse, _whole, small_total

_POOLED = "*"
_Band = tuple[str, int, int | None, str]
_Bands = tuple[_Band, ...]


def small_bands(
    table: CalibrationTable, bands: _Bands, factor: Fraction
) -> CalibrationTable:
    """Move each thin activity-and-band group to the band of its present jobs.

    The factor is read only to tell a small world from a full one. Jobs are
    never multiplied here. At factor one the handed table is returned unread.
    """
    if type(factor) is Fraction and factor == 1:
        return table
    small_total(0, factor, required=False)
    checked = _checked_bands(bands)
    cells = _checked_cells(table)
    moved = _moved_cells(cells, checked)
    if moved is cells:
        return table
    return replace(table, workforce=_merged(moved))


def _checked_bands(bands: object) -> _Bands:
    if type(bands) is not tuple or not bands:
        _refuse("SMALL_SHAPE")
    checked: list[_Band] = []
    for item in bands:
        if type(item) is not tuple:
            _refuse("SMALL_SHAPE")
        try:
            name, low, high, band = item
        except (TypeError, ValueError):
            _refuse("SMALL_SHAPE")
        if (
            type(name) is not str
            or not name
            or type(low) is not int
            or low < 0
            or (high is not None and (type(high) is not int or high < low))
            or type(band) is not str
            or not band
        ):
            _refuse("SMALL_SHAPE")
        checked.append((name, low, high, band))
    return tuple(checked)


def _checked_cells(table: object) -> tuple[WorkforceCell, ...]:
    if type(table) is not CalibrationTable or type(table.workforce) is not tuple:
        _refuse("SMALL_SHAPE")
    for cell in table.workforce:
        if type(cell) is not WorkforceCell:
            _refuse("SMALL_SHAPE")
        if any(
            type(value) is not str or not value
            for value in (cell.occupation_group, cell.activity, cell.size_band)
        ):
            _refuse("SMALL_SHAPE")
        if cell.activity == _POOLED or cell.size_band == _POOLED:
            _refuse("SMALL_SHAPE")
        _whole(cell.employees)
        if type(cell.row) is not int:
            _refuse("SMALL_SHAPE")
        if (
            type(cell.salary_level_qar) is not Decimal
            or not cell.salary_level_qar.is_finite()
        ):
            _refuse("SMALL_SHAPE")
    return table.workforce


def _lowest_counts(bands: _Bands) -> dict[str, int]:
    lowest: dict[str, int] = {}
    for _name, low, _high, band in bands:
        lowest[band] = low if band not in lowest else min(lowest[band], low)
    return lowest


def _placed(jobs: int, bands: _Bands) -> str:
    try:
        return _band(jobs, bands)
    except WorldRefusal as error:
        error.__cause__ = None
        error.__context__ = None
        raise


def _moved_cells(
    cells: tuple[WorkforceCell, ...], bands: _Bands
) -> tuple[WorkforceCell, ...]:
    lowest = _lowest_counts(bands)
    groups: dict[tuple[str, str], list[int]] = {}
    for index, cell in enumerate(cells):
        groups.setdefault((cell.activity, cell.size_band), []).append(index)
    destination = [cell.size_band for cell in cells]
    changed = False
    for (_activity, band), indices in groups.items():
        if band not in lowest:
            _refuse("SMALL_SHAPE")
        jobs = sum(cells[index].employees for index in indices)
        if jobs < lowest[band]:
            target = _placed(jobs, bands)
            changed = True
            for index in indices:
                destination[index] = target
    if not changed:
        return cells
    return tuple(
        cell
        if cell.size_band == destination[index]
        else replace(cell, size_band=destination[index])
        for index, cell in enumerate(cells)
    )


def _merge_key(cell: WorkforceCell) -> tuple[str, str, str, Decimal]:
    return (
        cell.occupation_group,
        cell.activity,
        cell.size_band,
        cell.salary_level_qar,
    )


def _merged(cells: tuple[WorkforceCell, ...]) -> tuple[WorkforceCell, ...]:
    held: list[WorkforceCell] = []
    place: dict[tuple[str, str, str, Decimal], int] = {}
    for cell in cells:
        key = _merge_key(cell)
        if key not in place:
            place[key] = len(held)
            held.append(cell)
            continue
        index = place[key]
        previous = held[index]
        held[index] = replace(
            previous,
            employees=previous.employees + cell.employees,
            row=min(previous.row, cell.row),
        )
    return tuple(held)
