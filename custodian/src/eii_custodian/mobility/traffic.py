"""Build-only vehicle conversion and the S4 congestion plausibility diagnostic.

No feed row or result here is released. C25 continues to read released flows only.
Person-trip split tables never enter this conversion.
"""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from eii_custodian.assignment_spike.assign import volumes
from eii_custodian.assignment_spike.delay import link_speed
from eii_custodian.assignment_spike.inputs import Flow, Link, NoPathError, Roads
from eii_custodian.assignment_spike.params import Parameters
from eii_custodian.mobility.models import FEED_DAYS, FlowCount, MobilityRefusal

PERSON_UNIT = "person trips per hour"
VEHICLE_UNIT = "vehicle trips per hour"
CONVERSION_UNIT = "vehicle trips per person trip"
# Document 05 section 16: absolute difference of dimensionless distance ratios.
CONGESTION_TOLERANCE = Fraction(1, 10)


@dataclass(frozen=True)
class VehicleConversion:
    """Caller-supplied ratio; `vehicle_ratio` makes the assumed one (decision 0333)."""

    ratio: Fraction  # {vehicle-trip/person-trip}
    unit: str = CONVERSION_UNIT


@dataclass(frozen=True, repr=False)
class VehicleTrips:
    """Aggregate expected vehicle trips; Fraction avoids implicit count rounding.

    Its text form holds no cell and no estimate.
    """

    rows: tuple[Flow, ...]
    conversion: VehicleConversion
    unit: str = VEHICLE_UNIT


@dataclass(frozen=True, repr=False)
class CongestionCheck:
    """Build diagnostic only. This comparison never establishes a hold-out claim.

    Its text form holds no cell, no estimate and no ratio.
    """

    vehicle_trips: VehicleTrips
    simulated_ratio: Fraction  # {km/km} = {1}
    published_ratio: Fraction  # {km/km} = {1}


def _validate_vehicle_row(row: Flow) -> None:
    """Check counts and clock enums at both aggregate vehicle-trip entry points."""
    if type(row.estimate) is not Fraction or row.estimate < 0:
        raise MobilityRefusal("negative_count")
    if (
        type(row.hour) is not int
        or not 0 <= row.hour < 24
        or row.day_type not in FEED_DAYS
        or type(row.summer) is not bool
    ):
        raise MobilityRefusal("unknown_enum")


def _require_traffic_schema(
    trips: VehicleTrips, roads: Roads, parameters: Parameters
) -> None:
    """Refuse missing assignment inputs before any graph or class lookup."""
    if type(roads) is not Roads or type(parameters) is not Parameters:
        raise MobilityRefusal("schema_missing")
    if (
        type(roads.links) is not tuple
        or type(roads.units) is not dict
        or type(parameters.speeds) is not dict
        or type(parameters.capacities) is not dict
        or type(parameters.speed_floor_kph) is not Fraction
        or parameters.speed_floor_kph <= 0
        or type(parameters.alpha) is not Fraction
        or parameters.alpha <= 0
        or type(parameters.beta) is not int
        or parameters.beta <= 0
    ):
        raise MobilityRefusal("schema_missing")
    if any(
        type(row.origin) is not str
        or type(row.destination) is not str
        or row.origin not in roads.units
        or row.destination not in roads.units
        for row in trips.rows
    ):
        raise MobilityRefusal("schema_missing")
    if any(
        type(link) is not Link
        or type(link.road_class) is not str
        or type(link.id) is not str
        or type(link.length_m) is not Fraction
        or link.length_m <= 0
        or link.road_class not in parameters.speeds
        or type(parameters.speeds[link.road_class]) is not Fraction
        or parameters.speeds[link.road_class] <= 0
        or (
            link.road_class in {"motorway", "primary"}
            and (
                link.road_class not in parameters.capacities
                or type(parameters.capacities[link.road_class]) is not Fraction
                or parameters.capacities[link.road_class] <= 0
            )
        )
        for link in roads.links
    ):
        raise MobilityRefusal("schema_missing")


