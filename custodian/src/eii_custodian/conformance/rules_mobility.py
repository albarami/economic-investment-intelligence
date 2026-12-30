"""Semantic checks for mobility.v1. Count tables and split tables stay apart."""

import datetime as dt
import re
from collections import defaultdict
from collections.abc import Iterator
from decimal import Decimal, InvalidOperation

from eii_custodian.conformance.constants import (
    AGE_BANDS,
    GENDER_VALUES,
    INTERNATIONAL_VISITORS,
    ORDINARY_DAY_TYPES,
    PANEL_MINIMUM,
    PRESENCE_SEGMENTS,
    TABLE_ORDINALS,
    Step,
)
from eii_custodian.conformance.models import NationalityList
from eii_custodian.conformance.schema_check import too_long_for_int, unsigned_whole
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]
SPLIT_KINDS = ("age_band", "gender", "nationality_group")
INTEGER_FORM = re.compile(r"-?[0-9]+")


def check_mobility(
    tally: Tally,
    tables: dict[str, tuple[Row, ...]],
    catalogue: dict[str, tuple[str, str]] | None,
    nationality: NationalityList,
) -> None:
    """Run the feed floor, the kept-cell rule and the per-kind sums."""
    presence = tables.get("presence_hourly", ())
    flows = tables.get("od_hourly", ())
    presence_kept = _count_rows(
        tally, presence, ("cell",), "presence_hourly", "expanded_presence"
    )
    flow_kept = _count_rows(
        tally,
        flows,
        ("origin_cell", "destination_cell"),
        "od_hourly",
        "expanded_trips",
    )
    _cells(tally, presence, flows, catalogue)
    _window(tally, tables)
    _range(tally, presence, flows)
    _splits(
        tally,
        tables.get("presence_split_hourly", ()),
        presence_kept,
        ("cell",),
        "presence_split_hourly",
        nationality,
    )
    _splits(
        tally,
        tables.get("od_split_hourly", ()),
        flow_kept,
        ("origin_cell", "destination_cell"),
        "od_split_hourly",
        nationality,
    )


def _integer(text: str) -> int | None:
    if INTEGER_FORM.fullmatch(text) and not too_long_for_int(text):
        return int(text)
    return None


def _amount(text: str) -> Decimal | None:
    if text == "":
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _count_rows(
    tally: Tally,
    rows: tuple[Row, ...],
    area: tuple[str, ...],
    table: str,
    total_field: str,
) -> dict[tuple[str, ...], Decimal]:
    row_step, group_step = (
        (Step.MOBILITY_PRESENCE_ROWS, Step.MOBILITY_PRESENCE_GROUPS)
        if table == "presence_hourly"
        else (Step.MOBILITY_FLOW_ROWS, Step.MOBILITY_FLOW_GROUPS)
    )
    tally.at(row_step, TABLE_ORDINALS.get(table, 0))
    grouped: dict[tuple[str, ...], dict[str, Row]] = defaultdict(dict)
    for index, row in enumerate(rows):
        if _panel_refused(row):
            tally.hit("DAT-60", "PANEL_BELOW_MINIMUM", table, index)
        key = _key(row, area)
        grouped[key][row.get("segment", "")] = row
    tally.at(group_step, TABLE_ORDINALS.get(table, 0))
    kept: dict[tuple[str, ...], Decimal] = {}
    for key, members in grouped.items():
        total, negative = _group_total(members, table, total_field)
        if negative:
            tally.once("DAT-169", "NEGATIVE_COUNT")
        elif total is not None:
            kept[key] = total
    return kept


def _panel_refused(row: Row) -> bool:
    """A stated panel that is below the floor, or that is no whole number."""
    panel = row.get("panel_devices", "")
    parsed = _integer(panel)
    if parsed is None:
        return panel != ""
    return parsed < PANEL_MINIMUM


