"""Aggregate half-hour presence. No individual agent is simulated."""

from __future__ import annotations

from collections import defaultdict
from decimal import Context, Decimal, getcontext

from eii_custodian.mobility.events import relocate
from eii_custodian.mobility.inputs import (
    CheckedInputs,
    GroupFlow,
    admit_inputs,
    cell_shares,
    group_count,
)
from eii_custodian.mobility.models import (
    ACTIVITY_SEGMENTS,
    EXACT,
    EXEMPT_CATEGORIES,
    GRAVITY_TOLERANCE,
    HALF_HOURS,
    NON_EXEMPT_CATEGORIES,
    OFFICE_DAYS,
    OUTDOOR_BAN_END,
    OUTDOOR_BAN_START,
    RAMADAN_WORK_MINUTES,
    RESIDENT_ACTIVITIES,
    SHIFT_DAYS,
    SLOT_MINUTES,
    WORKER_ACTIVITIES,
    FlowCount,
    HalfHourPresence,
    LabourPlacement,
    MobilityRefusal,
    PresenceCount,
    Schedule,
    SituationValue,
    SplitCount,
    TripStart,
)

SlotKey = tuple[str, str, int, str, int, str]
# day, season, slot, activity, cell, home_zone


def hourly_presence_mean(first: Decimal, second: Decimal) -> Decimal:
    """Arithmetic mean of the two half-hour presence values. Never a sum."""
    if first < 0 or second < 0:
        raise MobilityRefusal("negative_count")
    return (first + second) / 2


def situation_mean(hours: tuple[Decimal, ...]) -> Decimal:
    """Arithmetic mean of the hourly values in one dial window. Never a sum."""
    if not hours:
        raise MobilityRefusal("situation")
    if any(hour < 0 for hour in hours):
        raise MobilityRefusal("negative_count")
    return sum(hours, Decimal(0)) / Decimal(len(hours))


def hourly_trip_sum(first: Decimal, second: Decimal) -> Decimal:
    """Sum of the person trips that start in the two half-hour slots."""
    if first < 0 or second < 0:
        raise MobilityRefusal("negative_count")
    return first + second


def outdoor_work_place(season: str, slot: int, work_place: str, home_place: str) -> str:
    """Summer outdoor-work ban places the worker at accommodation."""
    if season == "summer" and _in_window(slot, OUTDOOR_BAN_START, OUTDOOR_BAN_END):
        return home_place
    return work_place


def friday_closure_weight(
    category: str, day: str, slot: int, weight: Decimal, schedule: Schedule
) -> Decimal:
    """Zero attraction for non-exempt categories during the Friday closure."""
    if day != "friday" or category in EXEMPT_CATEGORIES:
        return weight
    if category not in NON_EXEMPT_CATEGORIES:
        raise MobilityRefusal("unknown_enum")
    start = schedule.friday_prayer_start
    if _in_window(slot, start, start + schedule.friday_closure_minutes):
        return Decimal(0)
    return weight


def require_probability(parts: tuple[Decimal, ...]) -> None:
    """Refuse a schedule that is negative or does not sum to one."""
    if not parts or any(part < 0 for part in parts) or sum(parts, Decimal(0)) != 1:
        raise MobilityRefusal("invalid_probability")


