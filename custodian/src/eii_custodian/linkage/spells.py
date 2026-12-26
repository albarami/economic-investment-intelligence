"""Merge overlapping spells of one person at one establishment (DAT-32)."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from eii_custodian.linkage.counts import add_counts, count_merged
from eii_custodian.linkage.refusals import LinkageRefusal

_FAR = "9999-12-31"


@dataclass(frozen=True)
class TaggedSpell:
    """One spell interval plus the attributes linkage carries forward."""

    start: str
    end: str | None
    month: str
    occupation: str
    nationality: str


@dataclass(frozen=True)
class OpenMonth:
    """Attributes of one month in which at least one merged spell is open.

    start and end are the merged spell whose occupation and nationality this
    month carries. rows counts every open row of the month.
    """

    occupation: str
    nationality: str
    rows: int
    start: str
    end: str | None


def overlaps(current_end: str | None, start: str) -> bool:
    """Return whether the next spell starts on or before the current end."""
    if current_end is None:
        return True
    return start <= current_end


def _merged_end(group: Sequence[TaggedSpell]) -> str | None:
    if any(item.end is None for item in group):
        return None
    ends = [item.end for item in group if item.end is not None]
    return max(ends) if ends else None


def _require_month(month: str) -> None:
    if len(month) != 7 or month[4] != "-":
        raise LinkageRefusal("PERIOD_SHAPE")
    try:
        date.fromisoformat(f"{month}-01")
    except ValueError:
        raise LinkageRefusal("PERIOD_SHAPE") from None


def _require_date(value: str) -> None:
    if len(value) != 10 or value[4] != "-" or value[7] != "-":
        raise LinkageRefusal("PERIOD_SHAPE")
    try:
        date.fromisoformat(value)
    except ValueError:
        raise LinkageRefusal("PERIOD_SHAPE") from None


def covers_month(start: str, end: str | None, month: str) -> bool:
    """Return whether the spell is open in the reference month.

    Open when the start is not after the month and the end is absent or not
    before the month. Both sides are the first seven characters of the ISO text.
    """
    _require_month(month)
    _require_date(start)
    if end is not None:
        _require_date(end)
    return start[:7] <= month and (end is None or end[:7] >= month)


def _cluster(rows: Sequence[TaggedSpell]) -> list[list[TaggedSpell]]:
    ordered = sorted(rows, key=lambda item: (item.start, item.end or _FAR))
    if not ordered:
        return []
    groups: list[list[TaggedSpell]] = [[ordered[0]]]
    for item in ordered[1:]:
        if overlaps(_merged_end(groups[-1]), item.start):
            groups[-1].append(item)
        else:
            groups.append([item])
    return groups


def _end_key(end: str | None) -> tuple[int, str]:
    """An absent end sorts after every dated end. Dated ends sort earliest first."""
    if end is None:
        return (1, "")
    return (0, end)


def _beats(item: TaggedSpell, winner: TaggedSpell) -> bool:
    """Return whether item replaces winner under the task's tie order.

    The order ends at the spell end. month_spells groups by month, so two
    rows that reach here never differ in month. Rows equal on start,
    occupation, nationality and end are the same row for that month.
    """
    if item.start != winner.start:
        return item.start > winner.start
    if item.occupation != winner.occupation:
        return item.occupation < winner.occupation
    if item.nationality != winner.nationality:
        return item.nationality < winner.nationality
    return _end_key(item.end) < _end_key(winner.end)


def _winner(rows: Sequence[TaggedSpell]) -> TaggedSpell:
    """Latest start, then lowest occupation, nationality and end."""
    winner = rows[0]
    for item in rows[1:]:
        if _beats(item, winner):
            winner = item
    return winner


def month_spells(
    spells: Sequence[TaggedSpell],
) -> tuple[dict[str, OpenMonth], int, int]:
    """Open months, true overlaps, and rows dated outside the merged spell.

    A true overlap is two spells in the same reference month that share a day.
    A spell restated in a later month's bundle is not a merge.
    """
    by_month: dict[str, list[TaggedSpell]] = defaultdict(list)
    for item in spells:
        by_month[item.month].append(item)
    opened: dict[str, OpenMonth] = {}
    absorbed: list[int] = []
    outside = 0
    for month, rows in by_month.items():
        clusters = _cluster(rows)
        open_rows: list[TaggedSpell] = []
        open_clusters: list[list[TaggedSpell]] = []
        for cluster in clusters:
            start = min(item.start for item in cluster)
            if covers_month(start, _merged_end(cluster), month):
                absorbed.append(count_merged(len(cluster), 1))
                open_rows.extend(cluster)
                open_clusters.append(cluster)
            else:
                outside += len(cluster)
        if not open_rows:
            continue
        winner = _winner(open_rows)
        holding = open_rows
        for cluster in open_clusters:
            if winner in cluster:
                holding = cluster
                break
        opened[month] = OpenMonth(
            winner.occupation,
            winner.nationality,
            len(open_rows),
            min(item.start for item in holding),
            _merged_end(holding),
        )
    return opened, add_counts(absorbed), outside
