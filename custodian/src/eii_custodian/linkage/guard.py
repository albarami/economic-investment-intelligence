"""The output guard. One failure means nothing is written."""

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from eii_custodian.conformance.identifiers import _translate
from eii_custodian.conformance.models import NationalityList
from eii_custodian.conformance.schema_check import row_errors
from eii_custodian.linkage.domains import nationality_accepted
from eii_custodian.linkage.refusals import LinkageRefusal
from eii_custodian.linkage.schemas import (
    JOB_TABLE,
    RESIDENT_TABLE,
    forbidden_attribute,
    linked_header,
    linked_schema,
)
from eii_custodian.linkage.tokens import unkeyed_hashes

TOKEN_FIELDS = frozenset(
    {
        "person_token",
        "group_token",
        "legal_entity_token",
        "establishment_token",
    }
)
TOKEN_TEXT = re.compile(r"^[0-9a-f]{64}$")
PAY_FIELDS = ("net_salary", "basic_salary", "extra_income", "deductions")
# Fixed per table. nationality_group and every token column stay out of both.
_JOB_PERMITTED_EXEMPT = frozenset(
    {
        "month",
        "registered_cell",
        "occupation_code",
        "net_salary",
        "basic_salary",
        "extra_income",
        "deductions",
        "working_days",
        "wage_status",
    }
)
_RESIDENT_PERMITTED_EXEMPT = frozenset(
    {
        "month",
        "residence_cell",
        "cell_status",
        "housing_class",
        "net_salary",
    }
)
_PERMITTED_EXEMPT = {
    JOB_TABLE: _JOB_PERMITTED_EXEMPT - TOKEN_FIELDS - frozenset({"nationality_group"}),
    RESIDENT_TABLE: _RESIDENT_PERMITTED_EXEMPT
    - TOKEN_FIELDS
    - frozenset({"nationality_group"}),
}
# Unicode dashes U+2010 to U+2015, minus sign U+2212, small and full-width hyphens.
_HYPHEN_FOLDS = {
    "\u2010": "-",
    "\u2011": "-",
    "\u2012": "-",
    "\u2013": "-",
    "\u2014": "-",
    "\u2015": "-",
    "\u2212": "-",
    "\ufe58": "-",
    "\ufe63": "-",
    "\uff0d": "-",
}
_HYPHEN_TABLE = str.maketrans(_HYPHEN_FOLDS)
Row = Mapping[str, str]
BodyIndex = Mapping[int, frozenset[str]]
Marks = Sequence[frozenset[str]]


@dataclass(frozen=True)
class Seen:
    """Every identifier and registration of one run, in the forms compared here."""

    hashes: frozenset[str] = field(repr=False)
    forms: frozenset[str] = field(repr=False)
    index: BodyIndex = field(repr=False)
    numbers: frozenset[str] = field(repr=False)


def seen_forms(
    seen_identifiers: frozenset[str], registration_numbers: frozenset[str]
) -> Seen:
    """Build the forms once. A run in parts compares every part with all of them."""
    return Seen(
        unkeyed_hashes(seen_identifiers.union(registration_numbers)),
        _seen_forms(seen_identifiers),
        _body_index(_bodies(seen_identifiers)),
        _registration_forms(registration_numbers),
    )


def guard(
    job_header: Sequence[str],
    job_rows: Sequence[Row],
    resident_header: Sequence[str],
    resident_rows: Sequence[Row],
    seen_identifiers: frozenset[str],
    registration_numbers: frozenset[str],
    nationality_groups: NationalityList,
    job_marks: Marks = (),
    resident_marks: Marks = (),
) -> None:
    """Refuse a linked row that leaks an identifier or breaks the schema.

    A mark exempts a column of one assembled row from the registration
    comparison only when that column is in the table's fixed permitted set.
    ``nationality_group`` and every token column are never exempt. A call
    that passes no marks exempts nothing.
    """
    check_headers(job_header, resident_header)
    seen = seen_forms(seen_identifiers, registration_numbers)
    guard_rows(JOB_TABLE, job_rows, seen, nationality_groups, job_marks)
    guard_rows(RESIDENT_TABLE, resident_rows, seen, nationality_groups, resident_marks)
    refuse_doubled(job_rows, resident_rows)


def refuse_doubled(job_rows: Sequence[Row], resident_rows: Sequence[Row]) -> None:
    """Refuse two linked rows that share a key of one table."""
    _unique(job_rows, ("person_token", "group_token", "month"), "DUPLICATE_JOB_MONTH")
    _unique(resident_rows, ("person_token", "month"), "DUPLICATE_RESIDENT_MONTH")


def canonical_form(value: str) -> str:
    """One form for both sides of every guard comparison.

    Unicode NFKC, the DAT-02 digit and space normalisation, then removal of
    every whitespace character and every format character (category Cf), then
    the hyphen look-alikes folded to ``-``, then case folding.
    """
    folded = unicodedata.normalize("NFKC", value)
    translated = _translate(folded)
    stripped = "".join(
        character
        for character in translated
        if not character.isspace() and unicodedata.category(character) != "Cf"
    )
    return stripped.translate(_HYPHEN_TABLE).casefold()


