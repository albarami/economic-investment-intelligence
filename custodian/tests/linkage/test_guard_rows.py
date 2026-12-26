"""Guard survivor plants with complete refusal messages."""

from collections.abc import Callable

import pytest
from fix1_support import JOB_HEADER, RESIDENT_HEADER, _job
from linkage_fixtures import WORKER_NATIONALITIES

from eii_custodian.linkage.guard import (
    TOKEN_FIELDS,
    _bodies,
    _cell_holds_body,
    _pay_fields,
    canonical_form,
    guard,
)
from eii_custodian.linkage.refusals import LinkageRefusal


def _refusal(call: Callable[[], object], expected: str) -> None:
    with pytest.raises(LinkageRefusal) as caught:
        call()
    assert str(caught.value) == expected


def test_resident_extra_nationality_is_closed() -> None:
    """Survivor 20: malformed resident input still receives a closed refusal."""
    _refusal(
        lambda: guard(
            JOB_HEADER,
            (),
            RESIDENT_HEADER,
            ({"nationality_group": "invented_group_alpha"},),
            frozenset(),
            frozenset(),
            WORKER_NATIONALITIES,
        ),
        "SCHEMA_REJECTED",
    )


def test_format_characters_are_removed() -> None:
    """Survivors 21-24: NFKC does not itself remove format characters."""
    assert canonical_form("A\u200b B\tC") == "abc"


def test_non_synthetic_body_is_not_indexed() -> None:
    """Survivor 25: three segments alone do not establish a synthetic prefix."""
    assert _bodies(frozenset({"invented-prefix-body"})) == frozenset()


def test_one_character_body_matches() -> None:
    """Survivor 27: a one-character body is a substring too."""
    assert _cell_holds_body("abc", {1: frozenset({"b"})}) is True


def test_long_body_does_not_stop_short_body_search() -> None:
    """Survivor 28: insertion order places an impossible length before a match."""
    assert (
        _cell_holds_body("abc", {5: frozenset({"abcde"}), 1: frozenset({"b"})}) is True
    )


def test_missing_pay_field_is_empty() -> None:
    """Survivors 31-33: missing deductions do not count as filled pay."""
    row = _job()
    del row["deductions"]
    _refusal(lambda: _pay_fields(row), "LINKED_PAY_EMPTY")


def test_missing_days_on_unpaid_row_is_empty() -> None:
    """Survivors 34-36: an omitted day field is not a filled field."""
    row = _job(
        wage_status="no_wage",
        net_salary="",
        basic_salary="",
        extra_income="",
        deductions="",
    )
    del row["working_days"]
    assert _pay_fields(row) is None


def test_empty_marks_do_not_grant_exemptions() -> None:
    """Survivor 37: permitted columns still require an actual mark."""
    _refusal(
        lambda: guard(
            JOB_HEADER,
            (_job(),),
            RESIDENT_HEADER,
            (),
            frozenset(),
            frozenset({"42"}),
            WORKER_NATIONALITIES,
            (frozenset(),),
        ),
        "RAW_IDENTIFIER",
    )


def test_missing_token_does_not_stop_other_token_checks() -> None:
    """Survivor 38: independent of the process's frozenset iteration order."""
    # Omit the first visited token, poison every remaining token. The check
    # must reach TOKEN_LENGTH before the later missing-column schema check.
    first, *remaining = TOKEN_FIELDS
    row = _job()
    del row[first]
    row.update({name: "invented-bad-token" for name in remaining})
    _refusal(
        lambda: guard(
            JOB_HEADER,
            (row,),
            RESIDENT_HEADER,
            (),
            frozenset(),
            frozenset(),
            WORKER_NATIONALITIES,
        ),
        "TOKEN_LENGTH",
    )
