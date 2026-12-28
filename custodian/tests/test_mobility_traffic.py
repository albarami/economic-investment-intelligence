"""S4-T08 vehicle conversion and assignment on invented aggregates."""

from collections import UserString
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from types import SimpleNamespace

import pytest
from custodian.tests.mobility_fixtures import FLOW_A, FLOW_B, one_zone_request
from custodian.tests.traffic_fixtures import parameters, roads
from hypothesis import example, given
from hypothesis import strategies as st

from eii_custodian.assignment_spike.delay import delay_factor, link_speed, whole_speed
from eii_custodian.assignment_spike.params import (
    CLASSES,
    ENGINE_MAX_KPH,
    ENGINE_MIN_KPH,
)
from eii_custodian.mobility.models import FlowCount, MobilityRefusal


def test_vehicle_trip_conversion_feeds_congestion_plausibility():
    from eii_custodian.mobility.traffic import (
        VehicleConversion,
        convert_vehicle_trips,
        require_congestion_plausibility,
    )

    people = (
        FlowCount(FLOW_A, FLOW_B, "weekday", False, 18, 100, Decimal(1000)),
        FlowCount(FLOW_B, FLOW_A, "weekday", False, 18, 100, Decimal(1000)),
    )
    converted = convert_vehicle_trips(people, VehicleConversion(Fraction(1, 2)))
    assert converted.rows[0].estimate == 500
    result = require_congestion_plausibility(
        converted,
        roads(),
        parameters(),
        Fraction(4, 5),
    )
    assert result.simulated_ratio == Fraction(4, 5)
    assert result.published_ratio == Fraction(4, 5)
    assert result.vehicle_trips is converted


def test_build_seam_cannot_skip_the_congestion_check(tmp_path):
    from custodian.tests.mobility_fixtures import two_zone_request

    from eii_custodian.mobility.traffic import VehicleConversion, build_traffic_flows

    request = two_zone_request(tmp_path)
    with pytest.raises(MobilityRefusal, match=r"^congestion_plausibility$"):
        build_traffic_flows(
            request, VehicleConversion(Fraction(1, 2)), roads(), parameters(), None
        )
    with pytest.raises(MobilityRefusal, match=r"^congestion_plausibility$"):
        build_traffic_flows(
            request,
            VehicleConversion(Fraction(1, 2)),
            roads(),
            parameters(),
            Fraction(1, 100),
        )


def test_conversion_preserves_person_split_counts(tmp_path):
    from eii_custodian.mobility.cube import build_presence
    from eii_custodian.mobility.traffic import VehicleConversion, convert_vehicle_trips

    people = build_presence(one_zone_request(tmp_path))
    splits = people.flow_splits
    converted = convert_vehicle_trips(people.flows, VehicleConversion(Fraction(1, 2)))
    assert people.flow_splits == splits
    assert splits
    assert tuple(row.expanded for row in people.flows) == tuple(
        row.estimate * 2 for row in converted.rows
    )


@given(
    volume=st.fractions(0, 10**6, max_denominator=1000),
    road_class=st.sampled_from(sorted(CLASSES)),
    capacity=st.integers(1, 5000),
    speed=st.integers(40, ENGINE_MAX_KPH),
    floor=st.integers(ENGINE_MIN_KPH, 40),
    alpha=st.fractions(Fraction(1, 100), 2, max_denominator=100),
    beta=st.integers(1, 6),
)
@example(Fraction(5000), "primary", 1000, 60, 10, Fraction(1), 2)
def test_link_speed_matches_inline_assignment(
    volume, road_class, capacity, speed, floor, alpha, beta
):
    config = replace(
        parameters(),
        alpha=alpha,
        beta=beta,
        speeds={road_class: Fraction(speed)},
        capacities={road_class: Fraction(capacity)},
        speed_floor_kph=Fraction(floor),
    )
    # The original assignment rounded half up before enforcing the speed floor.
    factor = delay_factor(volume, config.capacities[road_class], config)
    expected = max(
        config.speed_floor_kph,
        Fraction(whole_speed(config.speeds[road_class] / factor)),
    )
    actual = link_speed(volume, road_class, config)
    assert type(actual) is Fraction
    assert actual == expected


def test_conversion_requires_a_typed_ratio():
    from eii_custodian.mobility.traffic import VehicleConversion, convert_vehicle_trips

    ratio = VehicleConversion(Fraction(1, 2))
    lookalike = SimpleNamespace(**vars(ratio))
    with pytest.raises(MobilityRefusal, match=r"^vehicle_conversion_missing$"):
        convert_vehicle_trips((), lookalike)


def test_free_flow_does_not_mask_invalid_inputs():
    from eii_custodian.mobility.traffic import (
        VehicleConversion,
        convert_vehicle_trips,
        require_congestion_plausibility,
    )

    person = FlowCount(FLOW_A, FLOW_B, "weekday", False, 18, 100, Decimal(0))
    trips = convert_vehicle_trips((person,), VehicleConversion(Fraction(1, 2)))
    row = trips.rows[0]
    network, config, reference = roads(), parameters(), Fraction(1)
    result = require_congestion_plausibility(trips, network, config, reference)
    assert result.simulated_ratio == reference

    with pytest.raises(MobilityRefusal, match=r"^schema_missing$"):
        require_congestion_plausibility(
            trips, network, SimpleNamespace(**vars(config)), reference
        )
    alias = replace(row, origin=UserString(row.origin))
    with pytest.raises(MobilityRefusal, match=r"^schema_missing$"):
        require_congestion_plausibility(
            replace(trips, rows=(alias,)), network, config, reference
        )
    with pytest.raises(MobilityRefusal, match=r"^congestion_plausibility$"):
        require_congestion_plausibility(trips, network, config, 1)
    summer = replace(trips, rows=(replace(row, summer=True),))
    with pytest.raises(MobilityRefusal, match=r"^congestion_plausibility$"):
        require_congestion_plausibility(summer, network, config, reference)
