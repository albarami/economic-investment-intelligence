"""Closed refusals and exact-rational properties for aggregate vehicle trips."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest
from custodian.tests.mobility_fixtures import FLOW_A, FLOW_B
from custodian.tests.traffic_fixtures import parameters, roads
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.assignment_spike.inputs import Flow
from eii_custodian.mobility.models import FlowCount, MobilityRefusal
from eii_custodian.mobility.traffic import (
    VehicleConversion,
    VehicleTrips,
    convert_vehicle_trips,
    require_congestion_plausibility,
)


def person(**changes):
    return replace(
        FlowCount(FLOW_A, FLOW_B, "weekday", False, 18, 100, Decimal(1000)), **changes
    )


def vehicles():
    return convert_vehicle_trips(
        (person(), person(origin_cell=FLOW_B, destination_cell=FLOW_A)),
        VehicleConversion(Fraction(1, 2)),
    )


@pytest.mark.parametrize(
    "conversion,reason",
    [
        (None, "vehicle_conversion_missing"),
        (VehicleConversion(Fraction(0)), "invalid_probability"),
        (VehicleConversion(Fraction(-1)), "invalid_probability"),
        (VehicleConversion(Fraction(2)), "invalid_probability"),
        (
            VehicleConversion(Fraction(1, 2), "person trips per vehicle trip"),
            "invalid_probability",
        ),
        (VehicleConversion(Decimal("0.5")), "invalid_probability"),
    ],
)
def test_conversion_configuration(conversion, reason):
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        convert_vehicle_trips((person(),), conversion)


@pytest.mark.parametrize(
    "rows", [[], (object(),), (Flow("71", "72", "weekday", 18, False, Fraction(1)),)]
)
def test_conversion_refuses_other_row_units(rows):
    with pytest.raises(MobilityRefusal, match=r"^flow_unit_not_vehicle_trips$"):
        convert_vehicle_trips(rows, VehicleConversion(Fraction(1, 2)))


def test_conversion_refuses_wrong_unit_label():
    with pytest.raises(MobilityRefusal, match=r"^flow_unit_not_vehicle_trips$"):
        convert_vehicle_trips(
            (person(),),
            VehicleConversion(Fraction(1, 2)),
            unit="vehicle trips per hour",
        )


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"expanded": "1000"}, "schema_missing"),
        ({"origin_cell": []}, "schema_missing"),
        ({"destination_cell": True}, "schema_missing"),
        ({"expanded": Decimal(-1)}, "negative_count"),
        ({"expanded": Decimal("NaN")}, "negative_count"),
        ({"expanded": Decimal("Infinity")}, "negative_count"),
        ({"hour": -1}, "unknown_enum"),
        ({"hour": 24}, "unknown_enum"),
        ({"hour": True}, "unknown_enum"),
        ({"day_type": "SYN-unknown"}, "unknown_enum"),
        ({"summer": 1}, "unknown_enum"),
    ],
)
def test_person_row_refusals(change, reason):
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        convert_vehicle_trips((person(**change),), VehicleConversion(Fraction(1, 2)))


def test_duplicate_person_key():
    with pytest.raises(MobilityRefusal, match=r"^duplicate_key$"):
        convert_vehicle_trips((person(), person()), VehicleConversion(Fraction(1, 2)))


@pytest.mark.parametrize(
    "value",
    [
        (person(),),
        replace(vehicles(), unit="person trips per hour"),
        VehicleTrips((person(),), VehicleConversion(Fraction(1, 2))),
    ],
)
def test_gate_refuses_person_units(value):
    with pytest.raises(MobilityRefusal, match=r"^flow_unit_not_vehicle_trips$"):
        require_congestion_plausibility(value, roads(), parameters(), Fraction(4, 5))


@pytest.mark.parametrize("reference", [None, Fraction(0), Fraction(2), Decimal("0.8")])
def test_gate_missing_or_invalid_reference(reference):
    with pytest.raises(MobilityRefusal, match=r"^congestion_plausibility$"):
        require_congestion_plausibility(vehicles(), roads(), parameters(), reference)


def test_gate_empty_trips():
    empty = convert_vehicle_trips((), VehicleConversion(Fraction(1, 2)))
    with pytest.raises(MobilityRefusal, match=r"^congestion_plausibility$"):
        require_congestion_plausibility(empty, roads(), parameters(), Fraction(4, 5))


def test_gate_no_motorway_or_primary():
    network = roads()
    network = replace(
        network,
        links=tuple(replace(link, road_class="secondary") for link in network.links),
    )
    config = replace(
        parameters(),
        speeds={"secondary": Fraction(60)},
        capacities={"secondary": Fraction(1000)},
    )
    with pytest.raises(MobilityRefusal, match=r"^congestion_plausibility$"):
        require_congestion_plausibility(vehicles(), network, config, Fraction(4, 5))


def test_gate_no_regular_weekday():
    converted = convert_vehicle_trips(
        (person(summer=True),), VehicleConversion(Fraction(1, 2))
    )
    with pytest.raises(MobilityRefusal, match=r"^congestion_plausibility$"):
        require_congestion_plausibility(
            converted, roads(), parameters(), Fraction(4, 5)
        )


def test_gate_failing_comparison():
    with pytest.raises(MobilityRefusal, match=r"^congestion_plausibility$"):
        require_congestion_plausibility(
            vehicles(), roads(), parameters(), Fraction(1, 2)
        )


@pytest.mark.parametrize("reference", [Fraction(7, 10), Fraction(9, 10)])
def test_gate_inclusive_tolerance(reference):
    assert require_congestion_plausibility(
        vehicles(), roads(), parameters(), reference
    ).simulated_ratio == Fraction(4, 5)


@pytest.mark.parametrize("reference", [Fraction(699, 1000), Fraction(901, 1000)])
def test_gate_beyond_tolerance(reference):
    with pytest.raises(MobilityRefusal, match=r"^congestion_plausibility$"):
        require_congestion_plausibility(vehicles(), roads(), parameters(), reference)


@st.composite
def conversions(draw):
    denominator = draw(st.integers(1, 10000))
    numerator = draw(st.integers(1, denominator))
    return VehicleConversion(Fraction(numerator, denominator))


@given(st.lists(st.integers(0, 10**9), max_size=24), conversions())
def test_generated_trip_tables_preserve_exact_units(counts, conversion):
    people = tuple(
        person(hour=hour, expanded=Decimal(count).scaleb(-2))
        for hour, count in enumerate(counts)
    )
    produced = convert_vehicle_trips(people, conversion)
    assert len(produced.rows) == len(people)
    for row, count in zip(produced.rows, counts, strict=True):
        # Integer cross-multiplication oracle; no Decimal context or binary float.
        assert (
            row.estimate * conversion.ratio.denominator * 100
            == count * conversion.ratio.numerator
        )
    assert convert_vehicle_trips(tuple(reversed(people)), conversion).rows == tuple(
        reversed(produced.rows)
    )


def test_fraction_conversion_ignores_decimal_rounding_context():
    from decimal import localcontext

    with localcontext() as context:
        context.prec = 2
        converted = convert_vehicle_trips(
            (person(expanded=Decimal("123456789.123456789")),),
            VehicleConversion(Fraction(2, 3)),
        )
    assert converted.rows[0].estimate * 3 == Fraction("123456789.123456789") * 2


def test_zero_traffic_ties_are_free_flow():
    trips = convert_vehicle_trips(
        (person(expanded=Decimal(0)),), VehicleConversion(Fraction(1, 2))
    )
    assert (
        require_congestion_plausibility(
            trips, roads(), parameters(), Fraction(1)
        ).simulated_ratio
        == 1
    )


def test_unequal_road_lengths_use_length_weights():
    network = roads()
    network = replace(
        network,
        links=(network.links[0], replace(network.links[1], length_m=Fraction(3000))),
    )
    trips = convert_vehicle_trips((person(),), VehicleConversion(Fraction(1, 2)))
    assert require_congestion_plausibility(
        trips, network, parameters(), Fraction(16, 17)
    ).simulated_ratio == Fraction(16, 17)


def test_congestion_floor_and_order():
    trips = convert_vehicle_trips(
        (
            person(expanded=Decimal(10000)),
            person(
                origin_cell=FLOW_B, destination_cell=FLOW_A, expanded=Decimal(10000)
            ),
        ),
        VehicleConversion(Fraction(1, 2)),
    )
    first = require_congestion_plausibility(
        trips, roads(), parameters(), Fraction(1, 6)
    )
    reversed_trips = replace(trips, rows=tuple(reversed(trips.rows)))
    second = require_congestion_plausibility(
        reversed_trips, roads(), parameters(), Fraction(1, 6)
    )
    assert first.simulated_ratio == second.simulated_ratio == Fraction(1, 6)


@pytest.mark.parametrize(
    "conversion",
    [
        None,
        replace(
            VehicleConversion(Fraction(1, 2)), unit="person trips per vehicle trip"
        ),
        VehicleConversion(Decimal("0.5")),
        VehicleConversion(Fraction(0)),
        VehicleConversion(Fraction(-1)),
        VehicleConversion(Fraction(2)),
    ],
    ids=["missing", "unit", "ratio-type", "zero", "negative", "above-one"],
)
def test_direct_gate_conversion_values(conversion):
    trips = replace(vehicles(), conversion=conversion)
    with pytest.raises(MobilityRefusal, match=r"^flow_unit_not_vehicle_trips$"):
        require_congestion_plausibility(trips, roads(), parameters(), Fraction(4, 5))


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"estimate": Decimal(500)}, "negative_count"),
        ({"estimate": Fraction(-5000)}, "negative_count"),
        ({"hour": "18"}, "unknown_enum"),
        ({"hour": True}, "unknown_enum"),
        ({"hour": -1}, "unknown_enum"),
        ({"hour": 24}, "unknown_enum"),
        ({"day_type": "SYN-unknown"}, "unknown_enum"),
        ({"summer": 0}, "unknown_enum"),
    ],
    ids=[
        "estimate-type",
        "negative",
        "hour-type",
        "hour-bool",
        "hour-low",
        "hour-high",
        "day",
        "summer",
    ],
)
def test_direct_gate_row_values(change, reason):
    trips = vehicles()
    trips = replace(trips, rows=(replace(trips.rows[0], **change), *trips.rows[1:]))
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        require_congestion_plausibility(trips, roads(), parameters(), Fraction(4, 5))


@pytest.mark.parametrize("field", ["origin", "destination"])
def test_direct_gate_unknown_unit(field):
    trips = vehicles()
    trips = replace(
        trips, rows=(replace(trips.rows[0], **{field: "SYN-unknown"}), *trips.rows[1:])
    )
    with pytest.raises(MobilityRefusal, match=r"^schema_missing$"):
        require_congestion_plausibility(trips, roads(), parameters(), Fraction(4, 5))


@pytest.mark.parametrize("field", ["roads", "parameters"])
def test_direct_gate_missing_schema(field):
    network, config = roads(), parameters()
    if field == "roads":
        network = None
    else:
        config = None
    with pytest.raises(MobilityRefusal, match=r"^schema_missing$"):
        require_congestion_plausibility(vehicles(), network, config, Fraction(4, 5))


@pytest.mark.parametrize("road_class", ["primary", "motorway"])
@pytest.mark.parametrize("field", ["speeds", "capacities"])
def test_direct_gate_missing_class_configuration(road_class, field):
    network = roads()
    network = replace(
        network,
        links=tuple(replace(link, road_class=road_class) for link in network.links),
    )
    config = replace(
        parameters(),
        speeds={road_class: Fraction(60)},
        capacities={road_class: Fraction(1000)},
    )
    config = replace(config, **{field: {}})
    with pytest.raises(MobilityRefusal, match=r"^schema_missing$"):
        require_congestion_plausibility(vehicles(), network, config, Fraction(4, 5))


def traffic_schema(path, value):
    """Change one leaf or container of the otherwise valid assignment fixture."""
    network, config = roads(), parameters()
    if path.startswith("link."):
        link = replace(network.links[0], **{path.removeprefix("link."): value})
        return replace(network, links=(link, network.links[1])), config
    if path == "link":
        return replace(network, links=(value, network.links[1])), config
    if path in {"links", "units"}:
        return replace(network, **{path: value}), config
    if "." in path:
        field, key = path.split(".")
        return network, replace(config, **{field: {key: value}})
    return network, replace(config, **{path: value})


def test_direct_gate_zero_speed_floor_under_heavy_load():
    trips = convert_vehicle_trips(
        (person(expanded=Decimal(10**7)),), VehicleConversion(Fraction(1, 2))
    )
    reference = Fraction(2, 7)
    assert (
        require_congestion_plausibility(
            trips, roads(), parameters(), reference
        ).simulated_ratio
        == reference
    )
    with pytest.raises(MobilityRefusal, match=r"^schema_missing$"):
        require_congestion_plausibility(
            trips,
            roads(),
            replace(parameters(), speed_floor_kph=Fraction(0)),
            reference,
        )


@pytest.mark.parametrize("path", ["speeds.primary", "capacities.primary"])
@pytest.mark.parametrize("zero", [Fraction(0), 0], ids=["fraction", "integer"])
def test_direct_gate_zero_class_value(path, zero):
    network, config = traffic_schema(path, zero)
    with pytest.raises(MobilityRefusal, match=r"^schema_missing$"):
        require_congestion_plausibility(vehicles(), network, config, Fraction(4, 5))


def test_direct_gate_negative_link_length():
    network, config = traffic_schema("link.length_m", Fraction(-500))
    with pytest.raises(MobilityRefusal, match=r"^schema_missing$"):
        require_congestion_plausibility(vehicles(), network, config, Fraction(4, 5))


@pytest.mark.parametrize(
    "path",
    [
        "link",
        "link.road_class",
        "link.id",
        "link.length_m",
        "links",
        "units",
        "speeds",
        "capacities",
        "speeds.primary",
        "capacities.primary",
        "speed_floor_kph",
        "alpha",
        "beta",
    ],
)
@pytest.mark.parametrize("value", [{"toString": None}, 7, None, []])
def test_direct_gate_hostile_schema_leaves(path, value):
    network, config = traffic_schema(path, value)
    if path == "beta" and value == 7:
        assert require_congestion_plausibility(vehicles(), network, config, Fraction(1))
    else:
        with pytest.raises(MobilityRefusal, match=r"^schema_missing$"):
            require_congestion_plausibility(vehicles(), network, config, Fraction(4, 5))


@pytest.mark.parametrize(
    "path",
    [
        "speed_floor_kph",
        "link.length_m",
        "speeds.primary",
        "capacities.primary",
        "alpha",
    ],
)
@given(st.fractions(max_value=0))
def test_direct_gate_generated_nonpositive_quantities(path, value):
    network, config = traffic_schema(path, value)
    with pytest.raises(MobilityRefusal, match=r"^schema_missing$"):
        require_congestion_plausibility(vehicles(), network, config, Fraction(4, 5))


@pytest.mark.parametrize("beta", [0, -1, True, Fraction(2)])
def test_direct_gate_invalid_delay_exponent(beta):
    with pytest.raises(MobilityRefusal, match=r"^schema_missing$"):
        require_congestion_plausibility(
            vehicles(), roads(), replace(parameters(), beta=beta), Fraction(4, 5)
        )


def test_direct_gate_zero_delay_factor():
    with pytest.raises(MobilityRefusal, match=r"^schema_missing$"):
        require_congestion_plausibility(
            vehicles(),
            roads(),
            replace(parameters(), alpha=Fraction(-4)),
            Fraction(4, 5),
        )


def test_direct_gate_disconnected_path():
    network = roads()
    network = replace(network, links=(network.links[0],))
    with pytest.raises(MobilityRefusal, match=r"^congestion_plausibility$"):
        require_congestion_plausibility(
            vehicles(), network, parameters(), Fraction(4, 5)
        )


def test_network_speed_is_length_over_time():
    trips = convert_vehicle_trips(
        (person(expanded=Decimal(10000)),), VehicleConversion(Fraction(1, 2))
    )
    result = require_congestion_plausibility(
        trips, roads(), parameters(), Fraction(2, 7)
    )
    # Equal lengths at 60 and 10 km/h: exact network speed is 120/7 km/h.
    assert result.simulated_ratio * 60 == Fraction(120, 7)


@given(
    st.builds(Fraction, st.integers(min_value=1), st.integers(min_value=1)),
    st.builds(Fraction, st.integers(min_value=1), st.integers(min_value=1)),
)
def test_network_distance_obeys_travel_time_oracle(slow_length, fast_length):
    network = roads()
    network = replace(
        network,
        links=(
            replace(network.links[0], length_m=Fraction(slow_length)),
            replace(network.links[1], length_m=Fraction(fast_length)),
        ),
    )
    trips = convert_vehicle_trips(
        (person(expanded=Decimal(10000)),), VehicleConversion(Fraction(1, 2))
    )
    # In one hour the slow/fast links cover 10/60 km. Cross-multiplication
    # compares the ratio with that time budget without rounding a mean speed.
    expected = Fraction(slow_length + fast_length, 6 * slow_length + fast_length)
    result = require_congestion_plausibility(trips, network, parameters(), expected)
    assert (
        result.simulated_ratio * (6 * slow_length + fast_length)
        == slow_length + fast_length
    )
    reversed_network = replace(network, links=tuple(reversed(network.links)))
    assert (
        require_congestion_plausibility(trips, reversed_network, parameters(), expected)
        == result
    )


@pytest.mark.parametrize("field", ["origin", "destination"])
@pytest.mark.parametrize("value", [{"toString": None}, 7, None, []])
def test_direct_gate_hostile_unit(field, value):
    trips = vehicles()
    trips = replace(
        trips, rows=(replace(trips.rows[0], **{field: value}), *trips.rows[1:])
    )
    with pytest.raises(MobilityRefusal, match=r"^schema_missing$"):
        require_congestion_plausibility(trips, roads(), parameters(), Fraction(4, 5))


def test_direct_gate_nonmajor_link_missing_speed():
    network = roads()
    network = replace(
        network,
        links=(
            *network.links,
            replace(network.links[0], id="SYN-secondary", road_class="secondary"),
        ),
    )
    with pytest.raises(MobilityRefusal, match=r"^schema_missing$"):
        require_congestion_plausibility(
            vehicles(), network, parameters(), Fraction(4, 5)
        )


@pytest.mark.parametrize("field", ["hour", "day_type", "summer"])
@pytest.mark.parametrize("value", [{"toString": None}, 7, None, []])
def test_conversion_hostile_clock(field, value):
    row = person(**{field: value})
    if field == "hour" and value == 7:
        assert (
            convert_vehicle_trips((row,), VehicleConversion(Fraction(1, 2)))
            .rows[0]
            .hour
            == 7
        )
    else:
        with pytest.raises(MobilityRefusal, match=r"^unknown_enum$"):
            convert_vehicle_trips((row,), VehicleConversion(Fraction(1, 2)))


@pytest.mark.parametrize(
    "single,path",
    [
        (single, path)
        for single in (False, True)
        for path in (
            ["unit", "rows", "conversion", "conversion.unit", "conversion.ratio"]
            + [
                f"row.{index}.{field}"
                for index in range(1 if single else 2)
                for field in Flow.__dataclass_fields__
            ]
        )
    ],
)
@pytest.mark.parametrize("value", [{"toString": None}, 7, None, []])
def test_vehicle_boundary_hostile_leaves(single, path, value):
    trips = vehicles()
    if single:
        trips = replace(trips, rows=trips.rows[:1])
    field = path.split(".")[-1]
    if path.startswith("row."):
        rows = list(trips.rows)
        index = int(path.split(".")[1])
        rows[index] = replace(rows[index], **{field: value})
        trips = replace(trips, rows=tuple(rows))
    elif path.startswith("conversion."):
        trips = replace(trips, conversion=replace(trips.conversion, **{field: value}))
    else:
        trips = replace(trips, **{path: value})
    if field == "hour" and value == 7:
        assert require_congestion_plausibility(
            trips, roads(), parameters(), Fraction(4, 5)
        )
    else:
        reason = (
            "schema_missing"
            if field in {"origin", "destination"}
            else "negative_count"
            if field == "estimate"
            else "unknown_enum"
            if field in {"day_type", "hour", "summer"}
            else "flow_unit_not_vehicle_trips"
        )
        with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
            require_congestion_plausibility(
                trips, roads(), parameters(), Fraction(4, 5)
            )
