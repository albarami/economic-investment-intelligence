"""Invented sayings pin report order, transactional drafts and bit-sized marks."""

import gc
import random
import tracemalloc
from collections.abc import Callable

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.conformance.feed import _quarantine
from eii_custodian.conformance.report import Entry
from eii_custodian.conformance.tally import Tally


def _at(tally: Tally, step: int, table: int) -> None:
    # On the unchanged file a place is ignored, so reds reach report assertions.
    setter = getattr(tally, "at", None)
    if setter is not None:
        setter(step, table)


def _view(tally: Tally) -> tuple[list[Entry], set[tuple[str, int]]]:
    return tally.entries(), tally.quarantine


@pytest.mark.parametrize(
    ("later", "earlier"),
    [((2, 0, 0), (1, 0, 0)), ((1, 2, 0), (1, 1, 0)), ((1, 0, 8), (1, 0, 7))],
    ids=["step", "table", "row"],
)
def test_reasons_stand_by_place_and_not_by_arrival(
    later: tuple[int, int, int], earlier: tuple[int, int, int]
) -> None:
    tally = Tally()
    _at(tally, *later[:2])
    tally.hit("DAT-10", "BASIC_NOT_POSITIVE", "salary_record", later[2])
    _at(tally, *earlier[:2])
    tally.hit("DAT-09", "SCHEMA_REJECTED", "salary_record", earlier[2])
    assert [entry.reason for entry in tally.entries()] == [
        "SCHEMA_REJECTED",
        "BASIC_NOT_POSITIVE",
    ]


def test_no_place_preserves_the_written_down_legacy_report() -> None:
    tally = Tally()
    tally.note("DAT-10", "NOTE_FIRST", 3)
    tally.once("DAT-09", "ONCE_FIRST")
    tally.hit("DAT-10", "HIT_FIRST", "a", 9)
    tally.hit("DAT-09", "ONCE_FIRST", "a", 0)
    tally.once("DAT-10", "HIT_FIRST")
    tally.once("DAT-09", "ONCE_FIRST")
    tally.hit("DAT-10", "HIT_FIRST", "a", 9)
    tally.note("DAT-09", "NOTE_LAST", 0)
    assert tally.entries() == [
        Entry("DAT-09", "ONCE_FIRST", 2, "refuse"),
        Entry("DAT-10", "HIT_FIRST", 2, "refuse"),
        Entry("DAT-10", "NOTE_FIRST", 3, "pass"),
        Entry("DAT-09", "NOTE_LAST", 0, "pass"),
    ]
    assert tally.quarantine == {("a", 9), ("a", 0)}


@pytest.mark.parametrize(
    ("once_first", "placed", "expected"),
    [(True, False, 2), (False, False, 1), (True, True, 1), (False, True, 2)],
)
def test_once_counts_only_when_it_has_the_smallest_place(
    once_first: bool, placed: bool, expected: int
) -> None:
    tally = Tally()
    first: Callable[[str, str], None] = tally.once if once_first else tally.hit
    second: Callable[[str, str], None] = tally.hit if once_first else tally.once
    if placed:
        _at(tally, 2, 0)
    first("DAT-09", "REASON")
    if placed:
        _at(tally, 1, 0)
    second("DAT-09", "REASON")
    tally.once("DAT-09", "REASON")
    assert tally.entries() == [Entry("DAT-09", "REASON", expected, "refuse")]


def test_rowless_reason_precedes_rows_and_ties_keep_saying_order() -> None:
    tally = Tally()
    _at(tally, 1, 0)
    tally.hit("DAT-10", "ROW_FIRST", "a", 0)
    tally.hit("DAT-10", "ROW_SECOND", "a", 0)
    tally.once("DAT-09", "ROWLESS")
    tally.hit("DAT-09", "OTHER_RULE", "a", 0)
    assert [entry.reason for entry in tally.entries()] == [
        "ROWLESS",
        "ROW_FIRST",
        "ROW_SECOND",
        "OTHER_RULE",
    ]


def test_the_part_of_a_row_orders_a_reason_that_only_the_end_can_tell() -> None:
    tally = Tally()
    for row in (3, 1):
        tally.at(5, 0, 1)
        tally.hit("DAT-43", "BASIC_NOT_POSITIVE", "salary_record", row)
    tally.at(5, 0)
    tally.hit("DAT-42", "DUPLICATE_PERSON_FILE", "salary_record", 1)
    assert [(entry.reason, entry.count) for entry in tally.entries()] == [
        ("DUPLICATE_PERSON_FILE", 1),
        ("BASIC_NOT_POSITIVE", 2),
    ]


def test_an_earlier_row_stands_first_whatever_its_part() -> None:
    tally = Tally()
    tally.at(5, 0)
    tally.hit("DAT-42", "DUPLICATE_PERSON_FILE", "salary_record", 2)
    tally.at(5, 0, 1)
    tally.hit("DAT-43", "BASIC_NOT_POSITIVE", "salary_record", 1)
    assert [entry.reason for entry in tally.entries()] == [
        "BASIC_NOT_POSITIVE",
        "DUPLICATE_PERSON_FILE",
    ]


