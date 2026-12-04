"""Invented inputs; PO-S2-T29N16-01 behaviour and base-body coverage guards."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

import pytest
from custodian.tests.test_s2_t29_awards import profile
from custodian.tests.test_s2_t29_awards import row as award_row
from hypothesis import example, given
from hypothesis import strategies as st

from eii_custodian.publicdata.fetch import award_checks
from eii_custodian.publicdata.fetch.award_checks import normalise_name


def test_t1_registration_index_preserves_keys_names_and_order() -> None:
    """Behaviour: exact keys, blanks, duplicate names, order and fresh ownership."""
    registers = [
        {"registration": " SYN-reg ", "name": "SYN Padded"},
        {"registration": "", "name": "SYN Empty"},
        {"registration": " \t ", "name": "SYN Whitespace"},
        {"name": "SYN Missing"},
        {"registration": "SYN-reg-2"},
        {"registration": "SYN-reg", "name": "SYN Company"},
        {"registration": "SYN-reg", "name": "SYN Company"},
        {"registration": " SYN-reg ", "name": "SYN Later"},
    ]
    expected = {
        " SYN-reg ": ["SYN Padded", "SYN Later"],
        "SYN-reg-2": [""],
        "SYN-reg": ["SYN Company", "SYN Company"],
    }
    result = award_checks.registration_index(registers)
    assert result == expected
    assert list(result) == list(expected)
    another = award_checks.registration_index(registers)
    assert another is not result
    result["SYN-reg"].append("SYN Mutation")
    assert another == expected


def test_t2_both_callers_use_the_shared_index(monkeypatch: pytest.MonkeyPatch) -> None:
    """Behaviour: each caller delegates once with the original register object."""
    registers = [{"registration": "SYN-reg", "name": "SYN Company"}]
    calls = []
    real = award_checks.registration_index

    def spy(registers: Sequence[Mapping[str, str]]) -> dict[str, list[str]]:
        calls.append(registers)
        return real(registers)

    monkeypatch.setattr(award_checks, "registration_index", spy)
    match = award_checks.match_register([award_row()], profile(), registers)
    assert award_checks.double_space_only(match, profile(), registers) == 0
    assert len(calls) == 2
    assert all(argument is registers for argument in calls)


def test_t3_match_reasons_and_counts() -> None:
    """Coverage-only GUARD: fetch/award_checks.py::match_register."""
    registers = [
        {"registration": "SYN-reg", "name": "SYN Company"},
        {"registration": "SYN-ambiguous", "name": "SYN Company"},
        {"registration": "SYN-ambiguous", "name": "SYN Other"},
        {"registration": "SYN-duplicate", "name": "SYN Company"},
        {"registration": "SYN-duplicate", "name": "SYN Company"},
    ]
    cases = [
        ("SYN-absent", "SYN Company", "registration_unmatched"),
        ("", "SYN Company", "registration_unmatched"),
        ("SYN-ambiguous", "SYN Company", "registration_ambiguous"),
        ("SYN-duplicate", "SYN Company", "registration_ambiguous"),
        ("SYN-reg", "SYN Other", "name_mismatch"),
        ("SYN-reg", "", "name_mismatch"),
        ("SYN-reg", " syn  COMPANY! ", "matched"),
    ]
    rows = [
        dict(award_row(i), syn_reg=reg, syn_company=name)
        for i, (reg, name, _) in enumerate(cases)
    ]
    assert award_checks.match_register(rows, profile(), registers) == {
        "matched": 1,
        "unmatched": 6,
        "rows": [
            {"original": original, "reason": reason}
            for original, (_, _, reason) in zip(rows, cases, strict=True)
        ],
    }


_REGISTRATIONS = st.sampled_from(["", " ", "\t", " SYN-reg ", "SYN-reg", "SYN-reg-2"])
_NAMES = st.sampled_from(
    [
        "",
        " ",
        "SYN Company",
        "syn  COMPANY!",
        "SYN - Company",
        "SYN Other",
        "SYN.Company",
    ]
)
_REGISTERS = st.lists(
    st.fixed_dictionaries(
        {}, optional={"registration": _REGISTRATIONS, "name": _NAMES}
    ),
    max_size=6,
)
_ROWS = st.lists(
    st.fixed_dictionaries(
        {}, optional={"syn_reg": _REGISTRATIONS, "syn_company": _NAMES}
    ),
    max_size=8,
)


@given(registers=_REGISTERS, rows=_ROWS)
@example(
    registers=[
        {"registration": "SYN-reg", "name": "SYN Company"},
        {"registration": "SYN-reg", "name": "SYN Company"},
    ],
    rows=[{"syn_reg": "SYN-reg", "syn_company": "SYN Company"}],
)
def test_t4_base_body_equivalence(registers, rows) -> None:
    """Coverage-only GUARD: fetch/award_checks.py::double_space_only and match_register."""
    expected = _base_match_register(rows, profile(), registers)
    actual = award_checks.match_register(rows, profile(), registers)
    assert actual == expected
    assert award_checks.double_space_only(
        actual, profile(), registers
    ) == _base_double_space_only(expected, profile(), registers)


# Oracle bodies copied verbatim from c906661d; only the function names differ.
def _base_match_register(
    rows: Sequence[Mapping[str, str]],
    profile: Mapping[str, Any],
    registers: Sequence[Mapping[str, str]],
) -> dict[str, object]:
    """No name-only join; ambiguous registrations and disagreements stay unmatched."""
    by_registration: dict[str, list[str]] = {}
    for company in registers:
        registration = company.get("registration", "")
        if registration.strip():
            by_registration.setdefault(registration, []).append(company.get("name", ""))
    report: list[dict[str, object]] = []
    matched = 0
    for row in rows:
        registration = row.get(profile["registration"], "")
        names = by_registration.get(registration, [])
        name = normalise_name(row.get(profile["company"], ""))
        reason = "registration_unmatched"
        if registration.strip() and names:
            reason = "registration_ambiguous" if len(names) != 1 else "name_mismatch"
            if len(names) == 1 and name.strip() and name == normalise_name(names[0]):
                reason = "matched"
                matched += 1
        report.append({"original": dict(row), "reason": reason})
    return {"matched": matched, "unmatched": len(rows) - matched, "rows": report}


def _base_double_space_only(
    match: Mapping[str, object],
    profile: Mapping[str, Any],
    registers: Sequence[Mapping[str, str]],
) -> int:
    """OI-277: retain the receipt counter for remaining spacing-only mismatches.

    Post-punctuation whitespace collapse now resolves the planted double-space
    pair. This counter still reads only unmatched names with one registration
    candidate; only a count is returned, never a name.
    """
    by_registration: dict[str, list[str]] = {}
    for company in registers:
        registration = company.get("registration", "")
        if registration.strip():
            by_registration.setdefault(registration, []).append(company.get("name", ""))
    rows = match.get("rows")
    count = 0
    for item in rows if isinstance(rows, list) else ():
        if not isinstance(item, dict) or item.get("reason") != "name_mismatch":
            continue
        original = item.get("original")
        if not isinstance(original, dict):
            continue
        names = by_registration.get(original.get(profile["registration"], ""), [])
        if len(names) != 1:
            continue
        award = normalise_name(original.get(profile["company"], ""))
        listed = normalise_name(names[0])
        if award != listed and award.split() == listed.split() and award.split():
            count += 1
    return count
