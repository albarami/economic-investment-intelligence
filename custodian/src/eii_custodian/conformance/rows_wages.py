"""Row-wise wages checks beside the unchanged whole-table reference rules."""

from contextlib import ExitStack, closing
from decimal import Decimal
from itertools import groupby
from pathlib import Path
from typing import Self

from eii_custodian.conformance.constants import (
    BASIC_BELOW_FLOOR_MAXIMUM,
    CONTRACT_TABLES,
    FULL_MONTH_DAYS,
    TABLE_ORDINALS,
    WAGE_TOTAL_TOLERANCE,
    Step,
)
from eii_custodian.conformance.identifiers import normalise
from eii_custodian.conformance.key_log import KeyLog, repeated, walk
from eii_custodian.conformance.models import FeedDependencies
from eii_custodian.conformance.quality import basic_below_floor, share_reaches
from eii_custodian.conformance.rules_wages import (
    INTEGER_FORM,
    Row,
    _bands,
    _covered,
    _normalisation,
    _records,
    _window,
    register_row,
    register_sets,
)
from eii_custodian.conformance.tally import Tally


class _AtRow(Tally):
    """Call an existing singleton rule at its original row and part.

    The singleton's share is withheld: only the whole feed can judge that share.
    Its basic-amount and deduction predicates are used without a second copy.
    """

    def __init__(self, tally: Tally, index: int) -> None:
        super().__init__()
        self._target = tally
        self._index = index

    def at(self, step: int, table: int, part: int = 0) -> None:
        self._target.at(step, table, 1 if step == Step.WAGES_RECORD_ROWS else part)

    def hit(
        self,
        rule_id: str,
        reason: str,
        table: str | None = None,
        index: int | None = None,
    ) -> None:
        self._target.hit(
            rule_id, reason, table, self._index if index is not None else None
        )

    def once(self, rule_id: str, reason: str, index: int | None = None) -> None:
        if reason != "QUALITY_SHARE_MISMATCH":
            self._target.once(
                rule_id, reason, self._index if index is not None else None
            )


