"""H5: invented family slots and mild within-group wage sorting."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Mapping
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


def _count_row(weight):
    """A zone whose employed persons all have group 1."""
    return {**dict.fromkeys(GROUPS, 0), "1": weight, "unmapped": weight}


def _occupations(weights):
    counts = {zone: _count_row(weight) for zone, weight in weights.items()}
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
                "M1": _capacities(("M1",), family=9)["M1"],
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
    with pytest.raises(WorldRefusal, match=r"^homes_sort_unreached$") as refusal:
        families.sort_homes(
            slots, classes, groups, equal_pay, districts, prices, BASE, "SYN-flat-pay"
        )
    assert refusal.value.__cause__ is None and refusal.value.__context__ is None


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


def _slots_with(
    weights=None,
    labour_zone="1",
    capacities=None,
    first_class=None,
    occupations=None,
    on_the_way=None,
):
    classes, groups, labour_zones = _hand_case(4)
    if first_class is not None:
        classes = (HousingClass(classes[0].person_id, first_class), *classes[1:])
        labour_zones.pop(classes[0].person_id)
    if labour_zones:
        labour_zones[classes[3].person_id] = labour_zone
    if on_the_way is not None:
        classes = _changing(classes, on_the_way, groups)
    return families.family_slots(
        classes,
        groups,
        labour_zones,
        occupations or _occupations({"1": 50, "2": 50}),
        {"1": "M1", "2": "M1"},
        capacities or _capacities(),
        weights or _base_weights((("1", 101, 1), ("2", 102, 1))),
        BASE,
        "SYN-handed",
    )


def _weights_with(**changes):
    weights = _base_weights((("1", 101, 1), ("2", 102, 1)))
    first = replace(weights.rows[0], **changes)
    return replace(weights, rows=(first, *weights.rows[1:]))


def _changing(rows, change, *handed):
    """A source that ends normally and changes what was handed beside it."""
    for index, row in enumerate(rows):
        if index == 0:
            change(*handed)
        yield row


class _Unreadable(Mapping):
    """A mapping whose look-up fails with the key in its text."""

    def __init__(self, rows):
        self.rows = rows

    def __iter__(self):
        return iter(self.rows)

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, key):
        raise KeyError(f"{key}-SYN-kept-back")


def _refusal(call, *arguments, **named):
    """The refusal that leaves the call, or a text that names what left instead."""
    try:
        result = call(*arguments, **named)
    except Exception as error:  # the wrong exception is what these cases look for
        return type(error).__name__, str(error), error.__cause__, error.__context__
    return "no refusal", type(result).__name__, None, None


def _sort_with(prices=None, first_pay=None):
    slots, classes, groups, pay, districts, fixture_prices = _sorting_fixture()
    if first_pay is not None:
        pay[classes[0].person_id] = first_pay
    return families.sort_homes(
        slots,
        classes,
        groups,
        pay,
        districts,
        prices or fixture_prices,
        BASE,
        "SYN-handed",
    )


def _sort_changing(change):
    """The sorting of the fixture with a slot source that calls change on the way."""
    slots, classes, groups, pay, districts, prices = _sorting_fixture()
    medians = prices.calculated_median_price_per_m2
    return families.sort_homes(
        _changing(slots, change, groups, pay, medians),
        classes,
        groups,
        pay,
        districts,
        prices,
        BASE,
        "SYN-sort-seed",
    )


def _prices_with(median):
    prices = _sorting_fixture()[-1]
    medians = {**prices.calculated_median_price_per_m2, "D01": median}
    return replace(prices, calculated_median_price_per_m2=medians)


def test_labour_person_in_a_zone_outside_the_frame():
    assert Counter(slot.zone for slot in _slots_with()) == {"1": 1, "2": 5}
    assert _refusal(_slots_with, labour_zone="77") == (
        "WorldRefusal",
        "homes_person_set",
        None,
        None,
    )


def test_class_outside_the_three_takes_no_silent_leave():
    assert _refusal(_slots_with, first_class="institution") == (
        "WorldRefusal",
        "homes_class_infeasible",
        None,
        None,
    )


def test_class_outside_the_three_is_refused_by_the_sorting_too():
    slots, classes, groups, pay, districts, prices = _sorting_fixture()
    classes = (HousingClass(classes[0].person_id, "institution"), *classes[1:])
    slots = slots[1:]
    assert _refusal(
        families.sort_homes, slots, classes, groups, pay, districts, prices, BASE, "SYN"
    ) == ("WorldRefusal", "homes_class_infeasible", None, None)


def test_prices_of_another_year():
    prices = replace(_sorting_fixture()[-1], period="2024")
    assert _refusal(_sort_with, prices) == (
        "WorldRefusal",
        "homes_prices_shape",
        None,
        None,
    )


def test_prices_of_another_property_type():
    prices = replace(_sorting_fixture()[-1], property_type="commercial")
    assert _refusal(_sort_with, prices) == (
        "WorldRefusal",
        "homes_prices_shape",
        None,
        None,
    )


def test_text_in_the_place_of_a_median_stays_out_of_the_refusal():
    assert _refusal(_sort_with, _prices_with("1,234-SYN-kept-back")) == (
        "WorldRefusal",
        "homes_prices_shape",
        None,
        None,
    )


def test_median_of_zero():
    assert _refusal(_sort_with, _prices_with(Decimal(0))) == (
        "WorldRefusal",
        "homes_prices_shape",
        None,
        None,
    )


def test_median_that_is_no_number():
    assert _refusal(_sort_with, _prices_with(Decimal("NaN"))) == (
        "WorldRefusal",
        "homes_prices_shape",
        None,
        None,
    )


def test_text_in_the_place_of_a_pay_reference_stays_out_of_the_refusal():
    assert _refusal(_sort_with, first_pay="SYN-kept-back") == (
        "WorldRefusal",
        "homes_pay_shape",
        None,
        None,
    )


def test_text_in_the_place_of_a_weight_stays_out_of_the_refusal():
    weights = _weights_with(weight="SYN-kept-back")
    assert _refusal(_slots_with, weights) == (
        "WorldRefusal",
        "homes_weights_shape",
        None,
        None,
    )


def test_text_in_the_place_of_a_cell_stays_out_of_the_refusal():
    weights = _weights_with(cell="SYN-kept-back")
    assert _refusal(_slots_with, weights) == (
        "WorldRefusal",
        "homes_weights_shape",
        None,
        None,
    )


def test_weight_below_zero():
    assert _refusal(_slots_with, _weights_with(weight=Decimal(-1))) == (
        "WorldRefusal",
        "homes_weights_shape",
        None,
        None,
    )


def test_weight_that_is_no_number():
    assert _refusal(_slots_with, _weights_with(weight=Decimal("NaN"))) == (
        "WorldRefusal",
        "homes_weights_shape",
        None,
        None,
    )


def test_cell_that_is_handed_twice():
    weights = _base_weights((("1", 101, 1), ("1", 101, 3), ("2", 102, 1)))
    assert _refusal(_slots_with, weights) == (
        "WorldRefusal",
        "homes_weights_shape",
        None,
        None,
    )


def test_municipality_without_a_family_capacity():
    assert _refusal(_slots_with, capacities={"M1": {"institution": 0}}) == (
        "WorldRefusal",
        "homes_family_margin",
        None,
        None,
    )


def test_family_margin_that_is_met_exactly():
    classes, groups, labour_zones = _hand_case(0)
    result = families.family_slots(
        classes,
        groups,
        labour_zones,
        _occupations({"1": 100, "2": 0}),
        {"1": "M1", "2": "M2"},
        {
            "M1": _capacities(("M1",), family=10)["M1"],
            "M2": _capacities(("M2",), family=0)["M2"],
        },
        _base_weights((("1", 101, 1), ("2", 102, 1))),
        BASE,
        "SYN-margin",
    )
    assert Counter(slot.zone for slot in result) == {"1": 10}


def test_two_persons_never_reach_the_target():
    """Two distinct wages and two distinct prices give -1 or 1, never about 0.3."""
    assert _pair_sorted("0.3") == _closed("homes_sort_unreached")


def _occupations_with(count):
    occupations = _occupations({"1": 50, "2": 50})
    return replace(
        occupations,
        counts={**occupations.counts, "1": _count_row(count)},
    )


def test_text_in_the_place_of_an_occupation_count_stays_out_of_the_refusal():
    handed = _occupations_with("SYN-kept-back")
    result = _refusal(_slots_with, occupations=handed)
    assert result == (
        "WorldRefusal",
        "homes_occupation_shape",
        None,
        None,
    )


def test_occupation_count_below_nought():
    handed = _occupations_with(-1)
    result = _refusal(_slots_with, occupations=handed)
    assert result == (
        "WorldRefusal",
        "homes_occupation_shape",
        None,
        None,
    )


def test_occupation_count_that_is_no_whole_number():
    handed = _occupations_with(Decimal("1.5"))
    result = _refusal(_slots_with, occupations=handed)
    assert result == (
        "WorldRefusal",
        "homes_occupation_shape",
        None,
        None,
    )


def test_empty_and_absent_occupation_counts_are_nought():
    empty = _slots_with(occupations=_occupations_with(None))
    without = {"2": {**dict.fromkeys(GROUPS, 50), "unmapped": 450}}
    handed = replace(_occupations({"2": 50}), counts=without)
    assert _refusal(_slots_with, occupations=handed)[0] == "no refusal"
    absent = _slots_with(occupations=handed)
    assert Counter(slot.zone for slot in empty) == {"2": 6}
    assert Counter(slot.zone for slot in absent) == {"2": 6}


def test_median_that_the_slot_source_changes():
    def change(_groups, _pay, medians):
        medians["D01"] = "1,234-SYN-kept-back"

    result = _refusal(_sort_changing, change)
    assert result == (
        "WorldRefusal",
        "homes_prices_shape",
        None,
        None,
    )


def test_person_that_the_slot_source_takes_away():
    def change(groups, _pay, _medians):
        groups.pop(min(groups))

    result = _refusal(_sort_changing, change)
    assert result == (
        "WorldRefusal",
        "homes_person_set",
        None,
        None,
    )


def test_pay_that_the_slot_source_changes():
    def change(_groups, pay, _medians):
        pay[min(pay)] = "SYN-kept-back"

    result = _refusal(_sort_changing, change)
    assert result == (
        "WorldRefusal",
        "homes_pay_shape",
        None,
        None,
    )


def test_person_that_the_class_source_takes_away():
    def change(groups):
        groups.pop(min(groups))

    result = _refusal(_slots_with, on_the_way=change)
    assert result == (
        "WorldRefusal",
        "homes_person_set",
        None,
        None,
    )


def test_a_slot_source_without_a_change_gives_the_same_homes():
    assert _sort_changing(lambda *_handed: None) == _sort()


def test_groups_that_cannot_be_looked_up():
    slots, classes, groups, pay, districts, prices = _sorting_fixture()
    result = _refusal(
        families.sort_homes,
        slots,
        classes,
        _Unreadable(groups),
        pay,
        districts,
        prices,
        BASE,
        "SYN",
    )
    assert result == (
        "WorldRefusal",
        "homes_person_set",
        None,
        None,
    )


def test_pay_that_cannot_be_looked_up():
    slots, classes, groups, pay, districts, prices = _sorting_fixture()
    result = _refusal(
        families.sort_homes,
        slots,
        classes,
        groups,
        _Unreadable(pay),
        districts,
        prices,
        BASE,
        "SYN",
    )
    assert result == (
        "WorldRefusal",
        "homes_pay_shape",
        None,
        None,
    )


def test_districts_that_cannot_be_looked_up():
    slots, classes, groups, pay, districts, prices = _sorting_fixture()
    result = _refusal(
        families.sort_homes,
        slots,
        classes,
        groups,
        pay,
        _Unreadable(districts),
        prices,
        BASE,
        "SYN",
    )
    assert result == (
        "WorldRefusal",
        "homes_frame_cell",
        None,
        None,
    )


def test_prices_that_cannot_be_looked_up():
    prices = _sorting_fixture()[-1]
    medians = _Unreadable(prices.calculated_median_price_per_m2)
    handed = replace(prices, calculated_median_price_per_m2=medians)
    result = _refusal(_sort_with, handed)
    assert result == (
        "WorldRefusal",
        "homes_prices_shape",
        None,
        None,
    )


def test_occupations_that_cannot_be_looked_up():
    occupations = _occupations({"1": 50, "2": 50})
    handed = replace(occupations, counts=_Unreadable(occupations.counts))
    result = _refusal(_slots_with, occupations=handed)
    assert result == (
        "WorldRefusal",
        "homes_occupation_shape",
        None,
        None,
    )


def test_family_capacity_that_is_no_number():
    """A comparison with it is always false and would let every number pass."""
    capacities = _capacities(family=float("nan"))
    result = _refusal(_slots_with, capacities=capacities)
    assert result == (
        "WorldRefusal",
        "homes_family_margin",
        None,
        None,
    )


def test_cell_that_is_handed_twice_in_the_other_order():
    weights = _base_weights((("1", 101, 3), ("1", 101, 1), ("2", 102, 1)))
    result = _refusal(_slots_with, weights)
    assert result == (
        "WorldRefusal",
        "homes_weights_shape",
        None,
        None,
    )


def test_cell_that_is_handed_in_two_zones():
    weights = _base_weights((("1", 101, 1), ("2", 101, 1), ("2", 102, 1)))
    result = _refusal(_slots_with, weights)
    assert result == (
        "WorldRefusal",
        "homes_weights_shape",
        None,
        None,
    )


class _Broken(_Unreadable):
    """A mapping whose look-up fails with another ordinary error."""

    def __getitem__(self, key):
        raise RuntimeError(f"{key}-SYN-kept-back")


class _Once(_Unreadable):
    """A mapping that answers the first look-up of each key and no second one."""

    def __init__(self, rows):
        super().__init__(rows)
        self.seen = set()

    def __getitem__(self, key):
        if key in self.seen:
            raise KeyError(f"{key}-SYN-kept-back")
        self.seen.add(key)
        return self.rows[key]


def _shifting(kind, name, later, readings=1):
    """A row type whose one field answers in another way after its first readings."""

    class Shifting(kind):
        def __getattribute__(self, wanted):
            if wanted != name:
                return super().__getattribute__(wanted)
            count = self.__dict__.get("readings", 0)
            self.__dict__["readings"] = count + 1
            return super().__getattribute__(name) if count < readings else later

    return Shifting


class _LoudDecimal(Decimal):
    def as_integer_ratio(self):
        raise ValueError(f"{self}-SYN-kept-back")


class _LoudFraction(Fraction):
    def __lt__(self, other):
        raise TypeError(f"{self}-SYN-kept-back")


class _OtherText(str):
    __slots__ = ()


def _closed(reason):
    return "WorldRefusal", reason, None, None


def _outcome(call, *arguments, **named):
    """What the call gives back, or its refusal as a comparable value."""
    given_back = []
    refusal = _refusal(lambda: given_back.append(call(*arguments, **named)))
    return given_back[0] if given_back else refusal


def _changed(call, handed, changes):
    """The outcome of a call on correct inputs of which the named ones changed."""
    for name, change in changes.items():
        handed[name] = change(handed[name])
    return _outcome(call, *handed.values())


def _sorted_from(**changes):
    names = ("slots", "classes", "groups", "pay", "districts", "prices")
    handed = dict(zip(names, _sorting_fixture(), strict=True))
    handed |= {"parameters": BASE, "seed": "SYN-sort-seed"}
    return _changed(families.sort_homes, handed, changes)


def _slots_from(**changes):
    classes, groups, labour_zones = _hand_case(4)
    handed = {
        "classes": classes,
        "groups": groups,
        "labour_zones": labour_zones,
        "occupations": _occupations({"1": 50, "2": 50}),
        "municipalities": {"1": "M1", "2": "M1"},
        "capacities": _capacities(),
        "weights": _base_weights((("1", 101, 1), ("2", 102, 1))),
        "parameters": BASE,
        "seed": "SYN-handed",
    }
    return _changed(families.family_slots, handed, changes)


def test_groups_whose_look_up_fails_with_another_error():
    assert _sorted_from(groups=_Broken) == _closed("homes_person_set")


def test_groups_of_the_slots_whose_look_up_fails_with_another_error():
    assert _slots_from(groups=_Broken) == _closed("homes_person_set")


def test_family_capacity_whose_look_up_fails_with_another_error():
    assert _slots_from(capacities=_Broken) == _closed("homes_family_margin")


def test_slot_source_that_fails_with_a_value_in_its_text():
    def failing(slots):
        yield slots[0]
        raise RuntimeError(f"{slots[0].cell}-SYN-kept-back")

    assert _sorted_from(slots=failing) == _closed("homes_person_set")


def test_class_source_that_fails_with_a_value_in_its_text():
    def failing(classes):
        yield classes[0]
        raise RuntimeError(f"{classes[0].person_id}-SYN-kept-back")

    assert _sorted_from(classes=failing) == _closed("homes_person_set")
    assert _slots_from(classes=failing) == _closed("homes_person_set")


def _first_as(kind):
    def change(rows):
        first = kind(**{name: getattr(rows[0], name) for name in vars(rows[0])})
        return (first, *rows[1:])

    return change


def test_cell_of_a_slot_that_changes_after_its_first_reading():
    shifted = _first_as(_shifting(Slot, "cell", 98765))
    assert _sorted_from(slots=shifted) == _sort()


def test_person_of_a_class_that_changes_after_its_first_reading():
    shifted = _first_as(_shifting(HousingClass, "person_id", "SYN-kept-back"))
    assert _sorted_from(classes=shifted) == _sort()


def test_weight_that_changes_after_its_first_reading():
    weights = _base_weights((("1", 101, 1), ("2", 102, 1)))
    rows = _first_as(_shifting(BaseWeight, "weight", "SYN-kept-back"))(weights.rows)
    handed = replace(weights, rows=rows)
    assert _outcome(_slots_with, handed) == _slots_with(weights)


def test_weight_that_changes_after_three_readings():
    weights = _base_weights((("1", 101, 1), ("2", 102, 1)))
    rows = _first_as(_shifting(BaseWeight, "weight", "SYN-kept-back", 3))(weights.rows)
    handed = replace(weights, rows=rows)
    assert _outcome(_slots_with, handed) == _slots_with(weights)


def test_weight_of_a_type_of_its_own():
    result = _refusal(_slots_with, _weights_with(weight=_LoudDecimal(1)))
    assert result == _closed("homes_weights_shape")


def test_median_of_a_type_of_its_own():
    result = _refusal(_sort_with, _prices_with(_LoudDecimal(1234)))
    assert result == _closed("homes_prices_shape")


def test_pay_of_a_type_of_its_own():
    result = _refusal(_sort_with, first_pay=_LoudFraction(12345))
    assert result == _closed("homes_pay_shape")


def test_person_whose_name_is_a_type_of_its_own():
    def change(groups):
        return {_OtherText(person): group for person, group in groups.items()}

    assert _sorted_from(groups=change) == _closed("homes_person_set")


def test_group_that_is_no_text():
    def change(groups):
        return {**groups, min(groups): 1}

    assert _sorted_from(groups=change) == _closed("homes_person_set")


def test_cell_of_a_slot_that_is_no_whole_number():
    def change(slots):
        return (replace(slots[0], cell="SYN-kept-back"), *slots[1:])

    assert _sorted_from(slots=change) == _closed("homes_frame_cell")


def test_cell_of_a_slot_outside_the_frame():
    def change(slots):
        return (replace(slots[0], cell=98765), *slots[1:])

    assert _sorted_from(slots=change) == _closed("homes_frame_cell")


def test_weight_that_is_a_number_written_as_text():
    result = _refusal(_slots_with, _weights_with(weight="1"))
    assert result == _closed("homes_weights_shape")


def test_median_that_is_a_number_written_as_text():
    result = _refusal(_sort_with, _prices_with("1234"))
    assert result == _closed("homes_prices_shape")


def test_weight_without_an_end():
    result = _refusal(_slots_with, _weights_with(weight=Decimal("Infinity")))
    assert result == _closed("homes_weights_shape")


def test_median_without_an_end():
    result = _refusal(_sort_with, _prices_with(Decimal("Infinity")))
    assert result == _closed("homes_prices_shape")


def test_district_that_is_no_text():
    def change(districts):
        return {**districts, min(districts): 7}

    assert _sorted_from(districts=change) == _closed("homes_frame_cell")


def test_zone_of_a_weight_that_is_no_text():
    result = _refusal(_slots_with, _weights_with(zone=1))
    assert result == _closed("homes_weights_shape")


def test_labour_zone_that_is_no_text():
    result = _refusal(_slots_with, labour_zone=_OtherText("1"))
    assert result == _closed("homes_person_set")


def test_target_that_is_no_text():
    def change(parameters):
        return replace(parameters, wage_sorting=Decimal("0.3"))

    assert _sorted_from(parameters=change) == _closed("homes_sort_unreached")


def test_grid_source_that_is_no_text():
    def change(parameters):
        named = _OtherText("agesex_collapsed")
        return replace(parameters, within_zone_weight_source=named)

    assert _slots_from(parameters=change) == _closed("homes_grid_source")


def test_districts_that_answer_once_give_the_same_homes():
    assert _sorted_from(districts=_Once) == _sort()


def _to(value):
    """A change that hands this value in the place of the correct one."""
    return lambda _handed: value


def _first(**fields):
    """A change of the first row alone."""
    return lambda rows: (replace(rows[0], **fields), *rows[1:])


def _entry(value, key=None):
    """A change of one entry of a mapping: of its first, or of a new one."""
    return lambda rows: {**rows, (min(rows) if key is None else key): value}


def _twice(value, last=False):
    """The entries as a list of pairs that holds the first key a second time."""

    def change(rows):
        key = min(rows)
        pairs = [pair for pair in rows.items() if pair[0] != key]
        both = [(key, rows[key]), (key, value)]
        return [*pairs, *(both if last else reversed(both))]

    return change


def _counts(change, zone=None):
    """A change of the occupation counts, or of those of one zone."""

    def changed(occupations):
        counts = dict(occupations.counts)
        if zone is not None:
            return replace(occupations, counts={**counts, zone: change(counts[zone])})
        return replace(occupations, counts=change(counts))

    return changed


def _count_pairs(last):
    """The counts of a zone as pairs, beside the same keys with nought."""

    def change(row):
        full, empty = list(row.items()), list(_count_row(0).items())
        return full + empty if last else empty + full

    return change


def _without(key):
    return lambda rows: {name: value for name, value in rows.items() if name != key}


def _family(value, last=None):
    """A family capacity of M1; with last, as pairs that hold it two times."""

    def change(capacities):
        row = {**capacities["M1"], "family_housing": value}
        if last is None:
            return {"M1": row}
        good = ("family_housing", 100)
        both = [good, ("family_housing", value)]
        return {"M1": both if last else both[::-1]}

    return change


def _weight(**fields):
    return lambda weights: replace(weights, rows=_first(**fields)(weights.rows))


def _medians(change):
    def changed(prices):
        medians = dict(prices.calculated_median_price_per_m2)
        return replace(prices, calculated_median_price_per_m2=change(medians))

    return changed


def _parameter(**fields):
    return lambda parameters: replace(parameters, **fields)


SLOT_INPUTS = {
    "person_empty": ("classes", _first(person_id=""), "homes_person_set"),
    "person_blank": ("classes", _first(person_id=" SYN"), "homes_person_set"),
    "person_number": ("classes", _first(person_id=1), "homes_person_set"),
    "person_twice": ("classes", lambda rows: (*rows, rows[0]), "homes_person_set"),
    "person_left_out": ("classes", lambda rows: rows[1:], "homes_person_set"),
    "class_number": ("classes", _first(housing_class=7), "homes_class_infeasible"),
    "class_other": (
        "classes",
        _first(housing_class="institution"),
        "homes_class_infeasible",
    ),
    "group_other": ("groups", _entry("10"), "homes_group_unknown"),
    "group_number": ("groups", _entry(1), "homes_person_set"),
    "group_person_more": ("groups", _entry("1", "SYN-foreign"), "homes_person_set"),
    "group_person_left_out": (
        "groups",
        _without("SYN-hand-00"),
        "homes_person_set",
    ),
    "groups_pairs": ("groups", _twice("2"), "homes_person_set"),
    "groups_pairs_last": ("groups", _twice("2", last=True), "homes_person_set"),
    "labour_zone_other": ("labour_zones", _entry("77"), "homes_person_set"),
    "labour_zone_number": ("labour_zones", _entry(1), "homes_person_set"),
    "labour_zones_pairs": ("labour_zones", _twice("2"), "homes_person_set"),
    "counts_pairs": (
        "occupations",
        _counts(_twice({"1": 0})),
        "homes_occupation_shape",
    ),
    "count_pairs": (
        "occupations",
        _counts(_count_pairs(last=True), "1"),
        "homes_occupation_shape",
    ),
    "count_pairs_first": (
        "occupations",
        _counts(_count_pairs(last=False), "1"),
        "homes_occupation_shape",
    ),
    "count_below": (
        "occupations",
        _counts(_to(_count_row(-1)), "1"),
        "homes_occupation_shape",
    ),
    "count_above": (
        "occupations",
        _counts(_to(_count_row(2**63)), "1"),
        "homes_occupation_shape",
    ),
    "count_truth": (
        "occupations",
        _counts(_to(_count_row(True)), "1"),
        "homes_occupation_shape",
    ),
    "count_group": (
        "occupations",
        _counts(_entry(5, "10"), "1"),
        "homes_occupation_shape",
    ),
    "count_zone": (
        "occupations",
        _counts(_entry(_count_row(0), "77")),
        "homes_occupation_zone",
    ),
    "count_zone_empty": (
        "occupations",
        _counts(_entry(_count_row(0), "")),
        "homes_occupation_shape",
    ),
    "count_left_out": (
        "occupations",
        _counts(_without("9"), "1"),
        "homes_occupation_shape",
    ),
    "unmapped_left_out": (
        "occupations",
        _counts(_without("unmapped"), "1"),
        "homes_occupation_shape",
    ),
    "unmapped_nought": (
        "occupations",
        _counts(_entry(0, "unmapped"), "1"),
        "homes_occupation_shape",
    ),
    "unmapped_of_an_empty_count": (
        "occupations",
        _counts(_entry(None, "9"), "1"),
        "homes_occupation_shape",
    ),
    "municipality_empty": ("municipalities", _entry(""), "homes_family_margin"),
    "municipality_number": ("municipalities", _entry(1), "homes_family_margin"),
    "municipality_other": ("municipalities", _entry("M9"), "homes_family_margin"),
    "municipalities_pairs": ("municipalities", _twice("M2"), "homes_family_margin"),
    "capacities_pairs": ("capacities", _twice({}), "homes_family_margin"),
    "capacity_municipality_empty": (
        "capacities",
        _entry({"family_housing": 1}, ""),
        "homes_family_margin",
    ),
    "capacity_pairs": ("capacities", _family(50, last=True), "homes_family_margin"),
    "capacity_pairs_first": (
        "capacities",
        _family(50, last=False),
        "homes_family_margin",
    ),
    "capacity_absent": ("capacities", _family(None), "homes_family_margin"),
    "capacity_truth": (
        "capacities",
        _entry({"family_housing": True}, "M2"),
        "homes_family_margin",
    ),
    "capacity_above": ("capacities", _family(2**63), "homes_family_margin"),
    "capacity_below_unused": (
        "capacities",
        _entry({"family_housing": -1}, "M2"),
        "homes_family_margin",
    ),
    "weight_below": ("weights", _weight(weight=Decimal(-1)), "homes_weights_shape"),
    "weight_whole": ("weights", _weight(weight=1), "homes_weights_shape"),
    "weight_endless": (
        "weights",
        _weight(weight=Decimal("Infinity")),
        "homes_weights_shape",
    ),
    "weight_kind": ("weights", _weight(kind="work"), "homes_weights_shape"),
    "weight_cell_below": ("weights", _weight(cell=-1), "homes_weights_shape"),
    "weight_cell_above": ("weights", _weight(cell=2**63), "homes_weights_shape"),
    "weight_cell_truth": ("weights", _weight(cell=True), "homes_weights_shape"),
    "weight_cell_twice": ("weights", _weight(cell=102), "homes_weights_shape"),
    "weight_zone_other": ("weights", _weight(zone="77"), "homes_weights_shape"),
    "weight_zone_type": (
        "weights",
        _weight(zone=_OtherText("1")),
        "homes_weights_shape",
    ),
    "weight_zone_number": ("weights", _weight(zone=1), "homes_weights_shape"),
    "grid_other": (
        "parameters",
        _parameter(within_zone_weight_source="constrained_2020"),
        "homes_grid_source",
    ),
    "provenance_other": (
        "weights",
        lambda weights: replace(
            weights, provenance=replace(weights.provenance, source_id="SYN-other")
        ),
        "homes_grid_source",
    ),
    "seed_number": ("seed", _to(7), "homes_seed_shape"),
    "seed_empty": ("seed", _to(""), "homes_seed_shape"),
}


@pytest.mark.parametrize("case", SLOT_INPUTS)
def test_wrong_input_of_the_slots(case):
    name, change, reason = SLOT_INPUTS[case]
    assert _slots_from(**{name: change}) == _closed(reason)


def _range_case(ends):
    return "parameters", _parameter(wage_sorting_range=ends), "homes_sort_unreached"


SORT_INPUTS = {
    "person_empty": ("classes", _first(person_id=""), "homes_person_set"),
    "person_twice": ("classes", lambda rows: (*rows, rows[0]), "homes_person_set"),
    "class_number": ("classes", _first(housing_class=7), "homes_class_infeasible"),
    "group_other": ("groups", _entry("10"), "homes_group_unknown"),
    "groups_pairs": ("groups", _twice("2"), "homes_person_set"),
    "slot_zone_number": ("slots", _first(zone=1), "homes_frame_cell"),
    "slot_zone_empty": ("slots", _first(zone=""), "homes_frame_cell"),
    "slot_two_zones": (
        "slots",
        lambda rows: (*rows[:-1], replace(rows[-1], zone="7", cell=rows[0].cell)),
        "homes_frame_cell",
    ),
    "slot_group_number": ("slots", _first(occupation_group=1), "homes_person_set"),
    "slot_group_other": ("slots", _first(occupation_group="10"), "homes_person_set"),
    "slot_cell_truth": ("slots", _first(cell=True), "homes_frame_cell"),
    "slot_cell_other": ("slots", _first(cell=98765), "homes_frame_cell"),
    "slot_left_out": ("slots", lambda rows: rows[1:], "homes_person_set"),
    "pay_nought": ("pay", _entry(Fraction(0)), "homes_pay_shape"),
    "pay_below": ("pay", _entry(Fraction(-2000)), "homes_pay_shape"),
    "pay_part_of_a_cent": ("pay", _entry(Fraction(2000, 3)), "homes_pay_shape"),
    "pay_above": ("pay", _entry(Fraction(10**16)), "homes_pay_shape"),
    "pay_whole": ("pay", _entry(2000), "homes_pay_shape"),
    "pay_person_empty": ("pay", _entry(Fraction(1), ""), "homes_pay_shape"),
    "pay_pairs": ("pay", _twice(Fraction(1)), "homes_pay_shape"),
    "district_cell_below": ("districts", _entry("D01", -1), "homes_frame_cell"),
    "district_cell_above": ("districts", _entry("D01", 2**63), "homes_frame_cell"),
    "district_empty": ("districts", _entry(""), "homes_frame_cell"),
    "district_number": ("districts", _entry(7), "homes_frame_cell"),
    "districts_pairs": ("districts", _twice("D02"), "homes_frame_cell"),
    "price_year": (
        "prices",
        lambda prices: replace(prices, period="2024"),
        "homes_prices_shape",
    ),
    "price_type": (
        "prices",
        lambda prices: replace(prices, property_type="commercial"),
        "homes_prices_shape",
    ),
    "median_nought": ("prices", _medians(_entry(Decimal(0))), "homes_prices_shape"),
    "median_whole": ("prices", _medians(_entry(1000)), "homes_prices_shape"),
    "median_endless": (
        "prices",
        _medians(_entry(Decimal("Infinity"))),
        "homes_prices_shape",
    ),
    "median_district_empty": (
        "prices",
        _medians(_entry(Decimal(1), "")),
        "homes_prices_shape",
    ),
    "median_district_blank": (
        "prices",
        _medians(_entry(Decimal(1), " D01")),
        "homes_prices_shape",
    ),
    "medians_pairs": ("prices", _medians(_twice(Decimal(1))), "homes_prices_shape"),
    "median_part_of_a_cent": (
        "prices",
        _medians(_entry(Decimal("1250.001"))),
        "homes_prices_shape",
    ),
    "median_above": (
        "prices",
        _medians(_entry(Decimal(10**10), "D12")),
        "homes_prices_shape",
    ),
    "target_above": (
        "parameters",
        _parameter(wage_sorting="0.61"),
        "homes_sort_unreached",
    ),
    "target_below": (
        "parameters",
        _parameter(wage_sorting="-0.01"),
        "homes_sort_unreached",
    ),
    "target_words": (
        "parameters",
        _parameter(wage_sorting="mild"),
        "homes_sort_unreached",
    ),
    "range_of_numbers": (
        "parameters",
        _parameter(wage_sorting_range=(0, 1)),
        "homes_sort_unreached",
    ),
    "range_as_text": _range_case("01"),
    "range_as_list": _range_case(["0", "0.6"]),
    "range_of_one": _range_case(("0.3",)),
    "range_of_three": _range_case(("0", "0.3", "0.6")),
    "range_in_words": _range_case(("0", "mild")),
    "range_with_a_blank": _range_case(("0", "0.6 ")),
    "range_as_a_ratio": _range_case(("0", "3/5")),
    "range_turned_round": _range_case(("0.6", "0")),
    "range_below_a_correlation": _range_case(("-1.05", "0.6")),
    "range_above_a_correlation": _range_case(("0", "1.05")),
    "seed_number": ("seed", _to(7), "homes_seed_shape"),
    "seed_empty": ("seed", _to(""), "homes_seed_shape"),
}


@pytest.mark.parametrize("case", SORT_INPUTS)
def test_wrong_input_of_the_sorting(case):
    name, change, reason = SORT_INPUTS[case]
    assert _sorted_from(**{name: change}) == _closed(reason)


def test_correct_inputs_of_both_helpers_are_not_refused():
    assert _slots_from() == _slots_with()
    assert _sorted_from() == _sort()


def test_pay_of_a_person_who_is_not_handed_changes_no_home():
    foreign = _entry(Fraction(9999), "SYN-foreign")
    assert _sorted_from(pay=foreign) == _sort()


def test_weight_source_that_fails_with_a_value_in_its_text():
    def failing(weights):
        def rows():
            yield weights.rows[0]
            raise RuntimeError(f"{weights.rows[0].cell}-SYN-kept-back")

        return replace(weights, rows=rows())

    assert _slots_from(weights=failing) == _closed("homes_weights_shape")


def test_fields_that_no_home_depends_on():
    """Counts and labels beside the read fields change neither helper."""
    slots = _slots_from(
        occupations=lambda rows: replace(
            rows, empty_count=7, absent_zone_count=7, sha256="SYN-other"
        ),
        capacities=_entry(
            {"family_housing": 100, "labour_accommodation": 7, "institution": 7}
        ),
        weights=lambda rows: replace(
            rows,
            total=Decimal(7),
            left_out_count=7,
            left_out_weight=Decimal(7),
            provenance=Provenance(SOURCE, "SYN-year", "SYN-other", "SYN-other"),
        ),
    )
    assert slots == _slots_with()
    homes = _sorted_from(
        prices=lambda rows: replace(rows, missing_district_count=7, sha256="SYN-other")
    )
    assert homes == _sort()


def _unmapped_zones(**fields):
    """Family homes of ten persons without a group in two zones of 450 employed."""
    even = {**dict.fromkeys(GROUPS, 50), "unmapped": 450}
    counts = {"1": {**even, **fields}, "2": even}
    slots = _slots_from(
        classes=lambda rows: tuple(
            HousingClass(row.person_id, "family_housing") for row in rows
        ),
        groups=lambda rows: dict.fromkeys(rows, "unmapped"),
        labour_zones=_to({}),
        occupations=lambda rows: replace(rows, counts=counts),
    )
    if slots == _closed("homes_occupation_shape"):
        return slots
    return Counter(slot.zone for slot in slots)


def test_count_of_persons_without_a_group_that_does_not_follow_from_the_others():
    assert _unmapped_zones() == {"1": 5, "2": 5}
    assert _unmapped_zones(unmapped=0) == _closed("homes_occupation_shape")


def test_zone_with_one_empty_count_gives_no_home_without_a_group():
    empty = {"9": None, "unmapped": None}
    assert _unmapped_zones(**empty) == {"2": 10}


@pytest.mark.parametrize(("district", "price"), (("D01", "0.01"), ("D12", "9" * 10)))
def test_smallest_and_largest_price_that_the_release_can_hold(district, price):
    """The order of the districts stays, and so does every home."""
    ends = Decimal(price) + (Decimal("0.99") if district == "D12" else 0)
    assert _sorted_from(prices=_medians(_entry(ends, district))) == _sort()


def _pair_sorted(target, first_pay=3000, ends=BASE.wage_sorting_range):
    people = ("SYN-two-a", "SYN-two-b")
    return _outcome(
        families.sort_homes,
        (Slot("1", "1", 101), Slot("2", "1", 102)),
        tuple(HousingClass(person, "family_housing") for person in people),
        dict.fromkeys(people, "1"),
        {people[0]: Fraction(first_pay), people[1]: Fraction(5000)},
        {101: "D01", 102: "D02"},
        Prices(
            {"D01": Decimal(1000), "D02": Decimal(2000)},
            0,
            "2025",
            "residential",
            "SYN-invented-prices",
        ),
        replace(BASE, wage_sorting=target, wage_sorting_range=ends),
        "SYN-two",
    )


def test_perfect_order_against_a_target_that_no_order_has():
    assert _pair_sorted("1.05") == _closed("homes_sort_unreached")


def test_impossible_target_inside_two_ends_that_no_correlation_has():
    unreached = _closed("homes_sort_unreached")
    assert _pair_sorted("1.05", ends="02") == unreached
    assert _pair_sorted("1.05", ends=("0", "1.05")) == unreached


def test_target_at_the_end_of_another_declared_range():
    homes = _pair_sorted("1", ends=("-1", "1")).homes
    assert {home.person_id: home.cell for home in homes} == {
        "SYN-two-a": 101,
        "SYN-two-b": 102,
    }


def _three_sorted(first_pay, last_pay=3000, prices=(1000, 2000, 3000)):
    people = ("SYN-three-a", "SYN-three-b", "SYN-three-c")
    prices = dict(zip(("D01", "D02", "D03"), map(Decimal, prices), strict=True))
    return _outcome(
        families.sort_homes,
        (Slot("1", "1", 101), Slot("3", "1", 103), Slot("2", "2", 102)),
        tuple(HousingClass(person, "family_housing") for person in people),
        dict(zip(people, ("1", "1", "2"), strict=True)),
        dict(zip(people, map(Fraction, (first_pay, 1000, last_pay)), strict=True)),
        {101: "D01", 102: "D02", 103: "D03"},
        Prices(prices, 0, "2025", "residential", "SYN-invented-prices"),
        replace(BASE, wage_sorting="0.6"),
        "SYN-three",
    )


def test_pay_below_nought_moves_nobody_into_another_home():
    homes = {home.person_id: home.cell for home in _three_sorted(2000).homes}
    assert homes == {"SYN-three-a": 103, "SYN-three-b": 101, "SYN-three-c": 102}
    assert _three_sorted(-2000) == _closed("homes_pay_shape")


def test_price_with_part_of_a_cent_moves_nobody_into_another_home():
    result = _three_sorted(3000, 2000, (2000, 1000, 3000))
    homes = {home.person_id: home.cell for home in result.homes}
    assert homes == {"SYN-three-a": 103, "SYN-three-b": 101, "SYN-three-c": 102}
    moved = _three_sorted(3000, 2000, ("3000.001", 1000, 3000))
    assert moved == _closed("homes_prices_shape")
