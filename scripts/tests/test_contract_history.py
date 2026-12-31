"""The check of contract changes of decision 0311, on invented histories only."""

from __future__ import annotations

import json
from pathlib import Path

import contract_history_cases as cases
import pytest

import contract_history as check

CLOSED = frozenset(
    {
        "base_missing",
        "history_short",
        "contracts_missing",
        "object_unreadable",
        "major",
        "unclassified",
        "unknown_form",
        "comparison_error",
        "list_unknown_key",
        "list_missing_key",
        "entry_duplicate",
        "entry_disagree",
        "entry_unmatched",
        "entry_altered",
        "entry_removed",
        "entry_no_reason",
        "entry_no_ruling",
        "entry_unknown_kind",
        "entry_major",
        "entry_used_again",
        "new_text_before_omitted",
        "new_text_null_but_stood",
        "new_text_other_base",
        "new_text_history_short",
        "new_text_unreadable",
        "new_text_beside_removal",
        "new_text_beside_major",
        "readers_missing",
        "registry_unbound",
        "second_registry_unbound",
        "minor",
        "field_removed",
        "field_renamed",
        "type_changed",
        "closed_added",
        "null_tightened",
        "semantics_changed",
        "key_changed",
        "table_added",
        "file_removed",
        "record_removed",
    }
)


def plant_list(case: cases.Case, payload: bytes | None = None) -> None:
    path = case.repository / cases.LIST
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
        payload if payload is not None else cases.list_payload(case.entries)
    )


def judged(
    case: cases.Case, payload: bytes | None = None
) -> tuple[int, tuple[str, ...], int]:
    plant_list(case, payload)
    return check.judge(case.repository, case.base, case.candidate)


def reasons(lines: tuple[str, ...]) -> frozenset[str]:
    found = set()
    for line in lines:
        token = line.rsplit(" ", 1)[-1]
        found.add(token)
        assert token in CLOSED, line
        assert "Traceback" not in line
        assert "Invented" not in line
    return frozenset(found)


def refuse_with(case: cases.Case, reason: str, payload: bytes | None = None) -> None:
    code, lines, _count = judged(case, payload)
    assert code == 1
    assert reason in reasons(lines)


@pytest.mark.parametrize("name", cases.MAJOR_CHANGES)
def test_group1_a_major_form_change_refuses(tmp_path: Path, name: str) -> None:
    case = cases.major_change(tmp_path, name)
    code, lines, count = judged(case)
    assert code == 1 and count >= 1
    assert "major" in reasons(lines)


def test_group1_a_changed_meaning_refuses(tmp_path: Path) -> None:
    refuse_with(cases.text_change(tmp_path), "unclassified")


def test_group2_a_tightened_null_rule_refuses(tmp_path: Path) -> None:
    refuse_with(cases.major_change(tmp_path, "null rule tightened"), "major")


def test_group2_a_changed_reference_period_refuses(tmp_path: Path) -> None:
    refuse_with(cases.text_change(tmp_path, cases.PERIOD_TEXT), "unclassified")


def test_group3_a_registry_key_alone_refuses(tmp_path: Path) -> None:
    case = cases.registry_key_only(tmp_path)
    code, lines, _count = judged(case)
    assert code == 1
    assert "major" in reasons(lines)
    assert any(cases.REGISTRY in line for line in lines)


def test_group4_minor_and_unclassified_are_both_named(tmp_path: Path) -> None:
    case = cases.minor_and_unclassified(tmp_path)
    code, lines, _count = judged(case)
    named = reasons(lines)
    assert code == 1
    assert "unclassified" in named
    assert "minor" in named or any(
        "field_added" in line or "note" in line for line in lines
    )


def test_group4_unclassified_and_major_are_both_named(tmp_path: Path) -> None:
    case = cases.unclassified_and_major(tmp_path)
    code, lines, _count = judged(case)
    named = reasons(lines)
    assert code == 1
    assert "major" in named and "unclassified" in named