class WageRows:
    """Judge each row, retaining only log lines and feed-wide share counters.

    With a work folder, KeyLog spills sorted runs. The end walk holds only one
    file-identifier group; amounts within that group are added in feed order.
    The caller discards a refused table's tally draft before calling forget.
    """

    def __init__(
        self,
        dependencies: FeedDependencies,
        coverage_months: tuple[tuple[str, str], ...],
        reference_period: str = "",
        *,
        work_folder: Path | None = None,
        run_bytes: int = 20_000_000,
    ) -> None:
        self._dependencies = dependencies
        self._register = register_sets(dependencies)  # once, never for each file
        self._coverage = coverage_months
        self._period = reference_period
        log_budget = run_bytes // 4  # one waiting-line budget shared by four logs
        self._files = KeyLog(work_folder, log_budget)
        self._nets = KeyLog(work_folder, log_budget)
        self._sequences = KeyLog(work_folder, log_budget)
        self._people = KeyLog(work_folder, log_budget)
        self._full = 0  # records with a basic amount and full-month working days
        self._below = 0  # those records whose basic amount is below the wage floor

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_raised: object) -> None:
        self.close()

    def row(self, tally: Tally, table: str, index: int, row: Row) -> None:
        """Say single-row reasons now, and log the keys needed at the end."""
        try:
            self._table(table)
            if table == "salary_file":
                self._file(tally, index, row)
            else:
                self._record(tally, index, row)
        except BaseException:
            self.close()
            raise

    @staticmethod
    def _table(table: str) -> None:
        if table not in CONTRACT_TABLES["wages.v1"]:
            raise ValueError("unknown wage table")

    def _file(self, tally: Tally, index: int, row: Row) -> None:
        self._files.add(
            (normalise(row.get("file_id", "")),),
            index,
            "file",
            row.get("record_count", ""),
            row.get("total_salaries", ""),
        )
        ordinal = TABLE_ORDINALS["salary_file"]
        if self._dependencies.register_months:
            tally.at(Step.WAGES_REGISTER_ROWS, ordinal)
            register_row(tally, row, index, self._register)
        else:
            tally.at(Step.WAGES_REGISTER_CHECK, ordinal)
            tally.once("DAT-46", "MISSING_REGISTER_SNAPSHOT")
        _covered(_AtRow(tally, index), (row,), self._coverage, "")

    def _record(self, tally: Tally, index: int, row: Row) -> None:
        _records(_AtRow(tally, index), (row,))
        basic, days = row.get("basic_salary", ""), row.get("working_days", "")
        if basic and days.isdigit() and int(days) >= FULL_MONTH_DAYS:
            self._full += 1
            self._below += basic_below_floor(basic)
        file_id = normalise(row.get("file_id", ""))
        self._nets.add((file_id,), index, "record", row.get("net_salary", ""))
        text = row.get("record_sequence", "")
        numeric = INTEGER_FORM.fullmatch(text) is not None
        sequence = str(int(text)) if numeric else text
        self._sequences.add((file_id, "number" if numeric else "text", sequence), index)
        self._people.add((file_id, normalise(row.get("person_id", ""))), index)

    def forget(self, table: str) -> None:
        """Discard all log lines and counters belonging to a refused table."""
        try:
            self._table(table)
            if table == "salary_file":
                self._files.close()
            else:
                for log in (self._nets, self._sequences, self._people):
                    log.close()
                self._full = self._below = 0
        except BaseException:
            self.close()
            raise

    def end(self, tally: Tally) -> None:
        """Say cross-row reasons at their original places, then remove the logs."""
        try:
            self._join(tally)
            tally.at(Step.WAGES_FILE_RECORDS, TABLE_ORDINALS["salary_record"], 1)
            for index in repeated(self._sequences):
                tally.hit("DAT-41", "DUPLICATE_SEQUENCE", "salary_record", index)
            tally.at(Step.WAGES_RECORD_ROWS, TABLE_ORDINALS["salary_record"])
            for index in repeated(self._people):
                tally.hit("DAT-42", "DUPLICATE_PERSON_FILE", "salary_record", index)
            tally.at(Step.WAGES_RECORD_SHARE, TABLE_ORDINALS["salary_record"])
            if self._full and share_reaches(
                self._below, self._full, BASIC_BELOW_FLOOR_MAXIMUM
            ):
                tally.once("DAT-47", "QUALITY_SHARE_MISMATCH")
            _bands(tally, (), ())
            _window(tally, self._coverage, self._dependencies)
            _covered(tally, (), self._coverage, self._period)
            _normalisation(tally, self._dependencies)
        finally:
            self.close()

    def _join(self, tally: Tally) -> None:
        with closing(walk(self._files, self._nets)) as lines:
            for _key, group in groupby(lines, key=lambda line: line[0]):
                files: list[tuple[int, str, str]] = []
                records: list[int] = []
                net = Decimal(0)  # same currency units as total_salaries, unrounded
                for _file_id, index, rest in group:
                    if rest[0] == "file":
                        files.append((index, rest[1], rest[2]))
                    else:
                        records.append(index)
                        if rest[1]:
                            net += Decimal(rest[1])
                if len(files) > 1:
                    tally.at(Step.WAGES_FILE_DUPLICATES, TABLE_ORDINALS["salary_file"])
                    tally.once("DAT-41", "DUPLICATE_FILE")
                if not files:
                    tally.at(Step.WAGES_FILE_RECORDS, TABLE_ORDINALS["salary_record"])
                    for index in records:
                        tally.hit("DAT-41", "ORPHAN_RECORD", "salary_record", index)
                self._totals(tally, files, len(records), net)

    @staticmethod
    def _totals(
        tally: Tally,
        files: list[tuple[int, str, str]],
        count: int,
        net: Decimal,
    ) -> None:
        tally.at(Step.WAGES_FILE_TOTALS, TABLE_ORDINALS["salary_file"])
        for index, count_text, total in files:
            stated = int(count_text) if count_text.isdigit() else -1
            if stated != count:
                tally.hit("DAT-41", "RECORD_COUNT", "salary_file", index)
            if total and abs(Decimal(total) - net) > WAGE_TOTAL_TOLERANCE:
                tally.hit("DAT-47", "WAGE_TOTAL", "salary_file", index)

    def close(self) -> None:
        """Attempt every log's cleanup, including when another cleanup fails."""
        with ExitStack() as cleanup:
            for log in (self._files, self._nets, self._sequences, self._people):
                cleanup.callback(log.close)
        self._full = self._below = 0
