"""The check of contract changes of decision 0311, on invented histories only."""

from __future__ import annotations

import json
from dataclasses import replace
from itertools import pairwise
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
        "new_text_not_semantics",
        "not_a_plain_file",
        "argument_unknown",
        "check_error",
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


def with_list(case: cases.Case, payload: bytes | None = None) -> cases.Case:
    """The same case with its list in the commit that is judged."""
    listed = payload if payload is not None else cases.list_payload(case.entries)
    return replace(case, candidate=cases.add_list(case, listed))


def judged(
    case: cases.Case, payload: bytes | None = None
) -> tuple[int, tuple[str, ...], int]:
    if payload is not None or case.entries:
        case = with_list(case, payload)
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


def cannot_judge(case: cases.Case, reason: str) -> None:
    code, lines, _count = judged(case)
    assert code == 2
    assert reasons(lines) == {reason}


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


def test_group5_a_key_that_stands_twice_refuses_the_list(tmp_path: Path) -> None:
    case = cases.text_with_entry(tmp_path)
    good = cases.list_payload(case.entries)
    twice = good.replace(b'"kind": "minor"', b'"kind": "major", "kind": "minor"')
    assert twice != good
    refuse_with(case, "list_unknown_key", twice)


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
    cannot_judge(cases.short_history(tmp_path), "history_short")


def test_group10_a_missing_base_refuses(tmp_path: Path) -> None:
    cannot_judge(cases.missing_base(tmp_path), "base_missing")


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
    cannot_judge(cases.commit_without_contracts(tmp_path), "contracts_missing")


def test_group10_an_unreadable_object_refuses(tmp_path: Path) -> None:
    cannot_judge(cases.unreadable_object(tmp_path), "object_unreadable")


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
    cannot_judge(cases.new_semantics_short_history(tmp_path), "history_short")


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


def judge_steps(
    folder: Path, *steps: cases.Files
) -> list[tuple[int, tuple[str, ...], int]]:
    """Judge each commit of a history against the commit before it."""
    history = cases.History(folder)
    commits = [
        history.commit(files, f"step {number}") for number, files in enumerate(steps)
    ]
    return [
        check.judge(folder, base, candidate) for base, candidate in pairwise(commits)
    ]


def listed(files: cases.Files, *entries: cases.Entry) -> cases.Files:
    return {**files, cases.LIST: cases.list_payload(entries)}


def text(content: bytes) -> cases.Files:
    return {**cases.start(), cases.TEXT: content}


def word(before: bytes, after: bytes, kind: str = "minor") -> cases.Entry:
    return cases.Entry(cases.TEXT, cases.digest(before), cases.digest(after), kind)


def test_an_entry_that_stands_in_the_folder_alone_is_not_read(tmp_path: Path) -> None:
    case = cases.text_change(tmp_path)
    path = tmp_path / cases.LIST
    path.parent.mkdir(parents=True)
    path.write_bytes(cases.list_payload((cases.GOOD_ENTRY,)))
    code, lines, _count = check.judge(tmp_path, case.base, case.candidate)
    assert code == 1 and reasons(lines) == {"unclassified"}


def test_a_text_may_change_again_with_an_entry_of_its_own(tmp_path: Path) -> None:
    first = word(cases.FIRST_TEXT, cases.SECOND_TEXT)
    second = word(cases.SECOND_TEXT, cases.THIRD_TEXT)
    answers = judge_steps(
        tmp_path,
        listed(cases.start()),
        listed(text(cases.SECOND_TEXT), first),
        listed(text(cases.THIRD_TEXT), first, second),
        listed({**text(cases.THIRD_TEXT), "other.txt": b"invented"}, first, second),
    )
    assert [(code, lines) for code, lines, _count in answers] == [(0, ())] * 3


