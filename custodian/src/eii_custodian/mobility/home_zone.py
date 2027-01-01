"""People of the sector other in the cube, and the people of every half hour."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal, getcontext

from eii_custodian.mobility.cube import _in_window, schedule_state
from eii_custodian.mobility.inputs import (
    CheckedInputs,
    GroupFlow,
    group_count,
    home_zone_flow,
)
from eii_custodian.mobility.models import (
    ACTIVITY_SEGMENTS,
    EXACT,
    GOVERNMENT_RAMADAN_WORK,
    GOVERNMENT_WORK,
    HALF_HOURS,
    OFFICE_DAYS,
    HalfHourPresence,
    MobilityRefusal,
    Schedule,
)


@dataclass(frozen=True)
class HourPair:
    """Expected people present in one half hour, from two sides. No judgement."""

    day_type: str
    season: str
    slot: int
    placed: Decimal
    handed: Decimal


def home_zone_state(day: str, season: str, slot: int, schedule: Schedule) -> str:
    """Decision 0298 item 1: work and the way to it become time in the home zone."""
    state = schedule_state("office_worker", day, season, slot, schedule)
    return "home" if state in ("work", "travel") else state


def government_slots(day: str, season: str) -> frozenset[int]:
    """Half hours of the government working day, section 12.5 of document 05."""
    if day not in OFFICE_DAYS:
        return frozenset()
    window = GOVERNMENT_RAMADAN_WORK if season == "ramadan" else GOVERNMENT_WORK
    return frozenset(slot for slot in range(HALF_HOURS) if _in_window(slot, *window))


def _handed_groups(inputs: CheckedInputs) -> list[GroupFlow]:
    """Every handed row as people at home. Jobs and gravity flows are not read."""
    groups: list[GroupFlow] = []
    for stock in inputs.stocks:
        zone = stock.zone
        for activity, count, family in (
            ("office_worker", stock.family_office, True),
            ("shift_worker", stock.family_shift, True),
            ("outdoor_worker", stock.family_outdoor, True),
            ("resident_not_working", stock.family_not_working, True),
            ("student", stock.family_student, True),
            ("visitor", stock.visitors, False),
        ):
            groups.append(GroupFlow(activity, zone, zone, count, family))
    for row in inputs.labour:
        groups.append(
            GroupFlow(row.activity, row.home_zone, row.home_zone, row.count, False)
        )
    groups.extend(home_zone_flow(row) for row in inputs.home_zone)
    return groups


def _handed(inputs: CheckedInputs, groups: list[GroupFlow], season: str) -> Decimal:
    """People handed in, after the summer absence and the visitors' season."""
    total = Decimal(0)
    for group in groups:
        total = EXACT.add(total, group_count(inputs, group, season))
    return total


def hour_balance(
    inputs: CheckedInputs, half_hours: tuple[HalfHourPresence, ...]
) -> tuple[HourPair, ...]:
    """For each half hour of each profile: people placed beside people handed in.

    ``half_hours`` are the finished rows before the panel draw and withholding.
    """
    placed: dict[tuple[str, str, int], Decimal] = defaultdict(Decimal)
    for row in half_hours:
        key = row.day_type, row.season, row.slot
        placed[key] = EXACT.add(placed[key], row.people)
    groups = _handed_groups(inputs)
    pairs: list[HourPair] = []
    for day, season in inputs.profiles:
        handed = _handed(inputs, groups, season)
        for slot in range(HALF_HOURS):
            pairs.append(HourPair(day, season, slot, placed[day, season, slot], handed))
    return tuple(pairs)


def _rounding(people: Decimal, additions: int) -> Decimal:
    """The most that so many additions can lose at the precision of the placement.

    Each sum keeps the digits of the ordinary context, so one addition is wrong by
    less than one unit in the last place of the whole.
    """
    if not people:
        return Decimal(0)
    last_place = people.adjusted() - getcontext().prec + 1
    return EXACT.multiply(Decimal(additions), Decimal(1).scaleb(last_place, EXACT))


def require_hour_balance(
    inputs: CheckedInputs,
    flows: tuple[GroupFlow, ...],
    half_hours: tuple[HalfHourPresence, ...],
) -> None:
    """Every finished half hour holds the people of the flows, activity by activity.

    The flows were held to the people handed in before, home by home, with a
    tolerance for the gravity groups alone (``_check_people``). Here nobody has
    one: a difference is a lost person, unless the rounding of the sums explains it.
    """
    placed: dict[tuple[str, str, int, str], Decimal] = defaultdict(Decimal)
    for row in half_hours:
        key = row.day_type, row.season, row.slot, row.activity
        placed[key] = EXACT.add(placed[key], row.people)
    cells = len(inputs.frame_cells())
    additions = Counter(flow.activity for flow in flows)
    for day, season in inputs.profiles:
        wanted: dict[str, Decimal] = defaultdict(Decimal)
        for flow in flows:
            count = group_count(inputs, flow, season)
            wanted[flow.activity] = EXACT.add(wanted[flow.activity], count)
        for slot in range(HALF_HOURS):
            for activity in ACTIVITY_SEGMENTS:
                people = wanted[activity]
                found = placed.pop((day, season, slot, activity), Decimal(0))
                difference = EXACT.subtract(found, people).copy_abs()
                if difference > _rounding(people, additions[activity] * cells):
                    raise MobilityRefusal("half_hour_people_lost")
    if placed:  # a half hour, a day or an activity that nobody asked for
        raise MobilityRefusal("half_hour_people_lost")
