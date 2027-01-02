"""Read the handed place-group review, without selecting or opening a file.

Decision 0345 supplies assumed simulation groups, never observations of places.
The existing review loaders validate the two inventories through an in-memory
path adapter; neither a temporary file nor a second inventory parser is needed.
"""

import csv
import hashlib
import io
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from eii_custodian.mobility.cell_weights import (
    GROUPS,
    CategoryGroup,
    GroupTable,
    mapping_digest,
)
from eii_custodian.mobility.models import MobilityRefusal
from eii_custodian.publicdata.busyness.review import load_venues
from eii_custodian.publicdata.places import PlacesError
from eii_custodian.publicdata.places.review import load_categories

COLUMNS = ("kind", "name", "place_group", "basis", "sorter_one", "sorter_two", "reason")
# Decision 0345, "How the groups were found": an observatory's category is absent
# from the class list. Set union makes the exception redundant once it is added.
CATEGORY_EXCEPTION = "science_attraction"


@dataclass(frozen=True, repr=False)
class PlaceGroups:
    """The two checked inventories and the byte identity of their review."""

    categories: GroupTable
    venue_groups: tuple[tuple[str, str], ...]
    table_sha256: str

    def __repr__(self) -> str:
        return (
            f"PlaceGroups(categories={len(self.categories.rows)}, "
            f"venue_groups={len(self.venue_groups)}, "
            f"mapping_sha256={self.categories.sha256!r}, "
            f"table_sha256={self.table_sha256!r})"
        )


class _HandedFile:
    """Only the read-only ``open`` operation used by the two existing loaders."""

    def __init__(self, data: bytes) -> None:
        self.data = data

    def open(self, *, encoding: str, newline: str) -> io.StringIO:
        return io.StringIO(self.data.decode(encoding), newline=newline)


def _load[T](data: bytes, loader: Callable[[Path], T]) -> T:
    """Reuse a path reader on bytes and discard even the inner error context."""
    if type(data) is not bytes:
        raise MobilityRefusal("cache_schema")
    try:
        # Both readers only call open; the adapter never touches the filesystem.
        return loader(cast(Path, _HandedFile(data)))
    except (ValueError, csv.Error, PlacesError, AttributeError, TypeError):
        pass
    # Outside the handler: neither cause nor context can carry source text.
    raise MobilityRefusal("cache_schema")


def _table_rows(path: Path) -> tuple[tuple[str, ...], ...]:
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if tuple(next(reader, ())) != COLUMNS:
            raise MobilityRefusal("cache_schema")
        return tuple(tuple(row) for row in reader)


def _sorter(cell: str) -> frozenset[str]:
    parts = cell.split(";") if cell else []
    if any(part not in GROUPS for part in parts):
        raise MobilityRefusal("unknown_enum")
    if len(parts) > 2 or len(parts) != len(set(parts)):
        raise MobilityRefusal("cache_schema")
    return frozenset(parts)


def _check_row(row: tuple[str, ...]) -> None:
    if len(row) != len(COLUMNS):
        raise MobilityRefusal("cache_schema")
    kind, name, group, basis, one, two, reason = row
    if kind not in {"place_category", "venue_group"} or group not in GROUPS:
        raise MobilityRefusal("unknown_enum")
    if basis not in {"both_sorters", "one_common_group", "advisor_disposition"}:
        raise MobilityRefusal("unknown_enum")
    if not name.strip():
        raise MobilityRefusal("cache_schema")
    left, right = _sorter(one), _sorter(two)
    both = len(left) == len(right) == 1 and left == right
    common = {len(left), len(right)} == {1, 2} and len(left & right) == 1
    valid = {
        "both_sorters": both and group in left and not reason,
        "one_common_group": common and group in left & right and bool(reason.strip()),
        "advisor_disposition": not (both or common) and bool(reason.strip()),
    }
    if not valid[basis]:
        raise MobilityRefusal("cache_schema")


def read_place_groups(table: bytes, *, categories: bytes, venues: bytes) -> PlaceGroups:
    """Check row form, sorter evidence and exact inventories of the handed lists."""
    category_rows = _load(categories, lambda path: load_categories(path, None)[1])
    venue_rows = _load(venues, load_venues)
    rows = _load(table, _table_rows)
    names: list[tuple[str, str]] = []
    for row in rows:
        _check_row(row)
        names.append((row[0], row[1]))
    if len(names) != len(set(names)) or names != sorted(names):
        raise MobilityRefusal("cache_schema")
    expected = {
        "place_category": {name for name, _ in category_rows} | {CATEGORY_EXCEPTION},
        "venue_group": {row["category_group"] for row in venue_rows},
    }
    for kind, inventory in expected.items():
        if {name for row_kind, name in names if row_kind == kind} != inventory:
            raise MobilityRefusal("unmapped_category")
    mapping = tuple(
        CategoryGroup(row[1], row[2]) for row in rows if row[0] == "place_category"
    )
    return PlaceGroups(
        GroupTable(mapping, mapping_digest(mapping)),
        tuple((row[1], row[2]) for row in rows if row[0] == "venue_group"),
        hashlib.sha256(table).hexdigest(),
    )


def _replace_group(record: str, group: str) -> str:
    """Replace only the second raw CSV field, keeping all other bytes and lines."""
    quoted = False
    boundaries: list[int] = []
    for index, character in enumerate(record):
        if character == '"':
            quoted = not quoted
        elif character == "," and not quoted:
            boundaries.append(index)
            if len(boundaries) == 2:
                break
    return record[: boundaries[0] + 1] + group + record[boundaries[1] :]


def grouped_venues(venues: bytes, groups: PlaceGroups) -> bytes:
    """Hand the existing venue reader a list with reviewed simulation groups."""
    if type(groups) is not PlaceGroups:
        raise MobilityRefusal("cache_schema")
    rows = _load(venues, load_venues)
    mapping = dict(groups.venue_groups)
    if any(row["category_group"] not in mapping for row in rows):
        raise MobilityRefusal("unmapped_category")
    # line_num includes quoted newlines: record boundaries follow the CSV parser.
    text = venues.decode("utf-8")
    lines = io.StringIO(text, newline="").readlines()
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    next(reader)
    end = reader.line_num
    output = ["".join(lines[:end])]
    for row in reader:
        start, end = end, reader.line_num
        output.append(_replace_group("".join(lines[start:end]), mapping[row[1]]))
    return "".join(output).encode("utf-8")
