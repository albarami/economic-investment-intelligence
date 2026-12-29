"""Where trips begin and end inside a zone: homes, jobs and place groups by cell.

The hourly model spreads the people of a zone over its cells in proportion to
homes and jobs, and sends leisure trips to cells with places (document 05,
sections 12.3 and 12.4). This step makes the rows it takes for that from handed
aggregates. Only the handed place rows carry a place key and a category; the
result holds area rows, three whole numbers and digests, and its printed form
shows the digests alone.
"""

import hashlib
import json
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from eii_custodian.mobility.door import once, typed_mapping, typed_rows, whole
from eii_custodian.mobility.inputs import (
    PRESENCE_RESOLUTIONS,
    _lookup,
    _weather_decimal,
    _yaml_document,
)
from eii_custodian.mobility.models import (
    EXACT,
    EXEMPT_CATEGORIES,
    NON_EXEMPT_CATEGORIES,
    CategoryWeight,
    CellWeight,
    FrameCell,
    MobilityRefusal,
    ZoneStock,
)
from eii_custodian.mobility.place_counts import PlaceRow
from eii_custodian.mobility.visitors import _file_sha

# The place groups of section 12.4: one manifest level each.
GROUPS = tuple(sorted(NON_EXEMPT_CATEGORIES | EXEMPT_CATEGORIES))
FALLBACK_GROUP = "other"
LEVEL_KEY = "mob.category_attraction."


@dataclass(frozen=True)
class CellCount:
    """Whole people who live in one frame cell, or whole jobs that stand in it."""

    cell: int
    count: int


@dataclass(frozen=True)
class CategoryGroup:
    """One line of the reviewed table: a place category and its group, or none."""

    category: str
    group: str | None


@dataclass(frozen=True)
class GroupTable:
    """The reviewed category table with the digest that its review recorded."""

    rows: tuple[CategoryGroup, ...]
    sha256: str


@dataclass(frozen=True, repr=False)
class CellPull:
    """The rows the hourly model takes, what stayed outside them, and the digests.

    ``jobs_without_cell`` are the jobs of employers without a registered cell:
    they stand in no weight. ``places_without_group`` counts the places whose
    category the table lists without a group, ``places_unlisted`` those whose
    category it does not list; both sorts are counted in ``other``.
    """

    cell_weights: tuple[CellWeight, ...]
    attraction: tuple[CategoryWeight, ...]
    jobs_without_cell: int
    places_without_group: int
    places_unlisted: int
    frame_sha256: str
    mapping_sha256: str
    places_sha256: str
    manifest_sha256: str
    rows_sha256: str

    def __repr__(self) -> str:
        """The digests alone: no cell, place, category or count is printed."""
        return (
            f"CellPull(frame_sha256={self.frame_sha256!r}, "
            f"mapping_sha256={self.mapping_sha256!r}, "
            f"places_sha256={self.places_sha256!r}, "
            f"manifest_sha256={self.manifest_sha256!r}, "
            f"rows_sha256={self.rows_sha256!r})"
        )


def mapping_digest(rows: tuple[CategoryGroup, ...]) -> str:
    """The digest a review records for the table: its lines in category order."""
    ordered = sorted(rows, key=lambda row: row.category)
    return _digest([[row.category, row.group] for row in ordered])


def cell_pull(
    *,
    frame: tuple[FrameCell, ...],
    stocks: tuple[ZoneStock, ...],
    homes: tuple[CellCount, ...],
    jobs: tuple[CellCount, ...],
    jobs_without_cell: int,
    places: tuple[PlaceRow, ...],
    mapping: GroupTable,
    manifest: Path,
    sweep_points: Mapping[str, str],
) -> CellPull:
    """Make the home, job and attraction rows of one build from handed aggregates.

    ``sweep_points`` names, for a place group, one written point of its sweep by
    its text in the manifest; a group that is not named takes its written value.
    """
    zones = _presence_zones(frame)
    levels = _levels(manifest, sweep_points)
    weights = sorted(
        (
            *_count_rows(homes, zones, "residence"),
            *_count_rows(jobs, zones, "workplace"),
        ),
        key=lambda row: (row.zone, row.cell, row.kind),
    )
    _zones_hold_cells(stocks, weights)
    counted, without_group, unlisted = _count_places(places, zones, _group_of(mapping))
    if not counted:
        # The model refuses a build without any attraction, so none is handed on.
        raise MobilityRefusal("missing_calibration")
    # Unit: whole places times the level of their group, exact; never a visit count.
    attraction = tuple(
        CategoryWeight(cell, group, EXACT.multiply(Decimal(count), levels[group]))
        for (cell, group), count in sorted(counted.items())
    )
    cell_weights = typed_rows(tuple(weights), CellWeight)
    return CellPull(
        cell_weights=cell_weights,
        attraction=typed_rows(attraction, CategoryWeight),
        jobs_without_cell=whole(jobs_without_cell),
        places_without_group=without_group,
        places_unlisted=unlisted,
        frame_sha256=_digest(
            [
                [row.cell, row.flow_cell, row.zone, row.resolution, row.municipality]
                for row in sorted(frame, key=lambda row: row.cell)
            ]
        ),
        mapping_sha256=mapping.sha256,
        places_sha256=_digest(
            [
                [row.place_id, row.category, row.cell]
                for row in sorted(places, key=lambda row: row.place_id)
            ]
        ),
        manifest_sha256=_file_sha(manifest),
        rows_sha256=_digest(
            [
                [
                    [row.zone, row.cell, row.kind, str(row.weight)]
                    for row in cell_weights
                ],
                [[row.cell, row.category, str(row.weight)] for row in attraction],
            ]
        ),
    )