def gravity(
    origins: dict[str, Decimal],
    destinations: dict[str, Decimal],
    cost: dict[tuple[str, str], Decimal],
    beta: Decimal,
) -> dict[tuple[str, str], Decimal]:
    """Doubly constrained gravity. Labour placements never enter these margins."""
    origin_zones = sorted(zone for zone, count in origins.items() if count > 0)
    destination_zones = sorted(
        zone for zone, count in destinations.items() if count > 0
    )
    if not origin_zones and not destination_zones:
        return {}
    total_origin = sum((origins[zone] for zone in origin_zones), Decimal(0))
    total_destination = sum(
        (destinations[zone] for zone in destination_zones), Decimal(0)
    )
    if total_origin != total_destination:
        raise MobilityRefusal("impossible_margin")
    base: dict[tuple[str, str], Decimal] = {}
    for origin in origin_zones:
        for destination in destination_zones:
            minutes = cost.get((origin, destination))
            if minutes is None:
                raise MobilityRefusal("missing_cost")
            base[(origin, destination)] = (-beta * minutes).exp()
    balancing = {zone: Decimal(1) for zone in destination_zones}
    flows: dict[tuple[str, str], Decimal] = {}
    for _ in range(40):
        attraction: dict[str, Decimal] = {}
        for origin in origin_zones:
            denominator = sum(
                (
                    balancing[destination]
                    * destinations[destination]
                    * base[(origin, destination)]
                    for destination in destination_zones
                ),
                Decimal(0),
            )
            if denominator == 0:
                raise MobilityRefusal("impossible_margin")
            attraction[origin] = Decimal(1) / denominator
        for destination in destination_zones:
            denominator = sum(
                (
                    attraction[origin] * origins[origin] * base[(origin, destination)]
                    for origin in origin_zones
                ),
                Decimal(0),
            )
            if denominator == 0:
                raise MobilityRefusal("impossible_margin")
            balancing[destination] = Decimal(1) / denominator
        flows = {
            (origin, destination): (
                attraction[origin]
                * origins[origin]
                * balancing[destination]
                * destinations[destination]
                * base[(origin, destination)]
            )
            for origin in origin_zones
            for destination in destination_zones
        }
        if _margins_ok(flows, origins, destinations, origin_zones, destination_zones):
            return flows
    raise MobilityRefusal("impossible_margin")


def _margins_ok(
    flows: dict[tuple[str, str], Decimal],
    origins: dict[str, Decimal],
    destinations: dict[str, Decimal],
    origin_zones: list[str],
    destination_zones: list[str],
) -> bool:
    for origin in origin_zones:
        got = sum((flows[(origin, zone)] for zone in destination_zones), Decimal(0))
        if abs(got - origins[origin]) > GRAVITY_TOLERANCE * origins[origin]:
            return False
    for destination in destination_zones:
        got = sum((flows[(zone, destination)] for zone in origin_zones), Decimal(0))
        if (
            abs(got - destinations[destination])
            > GRAVITY_TOLERANCE * destinations[destination]
        ):
            return False
    return True


def _in_window(slot: int, start: int, end: int) -> bool:
    begin = slot * SLOT_MINUTES
    return start <= begin < end


def work_window(
    activity: str, day: str, season: str, schedule: Schedule
) -> tuple[int, int] | None:
    """Clock window for one activity. Shift workers also work Saturday."""
    if activity == "office_worker" or activity == "student":
        if day not in OFFICE_DAYS:
            return None
        if activity == "student":
            return schedule.school_start, schedule.school_end
        if season == "ramadan":
            return schedule.morning_start, schedule.morning_start + RAMADAN_WORK_MINUTES
        return schedule.morning_start, schedule.afternoon_start
    if activity in {"shift_worker", "outdoor_worker"}:
        if day not in SHIFT_DAYS:
            return None
        if season == "ramadan":
            return schedule.morning_start, schedule.morning_start + RAMADAN_WORK_MINUTES
        return schedule.morning_start, schedule.afternoon_start
    if activity in RESIDENT_ACTIVITIES or activity == "visitor":
        return None
    raise MobilityRefusal("unknown_enum")


def schedule_state(
    activity: str, day: str, season: str, slot: int, schedule: Schedule
) -> str:
    """Home, work or travel. Discretionary is applied by the evening fraction."""
    window = work_window(activity, day, season, schedule)
    if window is not None and _in_window(slot, window[0], window[1]):
        if activity == "outdoor_worker":
            place = outdoor_work_place(season, slot, "work", "home")
            return place
        return "work"
    if window is not None and _in_window(slot, window[0] - SLOT_MINUTES, window[0]):
        return "travel"
    return "home"


