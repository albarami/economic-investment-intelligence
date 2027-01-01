"""Aggregate half-hour presence. No individual agent is simulated."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from decimal import Context, Decimal, getcontext, localcontext
from fractions import Fraction
from functools import cache
from typing import cast

from eii_custodian.mobility.events import relocate_counted
from eii_custodian.mobility.inputs import (
    CheckedInputs,
    GroupFlow,
    admit_inputs,
    cell_shares,
    group_count,
    home_zone_flow,
)
from eii_custodian.mobility.models import (
    ACTIVITY_SEGMENTS,
    EXACT,
    EXEMPT_CATEGORIES,
    GRAVITY_TOLERANCE,
    HALF_HOURS,
    NON_EXEMPT_CATEGORIES,
    OFFICE_DAYS,
    RESIDENT_ACTIVITIES,
    SHIFT_DAYS,
    SLOT_MINUTES,
    WORKER_ACTIVITIES,
    BoundShapes,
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
from eii_custodian.mobility.splits import allocate

SlotKey = tuple[str, str, int, str, int, str]
# day, season, slot, activity, cell, home_zone
# home zone, activity, and "gravity", "exact" or "home_bound"
PeopleKey = tuple[str, str, str]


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


def outdoor_work_place(
    season: str, slot: int, work_place: str, home_place: str, schedule: Schedule
) -> str:
    """Summer outdoor-work ban places the worker at accommodation."""
    if season == "summer" and _in_window(
        slot, schedule.outdoor_ban_start, schedule.outdoor_ban_end
    ):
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


def in_windows(slot: int, windows: tuple[tuple[int, int], ...]) -> bool:
    """Whether a half hour begins in one of the windows, in minutes."""
    return any(_in_window(slot, start, end) for start, end in windows)


def employer_bus_open(
    slot: int, windows: tuple[tuple[int, int], ...], *, returning: bool
) -> bool:
    """Section 12.5, S26. Out before the first window, back outside all of them."""
    if returning:
        return not in_windows(slot, windows)
    return slot * SLOT_MINUTES < windows[0][0]


@cache
def employer_bus_slots(
    windows: tuple[tuple[int, int], ...], work: tuple[int, int]
) -> tuple[int, int]:
    """The last half hour of the bus out and the first of the bus back.

    ``work`` is in minutes. A bus out runs in a whole half hour before work, a
    bus back in one that begins at or after its end. Work that begins with the
    day has no half hour before it: nobody sets out in it, by car or by bus.
    """
    start, end = work
    out = [
        slot
        for slot in range(start // SLOT_MINUTES)
        if employer_bus_open(slot, windows, returning=False)
    ]
    back = [
        slot
        for slot in range(-(-end // SLOT_MINUTES), HALF_HOURS)
        if employer_bus_open(slot, windows, returning=True)
    ]
    if (start > 0 and not out) or not back:
        raise MobilityRefusal("invalid_window")
    return out[-1] if out else -1, back[0]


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
            return (
                schedule.morning_start,
                schedule.morning_start + schedule.ramadan_work_minutes,
            )
        return schedule.morning_start, schedule.afternoon_start
    if activity in {"shift_worker", "outdoor_worker"}:
        if day not in SHIFT_DAYS:
            return None
        if season == "ramadan":
            return (
                schedule.morning_start,
                schedule.morning_start + schedule.ramadan_work_minutes,
            )
        return schedule.morning_start, schedule.afternoon_start
    if activity in RESIDENT_ACTIVITIES or activity == "visitor":
        return None
    raise MobilityRefusal("unknown_enum")


def schedule_state(
    activity: str,
    day: str,
    season: str,
    slot: int,
    schedule: Schedule,
    *,
    by_bus: bool = False,
) -> str:
    """Home, work or travel, before any free-time trip is placed.

    People who come ``by_bus`` wait at work: they arrive before it begins and
    stay until the bus may run. The outdoor ban holds for them as for others.
    """
    window = work_window(activity, day, season, schedule)
    if by_bus and window is not None:
        out, back = employer_bus_slots(schedule.large_vehicle_windows, window)
        window = (out + 1) * SLOT_MINUTES, back * SLOT_MINUTES
    if window is not None and _in_window(slot, window[0], window[1]):
        if activity == "outdoor_worker":
            place = outdoor_work_place(season, slot, "work", "home", schedule)
            return place
        return "work"
    if window is not None and _in_window(slot, window[0] - SLOT_MINUTES, window[0]):
        return "travel"
    return "home"


def discretionary_budget(
    activity: str,
    day: str,
    season: str,
    count: Decimal,
    inputs: CheckedInputs,
    *,
    apply_national: bool,
) -> Decimal:
    """Exact person trips per day. ``count`` already includes the season."""
    factors = [count, inputs.trip_rates[activity]]
    if day == "friday":
        factors.append(inputs.calibration.friday_factor)
    elif day == "saturday":
        factors.append(inputs.calibration.saturday_factor)
    if season == "summer":
        factors.append(inputs.calibration.summer_discretionary_proxy)
    if apply_national:
        multiplier = inputs.calibration.national_day_trip_factor
        if multiplier is None:
            raise MobilityRefusal("event_numeric_unwritten")
        factors.append(multiplier)
    if any(value < 0 for value in factors):
        raise MobilityRefusal("invalid_probability")
    with localcontext() as context:
        context.prec = sum(len(value.as_tuple().digits) for value in factors)
        budget = Decimal(1)
        for factor in factors:
            budget *= factor
        return budget


def _weather_shapes(binding: BoundShapes) -> dict[tuple[str, str, int], Fraction]:
    """SYN-87 once per park day type and profile; no Decimal conversion here."""
    from eii_custodian.mobility.hourly import weather_factors

    if binding.weather is None or binding.weather_constants is None:
        return {}
    weather = binding.weather
    weights = {
        (row.day_type, row.hour): row.weight
        for row in binding
        if row.category == "park"
    }
    moved: dict[tuple[str, str, int], Fraction] = {}
    for day in sorted({day for day, _ in weights}):
        shape = tuple(weights[day, hour] for hour in range(24))
        for season in ("regular", "summer"):
            factors = weather_factors(
                shape, weather.profiles.for_season(season), binding.weather_constants
            )
            if all(factor == 1 for factor in factors):
                continue
            for hour, (weight, factor) in enumerate(zip(shape, factors, strict=True)):
                moved[day, season, hour] = Fraction(weight) * factor
    return moved


def _discretionary_shape(
    inputs: CheckedInputs, category: str, day: str, season: str, hour: int
) -> Decimal | Fraction:
    """One shape lookup for timing and destination, before the Friday closure."""
    profile = "summer" if season == "summer" else "regular"
    if category == "park" and (day, profile, hour) in inputs.weather_shapes:
        return inputs.weather_shapes[day, profile, hour]
    shape = inputs.shapes.get((category, day, hour))
    if shape is None:
        raise MobilityRefusal("missing_shape")
    return shape


def _timing_attraction(
    inputs: CheckedInputs, day: str, slot: int, season: str = "regular"
) -> Fraction:
    """Group levels times hourly shapes, each group once, after closure."""
    total = Fraction(0)
    for row in sorted(inputs.calibration.category_levels, key=lambda row: row.category):
        shape = _discretionary_shape(inputs, row.category, day, season, slot // 2)
        level = friday_closure_weight(
            row.category, day, slot, row.level, inputs.schedule
        )
        total += Fraction(level) * Fraction(shape)
    return total


def _weather_ramadan_surplus(
    inputs: CheckedInputs,
    day: str,
    count: Decimal,
    budget: Decimal,
    weights: tuple[tuple[str, Fraction], ...],
    quantum: Decimal,
) -> tuple[tuple[str, Decimal], ...] | None:
    """Unheated evening surplus in person trips; None keeps the old path.

    Called inside the allocation's exact Decimal context. The surplus quantum
    includes every decimal place of the surplus, so allocate loses no rest.
    """
    unmoved = replace(inputs, weather_shapes={})
    regular_weights = tuple(
        (name, Fraction(count) * _timing_attraction(unmoved, day, int(name), "ramadan"))
        for name, _ in weights
    )
    if regular_weights == weights:
        return None
    evening = tuple(
        (name, weight)
        for name, weight in weights
        if _in_window(
            int(name), inputs.schedule.evening_start, inputs.schedule.late_start
        )
    )
    regular_evening = sum(
        (
            part
            for name, part in allocate(budget, regular_weights, quantum)
            if _in_window(
                int(name), inputs.schedule.evening_start, inputs.schedule.late_start
            )
        ),
        Decimal(0),
    )
    surplus = regular_evening * (inputs.calibration.ramadan_evening_factor - 1)
    if surplus == 0:
        return ()
    if not any(weight > 0 for _, weight in evening):
        raise MobilityRefusal("discretionary_no_eligible_slot")
    surplus_quantum = Decimal(1).scaleb(
        min(-2, cast("int", surplus.normalize().as_tuple().exponent))
    )
    return allocate(surplus, evening, surplus_quantum)


def discretionary_slots(
    activity: str,
    day: str,
    season: str,
    count: Decimal,
    inputs: CheckedInputs,
    *,
    apply_national: bool,
    closed: frozenset[int] = frozenset(),
    by_bus: bool = False,
) -> tuple[Decimal, ...]:
    """Allocate daily person trips to home slots, then add evening Ramadan trips.

    No trip starts in a ``closed`` slot; the other slots take its share.
    """
    budget = discretionary_budget(
        activity, day, season, count, inputs, apply_national=apply_national
    )
    factor = inputs.calibration.ramadan_evening_factor
    if factor < 1:
        raise MobilityRefusal("invalid_probability")
    if count == 0 or budget == 0:
        return (Decimal(0),) * HALF_HOURS
    weights = tuple(
        (str(slot), Fraction(count) * _timing_attraction(inputs, day, slot, season))
        for slot in range(HALF_HOURS)
        if slot not in closed
        and schedule_state(activity, day, season, slot, inputs.schedule, by_bus=by_bus)
        == "home"
    )
    if not any(weight > 0 for _, weight in weights):
        raise MobilityRefusal("discretionary_no_eligible_slot")
    parts = [Decimal(0)] * HALF_HOURS
    with localcontext(EXACT) as context:
        context.prec = max(
            EXACT.prec,
            len(budget.as_tuple().digits) + len(factor.as_tuple().digits) + 2,
        )
        quantum = Decimal(1).scaleb(
            min(-2, cast("int", budget.normalize().as_tuple().exponent))
        )
        additions = (
            _weather_ramadan_surplus(inputs, day, count, budget, weights, quantum)
            if season == "ramadan" and inputs.weather_shapes
            else None
        )
        for name, part in allocate(budget, weights, quantum):
            slot = int(name)
            if (
                season == "ramadan"
                and additions is None
                and _in_window(
                    slot, inputs.schedule.evening_start, inputs.schedule.late_start
                )
            ):
                part += part * (factor - 1)
            parts[slot] = part
        if additions is not None:
            for name, extra in additions:
                parts[int(name)] += extra
        if any(part > count for part in parts):
            raise MobilityRefusal("invalid_probability")
    return tuple(parts)


def build_presence(request: object) -> CubeResult:
    """Build hourly presence from typed aggregates. Rules are admitted first."""
    from eii_custodian.mobility.home_zone import require_hour_balance
    from eii_custodian.mobility.trips import all_trips

    inputs = admit_inputs(request)
    flows = _group_flows(inputs)
    _check_people(inputs, flows)
    presence, outward, computed = _half_hours(inputs, flows)
    presence, steps = relocate_counted(inputs, presence, flows)
    trips = all_trips(inputs, flows, outward, steps)
    result = _project(inputs, presence, trips, computed)
    require_hour_balance(inputs, flows, result.half_hours)
    total = sum(row.people for row in inputs.home_zone)
    if total:
        result.home_zone_people = total
    return result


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
    grouped.extend(home_zone_flow(row) for row in inputs.home_zone if row.people)
    return tuple(grouped)


def _admitted_people(inputs: CheckedInputs) -> dict[PeopleKey, Decimal]:
    """Count people at home independently of the flows. Jobs are destinations."""
    people: dict[PeopleKey, Decimal] = defaultdict(Decimal)
    for stock in inputs.stocks:
        people[stock.zone, "office_worker", "gravity"] = stock.family_office
        people[stock.zone, "shift_worker", "gravity"] = stock.family_shift
        people[stock.zone, "outdoor_worker", "gravity"] = stock.family_outdoor
        people[stock.zone, "resident_not_working", "exact"] = stock.family_not_working
        people[stock.zone, "student", "exact"] = stock.family_student
        people[stock.zone, "visitor", "exact"] = stock.visitors
    for placement in inputs.labour:
        key = placement.home_zone, placement.activity, "exact"
        people[key] = EXACT.add(people[key], placement.count)
    for row in inputs.home_zone:
        key = row.home_zone, "office_worker", "home_bound"
        people[key] = EXACT.add(people[key], Decimal(row.people))
    return people


def _check_people(inputs: CheckedInputs, flows: tuple[GroupFlow, ...]) -> None:
    """Check each home before absence and season factors change the counts."""
    wanted = _admitted_people(inputs)
    actual: dict[PeopleKey, Decimal] = defaultdict(Decimal)
    for flow in flows:
        by_gravity = (
            flow.family and flow.activity in WORKER_ACTIVITIES and not flow.home_bound
        )
        kind = "gravity" if by_gravity else "exact"
        key = flow.home_zone, flow.activity, "home_bound" if flow.home_bound else kind
        # Sum gravity rows as in _margins_ok. Placements never share that margin.
        context = getcontext() if by_gravity else EXACT
        actual[key] = context.add(actual[key], flow.count)
    for key in wanted.keys() | actual.keys():
        _, _, kind = key
        expected, found = wanted[key], actual[key]
        if kind == "gravity":
            matches = abs(found - expected) <= GRAVITY_TOLERANCE * expected
        else:
            matches = found == expected
        if not matches:
            raise MobilityRefusal("people_lost")


def activities_without_people(inputs: CheckedInputs) -> frozenset[str]:
    """Activities the admitted stocks and placements give no people in any zone."""
    populated = {
        activity
        for (_, activity, _), count in _admitted_people(inputs).items()
        if count > 0
    }
    return frozenset(ACTIVITY_SEGMENTS).difference(populated)


def comes_by_bus(flow: GroupFlow) -> bool:
    """Workers of an accommodation. Their employers' bus takes them (section 12.5)."""
    return (
        not flow.family and not flow.home_bound and flow.activity in WORKER_ACTIVITIES
    )