def _group_total(
    members: dict[str, Row], table: str, total_field: str
) -> tuple[Decimal | None, bool]:
    """The total of a kept group, else None; and whether a negative amount drops it.

    `members` holds the last row of each segment in the order the segments came.
    Presence needs all its named segments; a flow is judged by its first segment.
    """
    if table == "presence_hourly":
        if not all(name in members for name in PRESENCE_SEGMENTS):
            return None, False
        deciding = [members[name] for name in PRESENCE_SEGMENTS]
    else:
        deciding = [next(iter(members.values()))]
    for row in deciding:
        panel = row.get("panel_devices", "")
        whole = unsigned_whole(panel)
        if whole is None or whole < PANEL_MINIMUM:
            return None, False
    amounts: list[Decimal] = []
    for row in deciding:
        amount = _amount(row.get(total_field, ""))
        if amount is None:
            return None, False
        amounts.append(amount)
    if any(amount < 0 for amount in amounts):
        return None, True
    if table == "presence_hourly":
        return sum(amounts, Decimal("0")), False
    return amounts[0], False  # as it is written: a sum would round a long amount


def _key(row: Row, area: tuple[str, ...]) -> tuple[str, ...]:
    return (
        *(row.get(name, "") for name in area),
        row.get("day_type", ""),
        row.get("summer", ""),
        row.get("hour", ""),
    )


def _cells(
    tally: Tally,
    presence: tuple[Row, ...],
    flows: tuple[Row, ...],
    catalogue: dict[str, tuple[str, str]] | None,
) -> None:
    tally.at(Step.MOBILITY_CELL_PRESENCE, TABLE_ORDINALS["presence_hourly"])
    needed: list[tuple[str, str]] = [
        (row.get("cell", ""), "presence") for row in presence if row.get("cell")
    ]
    tally.at(Step.MOBILITY_CELL_FLOW, TABLE_ORDINALS["od_hourly"])
    needed.extend(
        (row.get(name, ""), "od")
        for row in flows
        for name in ("origin_cell", "destination_cell")
        if row.get(name)
    )
    tally.at(Step.MOBILITY_CELL_CHECK, TABLE_ORDINALS["presence_hourly"])
    if not needed:
        return
    if catalogue is None:
        tally.once("DAT-62", "MISSING_CELL_CATALOGUE")
        return
    if any(cell not in catalogue for cell, _role in needed):
        tally.once("DAT-62", "CELL_NOT_IN_CATALOGUE")
    tally.at(Step.MOBILITY_CELL_DETAILS, TABLE_ORDINALS["presence_hourly"])
    for index, (cell, role) in enumerate(needed):
        if cell not in catalogue:
            continue
        reason = _resolution_reason(catalogue[cell], role)
        if reason is not None:
            tally.once("DAT-62", reason, index)


def _resolution_reason(entry: tuple[str, str], role: str) -> str | None:
    """Why a cell of the catalogue does not fit its role; None when it fits."""
    resolution, in_greater_doha = entry
    if resolution not in {"7", "8", "9"} or in_greater_doha not in {"true", "false"}:
        return "CATALOGUE_RESOLUTION_MISSING"
    fitting = {"7"} if role == "od" else {"8", "9"}
    return None if resolution in fitting else "CELL_RESOLUTION"


def _window(tally: Tally, tables: dict[str, tuple[Row, ...]]) -> None:
    """One observation window per feed, start not after end (section 6.5)."""
    windows: set[tuple[str, str]] = set()
    for ordinal, (name, rows) in enumerate(tables.items()):
        tally.at(Step.MOBILITY_WINDOW_ROWS, TABLE_ORDINALS.get(name, ordinal))
        for index, row in enumerate(rows):
            start = row.get("observation_start", "")
            end = row.get("observation_end", "")
            if _observation_reversed(start, end):
                tally.hit("DAT-05", "OBSERVATION_REVERSED", name, index)
            if start or end:
                windows.add((start, end))
    tally.at(Step.MOBILITY_WINDOW_END, TABLE_ORDINALS["presence_hourly"])
    if len(windows) > 1:
        tally.once("DAT-05", "OBSERVATION_WINDOWS")


def _observation_reversed(start: str, end: str) -> bool:
    return _date(start) is not None and _date(end) is not None and start > end