def convert_vehicle_trips(
    people: tuple[FlowCount, ...],
    conversion: VehicleConversion | None,
    *,
    unit: str = PERSON_UNIT,
) -> VehicleTrips:
    """Convert expanded aggregate hourly person trips, leaving the input unchanged."""
    if type(conversion) is not VehicleConversion:
        raise MobilityRefusal("vehicle_conversion_missing")
    if (
        conversion.unit != CONVERSION_UNIT
        or type(conversion.ratio) is not Fraction
        or not 0 < conversion.ratio <= 1
    ):
        raise MobilityRefusal("invalid_probability")
    if (
        unit != PERSON_UNIT
        or type(people) is not tuple
        or any(type(row) is not FlowCount for row in people)
    ):
        raise MobilityRefusal("flow_unit_not_vehicle_trips")
    rows: list[Flow] = []
    seen: set[tuple[int, int, str, bool, int]] = set()
    for row in people:
        if (
            type(row.expanded) is not Decimal
            or type(row.origin_cell) is not int
            or type(row.destination_cell) is not int
        ):
            raise MobilityRefusal("schema_missing")
        if not row.expanded.is_finite() or row.expanded < 0:
            raise MobilityRefusal("negative_count")
        # {person-trip/hour} * {vehicle-trip/person-trip} = {vehicle-trip/hour}.
        vehicle = Flow(
            str(row.origin_cell),
            str(row.destination_cell),
            row.day_type,
            row.hour,
            row.summer,
            Fraction(row.expanded) * conversion.ratio,
        )
        _validate_vehicle_row(vehicle)
        key = (
            row.origin_cell,
            row.destination_cell,
            row.day_type,
            row.summer,
            row.hour,
        )
        if key in seen:
            raise MobilityRefusal("duplicate_key")
        seen.add(key)
        rows.append(vehicle)
    return VehicleTrips(tuple(rows), conversion)


def require_congestion_plausibility(
    trips: VehicleTrips,
    roads: Roads,
    parameters: Parameters,
    published_ratio: Fraction | None,
) -> CongestionCheck:
    """Compare slowest/fastest weekday 15-minute distances, inclusively within 0.10.

    Mean speed is total length over total travel time on motorway/primary links.
    All 24 regular weekday hours enter, including unloaded free-flow hours.
    No calibration to the reference, mutable tolerance or skip switch exists.
    """
    if (
        type(trips) is not VehicleTrips
        or trips.unit != VEHICLE_UNIT
        or type(trips.rows) is not tuple
        or any(type(row) is not Flow for row in trips.rows)
    ):
        raise MobilityRefusal("flow_unit_not_vehicle_trips")
    if (
        type(trips.conversion) is not VehicleConversion
        or trips.conversion.unit != CONVERSION_UNIT
        or type(trips.conversion.ratio) is not Fraction
        or not 0 < trips.conversion.ratio <= 1
    ):
        raise MobilityRefusal("flow_unit_not_vehicle_trips")
    for row in trips.rows:
        _validate_vehicle_row(row)
    _require_traffic_schema(trips, roads, parameters)
    if (
        type(published_ratio) is not Fraction
        or not 0 < published_ratio <= 1
        or not trips.rows
    ):
        raise MobilityRefusal("congestion_plausibility")
    try:
        assigned = volumes(roads, trips.rows, parameters)
    except NoPathError:
        raise MobilityRefusal("congestion_plausibility") from None
    links = tuple(
        link for link in roads.links if link.road_class in {"motorway", "primary"}
    )
    length = sum((link.length_m for link in links), Fraction(0))  # {m}
    if length <= 0 or not any(
        row.day_type == "weekday" and not row.summer for row in trips.rows
    ):
        raise MobilityRefusal("congestion_plausibility")
    distances: list[Fraction] = []
    for hour in range(24):
        travel_time = Fraction(0)  # {hour}
        for link in links:
            volume = assigned.get((link.id, "weekday", hour, False), Fraction(0))
            speed = link_speed(volume, link.road_class, parameters)  # {km/hour}
            travel_time += link.length_m / (1000 * speed)  # {m}/{m/hour} = {hour}
        mean_speed = length / (1000 * travel_time)  # {km/hour}
        distances.append(mean_speed / 4)  # {km}, 15 minutes = 1/4 hour
    simulated = min(distances) / max(distances)  # {1}
    if abs(simulated - published_ratio) > CONGESTION_TOLERANCE:
        raise MobilityRefusal("congestion_plausibility")
    return CongestionCheck(trips, simulated, published_ratio)


def build_traffic_flows(
    request: object,
    conversion: VehicleConversion | None,
    roads: Roads,
    parameters: Parameters,
    published_ratio: Fraction | None,
) -> CongestionCheck:
    """Generate person flows and splits, convert counts, then require the check.

    The scorecard seam has no branch that returns unchecked vehicle flows.
    Production release assembly and the S4 gate remain with S4-T05.
    """
    from eii_custodian.mobility.cube import build_presence

    people = build_presence(request)
    converted = convert_vehicle_trips(people.flows, conversion)
    return require_congestion_plausibility(
        converted, roads, parameters, published_ratio
    )