def test_group5_a_changed_text_without_an_entry_refuses(tmp_path: Path) -> None:
    refuse_with(cases.text_change(tmp_path), "unclassified")


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        (cases.USED_AGAIN, "entry_unmatched"),
        ("another file", "entry_unmatched"),
        ("sum before altered", "entry_unmatched"),
        ("sum after altered", "entry_unmatched"),
        ("no change in any commit", "entry_unmatched"),
        ("two that contradict", "entry_disagree"),
        ("says major", "entry_major"),
        ("unknown kind", "entry_unknown_kind"),
        ("no reason", "entry_no_reason"),
        ("no ruling of a person", "entry_no_ruling"),
    ],
)
def test_group5_each_fault_of_an_entry(tmp_path: Path, name: str, reason: str) -> None:
    refuse_with(cases.entry_fault(tmp_path, name), reason)


def test_group5_an_entry_used_again_for_another_text(tmp_path: Path) -> None:
    refuse_with(cases.reused_entry(tmp_path), "entry_used_again")


def test_group5_two_entries_for_one_change(tmp_path: Path) -> None:
    refuse_with(cases.two_entries_for_one_change(tmp_path), "entry_duplicate")


def test_group5_an_unknown_key_refuses_the_list(tmp_path: Path) -> None:
    case = cases.text_with_entry(tmp_path)
    payload = cases.list_payload(case.entries, extra={"extra": "no"})
    refuse_with(case, "list_unknown_key", payload)


def test_group5_a_missing_key_refuses_the_list(tmp_path: Path) -> None:
    case = cases.text_with_entry(tmp_path)
    payload = cases.list_payload(case.entries, omit="ruling")
    refuse_with(case, "list_missing_key", payload)


def test_group5_an_entry_altered_since_the_base(tmp_path: Path) -> None:
    refuse_with(cases.entry_altered_since_base(tmp_path), "entry_altered")


def test_group5_an_entry_taken_out_since_the_base(tmp_path: Path) -> None:
    refuse_with(cases.entry_taken_out_since_base(tmp_path), "entry_removed")


def test_group6_a_valid_entry_passes_and_the_next_request_too(tmp_path: Path) -> None:
    first = cases.text_with_entry(tmp_path)
    code, lines, _count = judged(first)
    assert code == 0
    later = cases.later_request_without_change(tmp_path)
    code, lines, _count = judged(later)
    assert code == 0
    assert lines == ()


def test_group7_minor_beside_a_major_form_refuses(tmp_path: Path) -> None:
    case = cases.minor_beside_major_form(tmp_path)
    code, lines, _count = judged(case)
    assert code == 1
    assert "major" in reasons(lines)


def test_group8_a_second_release_folder_refuses(tmp_path: Path) -> None:
    refuse_with(cases.second_release_folder(tmp_path), "registry_unbound")


def test_group8_a_second_unbound_registry_refuses(tmp_path: Path) -> None:
    refuse_with(cases.second_unbound_registry(tmp_path), "second_registry_unbound")


@pytest.mark.parametrize(
    ("name", "answer", "reason"),
    [
        ("no evidence of its readers", 1, "readers_missing"),
        ("nobody reads it", 0, "minor"),
        ("the base reads it", 1, "major"),
        ("only the candidate reads it", 0, "minor"),
    ],
)
def test_group9_an_added_table(
    tmp_path: Path, name: str, answer: int, reason: str
) -> None:
    case = cases.added_table_readers(tmp_path, name)
    code, lines, _count = judged(case)
    assert code == answer
    if answer == 1:
        assert reason in reasons(lines)


def test_group10_a_short_history_refuses(tmp_path: Path) -> None:
    refuse_with(cases.short_history(tmp_path), "history_short")


def test_group10_a_missing_base_refuses(tmp_path: Path) -> None:
    refuse_with(cases.missing_base(tmp_path), "base_missing")


def test_group10_a_moved_request_is_held_against_its_present_base(
    tmp_path: Path,
) -> None:
    left, present = cases.moved_request(tmp_path)
    code, lines, _count = judged(left)
    assert code == 1 and "major" in reasons(lines)
    code, _lines, _count = judged(present)
    assert code == 0


