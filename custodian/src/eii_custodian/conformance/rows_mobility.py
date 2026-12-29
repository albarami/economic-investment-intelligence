"""Row form of the mobility.v1 rules: judge one row, keep no growing set of keys."""

from __future__ import annotations

from contextlib import ExitStack
from decimal import Decimal
from pathlib import Path
from typing import Self

from eii_custodian.conformance.constants import (
    ORDINARY_DAY_TYPES,
    PANEL_MINIMUM,
    PRESENCE_SEGMENTS,
    TABLE_ORDINALS,
    Step,
)
from eii_custodian.conformance.key_log import KeyLog, walk
from eii_custodian.conformance.models import NationalityList
from eii_custodian.conformance.rules_mobility import (
    SPLIT_KINDS,
    Row,
    _amount,
    _date,
    _integer,
    _key,
    _nationality_value,
    _value_allowed,
)
from eii_custodian.conformance.tally import Tally

COUNT_TABLES = {
    "presence_hourly": (("cell",), "expanded_presence", True),
    "od_hourly": (("origin_cell", "destination_cell"), "expanded_trips", False),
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
CONTRACT = frozenset((*COUNT_TABLES, *SPLIT_OF))
VALUE_PART = 0
NEGATIVE_PART = 1
ORPHAN_PART = 2
NATIONALITY_PART = 3
COUNT_MARK = "c"
SPLIT_MARK = "s"


class MobilityRows:
    """Judge mobility.v1 one row at a time and say the same report as check_mobility."""

    def __init__(
        self,
        catalogue: dict[str, tuple[str, str]] | None,
        nationality: NationalityList,
        *,
        work_folder: Path | None = None,
        run_bytes: int = 20_000_000,
    ) -> None:
        self._catalogue = catalogue
        values = None if nationality.values is None else tuple(nationality.values)
        self._nationality = NationalityList(values=values, refusal=nationality.refusal)
        self._folder = work_folder
        self._run_bytes = run_bytes
        self._logs = {name: self._new_log() for name in CONTRACT}
        self._needed = {name: False for name in CONTRACT}
        self._missing_cell = {name: False for name in CONTRACT}
        self._table_window: dict[str, tuple[str, str] | None] = {
            name: None for name in CONTRACT
        }
        self._table_conflict = {name: False for name in CONTRACT}
        self._list_needed = {name: False for name in SPLIT_OF}

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_raised: object) -> None:
        self.close()

    def _new_log(self) -> KeyLog:
        return KeyLog(self._folder, self._run_bytes)

    def row(self, tally: Tally, table: str, index: int, row: Row) -> None:
        """Say what this row tells alone, write its log line and keep no row."""
        try:
            self._check_table(table)
            if table in COUNT_TABLES:
                self._count_row(tally, table, index, row)
            else:
                self._split_row(tally, table, index, row)
            self._window_row(tally, table, index, row)
            if table in CELL_FIELDS:
                self._cell_row(tally, table, index, row)
        except BaseException:
            self.close()
            raise

    @staticmethod
    def _check_table(table: str) -> None:
        if table not in CONTRACT:
            raise ValueError("the table is not of the contract")

    def forget(self, table: str) -> None:
        """Drop every line, count and flag kept from a refused table."""
        try:
            self._check_table(table)
            self._logs[table].close()
        except BaseException:
            self.close()
            raise
        self._logs[table] = self._new_log()
        self._needed[table] = False
        self._missing_cell[table] = False
        self._table_window[table] = None
        self._table_conflict[table] = False
        if table in self._list_needed:
            self._list_needed[table] = False

    def end(self, tally: Tally) -> None:
        """Say what only the end can tell, then leave no log and no file."""
        try:
            self._catalogue_end(tally)
            self._pair_end(tally, "presence_hourly", "presence_split_hourly")
            self._pair_end(tally, "od_hourly", "od_split_hourly")
            self._window_end(tally)
        finally:
            self.close()

    def close(self) -> None:
        """Remove every run file, also when one of the logs cannot be closed."""
        with ExitStack() as closed:
            for log in self._logs.values():
                closed.callback(log.close)

    def _count_row(self, tally: Tally, table: str, index: int, row: Row) -> None:
        row_step, _group_step = GROUP_STEPS[table]
        tally.at(row_step, TABLE_ORDINALS[table])
        panel = row.get("panel_devices", "")
        parsed = _integer(panel)
        if parsed is None and panel != "":
            parsed = PANEL_MINIMUM - 1
        if parsed is not None and parsed < PANEL_MINIMUM:
            tally.hit("DAT-60", "PANEL_BELOW_MINIMUM", table, index)
        tally.at(RANGE_STEPS[table], TABLE_ORDINALS[table])
        factor = row.get("expansion_factor", "")
        parsed_factor = _amount(factor) if factor else None
        if parsed_factor is not None and parsed_factor < 1:
            tally.once("DAT-64", "EXPANSION_FACTOR", index)
        hour = row.get("hour", "")
        parsed_hour = _integer(hour)
        if parsed_hour is not None and parsed_hour not in range(24):
            tally.once("DAT-64", "HOUR_OUT_OF_RANGE", index)
        if (
            row.get("summer") == "true"
            and row.get("day_type") not in ORDINARY_DAY_TYPES
        ):
            tally.once("DAT-64", "SUMMER_EVENT_DAY", index)
        area, total_field, _presence = COUNT_TABLES[table]
        self._logs[table].add(
            _key(row, area),
            index,
            COUNT_MARK,
            row.get("segment", ""),
            panel,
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
        if count is not None and count < 0:
            tally.once("DAT-169", "NEGATIVE_COUNT", index)
        area = SPLIT_OF[table][1]
        self._logs[table].add(
            _key(row, area),
            index,
            SPLIT_MARK,
            kind,
            value,
            row.get("count", ""),
        )

    def _window_row(self, tally: Tally, table: str, index: int, row: Row) -> None:
        tally.at(Step.MOBILITY_WINDOW_ROWS, TABLE_ORDINALS[table])
        start = row.get("observation_start", "")
        end = row.get("observation_end", "")
        if _date(start) is not None and _date(end) is not None and start > end:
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
            resolution, in_greater_doha = self._catalogue[cell]
            if resolution not in {"7", "8", "9"} or in_greater_doha not in {
                "true",
                "false",
            }:
                tally.once("DAT-62", "CATALOGUE_RESOLUTION_MISSING", index)
                continue
            if role == "od":
                if resolution != "7":
                    tally.once("DAT-62", "CELL_RESOLUTION", index)
            elif resolution not in {"8", "9"}:
                tally.once("DAT-62", "CELL_RESOLUTION", index)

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
        _area, total_field, presence = COUNT_TABLES[count_table]
        _row_step, group_step = GROUP_STEPS[count_table]
        current: tuple[str, ...] | None = None
        count_lines: list[tuple[int, tuple[str, ...]]] = []
        split_lines: list[tuple[int, tuple[str, ...]]] = []
        for key, index, rest in walk(self._logs[count_table], self._logs[split_table]):
            if current is not None and key != current:
                self._finish_group(
                    tally,
                    count_table,
                    split_table,
                    count_lines,
                    split_lines,
                    total_field,
                    presence,
                    group_step,
                )
                count_lines = []
                split_lines = []
            current = key
            if rest[0] == COUNT_MARK:
                count_lines.append((index, rest))
            else:
                split_lines.append((index, rest))
        if current is not None:
            self._finish_group(
                tally,
                count_table,
                split_table,
                count_lines,
                split_lines,
                total_field,
                presence,
                group_step,
            )
        _row_step, list_step, _totals_step = SPLIT_STEPS[split_table]
        tally.at(list_step, TABLE_ORDINALS[split_table])
        if self._list_needed[split_table] and self._nationality.refusal is not None:
            tally.once("DAT-169", self._nationality.refusal)

    def _finish_group(
        self,
        tally: Tally,
        count_table: str,
        split_table: str,
        count_lines: list[tuple[int, tuple[str, ...]]],
        split_lines: list[tuple[int, tuple[str, ...]]],
        total_field: str,
        presence: bool,
        group_step: int,
    ) -> None:
        total: Decimal | str | None = None
        first = 0
        if count_lines:
            first = min(index for index, _rest in count_lines)
            members_rows = [
                (
                    index,
                    {
                        "segment": rest[1],
                        "panel_devices": rest[2],
                        total_field: rest[3],
                    },
                )
                for index, rest in count_lines
            ]
            total = self._kept_total(members_rows, total_field, presence)
            tally.at(group_step, TABLE_ORDINALS[count_table])
            if total == "negative":
                tally.once("DAT-169", "NEGATIVE_COUNT")
        kept = isinstance(total, Decimal)
        row_step, _list_step, totals_step = SPLIT_STEPS[split_table]
        sums: dict[str, Decimal] = {}
        seen: set[str] = set()
        for index, rest in split_lines:
            if not kept:
                tally.at(row_step, TABLE_ORDINALS[split_table], ORPHAN_PART)
                tally.once("DAT-169", "SPLIT_ORPHAN_CELL", index)
                continue
            kind = rest[1]
            value = rest[2]
            count = _amount(rest[3])
            if count is not None:
                sums[kind] = sums.get(kind, Decimal("0")) + count
            seen.add(kind)
            if kind == "nationality_group":
                self._list_needed[split_table] = True
                tally.at(row_step, TABLE_ORDINALS[split_table], NATIONALITY_PART)
                _nationality_value(tally, value, self._nationality, index)
        if not kept or not isinstance(total, Decimal):
            return
        for part, kind in enumerate(SPLIT_KINDS):
            tally.at(totals_step, TABLE_ORDINALS[split_table], part)
            if kind not in seen:
                tally.once("DAT-169", "SPLIT_KIND_MISSING", first)
            elif sums.get(kind, Decimal("0")) != total:
                tally.once("DAT-169", "SPLIT_SUM_MISMATCH", first)

    def _kept_total(
        self,
        members_rows: list[tuple[int, Row]],
        total_field: str,
        presence: bool,
    ) -> Decimal | str | None:
        members: dict[str, Row] = {}
        for _index, row in members_rows:
            members[row.get("segment", "")] = row
        if presence:
            if not all(name in members for name in PRESENCE_SEGMENTS):
                return None
            panels = [
                members[name].get("panel_devices", "") for name in PRESENCE_SEGMENTS
            ]
            if any(
                not panel.isdigit() or int(panel) < PANEL_MINIMUM for panel in panels
            ):
                return None
            amounts = [
                _amount(members[name].get("expanded_presence", ""))
                for name in PRESENCE_SEGMENTS
            ]
            if any(value is None for value in amounts):
                return None
            if any(value < 0 for value in amounts if value is not None):
                return "negative"
            return sum(
                (
                    Decimal(members[name]["expanded_presence"])
                    for name in PRESENCE_SEGMENTS
                ),
                Decimal("0"),
            )
        row = next(iter(members.values()))
        parsed_total = _amount(row.get(total_field, ""))
        if (
            row.get("panel_devices", "").isdigit()
            and int(row["panel_devices"]) >= PANEL_MINIMUM
            and parsed_total is not None
        ):
            if parsed_total < 0:
                return "negative"
            return Decimal(row[total_field])
        return None
