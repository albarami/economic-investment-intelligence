"""Pure validation of the handed pay declaration and confirmation records."""

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType

from eii_custodian.worldgen.calibration.values import DeclaredFormat
from eii_custodian.worldgen.employment.inputs import WorldRefusal

_WORDS = {
    "percentile_method": ("as_tabulated",),
    "net_meaning": ("monthly_basic_plus_allowances_plus_overtime_minus_deductions",),
    "absent_group_rule": ("refuse", "nearest_wider_group_assumed"),
}
_ROLES = ("build_observer", "build_advisor")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


@dataclass(frozen=True, repr=False)
class ConfirmationRecord:
    """Handed confirmation only; this type reads no repository index."""

    key: str
    role: str
    date: str
    words: Mapping[str, str]

    def __post_init__(self) -> None:
        object.__setattr__(self, "words", MappingProxyType(dict(self.words)))


@dataclass(frozen=True, repr=False)
class PayDeclaration:
    """Checked words; no wider group is selected or supplied by this result."""

    percentile_method: str
    net_meaning: str
    absent_group_rule: str


def check_pay_declaration(
    declared: DeclaredFormat,
    records: Sequence[ConfirmationRecord],
    build_date: date,
) -> PayDeclaration:
    """Check absence first, then exact form and per-field confirmation matches."""
    if declared.pay_declaration is None:
        raise WorldRefusal("PAY_DECLARATION_REQUIRED")
    block = json.loads(declared.pay_declaration)
    if isinstance(block, Mapping) and not _WORDS.keys() <= block.keys():
        raise WorldRefusal("PAY_DECLARATION_REQUIRED")
    if not isinstance(block, Mapping) or set(block) != set(_WORDS):
        raise WorldRefusal("PAY_DECLARATION_INVALID")
    if type(build_date) is not date:
        raise WorldRefusal("PAY_DECLARATION_INVALID")
    index: dict[str, ConfirmationRecord] = {}
    for record in records:
        if (
            not isinstance(record, ConfirmationRecord)
            or not isinstance(record.key, str)
            or not record.key
            or record.key in index
        ):
            raise WorldRefusal("PAY_DECLARATION_INVALID")
        index[record.key] = record
    values: dict[str, str] = {}
    for field, allowed in _WORDS.items():
        value = _checked_field(block[field], field, allowed, index, build_date)
        if value is None:
            raise WorldRefusal("PAY_DECLARATION_INVALID")
        values[field] = value
    return PayDeclaration(**values)


def _checked_field(
    raw: object,
    field: str,
    allowed: tuple[str, ...],
    index: Mapping[str, ConfirmationRecord],
    build_date: date,
) -> str | None:
    if not isinstance(raw, Mapping) or set(raw) != {"value", "confirmed_by"}:
        return None
    value = raw["value"]
    confirmation = raw["confirmed_by"]
    if not isinstance(value, str) or value not in allowed:
        return None
    if not isinstance(confirmation, Mapping) or set(confirmation) != {
        "role",
        "date",
        "record",
    }:
        return None
    role, confirmed_date, key = (
        confirmation["role"],
        confirmation["date"],
        confirmation["record"],
    )
    if not isinstance(role, str) or role not in _ROLES:
        return None
    if not _date_valid(confirmed_date, build_date):
        return None
    if not isinstance(key, str) or not key or key not in index:
        return None
    record = index[key]
    if (
        record.role != role
        or record.date != confirmed_date
        or record.words.get(field) != value
    ):
        return None
    return value


def _date_valid(raw: object, build_date: date) -> bool:
    if not isinstance(raw, str) or _DATE.fullmatch(raw) is None:
        return False
    try:
        parsed = date.fromisoformat(raw)
    except ValueError:
        return False
    return parsed <= build_date
