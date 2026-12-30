"""Invented Public rows for the table of all residents. No row here is a real one."""

import ast
from dataclasses import FrozenInstanceError, fields
from decimal import Decimal as D
from fractions import Fraction
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.mobility.models import COUNT_LIMIT, PLACES_LIMIT
from eii_custodian.worldgen import residents
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.residence.people import (
    PeopleInputs,
    comparisons,
    people_table,
)
from eii_custodian.worldgen.residents import (
    ResidentsError,
    municipal_part,
    public_parts,
    zone_part,
)

MA, MB, MC, MD = "SYN-MA", "SYN-MB", "SYN-MC", "SYN-MD"
Z1, Z2, Z3, Z4, Z9 = "SYN-Z1", "SYN-Z2", "SYN-Z3", "SYN-Z4", "SYN-Z9"
FAMILY, LABOUR, INSTITUTION = HOMES = (
    "family_housing",
    "labour_accommodation",
    "institution",
)
TYPES = ("households", "labour_camps", "public_housing")
OPEN = (
    "population_2020",
    "occupations_2020",
    "sectors_2020",
    "labour_weights",
    "exponent",
)
GROUPS = (*"0123456789", "unmapped")


def _level(municipality, indicator, value, period="2025", unit="persons"):
    return {
        "municipality_code": municipality,
        "period": period,
        "indicator": indicator,
        "value": value,
        "unit": unit,
        "source_id": "SYN-source",
    }


def _night(municipality, household_type, value, period="2020", unit="persons"):
    return {
        "municipality_code": municipality,
        "period": period,
        "household_type": household_type,
        "value": value,
        "unit": unit,
        "source_id": "SYN-source",
    }


def _reading(zone, period, value, utility="electricity", unit="kWh", partial=False):
    return {
        "zone_code": zone,
        "period": period,
        "utility": utility,
        "value": value,
        "unit": unit,
        "partial_year": partial,
    }


def _zone(zone, municipality):
    return {
        "zone_code": zone,
        "name_en": "SYN-area",
        "name_ar": "SYN-area",
        "municipality_code": municipality,
        "geometry": None,
        "source_id": "SYN-source",
    }


def _homes(family, labour, institution):
    return dict(zip(HOMES, (family, labour, institution), strict=True))


def _nights(municipality, counts, period="2020"):
    return [
        _night(municipality, kind, D(n), period)
        for kind, n in zip(TYPES, counts, strict=True)
    ]


def _tables():
    return {
        "population": [
            _level(MA, "residents", D("1000.0000")),
            _level(MA, "employed", D("700.0000")),
            _level(MB, "residents", D("5.0000")),
            _level(MB, "employed", D("3.0000")),
            _level(MC, "residents", D("200.0000")),
            _level(MC, "employed", D("120.0000")),
        ],
        "night": [
            *_nights(MA, (600, 300, 100)),
            *_nights(MB, (1, 1, 0)),
            *_nights(MC, (3, 1, 4)),
        ],
        "zones": [_zone(Z1, MA), _zone(Z2, MA), _zone(Z3, MB), _zone(Z4, MC)],
        "utility": [
            _reading(Z1, "2021", D("1234.56")),
            _reading(Z1, "2025", D("2469.12")),
            _reading(Z2, "2021", D("500.00")),
            _reading(Z2, "2025", D("0.00")),
            _reading(Z3, "2021", D("0.25")),
            _reading(Z3, "2025", D("0.75")),
            _reading(Z4, "2021", D("10.10")),
            _reading(Z4, "2025", D("9.90")),
        ],
    }


# By hand. MA: 1000 times 6/10, 3/10 and 1/10. MB: five people in two equal
# halves are 3, 2 and 0 (decision 0219 item 5). MC: 200 times 3/8, 1/8 and 4/8.
RESIDENTS = {MA: 1000, MB: 5, MC: 200}
EMPLOYED = {MA: 700, MB: 3, MC: 120}
CAPACITIES = {MA: _homes(600, 300, 100), MB: _homes(3, 2, 0), MC: _homes(75, 25, 100)}
ZONES = {Z1: MA, Z2: MA, Z3: MB, Z4: MC}
# 1234.56 is 123456/100 = 30864/25, and 2469.12 is twice that.
BEFORE = {Z1: Fraction(30864, 25), Z2: 500, Z3: Fraction(1, 4), Z4: Fraction(101, 10)}
AFTER = {Z1: Fraction(61728, 25), Z2: 0, Z3: Fraction(3, 4), Z4: Fraction(99, 10)}


def _parts(tables, drift="0"):
    return public_parts(
        tables["population"],
        tables["night"],
        drift,
        tables["zones"],
        tables["utility"],
    )


