"""The invented histories of decision 0311 hold what each case says of them.

This is no check of a contract change. It holds the cases beside the comparison
that stands in the repository, so that a case cannot ask for a wrong answer.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import contract_history_cases as cases
import pytest

from eii_custodian.conformance.contract_compare import Comparison, Statement, compare


def files(case: cases.Case, commit: str) -> dict[str, bytes]:
    def git(*arguments: str) -> bytes:
        return subprocess.run(
            ["git", *arguments], cwd=case.repository, check=True, capture_output=True
        ).stdout

    names = git("ls-tree", "-r", "--name-only", commit).decode().split()
    return {name: git("show", f"{commit}:{name}") for name in names}


def compared(case: cases.Case, base: str = "", *, stated: bool = False) -> Comparison:
    entries = case.entries if stated else ()
    return compare(
        files(case, base or case.base),
        files(case, case.candidate),
        consumed=case.read_at_base or frozenset(),
        stated=[
            Statement(e.file, e.before, e.after, e.kind, e.reason)  # type: ignore[arg-type]
            for e in entries
        ],
    )


def kinds(result: Comparison) -> frozenset[str]:
    return frozenset(change.kind for change in result.changes)


@pytest.mark.parametrize("name", cases.MAJOR_CHANGES)
def test_a_major_change_is_major_alone(tmp_path: Path, name: str) -> None:
    case = cases.major_change(tmp_path, name)
    assert (case.answer, kinds(compared(case))) == ("refuse", case.kinds)


@pytest.mark.parametrize("text", [cases.SECOND_TEXT, cases.PERIOD_TEXT])
def test_a_changed_text_is_unclassified(tmp_path: Path, text: bytes) -> None:
    case = cases.text_change(tmp_path, text)
    assert (case.answer, kinds(compared(case))) == ("refuse", case.kinds)


def test_three_kinds_stand_in_one_request(tmp_path: Path) -> None:
    case = cases.several_kinds(tmp_path)
    assert kinds(compared(case)) == case.kinds == {"minor", "major", "unclassified"}


def test_a_good_entry_makes_its_text_minor(tmp_path: Path) -> None:
    case = cases.text_with_entry(tmp_path)
    assert (case.answer, kinds(compared(case, stated=True))) == ("pass", case.kinds)


def test_the_later_request_changes_nothing_and_keeps_the_entry(tmp_path: Path) -> None:
    case = cases.later_request_without_change(tmp_path)
    assert case.answer == "pass" and case.entries and case.base != case.candidate
    assert compared(case).changes == ()


def test_the_base_that_was_left_gives_another_answer(tmp_path: Path) -> None:
    left, present = cases.moved_request(tmp_path)
    assert (left.answer, present.answer) == ("refuse", "pass")
    for case in (left, present):
        entry = case.entries[0]
        assert cases.digest(files(case, case.base)[entry.file]) == entry.before
        found = compared(case).changes
        assert "unclassified" in {change.kind for change in found}
        assert {
            "minor" if change.path == entry.file else change.kind for change in found
        } == case.kinds


def test_only_the_first_parent_shows_the_change(tmp_path: Path) -> None:
    case, second = cases.merge_on_the_base_branch(tmp_path)
    parents = cases.History(tmp_path).git("log", "-1", "--format=%P", case.candidate)
    assert parents.split() == [case.base, second]
    assert kinds(compared(case)) == case.kinds
    assert compared(case, second).changes == ()


@pytest.mark.parametrize("make", [cases.short_history, cases.missing_base])
def test_the_base_is_not_there(tmp_path: Path, make: object) -> None:
    assert callable(make)
    case = make(tmp_path)
    assert case.answer == "refuse" and files(case, case.candidate)
    with pytest.raises(subprocess.CalledProcessError):
        files(case, case.base)


@pytest.mark.parametrize("name", cases.ADDED_TABLE)
def test_an_added_table_and_its_readers(tmp_path: Path, name: str) -> None:
    case = cases.added_table(tmp_path, name)
    if case.read_at_base is None:
        # The comparison takes a missing answer for "nobody"; the check may not.
        assert case.answer == "refuse" and kinds(compared(case)) == {"minor"}
    else:
        assert kinds(compared(case)) == case.kinds
        assert (case.answer == "pass") is (case.kinds == {"minor"})


@pytest.mark.parametrize("name", cases.ENTRY_FAULTS)
def test_each_faulty_list_differs_from_the_good_one(tmp_path: Path, name: str) -> None:
    case = cases.entry_fault(tmp_path, name)
    text = cases.digest(files(case, case.candidate)[cases.TEXT])
    good = cases.GOOD_ENTRY
    assert case.answer == "refuse" and kinds(compared(case)) == {"unclassified"}
    assert (text == good.after) is (name != cases.USED_AGAIN)
    assert (case.entries == (good,)) is (name == cases.USED_AGAIN)
