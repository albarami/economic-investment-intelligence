"""Custodian-only admission checks; passing these permits no release."""

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from typing import NoReturn

REASONS = frozenset(
    {"unplaced_rule_required", "unplaced_source", "unplaced_disclosure"}
)


class AdmissionRefusal(Exception):
    """Only a closed reason may leave this check."""

    def __init__(self, reason: str) -> None:
        if reason not in REASONS:
            raise ValueError("admission reason outside closed set")
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class Contribution:
    """One monthly vault contribution; pay is in riyals, without rounding."""

    person_token: str
    group_token: str
    net_salary: Decimal
    basic_salary: Decimal


def require_registered_cells(months: object) -> None:
    """Check all months of conformed establishment rows, before selection.

    Cells use the feed reader's text form; null or whitespace is unplaced.
    Passing this check permits no release and proves no source completeness.
    """
    if not isinstance(months, (list, tuple)) or not months:
        _refuse("unplaced_source")
    for rows in months:
        if not isinstance(rows, (list, tuple)) or not rows:
            _refuse("unplaced_source")
        for row in rows:
            if not isinstance(row, dict) or "registered_cell" not in row:
                _refuse("unplaced_source")
            cell = row["registered_cell"]
            if cell is not None and not isinstance(cell, str):
                _refuse("unplaced_source")
            if cell is None or not cell.strip():
                _refuse("unplaced_rule_required")


def _refuse(reason: str) -> NoReturn:
    """Clear even an enclosing caller's exception context before reraising."""
    try:
        raise AdmissionRefusal(reason) from None
    except AdmissionRefusal as error:
        error.__context__ = None
        raise


def _contributions(rows: object) -> Counter[Contribution]:
    """Admit exact vault tokens and finite Decimal riyals; never coerce pay."""
    if not isinstance(rows, (list, tuple)):
        _refuse("unplaced_source")
    for row in rows:
        if not (
            isinstance(row, Contribution)
            and isinstance(row.person_token, str)
            and row.person_token.strip()
            and isinstance(row.group_token, str)
            and row.group_token.strip()
            and isinstance(row.net_salary, Decimal)
            and row.net_salary.is_finite()
            and isinstance(row.basic_salary, Decimal)
            and row.basic_salary.is_finite()
        ):
            _refuse("unplaced_source")
    return Counter(rows)


def refuse_single_group_difference(
    left: list[Contribution] | tuple[Contribution, ...],
    right: list[Contribution] | tuple[Contribution, ...],
) -> None:
    """Compare two contribution multisets of the same month, inside the vault.

    Cancel each exact person/group/net/basic match once. Judge each side apart.
    Passing permits no release: two residual groups, dominance, thresholds and
    insider knowledge still require the full S5-T03 audit. No totals are output.
    """
    first, second = _contributions(left), _contributions(right)
    for residual in (first - second, second - first):
        if len({row.group_token for row in residual}) == 1:
            _refuse("unplaced_disclosure")
