"""Event-day relocation. People move; they are not added. Summer stays off."""

import math
from collections.abc import Sequence
from decimal import Decimal
from fractions import Fraction

from eii_custodian.mobility.door import (
    number,
    text,
    typed_mapping,
    typed_rows,
    whole,
)
from eii_custodian.mobility.inputs import CheckedInputs, GroupFlow, group_count
from eii_custodian.mobility.models import (
    ACTIVITY_SEGMENTS,
    EXACT,
    FEED_DAYS,
    HALF_HOURS,
    PEOPLE_PLACES,
    RESIDENT_ACTIVITIES,
    SEASONS,
    EventNumbers,
    MobilityRefusal,
)

VISITOR_ACTIVITIES = RESIDENT_ACTIVITIES | frozenset({"visitor"})
SlotKey = tuple[str, str, int, str, int, str]
# Day, half hour, activity, home zone and event cell: the whole steps there.
EventSteps = dict[tuple[str, int, str, str, int], int]
STEPS = 10**PEOPLE_PLACES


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
    return relocate_counted(inputs, presence, flows)[0]


def relocate_counted(
    inputs: CheckedInputs,
    presence: dict[SlotKey, Decimal],
    flows: tuple[GroupFlow, ...],
) -> tuple[dict[SlotKey, Decimal], EventSteps]:
    """The rows of ``relocate``, and the steps that it took to each event cell.

    The steps are counted once, where they move: the trips to and from an
    event read these and compute no share of their own.
    """
    _admit_move(inputs, presence, flows)
    moved = dict(presence)
    steps: EventSteps = {}
    for day in ("national_day", "match_day"):
        _move_day(inputs, moved, day, flows, steps)
    return moved, steps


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


def _move_day(
    inputs: CheckedInputs,
    presence: dict[SlotKey, Decimal],
    day: str,
    flows: tuple[GroupFlow, ...],
    steps: EventSteps,
) -> None:
    numbers = inputs.event_numbers[day]
    # Sorted, so the cell that takes the remainder is not the last one listed.
    cells = tuple(sorted(inputs.event_cells[day]))
    if not cells:
        raise MobilityRefusal("missing_calibration")
    activities = sorted(VISITOR_ACTIVITIES)
    stocks: dict[str, dict[str, Fraction]] = {}
    for flow in flows:
        if flow.activity in VISITOR_ACTIVITIES:
            counts = stocks.setdefault(
                flow.home_zone, dict.fromkeys(activities, Fraction(0))
            )
            counts[flow.activity] += Fraction(group_count(inputs, flow, "regular"))
    by_zone = {zone: sum(counts.values()) for zone, counts in stocks.items()}
    if Fraction(numbers.attendance) > sum(by_zone.values()):
        raise MobilityRefusal("impossible_margin")
    allocations = _allocate(
        _steps(numbers.attendance),
        {
            zone: people * Fraction(_decay(inputs, zone, cells))
            for zone, people in by_zone.items()
        },
        {zone: math.floor(people * STEPS) for zone, people in by_zone.items()},
    )
    for slot in range(HALF_HOURS):
        fraction = Fraction(event_fraction(slot, numbers))
        for zone, allocated in allocations.items():
            counts = stocks[zone]
            takes = _portions(
                math.floor(fraction * allocated),
                [counts[activity] for activity in activities],
                [math.floor(counts[activity] * STEPS) for activity in activities],
            )
            for activity, take in zip(activities, takes, strict=True):
                if take:
                    parts = _transfer(presence, day, slot, activity, zone, take, cells)
                    for cell, part in zip(cells, parts, strict=True):
                        if part:
                            steps[day, slot, activity, zone, cell] = part


def _decay(inputs: CheckedInputs, zone: str, cells: tuple[int, ...]) -> Decimal:
    minutes = min(inputs.costs[(zone, inputs.zone_of(cell))] for cell in cells)
    return (-inputs.calibration.discretionary_beta * minutes).exp()


def _allocate(
    total: int, weights: dict[str, Fraction], caps: dict[str, int]
) -> dict[str, int]:
    """Draw each zone up to its own people, then give the excess to the rest."""
    zones = sorted(weights)
    # A part below one step stays at home, so the zones may hold a little less.
    wanted = min(total, sum(caps.values()))
    given = _portions(
        wanted, [weights[zone] for zone in zones], [caps[zone] for zone in zones]
    )
    if sum(given) != wanted:
        raise MobilityRefusal("impossible_margin")
    return dict(zip(zones, given, strict=True))


def _portions(
    total: int, shares: Sequence[int | Fraction], rooms: Sequence[int]
) -> list[int]:
    """Whole steps for each part by its share, and never more than its room.

    A part that would pass its room is filled, and the others share the rest
    again. What the divisions leave goes to the parts with room, last part first.
    """
    given = [0] * len(rooms)
    left = total
    sharing = [index for index, share in enumerate(shares) if share > 0]
    while sharing:
        whole_share = sum(shares[index] for index in sharing)
        filled = [i for i in sharing if left * shares[i] > rooms[i] * whole_share]
        if not filled:
            for index in sharing:
                given[index] = int(left * shares[index] // whole_share)
            left -= sum(given[index] for index in sharing)
            break
        for index in filled:
            given[index] = rooms[index]
            left -= rooms[index]
        sharing = [index for index in sharing if index not in filled]
    for index in reversed(sharing):
        more = min(left, rooms[index] - given[index])
        given[index] += more
        left -= more
    return given


def _steps(people: Decimal) -> int:
    """The whole steps that a number of people holds."""
    return int(people.scaleb(PEOPLE_PLACES, EXACT))


def _people(steps: int) -> Decimal:
    return Decimal(steps).scaleb(-PEOPLE_PLACES, EXACT)


def _transfer(
    presence: dict[SlotKey, Decimal],
    day: str,
    slot: int,
    activity: str,
    zone: str,
    take: int,
    cells: tuple[int, ...],
) -> list[int]:
    """Move whole steps from the zone's rows to the event cells.

    A row gives only steps that it holds. Its part below one step stays in it,
    so every sum is exact and no row falls below nought. The steps that each
    event cell takes are returned.
    """
    located = sorted(
        key
        for key in presence
        if key[:4] == (day, "regular", slot, activity) and key[5] == zone
    )
    if not located:
        return [0] * len(cells)
    held = [_steps(presence[key]) for key in located]
    # The rows may hold less than their sum by one step each, and no more.
    # Rows without any people hold no such part.
    parts = sum(1 for key in located if presence[key])
    if take > sum(held) + parts:
        raise MobilityRefusal("negative_count")
    moved = min(take, sum(held))
    for key, part in zip(located, _portions(moved, held, held), strict=True):
        presence[key] = EXACT.subtract(presence[key], _people(part))
        if presence[key] == 0:
            del presence[key]
    shares = _portions(moved, [1] * len(cells), [moved] * len(cells))
    for cell, part in zip(cells, shares, strict=True):
        if part:
            key = (day, "regular", slot, activity, cell, zone)
            presence[key] = EXACT.add(presence.get(key, Decimal(0)), _people(part))
    return shares