def _exact(value):
    """Equal values of equal types, in the same order of keys."""
    if isinstance(value, dict):
        return [(key, _exact(item)) for key, item in value.items()]
    return (type(value), value)


def _plain(part):
    return {f.name: _exact(getattr(part, f.name)) for f in fields(part)}


def _check_by_hand(municipal, zone):
    assert _exact(municipal.residents) == _exact(RESIDENTS)
    assert _exact(municipal.employed) == _exact(EMPLOYED)
    assert _exact(municipal.capacities) == _exact(CAPACITIES)
    assert _exact(zone.zones) == _exact(ZONES)
    assert _exact(zone.electricity_2021) == _exact(BEFORE)
    assert _exact(zone.electricity_2025) == _exact(AFTER)
    assert zone.left_out == ()


def test_t1_three_municipalities_by_hand_in_two_orders():
    tables = _tables()
    municipal, zone = _parts(tables)
    _check_by_hand(municipal, zone)
    for code, total in municipal.residents.items():
        assert sum(municipal.capacities[code].values()) == total
    turned = {key: list(reversed(rows)) for key, rows in tables.items()}
    again, zone_again = _parts(turned)
    assert _plain(again) == _plain(municipal)
    assert _plain(zone_again) == _plain(zone)
    alone = municipal_part(tables["population"], tables["night"], "0")
    assert _plain(alone) == _plain(municipal)


@pytest.mark.parametrize(
    ("drift", "expected"),
    [
        ("0", (500, 300, 200)),
        # Decision 0219 items 2 and 3: the points go to labour accommodation
        # and are taken from family housing. The institution keeps its share.
        ("5", (450, 350, 200)),
        ("-5", (550, 250, 200)),
    ],
)
def test_t2_each_type_lands_in_its_class(drift, expected):
    population = [
        _level(MA, "residents", D("1000.0000")),
        _level(MA, "employed", D("1.0000")),
    ]
    # households 500, labour camps 300, public housing 200: three unequal counts.
    part = municipal_part(population, _nights(MA, (500, 300, 200)), drift)
    assert _exact(part.capacities) == _exact({MA: _homes(*expected)})
    assert part.capacities[MA][FAMILY] == expected[0]
    assert part.capacities[MA][LABOUR] == expected[1]
    assert part.capacities[MA][INSTITUTION] == expected[2]


def _chain(error):
    """The error and every error behind it, shown or hidden."""
    found, waiting = [], [error]
    while waiting:
        one = waiting.pop()
        if one is not None and not any(one is other for other in found):
            found.append(one)
            waiting += [one.__cause__, one.__context__]
    return found


@pytest.mark.parametrize(
    ("counts", "drift"),
    [
        ((500, 300, 200), "SYN-foreign"),
        ((500, 300, 200), "60"),
        ((0, 0, 0), "0"),
    ],
)
def test_t2_the_refusal_of_the_margins_passes_through(counts, drift):
    population = [_level(MA, "residents", D(10)), _level(MA, "employed", D(1))]
    with pytest.raises(WorldRefusal) as caught:
        municipal_part(population, _nights(MA, counts), drift)
    assert type(caught.value) is WorldRefusal
    assert caught.value.args == ("housing_share_out_of_range",)
    assert _chain(caught.value) == [caught.value]


def _beside():
    """Rows that are not asked for, complete and with numbers of their own."""
    return {
        "population": [
            _level(MA, "residents", D("900.0000"), period="2024"),
            _level(MA, "employed", D("650.0000"), period="2024"),
            _level(MB, "residents", D("4.0000"), period="2024"),
            _level(MB, "employed", D("2.0000"), period="2024"),
            _level(MC, "residents", D("150.0000"), period="2024"),
            _level(MC, "employed", D("100.0000"), period="2024"),
            _level(MA, "residents", D("800.0000"), period="2020"),
            _level(MA, "households", D("41.0000"), unit="households"),
            _level(MB, "households", D("2.0000"), unit="households"),
            # A word or a year that only begins like a used one is another one.
            _level(MA, "residents_total", D("999.0000")),
            _level(MB, "residents", D("998.0000"), period="2025-12"),
            _level(MC, "employed", D("997.0000"), period="20250"),
        ],
        "night": [
            *_nights(MA, (100, 800, 100), period="2015"),
            *_nights(MB, (0, 4, 1), period="2015"),
            *_nights(MC, (5, 2, 1), period="2015"),
            _night(MA, "households", D("996.0000"), period="2020-12"),
        ],
        "zones": [],
        "utility": [
            _reading(Z1, "2021", D("7"), utility="water", unit="m3"),
            _reading(Z1, "2025", D("8"), utility="water", unit="m3"),
            _reading(Z2, "2021", D("9"), utility="water", unit="m3"),
            _reading(Z2, "2025", D("11"), utility="water", unit="m3"),
            _reading(Z3, "2025", D("13"), utility="water", unit="m3"),
            _reading(Z4, "2021", D("17"), utility="water", unit="m3"),
            _reading(Z1, "2022", D("1300.00")),
            _reading(Z1, "2024", D("2400.00")),
            _reading(Z2, "2024", D("19.00")),
            _reading(Z3, "2023", D("23.00")),
            _reading(Z4, "2026", D("4.40"), partial=True),
            _reading(Z1, "2021", D("5.00"), utility="electricity_total"),
            _reading(Z2, "20211", D("6.00")),
            _reading(Z3, "2025", D("7.00"), utility="Electricity"),
        ],
    }


