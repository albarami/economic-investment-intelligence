"""The unchanged whole-table wage rules judge the row implementation.

All rows and reference snapshots here are invented. No feed file is opened.
"""

import gc
import importlib
import importlib.util
import os
import random
import traceback
import tracemalloc
from collections import Counter
from collections.abc import Iterator
from decimal import localcontext
from pathlib import Path
from typing import Any

import pytest
from held_folder import held

from eii_custodian.conformance import key_log, rules_wages
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.conformance.report import Entry
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]
FILES = ("SYN-F-XZAAAAAA", "syn-f-xzaaaaaa ", "SYN-F-XZAAAAAB", "")
PEOPLE = ("SYN-P-XZAAAAAA", " syn-p-xzaaaaaa", "SYN-P-XZAAAAAB", "")
SHOPS = ("SYN-E-XZAAAA", "SYN-E-XZAAAB", "SYN-L-XZAAAA", "")
MONTHS = ("2026-01", "2026-02", "2026-03", "")
COVERAGE = (("2026-01", "complete"),)
DEPENDENCIES = FeedDependencies(
    register_months=(RegisterMonth("2026-01", frozenset({SHOPS[0]})),)
)
MODULE = "eii_custodian.conformance.rows_wages"


def _class() -> Any:
    # Missing production API is an assertion, never an import/collection error.
    assert importlib.util.find_spec(MODULE) is not None, "WageRows API is absent"
    return importlib.import_module(MODULE).WageRows


def _file(**changes: str) -> Row:
    return {
        "file_id": FILES[0],
        "salary_month": MONTHS[0],
        "employer_establishment_id": SHOPS[0],
        "record_count": "1",
        "total_salaries": "2000",
        **changes,
    }


def _record(**changes: str) -> Row:
    return {
        "file_id": FILES[0],
        "person_id": PEOPLE[0],
        "record_sequence": "1",
        "net_salary": "2000",
        "basic_salary": "2000",
        "deductions": "0",
        "working_days": "20",
        **changes,
    }


def _old(
    files: tuple[Row, ...],
    records: tuple[Row, ...],
    dependencies: FeedDependencies = DEPENDENCIES,
    coverage: tuple[tuple[str, str], ...] = COVERAGE,
    period: str = "2026-01/2026-01",
) -> Tally:
    tally = Tally()
    rules_wages.check_wages(tally, files, records, dependencies, coverage, period)
    return tally


def _new(
    files: tuple[Row, ...],
    records: tuple[Row, ...],
    folder: Path | None,
    run_bytes: int = 1024,
    dependencies: FeedDependencies = DEPENDENCIES,
    coverage: tuple[tuple[str, str], ...] = COVERAGE,
    period: str = "2026-01/2026-01",
    *,
    drafts: bool = False,
    forgotten: str = "",
) -> Tally:
    tally = Tally()
    with _class()(
        dependencies, coverage, period, work_folder=held(folder), run_bytes=run_bytes
    ) as judge:
        for table, rows in (("salary_file", files), ("salary_record", records)):
            draft = tally.draft() if drafts or table == forgotten else tally
            for index, row in enumerate(rows):
                judge.row(draft, table, index, row)
            if table == forgotten:
                judge.forget(table)
            elif draft is not tally:
                tally.take(draft)
        judge.end(tally)
    return tally


def _same(actual: Tally, expected: Tally) -> None:
    assert actual.entries() == expected.entries()
    assert actual.quarantine == expected.quarantine
    for table in ("salary_file", "salary_record"):
        assert actual.marked(table) == expected.marked(table)


