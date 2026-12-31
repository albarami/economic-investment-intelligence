"""Handed calibration values; nothing in this module opens a file."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from types import MappingProxyType

from eii_custodian.worldgen.employment.constants import MEDIAN_DIVISOR
from eii_custodian.worldgen.employment.inputs import WorldRefusal


class CalibrationError(ValueError):
    """The calibration table cannot be used; the message names no value of it."""

    def __init__(self, code: str) -> None:
        super().__init__(code)


def _hidden(name: str) -> str:
    return f"{name}()"


@dataclass(frozen=True, slots=True, repr=False)
class CompanyCell:
    """One companies cell; `row` is its position among the data rows."""

    activity: str
    area: str
    size_band: str
    companies: int
    row: int

    def __repr__(self) -> str:
        return _hidden("CompanyCell")

    def __str__(self) -> str:
        return _hidden("CompanyCell")


@dataclass(frozen=True, slots=True, repr=False)
class WorkforceCell:
    """One workforce cell; `row` is its position among the data rows."""

    occupation_group: str
    activity: str
    size_band: str
    employees: int
    salary_level_qar: Decimal
    row: int

    def __repr__(self) -> str:
        return _hidden("WorkforceCell")

    def __str__(self) -> str:
        return _hidden("WorkforceCell")


@dataclass(frozen=True, slots=True, repr=False)
class ColumnDecl:
    """One column of a further table, in declared order."""

    name: str
    kind: str

    def __repr__(self) -> str:
        return _hidden("ColumnDecl")

    def __str__(self) -> str:
        return _hidden("ColumnDecl")


@dataclass(frozen=True, slots=True, repr=False)
class TableDecl:
    """One further table. The file name and columns come from the declaration."""

    role: str
    file_name: str
    columns: tuple[ColumnDecl, ...]
    expected_sha256: str | None = None
    period: str | None = None
    population: str | None = None

    def __repr__(self) -> str:
        return _hidden("TableDecl")

    def __str__(self) -> str:
        return _hidden("TableDecl")


@dataclass(frozen=True, slots=True, repr=False)
class DeclaredFormat:
    """Format properties handed with the table, never production defaults."""

    min_companies: int
    min_employees: int
    salary_rounding_unit: Decimal
    sha256: str
    further: tuple[TableDecl, ...] = ()
    pay_declaration: object = None
    pay_declaration_present: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "pay_declaration", self._freeze(self.pay_declaration))

    @staticmethod
    def _freeze(value: object) -> object:
        """Detach JSON containers without adding a recursive parsing limit."""
        pending: list[tuple[object, bool]] = [(value, False)]
        frozen: dict[int, object] = {}
        while pending:
            current, ready = pending.pop()
            if not isinstance(current, (dict, list)):
                continue
            if not ready:
                pending.append((current, True))
                children = current.values() if isinstance(current, dict) else current
                pending.extend((item, False) for item in children)
            elif isinstance(current, dict):
                frozen[id(current)] = MappingProxyType(
                    {key: frozen.get(id(item), item) for key, item in current.items()}
                )
            else:
                frozen[id(current)] = tuple(
                    frozen.get(id(item), item) for item in current
                )
        return frozen.get(id(value), value)

    def __repr__(self) -> str:
        return _hidden("DeclaredFormat")

    def __str__(self) -> str:
        return _hidden("DeclaredFormat")


@dataclass(frozen=True, slots=True, repr=False)
class CalibrationTable:
    """The two cell lists of a table that passed every rule, with their SHA-256."""

    companies: tuple[CompanyCell, ...]
    workforce: tuple[WorkforceCell, ...]
    sha256: dict[str, str]
    declared_format: DeclaredFormat
    sections: tuple[str, ...] = ()

    def __repr__(self) -> str:
        return _hidden("CalibrationTable")

    def __str__(self) -> str:
        return _hidden("CalibrationTable")


@dataclass(frozen=True, slots=True, repr=False)
class WorkerGroups:
    """Nationality-group keys and weights handed in as values."""

    keys: tuple[str, ...]
    weights: tuple[Fraction, ...]
    sha256: str

    def __repr__(self) -> str:
        return _hidden("WorkerGroups")

    def __str__(self) -> str:
        return _hidden("WorkerGroups")


def check_worker_groups(groups: WorkerGroups) -> None:
    """Refuse a WorkerGroups value that cannot serve the December stock."""
    keys = groups.keys
    if not keys:
        raise WorldRefusal("nationality_key")
    seen: set[str] = set()
    for key in keys:
        if (
            not isinstance(key, str)
            or not key
            or not key.strip()
            or key in ("other", "international_visitors")
            or key.startswith("invented_")
            or key in seen
        ):
            raise WorldRefusal("nationality_key")
        seen.add(key)
    if tuple(keys) != tuple(sorted(keys)):
        raise WorldRefusal("nationality_key")
    weights = groups.weights
    if len(weights) != len(keys):
        raise WorldRefusal("nationality_weights")
    if any(type(weight) is not Fraction for weight in weights):
        raise WorldRefusal("nationality_weights")
    if any(weight < 0 for weight in weights) or sum(weights, Fraction(0)) != 1:
        raise WorldRefusal("nationality_weights")


def rounded_median(values: list[Decimal], declared: DeclaredFormat) -> Decimal:
    """Exact central median, rounded to the injected unit with half-even ties."""
    if not values or any(not value.is_finite() for value in values):
        raise CalibrationError("median_values")
    ordered = sorted(Fraction(value) for value in values)
    middle = len(ordered) // MEDIAN_DIVISOR
    median = (
        ordered[middle]
        if len(ordered) % MEDIAN_DIVISOR
        else (ordered[middle - 1] + ordered[middle]) / MEDIAN_DIVISOR
    )
    return (
        Decimal(round(median / Fraction(declared.salary_rounding_unit)))
        * declared.salary_rounding_unit
    )
