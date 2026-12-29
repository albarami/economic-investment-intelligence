"""C1: one shared finalizer, planted event/split/record failures, cube fingerprint."""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import asdict, is_dataclass, replace
from decimal import Decimal

import pytest
from custodian.tests.mobility_fixtures import one_zone_request

from eii_custodian.mobility.models import MobilityRefusal


def result_digest(result):
    def plain(value):
        if is_dataclass(value):
            return plain(asdict(value))
        if isinstance(value, Mapping):
            return {str(k): plain(v) for k, v in value.items()}
        if isinstance(value, (tuple, list)):
            return [plain(v) for v in value]
        if isinstance(value, Decimal):
            return str(value)
        return value

    return hashlib.sha256(
        json.dumps(plain(vars(result)), sort_keys=True).encode()
    ).hexdigest()


def fixture_aggregates(tmp_path):
    from eii_custodian.mobility.feed import event_computation_keys
    from eii_custodian.mobility.finalize import EVENT_SOURCES
    from eii_custodian.mobility.inputs import admit_inputs
    from eii_custodian.mobility.models import (
        ACTIVITY_SEGMENTS,
        FlowCount,
        HourlyAggregates,
        PresenceCount,
    )

    inputs = admit_inputs(one_zone_request(tmp_path))
    presence = tuple(
        PresenceCount(101, "weekday", False, 0, segment, 20, Decimal("200.00"))
        for segment in ("resident", "worker", "visitor")
    )
    # A positive one-device gender/age value must remain inside this kept custodian cell.
    parts = {
        "resident": {"zone-alpha": Decimal(400)},
        "visitor": {"zone-alpha": Decimal(200)},
    }
    grid = {
        (label, activity, slot): Decimal(0)
        for _day, _season, label in EVENT_SOURCES
        for activity in ACTIVITY_SEGMENTS
        for slot in range(48)
    }
    return inputs, HourlyAggregates(
        presence,
        (FlowCount(71, 71, "weekday", False, 0, 20, Decimal("200.00")),),
        {(101, "weekday", False, 0): parts},
        {(71, 71, "weekday", False, 0): parts},
        frozenset(event_computation_keys()),
        grid,
        (),
        (),
        0,
    )


def test_finalizer_event_and_person_plants(tmp_path):
    from eii_custodian.mobility.finalize import finalize_aggregates

    inputs, aggregates = fixture_aggregates(tmp_path)
    assert finalize_aggregates(inputs, aggregates).presence
    for plant, reason in zip(
        (
            replace(
                aggregates,
                computed=aggregates.computed - {next(iter(aggregates.computed))},
            ),
            replace(aggregates, event_grid={}),
            replace(aggregates, presence=({"person_id": "SYN-person"},)),
            replace(
                aggregates,
                home_people={
                    (101, "weekday", False, 0): {
                        "worker_id": {"zone-alpha": Decimal(600)}
                    }
                },
            ),
        ),
        ("event_slot_missing", "event_slot_missing", "person_row", "joining_key"),
        strict=True,
    ):
        with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
            finalize_aggregates(inputs, plant)


def test_finalizer_keeps_small_splits_and_omits_incomplete_parent(tmp_path):
    from eii_custodian.mobility.finalize import finalize_aggregates

    inputs, aggregates = fixture_aggregates(tmp_path)
    result = finalize_aggregates(inputs, aggregates)
    assert any(row.panel_devices < result.minimum for row in result.presence_splits)
    for kind in ("age_band", "gender", "nationality_group"):
        assert sum(
            row.count for row in result.presence_splits if row.split_kind == kind
        ) == Decimal(600)
        assert (
            sum(
                row.panel_devices
                for row in result.presence_splits
                if row.split_kind == kind
            )
            == 60
        )
    incomplete = finalize_aggregates(
        inputs, replace(aggregates, presence=aggregates.presence[:-1])
    )
    assert incomplete.presence and not incomplete.presence_splits
    under = replace(
        aggregates,
        presence=tuple(replace(row, panel_devices=19) for row in aggregates.presence),
    )
    assert not finalize_aggregates(inputs, under).presence_splits


def test_premature_split_omission_is_detected(tmp_path, monkeypatch):
    from eii_custodian.mobility import finalize

    inputs, aggregates = fixture_aggregates(tmp_path)
    real = finalize.split_cells

    def plant(*args, **kwargs):
        presence, flows = real(*args, **kwargs)
        return tuple(row for row in presence if row.panel_devices >= 20), flows

    monkeypatch.setattr(finalize, "split_cells", plant)
    with pytest.raises(MobilityRefusal, match="split_total_mismatch"):
        finalize.finalize_aggregates(inputs, aggregates)


