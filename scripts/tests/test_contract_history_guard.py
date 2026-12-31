"""The contract check of decision 0311 on this repository itself (S4-T01, DAT-120).

It runs in the guard suites, whose hosted checkouts receive the whole history.
"""

from __future__ import annotations

import sys
from pathlib import Path

import contract_history_cases as cases
import pytest

import contract_history as check

ROOT = Path(__file__).resolve().parents[2]
MAIN = "refs/remotes/origin/main"


def judge_checkout(repository: Path) -> tuple[int, tuple[str, ...], int]:
    """Judge the commit that is checked out against the version before it.

    The base is where the commit left the main branch: on a branch and on the
    merge commit of a request, that is the merge-base with it. On the main
    branch itself the merge-base is the commit, so its first parent is taken.
    """
    try:
        # A history that is cut off can still name a base, but the wrong one.
        shallow = check.git_text(repository, "rev-parse", "--is-shallow-repository")
        if shallow != "false":
            raise check.CheckError("history_short")
        head = check.git_text(repository, "rev-parse", "HEAD")
        base = check.name_base(repository, head, on_base_branch=False, base_branch=MAIN)
        if base == head:
            base = check.name_base(repository, head, on_base_branch=True)
    except check.CheckError as error:
        return 2, (check.line("-", "-", "-", error.reason),), 0
    return check.judge(repository, base, head)


def test_the_contracts_hold_against_the_version_before() -> None:
    code, lines, compared = judge_checkout(ROOT)
    assert (code, lines) == (0, ())
    assert compared > 1


def main_at(history: cases.History, commit: str) -> None:
    history.git("update-ref", MAIN, commit)


def changed() -> cases.Files:
    return cases.with_schema(cases.MAJOR_CHANGES["field removed"])


def widened() -> cases.Files:
    """A field more is a minor change; the way back would be a major one."""
    return cases.with_schema(cases._nullable_added)


def unchanged(files: cases.Files, mark: str) -> cases.Files:
    return {**files, "other.txt": mark.encode()}


def reason_of(answer: tuple[int, tuple[str, ...], int]) -> tuple[int, set[str]]:
    return answer[0], {line.rsplit(" ", 1)[-1] for line in answer[1]}


def test_a_change_two_commits_back_on_a_branch_is_seen(tmp_path: Path) -> None:
    history = cases.History(tmp_path)
    main_at(history, history.commit(cases.start(), "the version before"))
    history.commit(changed(), "the change")
    history.commit(unchanged(changed(), "later"), "nothing of a contract")
    assert reason_of(judge_checkout(tmp_path)) == (1, {"major"})


def test_a_change_of_the_newest_commit_of_main_is_seen(tmp_path: Path) -> None:
    history = cases.History(tmp_path)
    history.commit(cases.start(), "the version before")
    main_at(history, history.commit(changed(), "the change"))
    assert reason_of(judge_checkout(tmp_path)) == (1, {"major"})


@pytest.mark.parametrize("moved", [False, True])
def test_the_merge_commit_of_a_request_is_judged_whole(
    tmp_path: Path, moved: bool
) -> None:
    history = cases.History(tmp_path)
    history.commit(cases.start(), "the version before")
    history.git("switch", "-q", "-c", "request")
    history.commit(changed(), "the change")
    history.commit(unchanged(changed(), "later"), "nothing of a contract")
    history.git("switch", "-q", "main")
    first = history.commit({**cases.start(), "main.txt": b"invented"}, "main goes on")
    history.git("merge", "-q", "--no-ff", "-m", "the request", "request")
    merged = history.git("rev-parse", "HEAD")
    if moved:
        history.git("switch", "-q", "--detach", first)
        first = history.commit(
            {**widened(), "main.txt": b"invented again"}, "main moves"
        )
        history.git("switch", "-q", "--detach", merged)
    main_at(history, first)
    assert reason_of(judge_checkout(tmp_path)) == (1, {"major"})


def test_a_merged_request_is_not_blamed_for_a_later_change_of_main(
    tmp_path: Path,
) -> None:
    history = cases.History(tmp_path)
    before = history.commit(cases.start(), "the version before")
    history.git("switch", "-q", "-c", "request")
    history.commit(unchanged(cases.start(), "own"), "nothing of a contract")
    history.git("switch", "-q", "main")
    history.git("merge", "-q", "--no-ff", "-m", "the request", "request")
    merged = history.git("rev-parse", "HEAD")
    history.git("switch", "-q", "--detach", before)
    main_at(history, history.commit(widened(), "main adds a field"))
    history.git("switch", "-q", "--detach", merged)
    code, lines, compared = judge_checkout(tmp_path)
    assert (code, lines) == (0, ()) and compared > 1


