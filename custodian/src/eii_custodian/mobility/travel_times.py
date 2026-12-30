"""Population-weighted free-flow drive times for document 05 sections 12.3 and 12.4."""

import re
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal, DecimalException, localcontext
from fractions import Fraction
from importlib import import_module

from eii_custodian.mobility.door import once, typed_rows
from eii_custodian.mobility.models import (
    COUNT_LIMIT,
    EXACT,
    MobilityRefusal,
    TravelCost,
)
from eii_custodian.publicdata.fetch.page_identity import digest
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.places.area_files import ENGINE_PIN, canonical_bytes

_MINUTE = Decimal("0.000001")
_SECONDS_PER_MINUTE = 60


class _Opaque:
    """Neither input values nor object addresses belong in diagnostics."""

    __slots__ = ()

    def __repr__(self) -> str:
        return f"{type(self).__name__}()"


@dataclass(frozen=True, slots=True, repr=False)
class PopulationCell(_Opaque):
    """One aggregate point of the supplied frame, in Qatar National Grid metres."""

    cell: int
    zone: str
    x_m: Decimal
    y_m: Decimal
    people: Decimal


@dataclass(frozen=True, slots=True, repr=False)
class ZoneCentre(_Opaque):
    zone: str
    x_m: Fraction
    y_m: Fraction
    lon: float
    lat: float
    unweighted: bool


@dataclass(frozen=True, slots=True, repr=False)
class RoutingSource(_Opaque):
    engine: str
    version: str
    road_sha256: str
    profile: str
    population_sha256: str


@dataclass(frozen=True, slots=True, repr=False)
class MatrixAnswer(_Opaque):
    """The adapter states the time unit separately from the engine's distance unit."""

    time_unit: str
    payload: object


@dataclass(frozen=True, slots=True, repr=False)
class TravelTimes(_Opaque):
    centres: tuple[ZoneCentre, ...]
    unweighted_zones: tuple[str, ...]
    costs: tuple[TravelCost, ...]
    source: RoutingSource
    sha256: str


type Matrix = Callable[[dict[str, object]], object]
type _Point = tuple[Fraction, Fraction, bool]


def _mean(group: list[PopulationCell]) -> _Point:
    """Sum metre-person products exactly, using equal weights only at zero stock."""
    weights = [Fraction(c.people) for c in group]
    unweighted = not any(weights)
    if unweighted:
        weights = [Fraction(1)] * len(group)
    total = sum(weights, Fraction())
    x = y = Fraction()
    for cell, weight in zip(group, weights, strict=True):
        x += Fraction(cell.x_m) * weight
        y += Fraction(cell.y_m) * weight
    return x / total, y / total, unweighted


def _project(names: list[str], points: list[_Point]) -> tuple[ZoneCentre, ...]:
    """Convert only the finished means from national grid metres to lon/lat degrees."""
    try:
        lon, lat = import_module("rasterio.warp").transform(
            "EPSG:2932",
            "EPSG:4326",
            [float(x) for x, _, _ in points],
            [float(y) for _, y, _ in points],
        )
        centres = tuple(
            ZoneCentre(zone, x, y, lng, lat_deg, unweighted)
            for zone, (x, y, unweighted), lng, lat_deg in zip(
                names, points, lon, lat, strict=True
            )
        )
        if all(-180 <= c.lon <= 180 and -90 <= c.lat <= 90 for c in centres):
            return centres
    except Exception:
        # A projection diagnostic may contain the supplied points.
        pass
    raise MobilityRefusal("centre_projection")


def zone_centres(cells: tuple[PopulationCell, ...]) -> tuple[ZoneCentre, ...]:
    """One centre per frame zone, including zones used only as destinations."""
    cells = typed_rows(cells, PopulationCell)
    if not cells:
        raise MobilityRefusal("missing_cells")
    once(tuple(c.cell for c in cells))
    groups: dict[str, list[PopulationCell]] = defaultdict(list)
    for cell in cells:
        if cell.people < 0:
            raise MobilityRefusal("negative_count")
        groups[cell.zone].append(cell)
    names = sorted(groups)
    return _project(names, [_mean(groups[name]) for name in names])


def matrix_question(
    sources: tuple[ZoneCentre, ...], targets: tuple[ZoneCentre, ...]
) -> dict[str, object]:
    """Static car speeds only. No departure time, traffic layer or zone label."""
    return {
        "sources": [{"lon": c.lon, "lat": c.lat} for c in sources],
        "targets": [{"lon": c.lon, "lat": c.lat} for c in targets],
        "costing": "auto",
        "costing_options": {"auto": {"speed_types": []}},
        "units": "kilometers",
        "verbose": True,
    }


def within_zone_cost(zone: str, minutes: Decimal) -> TravelCost:
    """Keep the engine's measured diagonal, including a nonzero time."""
    return TravelCost(zone, zone, minutes)


def _ask(matrix: Matrix, question: dict[str, object]) -> object:
    try:
        return matrix(question)
    except Exception:
        # Never chain a routing diagnostic, even when it is itself a refusal.
        pass
    raise MobilityRefusal("matrix_engine")