def test_split_on_omitted_parent_is_detected(tmp_path, monkeypatch):
    from eii_custodian.mobility import finalize
    from eii_custodian.mobility.panel import retain_feeds

    inputs, aggregates = fixture_aggregates(tmp_path)
    under = replace(
        aggregates,
        presence=tuple(replace(row, panel_devices=19) for row in aggregates.presence),
    )

    def plant(presence, flows, p_splits, f_splits, parameter_set):
        kept = retain_feeds(presence, flows, p_splits, f_splits, parameter_set)
        return replace(kept, presence_splits=tuple(p_splits))

    monkeypatch.setattr(finalize, "retain_feeds", plant)
    with pytest.raises(MobilityRefusal, match="split_parent_omitted"):
        finalize.finalize_aggregates(inputs, under)


@pytest.mark.parametrize(
    "plant",
    [
        "duplicate_presence",
        "duplicate_flow",
        "unknown_segment",
        "bad_cell",
        "bad_hour",
        "bad_day",
        "bool_panel",
        "negative_expanded",
        "flow_person",
        "half_person",
        "negative_withheld",
        "visitor_join_key",
        "bad_event_value",
        "extra_event",
        "bad_computed",
        "dropped_record_key",
    ],
)
def test_finalizer_closed_aggregate_plants(tmp_path, plant):
    from eii_custodian.mobility.finalize import finalize_aggregates

    inputs, aggregates = fixture_aggregates(tmp_path)
    if plant == "duplicate_presence":
        aggregates = replace(
            aggregates, presence=(*aggregates.presence, aggregates.presence[0])
        )
    if plant == "duplicate_flow":
        aggregates = replace(aggregates, flows=(*aggregates.flows, aggregates.flows[0]))
    changes = {
        "unknown_segment": {"segment": "person"},
        "bad_cell": {"cell": True},
        "bad_hour": {"hour": 24},
        "bad_day": {"day_type": "dated-day"},
        "bool_panel": {"panel_devices": True},
        "negative_expanded": {"expanded": Decimal(-1)},
    }
    if plant in changes:
        aggregates = replace(
            aggregates,
            presence=(
                replace(aggregates.presence[0], **changes[plant]),
                *aggregates.presence[1:],
            ),
        )
    if plant == "flow_person":
        aggregates = replace(aggregates, flows=({"worker_id": "SYN-worker"},))
    if plant == "half_person":
        aggregates = replace(aggregates, half_hours=({"person_id": "SYN-person"},))
    if plant == "negative_withheld":
        aggregates = replace(aggregates, withheld_flow_rows=-1)
    if plant == "visitor_join_key":
        aggregates = replace(
            aggregates,
            home_people={
                (101, "weekday", False, 0): {
                    "resident": {},
                    "visitor": {"worker_id": Decimal(600)},
                }
            },
        )
    if plant == "bad_event_value":
        aggregates = replace(
            aggregates, event_grid={key: Decimal(-1) for key in aggregates.event_grid}
        )
    if plant == "extra_event":
        aggregates = replace(
            aggregates,
            event_grid={
                **aggregates.event_grid,
                ("person_id", "student", 0): Decimal(1),
            },
        )
    if plant == "bad_computed":
        aggregates = replace(
            aggregates, computed=aggregates.computed | {("person_id",)}
        )
    if plant == "dropped_record_key":
        aggregates = replace(aggregates, dropped_zones=("worker_id",))
    reason = {
        "duplicate_presence": "repeated_row",
        "duplicate_flow": "repeated_row",
        "unknown_segment": "unknown_enum",
        "bad_cell": "input_shape",
        "bad_hour": "unknown_enum",
        "bad_day": "unknown_enum",
        "bool_panel": "input_shape",
        "negative_expanded": "negative_count",
        "flow_person": "person_row",
        "half_person": "person_row",
        "negative_withheld": "negative_count",
        "visitor_join_key": "joining_key",
        "bad_event_value": "event_slot_missing",
        "extra_event": "event_slot_missing",
        "bad_computed": "event_slot_missing",
        "dropped_record_key": "joining_key",
    }[plant]
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        finalize_aggregates(inputs, aggregates)


def test_finalizer_refuses_unadmitted_gate(tmp_path):
    from eii_custodian.mobility.finalize import finalize_aggregates

    inputs, aggregates = fixture_aggregates(tmp_path)
    with pytest.raises(MobilityRefusal, match="rules_late"):
        finalize_aggregates(
            replace(inputs, gate=replace(inputs.gate, admitted=False)), aggregates
        )


def test_the_sums_over_home_zones_lose_no_place():
    """Parts with more places than the usual precision add up exactly."""
    from eii_custodian.mobility.finalize import _half_hours

    parts = Decimal("6501." + "0" * 34 + "3"), Decimal("6500." + "9" * 34 + "7")
    odd = Decimal("0." + "0" * 34 + "1")
    presence = {
        ("national_day", "regular", 20, "office_worker", 101, zone): part
        for zone, part in zip("abc", (*parts, odd), strict=True)
    }
    exact = Decimal("13002." + "0" * 34 + "1")
    (row,) = _half_hours(presence)
    assert row.people == exact
