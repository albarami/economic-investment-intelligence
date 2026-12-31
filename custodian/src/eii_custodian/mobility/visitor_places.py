"""One reader and counter for visitor placement from staged public places."""

from pathlib import Path

from eii_custodian.mobility.models import S1_UNWRITTEN, FrameCell, SourceChain
from eii_custodian.mobility.place_counts import PlaceRow, count_places, read_places
from eii_custodian.mobility.visitors import (
    RoomGuestCarry,
    VisitorLevels,
    visitor_levels,
)


def visitor_levels_from_places(
    hotels: SourceChain,
    occupancy: SourceChain | None,
    manifest: Path,
    frame: tuple[FrameCell, ...],
    places_path: Path,
    reviewed_categories: frozenset[str],
    lodging_categories: frozenset[str],
    *,
    refused_keys: frozenset[str] = S1_UNWRITTEN,
    carry: RoomGuestCarry | None = None,
    venue_keys: frozenset[str],
) -> VisitorLevels:
    """Delegate validation, counting and allocation to their existing owners."""
    places = read_places(places_path)
    return visitor_levels_from_rows(
        hotels,
        occupancy,
        manifest,
        frame,
        places,
        reviewed_categories,
        lodging_categories,
        refused_keys=refused_keys,
        carry=carry,
        venue_keys=venue_keys,
    )


def visitor_levels_from_rows(
    hotels: SourceChain,
    occupancy: SourceChain | None,
    manifest: Path,
    frame: tuple[FrameCell, ...],
    places: tuple[PlaceRow, ...],
    reviewed_categories: frozenset[str],
    lodging_categories: frozenset[str],
    *,
    refused_keys: frozenset[str] = S1_UNWRITTEN,
    carry: RoomGuestCarry | None = None,
    venue_keys: frozenset[str],
) -> VisitorLevels:
    """Count and allocate the handed rows without opening their source again."""
    counts = count_places(places, frame, reviewed_categories, lodging_categories)
    rows = tuple(
        {"zone": row.zone, "cell": row.cell, "kind": row.kind, "count": row.count}
        for row in counts
    )
    return visitor_levels(
        hotels,
        occupancy,
        manifest,
        frame,
        rows,
        refused_keys=refused_keys,
        carry=carry,
        venue_keys=venue_keys,
    )
