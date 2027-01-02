"""Row form of the mobility.v1 rules: judge one row, keep no growing set of keys."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Self

from eii_custodian.conformance.constants import (
    PRESENCE_SEGMENTS,
    TABLE_ORDINALS,
    Step,
)
from eii_custodian.conformance.key_log import KeyLogs, walk
from eii_custodian.conformance.models import NationalityList
from eii_custodian.conformance.rules_mobility import (
    SPLIT_KINDS,
    Row,
    _amount,
    _group_total,
    _key,
    _nationality_value,
    _observation_reversed,
    _panel_refused,
    _range_reasons,
    _resolution_reason,
    _value_allowed,
)
from eii_custodian.conformance.tally import Tally

COUNT_TABLES = {
    "presence_hourly": (("cell",), "expanded_presence"),
    "od_hourly": (("origin_cell", "destination_cell"), "expanded_trips"),
}
SPLIT_OF = {
    "presence_split_hourly": ("presence_hourly", ("cell",)),
    "od_split_hourly": ("od_hourly", ("origin_cell", "destination_cell")),
}
SPLIT_STEPS = {
    "presence_split_hourly": (
        Step.MOBILITY_PRESENCE_SPLIT_ROWS,
        Step.MOBILITY_PRESENCE_SPLIT_LIST,
        Step.MOBILITY_PRESENCE_SPLIT_TOTALS,
    ),
    "od_split_hourly": (
        Step.MOBILITY_FLOW_SPLIT_ROWS,
        Step.MOBILITY_FLOW_SPLIT_LIST,
        Step.MOBILITY_FLOW_SPLIT_TOTALS,
    ),
}
GROUP_STEPS = {
    "presence_hourly": (Step.MOBILITY_PRESENCE_ROWS, Step.MOBILITY_PRESENCE_GROUPS),
    "od_hourly": (Step.MOBILITY_FLOW_ROWS, Step.MOBILITY_FLOW_GROUPS),
}
RANGE_STEPS = {
    "presence_hourly": Step.MOBILITY_RANGE_PRESENCE,
    "od_hourly": Step.MOBILITY_RANGE_FLOW,
}
CELL_FIELDS = {
    "presence_hourly": (("cell", 0, "presence"),),
    "od_hourly": (("origin_cell", 0, "od"), ("destination_cell", 1, "od")),
}
CONTRACT = (*COUNT_TABLES, *SPLIT_OF)
VALUE_PART = 0
NEGATIVE_PART = 1
ORPHAN_PART = 2
NATIONALITY_PART = 3
# The last field of a log key: in one group the counts come before the splits, and
# the splits come kind by kind.
COUNT_MARK = "c"
SPLIT_MARK = "s"


class _Group:
    """What the end walk holds of one group, however many rows repeat its key."""

    def __init__(self, first: int) -> None:
        self.first = first  # its first count row
        self.members: dict[str, Row] = {}  # the last row of each deciding segment
        self.judged = False
        self.total: Decimal | None = None  # None: no kept group
        self.kind = ""
        self.sum = Decimal("0")  # of the kind that is being read
        self.sums: dict[str, Decimal] = {}  # of the finished kinds of SPLIT_KINDS

    def close_kind(self) -> None:
        if self.kind in SPLIT_KINDS:
            self.sums[self.kind] = self.sum
        self.sum = Decimal("0")


class MobilityRows:
    """Judge mobility.v1 one row at a time and say the same report as check_mobility."""

    def __init__(
        self,
        catalogue: dict[str, tuple[str, str]] | None,
        nationality: NationalityList,
        *,
        work_folder: int | None = None,
        run_bytes: int = 20_000_000,
    ) -> None:
        self._catalogue = catalogue
        self._groups = frozenset(nationality.values or ())
        self._no_group = NationalityList(refusal=nationality.refusal)
        self._logs = KeyLogs(CONTRACT, work_folder, run_bytes)
        self._needed = {name: False for name in CONTRACT}
        self._missing_cell = {name: False for name in CONTRACT}
        self._table_window: dict[str, tuple[str, str] | None] = {
            name: None for name in CONTRACT
        }
        self._table_conflict = {name: False for name in CONTRACT}
        self._list_needed = {name: False for name in SPLIT_OF}
        self._arithmetic: dict[str, InvalidOperation] = {}

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, kind: object, problem: BaseException | None, trace: object
    ) -> None:
        self._logs.__exit__(kind, problem, trace)

    def row(self, tally: Tally, table: str, index: int, row: Row) -> None:
        """Say what this row tells alone, write its log line and keep no row."""
        with self._logs.closed_on_error():
            self._check_table(table)
            if table in COUNT_TABLES:
                self._count_row(tally, table, index, row)
            else:
                self._split_row(tally, table, index, row)
            self._window_row(tally, table, index, row)
            if table in CELL_FIELDS:
                self._cell_row(tally, table, index, row)

    @staticmethod
    def _check_table(table: str) -> None:
        if table not in CONTRACT:
            raise ValueError("the table is not of the contract")

    def forget(self, table: str) -> None:
        """Drop every line, count and flag kept from a refused table.

        What `row` already said stays in its tally. The caller must discard the
        draft tally that took the hits of the refused table, and start again.
        """
        with self._logs.closed_on_error():
            self._check_table(table)
            self._logs.renew(table)
        self._arithmetic.pop(table, None)
        self._needed[table] = False
        self._missing_cell[table] = False
        self._table_window[table] = None
        self._table_conflict[table] = False
        if table in self._list_needed:
            self._list_needed[table] = False

    def end(self, tally: Tally) -> None:
        """Say what only the end can tell, then leave no log and no file."""
        with self._logs.closed_at_end():
            for table in CONTRACT:
                if table in self._arithmetic:
                    raise self._arithmetic[table]
            self._catalogue_end(tally)
            self._pair_end(tally, "presence_hourly", "presence_split_hourly")
            self._pair_end(tally, "od_hourly", "od_split_hourly")
            self._window_end(tally)

    def close(self) -> None:
        """Remove every run file; a log that could not be closed is tried again."""
        self._logs.close()

    def _count_row(self, tally: Tally, table: str, index: int, row: Row) -> None:
        row_step, _group_step = GROUP_STEPS[table]
        tally.at(row_step, TABLE_ORDINALS[table])
        if _panel_refused(row):
            tally.hit("DAT-60", "PANEL_BELOW_MINIMUM", table, index)
        tally.at(RANGE_STEPS[table], TABLE_ORDINALS[table])
        try:
            reasons = tuple(_range_reasons(row))
        except InvalidOperation as error:
            self._arithmetic.setdefault(table, error.with_traceback(None))
            reasons = ()
        for reason in reasons:
            tally.once("DAT-64", reason, index)
        area, total_field = COUNT_TABLES[table]
        self._logs[table].add(
            (*_key(row, area), COUNT_MARK),
            index,
            row.get("segment", ""),
            row.get("panel_devices", ""),
            row.get(total_field, ""),
        )

    def _split_row(self, tally: Tally, table: str, index: int, row: Row) -> None:
        row_step, _list_step, _totals_step = SPLIT_STEPS[table]
        tally.at(row_step, TABLE_ORDINALS[table], VALUE_PART)
        kind = row.get("split_kind", "")
        value = row.get("split_value", "")
        if kind in {"age_band", "gender"} and not _value_allowed(kind, value):
            tally.once("DAT-169", "SPLIT_VALUE_NOT_IN_LIST", index)
        tally.at(row_step, TABLE_ORDINALS[table], NEGATIVE_PART)
        count = _amount(row.get("count", ""))
        try:
            negative = count is not None and count < 0
        except InvalidOperation as error:
            self._arithmetic.setdefault(table, error.with_traceback(None))
            negative = False
        if negative:
            tally.once("DAT-169", "NEGATIVE_COUNT", index)
        area = SPLIT_OF[table][1]
        self._logs[table].add(
            (*_key(row, area), SPLIT_MARK + kind),
            index,
            value,
            row.get("count", ""),
        )

    def _window_row(self, tally: Tally, table: str, index: int, row: Row) -> None:
        tally.at(Step.MOBILITY_WINDOW_ROWS, TABLE_ORDINALS[table])
        start = row.get("observation_start", "")
        end = row.get("observation_end", "")
        if _observation_reversed(start, end):
            tally.hit("DAT-05", "OBSERVATION_REVERSED", table, index)
        if start or end:
            pair = (start, end)
            held = self._table_window[table]
            if held is None:
                self._table_window[table] = pair
            elif pair != held:
                self._table_conflict[table] = True

    def _cell_row(self, tally: Tally, table: str, index: int, row: Row) -> None:
        for field, part, role in CELL_FIELDS[table]:
            cell = row.get(field, "")
            if not cell:
                continue
            self._needed[table] = True
            if self._catalogue is None:
                continue
            if cell not in self._catalogue:
                self._missing_cell[table] = True
                continue
            tally.at(Step.MOBILITY_CELL_DETAILS, TABLE_ORDINALS[table], part)
            reason = _resolution_reason(self._catalogue[cell], role)
            if reason is not None:
                tally.once("DAT-62", reason, index)

    def _catalogue_end(self, tally: Tally) -> None:
        tally.at(Step.MOBILITY_CELL_CHECK, TABLE_ORDINALS["presence_hourly"])
        if not any(self._needed[name] for name in CELL_FIELDS):
            return
        if self._catalogue is None:
            tally.once("DAT-62", "MISSING_CELL_CATALOGUE")
            return
        if any(self._missing_cell[name] for name in CELL_FIELDS):
            tally.once("DAT-62", "CELL_NOT_IN_CATALOGUE")

    def _window_end(self, tally: Tally) -> None:
        tally.at(Step.MOBILITY_WINDOW_END, TABLE_ORDINALS["presence_hourly"])
        seen: tuple[str, str] | None = None
        conflict = False
        for name in CONTRACT:
            if self._table_conflict[name]:
                conflict = True
            pair = self._table_window[name]
            if pair is None:
                continue
            if seen is None:
                seen = pair
            elif pair != seen:
                conflict = True
        if conflict:
            tally.once("DAT-05", "OBSERVATION_WINDOWS")

    def _pair_end(self, tally: Tally, count_table: str, split_table: str) -> None:
        current: tuple[str, ...] | None = None
        group = _Group(0)
        for key, index, rest in walk(self._logs[count_table], self._logs[split_table]):
            if key[:-1] != current:
                if current is not None:
                    self._finish_group(tally, count_table, split_table, group)
                current = key[:-1]
                group = _Group(index)
            if key[-1] == COUNT_MARK:
                self._keep_count(count_table, group, rest)
            else:
                self._judge_group(tally, count_table, group)
                kind = key[-1].removeprefix(SPLIT_MARK)
                self._judge_split(tally, split_table, group, index, kind, rest)
        if current is not None:
            self._finish_group(tally, count_table, split_table, group)
        _row_step, list_step, _totals_step = SPLIT_STEPS[split_table]
        tally.at(list_step, TABLE_ORDINALS[split_table])
        if self._list_needed[split_table] and self._no_group.refusal is not None:
            tally.once("DAT-169", self._no_group.refusal)

    @staticmethod
    def _keep_count(table: str, group: _Group, rest: tuple[str, ...]) -> None:
        """Keep the last row of a segment that can decide the group, and no other."""
        segment, panel, amount = rest
        if table == "presence_hourly":
            deciding = segment in PRESENCE_SEGMENTS
        else:  # a flow is judged by the first segment that came
            deciding = not group.members or segment in group.members
        if deciding:
            _area, total_field = COUNT_TABLES[table]
            group.members[segment] = {"panel_devices": panel, total_field: amount}

    @staticmethod
    def _judge_group(tally: Tally, table: str, group: _Group) -> None:
        """Find the total once, when the last count row of the group is read."""
        if group.judged:
            return
        group.judged = True
        if not group.members:
            return
        _area, total_field = COUNT_TABLES[table]
        group.total, negative = _group_total(group.members, table, total_field)
        if negative:
            _row_step, group_step = GROUP_STEPS[table]
            tally.at(group_step, TABLE_ORDINALS[table])
            tally.once("DAT-169", "NEGATIVE_COUNT")

    def _judge_split(
        self,
        tally: Tally,
        table: str,
        group: _Group,
        index: int,
        kind: str,
        rest: tuple[str, ...],
    ) -> None:
        row_step, _list_step, _totals_step = SPLIT_STEPS[table]
        if group.total is None:
            tally.at(row_step, TABLE_ORDINALS[table], ORPHAN_PART)
            tally.once("DAT-169", "SPLIT_ORPHAN_CELL", index)
            return
        if kind != group.kind:
            group.close_kind()
            group.kind = kind
        value, text = rest
        count = _amount(text)
        if count is not None:
            group.sum += count
        if kind == "nationality_group":
            self._list_needed[table] = True
            tally.at(row_step, TABLE_ORDINALS[table], NATIONALITY_PART)
            if value not in self._groups:  # the list is prepared once, not here
                _nationality_value(tally, value, self._no_group, index)

    def _finish_group(
        self, tally: Tally, count_table: str, split_table: str, group: _Group
    ) -> None:
        self._judge_group(tally, count_table, group)
        if group.total is None:
            return
        group.close_kind()
        _row_step, _list_step, totals_step = SPLIT_STEPS[split_table]
        for part, kind in enumerate(SPLIT_KINDS):
            tally.at(totals_step, TABLE_ORDINALS[split_table], part)
            if kind not in group.sums:
                tally.once("DAT-169", "SPLIT_KIND_MISSING", group.first)
            elif group.sums[kind] != group.total:
                tally.once("DAT-169", "SPLIT_SUM_MISMATCH", group.first)
