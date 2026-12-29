"""Project public places to exact cell counts before simulated visitor placement.

Only the projected input rows carry place keys and categories. The output has
area keys and whole counts of places; it carries no venue level or identity.
"""

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from eii_custodian.mobility.door import (
    file_path,
    once,
    read_json,
    text,
    typed_rows,
    whole,
)
from eii_custodian.mobility.models import FrameCell, MobilityRefusal


@dataclass(frozen=True)
class PlaceRow:
    """The three input columns needed for counting, never a generated record."""

    place_id: str
    category: str
    cell: int


@dataclass(frozen=True)
class PlaceCount:
    """Whole places of one kind in a frame cell; no figure of named premises."""

    zone: str
    cell: int
    kind: str
    count: int


def read_places(path: Path) -> tuple[PlaceRow, ...]:
    """Read the staged pub_place JSONL, discarding all other columns per line."""
    path = file_path(path)
    rows: list[PlaceRow] = []
    try:
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                row = read_json(line, "input_shape")
                del line
                if not isinstance(row, dict):
                    raise MobilityRefusal("input_shape")
                rows.append(
                    PlaceRow(
                        text(row.get("place_id")),
                        text(row.get("category")),
                        whole(row.get("cell")),
                    )
                )
                del row
    except (OSError, UnicodeError):
        pass
    else:
        if not rows:
            raise MobilityRefusal("input_shape")
        once(tuple(row.place_id for row in rows))
        return tuple(rows)
    raise MobilityRefusal("input_unreadable")


def count_places(
    places: tuple[PlaceRow, ...],
    frame: tuple[FrameCell, ...],
    reviewed_categories: frozenset[str],
    lodging_categories: frozenset[str],
) -> tuple[PlaceCount, ...]:
    """Count each place once under all, and lodging once more under lodging.

    Both category sets are caller inputs; no lodging classification is inferred.
    """
    places = typed_rows(places, PlaceRow)
    frame = typed_rows(frame, FrameCell)
    once(tuple(row.place_id for row in places))
    cells = {row.cell: row.zone for row in frame}
    if len(cells) != len(frame):
        raise MobilityRefusal("outside_frame")
    for categories in (reviewed_categories, lodging_categories):
        if type(categories) is not frozenset:
            raise MobilityRefusal("input_shape")
        for category in categories:
            text(category)
    if not lodging_categories or not lodging_categories <= reviewed_categories:
        raise MobilityRefusal("unknown_enum")
    # Unit: whole places, not people, rooms, weights or a venue's attendance.
    counts: Counter[tuple[str, int, str]] = Counter()
    for row in places:
        if row.cell not in cells:
            raise MobilityRefusal("outside_frame")
        if row.category not in reviewed_categories:
            raise MobilityRefusal("unknown_enum")
        key = (cells[row.cell], row.cell)
        counts[(*key, "all")] += 1
        if row.category in lodging_categories:
            counts[(*key, "lodging")] += 1
    return tuple(PlaceCount(*key, counts[key]) for key in sorted(counts))