def test_t3_rows_not_asked_for_do_not_move_the_result():
    tables, beside = _tables(), _beside()
    for key, rows in beside.items():
        for index, row in enumerate(rows):
            # Before, between and after the used rows.
            tables[key].insert((2 * index) % (len(tables[key]) + 1), row)
    municipal, zone = _parts(tables)
    _check_by_hand(municipal, zone)


def test_t3_a_row_passed_over_is_not_checked():
    tables = _tables()
    tables["population"] += [
        _level(MA, "residents", D("0.5"), period="2024", unit="SYN-unit"),
        _level(MA, "residents", None, period="2024"),
        _level(MA, "residents", D("1"), period="2024"),
        _level(MA, "households", "SYN-text", unit="households"),
    ]
    tables["night"] += [
        _night(MA, "SYN-type", D("0.5"), period="2015", unit="SYN-unit"),
        _night(MA, "households", D("-1"), period="2015"),
        _night(MA, "households", D("3"), period="2015"),
    ]
    tables["utility"] += [
        _reading(Z1, "2025", D("NaN"), utility="water", unit="SYN-unit", partial=True),
        _reading(Z1, "2025", D("1"), utility="water", unit="m3"),
        _reading(Z1, "2026", None, partial=True),
        _reading(Z1, "2026", D("2"), partial=True),
    ]
    municipal, zone = _parts(tables)
    _check_by_hand(municipal, zone)


def test_t4_readings_stay_exact_and_a_zone_without_a_row_is_named():
    tables = _tables()
    tables["utility"] += [
        _reading(Z9, "2021", D("77.77")),
        _reading("SYN-Z8", "2025", D("88.88")),
    ]
    zone = zone_part(tables["zones"], tables["utility"])
    assert _exact(zone.zones) == _exact(ZONES)
    assert _exact(zone.electricity_2021) == _exact(BEFORE)
    assert _exact(zone.electricity_2025) == _exact(AFTER)
    # Two decimals stay exact: no machine number and no rounding in between.
    assert zone.electricity_2021[Z1] * 100 == 123456
    assert zone.electricity_2025[Z1] * 100 == 246912
    assert type(zone.electricity_2021[Z2]) is int
    assert type(zone.electricity_2025[Z2]) is int and zone.electricity_2025[Z2] == 0
    assert zone.left_out == ("SYN-Z8", Z9)
    assert Z9 not in zone.zones
    assert Z9 not in zone.electricity_2021 and Z9 not in zone.electricity_2025


@pytest.mark.parametrize("year", ["2021", "2025"])
@pytest.mark.parametrize("code", [Z1, Z4])
def test_t4_a_missing_reading_refuses(code, year):
    tables = _tables()
    tables["utility"] = [
        row
        for row in tables["utility"]
        if (row["zone_code"], row["period"]) != (code, year)
    ]
    _refused("residents_missing", tables)
    with pytest.raises(ResidentsError, match=r"^residents_missing$"):
        zone_part(tables["zones"], tables["utility"])


def _refused(word, tables, drift="0"):
    with pytest.raises(WorldRefusal) as caught:
        _parts(tables, drift)
    error = caught.value
    assert type(error) is ResidentsError
    assert error.args == (word,)
    assert str(error) == word
    assert repr(error) == f"ResidentsError({word!r})"
    assert error.__cause__ is error.__context__ is None
    assert not vars(error)


def _first(rows, **wanted):
    return next(
        row for row in rows if all(row[key] == value for key, value in wanted.items())
    )


NEEDED = {
    "population": ("municipality_code", "period", "indicator", "value", "unit"),
    "night": ("municipality_code", "period", "household_type", "value", "unit"),
    "zones": ("zone_code", "municipality_code"),
    "utility": ("zone_code", "period", "utility", "value", "unit", "partial_year"),
}


@pytest.mark.parametrize(
    ("table", "column"),
    [(table, column) for table, columns in NEEDED.items() for column in columns],
)
def test_t5_a_missing_column_refuses(table, column):
    tables = _tables()
    del tables[table][1][column]
    _refused("residents_column", tables)