def flow_state(
    inputs: CheckedInputs, flow: GroupFlow, schedule_day: str, season: str, slot: int
) -> str:
    """Home, work or travel of one flow. People of the sector other stay home."""
    if flow.home_bound:
        from eii_custodian.mobility.home_zone import home_zone_state

        return home_zone_state(schedule_day, season, slot, inputs.schedule)
    return schedule_state(
        flow.activity,
        schedule_day,
        season,
        slot,
        inputs.schedule,
        by_bus=comes_by_bus(flow),
    )


def _half_hours(
    inputs: CheckedInputs, flows: tuple[GroupFlow, ...]
) -> tuple[dict[SlotKey, Decimal], list[TripStart], set[tuple[str, str, int, str]]]:
    """Place every profile. Only an activity with no admitted people is a zero.

    The trips returned are the free-time trips out, which the placement itself
    decides. Every other trip is made in ``trips.py``.
    """
    presence: dict[SlotKey, Decimal] = defaultdict(Decimal)
    trips: list[TripStart] = []
    computed: set[tuple[str, str, int, str]] = set()
    from eii_custodian.mobility.home_zone import government_slots

    empty = activities_without_people(inputs)
    for day, season in inputs.profiles:
        schedule_day = inputs.schedule_day(day)
        for flow in flows:
            count = group_count(inputs, flow, season)
            parts = discretionary_slots(
                flow.activity,
                schedule_day,
                season,
                count,
                inputs,
                apply_national=day == "national_day",
                closed=(
                    government_slots(schedule_day, season)
                    if flow.home_bound
                    else frozenset()
                ),
                by_bus=comes_by_bus(flow),
            )
            for slot in range(HALF_HOURS):
                state = flow_state(inputs, flow, schedule_day, season, slot)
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
                    parts[slot],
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