def discretionary_fraction(
    activity: str,
    day: str,
    season: str,
    inputs: CheckedInputs,
    *,
    apply_national: bool,
) -> Decimal:
    """Share of the group on a discretionary trip during one evening slot."""
    rate = inputs.trip_rates[activity]
    factor = Decimal(1)
    if day == "friday":
        factor *= inputs.calibration.friday_factor
    elif day == "saturday":
        factor *= inputs.calibration.saturday_factor
    if season == "summer":
        factor *= inputs.calibration.summer_discretionary_proxy
    if season == "ramadan":
        factor *= inputs.calibration.ramadan_evening_factor
    if apply_national:
        multiplier = inputs.calibration.national_day_trip_factor
        if multiplier is None:
            raise MobilityRefusal("event_numeric_unwritten")
        factor *= multiplier
    if rate < 0 or factor < 0:
        raise MobilityRefusal("invalid_probability")
    slots = Decimal(
        (inputs.schedule.late_start - inputs.schedule.evening_start) // SLOT_MINUTES
    )
    share = rate * factor / slots
    if share > 1:
        return Decimal(1)
    return share


def build_presence(request: object) -> CubeResult:
    """Build hourly presence from typed aggregates. Rules are admitted first."""
    inputs = admit_inputs(request)
    flows = _group_flows(inputs)
    presence, trips, computed = _half_hours(inputs, flows)
    presence = relocate(inputs, presence, flows)
    return _project(inputs, presence, trips, computed)


def placements_in_order(inputs: CheckedInputs) -> tuple[LabourPlacement, ...]:
    """The labour placements by home zone, job zone and activity.

    The gate admits each such key once, so this order has one answer, and the
    order of the handed rows changes no sum of their people.
    """
    return tuple(
        sorted(
            inputs.labour,
            key=lambda row: (row.home_zone, row.job_zone, row.activity),
        )
    )


def _group_flows(inputs: CheckedInputs) -> tuple[GroupFlow, ...]:
    grouped: list[GroupFlow] = []
    for activity, origin_name, job_name in (
        ("office_worker", "family_office", "jobs_office"),
        ("shift_worker", "family_shift", "jobs_shift"),
        ("outdoor_worker", "family_outdoor", "jobs_outdoor"),
    ):
        origins = {stock.zone: getattr(stock, origin_name) for stock in inputs.stocks}
        destinations = {stock.zone: getattr(stock, job_name) for stock in inputs.stocks}
        for (home, job), count in sorted(
            gravity(
                origins, destinations, inputs.costs, inputs.calibration.work_beta
            ).items()
        ):
            if count == 0:
                continue
            grouped.append(GroupFlow(activity, home, job, count, True))
    for placement in placements_in_order(inputs):
        grouped.append(
            GroupFlow(
                placement.activity,
                placement.home_zone,
                placement.job_zone,
                placement.count,
                False,
            )
        )
    for stock in inputs.stocks:
        if stock.family_not_working:
            grouped.append(
                GroupFlow(
                    "resident_not_working",
                    stock.zone,
                    stock.zone,
                    stock.family_not_working,
                    True,
                )
            )
        if stock.family_student:
            grouped.append(
                GroupFlow("student", stock.zone, stock.zone, stock.family_student, True)
            )
        if stock.visitors:
            grouped.append(
                GroupFlow("visitor", stock.zone, stock.zone, stock.visitors, False)
            )
    return tuple(grouped)


def activities_without_people(inputs: CheckedInputs) -> frozenset[str]:
    """Activities the admitted stocks and placements give no people in any zone.

    The decision reads those inputs only. It does not read a generated flow
    list and it does not call ``_group_flows``.
    """
    populated: set[str] = set()
    for stock in inputs.stocks:
        if stock.family_office > 0:
            populated.add("office_worker")
        if stock.family_shift > 0:
            populated.add("shift_worker")
        if stock.family_outdoor > 0:
            populated.add("outdoor_worker")
        if stock.labour_outdoor_home > 0:
            populated.add("outdoor_worker")
        if stock.family_not_working > 0:
            populated.add("resident_not_working")
        if stock.family_student > 0:
            populated.add("student")
        if stock.visitors > 0:
            populated.add("visitor")
    for placement in inputs.labour:
        if placement.count > 0:
            populated.add(placement.activity)
    return frozenset(
        activity for activity in ACTIVITY_SEGMENTS if activity not in populated
    )