def test_t5_a_column_that_is_not_read_may_be_absent():
    tables = _tables()
    for row in tables["population"] + tables["night"] + tables["zones"]:
        del row["source_id"]
    for row in tables["zones"]:
        del row["name_en"], row["name_ar"], row["geometry"]
    _check_by_hand(*_parts(tables))


REPEATS = {
    "population_residents": ("population", _level(MB, "residents", D("6.0000"))),
    "population_employed": ("population", _level(MB, "employed", D("2.0000"))),
    "night": ("night", _night(MC, "labour_camps", D("2.0000"))),
    "zones": ("zones", _zone(Z2, MA)),
    "zones_moved": ("zones", _zone(Z3, MC)),
    "utility_before": ("utility", _reading(Z3, "2021", D("0.50"))),
    "utility_after": ("utility", _reading(Z3, "2025", D("0.50"))),
    "utility_no_zone": ("utility", _reading(Z9, "2021", D("5.00"))),
}


@pytest.mark.parametrize("case", sorted(REPEATS))
@pytest.mark.parametrize("place", ["last", "first"])
def test_t5_a_used_key_that_stands_twice_refuses(case, place):
    tables = _tables()
    table, row = REPEATS[case]
    if case == "utility_no_zone":
        tables[table].append(dict(row, value=D("6.00")))
    tables[table].insert(len(tables[table]) if place == "last" else 0, dict(row))
    _refused("residents_repeat", tables)


def test_t5_a_key_passed_over_may_stand_twice():
    tables = _tables()
    tables["population"] += [
        _level(MA, "residents", D(1), period="2024"),
        _level(MA, "residents", D(2), period="2024"),
    ]
    tables["night"] += [_night(MA, "households", D(1), period="2015")] * 2
    tables["utility"] += [_reading(Z1, "2025", D(1), utility="water", unit="m3")] * 2
    _check_by_hand(*_parts(tables))


def _changed(table, wanted, **change):
    tables = _tables()
    _first(tables[table], **wanted).update(change)
    return tables


UNITS = {
    "residents": ("population", {"indicator": "residents"}, "households"),
    "employed": ("population", {"indicator": "employed"}, "employees"),
    "night": ("night", {"household_type": "labour_camps"}, "households"),
    "before": ("utility", {"period": "2021"}, "m3"),
    "after": ("utility", {"period": "2025"}, "MWh"),
    "case": ("utility", {"period": "2025"}, "kwh"),
    "persons_case": ("population", {"indicator": "residents"}, "Persons"),
    "absent": ("night", {"household_type": "households"}, None),
    "holds_persons": ("population", {"indicator": "employed"}, "thousand persons"),
    "holds_kwh": ("utility", {"period": "2021"}, "kWh per year"),
    "blank_after": ("night", {"household_type": "public_housing"}, "persons "),
    "list": ("utility", {"period": "2021"}, ["kWh"]),
    # Each quantity has its one unit: persons are no energy and energy no persons.
    "persons_in_kwh": ("population", {"indicator": "residents"}, "kWh"),
    "night_in_kwh": ("night", {"household_type": "households"}, "kWh"),
    "reading_in_persons": ("utility", {"period": "2025"}, "persons"),
}


@pytest.mark.parametrize("case", sorted(UNITS))
def test_t5_another_unit_refuses(case):
    table, wanted, unit = UNITS[case]
    _refused("residents_unit", _changed(table, wanted, unit=unit))


@pytest.mark.parametrize("year", ["2021", "2025"])
@pytest.mark.parametrize("partial", [True, None, 0, "false"])
def test_t5_a_part_of_a_year_refuses(year, partial):
    tables = _changed(
        "utility", {"zone_code": Z3, "period": year}, partial_year=partial
    )
    _refused("residents_partial", tables)


@pytest.mark.parametrize(
    "kind",
    ["SYN-type", "institution", "Households", "households_all", "camps", None, 7, []],
)
def test_t5_a_household_type_outside_the_three_refuses(kind):
    tables = _changed("night", {"municipality_code": MB}, household_type=kind)
    _refused("residents_type", tables)


def _without(table, **wanted):
    tables = _tables()
    tables[table] = [
        row
        for row in tables[table]
        if any(row[key] != value for key, value in wanted.items())
    ]
    return tables


def _moved(table, period):
    tables = _tables()
    for row in tables[table]:
        row["period"] = period
    return tables