def test_a_draft_keeps_the_part_and_the_next_place_forgets_it() -> None:
    tally = Tally()
    tally.at(5, 0, 1)
    draft = tally.draft()
    draft.hit("DAT-43", "BASIC_NOT_POSITIVE", "salary_record", 1)
    tally.take(draft)
    tally.at(5, 0)
    tally.hit("DAT-42", "DUPLICATE_PERSON_FILE", "salary_record", 1)
    assert [entry.reason for entry in tally.entries()] == [
        "DUPLICATE_PERSON_FILE",
        "BASIC_NOT_POSITIVE",
    ]


def test_drafts_drop_take_and_refuse_without_changing_the_parent() -> None:
    parent = Tally()
    assert callable(getattr(parent, "draft", None)), (
        "a tally must offer isolated drafts"
    )
    parent.hit("DAT-10", "EXISTING", "a", 0)
    _at(parent, 3, 2)
    before = _view(parent)
    dropped = parent.draft()
    dropped.hit("DAT-09", "DROPPED", "b", 15)
    dropped.note("DAT-10", "DROPPED_NOTE", 4)
    assert _view(parent) == before
    assert parent.marked("b") == 0
    draft = parent.draft()
    draft.hit("DAT-10", "EXISTING", "a", 0)
    draft.hit("DAT-09", "TAKEN", "b", 8)
    draft.note("DAT-10", "TAKEN_NOTE", 2)
    parent.take(draft)
    assert parent.entries() == [
        Entry("DAT-10", "EXISTING", 2, "refuse"),
        Entry("DAT-09", "TAKEN", 1, "refuse"),
        Entry("DAT-10", "TAKEN_NOTE", 2, "pass"),
    ]
    assert parent.quarantine == {("a", 0), ("b", 8)}
    draft.hit("DAT-09", "AFTER_TAKE", "b", 9)
    assert parent.quarantine == {("a", 0), ("b", 8)}
    before = _view(parent)
    with pytest.raises(ValueError, match=r"^the tally draft cannot be taken$"):
        parent.take(draft)
    assert _view(parent) == before
    other = Tally().draft()
    other.hit("DAT-09", "FOREIGN", "c", 7)
    with pytest.raises(ValueError, match=r"^the tally draft cannot be taken$"):
        parent.take(other)
    assert _view(parent) == before
    with pytest.raises(ValueError, match=r"^the tally draft cannot be taken$"):
        parent.take(parent)
    assert _view(parent) == before


def test_drafts_taken_in_either_order_keep_their_smallest_places() -> None:
    reports = []
    for reverse in (False, True):
        parent = Tally()
        assert callable(getattr(parent, "draft", None)), "drafts must retain places"
        _at(parent, 9, 0)
        parent.hit("DAT-10", "SHARED")
        _at(parent, 2, 0)
        later = parent.draft()
        later.hit("DAT-09", "LATER", "a", 0)
        _at(parent, 1, 0)
        earlier = parent.draft()
        earlier.once("DAT-10", "SHARED")
        earlier.hit("DAT-09", "EARLIER", "a", 0)
        for draft in (later, earlier) if reverse else (earlier, later):
            parent.take(draft)
        reports.append(parent.entries())
    expected = [
        Entry("DAT-10", "SHARED", 2, "refuse"),
        Entry("DAT-09", "EARLIER", 1, "refuse"),
        Entry("DAT-09", "LATER", 1, "refuse"),
    ]
    assert reports == [expected, expected]


def test_draft_clock_and_place_are_inherited_without_sharing_state() -> None:
    parent = Tally()
    assert callable(getattr(parent, "draft", None)), "drafts must inherit the clock"
    _at(parent, 2, 3)
    parent.hit("DAT-09", "BEFORE", "a", 8)
    first, second = parent.draft(), parent.draft()
    first.hit("DAT-09", "FIRST", "a", 8)
    first.note("DAT-10", "FIRST_NOTE", 1)
    second.hit("DAT-09", "SECOND", "a", 8)
    parent.note("DAT-10", "PARENT_NOTE", 2)
    parent.take(second)
    parent.take(first)
    assert [e.reason for e in parent.entries()] == [
        "BEFORE",
        "FIRST",
        "SECOND",
        "FIRST_NOTE",
        "PARENT_NOTE",
    ]


def test_marks_are_unique_and_cover_byte_edges_and_tables() -> None:
    tally = Tally()
    assert callable(getattr(tally, "marked", None)), "marks need a count without a set"
    rows = (0, 0, 6, 7, 8, 15, 16, 100_003)
    for table in ("a", "b"):
        for row in rows:
            tally.hit("DAT-10", "ROW", table, row)
    expected = {(table, row) for table in ("a", "b") for row in rows}
    assert tally.quarantine == expected
    assert isinstance(tally.quarantine, set)
    for table in ("a", "b", "absent"):
        assert tally.marked(table) == sum(name == table for name, _ in expected)
    exposed = tally.quarantine
    exposed.add(("a", 5))
    exposed.clear()
    assert tally.quarantine == expected
    assert tally.marked("a") == 7


