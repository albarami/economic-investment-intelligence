"""Make the one movement request whose place counts come from the tested reader."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

from eii_custodian.mobility import visitor_places
from eii_custodian.mobility.cell_weights import CellCount, GroupTable, cell_pull
from eii_custodian.mobility.dated import BoundEvents
from eii_custodian.mobility.door import file_path, once
from eii_custodian.mobility.models import (
    S1_UNWRITTEN,
    BoundSeasons,
    BuildMetadata,
    Calibration,
    CellWeight,
    EventNumbers,
    FrameCell,
    HomeZoneCount,
    LabourPlacement,
    MobilityRefusal,
    NationalityCount,
    PresenceRequest,
    SourceChain,
    TravelCost,
    VerifiedPublicCache,
    ZoneStock,
)
from eii_custodian.mobility.place_counts import read_places
from eii_custodian.mobility.visitors import RoomGuestCarry, fraction_to_decimal


def movement_request(
    *,
    rules_path: Path,
    gate_record: Mapping[str, object],
    manifest_path: Path,
    events_path: Path,
    frame: tuple[FrameCell, ...],
    stocks: tuple[ZoneStock, ...],
    labour: tuple[LabourPlacement, ...],
    costs: tuple[TravelCost, ...],
    calibration: Calibration,
    nationality: tuple[NationalityCount, ...],
    age_chain: SourceChain,
    events: dict[str, EventNumbers],
    metadata: BuildMetadata,
    hotels: SourceChain | None,
    occupancy: SourceChain | None,
    places_path: Path,
    reviewed_categories: frozenset[str],
    lodging_categories: frozenset[str],
    mapping: GroupTable | None,
    sweep_points: Mapping[str, str],
    homes: tuple[CellCount, ...],
    jobs: tuple[CellCount, ...],
    jobs_without_cell: int,
    carry: RoomGuestCarry | None,
    venue_keys: frozenset[str],
    visitor_seasons: BoundSeasons | None,
    dated_events: BoundEvents | None,
    home_zone: tuple[HomeZoneCount, ...],
    public_cache: VerifiedPublicCache | None,
    nationality_groups: tuple[str, ...] | None,
    arrivals_chain: SourceChain | None,
    cell_weights: tuple[CellWeight, ...],
    refused_keys: frozenset[str] = S1_UNWRITTEN,
) -> PresenceRequest:
    """Return the presence request filled only from the tested place readers."""
    _refuse_handed(stocks, calibration, cell_weights)
    _refuse_missing(
        hotels, occupancy, mapping, visitor_seasons, dated_events, public_cache
    )
    if (
        hotels is None
        or occupancy is None
        or mapping is None
        or visitor_seasons is None
        or dated_events is None
        or public_cache is None
    ):
        raise MobilityRefusal("missing_calibration")
    path = file_path(places_path)
    before = _digest(path)
    levels = visitor_places.visitor_levels_from_places(
        hotels,
        occupancy,
        manifest_path,
        frame,
        path,
        reviewed_categories,
        lodging_categories,
        refused_keys=refused_keys,
        carry=carry,
        venue_keys=venue_keys,
    )
    places = read_places(path)
    if _digest(path) != before:
        raise MobilityRefusal("source_hash")
    filled = _stocks_with_visitors(stocks, frame, levels.zone_visitors)
    pull = cell_pull(
        frame=frame,
        stocks=filled,
        homes=homes,
        jobs=jobs,
        jobs_without_cell=jobs_without_cell,
        places=places,
        mapping=mapping,
        manifest=manifest_path,
        sweep_points=sweep_points,
    )
    weights = (*pull.cell_weights, *levels.cell_weights)
    once(tuple((row.zone, row.cell, row.kind) for row in weights))
    return PresenceRequest(
        rules_path=rules_path,
        gate_record=gate_record,
        manifest_path=manifest_path,
        events_path=events_path,
        frame=frame,
        stocks=filled,
        labour=labour,
        costs=costs,
        calibration=replace(calibration, attraction=pull.attraction),
        nationality=nationality,
        age_chain=age_chain,
        events=events,
        metadata=metadata,
        cell_weights=weights,
        nationality_groups=nationality_groups,
        arrivals_chain=arrivals_chain,
        visitor_seasons=visitor_seasons,
        dated_events=dated_events,
        home_zone=home_zone,
        public_cache=public_cache,
    )


def _refuse_handed(
    stocks: tuple[ZoneStock, ...],
    calibration: Calibration,
    cell_weights: tuple[CellWeight, ...],
) -> None:
    """A second source of visitors, attraction or cell weights is refused first."""
    if any(stock.visitors != 0 for stock in stocks):
        raise MobilityRefusal("missing_calibration")
    if calibration.attraction:
        raise MobilityRefusal("missing_calibration")
    if cell_weights:
        raise MobilityRefusal("missing_calibration")


def _refuse_missing(
    hotels: SourceChain | None,
    occupancy: SourceChain | None,
    mapping: GroupTable | None,
    visitor_seasons: BoundSeasons | None,
    dated_events: BoundEvents | None,
    public_cache: VerifiedPublicCache | None,
) -> None:
    """A missing part is refused. Nothing is filled with zero or a default."""
    if None in (
        hotels,
        occupancy,
        mapping,
        visitor_seasons,
        dated_events,
        public_cache,
    ):
        raise MobilityRefusal("missing_calibration")


def _digest(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        raise MobilityRefusal("input_unreadable") from None


def _stocks_with_visitors(
    stocks: tuple[ZoneStock, ...],
    frame: tuple[FrameCell, ...],
    zone_visitors: tuple[tuple[str, Fraction], ...],
) -> tuple[ZoneStock, ...]:
    """Write each zone's visitors from the reader, and lose none of them.

    The reader counts every place of the frame and names only zones with lodging,
    so a frame zone that it does not name has zero visitors by that count. A
    stock outside the frame was never counted, and visitors of a zone without a
    stock would vanish: both are refused.
    """
    found = dict(zone_visitors)
    held = {stock.zone for stock in stocks}
    if held - {cell.zone for cell in frame} or found.keys() - held:
        raise MobilityRefusal("missing_calibration")
    return tuple(
        replace(
            stock,
            visitors=fraction_to_decimal(found.get(stock.zone, Fraction(0))),
        )
        for stock in stocks
    )
