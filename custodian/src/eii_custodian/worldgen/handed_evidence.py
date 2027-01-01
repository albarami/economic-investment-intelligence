"""Which of the three declared families the handed values speak of (S4-T11).

One place for both sides of the boundary: the assembler leaves a family out by
these rules, and the fit's door holds every reader to the same rules. Both read
the handed values once, into a settled copy, and go on with that copy alone.
"""

from __future__ import annotations

import sys
from collections.abc import Iterable, Mapping
from dataclasses import fields, is_dataclass, replace
from datetime import date, datetime
from decimal import Decimal
from fractions import Fraction
from functools import cache
from types import MappingProxyType, UnionType
from typing import Any, Union, cast, get_args, get_origin, get_type_hints

from eii_custodian.worldgen.calibration.fit import CalibrationFitError, FitInputs
from eii_custodian.worldgen.calibration.further import FurtherInputs, FurtherTable
from eii_custodian.worldgen.calibration.selection import (
    CENSUS_SOURCE,
    SHARE_SOURCE,
    SIZE_SOURCE,
    WAGE_SOURCES,
    Anchor,
    Selection,
    SourceChain,
)
from eii_custodian.worldgen.family_declarations import FAMILIES

MEAN = "mean"
NATIONALITY_TABLE, SALARY_TABLE, GENDER_TABLE = (
    "nationality_mix",
    "salary_spread",
    "gender_mix",
)
PUBLIC_NATIONALITY = frozenset({"qatari", "non_qatari"})
SHARES, STOCK_GROUPS = "nationality_share", "employment.stock._groups"
_MEANS, _SIZE = frozenset({"MEANS"}), frozenset({"SIZE"})
_NATIONALITY = frozenset({"NATIONALITY"})
# A figure is known by its consumer, its source and its measure together, as the
# selection writes them. Any other figure may speak of any of the three families,
# so it counts as all of them. The census total alone speaks of none.
FIGURE_FAMILIES: Mapping[tuple[str, str, str], frozenset[str]] = MappingProxyType(
    {
        **{("pay", source, "monthly_average_wage"): _MEANS for source in WAGE_SOURCES},
        **{("pay", SALARY_TABLE, basis): _MEANS for basis in (MEAN, "basic", "net")},
        ("size", SIZE_SOURCE, "establishments"): _SIZE,
        ("size", SIZE_SOURCE, "employees"): _SIZE,
        (SHARES, SHARE_SOURCE, "employees"): _NATIONALITY,
        (SHARES, SHARE_SOURCE, SHARES): _NATIONALITY,
        (STOCK_GROUPS, NATIONALITY_TABLE, "employees"): _NATIONALITY,
        (STOCK_GROUPS, NATIONALITY_TABLE, SHARES): _NATIONALITY,
        ("census", CENSUS_SOURCE, "establishments"): frozenset(),
    }
)
# For each further table the kinds of column that it holds, and those that would
# make it another table.
TABLE_KINDS = MappingProxyType(
    {
        NATIONALITY_TABLE: (
            {"activity", "category", "whole"},
            {"occupation_group", "measure", "amount", "share"},
        ),
        SALARY_TABLE: ({"measure", "amount"}, {"category", "whole", "share"}),
        GENDER_TABLE: (
            {"occupation_group", "activity", "category"},
            {"measure", "amount", "percentile"},
        ),
    }
)
_LEAVES = frozenset(
    {str, bytes, bool, int, Decimal, Fraction, date, datetime, type(None)}
)
_MAPPINGS = frozenset({dict, MappingProxyType})
_OPEN = object()


def settled[Value](value: Value, form: object) -> Value:
    """Read a handed value once and return what was read.

    Every field holds exactly the type that its record declares: a tuple is a
    tuple of its declared members, a text is a plain text. A view of a mapping is
    copied, so nothing behind it can answer differently later. Anything else is
    refused: an iterator, a subclass, a value that holds itself.
    """
    try:
        copy = _copied(value, {})
        if _formed(copy, form):
            return cast("Value", copy)
    except Exception:
        pass
    raise CalibrationFitError("FIT_INPUT")