def test_an_old_entry_does_not_count_after_the_way_back(tmp_path: Path) -> None:
    there = word(cases.FIRST_TEXT, cases.SECOND_TEXT)
    back = word(cases.SECOND_TEXT, cases.FIRST_TEXT)
    answers = judge_steps(
        tmp_path,
        listed(cases.start()),
        listed(text(cases.SECOND_TEXT), there),
        listed(text(cases.FIRST_TEXT), there, back),
        listed(text(cases.SECOND_TEXT), there, back),
    )
    assert [code for code, _lines, _count in answers] == [0, 0, 1]
    assert reasons(answers[2][1]) == {"entry_used_again", "unclassified"}


def test_a_major_word_of_the_past_does_not_stop_a_later_request(tmp_path: Path) -> None:
    major = word(cases.FIRST_TEXT, cases.SECOND_TEXT, "major")
    answers = judge_steps(
        tmp_path,
        listed(cases.start()),
        listed(text(cases.SECOND_TEXT), major),
        listed({**text(cases.SECOND_TEXT), "other.txt": b"invented"}, major),
    )
    assert "entry_major" in reasons(answers[0][1])
    assert answers[1][:2] == (0, ())


def test_the_request_after_a_new_text_passes(tmp_path: Path) -> None:
    case = with_list(cases.new_semantics(tmp_path, "good"))
    assert check.judge(tmp_path, case.base, case.candidate)[:2] == (0, ())
    (tmp_path / "other.txt").write_bytes(b"invented")
    history = cases.History(tmp_path)
    history.git("add", "-A")
    history.git("commit", "-q", "-m", "nothing of a contract")
    later = history.git("rev-parse", "HEAD")
    assert check.judge(tmp_path, case.candidate, later)[:2] == (0, ())


def test_a_new_text_names_the_base_it_is_judged_against(tmp_path: Path) -> None:
    """An older commit without the text is a real commit, but not this base."""
    history = cases.History(tmp_path)
    absent = {name: body for name, body in cases.start().items() if name != cases.TEXT}
    older = history.commit(absent, "no text yet")
    base = history.commit({**absent, "other.txt": b"invented"}, "still no text")
    files = listed({**absent, cases.TEXT: cases.NEW_BYTES}, cases.new_text_entry(older))
    candidate = history.commit(files, "the new text")
    code, lines, _count = check.judge(tmp_path, base, candidate)
    assert code == 1 and "new_text_other_base" in reasons(lines)


def test_a_new_text_that_a_person_calls_major_refuses(tmp_path: Path) -> None:
    case = cases.new_semantics(tmp_path, "good")
    called = tuple(replace(entry, kind="major") for entry in case.entries)
    refuse_with(replace(case, entries=called), "entry_major")


@pytest.mark.parametrize("with_word", [False, True])
def test_the_text_of_a_new_version_needs_its_entry(
    tmp_path: Path, with_word: bool
) -> None:
    path = "contracts/invented.v2/SEMANTICS.md"
    history = cases.History(tmp_path)
    base = history.commit(cases.start(), "version 1")
    files = {
        **cases.start(),
        path: cases.NEW_BYTES,
        "contracts/invented.v2/row.schema.json": cases.start()[cases.SCHEMA],
    }
    if with_word:
        files = listed(files, cases.new_text_entry(base, path))
    candidate = history.commit(files, "version 2 beside it")
    code, lines, _count = check.judge(tmp_path, base, candidate)
    if with_word:
        assert (code, lines) == (0, ())
    else:
        assert (code, lines) == (1, (f"{path} - - unclassified",))


def test_a_file_with_a_special_name_is_compared(tmp_path: Path) -> None:
    path = "contracts/invented.v1/gr\u00f6\u00dfe wide.schema.json"
    whole = {**cases.start(), path: cases.start()[cases.SCHEMA]}
    ((code, lines, count),) = judge_steps(tmp_path, whole, cases.start())
    assert (code, count) == (1, 4)
    assert "major" in reasons(lines)
    assert all(line.isascii() for line in lines)


