"""Which of the three declared families the handed values speak of (S4-T11).

One place for both sides of the boundary: the assembler leaves a family out by
these rules, and the fit's door holds every reader to the same rules.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import fields, is_dataclass, replace
from datetime import date, datetime
from decimal import Decimal
from fractions import Fraction
from types import MappingProxyType
from typing import cast

from eii_custodian.worldgen.calibration.fit import CalibrationFitError, FitInputs
from eii_custodian.worldgen.calibration.further import FurtherInputs, FurtherTable
from eii_custodian.worldgen.calibration.selection import Anchor, Selection
from eii_custodian.worldgen.family_declarations import FAMILIES

MEAN = "mean"
# A figure is known by its consumer and its measure together. Any other pair may
# speak of any of the three families, so it counts as all of them.
FIGURE_FAMILIES = MappingProxyType(
    {
        ("pay", "monthly_average_wage"): frozenset({"MEANS"}),
        ("pay", MEAN): frozenset({"MEANS"}),
        ("pay", "basic"): frozenset({"MEANS"}),
        ("pay", "net"): frozenset({"MEANS"}),
        ("size", "establishments"): frozenset({"SIZE"}),
        ("size", "employees"): frozenset({"SIZE"}),
        ("nationality_share", "employees"): frozenset({"NATIONALITY"}),
        ("nationality_share", "nationality_share"): frozenset({"NATIONALITY"}),
        ("employment.stock._groups", "employees"): frozenset({"NATIONALITY"}),
        ("employment.stock._groups", "nationality_share"): frozenset({"NATIONALITY"}),
        ("census", "establishments"): frozenset(),
    }
)
_LEAVES = frozenset(
    {str, bytes, bool, int, Decimal, Fraction, date, datetime, type(None)}
)
_MEMBERS = frozenset({tuple, frozenset})
_MAPPINGS = frozenset({dict, MappingProxyType})


def require_plain(*values: object) -> None:
    """Refuse a value that could read differently the second time.

    Only exact types of a closed list and the records of this package may stand
    anywhere in the evidence: no iterator and no subclass of any of them. A plain
    list may stand as a value of a mapping alone, the form of a stored document.
    """
    waiting = list(values)
    while waiting:
        value = waiting.pop()
        kind = type(value)
        if kind in _LEAVES:
            continue
        if kind in _MEMBERS:
            waiting.extend(cast("Iterable[object]", value))
        elif kind in _MAPPINGS:
            document = cast("Mapping[object, object]", value)
            for key, held in document.items():
                # A document read back from its file holds its rows as plain lists.
                waiting += [key, tuple(held) if type(held) is list else held]
        elif is_dataclass(kind) and kind.__module__.startswith("eii_custodian."):
            waiting.extend(getattr(value, field.name) for field in fields(kind))
        else:
            raise CalibrationFitError("FIT_INPUT")


def figure_families(*figures: Anchor) -> frozenset[str]:
    """The families that these figures speak of, by consumer and measure."""
    return frozenset().union(
        *(FIGURE_FAMILIES.get((f.consumer, f.measure), FAMILIES) for f in figures)
    )


def selection_families(selection: Selection) -> frozenset[str]:
    """The families of all anchors and of both sides of every check."""
    figures = list(selection.anchors)
    for check in selection.checks:
        figures += [check.public, check.private]
    return figure_families(*figures)


def further_families(further: FurtherInputs) -> frozenset[str]:
    """Rows of nationality, and a mean in any of the further tables."""
    found = {"NATIONALITY"} if further.nationality.rows else set()
    tables = (further.nationality, further.salary, further.gender.table)
    if any(_has_mean(table) for table in tables if table is not None):
        found.add("MEANS")
    return frozenset(found)


def _has_mean(table: FurtherTable) -> bool:
    return any(MEAN in row.values() for row in table.rows)


def handed_families(inputs: FitInputs) -> frozenset[str]:
    """The checks that the handed values speak of, whatever field holds them."""
    found = {check_id for check_id, _values in inputs.shares}
    found |= {evidence.check_id for evidence in inputs.fixed}
    for public, private, check_id, _policy in inputs.matches:
        found |= {check_id} | figure_families(public, private)
    further = [inputs.further]
    if inputs.public_size is not None:
        found |= {"SIZE"} | selection_families(inputs.public_size.selection)
    if inputs.pay is not None:
        further.append(inputs.pay.further)
        found |= selection_families(inputs.pay.selection)
        if inputs.pay.admissions:
            found.add("MEANS")
    for item in further:
        if item is not None:
            found |= further_families(item)
    return frozenset(found)


def declared_selection(selection: Selection, undeclared: Iterable[str]) -> Selection:
    """The selection without a figure of a family that nobody declared."""
    left_out = frozenset(undeclared)
    return replace(
        selection,
        anchors=tuple(
            anchor
            for anchor in selection.anchors
            if not figure_families(anchor) & left_out
        ),
        checks=tuple(
            check
            for check in selection.checks
            if not figure_families(check.public, check.private) & left_out
        ),
    )


def declared_further(
    further: FurtherInputs, undeclared: Iterable[str]
) -> FurtherInputs:
    """The further tables without the rows of a family that nobody declared.

    The percentiles of basic and net pay and the gender state stay as they are.
    """
    left_out = frozenset(undeclared)
    if "NATIONALITY" in left_out:
        further = replace(further, nationality=replace(further.nationality, rows=()))
    if "MEANS" in left_out:
        rows = tuple(row for row in further.salary.rows if MEAN not in row.values())
        further = replace(further, salary=replace(further.salary, rows=rows))
    return further