@cache
def _declared(kind: type) -> Mapping[str, object]:
    # One module names this type for the type check alone; it is given here, and
    # a name that the module itself holds always comes first.
    names = {"SourceChain": SourceChain, **vars(sys.modules[kind.__module__])}
    return MappingProxyType(get_type_hints(kind, localns=names))


def _formed(value: object, form: object) -> bool:
    """A copy has exactly the declared type, down to the members it holds."""
    kind, origin, parts = type(value), get_origin(form), get_args(form)
    if origin in (Union, UnionType):
        return any(_formed(value, part) for part in parts)
    if origin is tuple:
        if kind is not tuple:
            return False
        members = cast("tuple[object, ...]", value)
        if parts[-1] is Ellipsis:
            return all(_formed(member, parts[0]) for member in members)
        return len(members) == len(parts) and all(
            _formed(member, part) for member, part in zip(members, parts, strict=True)
        )
    if origin is frozenset:
        return kind is frozenset and all(
            _formed(member, parts[0]) for member in cast("frozenset[object]", value)
        )
    if origin in (Mapping, dict):
        return kind in (_MAPPINGS if origin is Mapping else {dict}) and all(
            _formed(key, parts[0]) and _formed(held, parts[1])
            for key, held in cast("Mapping[object, object]", value).items()
        )
    if form in _LEAVES or (isinstance(form, type) and is_dataclass(form)):
        return kind is form
    return True


def _copied(
    value: object, seen: dict[int, tuple[object, object]], *, listed: bool = False
) -> object:
    """Read each object once: a second place gets the copy of the first."""
    kind = type(value)
    if kind in _LEAVES:
        return value
    if kind is list and not listed:
        raise CalibrationFitError("FIT_INPUT")
    if id(value) in seen:
        _value, done = seen[id(value)]
        # It is read at this moment, so it stands inside itself.
        if done is _OPEN:
            raise CalibrationFitError("FIT_INPUT")
        return done
    # The value is kept beside its copy, so that its number stays its own.
    seen[id(value)] = (value, _OPEN)
    copy: object
    if kind in (tuple, frozenset, list):
        members = tuple(cast("Iterable[object]", value))
        copies = tuple(_copied(member, seen) for member in members)
        whole = frozenset if kind is frozenset else tuple
        copy = value if _same(members, copies) else whole(copies)
    elif kind in _MAPPINGS:
        copy = _copied_mapping(cast("Mapping[object, object]", value), seen)
    elif is_dataclass(kind) and kind.__module__.startswith("eii_custodian."):
        record = cast("Any", value)
        changed = {}
        for name in (field.name for field in fields(record)):
            held = getattr(record, name)
            settled_field = _copied(held, seen)
            if not _formed(settled_field, _declared(kind)[name]):
                raise CalibrationFitError("FIT_INPUT")
            if settled_field is not held:
                changed[name] = settled_field
        copy = replace(record, **changed) if changed else record
    else:
        raise CalibrationFitError("FIT_INPUT")
    seen[id(value)] = (value, copy)
    return copy


def _copied_mapping(
    value: Mapping[object, object], seen: dict[int, tuple[object, object]]
) -> object:
    """A plain dictionary as it is, a view as a view of a copy of its own."""
    read = tuple(value.items())
    copies = {}
    for key, held in read:
        if type(key) not in _LEAVES:
            raise CalibrationFitError("FIT_INPUT")
        # A document read back from its file holds its rows as plain lists.
        copies[key] = _copied(held, seen, listed=True)
    if type(value) is MappingProxyType:
        return MappingProxyType(copies)
    return value if _same((v for _k, v in read), copies.values()) else copies


def _same(before: Iterable[object], after: Iterable[object]) -> bool:
    return all(one is other for one, other in zip(before, after, strict=True))


def figure_families(*figures: Anchor) -> frozenset[str]:
    """The families that these figures speak of, by their whole identity."""
    return frozenset().union(*(_one_figure(figure) for figure in figures))