MISSING = {
    "type_households": lambda: _without(
        "night", municipality_code=MA, household_type="households"
    ),
    "type_labour_camps": lambda: _without(
        "night", municipality_code=MB, household_type="labour_camps"
    ),
    "type_public_housing": lambda: _without(
        "night", municipality_code=MC, household_type="public_housing"
    ),
    "indicator_residents": lambda: _without("population", indicator="residents"),
    "indicator_employed": lambda: _without("population", indicator="employed"),
    "year_population": lambda: _moved("population", "2024"),
    "year_night": lambda: _moved("night", "2015"),
    "year_before": lambda: _without("utility", period="2021"),
    "year_after": lambda: _without("utility", period="2025"),
    "no_population": lambda: _tables() | {"population": []},
    "no_night": lambda: _tables() | {"night": []},
    "no_zones": lambda: _tables() | {"zones": []},
    "no_utility": lambda: _tables() | {"utility": []},
}


@pytest.mark.parametrize("case", sorted(MISSING))
def test_t5_a_missing_type_indicator_or_year_refuses(case):
    _refused("residents_missing", MISSING[case]())


NUMBERED = {
    "residents": ("population", {"indicator": "residents"}),
    "employed": ("population", {"indicator": "employed"}),
    "night": ("night", {"household_type": "public_housing"}),
    "before": ("utility", {"period": "2021"}),
    "after": ("utility", {"period": "2025"}),
}
NO_NUMBERS = {
    "empty": None,
    "empty_text": "",
    "negative": D("-1"),
    "negative_part": D("-0.01"),
    "not_a_number": D("NaN"),
    "signalling": D("sNaN"),
    "no_end": D("Infinity"),
    "no_end_below": D("-Infinity"),
    "true": True,
    "false": False,
    "text": "12",
    "machine": 12.0,
    "machine_no_end": float("inf"),
    "machine_nan": float("nan"),
    "fraction": Fraction(12),
    "list": [D(12)],
    "too_fine": D("1E-401"),
    "too_large": D("1E+12"),
    "far_too_large": D("1E+999999"),
    "negative_whole": -1,
    "whole_too_large": 2**63,
}


@pytest.mark.parametrize("target", sorted(NUMBERED))
@pytest.mark.parametrize("case", sorted(NO_NUMBERS))
def test_t5_what_is_no_number_refuses(case, target):
    table, wanted = NUMBERED[target]
    _refused("residents_number", _changed(table, wanted, value=NO_NUMBERS[case]))


def test_t5_a_zero_stays_a_zero_and_a_whole_number_of_either_type_counts():
    tables = _tables()
    for row in tables["population"]:
        row["value"] = D("0.0000") if row["municipality_code"] == MB else row["value"]
    _first(tables["population"], municipality_code=MC, indicator="employed").update(
        value=120
    )
    _first(tables["utility"], zone_code=Z2, period="2021").update(value=500)
    _first(tables["utility"], zone_code=Z3, period="2025").update(value=D("-0.00"))
    municipal, zone = _parts(tables)
    assert _exact(municipal.residents) == _exact(RESIDENTS | {MB: 0})
    assert _exact(municipal.employed) == _exact(EMPLOYED | {MB: 0})
    assert _exact(municipal.capacities) == _exact(CAPACITIES | {MB: _homes(0, 0, 0)})
    assert _exact(zone.electricity_2021) == _exact(BEFORE)
    assert _exact(zone.electricity_2025) == _exact(AFTER | {Z3: 0})


WHOLE = {
    "residents": ("population", {"indicator": "residents"}, D("12.5000")),
    "employed": ("population", {"indicator": "employed"}, D("0.0001")),
    "night": ("night", {"household_type": "households"}, D("7.5")),
}


@pytest.mark.parametrize("case", sorted(WHOLE))
def test_t5_a_person_count_that_is_no_whole_number_refuses(case):
    table, wanted, value = WHOLE[case]
    _refused("residents_whole", _changed(table, wanted, value=value))


SHAPES = {
    "rows_none": lambda t: t.update(population=None),
    "rows_number": lambda t: t.update(utility=7),
    "row_list": lambda t: t["night"].append(["SYN-row"]),
    "row_none": lambda t: t["zones"].append(None),
    "row_text": lambda t: t["utility"].append("SYN-row"),
    "zone_none": lambda t: t["zones"][0].update(zone_code=None),
    "zone_empty": lambda t: t["zones"][0].update(zone_code=""),
    "zone_blank": lambda t: t["zones"][0].update(zone_code=" SYN-Z1"),
    "zone_number": lambda t: t["utility"][0].update(zone_code=7),
    "municipality_number": lambda t: t["zones"][0].update(municipality_code=7),
    "municipality_blank": lambda t: t["population"][0].update(municipality_code=" "),
    "municipality_none": lambda t: t["night"][0].update(municipality_code=None),
    "period_number": lambda t: t["population"][0].update(period=2025),
    "period_none": lambda t: t["night"][0].update(period=None),
    "period_list": lambda t: t["utility"][0].update(period=["2021"]),
    "indicator_none": lambda t: t["population"][0].update(indicator=None),
    "utility_number": lambda t: t["utility"][0].update(utility=7),
}


