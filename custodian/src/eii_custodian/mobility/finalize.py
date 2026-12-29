"""The shared S4-T08/S4-T17 aggregate finalizer. No projection or panel draw."""

from collections import defaultdict
from collections.abc import Mapping
from decimal import Decimal

from eii_custodian.mobility.cube import CubeResult, SlotKey, situation_mean
from eii_custodian.mobility.door import number, typed_mapping, typed_rows, whole
from eii_custodian.mobility.events import require_event_grid
from eii_custodian.mobility.inputs import PRESENCE_RESOLUTIONS, CheckedInputs
from eii_custodian.mobility.models import (
    ACTIVITY_SEGMENTS,
    AGE_BANDS,
    DIAL,
    EXACT,
    FEED_DAYS,
    FEED_SEGMENTS,
    GENDER_VALUES,
    HALF_HOURS,
    HOURS,
    SPLIT_KINDS,
    AggregateSplits,
    FlowCount,
    HalfHourPresence,
    HourlyAggregates,
    MobilityRefusal,
    PresenceCount,
    SituationValue,
    SplitCount,
)
from eii_custodian.mobility.panel import retain_feeds
from eii_custodian.mobility.splits import _check_contributions, _check_rows, split_cells

EVENT_SOURCES = (
    ("national_day", "regular", "national_day"),
    ("match_day", "regular", "match_day"),
    ("weekday", "ramadan", "ramadan_day"),
)


def finalize_aggregates(
    inputs: CheckedInputs, aggregates: HourlyAggregates
) -> CubeResult:
    """Validate and split once, apply the active minimum, then derive metadata."""
    _aggregate_types(inputs, aggregates)
    if aggregates.aggregate_splits is None:
        require_event_grid(
            _labels_from_computation(set(aggregates.computed)),
            tuple(label for _, _, label in EVENT_SOURCES),
        )
    result = CubeResult()
    result.dated_events = inputs.dated_events
    result.movement_base_a = inputs.gate.movement_base_a
    result.movement_base_b = inputs.gate.movement_base_b
    result.parameter_set = inputs.gate.export_parameter_set
    result.split_rule = inputs.split_rule
    result.dropped_zones = aggregates.dropped_zones
    municipalities = {
        cell: inputs.municipality_of(cell)
        for cell in sorted({row.cell for row in aggregates.presence})
    }
    flow_municipalities: dict[int, str] = {}
    for row in aggregates.flows:
        for flow_cell in (row.origin_cell, row.destination_cell):
            flow_municipalities[flow_cell] = inputs.flow_municipality(flow_cell)
    if aggregates.aggregate_splits is None:
        presence_splits, flow_splits = split_cells(
            aggregates.presence,
            aggregates.flows,
            inputs.ages,
            inputs.genders,
            inputs.nationality,
            aggregates.home_people,
            municipalities=municipalities,
            flow_people=aggregates.flow_people,
            flow_municipalities=flow_municipalities,
        )
    else:
        presence_splits = aggregates.aggregate_splits.presence
        flow_splits = aggregates.aggregate_splits.flows
    _split_shapes(inputs, presence_splits, flow_splits)
    _split_totals(aggregates.presence, aggregates.flows, presence_splits, flow_splits)
    kept = retain_feeds(
        aggregates.presence,
        aggregates.flows,
        presence_splits,
        flow_splits,
        inputs.gate.export_parameter_set,
    )
    _kept_parents(kept.presence, kept.flows, kept.presence_splits, kept.flow_splits)
    result.presence = kept.presence
    result.flows = kept.flows
    result.presence_splits = kept.presence_splits
    result.flow_splits = kept.flow_splits
    result.withheld_presence_rows = kept.withheld_presence_rows
    result.withheld_flow_rows = kept.withheld_flow_rows + aggregates.withheld_flow_rows
    result.minimum = kept.minimum
    result.situations = _situations(kept.presence)
    result.event_grid = dict(aggregates.event_grid)
    result.half_hours = aggregates.half_hours
    if aggregates.aggregate_splits is None:
        require_event_grid(
            set(result.event_grid), tuple(label for _, _, label in EVENT_SOURCES)
        )
    return result


def _labels_from_computation(
    computed: set[tuple[str, str, int, str]],
) -> set[tuple[str, str, int]]:
    """Event labels generation actually computed. A missing key is not filled here."""
    index = {(day, season): label for day, season, label in EVENT_SOURCES}
    found: set[tuple[str, str, int]] = set()
    for day, season, slot, activity in computed:
        label = index.get((day, season))
        if label is None:
            continue
        found.add((label, activity, slot))
    return found