def contains_body(value: str, bodies: frozenset[str]) -> bool:
    """Return whether a cell holds a body, by windows of each body length.

    The result matches a substring test of every body. The window sets are built
    once per call, so a table scan does not grow with cells times bodies when
    the caller reuses one index.
    """
    return _cell_holds_body(value.casefold(), _body_index(bodies))


def check_headers(job_header: Sequence[str], resident_header: Sequence[str]) -> None:
    """Check both published headers, including when either table has no rows."""
    _header(JOB_TABLE, job_header)
    _header(RESIDENT_TABLE, resident_header)


def cell_holds_identifier(value: str, seen: Seen, *, token: bool) -> bool:
    """The guard's raw-identifier comparison, also used at the disk door."""
    folded = canonical_form(value)
    return folded in seen.forms or (
        not token and ("syn-" in folded or _cell_holds_body(folded, seen.index))
    )


def _header(table: str, header: Sequence[str]) -> None:
    expected = linked_header(table)
    if any(forbidden_attribute(table, name) for name in header):
        raise LinkageRefusal("FORBIDDEN_ATTRIBUTE")
    if any(name not in expected for name in header):
        raise LinkageRefusal("SCHEMA_REJECTED")
    if tuple(header) != expected:
        raise LinkageRefusal("HEADER_MISMATCH")


def _seen_forms(seen_identifiers: frozenset[str]) -> frozenset[str]:
    return frozenset(
        canonical_form(raw) for raw in seen_identifiers if canonical_form(raw)
    )


def _bodies(seen_identifiers: frozenset[str]) -> frozenset[str]:
    found: set[str] = set()
    for raw in seen_identifiers:
        parts = canonical_form(raw).split("-")
        if parts[0] == "syn" and len(parts) >= 3 and parts[2]:
            found.add(parts[2])
    return frozenset(found)


def _registration_forms(numbers: frozenset[str]) -> frozenset[str]:
    return frozenset(
        canonical_form(number) for number in numbers if canonical_form(number)
    )


def _body_index(bodies: frozenset[str]) -> dict[int, frozenset[str]]:
    grouped: dict[int, set[str]] = {}
    for body in bodies:
        grouped.setdefault(len(body.casefold()), set()).add(body.casefold())
    return {length: frozenset(group) for length, group in grouped.items()}


def _cell_holds_body(folded: str, index: BodyIndex) -> bool:
    empty = index.get(0, frozenset())
    if "" in empty:
        return True
    for length, group in index.items():
        if length == 0 or length > len(folded):
            continue
        for start in range(len(folded) - length + 1):
            if folded[start : start + length] in group:
                return True
    return False


def _holds_registration(
    table: str, row: Row, numbers: frozenset[str], exempt: frozenset[str]
) -> bool:
    """A registration equal to a cell the table does not permit to skip.

    A supplied mark is ignored unless the column is in the table's permitted
    set. Nationality and token columns are compared even when marked.
    """
    if not numbers:
        return False
    permitted = _PERMITTED_EXEMPT[table]
    for name, value in row.items():
        if name in exempt and name in permitted:
            continue
        if canonical_form(value) in numbers:
            return True
    return False


def _pay_fields(row: Row) -> None:
    if "wage_status" not in row:
        return
    filled = [name for name in PAY_FIELDS if row.get(name, "") != ""]
    if row["wage_status"] == "linked" and len(filled) != len(PAY_FIELDS):
        raise LinkageRefusal("LINKED_PAY_EMPTY")
    days_filled = row.get("working_days", "") != ""
    if row["wage_status"] == "no_wage" and (filled or days_filled):
        raise LinkageRefusal("UNPAID_PAY_FILLED")


def _exempt_at(table: str, marks: Marks, index: int) -> frozenset[str]:
    """The supplied marks that this table permits. Anything else is compared."""
    if index < len(marks):
        return marks[index] & _PERMITTED_EXEMPT[table]
    return frozenset()


def guard_rows(
    table: str,
    rows: Sequence[Row],
    seen: Seen,
    nationality_groups: NationalityList,
    marks: Marks,
) -> None:
    """Refuse one linked row of one table that leaks or breaks the schema."""
    schema = linked_schema(table)
    for row_index, row in enumerate(rows):
        for name in TOKEN_FIELDS:
            if name not in row:
                continue
            if TOKEN_TEXT.fullmatch(row[name]) is None:
                raise LinkageRefusal("TOKEN_LENGTH")
            if row[name] in seen.hashes:
                raise LinkageRefusal("UNKEYED_HASH")
        for name, value in row.items():
            if cell_holds_identifier(value, seen, token=name in TOKEN_FIELDS):
                raise LinkageRefusal("RAW_IDENTIFIER")
        if _holds_registration(
            table,
            row,
            seen.numbers,
            _exempt_at(table, marks, row_index),
        ):
            raise LinkageRefusal("RAW_IDENTIFIER")
        _pay_fields(row)
        if "nationality_group" in row and not nationality_accepted(
            row["nationality_group"], nationality_groups
        ):
            raise LinkageRefusal("SCHEMA_REJECTED")
        if row_errors(schema, dict(row)):
            raise LinkageRefusal("SCHEMA_REJECTED")


def _unique(rows: Sequence[Row], fields: tuple[str, ...], reason: str) -> None:
    seen: set[tuple[str, ...]] = set()
    for row in rows:
        key = tuple(row[field] for field in fields)
        if key in seen:
            raise LinkageRefusal(reason)
        seen.add(key)