@pytest.mark.parametrize("case", sorted(SHAPES))
def test_t5_a_wrong_shape_refuses(case):
    tables = _tables()
    SHAPES[case](tables)
    _refused("residents_shape", tables)


DRIFTS = {
    "whole": 5,
    "nought": 0,
    "empty": None,
    "machine": 0.0,
    "decimal": D("0"),
    "fraction": Fraction(5),
    "bytes": b"0",
    "list": ["0"],
}


@pytest.mark.parametrize("case", sorted(DRIFTS))
def test_t5_a_drift_that_is_no_text_refuses(case):
    _refused("residents_shape", _tables(), DRIFTS[case])


WORDS = (
    "residents_shape",
    "residents_column",
    "residents_repeat",
    "residents_unit",
    "residents_partial",
    "residents_type",
    "residents_missing",
    "residents_number",
    "residents_whole",
    "residents_places",
)


def test_t5_the_words_are_closed():
    assert residents.REFUSALS == frozenset(WORDS)
    assert issubclass(ResidentsError, WorldRefusal)
    assert str(ResidentsError("SYN-invalid")) == "residents_shape"
    assert str(ResidentsError(["SYN-invalid"])) == "residents_shape"
    for word in WORDS:
        assert ResidentsError(word).args == (word,)


def _one_more(source):
    tables = _tables()
    if source == "night":
        tables["night"] += _nights(MD, (2, 1, 1))
    elif source == "zones":
        tables["zones"].append(_zone(Z9, MD))
        tables["utility"] += [
            _reading(Z9, "2021", D("3.00")),
            _reading(Z9, "2025", D("4.00")),
        ]
    else:
        tables["population"].append(_level(MD, source, D("9.0000")))
    return tables


def _one_less(source):
    if source == "night":
        return _without("night", municipality_code=MC)
    if source == "zones":
        return _without("zones", zone_code=Z4)
    return _without("population", municipality_code=MC, indicator=source)


@pytest.mark.parametrize("change", [_one_more, _one_less])
@pytest.mark.parametrize("source", ["residents", "employed", "night", "zones"])
def test_t6_the_places_differ(source, change):
    tables = change(source)
    lengths = {key: len(rows) for key, rows in tables.items()}
    assert lengths != {key: len(rows) for key, rows in _tables().items()}
    _refused("residents_places", tables)


def test_t6_each_part_alone_does_not_see_the_other():
    # The zones of one more municipality are a fault of the two parts together.
    tables = _one_more("zones")
    assert zone_part(tables["zones"], tables["utility"]).zones[Z9] == MD
    assert (
        MD not in municipal_part(tables["population"], tables["night"], "0").residents
    )


def test_t7_the_fields_are_those_of_the_table_of_all_residents():
    municipal, zone = _parts(_tables())
    handed = [f.name for f in fields(municipal)] + [f.name for f in fields(zone)]
    assert handed == [
        "residents",
        "employed",
        "capacities",
        "zones",
        "electricity_2021",
        "electricity_2025",
        "left_out",
    ]
    wanted = [f.name for f in fields(PeopleInputs) if f.name != "covered"]
    assert len(wanted) + 1 == len(fields(PeopleInputs))
    # left_out reports what was passed over; it is no field of the table.
    assert "left_out" not in wanted
    assert sorted([*handed, *OPEN]) == sorted([*wanted, "left_out"])
    assert len({*handed, *OPEN}) == len(handed) + len(OPEN)


def test_t7_what_is_open_is_said_once_and_has_no_default():
    source = Path(residents.__file__).read_text(encoding="utf-8")
    head = ast.get_docstring(ast.parse(source), clean=False)
    assert head == residents.__doc__
    for field in OPEN:
        assert head.count(field) == 1
        assert source.count(field) == 1
        assert not hasattr(residents, field)
    assert "covered" not in source
    assert "PeopleInputs" in head and "F3" in head and "0219" in head
    assert "census night" in head
    for function in (municipal_part, zone_part, public_parts):
        assert function.__defaults__ is None and function.__kwdefaults__ is None