def _free_time_context(first: Decimal, second: Decimal = Decimal(0)) -> Context:
    """Enough places for the exact sum or difference of the handed counts."""
    places = (
        max(first.adjusted(), second.adjusted())
        - min(
            cast("int", first.as_tuple().exponent),
            cast("int", second.as_tuple().exponent),
        )
        + 2
    )
    return EXACT if places <= EXACT.prec else Context(prec=places)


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
    leaving: Decimal,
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
        return True
    context = _free_time_context(count, leaving)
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
        context=context,
    )
    _send_discretionary(
        inputs, presence, trips, flow, leaving, day, season, slot, schedule_day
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
    *,
    context: Context | None = None,
) -> None:
    context = context or _placement_context(inputs, flow, season)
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
    weights = _attractions(inputs, flow.home_zone, slot, schedule_day, season)
    total: Decimal | Fraction = (
        sum((Fraction(weight) for weight in weights.values()), Fraction(0))
        if any(isinstance(weight, Fraction) for weight in weights.values())
        else sum(cast("dict[int, Decimal]", weights).values(), Decimal(0))
    )
    if total == 0:
        raise MobilityRefusal("impossible_margin")
    context = _free_time_context(count)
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
                destination_zone=zone,
                home_zone=flow.home_zone,
            )
        )