def event_computation_keys() -> set[tuple[str, str, int, str]]:
    """Every event profile, segment and half-hour generation has to cover."""
    return {
        (day, season, slot, activity)
        for day, season, _label in EVENT_SOURCES
        for activity in ACTIVITY_SEGMENTS
        for slot in range(HALF_HOURS)
    }


def _situations(rows: tuple[PresenceCount, ...]) -> tuple[SituationValue, ...]:
    found: list[SituationValue] = []
    for name, day, summer, hours in DIAL:
        cells = {
            row.cell for row in rows if row.day_type == day and row.summer == summer
        }
        for cell in sorted(cells):
            for segment in FEED_SEGMENTS:
                values = tuple(
                    row.expanded
                    for row in rows
                    if row.cell == cell
                    and row.day_type == day
                    and row.summer == summer
                    and row.segment == segment
                    and row.hour in hours
                )
                if len(values) != len(hours):
                    continue
                found.append(
                    SituationValue(
                        name=name,
                        cell=cell,
                        day_type=day,
                        summer=summer,
                        segment=segment,
                        value=situation_mean(values),
                    )
                )
    return tuple(found)


def _event_grid(
    presence: Mapping[SlotKey, Decimal],
) -> dict[tuple[str, str, int], Decimal]:
    grid = {
        (label, activity, slot): Decimal(0)
        for _, _, label in EVENT_SOURCES
        for activity in ACTIVITY_SEGMENTS
        for slot in range(HALF_HOURS)
    }
    for (day, season, slot, activity, _cell, _zone), count in sorted(presence.items()):
        for src_day, src_season, label in EVENT_SOURCES:
            if day == src_day and season == src_season:
                grid[(label, activity, slot)] += count
    return grid


def _half_hours(presence: Mapping[SlotKey, Decimal]) -> tuple[HalfHourPresence, ...]:
    totals: dict[tuple[int, str, str, int, str], Decimal] = defaultdict(Decimal)
    for (day, season, slot, activity, cell, _zone), count in sorted(presence.items()):
        key = cell, day, season, slot, activity
        totals[key] = EXACT.add(totals[key], count)
    return tuple(
        HalfHourPresence(
            cell=cell,
            day_type=day,
            season=season,
            slot=slot,
            activity=activity,
            people=people,
        )
        for (cell, day, season, slot, activity), people in sorted(totals.items())
    )


def _aggregate_types(inputs: CheckedInputs, aggregates: HourlyAggregates) -> None:
    """Closed aggregate shapes and keys; no person row or record-key namespace."""
    if type(inputs) is not CheckedInputs or type(aggregates) is not HourlyAggregates:
        raise MobilityRefusal("person_row")
    _check_rows(aggregates.presence, aggregates.flows)
    typed_rows(aggregates.half_hours, HalfHourPresence)
    if not inputs.gate.admitted:
        raise MobilityRefusal("rules_late")
    if aggregates.aggregate_splits is not None:
        if type(aggregates.aggregate_splits) is not AggregateSplits:
            raise MobilityRefusal("person_row")
        # An hourly source has no generator-only half-hour diagnostics. Never
        # invent event slots or contribution maps to satisfy a generator check.
        if any(
            (
                aggregates.computed,
                aggregates.event_grid,
                aggregates.half_hours,
                aggregates.home_people,
                aggregates.flow_people,
                aggregates.dropped_zones,
                aggregates.withheld_flow_rows,
            )
        ):
            raise MobilityRefusal("hourly_diagnostics")
    frame = tuple(
        row for row in inputs._frame if row.resolution in PRESENCE_RESOLUTIONS
    )
    known_cells = {row.cell for row in frame}
    known_flows = {row.flow_cell for row in frame}
    if any(row.cell not in known_cells for row in aggregates.presence) or any(
        flow.origin_cell not in known_flows or flow.destination_cell not in known_flows
        for flow in aggregates.flows
    ):
        raise MobilityRefusal("outside_frame")
    known_zones = {row.zone for row in inputs.stocks}
    presence_keys = {_presence_key(row) for row in aggregates.presence}
    flow_keys = {_flow_key(row) for row in aggregates.flows}
    for mapping, length, parents in (
        (aggregates.home_people, 4, presence_keys),
        (aggregates.flow_people, 5, flow_keys),
    ):
        typed_mapping(mapping)
        for key, parts in mapping.items():
            if type(key) is not tuple or len(key) != length or key not in parents:
                raise MobilityRefusal("joining_key")
            _check_contributions(parts, inputs.nationality)
            if any(
                zone not in known_zones for zones in parts.values() for zone in zones
            ):
                raise MobilityRefusal("joining_key")
    whole(aggregates.withheld_flow_rows)
    if type(aggregates.dropped_zones) is not tuple or any(
        type(zone) is not str or zone not in known_zones
        for zone in aggregates.dropped_zones
    ):
        raise MobilityRefusal("joining_key")
    _event_diagnostics(aggregates)