def _one_figure(figure: Anchor) -> frozenset[str]:
    if figure.chain is None or figure.chain.source_id != figure.source_id:
        return FAMILIES
    found = FIGURE_FAMILIES.get(
        (figure.consumer, figure.source_id, figure.measure), FAMILIES
    )
    # The census total has no class: with one it is a figure of a size.
    if not found and (figure.class_label or figure.group):
        return FAMILIES
    return found


def nationality_figure(figure: Anchor) -> bool:
    """A share or a count of a nationality, under either of its two consumers."""
    return figure.measure == SHARES or figure.consumer in (SHARES, STOCK_GROUPS)


def finer_nationality(
    pairs: Iterable[tuple[Anchor, Anchor]], anchors: Iterable[Anchor]
) -> bool:
    """A pair splits a nationality finer than any public figure does.

    A figure of the private table opens no group, whatever origin it names.
    """
    public = PUBLIC_NATIONALITY | {
        anchor.group
        for anchor in anchors
        if anchor.origin == "public"
        and anchor.source_id == SHARE_SOURCE
        and _one_figure(anchor) == _NATIONALITY
    }
    return any(
        one.group != other.group or one.group not in public
        for one, other in pairs
        if nationality_figure(one) or nationality_figure(other)
    )


def selection_finer(selection: Selection) -> bool:
    pairs = ((check.public, check.private) for check in selection.checks)
    return finer_nationality(pairs, selection.anchors)


def handed_finer(inputs: FitInputs) -> bool:
    """The same rule for the selections and the pairs that a producer hands in."""
    held = [
        evidence.selection
        for evidence in (inputs.public_size, inputs.pay)
        if evidence is not None
    ]
    anchors = [anchor for selection in held for anchor in selection.anchors]
    pairs = ((public, private) for public, private, _check, _policy in inputs.matches)
    return any(map(selection_finer, held)) or finer_nationality(pairs, anchors)


def selection_families(selection: Selection) -> frozenset[str]:
    """The families of all anchors and of both sides of every check."""
    figures = list(selection.anchors)
    for check in selection.checks:
        figures += [check.public, check.private]
    return figure_families(*figures)


def measure_column(further: FurtherInputs) -> str:
    """The one declared column that says what a row of the salary table holds."""
    tables = [
        (NATIONALITY_TABLE, further.nationality),
        (SALARY_TABLE, further.salary),
        (GENDER_TABLE, further.gender.table),
    ]
    for role, table in tables:
        if table is not None:
            _require_table(role, table)
    (measure,) = (c.name for c in further.salary.columns if c.kind == "measure")
    return measure


def _require_table(role: str, table: FurtherTable) -> None:
    """Each table stands in its own place and holds the columns it declares."""
    names = [column.name for column in table.columns]
    kinds = [column.kind for column in table.columns]
    needed, foreign = TABLE_KINDS[role]
    # A gender table holds counts or shares, never both and never neither.
    weights = kinds.count("whole") + kinds.count("share")
    if (
        table.role != role
        or len(set(names)) != len(names)
        or any(kinds.count(kind) != 1 for kind in needed)
        or foreign.intersection(kinds)
        or (role == GENDER_TABLE and weights != 1)
        or any(set(row) != set(names) for row in table.rows)
    ):
        raise CalibrationFitError("FIT_INPUT")


def further_families(further: FurtherInputs) -> frozenset[str]:
    """Rows of nationality, and the rows of a mean in the salary table."""
    measure = measure_column(further)
    found = {"NATIONALITY"} if further.nationality.rows else set()
    if any(row[measure] == MEAN for row in further.salary.rows):
        found.add("MEANS")
    return frozenset(found)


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
    measure = measure_column(further)
    if "NATIONALITY" in left_out:
        further = replace(further, nationality=replace(further.nationality, rows=()))
    if "MEANS" in left_out:
        rows = tuple(row for row in further.salary.rows if row[measure] != MEAN)
        further = replace(further, salary=replace(further.salary, rows=rows))
    return further
