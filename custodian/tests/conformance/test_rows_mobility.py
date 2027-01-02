"""The row form of the mobility rules answers as the whole-table rules do."""

from __future__ import annotations

import gc
import os
import random
import traceback
import tracemalloc
from collections import Counter
from collections.abc import Iterator, Mapping
from decimal import InvalidOperation
from pathlib import Path
from typing import Never

import pytest
from builders import CELL, GROUPS
from feed_builders import DEST, ORIGIN
from held_folder import held

from eii_custodian.conformance import key_log
from eii_custodian.conformance.constants import CONTRACT_TABLES
from eii_custodian.conformance.key_log import KeyLog
from eii_custodian.conformance.models import NationalityList
from eii_custodian.conformance.report import Entry
from eii_custodian.conformance.rows_mobility import MobilityRows
from eii_custodian.conformance.rules_mobility import check_mobility
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]
TABLES = CONTRACT_TABLES["mobility.v1"]
NAT = NationalityList(GROUPS)
CATALOGUE = {
    CELL: ("9", "true"),
    ORIGIN: ("7", "false"),
    DEST: ("7", "false"),
    "45": ("9", "true"),
    "46": ("8", "false"),
}
LIST_REASONS = (
    "NATIONALITY_LIST_ABSENT",
    "NATIONALITY_LIST_INVALID",
    "NATIONALITY_LIST_STAND_IN",
)
REASONS = (
    "PANEL_BELOW_MINIMUM",
    "NEGATIVE_COUNT",
    "MISSING_CELL_CATALOGUE",
    "CELL_NOT_IN_CATALOGUE",
    "CATALOGUE_RESOLUTION_MISSING",
    "CELL_RESOLUTION",
    "OBSERVATION_REVERSED",
    "OBSERVATION_WINDOWS",
    "EXPANSION_FACTOR",
    "HOUR_OUT_OF_RANGE",
    "SUMMER_EVENT_DAY",
    "SPLIT_VALUE_NOT_IN_LIST",
    "SPLIT_ORPHAN_CELL",
    *LIST_REASONS,
    "NATIONALITY_NOT_IN_LIST",
    "SPLIT_KIND_MISSING",
    "SPLIT_SUM_MISMATCH",
)
SETTINGS = (
    ("each", 1),
    ("some", 400),
    ("memory", None),
)
FEED_COUNT = 2000
SEED = 3141592653
MEMORY_LOW = 4000
MEMORY_HIGH = 12000
MEMORY_SHARE = 10
MEMORY_RUN_BYTES = 300_000
ONE_KEY_RUN = 30  # bytes for each row: as many runs, each with a buffer, for any count
ONE_KEY_BYTES = 16  # for each further row: less than one held number needs
ROW_PAD = "n" * 256
WALK_ROWS_SMALL = 5
WALK_ROWS_LARGE = 40
WALK_LIMIT = 2


class WalkedMap(dict[str, tuple[str, str]]):
    """A catalogue that counts how often somebody walks it."""

    walks = 0

    def __iter__(self) -> Iterator[str]:
        self.walks += 1
        return super().__iter__()

    def items(self):  # type: ignore[no-untyped-def]
        self.walks += 1
        return super().items()

    def keys(self):  # type: ignore[no-untyped-def]
        self.walks += 1
        return super().keys()

    def values(self):  # type: ignore[no-untyped-def]
        self.walks += 1
        return super().values()


class WalkedValues(tuple[str, ...]):
    """Nationality values that count how often somebody walks them."""

    walks = 0

    def __iter__(self) -> Iterator[str]:
        self.walks += 1
        return super().__iter__()


class CountedText(str):
    """A nationality value that counts how often somebody hashes it."""

    hashes = 0

    def __hash__(self) -> int:
        self.hashes += 1
        return super().__hash__()


def _presence(cell: str = CELL, segment: str = "resident", **overrides: str) -> Row:
    row = {
        "observation_start": "2026-01-01",
        "observation_end": "2026-01-31",
        "cell": cell,
        "day_type": "weekday",
        "summer": "false",
        "hour": "8",
        "segment": segment,
        "panel_devices": "25",
        "expansion_factor": "1",
        "expanded_presence": "20",
    }
    row.update(overrides)
    return row


def _presence_group(cell: str = CELL, **overrides: str) -> list[Row]:
    return [
        _presence(cell, segment, **overrides)
        for segment in ("resident", "worker", "visitor")
    ]


def _flow(**overrides: str) -> Row:
    row = {
        "observation_start": "2026-01-01",
        "observation_end": "2026-01-31",
        "origin_cell": ORIGIN,
        "destination_cell": DEST,
        "day_type": "weekday",
        "summer": "false",
        "hour": "8",
        "segment": "a",
        "panel_devices": "25",
        "expansion_factor": "1",
        "expanded_trips": "30",
    }
    row.update(overrides)
    return row


def _split(
    kind: str,
    value: str,
    count: str,
    *,
    cell: str = CELL,
    flow: bool = False,
    **overrides: str,
) -> Row:
    row = {
        "observation_start": "2026-01-01",
        "observation_end": "2026-01-31",
        "day_type": "weekday",
        "summer": "false",
        "hour": "8",
        "split_kind": kind,
        "split_value": value,
        "count": count,
        "panel_devices": "20",
    }
    if flow:
        row["origin_cell"] = ORIGIN
        row["destination_cell"] = DEST
    else:
        row["cell"] = cell
    row.update(overrides)
    return row