def _event_diagnostics(aggregates: HourlyAggregates) -> None:
    """Computed event slots and the grid must describe the same generator run."""
    if type(aggregates.computed) is not frozenset or any(
        type(key) is not tuple
        or len(key) != 4
        or type(key[2]) is not int
        or not 0 <= key[2] < HALF_HOURS
        or key[3] not in ACTIVITY_SEGMENTS
        for key in aggregates.computed
    ):
        raise MobilityRefusal("event_slot_missing")
    expected_events = _labels_from_computation(event_computation_keys())
    if (
        aggregates.aggregate_splits is None
        and set(aggregates.event_grid) != expected_events
    ) or any(
        number(value) < 0 for value in typed_mapping(aggregates.event_grid).values()
    ):
        raise MobilityRefusal("event_slot_missing")


def _split_shapes(
    inputs: CheckedInputs,
    presence: tuple[SplitCount, ...],
    flows: tuple[SplitCount, ...],
) -> None:
    """Validate both split producers before the same conservation and retention."""
    allowed = {
        "age_band": {*AGE_BANDS, "other"},
        "gender": set(GENDER_VALUES),
        "nationality_group": {row.group for row in inputs.nationality}
        | {"international_visitors", "other"},
    }
    for rows, flow in ((presence, False), (flows, True)):
        for row in typed_rows(rows, SplitCount):
            if (
                (
                    flow
                    and (
                        row.cell is not None
                        or type(row.origin_cell) is not int
                        or type(row.destination_cell) is not int
                    )
                )
                or (
                    not flow
                    and (
                        type(row.cell) is not int
                        or row.origin_cell is not None
                        or row.destination_cell is not None
                    )
                )
                or row.day_type not in FEED_DAYS
                or row.hour >= HOURS
                or row.split_value not in allowed.get(row.split_kind, set())
                or row.count < 0
            ):
                raise MobilityRefusal("split_shape")


def _presence_key(row: PresenceCount | SplitCount) -> tuple[int | None, str, bool, int]:
    return row.cell, row.day_type, row.summer, row.hour


def _flow_key(
    row: FlowCount | SplitCount,
) -> tuple[int | None, int | None, str, bool, int]:
    return row.origin_cell, row.destination_cell, row.day_type, row.summer, row.hour


def _split_totals(
    presence: tuple[PresenceCount, ...],
    flows: tuple[FlowCount, ...],
    presence_splits: tuple[SplitCount, ...],
    flow_splits: tuple[SplitCount, ...],
) -> None:
    """Feed projection conservation, including every below-minimum value (DAT-169)."""
    parents: dict[tuple[object, ...], tuple[Decimal, int]] = {}
    for row in presence:
        key: tuple[object, ...] = ("presence", *_presence_key(row))
        total, panel = parents.get(key, (Decimal(0), 0))
        parents[key] = EXACT.add(total, row.expanded), panel + row.panel_devices
    for flow in flows:
        parents[("flow", *_flow_key(flow))] = flow.expanded, flow.panel_devices
    totals: dict[tuple[object, ...], tuple[Decimal, int]] = {}
    seen: set[tuple[object, ...]] = set()
    for split in (*presence_splits, *flow_splits):
        parent: tuple[object, ...] = (
            ("presence", *_presence_key(split))
            if split.cell is not None
            else ("flow", *_flow_key(split))
        )
        key = (*parent, split.split_kind)
        value_key = (*key, split.split_value)
        if parent not in parents or value_key in seen:
            raise MobilityRefusal("split_total_mismatch")
        seen.add(value_key)
        total, panel = totals.get(key, (Decimal(0), 0))
        totals[key] = EXACT.add(total, split.count), panel + split.panel_devices
    for parent, expected in parents.items():
        if expected[0] == 0 or expected[1] == 0:
            continue
        for kind in SPLIT_KINDS:
            if totals.get((*parent, kind)) != expected:
                raise MobilityRefusal("split_total_mismatch")


def _kept_parents(
    presence: tuple[PresenceCount, ...],
    flows: tuple[FlowCount, ...],
    presence_splits: tuple[SplitCount, ...],
    flow_splits: tuple[SplitCount, ...],
) -> None:
    grouped: dict[tuple[object, ...], set[str]] = defaultdict(set)
    for row in presence:
        grouped[_presence_key(row)].add(row.segment)
    kept = {key for key, segments in grouped.items() if segments == set(FEED_SEGMENTS)}
    kept_flows = {_flow_key(flow) for flow in flows}
    if any(_presence_key(split) not in kept for split in presence_splits) or any(
        _flow_key(split) not in kept_flows for split in flow_splits
    ):
        raise MobilityRefusal("split_parent_omitted")
