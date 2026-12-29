"""Every trip of the simulated movement, each kind from its one place.

A trip row holds where it starts, where it ends, where its people live and the
half hour in which it starts. No purpose, person or path is stored.
"""

from collections.abc import Iterable
from dataclasses import replace
from decimal import Decimal

from eii_custodian.mobility.cube import flow_state
from eii_custodian.mobility.events import EventSteps, _people
from eii_custodian.mobility.inputs import CheckedInputs, GroupFlow, group_count
from eii_custodian.mobility.models import HALF_HOURS, MobilityRefusal, TripStart


def all_trips(
    inputs: CheckedInputs,
    flows: tuple[GroupFlow, ...],
    outward: list[TripStart],
    steps: EventSteps,
) -> list[TripStart]:
    """Every trip that the closing step counts, each kind from one place.

    ``outward`` are the free-time trips out, the records of the placement:
    each stands here once. ``steps`` are the people that the event move took.
    """
    return [
        *commute_trips(inputs, flows),
        *outward,
        *ways_back(outward),
        *event_trips(inputs, steps),
    ]


def commute_trips(
    inputs: CheckedInputs, flows: tuple[GroupFlow, ...]
) -> list[TripStart]:
    """Ways to work or school and back, from the states that place the people.

    The way out starts in the half hour of travel, in which the people still
    stand at home. Where work begins without one, as after the summer break of
    outdoor work, it starts in the first half hour of work. The way back starts
    in the first half hour at home. The last half hour is followed by the first.
    """
    trips: list[TripStart] = []
    for day, season in inputs.profiles:
        schedule_day = inputs.schedule_day(day)
        for flow in flows:
            people = group_count(inputs, flow, season)
            if not people:
                continue
            states = [
                flow_state(inputs, flow, schedule_day, season, slot)
                for slot in range(HALF_HOURS)
            ]
            home, job = flow.home_zone, flow.job_zone
            for slot, state in enumerate(states):
                before = states[slot - 1]
                if state == "work" and before != "work":
                    start = slot - 1 if before == "travel" else slot
                    trips.append(
                        _trip(inputs, day, season, start, people, home, job, home)
                    )
                elif before == "work" and state != "work":
                    trips.append(
                        _trip(inputs, day, season, slot, people, job, home, home)
                    )
    return trips


def ways_back(outward: Iterable[TripStart]) -> list[TripStart]:
    """The way back of each free-time trip, one half hour later.

    The same people and the same two places, turned round. A trip out in the
    last half hour of a profile comes back in its first.
    """
    return [
        replace(
            trip,
            origin_flow=trip.destination_flow,
            destination_flow=trip.origin_flow,
            origin_zone=trip.destination_zone,
            destination_zone=trip.origin_zone,
            slot=(trip.slot + 1) % HALF_HOURS,
        )
        for trip in outward
    ]


def event_trips(inputs: CheckedInputs, steps: EventSteps) -> list[TripStart]:
    """Arrivals and departures of the people that the event move took.

    ``steps`` are the whole steps of each home zone and activity that stand at
    each event cell in each half hour, the same that moved the presence. More
    of them than in the half hour before are arrivals, fewer are departures.

    Each such trip starts or ends in the home zone. That is a simplification:
    some of these people were out in free time or at school when they left,
    and their other trips of the day stay as they are. People who are still at
    the event in the last half hour have no way back, so that event is refused.
    """
    held: dict[tuple[str, str, str, str], list[int]] = {}
    for (day, slot, activity, home, cell), part in steps.items():
        key = (day, activity, home, inputs.zone_of(cell))
        held.setdefault(key, [0] * HALF_HOURS)[slot] += part
    trips: list[TripStart] = []
    for (day, activity, home, place), by_slot in sorted(held.items()):
        if by_slot[-1]:
            raise MobilityRefusal("impossible_margin")
        for slot, there in enumerate(by_slot):
            more = there - by_slot[slot - 1]
            if more:
                start, end = (home, place) if more > 0 else (place, home)
                trips.append(
                    _trip(
                        inputs,
                        day,
                        "regular",
                        slot,
                        _people(abs(more)),
                        start,
                        end,
                        home,
                        visitor=activity == "visitor",
                    )
                )
    return trips


def _trip(
    inputs: CheckedInputs,
    day: str,
    season: str,
    slot: int,
    people: Decimal,
    start: str,
    end: str,
    home: str,
    *,
    visitor: bool = False,
) -> TripStart:
    """One trip between two zones of people who live in ``home``."""
    return TripStart(
        inputs.flow_of(start),
        inputs.flow_of(end),
        day,
        season,
        slot,
        people,
        visitor=visitor,
        origin_zone=start,
        destination_zone=end,
        home_zone=home,
    )
