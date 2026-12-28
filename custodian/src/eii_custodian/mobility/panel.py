"""Panel draws, expansion caps and the active-set omission rule."""

from collections import defaultdict
from decimal import ROUND_FLOOR, Decimal

from eii_custodian.mobility.models import (
    FEED_SEGMENTS,
    FlowCount,
    MobilityRefusal,
    PresenceCount,
    Retention,
    SplitCount,
    minimum_for,
)


def stochastic_round(value: Decimal, unit: Decimal) -> int:
    """Integerise one expected count. A unit interval below the fraction rounds up."""
    if value < 0:
        raise MobilityRefusal("negative_count")
    whole = int(value.to_integral_value(rounding=ROUND_FLOOR))
    fraction = value - Decimal(whole)
    if unit < fraction:
        return whole + 1
    return whole


def draw_panel_devices(
    hourly_value: Decimal, penetration: Decimal, unit: Decimal
) -> int:
    """Draw devices from an hourly value. Call this after the presence mean or the trip sum."""
    if penetration <= 0 or penetration > 1:
        raise MobilityRefusal("invalid_probability")
    return stochastic_round(hourly_value * penetration, unit)


def zone_factor(
    residents: Decimal,
    panel_members: int,
    cap: Decimal,
) -> Decimal | None:
    """Home-zone expansion factor. ``None`` means the zone is dropped."""
    if residents < 0 or panel_members < 0:
        raise MobilityRefusal("negative_count")
    if panel_members == 0:
        return None
    factor = residents / Decimal(panel_members)
    if factor > cap:
        return None
    if factor < 1:
        raise MobilityRefusal("expansion_factor")
    return factor


def _presence_key(row: PresenceCount) -> tuple[int, str, bool, int]:
    return (row.cell, row.day_type, row.summer, row.hour)


def _flow_key(row: FlowCount) -> tuple[int, int, str, bool, int]:
    return (
        row.origin_cell,
        row.destination_cell,
        row.day_type,
        row.summer,
        row.hour,
    )


def _split_presence_key(row: SplitCount) -> tuple[int, str, bool, int]:
    return (row.cell or 0, row.day_type, row.summer, row.hour)


def _split_flow_key(row: SplitCount) -> tuple[int, int, str, bool, int]:
    return (
        row.origin_cell or 0,
        row.destination_cell or 0,
        row.day_type,
        row.summer,
        row.hour,
    )


def retain_feeds(
    presence: tuple[PresenceCount, ...] | list[PresenceCount],
    flows: tuple[FlowCount, ...] | list[FlowCount],
    presence_splits: tuple[SplitCount, ...] | list[SplitCount],
    flow_splits: tuple[SplitCount, ...] | list[SplitCount],
    parameter_set: str,
) -> Retention:
    """Omit count rows under the active minimum. A short row does not drop its group.

    A group is in ``kept_presence_keys`` only when all three segment rows are
    kept, so a group with an omitted segment has no split rows. Only rows under
    the minimum are counted as withheld.
    """
    minimum = minimum_for(parameter_set)
    grouped: dict[tuple[int, str, bool, int], dict[str, PresenceCount]] = defaultdict(
        dict
    )
    for row in presence:
        grouped[_presence_key(row)][row.segment] = row
    kept_presence: list[PresenceCount] = []
    withheld_presence = 0
    kept_presence_keys: set[tuple[int, str, bool, int]] = set()
    for key in sorted(grouped):
        members = grouped[key]
        for name in FEED_SEGMENTS:
            if name not in members:
                continue
            row = members[name]
            if row.panel_devices >= minimum:
                kept_presence.append(row)
            else:
                withheld_presence += 1
        complete = all(name in members for name in FEED_SEGMENTS)
        if complete and all(
            members[name].panel_devices >= minimum for name in FEED_SEGMENTS
        ):
            kept_presence_keys.add(key)
    kept_flows: list[FlowCount] = []
    withheld_flows = 0
    kept_flow_keys: set[tuple[int, int, str, bool, int]] = set()
    for flow in flows:
        if flow.panel_devices >= minimum:
            kept_flows.append(flow)
            kept_flow_keys.add(_flow_key(flow))
        else:
            withheld_flows += 1
    kept_presence_splits = tuple(
        sorted(
            (
                row
                for row in presence_splits
                if _split_presence_key(row) in kept_presence_keys
            ),
            key=lambda row: (
                *_split_presence_key(row),
                row.split_kind,
                row.split_value,
            ),
        )
    )
    kept_flow_splits = tuple(
        sorted(
            (row for row in flow_splits if _split_flow_key(row) in kept_flow_keys),
            key=lambda row: (
                *_split_flow_key(row),
                row.split_kind,
                row.split_value,
            ),
        )
    )
    return Retention(
        presence=tuple(
            sorted(kept_presence, key=lambda row: (*_presence_key(row), row.segment))
        ),
        flows=tuple(sorted(kept_flows, key=_flow_key)),
        presence_splits=kept_presence_splits,
        flow_splits=kept_flow_splits,
        withheld_presence_rows=withheld_presence,
        withheld_flow_rows=withheld_flows,
        parameter_set=parameter_set,
        minimum=minimum,
    )