def _date(value: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        return None


def _range(tally: Tally, presence: tuple[Row, ...], flows: tuple[Row, ...]) -> None:
    for index, row in enumerate((*presence, *flows)):
        is_presence = index < len(presence)
        tally.at(
            Step.MOBILITY_RANGE_PRESENCE if is_presence else Step.MOBILITY_RANGE_FLOW,
            TABLE_ORDINALS["presence_hourly" if is_presence else "od_hourly"],
        )
        row_index = index if is_presence else index - len(presence)
        for reason in _range_reasons(row):
            tally.once("DAT-64", reason, row_index)


def _range_reasons(row: Row) -> Iterator[str]:
    """The factor, hour and summer-day reasons of one count row, in this order."""
    factor = _amount(row.get("expansion_factor", ""))
    if factor is not None and factor < 1:
        yield "EXPANSION_FACTOR"
    hour = _integer(row.get("hour", ""))
    if hour is not None and hour not in range(24):
        yield "HOUR_OUT_OF_RANGE"
    if row.get("summer") == "true" and row.get("day_type") not in ORDINARY_DAY_TYPES:
        yield "SUMMER_EVENT_DAY"


def _value_allowed(kind: str, value: str) -> bool:
    if kind == "age_band":
        return value in AGE_BANDS
    if kind == "gender":
        return value in GENDER_VALUES
    return True


def _splits(
    tally: Tally,
    rows: tuple[Row, ...],
    kept: dict[tuple[str, ...], Decimal],
    area: tuple[str, ...],
    table: str,
    nationality: NationalityList,
) -> None:
    row_step, list_step, totals_step = (
        (
            Step.MOBILITY_PRESENCE_SPLIT_ROWS,
            Step.MOBILITY_PRESENCE_SPLIT_LIST,
            Step.MOBILITY_PRESENCE_SPLIT_TOTALS,
        )
        if table == "presence_split_hourly"
        else (
            Step.MOBILITY_FLOW_SPLIT_ROWS,
            Step.MOBILITY_FLOW_SPLIT_LIST,
            Step.MOBILITY_FLOW_SPLIT_TOTALS,
        )
    )
    tally.at(row_step, TABLE_ORDINALS.get(table, 0))
    sums: dict[tuple[str, ...], dict[str, Decimal]] = defaultdict(
        lambda: defaultdict(Decimal)
    )
    seen: dict[tuple[str, ...], set[str]] = defaultdict(set)
    list_needed = False
    for index, row in enumerate(rows):
        key = _key(row, area)
        kind = row.get("split_kind", "")
        value = row.get("split_value", "")
        if kind in {"age_band", "gender"} and not _value_allowed(kind, value):
            tally.once("DAT-169", "SPLIT_VALUE_NOT_IN_LIST", index)
        count = _amount(row.get("count", ""))
        if count is not None and count < 0:
            tally.once("DAT-169", "NEGATIVE_COUNT", index)
        if key not in kept:
            tally.once("DAT-169", "SPLIT_ORPHAN_CELL", index)
            continue
        if count is not None:
            sums[key][kind] += count
        seen[key].add(kind)
        if kind == "nationality_group":
            list_needed = True
            _nationality_value(tally, value, nationality, index)
    tally.at(list_step, TABLE_ORDINALS.get(table, 0))
    if list_needed and nationality.refusal is not None:
        tally.once("DAT-169", nationality.refusal)
    tally.at(totals_step, TABLE_ORDINALS.get(table, 0))
    for key, total in kept.items():
        if not rows and not kept:
            continue
        for kind in SPLIT_KINDS:
            if kind not in seen.get(key, set()):
                tally.once("DAT-169", "SPLIT_KIND_MISSING")
            elif sums[key][kind] != total:
                tally.once("DAT-169", "SPLIT_SUM_MISMATCH")


def _nationality_value(
    tally: Tally, value: str, nationality: NationalityList, index: int | None = None
) -> None:
    if nationality.refusal is not None or value in {
        "",
        "other",
        INTERNATIONAL_VISITORS,
    }:
        return
    if value not in set(nationality.values or ()):
        tally.once("DAT-169", "NATIONALITY_NOT_IN_LIST", index)
