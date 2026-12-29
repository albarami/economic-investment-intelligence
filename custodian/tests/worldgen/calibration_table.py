"""The one reader of the starting table of document 05, section 3.1.

Every test that needs the rows of that table reads them here, so that a row is
found, refused and counted in one way only.

What a key is. The first cell of a row holds one key, or several divided by
commas, each with or without marks around it. A key is a prefix and one or more
parts divided by dots: `pop.housing_split`. A row may name a family instead of
one key: a part in angle brackets (`event.<day>.start`), a star
(`event.match_day.*`), or several keys in one cell. A cell is read as it is
written: the key text of a row is its keys without their marks, divided by a
comma and a blank. Inside the table a first cell of any other form refuses.

How a family is matched with the entries. A star and a part in angle brackets
each stand for exactly one part, never for none and never for two:
`event.match_day.*` matches `event.match_day.start` and neither
`event.match_day` nor `event.match_day.start.slot`. The test that owns the
lists writes the members of each family out by name. Each member must match its
pattern and have an entry of the manifest or a stated reason; an entry or a
reason that matches the pattern and is no listed member is a member too many;
and a family of the table without such a list refuses.
"""

from __future__ import annotations

import importlib
import inspect
import re
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import NamedTuple

from custodian.tests.repository_root import repository_root

ROOT = repository_root(Path(__file__))
TABLE_HEADING = "### 3.1 Starting table"
READ_ELSEWHERE = "READ_ELSEWHERE"
RETIRED = "RETIRED"
NOT_BUILT = "NOT_BUILT"
# The state of a key without an entry, and the kind of place that proves it.
PROOF = {READ_ELSEWHERE: "function", RETIRED: "record", NOT_BUILT: "task"}
# The one row of the document with a bar inside its value: it has a fifth cell.
WIDER = {"pop.mixed_sector_coverage": 5}
_MARK = r"[`*_\s]*"
_NAMED = re.compile(rf"{_MARK}([a-z][a-z0-9_]*(?:\.(?:\w+|<\w+>|\*))+){_MARK}$")
_LOOSE = re.compile(rf"{_MARK}([a-z][a-z0-9_]*\.[\w.]+){_MARK}$")
_RULE = re.compile(r":?-+:?$")
_FUNCTION = re.compile(r"(eii_custodian(?:\.\w+)+):(\w+)")
_RECORD = re.compile(r"(\d{4}) item (\d+)")
_TASK = re.compile(r"S\d+-T\d+")


class Where(NamedTuple):
    """Why a key of the table has no entry: its state, the place that proves it."""

    state: str
    place: str
    why: str


def _keys(cell: str) -> list[str]:
    """The keys that a first cell names; none when a part of it is no key."""
    found = [_NAMED.match(part) or _LOOSE.match(part) for part in cell.split(",")]
    return [named[1] for named in found if named] if all(found) else []


def table_rows(text: str) -> dict[str, list[str]]:
    """Each row of the table of section 3.1: its key text and its cells.

    A row has four cells, and the rows named in WIDER the number written there.
    A row of a key that stands outside the table refuses, and so do a doubled
    key, another number of cells and, inside the table, a first cell that is no
    key.
    """
    lines = text.splitlines()
    assert lines.count(TABLE_HEADING) == 1, "heading of the table"
    head = lines.index(TABLE_HEADING)
    while not lines[head].startswith("| Key |"):
        head += 1
        assert head < len(lines) and not lines[head].startswith("#"), (
            "head of the table"
        )
    end = next((n for n in range(head, len(lines)) if not lines[n].strip()), len(lines))
    found: dict[str, list[str]] = {}
    seen: set[str] = set()
    for number, line in enumerate(lines):
        # A row is known by its first cell, however it is spaced or framed.
        row = line.strip().removeprefix("|").removesuffix("|")
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", row)]
        keys = _keys(cells[0])
        inside = head < number < end
        if number == head + 1 and inside and all(_RULE.match(cell) for cell in cells):
            continue
        assert keys or not inside, (
            f"first cell is no key in line {number + 1}: {cells[0]}"
        )
        if not keys or (len(cells) == 1 and not inside):
            continue
        key = ", ".join(keys)
        assert inside, f"row outside the table {key}"
        assert len(cells) == WIDER.get(key, 4), f"form of the row {key}"
        for name in keys:
            assert name not in seen, f"doubled row {name}"
            seen.add(name)
        found[key] = cells
    return found


