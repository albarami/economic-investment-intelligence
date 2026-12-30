"""Row-wise wages checks beside the unchanged whole-table reference rules."""

from contextlib import closing
from decimal import Decimal
from itertools import groupby
from typing import Self

from eii_custodian.conformance.constants import (
    BASIC_BELOW_FLOOR_MAXIMUM,
    CONTRACT_TABLES,
    TABLE_ORDINALS,
    Step,
)
from eii_custodian.conformance.identifiers import normalise
from eii_custodian.conformance.key_log import KeyLogs, repeated, walk
from eii_custodian.conformance.models import FeedDependencies
from eii_custodian.conformance.quality import basic_below_floor, share_reaches
from eii_custodian.conformance.rules_wages import (
    Row,
    _bands,
    _covered,
    _file_totals,
    _full_month,
    _normalisation,
    _records,
    _window,
    added_amount,
    readable_amount,
    register_row,
    register_sets,
    sequence_key,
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


RECORD_LOGS = ("nets", "sequences", "people")  # the logs of salary_record
# In one file identifier the walk meets that files exist, then the records, then what
# the files state: each line is judged as it comes, and no group is held.
FILE_SEEN = "0"
RECORD_SEEN = "1"
FILE_STATED = "2"


class WageRows:
    """Judge each row, retaining only log lines and feed-wide share counters.

    With a work folder, KeyLog spills sorted runs. The end walk holds one line and
    the count and sum of one file identifier; its amounts are added in feed order.
    The caller discards a refused table's tally draft before calling forget.
    """

    def __init__(
        self,
        dependencies: FeedDependencies,
        coverage_months: tuple[tuple[str, str], ...],
        reference_period: str = "",
        *,
        work_folder: int | None = None,
        run_bytes: int = 20_000_000,
    ) -> None:
        self._dependencies = dependencies
        self._register = register_sets(dependencies)  # once, never for each file
        self._coverage = coverage_months
        self._period = reference_period
        log_budget = run_bytes // 4  # one waiting-line budget shared by four logs
        self._logs = KeyLogs(("files", *RECORD_LOGS), work_folder, log_budget)
        self._full = 0  # records with a basic amount and full-month working days
        self._below = 0  # those records whose basic amount is below the wage floor

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, kind: object, problem: BaseException | None, trace: object
    ) -> None:
        self._logs.__exit__(kind, problem, trace)

    def row(self, tally: Tally, table: str, index: int, row: Row) -> None:
        """Say single-row reasons now, and log the keys needed at the end."""
        with self._logs.closed_on_error():
            self._table(table)
            if table == "salary_file":
                self._file(tally, index, row)
            else:
                self._record(tally, index, row)

    @staticmethod
    def _table(table: str) -> None:
        if table not in CONTRACT_TABLES["wages.v1"]:
            raise ValueError("unknown wage table")

    def _file(self, tally: Tally, index: int, row: Row) -> None:
        file_id = normalise(row.get("file_id", ""))
        self._logs["files"].add((file_id, FILE_SEEN), index)
        self._logs["files"].add(
            (file_id, FILE_STATED),
            index,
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
        if (
            _full_month(row)
            and readable_amount(row.get("basic_salary", "")) is not None
        ):
            self._full += 1
            self._below += basic_below_floor(row["basic_salary"])
        file_id = normalise(row.get("file_id", ""))
        net = row.get("net_salary", "")
        self._logs["nets"].add((file_id, RECORD_SEEN), index, net)
        text = row.get("record_sequence", "")
        key = sequence_key(text)
        kind = "text" if isinstance(key, str) else "number"
        self._logs["sequences"].add((file_id, kind, str(key)), index)
        self._logs["people"].add((file_id, normalise(row.get("person_id", ""))), index)

    def forget(self, table: str) -> None:
        """Discard all log lines and counters belonging to a refused table."""
        with self._logs.closed_on_error():
            self._table(table)
            if table == "salary_file":
                self._logs.renew("files")
            else:
                self._logs.renew(*RECORD_LOGS)
                self._full = self._below = 0

    def end(self, tally: Tally) -> None:
        """Say cross-row reasons at their original places, then remove the logs."""
        with self._logs.closed_at_end():
            self._join(tally)
            tally.at(Step.WAGES_FILE_RECORDS, TABLE_ORDINALS["salary_record"], 1)
            for index in repeated(self._logs["sequences"]):
                tally.hit("DAT-41", "DUPLICATE_SEQUENCE", "salary_record", index)
            tally.at(Step.WAGES_RECORD_ROWS, TABLE_ORDINALS["salary_record"])
            for index in repeated(self._logs["people"]):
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

    def _join(self, tally: Tally) -> None:
        with closing(walk(self._logs["files"], self._logs["nets"])) as lines:
            for _file_id, group in groupby(lines, key=lambda line: line[0][0]):
                files = records = 0
                net = Decimal(0)  # same currency units as total_salaries, unrounded
                for (_file_id, seen), index, rest in group:
                    if seen == FILE_SEEN:
                        files += 1
                    elif seen == RECORD_SEEN:
                        records += 1
                        amount = readable_amount(rest[0])
                        if amount is not None:
                            summed = added_amount(net, amount)
                            if summed is not None:
                                net = summed
                        if not files:
                            tally.at(
                                Step.WAGES_FILE_RECORDS, TABLE_ORDINALS["salary_record"]
                            )
                            tally.hit("DAT-41", "ORPHAN_RECORD", "salary_record", index)
                    else:
                        stated = {"record_count": rest[0], "total_salaries": rest[1]}
                        tally.at(Step.WAGES_FILE_TOTALS, TABLE_ORDINALS["salary_file"])
                        _file_totals(tally, stated, index, records, net)
                if files > 1:
                    tally.at(Step.WAGES_FILE_DUPLICATES, TABLE_ORDINALS["salary_file"])
                    tally.once("DAT-41", "DUPLICATE_FILE")

    def close(self) -> None:
        """Remove every run file; a log that could not be closed is tried again."""
        self._logs.close()
        self._full = self._below = 0