def test_a_second_registry_beside_one_release_folder_refuses(tmp_path: Path) -> None:
    second = {**cases.start(), cases.SECOND_REGISTRY: b"{}"}
    ((code, lines, _count),) = judge_steps(tmp_path, cases.start(), second)
    assert code == 1 and reasons(lines) == {"second_registry_unbound"}


def test_missing_readers_do_not_hide_another_change(tmp_path: Path) -> None:
    tables = {"invented": cases.table(), "added": cases.table()}
    after = {**text(cases.SECOND_TEXT), cases.REGISTRY: cases.encoded(tables)}
    ((code, lines, _count),) = judge_steps(tmp_path, cases.start(), after)
    assert code == 1
    assert {"readers_missing", "unclassified"} <= reasons(lines)


def test_history_is_the_one_of_the_candidate(tmp_path: Path) -> None:
    """A change that stands on another branch gives an entry no ground."""
    history = cases.History(tmp_path)
    base = history.commit(cases.start(), "the base")
    entry = word(cases.FIRST_TEXT, cases.SECOND_TEXT)
    history.git("switch", "-q", "-c", "request")
    candidate = history.commit(listed(cases.start(), entry), "an entry, no change")
    history.git("switch", "-q", "main")
    history.commit(text(cases.SECOND_TEXT), "the change, elsewhere")
    code, lines, _count = check.judge(tmp_path, base, candidate)
    assert code == 1 and reasons(lines) == {"entry_unmatched"}


def test_a_registry_of_an_unknown_form_refuses(tmp_path: Path) -> None:
    refuse_with(cases.comparison_error_bytes(tmp_path), "unknown_form")


@pytest.mark.parametrize("fault", [TypeError, RecursionError, KeyError])
def test_every_error_of_the_comparison_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: type[Exception]
) -> None:
    case = cases.one_change(tmp_path, cases.start(), "pass")

    def boom(*_args: object, **_kwargs: object) -> object:
        raise fault("invented comparison fault")

    monkeypatch.setattr(check, "compare", boom)
    refuse_with(case, "comparison_error")


def test_a_link_in_the_place_of_a_text_refuses(tmp_path: Path) -> None:
    case = cases.commit_with_a_link(tmp_path)
    code, lines, _count = check.judge(tmp_path, case.base, case.candidate)
    assert (code, lines) == (1, (f"{cases.TEXT} - - not_a_plain_file",))


@pytest.mark.parametrize(
    "content",
    [
        b"{",
        b"[]",
        cases.encoded({**cases.schema(), "inventedWord": 1}),
    ],
)
def test_a_new_version_of_an_unknown_form_refuses(
    tmp_path: Path, content: bytes
) -> None:
    path = "contracts/invented.v2/row.schema.json"
    after = {**cases.start(), path: content}
    ((code, lines, _count),) = judge_steps(tmp_path, cases.start(), after)
    assert code == 1 and reasons(lines) == {"unknown_form"}
    assert all(line.startswith(path + " ") for line in lines)


def test_a_new_version_of_a_known_form_passes(tmp_path: Path) -> None:
    """A major change goes into a new version, so that way has to stay open."""
    path = "contracts/invented.v2/row.schema.json"
    after = {**cases.start(), path: cases.start()[cases.SCHEMA]}
    assert judge_steps(tmp_path, cases.start(), after)[0][:2] == (0, ())


def null_entry_of_the_past(folder: Path, base_files: cases.Files) -> tuple[str, str]:
    """The base of a past null entry, and the head of a request after it."""
    history = cases.History(folder)
    base = history.commit(base_files, "the base of the entry")
    files = listed(text(cases.NEW_BYTES), cases.new_text_entry(base))
    history.commit(files, "the new text")
    return base, history.commit({**files, "other.txt": b"invented"}, "later")