def _minutes(value: object, unit: str) -> Decimal:
    if type(value) is float:
        value = Decimal(str(value))
    if type(value) is not int and type(value) is not Decimal:
        reason = "matrix_unreachable" if value is None else "matrix_time"
        raise MobilityRefusal(reason)
    amount = Decimal(value)
    if not amount.is_finite() or amount < 0:
        raise MobilityRefusal("matrix_time")
    try:
        with localcontext(EXACT) as context:
            # Preserve even a long decimal just to one side of a half-way point.
            context.prec = max(context.prec, len(amount.as_tuple().digits) + 2)
            minutes = amount / _SECONDS_PER_MINUTE if unit == "seconds" else amount
            rounded = minutes.quantize(_MINUTE, rounding=ROUND_HALF_EVEN)
        if rounded < COUNT_LIMIT:
            return rounded.copy_abs()  # canonical positive zero
    except DecimalException:
        pass
    raise MobilityRefusal("matrix_time")


def _read_row(
    row: object, i: int, origin: str, targets: tuple[ZoneCentre, ...], unit: str
) -> list[TravelCost]:
    if type(row) is not list or len(row) != len(targets):
        raise MobilityRefusal("matrix_columns")
    found: dict[int, TravelCost] = {}
    for entry in row:
        if type(entry) is not dict or "time" not in entry:
            reason = "matrix_unreachable" if entry is None else "matrix_entry"
            raise MobilityRefusal(reason)
        source, j = entry.get("from_index"), entry.get("to_index")
        if (
            type(source) is not int
            or source != i
            or type(j) is not int
            or not 0 <= j < len(targets)
        ):
            raise MobilityRefusal("matrix_pair")
        if j in found:
            raise MobilityRefusal("matrix_duplicate")
        if "distance" in entry and entry["distance"] is None:
            raise MobilityRefusal("matrix_unreachable")
        minutes = _minutes(entry["time"], unit)
        destination = targets[j].zone
        found[j] = (
            within_zone_cost(origin, minutes)
            if origin == destination
            else TravelCost(origin, destination, minutes)
        )
    return list(found.values())


def _read_block(
    answer: object, sources: tuple[ZoneCentre, ...], targets: tuple[ZoneCentre, ...]
) -> list[TravelCost]:
    if type(answer) is not MatrixAnswer:
        raise MobilityRefusal("matrix_answer")
    unit = answer.time_unit
    if type(unit) is not str or unit not in ("seconds", "minutes"):
        raise MobilityRefusal("matrix_unit")
    body = answer.payload
    if (
        type(body) is not dict
        or type(body.get("units")) is not str
        or body["units"] != "kilometers"
    ):
        raise MobilityRefusal("matrix_payload")
    rows = body.get("sources_to_targets")
    if type(rows) is not list or len(rows) != len(sources):
        raise MobilityRefusal("matrix_rows")
    costs = []
    for i, row in enumerate(rows):
        costs.extend(_read_row(row, i, sources[i].zone, targets, unit))
    return costs


def _identity(
    source: RoutingSource,
    cells: tuple[PopulationCell, ...],
    costs: tuple[TravelCost, ...],
) -> str:
    """Bind both supplied file identities and the actual ordered inputs and outputs."""
    return sha256_hex(
        canonical_bytes(
            {
                "method": "mobility.travel_times.v1",
                "engine": source.engine,
                "version": source.version,
                "road_sha256": source.road_sha256,
                "profile": source.profile,
                "population_sha256": source.population_sha256,
                "cells": [
                    (c.cell, c.zone, str(c.x_m), str(c.y_m), str(c.people))
                    for c in sorted(cells, key=lambda c: c.cell)
                ],
                "minutes": [
                    (c.origin_zone, c.destination_zone, str(c.minutes)) for c in costs
                ],
            }
        )
    )


def build_travel_times(
    cells: tuple[PopulationCell, ...],
    *,
    source: RoutingSource,
    block_size: int,
    matrix: Matrix,
) -> TravelTimes:
    """Ask every ordered block of the complete frame. Never fill a missing route."""
    typed_rows((source,), RoutingSource)
    if (
        source.engine != "pyvalhalla"
        or source.version != ENGINE_PIN
        or not digest(source.road_sha256)
        or not digest(source.population_sha256)
        or not re.fullmatch(r"auto-free-flow-v[1-9][0-9]*", source.profile)
    ):
        raise MobilityRefusal("routing_source")
    if type(block_size) is not int or block_size < 1:
        raise MobilityRefusal("matrix_block")
    centres = zone_centres(cells)
    blocks = [centres[i : i + block_size] for i in range(0, len(centres), block_size)]
    rows = []
    for sources in blocks:
        for targets in blocks:
            answer = _ask(matrix, matrix_question(sources, targets))
            rows.extend(_read_block(answer, sources, targets))
    costs = tuple(sorted(rows, key=lambda row: (row.origin_zone, row.destination_zone)))
    return TravelTimes(
        centres,
        tuple(c.zone for c in centres if c.unweighted),
        costs,
        source,
        _identity(source, cells, costs),
    )