def _half_hours(
    inputs: CheckedInputs, flows: tuple[GroupFlow, ...]
) -> tuple[dict[SlotKey, Decimal], list[TripStart], set[tuple[str, str, int, str]]]:
    """Place every profile. Only an activity with no admitted people is a zero."""
    presence: dict[SlotKey, Decimal] = defaultdict(Decimal)
    trips: list[TripStart] = []
    computed: set[tuple[str, str, int, str]] = set()
    empty = activities_without_people(inputs)
    for day, season in inputs.profiles:
        schedule_day = inputs.schedule_day(day)
        for flow in flows:
            count = group_count(inputs, flow, season)
            for slot in range(HALF_HOURS):
                state = schedule_state(
                    flow.activity, schedule_day, season, slot, inputs.schedule
                )
                placed = _place(
                    inputs,
                    presence,
                    trips,
                    flow,
                    count,
                    day,
                    season,
                    slot,
                    state,
                    schedule_day,
                    day == "national_day",
                )
                if placed:
                    computed.add((day, season, slot, flow.activity))
        for activity in empty:
            for slot in range(HALF_HOURS):
                computed.add((day, season, slot, activity))
    return presence, trips, computed


def _placement_context(inputs: CheckedInputs, flow: GroupFlow, season: str) -> Context:
    """Keep the full scaled stock through the final cell's remainder.

    Ratios use the usual precision. Only a scaled visitor flow needs wider
    sums and differences, so a unit factor preserves the original placement.
    """
    if flow.activity == "visitor" and inputs.visitor_seasons[season] != 1:
        return EXACT
    return getcontext()


def _place(
    inputs: CheckedInputs,
    presence: dict[SlotKey, Decimal],
    trips: list[TripStart],
    flow: GroupFlow,
    count: Decimal,
    day: str,
    season: str,
    slot: int,
    state: str,
    schedule_day: str,
    apply_national: bool,
) -> bool:
    """Place one half-hour. True only after that placement has finished."""
    home_kind = "lodging" if flow.activity == "visitor" else "residence"
    if state == "work":
        _spread_add(
            inputs, presence, flow, count, day, season, slot, "workplace", flow.job_zone
        )
        return True
    if state == "travel":
        _spread_add(
            inputs, presence, flow, count, day, season, slot, home_kind, flow.home_zone
        )
        if flow.activity in WORKER_ACTIVITIES and count:
            trips.append(
                TripStart(
                    inputs.flow_of(flow.home_zone),
                    inputs.flow_of(flow.job_zone),
                    day,
                    season,
                    slot,
                    count,
                    visitor=False,
                    origin_zone=flow.home_zone,
                )
            )
        return True
    if _in_window(slot, inputs.schedule.evening_start, inputs.schedule.late_start):
        fraction = discretionary_fraction(
            flow.activity, schedule_day, season, inputs, apply_national=apply_national
        )
        context = _placement_context(inputs, flow, season)
        leaving = context.multiply(count, fraction)
        staying = context.subtract(count, leaving)
        _spread_add(
            inputs,
            presence,
            flow,
            staying,
            day,
            season,
            slot,
            home_kind,
            flow.home_zone,
        )
        _send_discretionary(
            inputs, presence, trips, flow, leaving, day, season, slot, schedule_day
        )
        return True
    _spread_add(
        inputs, presence, flow, count, day, season, slot, home_kind, flow.home_zone
    )
    return True