def keys_of(rows: Mapping[str, list[str]]) -> tuple[set[str], set[str]]:
    """The single keys and the family patterns that the rows name."""
    names = {name for text in rows for name in text.split(", ")}
    patterns = {name for name in names if "*" in name or "<" in name}
    return names - patterns, patterns


def matches(pattern: str, name: str) -> bool:
    """Whether the name is of the family: one part for each star or named part."""
    parts, given = pattern.split("."), name.split(".")
    return len(parts) == len(given) and all(
        re.fullmatch(r"\w+", part) is not None
        and (wanted in (part, "*") or wanted.startswith("<"))
        for wanted, part in zip(parts, given, strict=True)
    )


def resolve(place: str) -> str:
    """The kind of a named place that exists: a function, a record or a task."""
    if found := _FUNCTION.fullmatch(place):
        try:
            module = importlib.import_module(found[1])
        except ImportError:
            raise AssertionError(f"no function {place}") from None
        source = Path(module.__file__ or "").resolve()
        named = getattr(module, found[2], None)
        assert (
            source.is_relative_to(ROOT / "custodian/src")
            and inspect.isfunction(named)
            and named.__module__ == found[1]
        ), f"no function {place}"
        return "function"
    if found := _RECORD.fullmatch(place):
        records = sorted((ROOT / "docs/decisions").glob(f"{found[1]}-*.md"))
        assert len(records) == 1, f"no record {place}"
        lines = records[0].read_text(encoding="utf-8").splitlines()
        assert any(line.startswith(f"{found[2]}. ") for line in lines), (
            f"no item {place}"
        )
        return "record"
    if _TASK.fullmatch(place):
        tasks = (ROOT / "TASKS.md").read_text(encoding="utf-8").splitlines()
        assert any(line.startswith(f"### {place} ") for line in tasks), (
            f"no task {place}"
        )
        return "task"
    raise AssertionError(f"no known place {place}")


def _members(
    families: Mapping[str, tuple[str, ...]], entries: set[str], reasons: set[str]
) -> set[str]:
    """The listed members of every family, each with an entry or a reason."""
    members: set[str] = set()
    for pattern, named in sorted(families.items()):
        strangers = [name for name in named if not matches(pattern, name)]
        assert not strangers, f"no member of {pattern}: {strangers}"
        fitting = {key for key in entries | reasons if matches(pattern, key)}
        more = sorted(fitting - set(named))
        assert not more, f"a member too many of {pattern}: {more}"
        absent = sorted(set(named) - entries - reasons)
        assert not absent, (
            f"member of {pattern} without an entry and a reason: {absent}"
        )
        members |= set(named)
    return members


def check_keys(
    text: str,
    raw: Mapping[str, object],
    waiting: Mapping[str, Where],
    borrowed: Collection[str],
    brought: Mapping[str, str],
    families: Mapping[str, tuple[str, ...]],
) -> None:
    """Every key of the table has an entry or a reason, and every entry a row.

    `waiting` holds the keys without an entry, `borrowed` those that another
    test already lists, `brought` the entries without a row, and `families` the
    members of each family of the table. Both lists stay true: a listed key
    with an entry, a listed key without a row and a place that is gone refuse.
    """
    plain, patterns = keys_of(table_rows(text))
    entries = {str(key) for key in raw}
    changed = sorted(patterns ^ set(families))
    assert not changed, f"families changed: {changed}"
    copied = sorted(set(waiting) & set(borrowed))
    assert not copied, f"copied from another list: {copied}"
    reasons = set(waiting) | set(borrowed)
    named = plain | _members(families, entries, reasons)
    absent = sorted(plain - entries - reasons)
    assert not absent, f"no entry and no reason: {absent}"
    doubled = sorted(reasons & entries)
    assert not doubled, f"listed, and it has an entry: {doubled}"
    gone = sorted(reasons - named)
    assert not gone, f"listed, and no row names it: {gone}"
    strays = sorted(entries - named - set(brought))
    assert not strays, f"entry without a row: {strays}"
    lost = sorted(set(brought) - entries)
    assert not lost, f"listed entry is gone: {lost}"
    rowed = sorted(set(brought) & named)
    assert not rowed, f"listed entry has a row: {rowed}"
    for key, where in sorted(waiting.items()):
        assert where.why.strip(), f"{key}: no reason"
        kind = resolve(where.place)
        assert PROOF.get(where.state) == kind, (
            f"{key}: {where.state} is not proved by {where.place}"
        )
    for key, place in sorted(brought.items()):
        assert resolve(place) in ("function", "record"), (
            f"{key}: not brought by {place}"
        )