@pytest.mark.parametrize("existing", [False, True])
def test_negative_row_is_refused_before_any_state_changes(existing: bool) -> None:
    tally = Tally()
    if existing:
        tally.hit("DAT-10", "ROW", "a", 0)
    before = _view(tally)
    with pytest.raises(ValueError, match=r"^the row index must be nonnegative$"):
        tally.hit("DAT-10", "ROW", "a", -1)
    assert _view(tally) == before


@pytest.mark.parametrize(
    ("rows", "limit"), [(range(1_000_000), 1_000_000), ((39_999_999,), 6_000_000)]
)
def test_marks_fit_the_tracemalloc_bound(
    rows: range | tuple[int, ...], limit: int
) -> None:
    gc.collect()
    tracemalloc.start()
    try:
        tally = Tally()
        for row in rows:
            tally.hit("DAT-10", "ROW", "a", row)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    print(f"mark storage peak={peak} bytes; limit={limit} bytes")
    assert peak < limit, f"mark storage peak {peak} bytes must be below {limit} bytes"


def _model(sayings: list[tuple[tuple[int, ...], str, str, str]]) -> list[Entry]:
    result = []
    keys = {(rule, reason) for _, _, rule, reason in sayings}
    groups = []
    for rule, reason in keys:
        events = sorted(event for event in sayings if event[2:] == (rule, reason))
        hits = sum(event[1] == "hit" for event in events)
        groups.append(
            (
                events[0][0],
                Entry(rule, reason, hits + (events[0][1] == "once"), "refuse"),
            )
        )
    for _, entry in sorted(groups):
        result.append(entry)
    return result


@settings(deadline=None)
@given(extra_seed=st.integers(min_value=0, max_value=65_535))
def test_random_sayings_places_and_drafts_match_a_list_model(extra_seed: int) -> None:
    for seed in (*range(20), extra_seed):
        rng = random.Random(seed)
        parent = Tally()
        assert callable(getattr(parent, "draft", None)), "the model requires drafts"
        sayings: list[tuple[tuple[int, ...], str, str, str]] = []
        notes: list[tuple[int, Entry]] = []
        marks: set[tuple[str, int]] = set()
        order = 0
        for _ in range(30):
            step, table = rng.randrange(4), rng.randrange(3)
            _at(parent, step, table)
            use_draft = rng.choice((True, False))
            target = parent.draft() if use_draft else parent
            accepted = not use_draft or rng.choice((True, False))
            pending = []
            pending_notes = []
            pending_marks = set()
            for _ in range(rng.randrange(1, 10)):
                step, table = rng.randrange(4), rng.randrange(3)
                _at(target, step, table)
                kind = rng.choice(("hit", "once", "note"))
                rule, reason = (
                    rng.choice(("DAT-09", "DAT-10")),
                    f"REASON_{rng.randrange(5)}",
                )
                row = rng.choice((None, 0, 7, 8, 20))
                if kind == "note":
                    target.note(rule, reason, 3)
                    pending_notes.append((order, Entry(rule, reason, 3, "pass")))
                else:
                    if kind == "hit":
                        target.hit(rule, reason, str(table), row)
                        if row is not None:
                            pending_marks.add((str(table), row))
                    else:
                        target.once(rule, reason)
                    pending.append(
                        (
                            (
                                step,
                                table,
                                row if kind == "hit" and row is not None else -1,
                                order,
                            ),
                            kind,
                            rule,
                            reason,
                        )
                    )
                order += 1
            if accepted:
                if use_draft:
                    parent.take(target)
                sayings.extend(pending)
                notes.extend(pending_notes)
                marks.update(pending_marks)
            assert parent.entries() == _model(sayings) + [
                entry for _, entry in sorted(notes)
            ]
            assert parent.quarantine == marks
            for name in ("0", "1", "2"):
                assert parent.marked(name) == sum(table == name for table, _ in marks)


@pytest.mark.parametrize("count", [0, 1, 2])
def test_quarantine_limit_is_per_table_and_keeps_the_legacy_report(count: int) -> None:
    tally = Tally()
    tables = {"a": tuple({} for _ in range(100)), "b": tuple({} for _ in range(100))}
    for row in range(count):
        tally.hit("DAT-10", "ROW", "a", row)
        tally.hit("DAT-10", "ROW", "a", row)
    for row in range(2):
        tally.hit("DAT-10", "ROW", "not_in_feed", row)
    _quarantine({name: len(rows) for name, rows in tables.items()}, tally)
    expected = [Entry("DAT-10", "ROW", 2 * count + 2, "refuse")]
    if count == 2:
        expected.append(Entry("DAT-10", "QUARANTINE_THRESHOLD", 1, "refuse"))
    assert tally.entries() == expected