def _presence_splits(cell: str = CELL, total: str = "60") -> list[Row]:
    return [
        _split("age_band", "other", total, cell=cell),
        _split("gender", "other", total, cell=cell),
        _split("nationality_group", "other", total, cell=cell),
    ]


def _flow_splits(total: str = "30") -> list[Row]:
    return [
        _split("age_band", "other", total, flow=True),
        _split("gender", "other", total, flow=True),
        _split("nationality_group", "other", total, flow=True),
    ]


def _as_tables(
    raw: Mapping[str, tuple[Row, ...] | list[Row]],
) -> dict[str, tuple[Row, ...]]:
    return {name: tuple(raw.get(name, ())) for name in TABLES}


def _old(
    tables: dict[str, tuple[Row, ...]],
    catalogue: dict[str, tuple[str, str]] | None,
    nationality: NationalityList,
) -> tuple[list[Entry], set[tuple[str, int]]]:
    tally = Tally()
    check_mobility(tally, tables, catalogue, nationality)
    return tally.entries(), set(tally.quarantine)


def _new(
    tables: dict[str, tuple[Row, ...]],
    catalogue: dict[str, tuple[str, str]] | None,
    nationality: NationalityList,
    *,
    work_folder: Path | None,
    run_bytes: int,
    drafts: bool = False,
    forget: str | None = None,
) -> tuple[list[Entry], set[tuple[str, int]]]:
    tally = Tally()
    folder = None if work_folder is None else work_folder
    with MobilityRows(
        catalogue, nationality, work_folder=held(folder), run_bytes=run_bytes
    ) as checker:
        for name in TABLES:
            rows = tables.get(name, ())
            draft = tally.draft() if drafts or forget == name else tally
            for index, row in enumerate(rows):
                checker.row(draft, name, index, row)
            if forget == name:
                checker.forget(name)
            elif drafts:
                tally.take(draft)
        checker.end(tally)
    return tally.entries(), set(tally.quarantine)


def _same(
    tables: dict[str, tuple[Row, ...]],
    catalogue: dict[str, tuple[str, str]] | None,
    nationality: NationalityList,
    work_folder: Path | None,
    run_bytes: int,
    *,
    drafts: bool = False,
    forget: str | None = None,
) -> None:
    expected_tables = tables
    if forget is not None:
        expected_tables = dict(tables)
        expected_tables[forget] = ()
    old_entries, old_marks = _old(expected_tables, catalogue, nationality)
    new_entries, new_marks = _new(
        tables,
        catalogue,
        nationality,
        work_folder=work_folder,
        run_bytes=run_bytes,
        drafts=drafts,
        forget=forget,
    )
    assert new_entries == old_entries
    assert new_marks == old_marks


def _report(entries: list[Entry]) -> list[tuple[str, str, int, str]]:
    return [(e.rule_id, e.reason, e.count, e.verdict) for e in entries]


def _files(folder: Path) -> list[Path]:
    if not folder.exists():
        return []
    return [path for path in folder.rglob("*") if path.is_file()]


