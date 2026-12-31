"""Make one movement request and retain its producers' evidence."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from fractions import Fraction
from pathlib import Path
from typing import TypedDict, Unpack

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
from eii_custodian.mobility.place_counts import read_places
from eii_custodian.mobility.visitor_places import visitor_levels_from_rows
from eii_custodian.mobility.visitors import (
    RoomGuestCarry,
    VisitorLevels,
    fraction_to_decimal,
)


class MovementParts(TypedDict):
    """Existing keyword inputs, closed while separating assembly steps."""

    rules_path: Path
    gate_record: Mapping[str, object]
    manifest_path: Path
    events_path: Path
    frame: tuple[FrameCell, ...]
    stocks: tuple[ZoneStock, ...]
    labour: tuple[LabourPlacement, ...]
    costs: tuple[TravelCost, ...]
    calibration: Calibration
    nationality: tuple[NationalityCount, ...]
    age_chain: SourceChain
    events: dict[str, EventNumbers]
    metadata: BuildMetadata
    hotels: SourceChain | None
    occupancy: SourceChain | None
    places_path: Path
    reviewed_categories: frozenset[str]
    lodging_categories: frozenset[str]
    mapping: GroupTable | None
    sweep_points: Mapping[str, str]
    homes: tuple[CellCount, ...]
    jobs: tuple[CellCount, ...]
    jobs_without_cell: int
    carry: RoomGuestCarry | None
    venue_keys: frozenset[str]
    visitor_seasons: BoundSeasons | None
    dated_events: BoundEvents | None
    home_zone: tuple[HomeZoneCount, ...]
    public_cache: VerifiedPublicCache | None
    nationality_groups: tuple[str, ...] | None
    arrivals_chain: SourceChain | None
    cell_weights: tuple[CellWeight, ...]


@dataclass(frozen=True)
class MovementRequest:
    """The ready request beside the exact immutable results of its producers."""

    request: PresenceRequest
    pull: CellPull
    visitors: VisitorLevels


@dataclass(frozen=True)
class _Ready:
    hotels: SourceChain
    occupancy: SourceChain
    mapping: GroupTable
    visitor_seasons: BoundSeasons
    dated_events: BoundEvents
    public_cache: VerifiedPublicCache


def movement_request(
    *,
    refused_keys: frozenset[str] = S1_UNWRITTEN,
    **parts: Unpack[MovementParts],
) -> MovementRequest:
    """Read places once and hand those same rows to both tested producers."""
    if parts.keys() != MovementParts.__required_keys__:
        raise MobilityRefusal("input_shape")
    _refuse_handed(parts["stocks"], parts["calibration"], parts["cell_weights"])
    ready = _Ready(
        _required(parts["hotels"]),
        _required(parts["occupancy"]),
        _required(parts["mapping"]),
        _required(parts["visitor_seasons"]),
        _required(parts["dated_events"]),
        _required(parts["public_cache"]),
    )
    places = read_places(parts["places_path"])
    levels = visitor_levels_from_rows(
        ready.hotels,
        ready.occupancy,
        parts["manifest_path"],
        parts["frame"],
        places,
        parts["reviewed_categories"],
        parts["lodging_categories"],
        refused_keys=refused_keys,
        carry=parts["carry"],
        venue_keys=parts["venue_keys"],
    )
    filled = _stocks_with_visitors(
        parts["stocks"], parts["frame"], levels.zone_visitors
    )
    pull = cell_pull(
        frame=parts["frame"],
        stocks=filled,
        homes=parts["homes"],
        jobs=parts["jobs"],
        jobs_without_cell=parts["jobs_without_cell"],
        places=places,
        mapping=ready.mapping,
        manifest=parts["manifest_path"],
        sweep_points=parts["sweep_points"],
    )
    weights = (*pull.cell_weights, *levels.cell_weights)
    once(tuple((row.zone, row.cell, row.kind) for row in weights))
    request = _presence_request(parts, ready, filled, pull, weights)
    return MovementRequest(request, pull, levels)


def _presence_request(
    parts: MovementParts,
    ready: _Ready,
    filled: tuple[ZoneStock, ...],
    pull: CellPull,
    weights: tuple[CellWeight, ...],
) -> PresenceRequest:
    return PresenceRequest(
        rules_path=parts["rules_path"],
        gate_record=parts["gate_record"],
        manifest_path=parts["manifest_path"],
        events_path=parts["events_path"],
        frame=parts["frame"],
        stocks=filled,
        labour=parts["labour"],
        costs=parts["costs"],
        calibration=replace(parts["calibration"], attraction=pull.attraction),
        nationality=parts["nationality"],
        age_chain=parts["age_chain"],
        events=parts["events"],
        metadata=parts["metadata"],
        cell_weights=weights,
        nationality_groups=parts["nationality_groups"],
        arrivals_chain=parts["arrivals_chain"],
        visitor_seasons=ready.visitor_seasons,
        dated_events=ready.dated_events,
        home_zone=parts["home_zone"],
        public_cache=ready.public_cache,
    )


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