def _invent(
    seed: int,
) -> tuple[
    tuple[Row, ...], tuple[Row, ...], FeedDependencies, tuple[tuple[str, str], ...], str
]:
    rng = random.Random(seed)
    files = tuple(
        _file(
            file_id=rng.choice(FILES),
            record_count=rng.choice(("", "0", "1", "2", "4", "bad")),
            total_salaries=rng.choice(("", "0", "2000", "4000", "1.01")),
            salary_month=rng.choice(MONTHS),
            employer_establishment_id=rng.choice(SHOPS),
        )
        for _ in range(rng.randrange(9))
    )
    records = tuple(
        _record(
            file_id=rng.choice(FILES),
            person_id=rng.choice(PEOPLE),
            record_sequence=rng.choice(("", "1", "01", "+1", "-1", "-01", "x")),
            net_salary=rng.choice(("", "0", "2000", "-1", "0.01")),
            basic_salary=rng.choice(("", "0", "-1", "999", "2000")),
            working_days=rng.choice(("", "19", "20", "21", "x")),
            deductions=rng.choice(("", "0", "1", "-1")),
            deduction_reason_code=rng.choice(("", "x")),
        )
        for _ in range(rng.randrange(13))
    )
    snapshots = (
        RegisterMonth(
            "2026-01",
            frozenset({SHOPS[0]}),
            ((SHOPS[2], frozenset({SHOPS[0], SHOPS[1]})),),
        ),
        RegisterMonth("2026-02", frozenset({SHOPS[1]})),
    )
    dependencies = FeedDependencies(
        register_months=() if seed % 4 == 0 else snapshots,
        release_window=None if seed % 3 == 0 else ("2026-01",),
        normalisation_sif=3,
        normalisation_payment=5,
    )
    coverage = (("2026-01", "incomplete" if seed % 2 else "complete"),)
    period = "2026-02/2026-01" if seed % 5 == 0 else "2026-01/2026-03"
    return files, records, dependencies, coverage, period


REASONS = frozenset(
    {
        "DUPLICATE_FILE",
        "ORPHAN_RECORD",
        "DUPLICATE_SEQUENCE",
        "RECORD_COUNT",
        "WAGE_TOTAL",
        "DUPLICATE_PERSON_FILE",
        "BASIC_NOT_POSITIVE",
        "DEDUCTION_REASON",
        "QUALITY_SHARE_MISMATCH",
        "BAND_MISSING",
        "MISSING_REGISTER_SNAPSHOT",
        "WRONG_MONTH",
        "ESTABLISHMENT_ABSENT",
        "AMBIGUOUS_REGISTRATION",
        "MISSING_RELEASE_WINDOW",
        "INCOMPLETE_MONTH_IN_WINDOW",
        "PERIOD_REVERSED",
        "WAGE_PERIOD_UNCOVERED",
        "WAGE_MONTH_UNCOVERED",
        "NORMALISATION_SIF_VERSION",
        "NORMALISATION_PAYMENT_TYPE",
    }
)


