"""Make one movement request and retain its producers' evidence."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from fractions import Fraction
from pathlib import Path

from eii_custodian.mobility.cell_weights import (
    CellCount,
    CellPull,
    GroupTable,
    cell_pull,
)
from eii_custodian.mobility.dated import BoundEvents
from eii_custodian.mobility.door import once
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
from eii_custodian.mobility.place_counts import PlaceRow, read_places
from eii_custodian.mobility.visitor_places import visitor_levels_from_rows
from eii_custodian.mobility.visitors import (
    RoomGuestCarry,
    VisitorLevels,
    fraction_to_decimal,
)


@dataclass(frozen=True)
class RunInputs:
    """The files, the gate and the metadata of one run."""

    rules_path: Path
    gate_record: Mapping[str, object]
    manifest_path: Path
    events_path: Path
    metadata: BuildMetadata


@dataclass(frozen=True)
class PlaceInputs:
    """What the place file, the homes and the jobs of the cells are read with."""

    places_path: Path
    reviewed_categories: frozenset[str]
    lodging_categories: frozenset[str]
    hotels: SourceChain | None
    occupancy: SourceChain | None
    carry: RoomGuestCarry | None
    venue_keys: frozenset[str]
    mapping: GroupTable | None
    sweep_points: Mapping[str, str]
    homes: tuple[CellCount, ...]
    jobs: tuple[CellCount, ...]
    jobs_without_cell: int


@dataclass(frozen=True)
class MovementRequest:
    """The ready request beside the exact immutable results of its producers."""

    request: PresenceRequest
    pull: CellPull
    visitors: VisitorLevels


def movement_request(
    *,
    run: RunInputs,
    places: PlaceInputs,
    frame: tuple[FrameCell, ...],
    stocks: tuple[ZoneStock, ...],
    labour: tuple[LabourPlacement, ...],
    costs: tuple[TravelCost, ...],
    calibration: Calibration,
    nationality: tuple[NationalityCount, ...],
    age_chain: SourceChain,
    events: dict[str, EventNumbers],
    visitor_seasons: BoundSeasons | None,
    dated_events: BoundEvents | None,
    home_zone: tuple[HomeZoneCount, ...],
    public_cache: VerifiedPublicCache | None,
    nationality_groups: tuple[str, ...] | None,
    arrivals_chain: SourceChain | None,
    cell_weights: tuple[CellWeight, ...],
    refused_keys: frozenset[str] = S1_UNWRITTEN,
) -> MovementRequest:
    """Read places once and hand those same rows to both tested producers."""
    _refuse_handed(stocks, calibration, cell_weights)
    hotels, occupancy = _required(places.hotels), _required(places.occupancy)
    mapping = _required(places.mapping)
    request = PresenceRequest(
        rules_path=run.rules_path,
        gate_record=run.gate_record,
        manifest_path=run.manifest_path,
        events_path=run.events_path,
        frame=frame,
        stocks=stocks,
        labour=labour,
        costs=costs,
        calibration=calibration,
        nationality=nationality,
        age_chain=age_chain,
        events=events,
        metadata=run.metadata,
        nationality_groups=nationality_groups,
        arrivals_chain=arrivals_chain,
        visitor_seasons=_required(visitor_seasons),
        dated_events=_required(dated_events),
        home_zone=home_zone,
        public_cache=_required(public_cache),
    )
    rows = read_places(places.places_path)
    levels = visitor_levels_from_rows(
        hotels,
        occupancy,
        run.manifest_path,
        frame,
        rows,
        places.reviewed_categories,
        places.lodging_categories,
        refused_keys=refused_keys,
        carry=places.carry,
        venue_keys=places.venue_keys,
    )
    return _with_places(request, places, mapping, rows, levels)


def _with_places(
    request: PresenceRequest,
    inputs: PlaceInputs,
    mapping: GroupTable,
    rows: tuple[PlaceRow, ...],
    levels: VisitorLevels,
) -> MovementRequest:
    """Write the visitors, the attraction and the cell weights into the request."""
    filled = _stocks_with_visitors(request.stocks, request.frame, levels.zone_visitors)
    pull = cell_pull(
        frame=request.frame,
        stocks=filled,
        homes=inputs.homes,
        jobs=inputs.jobs,
        jobs_without_cell=inputs.jobs_without_cell,
        places=rows,
        mapping=mapping,
        manifest=request.manifest_path,
        sweep_points=inputs.sweep_points,
    )
    weights = (*pull.cell_weights, *levels.cell_weights)
    once(tuple((row.zone, row.cell, row.kind) for row in weights))
    ready = replace(
        request,
        stocks=filled,
        calibration=replace(request.calibration, attraction=pull.attraction),
        cell_weights=weights,
    )
    return MovementRequest(ready, pull, levels)


def _refuse_handed(
    stocks: tuple[ZoneStock, ...],
    calibration: Calibration,
    cell_weights: tuple[CellWeight, ...],
) -> None:
    """Refuse repeated zones and competing inputs before opening any file."""
    once(tuple(stock.zone for stock in stocks))
    if any(stock.visitors != 0 for stock in stocks):
        raise MobilityRefusal("missing_calibration")
    if calibration.attraction:
        raise MobilityRefusal("missing_calibration")
    if cell_weights:
        raise MobilityRefusal("missing_calibration")


def _required[T](value: T | None) -> T:
    """Refuse each missing part once, retaining its narrowed type for assembly."""
    if value is None:
        raise MobilityRefusal("missing_calibration")
    return value


def _stocks_with_visitors(
    stocks: tuple[ZoneStock, ...],
    frame: tuple[FrameCell, ...],
    zone_visitors: tuple[tuple[str, Fraction], ...],
) -> tuple[ZoneStock, ...]:
    """Fill from the reader: absent lodging means zero, absent stock refuses."""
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
