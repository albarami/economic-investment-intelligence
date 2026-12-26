"""Event-day relocation. People move; they are not added. Summer stays off."""

from collections import defaultdict
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, Context, Decimal

from eii_custodian.mobility.door import (
    number,
    text,
    typed_mapping,
    typed_rows,
    whole,
)
from eii_custodian.mobility.inputs import CheckedInputs, GroupFlow
from eii_custodian.mobility.models import (
    ACTIVITY_SEGMENTS,
    FEED_DAYS,
    HALF_HOURS,
    PEOPLE_QUANTUM,
    RESIDENT_ACTIVITIES,
    SEASONS,
    EventNumbers,
    MobilityRefusal,
)

VISITOR_ACTIVITIES = RESIDENT_ACTIVITIES | frozenset({"visitor"})
SlotKey = tuple[str, str, int, str, int, str]
# Wide enough for every sum of admitted numbers: such a sum is never rounded.
EXACT = Context(prec=1000)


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
    """Move residents and visitors into the event cells. Workers stay.

    The handed rows stay as they are. The moved rows are returned, and each
    half-hour and activity holds exactly the people that it held before.
    """
    _admit_move(inputs, presence, flows)
    moved = dict(presence)
    for day in ("national_day", "match_day"):
        _move_day(inputs, moved, day, flows)
        _settle(presence, moved, day, frozenset(inputs.event_cells[day]))
    return moved


def _admit_move(
    inputs: CheckedInputs,
    presence: dict[SlotKey, Decimal],
    flows: tuple[GroupFlow, ...],
) -> None:
    """Each row and each flow is typed and lies in the admitted zones and cells."""
    if type(inputs) is not CheckedInputs:
        raise MobilityRefusal("person_row")
    zones = {stock.zone for stock in inputs.stocks}
    for flow in typed_rows(flows, GroupFlow):
        if flow.activity not in ACTIVITY_SEGMENTS:
            raise MobilityRefusal("unknown_enum")
        if not {flow.home_zone, flow.job_zone} <= zones:
            raise MobilityRefusal("outside_frame")
        if flow.count < 0:
            raise MobilityRefusal("negative_count")
    cells = inputs.frame_cells()
    for key, people in typed_mapping(presence).items():
        if type(key) is not tuple or len(key) != 6:
            raise MobilityRefusal("input_shape")
        day, season, slot, activity, cell, zone = key
        if (
            text(day) not in FEED_DAYS
            or text(season) not in SEASONS
            or whole(slot) >= HALF_HOURS
            or text(activity) not in ACTIVITY_SEGMENTS
        ):
            raise MobilityRefusal("unknown_enum")
        if whole(cell) not in cells or text(zone) not in zones:
            raise MobilityRefusal("outside_frame")
        if number(people) < 0:
            raise MobilityRefusal("negative_count")


def _settle(
    before: dict[SlotKey, Decimal],
    after: dict[SlotKey, Decimal],
    day: str,
    cells: frozenset[int],
) -> None:
    """Give what the divisions rounded away to the fullest event row.

    A changed row keeps whole steps of the people quantum. The difference to
    the total before the move, summed without rounding, goes to one event row.
    """
    gaps: dict[tuple[int, str], Decimal] = {}
    fullest: dict[tuple[int, str], tuple[Decimal, SlotKey]] = {}
    for rows, sign in ((before, 1), (after, -1)):
        for key, people in tuple(rows.items()):
            if key[:2] != (day, "regular") or people == 0:
                continue
            group = (key[2], key[3])
            kept = people
            if rows is after and before.get(key) != people:
                kept = people.quantize(PEOPLE_QUANTUM, ROUND_DOWN, EXACT)
                after[key] = kept
                if key[4] in cells:
                    best = fullest.get(group, (people, key))
                    fullest[group] = max(best, (people, key))
            gaps[group] = EXACT.add(gaps.get(group, Decimal(0)), sign * kept)
    for group, (_people, key) in fullest.items():
        after[key] = EXACT.add(after[key], gaps[group])
    for key in [key for key, people in after.items() if people == 0]:
        if key not in before:
            del after[key]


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
                take = take.quantize(PEOPLE_QUANTUM, ROUND_HALF_EVEN, EXACT)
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
        # The whole zone may leave. A rounded share is then a dust too large.
        if presence[key] < -PEOPLE_QUANTUM:
            raise MobilityRefusal("negative_count")
        if presence[key] <= 0:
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