def _digest(value: object) -> str:
    """SHA-256 of the JSON of rows that already stand in their fixed order."""
    payload = json.dumps(value, separators=(",", ":"))
    return hashlib.sha256(payload.encode("ascii")).hexdigest()


def _presence_zones(frame: tuple[FrameCell, ...]) -> dict[int, str]:
    """The zone of each presence cell. A cell that stands twice has no one zone."""
    cells = typed_rows(frame, FrameCell)
    if len({row.cell for row in cells}) != len(cells):
        raise MobilityRefusal("outside_frame")
    return {
        row.cell: row.zone for row in cells if row.resolution in PRESENCE_RESOLUTIONS
    }


def _zone_of(zones: Mapping[int, str], cell: int) -> str:
    """The zone the frame gives a cell. A handed row never names its zone."""
    zone = zones.get(cell)
    if zone is None:
        raise MobilityRefusal("outside_frame")
    return zone


def _count_rows(
    rows: tuple[CellCount, ...], zones: Mapping[int, str], kind: str
) -> list[CellWeight]:
    """One row for each cell with a count. A cell of nought gives no row."""
    counts = typed_rows(rows, CellCount)
    once(tuple(row.cell for row in counts))
    located = [(_zone_of(zones, row.cell), row) for row in counts]
    # Unit: whole people for homes and whole jobs for workplaces, never a share.
    return [
        CellWeight(zone, row.cell, kind, Decimal(row.count))
        for zone, row in located
        if row.count
    ]


def _zones_hold_cells(
    stocks: tuple[ZoneStock, ...], weights: Iterable[CellWeight]
) -> None:
    """A zone with people has a home cell, and a zone with jobs a job cell.

    Without one the model has no cell for them. Nothing is spread evenly here.
    """
    held = {(row.zone, row.kind) for row in weights}
    for stock in typed_rows(stocks, ZoneStock):
        people = (
            stock.family_office,
            stock.family_shift,
            stock.family_outdoor,
            stock.family_not_working,
            stock.family_student,
            stock.labour_outdoor_home,
        )
        located_jobs = (stock.jobs_office, stock.jobs_shift, stock.jobs_outdoor)
        for kind, counts in (("residence", people), ("workplace", located_jobs)):
            if any(count > 0 for count in counts) and (stock.zone, kind) not in held:
                raise MobilityRefusal("missing_cell_weight")


def _group_of(mapping: GroupTable) -> dict[str, str | None]:
    """The reviewed table as one group, or none, for each category it lists."""
    (table,) = typed_rows((mapping,), GroupTable)
    rows = typed_rows(table.rows, CategoryGroup)
    once(tuple(row.category for row in rows))
    for row in rows:
        if row.group is not None and row.group not in GROUPS:
            raise MobilityRefusal("unknown_enum")
    if mapping_digest(rows) != table.sha256:
        raise MobilityRefusal("source_hash")
    return {row.category: row.group for row in rows}


def _count_places(
    places: tuple[PlaceRow, ...],
    zones: Mapping[int, str],
    groups: Mapping[str, str | None],
) -> tuple[Counter[tuple[int, str]], int, int]:
    """Count each place once, in one group of its cell; ``other`` takes the rest.

    The two numbers say how many places fell to ``other``: those of a category
    listed without a group, and those of a category that is not listed.
    """
    rows = typed_rows(places, PlaceRow)
    once(tuple(row.place_id for row in rows))
    # Unit: whole places of a cell and group, not people and no figure of one place.
    counted: Counter[tuple[int, str]] = Counter()
    fallen: Counter[bool] = Counter()
    for row in rows:
        _zone_of(zones, row.cell)
        group = groups.get(row.category)
        if group is None:
            fallen[row.category in groups] += 1
            group = FALLBACK_GROUP
        counted[(row.cell, group)] += 1
    return counted, fallen[True], fallen[False]


def _levels(manifest: Path, sweep_points: Mapping[str, str]) -> dict[str, Decimal]:
    """The level of every place group, read once from the manifest."""
    points = typed_mapping(sweep_points)
    if not points.keys() <= set(GROUPS):
        raise MobilityRefusal("unknown_enum")
    document = _yaml_document(manifest)
    return {
        group: _level(_lookup(document, LEVEL_KEY + group), points.get(group))
        for group in GROUPS
    }


def _level(entry: object, point: object) -> Decimal:
    """One written level inside its written range, at the named sweep point.

    The point is named by its text in the manifest, so the number is always the
    manifest's own and no number of the caller enters a level.
    """
    if not isinstance(entry, dict):
        raise MobilityRefusal("missing_calibration")
    bounds = entry.get("range")
    if type(bounds) is not list or len(bounds) != 2:
        raise MobilityRefusal("missing_calibration")
    low, high = (_weather_decimal(item) for item in bounds)
    written = entry.get("value")
    if point is not None:
        sweep = entry.get("sweep")
        if type(sweep) is not list or point not in sweep:
            raise MobilityRefusal("missing_calibration")
        written = point
    level = _weather_decimal(written)
    if level < 0 or not low <= level <= high:
        raise MobilityRefusal("invalid_probability")
    return level