def test_a_change_that_main_holds_already_is_not_laid_on_a_branch(
    tmp_path: Path,
) -> None:
    history = cases.History(tmp_path)
    history.commit(cases.start(), "the version before")
    main_at(history, history.commit(changed(), "the change"))
    history.commit(unchanged(changed(), "later"), "nothing of a contract")
    code, lines, compared = judge_checkout(tmp_path)
    assert (code, lines) == (0, ()) and compared > 1


def test_a_later_change_of_main_is_not_laid_on_an_older_branch(
    tmp_path: Path,
) -> None:
    history = cases.History(tmp_path)
    history.commit(cases.start(), "the version before")
    history.git("switch", "-q", "-c", "request")
    history.git("switch", "-q", "main")
    main_at(history, history.commit(widened(), "main adds a field"))
    history.git("switch", "-q", "request")
    history.commit(unchanged(cases.start(), "own"), "nothing of a contract")
    code, lines, compared = judge_checkout(tmp_path)
    assert (code, lines) == (0, ()) and compared > 1


def test_a_checkout_without_the_main_branch_refuses(tmp_path: Path) -> None:
    cases.History(tmp_path).commit(cases.start(), "alone")
    assert reason_of(judge_checkout(tmp_path)) == (2, {"base_missing"})


def test_a_main_branch_of_another_history_refuses(tmp_path: Path) -> None:
    history = cases.History(tmp_path)
    history.commit(cases.start(), "one history")
    history.git("switch", "-q", "--orphan", "other")
    main_at(history, history.commit(cases.start(), "another history"))
    history.git("switch", "-q", "main")
    assert reason_of(judge_checkout(tmp_path)) == (2, {"base_missing"})


def test_a_first_commit_and_a_short_history_refuse(tmp_path: Path) -> None:
    history = cases.History(tmp_path / "whole")
    main_at(history, history.commit(cases.start(), "the first"))
    assert reason_of(judge_checkout(tmp_path / "whole")) == (2, {"history_short"})
    history.commit(changed(), "the second")
    source = (tmp_path / "whole").as_uri()
    history.git("clone", "-q", "--depth", "1", source, "../copy")
    copy = cases.History(tmp_path / "copy")
    main_at(copy, copy.git("rev-parse", "HEAD"))
    assert reason_of(judge_checkout(tmp_path / "copy")) == (2, {"history_short"})


def test_a_history_that_is_cut_off_refuses_though_its_parent_can_be_read(
    tmp_path: Path,
) -> None:
    history = cases.History(tmp_path / "whole")
    for name in ("first", "second", "third"):
        history.commit(unchanged(cases.start(), name), name)
    source = (tmp_path / "whole").as_uri()
    history.git("clone", "-q", "--depth", "2", source, "../copy")
    copy = cases.History(tmp_path / "copy")
    main_at(copy, copy.git("rev-parse", "HEAD^"))
    assert reason_of(judge_checkout(tmp_path / "copy")) == (2, {"history_short"})


def test_a_request_that_took_main_in_is_judged_on_its_own_change(
    tmp_path: Path,
) -> None:
    history = cases.History(tmp_path)
    history.commit(cases.start(), "the version before")
    history.git("switch", "-q", "-c", "request")
    history.commit(changed(), "the change")
    history.git("switch", "-q", "main")
    main_at(
        history,
        history.commit({**cases.start(), "main.txt": b"invented"}, "main goes on"),
    )
    history.git("switch", "-q", "request")
    history.git("merge", "-q", "--no-ff", "-m", "main comes in", "main")
    assert reason_of(judge_checkout(tmp_path)) == (1, {"major"})


@pytest.mark.parametrize("broken", ["change", "base"])
def test_the_guard_itself_turns_red(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, broken: str
) -> None:
    """The very test above is run on a broken history: without its call it passes."""
    history = cases.History(tmp_path)
    base = history.commit(cases.start(), "the version before")
    if broken == "change":
        history.commit(changed(), "the change")
        main_at(history, base)
        expected = (1, {"major"})
    else:
        history.commit(unchanged(cases.start(), "later"), "nothing of a contract")
        expected = (2, {"base_missing"})
    assert reason_of(judge_checkout(tmp_path)) == expected
    monkeypatch.setattr(sys.modules[__name__], "ROOT", tmp_path)
    with pytest.raises(AssertionError):
        test_the_contracts_hold_against_the_version_before()