def _spread_add(
    inputs: CheckedInputs,
    presence: dict[SlotKey, Decimal],
    flow: GroupFlow,
    count: Decimal,
    day: str,
    season: str,
    slot: int,
    kind: str,
    zone: str,
) -> None:
    context = _placement_context(inputs, flow, season)
    for cell, share in inputs.spread(zone, kind, count, context=context):
        key = (day, season, slot, flow.activity, cell, flow.home_zone)
        _add(presence, key, share, context)


def _send_discretionary(
    inputs: CheckedInputs,
    presence: dict[SlotKey, Decimal],
    trips: list[TripStart],
    flow: GroupFlow,
    count: Decimal,
    day: str,
    season: str,
    slot: int,
    schedule_day: str,
) -> None:
    if count == 0:
        return
    weights = _attractions(inputs, flow.home_zone, slot, schedule_day)
    total = sum(weights.values(), Decimal(0))
    if total == 0:
        kind = "lodging" if flow.activity == "visitor" else "residence"
        _spread_add(
            inputs, presence, flow, count, day, season, slot, kind, flow.home_zone
        )
        return
    context = _placement_context(inputs, flow, season)
    items = tuple(sorted(weights.items()))
    for cell, share in cell_shares(items, total, count, context):
        key = (day, season, slot, flow.activity, cell, flow.home_zone)
        _add(presence, key, share, context)
        zone = inputs.zone_of(cell)
        trips.append(
            TripStart(
                inputs.flow_of(flow.home_zone),
                inputs.flow_of(zone),
                day,
                season,
                slot,
                share,
                visitor=flow.activity == "visitor",
                origin_zone=flow.home_zone,
            )
        )


def _attractions(
    inputs: CheckedInputs, home_zone: str, slot: int, day: str
) -> dict[int, Decimal]:
    hour = slot // 2
    weights: dict[int, Decimal] = {}
    for cell in sorted(inputs.attraction):
        categories = inputs.attraction[cell]
        zone = inputs.zone_of(cell)
        minutes = inputs.costs.get((home_zone, zone))
        if minutes is None:
            raise MobilityRefusal("missing_cost")
        decay = (-inputs.calibration.discretionary_beta * minutes).exp()
        attraction = Decimal(0)
        # A cell holds each category once, so the sorted order has one answer.
        for category, level in sorted(categories):
            shape = inputs.shapes.get((category, day, hour))
            if shape is None:
                raise MobilityRefusal("missing_shape")
            attraction += friday_closure_weight(
                category, day, slot, level * shape, inputs.schedule
            )
        weights[cell] = attraction * decay
    return weights


def _add(
    presence: dict[SlotKey, Decimal], key: SlotKey, count: Decimal, context: Context
) -> None:
    if count == 0:
        return
    presence[key] = context.add(presence[key], count)


class CubeResult:
    """Hourly aggregate presence, internal event grid and situation means."""

    def __init__(self) -> None:
        self.presence: tuple[PresenceCount, ...] = ()
        self.flows: tuple[FlowCount, ...] = ()
        self.presence_splits: tuple[SplitCount, ...] = ()
        self.flow_splits: tuple[SplitCount, ...] = ()
        self.situations: tuple[SituationValue, ...] = ()
        self.event_grid: dict[tuple[str, str, int], Decimal] = {}
        self.withheld_presence_rows = 0
        self.withheld_flow_rows = 0
        self.movement_base_a = ""
        self.movement_base_b = ""
        self.parameter_set = ""
        self.minimum = 0
        self.split_rule = ""
        self.half_hours: tuple[HalfHourPresence, ...] = ()
        self.dropped_zones: tuple[str, ...] = ()
        from eii_custodian.mobility.dated import EMPTY_EVENTS

        self.dated_events = EMPTY_EVENTS


def _project(
    inputs: CheckedInputs,
    presence: dict[SlotKey, Decimal],
    trips: list[TripStart],
    computed: set[tuple[str, str, int, str]],
) -> CubeResult:
    """Roll activity patterns up, average hours, then draw panel devices."""
    from eii_custodian.mobility.feed import project_hourly

    return project_hourly(inputs, presence, trips, computed)