def test_t2_seeded_reference(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _class()
    counts: Counter[str] = Counter()
    bands = rules_wages.load_wage_bands()
    for seed in range(2000):
        monkeypatch.setattr(
            rules_wages, "load_wage_bands", lambda seed=seed: () if seed % 2 else bands
        )
        files, records, dependencies, coverage, period = _invent(seed)
        expected = _old(files, records, dependencies, coverage, period)
        counts.update({entry.reason for entry in expected.entries()})
        for folder, run_bytes in ((tmp_path, 1), (tmp_path, 1024), (None, 20_000_000)):
            actual = _new(
                files, records, folder, run_bytes, dependencies, coverage, period
            )
            _same(actual, expected)
        assert not list(tmp_path.iterdir())
    assert set(counts) == REASONS
    assert all(counts[reason] >= 20 for reason in REASONS), counts
    print("reason_feeds", dict(sorted(counts.items())))


@pytest.mark.parametrize("forgotten", ["", "salary_file", "salary_record"])
def test_t3_drafts_and_forget(tmp_path: Path, forgotten: str) -> None:
    _class()
    for seed in range(40):
        files, records, dependencies, coverage, period = _invent(seed)
        expected = _old(
            () if forgotten == "salary_file" else files,
            () if forgotten == "salary_record" else records,
            dependencies,
            coverage,
            period,
        )
        _same(
            _new(
                files,
                records,
                tmp_path,
                1,
                dependencies,
                coverage,
                period,
                drafts=True,
                forgotten=forgotten,
            ),
            expected,
        )
        assert not list(tmp_path.iterdir())


# Full hand-written reports, including clean tolerance and feed-order counter-cases.
HAND_CASES = (
    (
        (_file(record_count="2", total_salaries="4000"),),
        (_record(), _record(record_sequence="2", basic_salary="0", deductions="1")),
        [
            Entry("DAT-42", "DUPLICATE_PERSON_FILE", 1, "refuse"),
            Entry("DAT-43", "BASIC_NOT_POSITIVE", 1, "refuse"),
            Entry("DAT-43", "DEDUCTION_REASON", 1, "refuse"),
            Entry("DAT-47", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
        ],
        {("salary_record", 1)},
    ),
    (
        (),
        (_record(), _record()),
        [
            Entry("DAT-41", "ORPHAN_RECORD", 2, "refuse"),
            Entry("DAT-41", "DUPLICATE_SEQUENCE", 1, "refuse"),
            Entry("DAT-42", "DUPLICATE_PERSON_FILE", 1, "refuse"),
        ],
        {("salary_record", 0), ("salary_record", 1)},
    ),
    (
        (_file(record_count="2", total_salaries="4000"),),
        (_record(record_sequence="01"), _record(person_id=PEOPLE[2])),
        [Entry("DAT-41", "DUPLICATE_SEQUENCE", 1, "refuse")],
        {("salary_record", 1)},
    ),
    (
        (_file(total_salaries="1998"), _file(total_salaries="2002", record_count="2")),
        (_record(),),
        [
            Entry("DAT-41", "DUPLICATE_FILE", 1, "refuse"),
            Entry("DAT-47", "WAGE_TOTAL", 2, "refuse"),
            Entry("DAT-41", "RECORD_COUNT", 1, "refuse"),
        ],
        {("salary_file", 0), ("salary_file", 1)},
    ),
    ((_file(total_salaries="2001"),), (_record(),), [], set()),
    (
        (_file(total_salaries="2001.01"),),
        (_record(),),
        [Entry("DAT-47", "WAGE_TOTAL", 1, "refuse")],
        {("salary_file", 0)},
    ),
    (
        (_file(record_count="2", total_salaries="4000"),),
        (_record(record_sequence="+1"), _record(person_id=PEOPLE[2])),
        [],
        set(),
    ),
    (
        (_file(record_count="1", total_salaries="0"),),
        (_record(net_salary=""),),
        [],
        set(),
    ),
)


@pytest.mark.parametrize("files,records,entries,marks", HAND_CASES)
def test_t5_hand_reports(
    tmp_path: Path,
    files: tuple[Row, ...],
    records: tuple[Row, ...],
    entries: list[Entry],
    marks: set[tuple[str, int]],
) -> None:
    expected = _old(files, records)
    assert expected.entries() == entries
    assert expected.quarantine == marks
    actual = _new(files, records, tmp_path, 1)
    assert actual.entries() == entries
    assert actual.quarantine == marks


def test_t5_decimal_feed_order(tmp_path: Path) -> None:
    _class()
    for precision in (3, 28):
        with localcontext() as context:
            context.prec = precision
            large = "1" + "0" * precision
            files = (_file(record_count="3", total_salaries="0"),)
            records = tuple(
                _record(
                    net_salary=net,
                    person_id=f"invented-person-{index}",
                    record_sequence=str(index),
                )
                for index, net in enumerate((large, "1", "-" + large))
            )
            for ordered in (records, tuple(reversed(records))):
                assert _old(files, ordered).entries() == []
                assert _new(files, ordered, tmp_path, 1).entries() == []
            # The middle unit is lost at this precision, retained in the other order.
            lost = (records[0], {**records[1], "net_salary": "2"}, records[2])
            assert _old(files, lost).entries() == []
            assert _new(files, lost, tmp_path, 1).entries() == []
            different = (records[0], records[2], lost[1])
            expected = [Entry("DAT-47", "WAGE_TOTAL", 1, "refuse")]
            assert _old(files, different).entries() == expected
            assert _new(files, different, tmp_path, 1).entries() == expected


@pytest.mark.parametrize(
    "table,field,text",
    [
        ("salary_record", "net_salary", "bad"),
        ("salary_record", "basic_salary", "bad"),
        ("salary_record", "deductions", "bad"),
        ("salary_file", "total_salaries", "bad"),
        ("salary_file", "total_salaries", "NaN"),
        ("salary_record", "net_salary", "NaN"),
        ("salary_record", "basic_salary", "NaN"),
        ("salary_record", "working_days", "²"),
        ("salary_file", "record_count", "²"),
    ],
)
def test_t6_an_unreadable_number_ends_in_one_report(
    tmp_path: Path, table: str, field: str, text: str
) -> None:
    _class()
    files = (_file(**{field: text}),) if table == "salary_file" else (_file(),)
    records = (_record(**{field: text}),) if table == "salary_record" else (_record(),)
    expected = _old(files, records)
    _same(_new(files, records, tmp_path, 1), expected)
    assert not list(tmp_path.iterdir())


class _BrokenRow(dict[str, str]):
    def get(self, key: str, default: str | None = None) -> str:  # type: ignore[override]
        raise RuntimeError("invented cell fault")


class _BrokenTally(Tally):
    def at(self, *_place: object) -> None:  # type: ignore[override]
        raise RuntimeError("invented fault at the end")


def test_t4_cleanup_and_table_refusal(tmp_path: Path) -> None:
    cls = _class()
    _new((_file(),), (_record(),), tmp_path, 1)
    assert not list(tmp_path.iterdir())
    judge = cls(DEPENDENCIES, COVERAGE, work_folder=held(tmp_path), run_bytes=1)
    judge.row(Tally(), "salary_file", 0, _file())
    assert list(tmp_path.iterdir())
    judge.close()
    judge.close()
    assert not list(tmp_path.iterdir())
    for method in ("row", "forget"):
        with cls(
            DEPENDENCIES, COVERAGE, work_folder=held(tmp_path), run_bytes=1
        ) as judge:
            judge.row(Tally(), "salary_file", 0, _file())
            with pytest.raises(ValueError, match=r"^unknown wage table$"):
                if method == "row":
                    judge.row(Tally(), "establishment", 0, _file())
                else:
                    judge.forget("establishment")
        assert not list(tmp_path.iterdir())
    with pytest.raises(RuntimeError, match=r"^invented body fault$"):
        with cls(
            DEPENDENCIES, COVERAGE, work_folder=held(tmp_path), run_bytes=1
        ) as judge:
            judge.row(Tally(), "salary_file", 0, _file())
            raise RuntimeError("invented body fault")
    assert not list(tmp_path.iterdir())
    judge = cls(DEPENDENCIES, COVERAGE, work_folder=held(tmp_path), run_bytes=1)
    judge.row(Tally(), "salary_file", 0, _file())
    judge.row(Tally(), "salary_record", 0, _record(basic_salary="bad"))
    # Outside a ``with``, so that nothing but the fault itself can clean up.
    with pytest.raises(RuntimeError, match=r"^invented cell fault$"):
        judge.row(Tally(), "salary_record", 1, _BrokenRow(_record()))
    assert not list(tmp_path.iterdir())
    judge = cls(DEPENDENCIES, COVERAGE, work_folder=held(tmp_path), run_bytes=1)
    judge.row(Tally(), "salary_file", 0, _file(total_salaries="bad"))
    judge.row(Tally(), "salary_record", 0, _record())
    judge.end(Tally())
    assert not list(tmp_path.iterdir())
    judge = cls(DEPENDENCIES, COVERAGE, work_folder=held(tmp_path), run_bytes=1)
    judge.row(Tally(), "salary_file", 0, _file())
    judge.row(Tally(), "salary_record", 0, _record())
    with pytest.raises(RuntimeError, match=r"^invented fault at the end$"):
        judge.end(_BrokenTally())
    assert not list(tmp_path.iterdir())


def test_a_failed_removal_hides_no_error_and_is_tried_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checker = _class()(DEPENDENCIES, COVERAGE, work_folder=held(tmp_path), run_bytes=1)
    checker.row(Tally(), "salary_file", 0, _file())
    checker.row(Tally(), "salary_record", 0, _record())
    assert len({run.name.split("-")[0] for run in tmp_path.iterdir()}) == 4
    remove = os.unlink
    asked: list[str] = []

    def fail_first(name: str, *, dir_fd: int) -> None:
        asked.append(name)
        if len(asked) == 1:
            raise OSError("invented removal fault")
        remove(name, dir_fd=dir_fd)

    monkeypatch.setattr(key_log.os, "unlink", fail_first)
    # The first error stays the one that is told, not the failed removal.
    with pytest.raises(ValueError, match=r"^unknown wage table\n") as caught:
        checker.forget("extension")
    assert [path.name for path in tmp_path.iterdir()] == asked[:1]
    assert str(caught.value) == "unknown wage table"
    told = "".join(traceback.format_exception(caught.value))
    assert told.count(key_log.HELD_NOTE) == 1  # the caller learns that files stayed
    checker.close()
    assert not list(tmp_path.iterdir())


def test_t4_a_refused_forget_leaves_no_file(tmp_path: Path) -> None:
    judge = _class()(DEPENDENCIES, COVERAGE, work_folder=held(tmp_path), run_bytes=1)
    tally = Tally()
    judge.row(tally, "salary_file", 0, _file())
    for index in range(3):
        judge.row(tally, "salary_record", index, _record())
    assert sum(path.is_file() for path in tmp_path.rglob("*")) >= 3
    with pytest.raises(ValueError, match=r"^unknown wage table$"):
        judge.forget("establishment")
    # Outside a ``with``, so that nothing but ``forget`` itself can clean up.
    assert not list(tmp_path.iterdir())


def _unique(count: int) -> Iterator[Row]:
    for index in range(count):
        yield _record(
            file_id=f"invented-file-{index}", person_id=f"invented-person-{index}"
        )


def _peak(count: int, folder: Path | None, *, old: bool) -> int:
    gc.collect()
    tracemalloc.start()
    try:
        if old:
            _old((), tuple(_unique(count)))
        else:
            with _class()(
                DEPENDENCIES, COVERAGE, work_folder=held(folder), run_bytes=1_024_000
            ) as judge:
                for index, row in enumerate(_unique(count)):
                    judge.row(Tally(), "salary_record", index, row)
                assert (
                    sum(path.is_file() for path in folder.rglob("*")) >= 3
                    if folder
                    else True
                )
                judge.end(Tally())
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def test_t1_bounded_memory(tmp_path: Path) -> None:
    _class()
    old_growth = _peak(12000, None, old=True) - _peak(4000, None, old=True)
    new_growth = _peak(12000, tmp_path, old=False) - _peak(4000, tmp_path, old=False)
    print("memory_growth_bytes", {"new": new_growth, "old": old_growth})
    assert new_growth < old_growth / 10, (new_growth, old_growth)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("filed", [True, False], ids=["filed", "orphans"])
def test_t1_memory_does_not_grow_with_one_file_identifier(
    tmp_path: Path, filed: bool
) -> None:
    def end_peak(count: int) -> int:
        tally = Tally()
        # As many runs for both counts: each open run has a buffer of its own.
        with _class()(
            DEPENDENCIES, COVERAGE, work_folder=held(tmp_path), run_bytes=120 * count
        ) as judge:
            for index in range(count):
                if filed:
                    judge.row(tally, "salary_file", index, _file())
                judge.row(tally, "salary_record", index, _record())
            assert sum(path.is_file() for path in tmp_path.rglob("*")) >= 6
            gc.collect()
            tracemalloc.start()
            try:
                judge.end(tally)
                peak = tracemalloc.get_traced_memory()[1]
            finally:
                tracemalloc.stop()
        said = {entry.reason: entry.count for entry in tally.entries()}
        if filed:
            assert said["RECORD_COUNT"] == said["WAGE_TOTAL"] == count
        else:
            assert said["ORPHAN_RECORD"] == count
        return peak

    growth = end_peak(12000) - end_peak(4000)
    # Less than one held number for each further row.
    assert growth < 16 * 8000, growth


@pytest.mark.parametrize("files,records,entries,marks", HAND_CASES)
def test_reference_countercases(
    files: tuple[Row, ...],
    records: tuple[Row, ...],
    entries: list[Entry],
    marks: set[tuple[str, int]],
) -> None:
    expected = _old(files, records)
    assert expected.entries() == entries
    assert expected.quarantine == marks


def test_row_reasons_are_immediate_and_share_waits(tmp_path: Path) -> None:
    tally = Tally()
    file = _file(salary_month="2026-02")
    record = _record(basic_salary="0", deductions="1")
    with _class()(
        DEPENDENCIES, COVERAGE, work_folder=held(tmp_path), run_bytes=1
    ) as judge:
        judge.row(tally, "salary_file", 0, file)
        judge.row(tally, "salary_record", 0, record)
        assert tally.entries() == [
            Entry("DAT-43", "BASIC_NOT_POSITIVE", 1, "refuse"),
            Entry("DAT-43", "DEDUCTION_REASON", 1, "refuse"),
            Entry("DAT-46", "WRONG_MONTH", 1, "refuse"),
            Entry("DAT-45", "WAGE_MONTH_UNCOVERED", 1, "refuse"),
        ]
        file.clear()
        record.clear()
        judge.end(tally)
    _same(
        tally,
        _old(
            (_file(salary_month="2026-02"),),
            (_record(basic_salary="0", deductions="1"),),
        ),
    )


class _WalkedIds(frozenset[str]):
    """The establishments of one register month, counting their walks."""

    walks = 0

    def __iter__(self) -> Iterator[str]:
        self.walks += 1
        return super().__iter__()


class _WalkedEntities(tuple[tuple[str, frozenset[str]], ...]):
    """The legal entities of one register month, counting their walks."""

    walks = 0

    def __iter__(self) -> Iterator[tuple[str, frozenset[str]]]:
        self.walks += 1
        return super().__iter__()


@pytest.mark.parametrize("count", [5, 40])
def test_the_register_is_prepared_once_for_all_pay_files(count: int) -> None:
    shops = _WalkedIds({SHOPS[0]})
    entities = _WalkedEntities(((SHOPS[2], frozenset({SHOPS[0]})),))
    dependencies = FeedDependencies(
        register_months=(RegisterMonth(MONTHS[0], shops, entities),)
    )
    tally = Tally()
    with _class()(dependencies, COVERAGE) as judge:
        for index in range(count):
            shop = SHOPS[index % 3]
            judge.row(
                tally, "salary_file", index, _file(employer_establishment_id=shop)
            )
    absent = len(range(1, count, 3))
    assert [entry.reason for entry in tally.entries()] == ["ESTABLISHMENT_ABSENT"]
    assert len(tally.quarantine) == absent
    assert shops.walks <= 2
    assert entities.walks <= 2