def test_a_past_null_entry_whose_text_cannot_be_read_does_not_pass(
    tmp_path: Path,
) -> None:
    base, head = null_entry_of_the_past(tmp_path, cases.start())
    cases.drop_object(tmp_path, f"{base}:{cases.TEXT}")
    code, lines, _count = check.judge(tmp_path, f"{head}^", head)
    assert code == 2 and reasons(lines) == {"object_unreadable"}


def test_a_past_null_entry_whose_text_stood_at_its_base_refuses(
    tmp_path: Path,
) -> None:
    _base, head = null_entry_of_the_past(tmp_path, cases.start())
    code, lines, _count = check.judge(tmp_path, f"{head}^", head)
    assert code == 1 and reasons(lines) == {"entry_unmatched"}


def test_a_past_null_entry_whose_base_cannot_be_read_is_not_judged(
    tmp_path: Path,
) -> None:
    absent = {name: body for name, body in cases.start().items() if name != cases.TEXT}
    base, head = null_entry_of_the_past(tmp_path, absent)
    assert check.judge(tmp_path, f"{head}^", head)[:2] == (0, ())
    cases.drop_object(tmp_path, f"{base}^{{tree}}")
    code, lines, _count = check.judge(tmp_path, f"{head}^", head)
    assert code == 2 and reasons(lines) == {"object_unreadable"}


def test_a_past_entry_is_not_judged_on_a_history_that_is_cut_off(
    tmp_path: Path,
) -> None:
    entry = word(cases.FIRST_TEXT, cases.SECOND_TEXT)
    files = listed(text(cases.SECOND_TEXT), entry)
    judge_steps(
        tmp_path / "whole",
        listed(cases.start()),
        files,
        {**files, "other.txt": b"invented"},
    )
    whole = cases.History(tmp_path / "whole")
    source = (tmp_path / "whole").as_uri()
    whole.git("clone", "-q", "--depth", "2", source, "../copy")
    copy = tmp_path / "copy"
    code, lines, _count = check.judge(copy, "HEAD^", "HEAD")
    assert code == 2 and reasons(lines) == {"history_short"}


@pytest.mark.parametrize("merged", [False, True])
def test_an_entry_over_several_commits_holds_in_the_next_request(
    tmp_path: Path, merged: bool
) -> None:
    """The request goes from the first text over a second one to the third."""
    history = cases.History(tmp_path)
    base = history.commit(listed(cases.start()), "the base")
    history.git("switch", "-q", "-c", "request")
    history.commit(listed(text(cases.SECOND_TEXT)), "on the way")
    entry = word(cases.FIRST_TEXT, cases.THIRD_TEXT)
    files = listed(text(cases.THIRD_TEXT), entry)
    head = history.commit(files, "the last form")
    assert check.judge(tmp_path, base, head)[:2] == (0, ())
    if merged:
        history.git("switch", "-q", "main")
        history.git("merge", "-q", "--no-ff", "-m", "the request", "request")
        head = history.git("rev-parse", "HEAD")
    later = history.commit({**files, "other.txt": b"invented"}, "later")
    assert check.judge(tmp_path, head, later)[:2] == (0, ())


def test_an_entry_against_the_order_of_the_history_has_no_ground(
    tmp_path: Path,
) -> None:
    turned = word(cases.THIRD_TEXT, cases.FIRST_TEXT)
    steps = (
        listed(cases.start(), turned),
        listed(text(cases.SECOND_TEXT), turned),
        listed(text(cases.THIRD_TEXT), turned),
        listed({**text(cases.THIRD_TEXT), "other.txt": b"invented"}, turned),
    )
    _code, lines, _count = judge_steps(tmp_path, *steps)[-1]
    assert reasons(lines) == {"entry_unmatched"}


@pytest.mark.parametrize(
    "path", ["contracts/maps/invented_map.csv", "contracts/invented.v1/NOTES.md"]
)
def test_the_null_form_is_for_a_semantics_text_alone(tmp_path: Path, path: str) -> None:
    history = cases.History(tmp_path)
    before = {**cases.start(), "contracts/maps/other_map.csv": b"invented\n"}
    base = history.commit(before, "the base")
    files = listed({**before, path: cases.NEW_BYTES}, cases.new_text_entry(base, path))
    candidate = history.commit(files, "a new file that is no semantics text")
    code, lines, _count = check.judge(tmp_path, base, candidate)
    assert code == 1
    assert reasons(lines) == {"new_text_not_semantics", "unclassified"}