def test_group10_the_first_parent_on_the_base_branch(tmp_path: Path) -> None:
    case, second = cases.merge_on_the_base_branch(tmp_path)
    named = check.name_base(
        case.repository, case.candidate, on_base_branch=True, base_branch="main"
    )
    assert named == case.base
    assert named != second
    code, lines, _count = judged(case)
    assert code == 1 and "major" in reasons(lines)


def test_group10_a_commit_without_contracts_refuses(tmp_path: Path) -> None:
    refuse_with(cases.commit_without_contracts(tmp_path), "contracts_missing")


def test_group10_an_unreadable_object_refuses(tmp_path: Path) -> None:
    refuse_with(cases.unreadable_object(tmp_path), "object_unreadable")


def test_n2_the_working_tree_is_not_the_commit(tmp_path: Path) -> None:
    case = cases.tree_differs_from_commit(tmp_path)
    code, lines, _count = judged(case)
    assert code == 1 and "major" in reasons(lines)


@pytest.mark.parametrize(
    ("kind", "answer", "reason"),
    [
        ("good", 0, "minor"),
        ("left-out before", 1, "new_text_before_omitted"),
        ("stood empty at the base", 1, "new_text_null_but_stood"),
        ("another base", 1, "new_text_other_base"),
        ("beside a removed text", 1, "new_text_beside_removal"),
        ("beside a renamed text", 1, "new_text_beside_removal"),
        ("beside a major change", 1, "new_text_beside_major"),
    ],
)
def test_group11_each_case_of_a_new_text(
    tmp_path: Path, kind: str, answer: int, reason: str
) -> None:
    case = cases.new_semantics(tmp_path, kind)
    payload = None
    if kind == "left-out before":
        payload = json.dumps(
            [
                {
                    "file": cases.TEXT,
                    "after_sha256": cases.digest(cases.NEW_BYTES),
                    "kind": "minor",
                    "reason": "A new invented semantics text",
                    "ruling": "Invented ruling 1 of an invented person",
                    "base": case.base,
                }
            ]
        ).encode()
    code, lines, _count = judged(case, payload)
    assert code == answer
    if answer == 1:
        assert reason in reasons(lines)


def test_group11_null_while_the_history_is_short(tmp_path: Path) -> None:
    refuse_with(cases.new_semantics_short_history(tmp_path), "history_short")


def test_group12_an_error_of_the_comparison_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = cases.one_change(tmp_path, cases.start(), "pass")

    def boom(*_args: object, **_kwargs: object) -> object:
        raise ValueError("invented comparison fault")

    monkeypatch.setattr(check, "compare", boom)
    code, lines, _count = judged(case)
    assert code == 1
    assert "comparison_error" in reasons(lines)
    assert all("invented comparison fault" not in line for line in lines)


def test_n16_the_answer_holds_closed_reasons_only(tmp_path: Path) -> None:
    case = cases.text_change(tmp_path)
    _code, lines, _count = judged(case)
    blob = "\n".join(lines)
    assert cases.SECOND_TEXT.decode() not in blob
    assert cases.FIRST_TEXT.decode() not in blob
    reasons(lines)


def test_read_versions_never_reads_the_working_tree(tmp_path: Path) -> None:
    case = cases.tree_differs_from_commit(tmp_path)
    before, after = check.read_versions(case.repository, case.base, case.candidate)
    assert before[cases.SCHEMA] != after[cases.SCHEMA]


def test_readers_at_base_missing_and_empty(tmp_path: Path) -> None:
    missing = cases.added_table_readers(
        tmp_path / "missing", "no evidence of its readers"
    )
    nobody = cases.added_table_readers(tmp_path / "nobody", "nobody reads it")
    assert check.readers_at_base(missing.repository, missing.base) is None
    assert check.readers_at_base(nobody.repository, nobody.base) == frozenset()


def test_name_base_for_a_request_is_the_merge_base(tmp_path: Path) -> None:
    history = cases.History(tmp_path)
    first = history.commit(cases.start(), "main")
    history.git("switch", "-q", "-c", "request")
    candidate = history.commit({**cases.start(), cases.TEXT: cases.SECOND_TEXT}, "req")
    named = check.name_base(
        tmp_path, candidate, on_base_branch=False, base_branch="main"
    )
    assert named == first