def _attractions(
    inputs: CheckedInputs, home_zone: str, slot: int, day: str, season: str = "regular"
) -> dict[int, Decimal | Fraction]:
    hour = slot // 2
    profile = "summer" if season == "summer" else "regular"
    moved = (day, profile, hour) in inputs.weather_shapes
    weights: dict[int, Decimal | Fraction] = {}
    for cell in sorted(inputs.attraction):
        categories = inputs.attraction[cell]
        zone = inputs.zone_of(cell)
        minutes = inputs.costs.get((home_zone, zone))
        if minutes is None:
            raise MobilityRefusal("missing_cost")
        decay = (-inputs.calibration.discretionary_beta * minutes).exp()
        attraction = Decimal(0)
        exact_attraction = Fraction(0)
        # A cell holds each category once, so the sorted order has one answer.
        for category, level in sorted(categories):
            shape = _discretionary_shape(inputs, category, day, season, hour)
            if moved:
                open_level = friday_closure_weight(
                    category, day, slot, level, inputs.schedule
                )
                exact_attraction += Fraction(open_level) * Fraction(shape)
            else:
                attraction += friday_closure_weight(
                    category, day, slot, level * cast("Decimal", shape), inputs.schedule
                )
        weights[cell] = (
            exact_attraction * Fraction(decay) if moved else attraction * decay
        )
    return weights


def _add(
    presence: dict[SlotKey, Decimal], key: SlotKey, count: Decimal, context: Context
) -> None:
    if count == 0:
        return
    if context.prec >= EXACT.prec:
        context = _free_time_context(presence[key], count)
    presence[key] = context.add(presence[key], count)


class CubeResult:
    """Hourly aggregate presence, internal event grid and situation means."""

    # Whole people of the sector other in the whole request, for the method text.
    # Held on the class, so a result without such people keeps its stored fields.
    home_zone_people = 0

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