def test_r1_the_module_opens_no_file_asks_no_site_and_draws_nothing():
    tree = ast.parse(Path(residents.__file__).read_text(encoding="utf-8"))
    imported = {}
    for node in ast.walk(tree):
        assert not isinstance(node, ast.Import)
        if isinstance(node, ast.ImportFrom):
            assert node.level == 0 and node.module not in imported
            imported[node.module] = sorted(alias.name for alias in node.names)
    # No reader of files, no network, no clock, no draw and no log among them.
    assert imported == {
        "collections.abc": ["Callable", "Iterable", "Iterator"],
        "dataclasses": ["dataclass"],
        "decimal": ["Decimal"],
        "fractions": ["Fraction"],
        "eii_custodian.mobility.door": ["number", "text", "typed_mapping", "whole"],
        "eii_custodian.mobility.models": ["MobilityRefusal"],
        "eii_custodian.worldgen.employment.inputs": ["WorldRefusal"],
        "eii_custodian.worldgen.residence.margins": ["KINDS", "housing_capacities"],
        "eii_custodian.worldgen.residence.people": ["_Silent"],
    }
    used = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    used |= {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute)}
    assert not used & {
        "open",
        "print",
        "eval",
        "exec",
        "compile",
        "input",
        "breakpoint",
        "getattr",
        "globals",
        "locals",
        "vars",
        "__import__",
        "__builtins__",
    }


def _open_fields():
    """Invented values for the five open fields; nothing of them is in the module."""
    zones = (Z1, Z2, Z3, Z4)
    return {
        "population_2020": dict(zip(zones, (4, 4, 4, 4), strict=True)),
        "exponent": "0.5",
        "labour_weights": dict(zip(zones, (1, 1, 2, 1), strict=True)),
        "occupations_2020": {
            z: dict.fromkeys(GROUPS, 0) | {"1": a, "2": b}
            for z, (a, b) in zip(zones, [(2, 2), (2, 0), (1, 2), (3, 1)], strict=True)
        },
        "sectors_2020": {
            z: {"private": a, "other": b}
            for z, (a, b) in zip(zones, [(2, 2), (2, 0), (0, 3), (1, 3)], strict=True)
        },
    }


def test_t8_the_results_go_through_the_table_of_all_residents():
    # The shape and the arithmetic only. The five open fields are invented
    # here, so this is no statement about real people.
    tables = {
        "population": [
            _level(MA, "residents", D("10.0000")),
            _level(MA, "employed", D("6.0000")),
            _level(MB, "residents", D("6.0000")),
            _level(MB, "employed", D("3.0000")),
            _level(MC, "residents", D("9.0000")),
            _level(MC, "employed", D("4.0000")),
        ],
        "night": [
            *_nights(MA, (3, 2, 0)),
            *_nights(MB, (2, 2, 2)),
            *_nights(MC, (4, 4, 1)),
        ],
        "zones": _tables()["zones"],
        "utility": [
            _reading(Z1, "2021", D("1.50")),
            _reading(Z1, "2025", D("6.00")),
            _reading(Z2, "2021", D("2.25")),
            _reading(Z2, "2025", D("2.25")),
            _reading(Z3, "2021", D("0.50")),
            _reading(Z3, "2025", D("4.50")),
            _reading(Z4, "2021", D("8.00")),
            _reading(Z4, "2025", D("2.00")),
        ],
    }
    municipal, zone = _parts(tables)
    values = {
        f.name: getattr(part, f.name)
        for part in (municipal, zone)
        for f in fields(part)
        if f.name != "left_out"
    }
    data = PeopleInputs(**values, **_open_fields())
    table = people_table(data)
    pairs = {
        (p.check, p.area, p.category): (p.observed, p.target)
        for p in comparisons(table, data)
        if p.check in {"F1", "F2", "F3"}
    }
    # By hand: the levels as handed, and 10 times 3/5 and 2/5, 6 in three
    # equal thirds, 9 times 4/9, 4/9 and 1/9.
    by_hand = {
        ("F1", MA, None): 10,
        ("F1", MB, None): 6,
        ("F1", MC, None): 9,
        ("F2", MA, None): 6,
        ("F2", MB, None): 3,
        ("F2", MC, None): 4,
        ("F3", MA, FAMILY): 6,
        ("F3", MA, LABOUR): 4,
        ("F3", MA, INSTITUTION): 0,
        ("F3", MB, FAMILY): 2,
        ("F3", MB, LABOUR): 2,
        ("F3", MB, INSTITUTION): 2,
        ("F3", MC, FAMILY): 4,
        ("F3", MC, LABOUR): 4,
        ("F3", MC, INSTITUTION): 1,
    }
    assert pairs == {key: (n, n) for key, n in by_hand.items()}
    assert sum(c.people for c in table.counts) == 25


def _storable(value):
    """What the door of the movement side lets through, and not below nought."""
    if not value.is_finite() or value < 0:
        return False
    return value == 0 or (
        value < COUNT_LIMIT and value.as_tuple().exponent >= -PLACES_LIMIT
    )