@pytest.mark.parametrize(
    "evidence",
    [
        b'tables = ["added"]\n',
        b"[[tables]]\nanchor = 1\n",
        b"[[tables]]\nname = 1\n",
        b'tables = "added"\n',
        b"# no word on the tables\n",
        b"tables = " + b"[" * 100000,
    ],
)
def test_readers_that_cannot_be_understood_are_missing_evidence(
    tmp_path: Path, evidence: bytes
) -> None:
    before = {**cases.start(), cases.SQL: evidence}
    tables = {"invented": cases.table(), "added": cases.table()}
    after = {**before, cases.REGISTRY: cases.encoded(tables)}
    ((code, lines, _count),) = judge_steps(tmp_path, before, after)
    assert code == 1 and "readers_missing" in reasons(lines)


def test_the_address_query_is_a_reader_too(tmp_path: Path) -> None:
    query = b'QUERY = "SELECT key FROM app.added WHERE key = ?"\n'
    before = {**cases.with_readers(cases.start()), cases.ADDRESS_SQL: query}
    tables = {"invented": cases.table(), "added": cases.table()}
    after = {**before, cases.REGISTRY: cases.encoded(tables)}
    ((code, lines, _count),) = judge_steps(tmp_path, before, after)
    assert code == 1 and "major" in reasons(lines)


@pytest.mark.parametrize("removed", [False, True])
def test_a_file_name_of_the_list_is_not_repeated_unless_it_stands(
    tmp_path: Path, removed: bool
) -> None:
    entry = replace(cases.GOOD_ENTRY, file="INVENTED PROSE of a list")
    before = listed(cases.start(), entry) if removed else cases.start()
    after = listed(cases.start()) if removed else listed(cases.start(), entry)
    ((code, lines, _count),) = judge_steps(tmp_path, before, after)
    assert code == 1
    assert reasons(lines) == {"entry_removed" if removed else "entry_unmatched"}
    assert "PROSE" not in "".join(lines)


def test_a_list_nested_too_deep_refuses(tmp_path: Path) -> None:
    before = cases.start()
    after = {**before, cases.LIST: b"[" * 100000}
    ((code, lines, _count),) = judge_steps(tmp_path, before, after)
    assert code == 1 and reasons(lines) == {"list_missing_key"}


@pytest.mark.parametrize(
    ("arguments", "reason"),
    [
        (["--INVENTED-WORD", "INVENTED-TEXT"], "argument_unknown"),
        (["--repository"], "argument_unknown"),
        (["--repository", "INVENTED-FOLDER"], "check_error"),
    ],
)
def test_the_command_says_nothing_but_a_closed_reason(
    capsys: pytest.CaptureFixture[str], arguments: list[str], reason: str
) -> None:
    assert check.main(arguments) == 2
    shown = capsys.readouterr()
    assert (shown.out, shown.err) == (f"- - - {reason}\n", "")


def test_a_new_text_beside_a_base_that_cannot_be_read(tmp_path: Path) -> None:
    case = with_list(cases.new_semantics(tmp_path, "good"))
    before, after = check.read_versions(tmp_path, case.base, case.candidate)
    entry = check.entries_of(tmp_path, case.candidate)[0]
    cases.drop_object(tmp_path, f"{case.base}^{{tree}}")
    fault = check.new_text_fault(
        entry, tmp_path, case.base, before, after, False, False
    )
    assert fault == "new_text_unreadable"
    code, lines, _count = check.judge(tmp_path, case.base, case.candidate)
    assert code == 2 and reasons(lines) == {"object_unreadable"}
