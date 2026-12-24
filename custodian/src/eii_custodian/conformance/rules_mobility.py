"""Semantic checks for mobility.v1. Count tables and split tables stay apart."""

import datetime as dt
import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from eii_custodian.conformance.constants import (
    AGE_BANDS,
    GENDER_VALUES,
    INTERNATIONAL_VISITORS,
    ORDINARY_DAY_TYPES,
    PANEL_MINIMUM,
    PRESENCE_SEGMENTS,
)
from eii_custodian.conformance.models import NationalityList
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
    if INTEGER_FORM.fullmatch(text):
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
    grouped: dict[tuple[str, ...], dict[str, Row]] = defaultdict(dict)
    for index, row in enumerate(rows):
        panel = row.get("panel_devices", "")
        parsed = _integer(panel)
        if parsed is None and panel != "":
            parsed = PANEL_MINIMUM - 1
        if parsed is not None and parsed < PANEL_MINIMUM:
            tally.hit("DAT-60", "PANEL_BELOW_MINIMUM", table, index)
        key = _key(row, area)
        grouped[key][row.get("segment", "")] = row
    kept: dict[tuple[str, ...], Decimal] = {}
    for key, members in grouped.items():
        if table == "presence_hourly":
            if not all(name in members for name in PRESENCE_SEGMENTS):
                continue
            panels = [
                members[name].get("panel_devices", "") for name in PRESENCE_SEGMENTS
            ]
            if any(
                not panel.isdigit() or int(panel) < PANEL_MINIMUM for panel in panels
            ):
                continue
            amounts = [
                _amount(members[name].get("expanded_presence", ""))
                for name in PRESENCE_SEGMENTS
            ]
            if any(value is None for value in amounts):
                continue
            if any(value < 0 for value in amounts if value is not None):
                tally.once("DAT-169", "NEGATIVE_COUNT")
                continue
            kept[key] = sum(
                (
                    Decimal(members[name]["expanded_presence"])
                    for name in PRESENCE_SEGMENTS
                ),
                Decimal("0"),
            )
        else:
            row = next(iter(members.values()))
            total = row.get(total_field, "")
            parsed_total = _amount(total)
            if (
                row.get("panel_devices", "").isdigit()
                and int(row["panel_devices"]) >= PANEL_MINIMUM
                and parsed_total is not None
            ):
                if parsed_total < 0:
                    tally.once("DAT-169", "NEGATIVE_COUNT")
                    continue
                kept[key] = Decimal(row[total_field])
    return kept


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
    needed: list[tuple[str, str]] = [
        (row.get("cell", ""), "presence") for row in presence if row.get("cell")
    ]
    needed.extend(
        (row.get(name, ""), "od")
        for row in flows
        for name in ("origin_cell", "destination_cell")
        if row.get(name)
    )
    if not needed:
        return
    if catalogue is None:
        tally.once("DAT-62", "MISSING_CELL_CATALOGUE")
        return
    if any(cell not in catalogue for cell, _role in needed):
        tally.once("DAT-62", "CELL_NOT_IN_CATALOGUE")
    for cell, role in needed:
        if cell not in catalogue:
            continue
        resolution, in_greater_doha = catalogue[cell]
        if resolution not in {"7", "8", "9"} or in_greater_doha not in {
            "true",
            "false",
        }:
            tally.once("DAT-62", "CATALOGUE_RESOLUTION_MISSING")
            continue
        if role == "od":
            if resolution != "7":
                tally.once("DAT-62", "CELL_RESOLUTION")
        elif resolution not in {"8", "9"}:
            tally.once("DAT-62", "CELL_RESOLUTION")


def _window(tally: Tally, tables: dict[str, tuple[Row, ...]]) -> None:
    """One observation window per feed, start not after end (section 6.5)."""
    windows: set[tuple[str, str]] = set()
    for name, rows in tables.items():
        for index, row in enumerate(rows):
            start = row.get("observation_start", "")
            end = row.get("observation_end", "")
            if _date(start) is not None and _date(end) is not None and start > end:
                tally.hit("DAT-05", "OBSERVATION_REVERSED", name, index)
            if start or end:
                windows.add((start, end))
    if len(windows) > 1:
        tally.once("DAT-05", "OBSERVATION_WINDOWS")


def _date(value: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        return None


def _range(tally: Tally, presence: tuple[Row, ...], flows: tuple[Row, ...]) -> None:
    for row in (*presence, *flows):
        factor = row.get("expansion_factor", "")
        parsed_factor = _amount(factor) if factor else None
        if parsed_factor is not None and parsed_factor < 1:
            tally.once("DAT-64", "EXPANSION_FACTOR")
        hour = row.get("hour", "")
        parsed_hour = _integer(hour)
        if parsed_hour is not None and parsed_hour not in range(24):
            tally.once("DAT-64", "HOUR_OUT_OF_RANGE")
        if (
            row.get("summer") == "true"
            and row.get("day_type") not in ORDINARY_DAY_TYPES
        ):
            tally.once("DAT-64", "SUMMER_EVENT_DAY")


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
    del table
    sums: dict[tuple[str, ...], dict[str, Decimal]] = defaultdict(
        lambda: defaultdict(Decimal)
    )
    seen: dict[tuple[str, ...], set[str]] = defaultdict(set)
    list_needed = False
    for row in rows:
        key = _key(row, area)
        kind = row.get("split_kind", "")
        value = row.get("split_value", "")
        if kind in {"age_band", "gender"} and not _value_allowed(kind, value):
            tally.once("DAT-169", "SPLIT_VALUE_NOT_IN_LIST")
        count = _amount(row.get("count", ""))
        if count is not None and count < 0:
            tally.once("DAT-169", "NEGATIVE_COUNT")
        if key not in kept:
            tally.once("DAT-169", "SPLIT_ORPHAN_CELL")
            continue
        if count is not None:
            sums[key][kind] += count
        seen[key].add(kind)
        if kind == "nationality_group":
            list_needed = True
            _nationality_value(tally, value, nationality)
    if list_needed and nationality.refusal is not None:
        tally.once("DAT-169", nationality.refusal)
    for key, total in kept.items():
        if not rows and not kept:
            continue
        for kind in SPLIT_KINDS:
            if kind not in seen.get(key, set()):
                tally.once("DAT-169", "SPLIT_KIND_MISSING")
            elif sums[key][kind] != total:
                tally.once("DAT-169", "SPLIT_SUM_MISMATCH")


def _nationality_value(tally: Tally, value: str, nationality: NationalityList) -> None:
    if nationality.refusal is not None or value in {
        "",
        "other",
        INTERNATIONAL_VISITORS,
    }:
        return
    if value not in set(nationality.values or ()):
        tally.once("DAT-169", "NATIONALITY_NOT_IN_LIST")
