"""Event-day relocation. People move; they are not added. Summer stays off."""

from collections import defaultdict
from decimal import Decimal

from eii_custodian.mobility.inputs import CheckedInputs, GroupFlow
from eii_custodian.mobility.models import (
    ACTIVITY_SEGMENTS,
    HALF_HOURS,
    RESIDENT_ACTIVITIES,
    EventNumbers,
    MobilityRefusal,
)

VISITOR_ACTIVITIES = RESIDENT_ACTIVITIES | frozenset({"visitor"})
SlotKey = tuple[str, str, int, str, int, str]


def event_fraction(slot: int, numbers: EventNumbers) -> Decimal:
    """Share of the event load at the event area during one half-hour."""
    if numbers.arrival_slots < 0 or numbers.departure_slots < 0:
        raise MobilityRefusal("invalid_probability")
    if numbers.end_slot <= numbers.start_slot:
        raise MobilityRefusal("impossible_margin")
    arrive_from = numbers.start_slot - numbers.arrival_slots
    leave_until = numbers.end_slot + numbers.departure_slots
    if slot < arrive_from or slot >= leave_until:
        return Decimal(0)
    if numbers.arrival_slots and arrive_from <= slot < numbers.start_slot:
        index = slot - arrive_from
        return Decimal(index + 1) / Decimal(numbers.arrival_slots)
    if numbers.start_slot <= slot < numbers.end_slot:
        return Decimal(1)
    if numbers.departure_slots == 0:
        return Decimal(0)
    index = slot - numbers.end_slot
    return Decimal(numbers.departure_slots - index) / Decimal(numbers.departure_slots)


def event_summer_disabled(day: str) -> bool:
    """Ramadan, National Day and the match day ignore the summer switch."""
    return day in {"ramadan_day", "national_day", "match_day"}


def require_event_grid(grid: set[tuple[str, str, int]], days: tuple[str, ...]) -> None:
    """Every section 12.1 segment and every half-hour must be present."""
    for day in days:
        for activity in ACTIVITY_SEGMENTS:
            for slot in range(HALF_HOURS):
                if (day, activity, slot) not in grid:
                    raise MobilityRefusal("event_slot_missing")


def relocate(
    inputs: CheckedInputs,
    presence: dict[SlotKey, Decimal],
    flows: tuple[GroupFlow, ...],
) -> dict[SlotKey, Decimal]:
    """Move residents and visitors into the event cells. Workers stay."""
    for day in ("national_day", "match_day"):
        _move_day(inputs, presence, day, flows)
    return presence


def _move_day(
    inputs: CheckedInputs,
    presence: dict[SlotKey, Decimal],
    day: str,
    flows: tuple[GroupFlow, ...],
) -> None:
    numbers = inputs.event_numbers[day]
    cells = inputs.event_cells[day]
    if not cells:
        raise MobilityRefusal("missing_calibration")
    stocks: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for flow in flows:
        if flow.activity not in VISITOR_ACTIVITIES:
            continue
        stocks[(flow.activity, flow.home_zone)] += flow.count
    by_zone: dict[str, Decimal] = defaultdict(Decimal)
    for (_activity, zone), count in stocks.items():
        by_zone[zone] += count
    available = sum(by_zone.values(), Decimal(0))
    if numbers.attendance > available:
        raise MobilityRefusal("impossible_margin")
    weights = {
        zone: people * _decay(inputs, zone, cells) for zone, people in by_zone.items()
    }
    allocations = _allocate(numbers.attendance, weights, by_zone)
    for slot in range(HALF_HOURS):
        fraction = event_fraction(slot, numbers)
        if fraction == 0:
            continue
        for zone, allocated in allocations.items():
            zone_people = by_zone[zone]
            if allocated == 0 or zone_people == 0:
                continue
            for activity in sorted(VISITOR_ACTIVITIES):
                count = stocks.get((activity, zone), Decimal(0))
                take = fraction * allocated * count / zone_people
                if take == 0:
                    continue
                _transfer(presence, day, slot, activity, zone, take, cells)


def _decay(inputs: CheckedInputs, zone: str, cells: tuple[int, ...]) -> Decimal:
    minutes = min(inputs.costs[(zone, inputs.zone_of(cell))] for cell in cells)
    return (-inputs.calibration.discretionary_beta * minutes).exp()


def _allocate(
    total: Decimal,
    weights: dict[str, Decimal],
    caps: dict[str, Decimal] | None = None,
) -> dict[str, Decimal]:
    """Draw each zone up to its own people, then give the excess to the rest."""
    if total < 0:
        raise MobilityRefusal("negative_count")
    limits = caps if caps is not None else {zone: total for zone in weights}
    remaining = {zone: weight for zone, weight in weights.items() if weight > 0}
    assigned = {zone: Decimal(0) for zone in weights}
    left = total
    for _ in range(len(weights) + 1):
        if left == 0 or not remaining:
            break
        weight_sum = sum(remaining.values(), Decimal(0))
        if weight_sum == 0:
            raise MobilityRefusal("impossible_margin")
        raw = {zone: left * weight / weight_sum for zone, weight in remaining.items()}
        drift = left - sum(raw.values(), Decimal(0))
        raw[sorted(raw)[-1]] += drift
        overflow = [
            zone
            for zone, share in raw.items()
            if share > limits.get(zone, Decimal(0)) - assigned[zone]
        ]
        if not overflow:
            for zone, share in raw.items():
                assigned[zone] += share
            left = Decimal(0)
            break
        for zone in overflow:
            room = limits.get(zone, Decimal(0)) - assigned[zone]
            if room < 0:
                room = Decimal(0)
            assigned[zone] = assigned[zone] + room
            left -= room
            del remaining[zone]
    if left != 0:
        raise MobilityRefusal("impossible_margin")
    return assigned


def _transfer(
    presence: dict[SlotKey, Decimal],
    day: str,
    slot: int,
    activity: str,
    zone: str,
    take: Decimal,
    cells: tuple[int, ...],
) -> None:
    located = [
        key
        for key in presence
        if key[0] == day
        and key[1] == "regular"
        and key[2] == slot
        and key[3] == activity
        and key[5] == zone
    ]
    base = sum((presence[key] for key in located), Decimal(0))
    if base == 0:
        return
    removed = Decimal(0)
    for index, key in enumerate(located):
        if index == len(located) - 1:
            portion = take - removed
        else:
            portion = take * presence[key] / base
            removed += portion
        presence[key] -= portion
        if presence[key] < 0:
            raise MobilityRefusal("negative_count")
        if presence[key] == 0:
            del presence[key]
    placed = Decimal(0)
    for index, cell in enumerate(cells):
        if index == len(cells) - 1:
            share = take - placed
        else:
            share = take / Decimal(len(cells))
            placed += share
        key = (day, "regular", slot, activity, cell, zone)
        presence[key] = presence.get(key, Decimal(0)) + share
