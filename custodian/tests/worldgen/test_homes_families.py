"""H5: invented family slots and mild within-group wage sorting."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration.fit import (
    PASS,
    CalibrationFitError,
    corr_cmp,
    f15_check,
    spearman_cmp,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.streams import RNG_STREAMS, stream
from eii_custodian.worldgen.population_weights import (
    SOURCE,
    BaseWeight,
    BaseWeights,
    Provenance,
)
from eii_custodian.worldgen.residence import families, public
from eii_custodian.worldgen.residence.classes import HousingClass
from eii_custodian.worldgen.residence.families import Home, Slot
from eii_custodian.worldgen.residence.parameters import GROUPS, read_parameters
from eii_custodian.worldgen.residence.public import Occupations, Prices

MANIFEST = Path(__file__).resolve().parents[2] / "worldgen/calibration_manifest.yaml"
BASE = read_parameters(MANIFEST)
SEEDS = st.text(alphabet="SYN-invented-abcdefgh", min_size=1, max_size=16)
OCCUPATION_PAIRS = (
    ("1", "Legislators_Senior_Officials_An"),
    ("2", "Professionals"),
    ("3", "Technicians_And_Associate_Profe"),
    ("4", "Clerks"),
    ("5", "Service_Workers_And_Shop_And_Ma"),
    ("6", "Skilled_Agricultural_And_Fisher"),
    ("7", "Craft_And_Related_Trades_Worker"),
    ("8", "Plant_And_Machine_Operators_And"),
    ("9", "Elementary_Occupations"),
)


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _occupation_row(zone="1", counts=None, other=17):
    values = {
        group: index + 10 for index, (group, _column) in enumerate(OCCUPATION_PAIRS)
    }
    values.update({} if counts is None else counts)
    attributes = {
        "ZONE_NO": int(zone),
        "MUNICIPAL_CODE": "SYN-municipality",
        "Muni_Name": "SYN-invented-zone",
        "OBJECTID": int(zone),
        "Shape__Area": 1,
        "Shape__Length": 1,
        "Pop_Aged__above__15": 500,
        "Other": other,
    }
    attributes.update({column: values[group] for group, column in OCCUPATION_PAIRS})
    return attributes


def _write_occupations(path, rows):
    path.write_text(
        json.dumps(
            {
                "count": len(rows),
                "features": [
                    {"attributes": row, "geometry": {"rings": []}} for row in rows
                ],
            }
        )
    )
    return path


def _read_occupations(path, rows, zones=("1",)):
    _write_occupations(path, rows)
    return public.read_occupations(path, _hash(path), zones)


def _occupations(weights, group="1"):
    counts = {}
    for zone, weight in weights.items():
        row = dict.fromkeys(GROUPS, 0)
        row[group] = weight
        counts[zone] = row
    return Occupations(counts, 0, 0, "SYN-invented-occupations")


def _base_weights(rows):
    materialized = tuple(
        BaseWeight(zone, cell, "residence", Decimal(str(weight)))
        for zone, cell, weight in rows
    )
    return BaseWeights(
        materialized,
        sum((row.weight for row in materialized), Decimal(0)),
        0,
        Decimal(0),
        Provenance(SOURCE, "2020", "SYN-grid", "SYN-manifest"),
    )


def _capacities(names=("M1",), family=100):
    return {
        name: {
            "family_housing": family,
            "labour_accommodation": 0,
            "institution": 0,
        }
        for name in names
    }


def _hand_case(labour_count):
    people = [f"SYN-hand-{index:02d}" for index in range(10)]
    classes = tuple(
        HousingClass(
            person,
            "labour_accommodation" if index < labour_count else "family_housing",
        )
        for index, person in enumerate(people)
    )
    groups = dict.fromkeys(people, "1")
    labour_zones = dict.fromkeys(people[:labour_count], "1")
    return classes, groups, labour_zones


def _hand_slots(labour_count=4, seed="SYN-hand-seed"):
    classes, groups, labour_zones = _hand_case(labour_count)
    return families.family_slots(
        classes,
        groups,
        labour_zones,
        _occupations({"1": 50, "2": 50}),
        {"1": "M1", "2": "M1"},
        _capacities(),
        _base_weights((("1", 101, 1), ("1", 103, 1), ("2", 102, 1), ("2", 104, 1))),
        BASE,
        seed,
    )


def _sorting_fixture():
    slots = []
    classes = []
    groups = {}
    pay = {}
    cell_districts = {}
    priced = {f"D{index:02d}": Decimal(1000 + index * 250) for index in range(1, 13)}
    for group_index, group in enumerate(GROUPS):
        for index in range(60):
            person = f"SYN-F-{group}-{index:03d}"
            cell = group_index * 1000 + index + 1
            if index < 48:
                district = f"D{index % 12 + 1:02d}"
                zone = str(index % 12 + 1)
            else:
                district = None
                zone = "99"
            slots.append(Slot(zone, group, cell))
            kind = "unknown" if index in {7, 29} else "family_housing"
            classes.append(HousingClass(person, kind))
            groups[person] = group
            if index != 11:
                pay[person] = Fraction(1000 + (index % 20) * 125 + group_index * 3)
            cell_districts[cell] = district
    prices = Prices(priced, 0, "2025", "residential", "SYN-invented-prices")
    return tuple(slots), tuple(classes), groups, pay, cell_districts, prices


def _sort(target="0.3", seed="SYN-sort-seed"):
    slots, classes, groups, pay, districts, prices = _sorting_fixture()
    parameters = replace(BASE, wage_sorting=target)
    return families.sort_homes(
        slots, classes, groups, pay, districts, prices, parameters, seed
    )


def _paired_values(result, fixture):
    _slots, classes, _groups, pay, districts, prices = fixture
    homes = {home.person_id: home.cell for home in result.homes}
    wages = []
    values = []
    for row in classes:
        if row.housing_class != "family_housing" or row.person_id not in pay:
            continue
        district = districts[homes[row.person_id]]
        if district is None or district not in prices.calculated_median_price_per_m2:
            continue
        wages.append(pay[row.person_id])
        values.append(Fraction(prices.calculated_median_price_per_m2[district]))
    return wages, values


def test_occupation_reader(tmp_path):
    path = tmp_path / "SYN-invented-occupations.json"
    row = _occupation_row()
    result = _read_occupations(path, [row])
    assert public.OCCUPATION_COLUMNS == dict(OCCUPATION_PAIRS)
    for group, column in OCCUPATION_PAIRS:
        assert result.counts["1"][group] == row[column]
    assert result.counts["1"]["unmapped"] == sum(
        row[column] for _group, column in OCCUPATION_PAIRS
    )
    partial = _read_occupations(
        path, [_occupation_row(counts={"1": None})], zones=("1", "2")
    )
    assert partial.empty_count == 1
    assert partial.absent_zone_count == 1
    assert partial.counts["1"]["1"] is None
    assert partial.counts["1"]["unmapped"] is None

    missing = tmp_path / "SYN-absent-occupations.json"
    with pytest.raises(WorldRefusal, match=r"^homes_occupation_missing$"):
        public.read_occupations(missing, "0" * 64, ("1",))
    _write_occupations(path, [row])
    with pytest.raises(WorldRefusal, match=r"^homes_occupation_hash$"):
        public.read_occupations(path, "0" * 64, ("1",))
    path.write_text("{}")
    with pytest.raises(WorldRefusal, match=r"^homes_occupation_shape$"):
        public.read_occupations(path, _hash(path), ("1",))
    with pytest.raises(WorldRefusal, match=r"^homes_occupation_shape$"):
        _read_occupations(path, [row, row])
    with pytest.raises(WorldRefusal, match=r"^homes_occupation_shape$"):
        _read_occupations(path, [_occupation_row(counts={"1": -1})])
    with pytest.raises(WorldRefusal, match=r"^homes_occupation_shape$"):
        _read_occupations(path, [_occupation_row(other=-1)])
    with pytest.raises(WorldRefusal, match=r"^homes_occupation_zone$"):
        _read_occupations(path, [_occupation_row(zone="3")])


def test_unmapped_uses_all_employed(tmp_path):
    path = tmp_path / "SYN-unmapped.json"
    first = _read_occupations(path, [_occupation_row(other=1)])
    second = _read_occupations(path, [_occupation_row(other=999)])
    assert first.counts == second.counts
    assert first.counts["1"]["unmapped"] == sum(
        first.counts["1"][group] for group, _column in OCCUPATION_PAIRS
    )


def test_slots_by_hand():
    assert Counter(slot.zone for slot in _hand_slots(4)) == {"1": 1, "2": 5}
    counts = Counter(slot.zone for slot in _hand_slots(6))
    assert (counts["1"], counts["2"]) == (0, 4)


def test_family_margin_of_one_municipality():
    classes, groups, labour_zones = _hand_case(0)
    arguments = (
        classes,
        groups,
        labour_zones,
        _occupations({"1": 100, "2": 0}),
        {"1": "M1", "2": "M2"},
    )
    weights = _base_weights((("1", 101, 1), ("2", 102, 1)))
    with pytest.raises(WorldRefusal, match=r"^homes_family_margin$"):
        families.family_slots(
            *arguments,
            {
                "M1": _capacities(("M1",), family=0)["M1"],
                "M2": _capacities(("M2",), family=20)["M2"],
            },
            weights,
            BASE,
            "SYN-margin",
        )
    with pytest.raises(WorldRefusal, match=r"^homes_family_margin$"):
        families.family_slots(
            classes,
            groups,
            labour_zones,
            _occupations({"1": 100}),
            {"1": "M-absent"},
            _capacities(),
            _base_weights((("1", 101, 1),)),
            BASE,
            "SYN-margin",
        )


def test_cells_by_hand():
    classes, groups, labour_zones = _hand_case(0)
    classes = classes[:6]
    groups = dict.fromkeys([row.person_id for row in classes], "1")
    result = families.family_slots(
        classes,
        groups,
        labour_zones,
        _occupations({"1": 100}),
        {"1": "M1"},
        _capacities(),
        _base_weights((("1", 101, 1), ("1", 102, 1), ("1", 103, 2))),
        BASE,
        "SYN-cells",
    )
    assert Counter(slot.cell for slot in result) == {101: 2, 102: 1, 103: 3}


@settings(deadline=None, max_examples=12)
@given(seed=SEEDS, target=st.sampled_from(("0.3", "0.6")))
def test_sorting_moves_no_total(seed, target):
    fixture = _sorting_fixture()
    slots, classes, groups, _pay, _districts, _prices = fixture
    result = _sort(target, seed)
    zone_by_cell = {slot.cell: slot.zone for slot in slots}
    before_group_zone = Counter((slot.occupation_group, slot.zone) for slot in slots)
    after_group_zone = Counter(
        (groups[home.person_id], zone_by_cell[home.cell]) for home in result.homes
    )
    assert after_group_zone == before_group_zone
    assert Counter(home.cell for home in result.homes) == Counter(
        slot.cell for slot in slots
    )
    assert len(result.homes) == len(classes) == 600


@pytest.mark.parametrize("target", ("0", "0.3", "0.6"))
def test_rank_correlation_reaches_the_target(target):
    fixture = _sorting_fixture()
    result = _sort(target)
    wages, prices = _paired_values(result, fixture)
    assert f15_check(wages, prices, Fraction(target)) == PASS
    assert sum(result.report.__dict__.values()) == 600


@settings(deadline=None)
@example(
    values=[
        (9000, 20),
        (1500, 30),
        (9000, 10),
        (9000, 20),
        (1000, 10),
        (1000, 10),
        (3000, 20),
        (1200, 30),
    ],
    target=30,
)
@given(
    values=st.lists(
        st.tuples(st.integers(-50, 50), st.integers(-50, 50)),
        min_size=2,
        max_size=12,
    ),
    target=st.integers(-100, 100),
)
def test_integer_ranks_agree_with_the_fit_check(values, target):
    wages = [Fraction(value) for value, _price in values]
    prices = [Fraction(price) for _value, price in values]
    correlation = Fraction(target, 100)
    try:
        expected = spearman_cmp(wages, prices, correlation)
    except CalibrationFitError as error:
        with pytest.raises(CalibrationFitError, match=f"^{error}$"):
            corr_cmp(*families._integer_moments(wages, prices), correlation)
    else:
        assert (
            corr_cmp(*families._integer_moments(wages, prices), correlation) == expected
        )


def test_cell_without_a_district():
    fixture = _sorting_fixture()
    result = _sort()
    homes = {home.person_id: home.cell for home in result.homes}
    _slots, classes, _groups, pay, districts, _prices = fixture
    expected = sum(
        row.housing_class == "family_housing"
        and row.person_id in pay
        and districts[homes[row.person_id]] is None
        for row in classes
    )
    assert expected > 0
    assert result.report.without_district_count == expected
    assert result.report.pair_count == len(_paired_values(result, fixture)[0])


def test_target_out_of_reach():
    slots, classes, groups, pay, districts, prices = _sorting_fixture()
    equal_pay = dict.fromkeys(pay, Fraction(5000))
    with pytest.raises(WorldRefusal, match=r"^homes_sort_unreached$"):
        families.sort_homes(
            slots, classes, groups, equal_pay, districts, prices, BASE, "SYN-flat-pay"
        )


def test_family_zone_without_weight():
    classes, groups, labour_zones = _hand_case(0)
    with pytest.raises(WorldRefusal, match=r"^homes_zone_weight_zero$"):
        families.family_slots(
            classes,
            groups,
            labour_zones,
            _occupations({"1": 100}),
            {"1": "M1"},
            _capacities(),
            _base_weights((("1", 101, 0),)),
            BASE,
            "SYN-no-cell-weight",
        )
    with pytest.raises(WorldRefusal, match=r"^homes_occupation_weight_zero$"):
        families.family_slots(
            classes,
            groups,
            labour_zones,
            _occupations({"1": 0}),
            {"1": "M1"},
            _capacities(),
            _base_weights((("1", 101, 1),)),
            BASE,
            "SYN-no-occupation-weight",
        )


def test_unknown_persons_are_not_sorted():
    fixture = _sorting_fixture()
    result = _sort()
    _slots, classes, _groups, pay, _districts, _prices = fixture
    unknown = [row for row in classes if row.housing_class == "unknown"]
    eligible_unknown = sum(
        row.person_id in pay and int(row.person_id.rsplit("-", 1)[1]) < 48
        for row in unknown
    )
    assert len(unknown) == 20
    assert eligible_unknown > 0
    assert result.report.unknown_count == len(unknown)
    assert result.report.pair_count == len(_paired_values(result, fixture)[0])


@settings(deadline=None)
@example(values=[0, 29, 90], target=30)
@given(
    values=st.lists(st.integers(-200, 200), min_size=2, max_size=12),
    target=st.integers(-100, 100),
)
def test_nearest_count(values, target):
    coefficients = [Fraction(value, 100) for value in sorted(values)]
    moments = [(value, Fraction(1), Fraction(1)) for value in coefficients]
    wanted = Fraction(target, 100)
    expected = min(
        range(len(coefficients)),
        key=lambda index: (abs(coefficients[index] - wanted), index),
    )
    assert (
        families._nearest_count(
            lambda index: moments[index], len(coefficients) - 1, wanted
        )
        == expected
    )


def test_counts_of_persons_without_a_pair():
    slots, classes, groups, pay, districts, prices = _sorting_fixture()
    slots = list(slots)
    classes = list(classes)
    people = [f"SYN-F-1-{index:03d}" for index in range(4)]
    classes[0] = HousingClass(people[0], "unknown")
    pay.pop(people[0], None)
    pay.pop(people[1], None)
    for index in range(3):
        cell = 99001 + index
        slots[index] = Slot("99", "1", cell)
        districts[cell] = None
    districts[slots[3].cell] = "D-no-median"
    result = families.sort_homes(
        slots, classes, groups, pay, districts, prices, BASE, "SYN-precedence"
    )
    homes = {home.person_id: home.cell for home in result.homes}
    expected = Counter()
    for row in classes:
        if row.housing_class == "unknown":
            expected["unknown_count"] += 1
        elif row.person_id not in pay:
            expected["without_reference_count"] += 1
        elif districts[homes[row.person_id]] is None:
            expected["without_district_count"] += 1
        elif (
            districts[homes[row.person_id]] not in prices.calculated_median_price_per_m2
        ):
            expected["without_median_count"] += 1
        else:
            expected["pair_count"] += 1
    assert result.report.__dict__ == dict(expected)
    assert sum(expected.values()) == 600


def test_order_and_seed():
    slots, classes, groups, pay, districts, prices = _sorting_fixture()
    arguments = (
        tuple(reversed(slots)),
        tuple(reversed(classes)),
        dict(reversed(tuple(groups.items()))),
        dict(reversed(tuple(pay.items()))),
        dict(reversed(tuple(districts.items()))),
        prices,
        BASE,
        "SYN-order",
    )
    expected = families.sort_homes(
        slots, classes, groups, pay, districts, prices, BASE, "SYN-order"
    )
    assert families.sort_homes(*arguments) == expected
    assert (
        families.sort_homes(
            slots, classes, groups, pay, districts, prices, BASE, "SYN-other-seed"
        )
        != expected
    )
    hand_classes, hand_groups, hand_labour = _hand_case(4)
    hand_occupations = _occupations({"1": 50, "2": 50})
    hand_zones = {"1": "M1", "2": "M1"}
    hand_capacities = _capacities()
    hand_weights = _base_weights(
        (("1", 101, 1), ("1", 103, 1), ("2", 102, 1), ("2", 104, 1))
    )
    hand_expected = families.family_slots(
        hand_classes,
        hand_groups,
        hand_labour,
        hand_occupations,
        hand_zones,
        hand_capacities,
        hand_weights,
        BASE,
        "SYN-order",
    )
    assert (
        families.family_slots(
            tuple(reversed(hand_classes)),
            dict(reversed(tuple(hand_groups.items()))),
            dict(reversed(tuple(hand_labour.items()))),
            replace(
                hand_occupations,
                counts=dict(reversed(tuple(hand_occupations.counts.items()))),
            ),
            dict(reversed(tuple(hand_zones.items()))),
            dict(reversed(tuple(hand_capacities.items()))),
            replace(hand_weights, rows=tuple(reversed(hand_weights.rows))),
            BASE,
            "SYN-order",
        )
        == hand_expected
    )
    assert (
        len(
            {
                _hand_slots(4, seed)
                for seed in ("SYN-order", "SYN-other-seed", "SYN-second-seed")
            }
        )
        > 1
    )


def test_stream_names(monkeypatch):
    names = []

    def recording(seed, name):
        names.append(name)
        return stream(seed, name)

    monkeypatch.setattr(families, "stream", recording)
    _hand_slots()
    _sort()
    assert {
        "homes.v1.slot:1",
        "homes.v1.slot:2",
        "homes.v1.family:1",
        "homes.v1.sort",
    } <= set(names)
    assert not any(name.startswith("homes.") for name in RNG_STREAMS)


def test_no_value_in_text():
    person = "SYN-sensitive-person"
    cell = 98765
    home = Home(person, cell)
    slot = Slot("SYN-zone", "1", cell)
    assert person not in repr(home) and str(cell) not in repr(home)
    assert str(cell) not in repr(slot)
    slots, classes, groups, pay, districts, prices = _sorting_fixture()
    pay = dict.fromkeys(pay, Fraction(123457))
    with pytest.raises(WorldRefusal) as error:
        families.sort_homes(
            slots, classes, groups, pay, districts, prices, BASE, "SYN-no-leak"
        )
    assert str(error.value) == "homes_sort_unreached"
    assert person not in str(error.value) and str(cell) not in str(error.value)
    assert "123457" not in str(error.value)


def test_grid_source():
    classes, groups, labour_zones = _hand_case(0)
    arguments = (
        classes,
        groups,
        labour_zones,
        _occupations({"1": 100}),
        {"1": "M1"},
        _capacities(),
    )
    weights = _base_weights((("1", 101, 1),))
    with pytest.raises(WorldRefusal, match=r"^homes_grid_source$"):
        families.family_slots(
            *arguments,
            weights,
            replace(BASE, within_zone_weight_source="constrained_2020"),
            "SYN-grid",
        )
    other = replace(
        weights, provenance=replace(weights.provenance, source_id="SYN-other")
    )
    with pytest.raises(WorldRefusal, match=r"^homes_grid_source$"):
        families.family_slots(*arguments, other, BASE, "SYN-grid")


def test_frame_cell():
    slots, classes, groups, pay, districts, prices = _sorting_fixture()
    districts = dict(districts)
    districts.pop(slots[0].cell)
    with pytest.raises(WorldRefusal, match=r"^homes_frame_cell$"):
        families.sort_homes(
            slots, classes, groups, pay, districts, prices, BASE, "SYN-frame"
        )


def test_person_set():
    classes, groups, _labour_zones = _hand_case(4)
    with pytest.raises(WorldRefusal, match=r"^homes_person_set$"):
        families.family_slots(
            classes,
            groups,
            {},
            _occupations({"1": 50, "2": 50}),
            {"1": "M1", "2": "M1"},
            _capacities(),
            _base_weights((("1", 101, 1), ("2", 102, 1))),
            BASE,
            "SYN-person-set",
        )
    slots, sort_classes, sort_groups, pay, districts, prices = _sorting_fixture()
    with pytest.raises(WorldRefusal, match=r"^homes_person_set$"):
        families.sort_homes(
            slots[:-1],
            sort_classes,
            sort_groups,
            pay,
            districts,
            prices,
            BASE,
            "SYN-set",
        )
    with pytest.raises(WorldRefusal, match=r"^homes_person_set$"):
        families.sort_homes(
            slots,
            (*sort_classes, sort_classes[0]),
            sort_groups,
            pay,
            districts,
            prices,
            BASE,
            "SYN-duplicate",
        )
    foreign = list(slots)
    foreign[0] = Slot(foreign[0].zone, "SYN-foreign", foreign[0].cell)
    with pytest.raises(WorldRefusal, match=r"^homes_person_set$"):
        families.sort_homes(
            foreign,
            sort_classes,
            sort_groups,
            pay,
            districts,
            prices,
            BASE,
            "SYN-foreign",
        )


def test_integer_moments_undefined():
    with pytest.raises(CalibrationFitError, match=r"^FIT_UNDEFINED$"):
        families._integer_moments([Fraction(1)], [Fraction(1)])
