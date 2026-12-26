"""Closed domains checked before assembly and marked for the output guard."""

import json
import re
from collections.abc import Sequence
from datetime import date
from functools import cache

from eii_custodian.conformance.constants import INTERNATIONAL_VISITORS
from eii_custodian.conformance.models import NationalityList
from eii_custodian.conformance.schema_check import Schema, load_schema, value_matches
from eii_custodian.linkage.refusals import raise_closed, raise_named
from eii_custodian.linkage.schemas import linked_schema

Row = dict[str, str]

_JOB_NEVER = frozenset(
    {
        "person_token",
        "group_token",
        "legal_entity_token",
        "establishment_token",
        "nationality_group",
    }
)
_RESIDENT_NEVER = frozenset(
    {
        "person_token",
        "group_token",
        "establishment_token",
    }
)


def load_contract(contract: str, table: str) -> Schema:
    """Load one contract schema. A read or parse failure is a closed reason."""
    held: Schema | None = None
    reason = ""
    try:
        held = load_schema(contract, table)
    except UnicodeDecodeError:
        reason = "SCHEMA_REJECTED"
    except json.JSONDecodeError:
        reason = "SCHEMA_REJECTED"
    except OSError:
        reason = "IO_FAILURE"
    except TypeError:
        reason = "SCHEMA_REJECTED"
    if held is None:
        raise_named(reason or "SCHEMA_REJECTED")
    return held


@cache
def occupation_pattern() -> re.Pattern[str]:
    """The employment contract's occupation_code pattern, used as written."""
    definition = _property("employment.v1", "employment_spell", "occupation_code")
    pattern = definition.get("pattern")
    if not isinstance(pattern, str):
        raise_closed("SCHEMA_REJECTED")
    return re.compile(pattern)


def occupation_accepted(code: str) -> bool:
    """An empty code is the null case. Any other code must match the contract."""
    if code == "":
        return True
    return occupation_pattern().fullmatch(code) is not None


def require_employment_closed(
    rows: Sequence[Row], nationality_groups: NationalityList
) -> None:
    """Refuse an employment nationality or occupation outside its closed domain."""
    allowed = _allowed(nationality_groups)
    for row in rows:
        nationality = row.get("nationality_group", "")
        if nationality not in allowed or nationality == INTERNATIONAL_VISITORS:
            raise_closed("SCHEMA_REJECTED")
        if not occupation_accepted(row.get("occupation_code", "")):
            raise_closed("SCHEMA_REJECTED")


def nationality_accepted(value: str, nationality_groups: NationalityList) -> bool:
    """Membership of the injected list, excluding the movement-only token."""
    if value == INTERNATIONAL_VISITORS:
        return False
    return value in _allowed(nationality_groups)


def month_accepted(month: str) -> bool:
    """A calendar month, the same check the spell path already applies."""
    if len(month) != 7 or month[4] != "-":
        return False
    try:
        date.fromisoformat(f"{month}-01")
    except ValueError:
        return False
    return True


def cell_accepted(value: str, *, resident: bool) -> bool:
    """Whether a cell matches the contract field it was copied from."""
    if resident:
        definition = _property("residence.v1", "residence", "residence_cell")
    else:
        definition = _property(
            "business_register.v1", "establishment", "registered_cell"
        )
    return value_matches(definition, value)


def days_accepted(value: str) -> bool:
    """Whether one wage day-count is inside the contract range."""
    definition = _property("wages.v1", "salary_record", "working_days")
    return value_matches(definition, value)


def job_marks(
    *,
    month: str,
    cell: str,
    occupation: str,
    wage_status: str,
    pay_from_money_rule: bool,
    days_from_contract: bool,
) -> frozenset[str]:
    """Columns of one assembled job row that passed their own closed domain."""
    marked: set[str] = set()
    if month_accepted(month):
        marked.add("month")
    if cell_accepted(cell, resident=False):
        marked.add("registered_cell")
    if occupation_accepted(occupation):
        marked.add("occupation_code")
    if pay_from_money_rule:
        marked.update(("net_salary", "basic_salary", "extra_income", "deductions"))
    if days_from_contract:
        marked.add("working_days")
    if _in_linked_enum("linked_job_month", "wage_status", wage_status):
        marked.add("wage_status")
    return frozenset(marked - _JOB_NEVER)


def resident_marks(
    *,
    month: str,
    cell: str,
    cell_status: str,
    housing_class: str,
    pay_from_money_rule: bool,
) -> frozenset[str]:
    """Columns of one assembled resident row that passed their own closed domain."""
    marked: set[str] = set()
    if month_accepted(month):
        marked.add("month")
    if cell_accepted(cell, resident=True):
        marked.add("residence_cell")
    if _in_linked_enum("linked_resident_month", "cell_status", cell_status):
        marked.add("cell_status")
    if _in_linked_enum("linked_resident_month", "housing_class", housing_class):
        marked.add("housing_class")
    if pay_from_money_rule:
        marked.add("net_salary")
    return frozenset(marked - _RESIDENT_NEVER)


def _allowed(nationality_groups: NationalityList) -> frozenset[str]:
    values = nationality_groups.values
    if values is None:
        return frozenset()
    return frozenset(values)


def _property(contract: str, table: str, name: str) -> Schema:
    schema = load_contract(contract, table)
    properties = schema.get("properties")
    if not isinstance(properties, dict):
        raise_closed("SCHEMA_REJECTED")
    definition = properties.get(name)
    if not isinstance(definition, dict):
        raise_closed("SCHEMA_REJECTED")
    return definition


def _in_linked_enum(table: str, name: str, value: str) -> bool:
    definition = linked_schema(table).get("properties")
    if not isinstance(definition, dict):
        return False
    column = definition.get(name)
    if not isinstance(column, dict):
        return False
    allowed = column.get("enum")
    return isinstance(allowed, list) and value in allowed