@given(st.decimals(allow_nan=True, allow_infinity=True))
def test_t9_a_drawn_reading_is_exact_or_refused(value):
    tables = _changed("utility", {"zone_code": Z1, "period": "2021"}, value=value)
    if not _storable(value):
        _refused("residents_number", tables)
        return
    got = zone_part(tables["zones"], tables["utility"]).electricity_2021[Z1]
    assert type(got) in (int, Fraction)
    assert got == Fraction(value)
    assert (type(got) is int) == (value == value.to_integral_value())


@given(st.decimals(allow_nan=True, allow_infinity=True))
def test_t9_a_drawn_person_count_is_whole_or_refused(value):
    tables = _changed(
        "population", {"municipality_code": MC, "indicator": "employed"}, value=value
    )
    if not _storable(value):
        _refused("residents_number", tables)
    elif value != value.to_integral_value():
        _refused("residents_whole", tables)
    else:
        got = _parts(tables)[0].employed[MC]
        assert type(got) is int and got == value


@given(
    st.sampled_from(sorted(NUMBERED)),
    st.one_of(
        st.booleans(),
        st.floats(),
        st.text(),
        st.none(),
        st.fractions(),
        st.lists(st.integers()),
        st.integers(max_value=-1),
    ),
)
def test_t9_a_drawn_value_of_another_kind_refuses(target, value):
    table, wanted = NUMBERED[target]
    _refused("residents_number", _changed(table, wanted, value=value))


@st.composite
def _worlds(draw):
    tables = {"population": [], "night": [], "zones": [], "utility": []}
    wanted = {"residents": {}, "employed": {}, "night": {}, "zones": {}}
    wanted |= {"2021": {}, "2025": {}}
    cents = st.integers(0, 10**6)
    for i in range(draw(st.integers(1, 4))):
        m = f"SYN-M{i}"
        total = wanted["residents"][m] = draw(st.integers(0, 400))
        working = wanted["employed"][m] = draw(st.integers(0, total))
        counts = wanted["night"][m] = draw(
            st.tuples(*[st.integers(0, 60)] * 3).filter(any)
        )
        tables["population"] += [
            _level(m, "residents", D(total)),
            _level(m, "employed", D(working)),
            _level(m, "residents", D(total + 1), period="2024"),
            _level(m, "households", D(working + 1), unit="households"),
        ]
        tables["night"] += _nights(m, counts)
        tables["night"] += _nights(m, tuple(reversed(counts)), period="2015")
        for j in range(draw(st.integers(1, 3))):
            z = f"SYN-Z{i}{j}"
            wanted["zones"][z] = m
            tables["zones"].append(_zone(z, m))
            for year in ("2021", "2025"):
                reading = wanted[year][z] = draw(cents)
                tables["utility"] += [
                    _reading(z, year, D(reading).scaleb(-2)),
                    _reading(z, year, D(reading + 1), utility="water", unit="m3"),
                ]
    if draw(st.booleans()):
        tables["utility"].append(_reading(Z9, "2021", D("1.00")))
        wanted["left_out"] = (Z9,)
    else:
        wanted["left_out"] = ()
    turned = {key: draw(st.permutations(rows)) for key, rows in tables.items()}
    return tables, turned, wanted


@given(_worlds())
def test_t9_sums_order_of_rows_and_repr(world):
    tables, turned, wanted = world
    municipal, zone = pair = _parts(tables)
    again, zone_again = _parts(turned)
    assert _plain(again) == _plain(municipal)
    assert _plain(zone_again) == _plain(zone)
    assert _exact(municipal.residents) == _exact(
        dict(sorted(wanted["residents"].items()))
    )
    assert _exact(municipal.employed) == _exact(
        dict(sorted(wanted["employed"].items()))
    )
    assert list(municipal.capacities) == sorted(wanted["night"])
    for m, total in municipal.residents.items():
        counts, base = wanted["night"][m], sum(wanted["night"][m])
        row = municipal.capacities[m]
        assert list(row) == list(HOMES)
        assert all(type(n) is int and n >= 0 for n in row.values())
        assert sum(row.values()) == total
        # One rounding only: no class is a whole person away from its share.
        for kind, count in zip(HOMES, counts, strict=True):
            assert abs(row[kind] * base - total * count) < base
    assert zone.zones == dict(sorted(wanted["zones"].items()))
    for year, got in (("2021", zone.electricity_2021), ("2025", zone.electricity_2025)):
        assert list(got) == sorted(wanted["zones"])
        for z, reading in got.items():
            assert type(reading) in (int, Fraction)
            assert reading * 100 == wanted[year][z]
            assert (type(reading) is int) == (wanted[year][z] % 100 == 0)
    assert zone.left_out == wanted["left_out"]
    for value in (municipal, zone):
        assert repr(value) == str(value) == ""
        assert not hasattr(value, "__dict__")
        with pytest.raises(FrozenInstanceError):
            setattr(value, fields(value)[0].name, None)
    assert repr(pair) == "(, )"