def _memory_rows(count: int) -> dict[str, tuple[Row, ...]]:
    presence: list[Row] = []
    splits: list[Row] = []
    for index in range(count // 6):
        cell = f"{index:04d}"
        hour = str(index % 24)
        presence.extend(
            _presence(cell, segment, hour=hour, pad=ROW_PAD)
            for segment in ("resident", "worker", "visitor")
        )
        splits.extend(
            [
                _split("age_band", "other", "60", cell=cell, hour=hour, pad=ROW_PAD),
                _split("gender", "other", "60", cell=cell, hour=hour, pad=ROW_PAD),
                _split(
                    "nationality_group",
                    "other",
                    "60",
                    cell=cell,
                    hour=hour,
                    pad=ROW_PAD,
                ),
            ]
        )
    return _as_tables({"presence_hourly": presence, "presence_split_hourly": splits})


def _peak_old(count: int) -> int:
    gc.collect()
    tracemalloc.start()
    tables = _memory_rows(count)
    _old(tables, CATALOGUE, NAT)
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return peak


def _stream_new(count: int, folder: Path) -> None:
    tally = Tally()
    with MobilityRows(
        CATALOGUE, NAT, work_folder=held(folder), run_bytes=MEMORY_RUN_BYTES
    ) as checker:
        index = 0
        split_index = 0
        for group in range(count // 6):
            cell = f"{group:04d}"
            hour = str(group % 24)
            for segment in ("resident", "worker", "visitor"):
                checker.row(
                    tally,
                    "presence_hourly",
                    index,
                    _presence(cell, segment, hour=hour, pad=ROW_PAD),
                )
                index += 1
            for kind, value in (
                ("age_band", "other"),
                ("gender", "other"),
                ("nationality_group", "other"),
            ):
                checker.row(
                    tally,
                    "presence_split_hourly",
                    split_index,
                    _split(kind, value, "60", cell=cell, hour=hour, pad=ROW_PAD),
                )
                split_index += 1
        checker.end(tally)


def _peak_new(count: int, folder: Path) -> int:
    folder.mkdir()
    gc.collect()
    tracemalloc.start()
    _stream_new(count, folder)
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return peak


def test_memory_of_more_rows_stays_far_below_the_old_rules(tmp_path: Path) -> None:
    old_delta = _peak_old(MEMORY_HIGH) - _peak_old(MEMORY_LOW)
    new_delta = _peak_new(MEMORY_HIGH, tmp_path / "high") - _peak_new(
        MEMORY_LOW, tmp_path / "low"
    )
    assert old_delta > 0
    assert new_delta < old_delta / MEMORY_SHARE


def _one_key_end_peak(count: int, folder: Path) -> int:
    """The most memory of the closing walk when all rows of a pair repeat one key."""
    tally = Tally()
    with MobilityRows(
        CATALOGUE, NAT, work_folder=held(folder), run_bytes=ONE_KEY_RUN * count
    ) as checker:
        for index in range(count):
            odd = f"invented-{index}"
            segment = ("resident", "worker", "visitor", odd)[index % 4]
            kind = ("age_band", "gender", "nationality_group", odd)[index % 4]
            for table, row in (
                ("presence_hourly", _presence(segment=segment)),
                ("od_hourly", _flow(segment=odd)),
                ("presence_split_hourly", _split(kind, "other", "1")),
                ("od_split_hourly", _split(kind, "other", "1", flow=True)),
            ):
                checker.row(tally, table, index, row)
        assert len(_files(folder)) >= 12
        gc.collect()
        tracemalloc.start()
        checker.end(tally)
        _current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    assert _report(tally.entries()) == [
        ("DAT-169", "SPLIT_SUM_MISMATCH", 1, "refuse"),
    ]
    return peak


def test_memory_does_not_grow_with_the_rows_of_one_key(tmp_path: Path) -> None:
    growth = _one_key_end_peak(MEMORY_HIGH, tmp_path) - _one_key_end_peak(
        MEMORY_LOW, tmp_path
    )
    assert growth < ONE_KEY_BYTES * (MEMORY_HIGH - MEMORY_LOW)


def _crafted() -> list[
    tuple[
        dict[str, tuple[Row, ...]], dict[str, tuple[str, str]] | None, NationalityList
    ]
]:
    feeds: list[
        tuple[
            dict[str, tuple[Row, ...]],
            dict[str, tuple[str, str]] | None,
            NationalityList,
        ]
    ] = []
    kept = _as_tables(
        {
            "presence_hourly": _presence_group(),
            "od_hourly": [_flow()],
            "presence_split_hourly": _presence_splits(),
            "od_split_hourly": _flow_splits(),
        }
    )
    feeds.append((kept, CATALOGUE, NAT))
    feeds.append(
        (
            _as_tables({"presence_hourly": _presence_group(panel_devices="19")}),
            CATALOGUE,
            NAT,
        )
    )
    feeds.append(
        (
            _as_tables(
                {
                    "presence_hourly": _presence_group(expanded_presence="-1"),
                    "presence_split_hourly": _presence_splits(),
                }
            ),
            CATALOGUE,
            NAT,
        )
    )
    feeds.append((_as_tables({"presence_hourly": _presence_group()}), None, NAT))
    feeds.append(
        (
            _as_tables({"presence_hourly": _presence_group(cell="99")}),
            CATALOGUE,
            NAT,
        )
    )
    feeds.append(
        (
            _as_tables({"presence_hourly": _presence_group()}),
            {CELL: ("x", "true")},
            NAT,
        )
    )
    feeds.append(
        (
            _as_tables({"presence_hourly": _presence_group()}),
            {CELL: ("7", "true")},
            NAT,
        )
    )
    feeds.append(
        (
            _as_tables(
                {
                    "presence_hourly": _presence_group(
                        observation_start="2026-02-01", observation_end="2026-01-01"
                    )
                }
            ),
            CATALOGUE,
            NAT,
        )
    )
    feeds.append(
        (
            _as_tables(
                {
                    "presence_hourly": _presence_group(),
                    "od_hourly": [
                        _flow(
                            observation_start="2026-02-01", observation_end="2026-02-28"
                        )
                    ],
                }
            ),
            CATALOGUE,
            NAT,
        )
    )
    feeds.append(
        (
            _as_tables({"presence_hourly": _presence_group(expansion_factor="0")}),
            CATALOGUE,
            NAT,
        )
    )
    feeds.append(
        (_as_tables({"presence_hourly": _presence_group(hour="24")}), CATALOGUE, NAT)
    )
    feeds.append(
        (
            _as_tables(
                {
                    "presence_hourly": _presence_group(
                        summer="true", day_type="match_day"
                    )
                }
            ),
            CATALOGUE,
            NAT,
        )
    )
    feeds.append(
        (
            _as_tables(
                {
                    "presence_hourly": _presence_group(),
                    "presence_split_hourly": [
                        _split("age_band", "nope", "60"),
                        _split("gender", "other", "60"),
                        _split("nationality_group", "other", "60"),
                    ],
                }
            ),
            CATALOGUE,
            NAT,
        )
    )
    feeds.append(
        (
            _as_tables(
                {
                    "presence_hourly": _presence_group(panel_devices="10"),
                    "presence_split_hourly": _presence_splits(),
                }
            ),
            CATALOGUE,
            NAT,
        )
    )
    feeds.append(
        (
            _as_tables(
                {
                    "presence_hourly": _presence_group(),
                    "presence_split_hourly": _presence_splits(),
                }
            ),
            CATALOGUE,
            NationalityList(refusal=LIST_REASONS[0]),
        )
    )
    feeds.append(
        (
            _as_tables(
                {
                    "presence_hourly": _presence_group(),
                    "presence_split_hourly": [
                        _split("age_band", "other", "60"),
                        _split("gender", "other", "60"),
                        _split("nationality_group", "not_listed", "60"),
                    ],
                }
            ),
            CATALOGUE,
            NAT,
        )
    )
    feeds.append(
        (
            _as_tables(
                {
                    "presence_hourly": _presence_group(),
                    "presence_split_hourly": [
                        _split("age_band", "other", "60"),
                        _split("nationality_group", "other", "60"),
                    ],
                }
            ),
            CATALOGUE,
            NAT,
        )
    )
    feeds.append(
        (
            _as_tables(
                {
                    "presence_hourly": _presence_group(),
                    "presence_split_hourly": _presence_splits(total="1"),
                }
            ),
            CATALOGUE,
            NAT,
        )
    )
    feeds.append(
        (
            _as_tables(
                {
                    "od_hourly": [_flow(expanded_trips="-3")],
                    "od_split_hourly": _flow_splits(),
                }
            ),
            CATALOGUE,
            NAT,
        )
    )
    feeds.append(
        (
            _as_tables({"od_hourly": [_flow(panel_devices="x")]}),
            CATALOGUE,
            NAT,
        )
    )
    return feeds


def _random_feed(
    rng: random.Random,
) -> tuple[
    dict[str, tuple[Row, ...]], dict[str, tuple[str, str]] | None, NationalityList
]:
    cells = (CELL, "45", "99", "")
    hours = ("8", "24", "x", "0")
    panels = ("25", "19", "x", "")
    amounts = ("20", "-1", "", "3")
    factors = ("1", "0", "", "2")
    windows = (
        ("2026-01-01", "2026-01-31"),
        ("2026-02-01", "2026-01-01"),
        ("2026-02-01", "2026-02-28"),
        ("", ""),
    )
    presence: list[Row] = []
    for _ in range(rng.randint(0, 8)):
        start, end = rng.choice(windows)
        presence.append(
            _presence(
                rng.choice(cells) or CELL,
                rng.choice(("resident", "worker", "visitor", "other")),
                hour=rng.choice(hours),
                panel_devices=rng.choice(panels),
                expanded_presence=rng.choice(amounts),
                expansion_factor=rng.choice(factors),
                observation_start=start,
                observation_end=end,
                summer=rng.choice(("true", "false")),
                day_type=rng.choice(("weekday", "match_day", "friday")),
            )
        )
    flows: list[Row] = []
    for _ in range(rng.randint(0, 4)):
        start, end = rng.choice(windows)
        flows.append(
            _flow(
                origin_cell=rng.choice((ORIGIN, "99", "")),
                destination_cell=rng.choice((DEST, "98")),
                hour=rng.choice(hours),
                panel_devices=rng.choice(panels),
                expanded_trips=rng.choice(("30", "-2", "")),
                expansion_factor=rng.choice(factors),
                observation_start=start,
                observation_end=end,
                segment=rng.choice(("a", "b", "")),
                summer=rng.choice(("true", "false")),
                day_type=rng.choice(("weekday", "saturday")),
            )
        )
    presence_splits: list[Row] = []
    for _ in range(rng.randint(0, 8)):
        kind = rng.choice(("age_band", "gender", "nationality_group", "other"))
        presence_splits.append(
            _split(
                kind,
                rng.choice(("other", "15-24", "male", GROUPS[0], "nope", "")),
                rng.choice(("60", "20", "-1", "")),
                cell=rng.choice((CELL, "45", "99")),
                hour=rng.choice(("8", "0")),
            )
        )
    flow_splits: list[Row] = []
    for _ in range(rng.randint(0, 6)):
        flow_splits.append(
            _split(
                rng.choice(("age_band", "gender", "nationality_group")),
                rng.choice(("other", "female", GROUPS[1], "zzz")),
                rng.choice(("30", "1", "-4")),
                flow=True,
                hour=rng.choice(("8", "1")),
            )
        )
    catalogue: dict[str, tuple[str, str]] | None
    pick = rng.randrange(5)
    if pick == 0:
        catalogue = None
    elif pick == 1:
        catalogue = {CELL: ("x", "true"), ORIGIN: ("7", "false"), DEST: ("9", "false")}
    else:
        catalogue = dict(CATALOGUE)
    nationality = (
        NationalityList(refusal=rng.choice(LIST_REASONS))
        if rng.randrange(8) == 0
        else NAT
    )
    tables = _as_tables(
        {
            "presence_hourly": presence,
            "od_hourly": flows,
            "presence_split_hourly": presence_splits,
            "od_split_hourly": flow_splits,
        }
    )
    return tables, catalogue, nationality


def _rare_feed(
    rng: random.Random, wanted: str
) -> tuple[
    dict[str, tuple[Row, ...]], dict[str, tuple[str, str]] | None, NationalityList
]:
    """A random feed with one whole kept group beside it that shows the reason."""
    tables, catalogue, _nationality = _random_feed(rng)
    hour = str(rng.randrange(10, 24))
    amount = rng.randint(1, 90)
    total = amount * 3 + (wanted == "SPLIT_SUM_MISMATCH")
    group = "not_listed" if wanted == "NATIONALITY_NOT_IN_LIST" else GROUPS[0]
    beside = {
        "presence_hourly": _presence_group(
            "46", hour=hour, expanded_presence=str(amount)
        ),
        "presence_split_hourly": [
            _split(kind, value, str(total), cell="46", hour=hour)
            for kind, value in (
                ("age_band", "other"),
                ("gender", "other"),
                ("nationality_group", group),
            )
        ],
    }
    for name, rows in beside.items():
        rng.shuffle(rows)
        tables[name] = (*tables[name], *rows)
    refusal = wanted if wanted in LIST_REASONS else None
    return tables, catalogue, NationalityList(refusal=refusal) if refusal else NAT


def test_seeded_feeds_match_the_old_rules_in_three_log_settings(tmp_path: Path) -> None:
    rng = random.Random(SEED)
    seen: Counter[str] = Counter()
    feeds = _crafted()
    for wanted in (*LIST_REASONS, "NATIONALITY_NOT_IN_LIST", "SPLIT_SUM_MISMATCH"):
        feeds.extend(_rare_feed(rng, wanted) for _ in range(20))
    while len(feeds) < FEED_COUNT:
        feeds.append(_random_feed(rng))
    for index, (tables, catalogue, nationality) in enumerate(feeds):
        old_entries, _marks = _old(tables, catalogue, nationality)
        for entry in old_entries:
            seen[entry.reason] += 1
        for name, run_bytes in SETTINGS:
            folder = None if run_bytes is None else tmp_path / f"{index}-{name}"
            if folder is not None:
                folder.mkdir()
            _same(
                tables,
                catalogue,
                nationality,
                folder,
                20_000_000 if run_bytes is None else run_bytes,
            )
    missing = [reason for reason in REASONS if seen[reason] < 20]
    assert missing == []


def test_drafts_and_forget_match_the_old_rules(tmp_path: Path) -> None:
    tables = _as_tables(
        {
            "presence_hourly": _presence_group()
            + _presence_group("45", panel_devices="10"),
            "od_hourly": [_flow(), _flow(hour="9", expanded_trips="-1")],
            "presence_split_hourly": [
                *_presence_splits(),
                _split("age_band", "nope", "-2", cell="45"),
            ],
            "od_split_hourly": _flow_splits(),
        }
    )
    for name, run_bytes in SETTINGS:
        folder = None if run_bytes is None else tmp_path / f"draft-{name}"
        if folder is not None:
            folder.mkdir()
        _same(
            tables,
            CATALOGUE,
            NAT,
            folder,
            20_000_000 if run_bytes is None else run_bytes,
            drafts=True,
        )
        for forgotten in TABLES:
            gone = (
                None if run_bytes is None else tmp_path / f"forget-{forgotten}-{name}"
            )
            if gone is not None:
                gone.mkdir()
            _same(
                tables,
                CATALOGUE,
                NAT,
                gone,
                20_000_000 if run_bytes is None else run_bytes,
                forget=forgotten,
            )


def test_no_file_is_left_and_a_foreign_table_is_refused(tmp_path: Path) -> None:
    tables = _as_tables(
        {
            "presence_hourly": _presence_group(),
            "presence_split_hourly": _presence_splits(),
        }
    )
    ended = tmp_path / "ended"
    ended.mkdir()
    _new(tables, CATALOGUE, NAT, work_folder=ended, run_bytes=80)
    assert _files(ended) == []

    closed = tmp_path / "closed"
    closed.mkdir()
    checker = MobilityRows(CATALOGUE, NAT, work_folder=held(closed), run_bytes=80)
    checker.row(Tally(), "presence_hourly", 0, _presence())
    checker.close()
    assert _files(closed) == []

    row_error = tmp_path / "row-error"
    row_error.mkdir()
    checker = MobilityRows(CATALOGUE, NAT, work_folder=held(row_error), run_bytes=80)
    checker.row(Tally(), "presence_split_hourly", 0, _split("age_band", "other", "NaN"))
    # The error of a value waits for the end of its table, like the old check.
    with pytest.raises(InvalidOperation):
        checker.end(Tally())
    assert _files(row_error) == []

    walk_error = tmp_path / "walk-error"
    walk_error.mkdir()
    nan_tables = _as_tables(
        {"presence_hourly": _presence_group(expanded_presence="NaN")}
    )
    checker = MobilityRows(CATALOGUE, NAT, work_folder=held(walk_error), run_bytes=80)
    tally = Tally()
    try:
        for index, row in enumerate(nan_tables["presence_hourly"]):
            checker.row(tally, "presence_hourly", index, row)
        checker.end(tally)
    except Exception:
        checker.close()
    assert _files(walk_error) == []

    with pytest.raises(ValueError):
        MobilityRows(CATALOGUE, NAT).row(Tally(), "extension", 0, _presence())


@pytest.mark.parametrize("wrong", ["row", "forget", "value"])
def test_a_refused_call_leaves_no_file(tmp_path: Path, wrong: str) -> None:
    # Outside a ``with``, so that nothing but the refused call can clean up.
    checker = MobilityRows(CATALOGUE, NAT, work_folder=held(tmp_path), run_bytes=1)
    checker.row(Tally(), "presence_hourly", 0, _presence())
    checker.row(Tally(), "presence_split_hourly", 0, _split("age_band", "other", "1"))
    assert _files(tmp_path)
    if wrong == "value":
        bad = _split("age_band", "other", "NaN")
        checker.row(Tally(), "presence_split_hourly", 1, bad)
        with pytest.raises(InvalidOperation):
            checker.end(Tally())
    else:
        with pytest.raises(ValueError, match=r"^the table is not of the contract$"):
            if wrong == "row":
                checker.row(Tally(), "extension", 1, _presence())
            else:
                checker.forget("extension")
    assert not list(tmp_path.iterdir())


def test_one_log_that_cannot_close_does_not_keep_the_others(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checker = MobilityRows(CATALOGUE, NAT, work_folder=held(tmp_path), run_bytes=1)
    for table, row in (
        ("presence_hourly", _presence()),
        ("presence_split_hourly", _split("age_band", "other", "1")),
    ):
        checker.row(Tally(), table, 0, row)
    real = KeyLog.close
    calls: list[KeyLog] = []

    def once_broken(log: KeyLog) -> None:
        calls.append(log)
        real(log)
        if len(calls) == 1:
            raise OSError("invented close fault")

    monkeypatch.setattr(KeyLog, "close", once_broken)
    with pytest.raises(OSError, match=r"^invented close fault$"):
        checker.close()
    assert len(calls) == 4
    assert not list(tmp_path.iterdir())


def _spilled(folder: Path) -> MobilityRows:
    """A checker outside a ``with`` whose four tables all have files."""
    checker = MobilityRows(CATALOGUE, NAT, work_folder=held(folder), run_bytes=1)
    for table, row in (
        ("presence_hourly", _presence()),
        ("od_hourly", _flow()),
        ("presence_split_hourly", _split("age_band", "other", "1")),
        ("od_split_hourly", _split("age_band", "other", "1", flow=True)),
    ):
        checker.row(Tally(), table, 0, row)
    assert len({run.name.split("-")[0] for run in folder.iterdir()}) == 4
    return checker


@pytest.mark.parametrize("call", ["row", "forget"])
def test_a_failed_removal_hides_no_error_and_is_tried_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, call: str
) -> None:
    checker = _spilled(tmp_path)
    remove = os.unlink
    asked: list[str] = []

    def fail_first(name: str, *, dir_fd: int) -> None:
        asked.append(name)
        if len(asked) == 1:
            raise OSError("invented removal fault")
        remove(name, dir_fd=dir_fd)

    monkeypatch.setattr(key_log.os, "unlink", fail_first)
    with pytest.raises(
        ValueError, match=r"^the table is not of the contract\n"
    ) as caught:
        if call == "row":
            checker.row(Tally(), "extension", 1, _presence())
        else:
            checker.forget("extension")
    assert [path.name for path in tmp_path.iterdir()] == asked[:1]
    assert str(caught.value) == "the table is not of the contract"
    told = "".join(traceback.format_exception(caught.value))
    assert told.count(key_log.HELD_NOTE) == 1  # the caller learns that files stayed
    checker.close()
    assert not list(tmp_path.iterdir())


def test_a_log_that_cannot_be_replaced_leaves_no_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checker = _spilled(tmp_path)
    problem = RuntimeError("invented making fault")

    def refuse(*_args: object) -> Never:
        raise problem

    monkeypatch.setattr(key_log, "KeyLog", refuse)
    with pytest.raises(RuntimeError) as caught:
        checker.forget("presence_hourly")
    assert caught.value is problem
    assert not list(tmp_path.iterdir())


def test_a_fault_in_the_body_leaves_no_file(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError, match=r"^invented body fault$"):
        with _spilled(tmp_path):
            raise RuntimeError("invented body fault")
    assert not list(tmp_path.iterdir())


def test_a_fault_at_the_end_leaves_no_file_of_the_other_pair(tmp_path: Path) -> None:
    checker = _spilled(tmp_path)
    checker.forget("presence_hourly")
    for index, row in enumerate(_presence_group(expanded_presence="NaN")):
        checker.row(Tally(), "presence_hourly", index, row)
    with pytest.raises(InvalidOperation):
        checker.end(Tally())
    assert not list(tmp_path.iterdir())


def test_a_forgotten_table_can_start_again(tmp_path: Path) -> None:
    good = _as_tables({"presence_hourly": _presence_group(), "od_hourly": [_flow()]})
    tally = Tally()
    with MobilityRows(
        CATALOGUE, NAT, work_folder=held(tmp_path), run_bytes=1
    ) as checker:
        wrong = _presence("99", observation_start="2026-01-02")
        checker.row(tally.draft(), "presence_hourly", 0, _presence())
        checker.row(tally.draft(), "presence_hourly", 1, wrong)
        checker.forget("presence_hourly")
        for name, rows in good.items():
            for index, row in enumerate(rows):
                checker.row(tally, name, index, row)
        checker.end(tally)
    assert (tally.entries(), set(tally.quarantine)) == _old(good, CATALOGUE, NAT)
    both = dict(good, presence_hourly=(_presence(), wrong))
    old = {entry.reason for entry in _old(both, CATALOGUE, NAT)[0]}
    assert {"CELL_NOT_IN_CATALOGUE", "OBSERVATION_WINDOWS"} <= old


def _hand_cases() -> list[
    tuple[str, dict[str, tuple[Row, ...]], list[tuple[str, str, int, str]]]
]:
    later_first = _presence_group("45") + _presence_group("42")
    earlier_first = _presence_group("42") + _presence_group("45")
    return [
        (
            "missing then mismatch, later sorted group first in the feed",
            _as_tables(
                {
                    "presence_hourly": later_first,
                    "presence_split_hourly": [
                        _split("age_band", "other", "60", cell="45"),
                        _split("nationality_group", "other", "60", cell="45"),
                        _split("age_band", "other", "1", cell="42"),
                        _split("gender", "other", "60", cell="42"),
                        _split("nationality_group", "other", "60", cell="42"),
                    ],
                }
            ),
            [
                ("DAT-169", "SPLIT_KIND_MISSING", 1, "refuse"),
                ("DAT-169", "SPLIT_SUM_MISMATCH", 1, "refuse"),
            ],
        ),
        (
            "mismatch then missing, later sorted group first in the feed",
            _as_tables(
                {
                    "presence_hourly": later_first,
                    "presence_split_hourly": [
                        _split("age_band", "other", "1", cell="45"),
                        _split("gender", "other", "60", cell="45"),
                        _split("nationality_group", "other", "60", cell="45"),
                        _split("age_band", "other", "60", cell="42"),
                        _split("nationality_group", "other", "60", cell="42"),
                    ],
                }
            ),
            [
                ("DAT-169", "SPLIT_SUM_MISMATCH", 1, "refuse"),
                ("DAT-169", "SPLIT_KIND_MISSING", 1, "refuse"),
            ],
        ),
        (
            "segment twice, last row of the segment decides and the group is kept",
            _as_tables(
                {
                    "presence_hourly": [
                        _presence(segment="resident", expanded_presence="1"),
                        _presence(segment="resident"),
                        _presence(segment="worker"),
                        _presence(segment="visitor"),
                    ],
                    "presence_split_hourly": _presence_splits(),
                }
            ),
            [],
        ),
        (
            "flow group with two segments, the first segment decides",
            _as_tables(
                {
                    "od_hourly": [
                        _flow(segment="a", expanded_trips="30"),
                        _flow(segment="b", expanded_trips="99"),
                    ],
                    "od_split_hourly": _flow_splits("30"),
                }
            ),
            [],
        ),
        (
            "group dropped for its panel, with splits",
            _as_tables(
                {
                    "presence_hourly": _presence_group(panel_devices="19"),
                    "presence_split_hourly": _presence_splits(),
                }
            ),
            [
                ("DAT-60", "PANEL_BELOW_MINIMUM", 3, "refuse"),
                ("DAT-169", "SPLIT_ORPHAN_CELL", 1, "refuse"),
            ],
        ),
        (
            "resident row missing",
            _as_tables(
                {
                    "presence_hourly": [
                        _presence(segment="worker"),
                        _presence(segment="visitor"),
                    ],
                    "presence_split_hourly": _presence_splits(),
                }
            ),
            [("DAT-169", "SPLIT_ORPHAN_CELL", 1, "refuse")],
        ),
        (
            "nationality not in the list on a kept group beside a dropped group",
            _as_tables(
                {
                    "presence_hourly": _presence_group()
                    + _presence_group("45", panel_devices="10"),
                    "presence_split_hourly": [
                        *_presence_splits()[:-1],
                        _split("nationality_group", "not_a_group", "60"),
                        _split("nationality_group", "also_bad", "60", cell="45"),
                    ],
                }
            ),
            [
                ("DAT-60", "PANEL_BELOW_MINIMUM", 3, "refuse"),
                ("DAT-169", "NATIONALITY_NOT_IN_LIST", 1, "refuse"),
                ("DAT-169", "SPLIT_ORPHAN_CELL", 1, "refuse"),
            ],
        ),
        (
            "last group of the walk without a kind",
            _as_tables(
                {
                    "presence_hourly": earlier_first,
                    "presence_split_hourly": [
                        *_presence_splits("42"),
                        _split("age_band", "other", "60", cell="45"),
                        _split("nationality_group", "other", "60", cell="45"),
                    ],
                }
            ),
            [("DAT-169", "SPLIT_KIND_MISSING", 1, "refuse")],
        ),
        (
            "two windows in two tables",
            _as_tables(
                {
                    "presence_hourly": _presence_group(),
                    "od_hourly": [
                        _flow(
                            observation_start="2026-02-01", observation_end="2026-02-28"
                        )
                    ],
                    "presence_split_hourly": _presence_splits(),
                    "od_split_hourly": _flow_splits(),
                }
            ),
            [("DAT-05", "OBSERVATION_WINDOWS", 1, "refuse")],
        ),
    ]


@pytest.mark.parametrize(
    "label,tables,report",
    _hand_cases(),
    ids=[case[0] for case in _hand_cases()],
)
def test_hand_cases_write_the_whole_report(
    label: str,
    tables: dict[str, tuple[Row, ...]],
    report: list[tuple[str, str, int, str]],
    tmp_path: Path,
) -> None:
    del label
    old_entries, old_marks = _old(tables, CATALOGUE, NAT)
    assert _report(old_entries) == report
    new_entries, new_marks = _new(
        tables, CATALOGUE, NAT, work_folder=tmp_path, run_bytes=120
    )
    assert _report(new_entries) == report
    assert new_marks == old_marks


# Rows that repeat one key, and the total that the old rules hold the splits against.
REPEATED_KEYS = {
    "a later row of the same segment wins": (
        "presence_hourly",
        (
            _presence(expanded_presence="1"),
            _presence(segment="worker"),
            _presence(segment="visitor"),
            _presence(segment="invented", expanded_presence="500", panel_devices="1"),
            _presence(expanded_presence="7"),
        ),
        "47",
    ),
    "the later row drops the group": (
        "presence_hourly",
        (*_presence_group(), _presence(panel_devices="")),
        None,
    ),
    "the first segment of a flow wins with its latest row": (
        "od_hourly",
        (
            _flow(segment="b", expanded_trips="3"),
            _flow(segment="a", expanded_trips="99"),
            _flow(segment="b", expanded_trips="40"),
            _flow(segment="a", expanded_trips="98"),
        ),
        "40",
    ),
}


@pytest.mark.parametrize("name,run_bytes", SETTINGS)
@pytest.mark.parametrize("case", REPEATED_KEYS)
def test_a_repeated_key_is_judged_as_by_the_old_rules(
    tmp_path: Path, case: str, name: str, run_bytes: int | None
) -> None:
    table, counts, total = REPEATED_KEYS[case]
    flow = table == "od_hourly"
    split_table = "od_split_hourly" if flow else "presence_split_hourly"
    # The kinds are mixed and each comes twice; a kind of no list adds no reason.
    kinds = ("gender", "invented", "age_band", "nationality_group")
    splits = tuple(
        _split(kind, "other", count, flow=flow)
        for count in ("1", str(int(total or "47") - 1))
        for kind in kinds
    )
    tables = _as_tables({table: counts, split_table: splits})
    old_entries, old_marks = _old(tables, CATALOGUE, NAT)
    reasons = {entry.reason for entry in old_entries} - {"PANEL_BELOW_MINIMUM"}
    assert reasons == (set() if total else {"SPLIT_ORPHAN_CELL"})
    assert _new(
        tables,
        CATALOGUE,
        NAT,
        work_folder=None if name == "memory" else tmp_path,
        run_bytes=run_bytes or 20_000_000,
    ) == (old_entries, old_marks)


def test_the_sum_of_an_unknown_kind_fails_as_today() -> None:
    kinds = [_split("invented", "other", text) for text in ("Infinity", "-Infinity")]
    tables = _as_tables(
        {"presence_hourly": _presence_group(), "presence_split_hourly": kinds}
    )
    with pytest.raises(InvalidOperation):
        _old(tables, CATALOGUE, NAT)
    with pytest.raises(InvalidOperation):
        _new(tables, CATALOGUE, NAT, work_folder=None, run_bytes=20_000_000)


def _walk_count(groups: int) -> tuple[int, int, int]:
    """Walks of both outside inputs and hashes of a list member no row names."""
    catalogue = WalkedMap(CATALOGUE)
    unnamed = CountedText("invented_group_unnamed")
    values = WalkedValues((*GROUPS, unnamed))
    cells = [str(1000 + index) for index in range(groups)]
    tables = _as_tables(
        {
            "presence_hourly": [row for cell in cells for row in _presence_group(cell)],
            "presence_split_hourly": [
                _split(kind, value, count, cell=cell)
                for cell in cells
                for kind, value, count in (
                    ("age_band", "other", "60"),
                    ("gender", "other", "60"),
                    ("nationality_group", GROUPS[0], "20"),
                    ("nationality_group", GROUPS[0], "20"),
                    ("nationality_group", GROUPS[1], "20"),
                )
            ],
        }
    )
    catalogue.walks = values.walks = unnamed.hashes = 0
    entries, _marks = _new(
        tables, catalogue, NationalityList(values), work_folder=None, run_bytes=1
    )
    # Every group is kept and every nationality row is judged: no orphan, no miss.
    assert [entry.reason for entry in entries] == ["CELL_NOT_IN_CATALOGUE"]
    return catalogue.walks, values.walks, unnamed.hashes


def test_outside_inputs_are_prepared_once_not_for_each_row() -> None:
    small = _walk_count(WALK_ROWS_SMALL)
    assert small == _walk_count(WALK_ROWS_LARGE)
    assert max(small) <= WALK_LIMIT


@pytest.mark.parametrize(
    "tables",
    [
        _as_tables({"presence_hourly": _presence_group(expanded_presence="NaN")}),
        _as_tables({"presence_hourly": _presence_group(expansion_factor="NaN")}),
        _as_tables(
            {
                "presence_hourly": _presence_group(),
                "presence_split_hourly": [_split("age_band", "other", "NaN")],
            }
        ),
        _as_tables({"od_hourly": [_flow(expanded_trips="NaN")]}),
    ],
)
def test_a_value_that_is_no_number_raises_as_today(
    tables: dict[str, tuple[Row, ...]],
) -> None:
    with pytest.raises(Exception) as old_error:
        _old(tables, CATALOGUE, NAT)
    assert type(old_error.value).__name__ == "InvalidOperation"
    with pytest.raises(type(old_error.value)):
        _new(tables, CATALOGUE, NAT, work_folder=None, run_bytes=20_000_000)
