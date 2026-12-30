"""What the Public tables can feed into the table of all residents today.

The caller hands the rows of four tables as mappings from column to value.
This module opens no file, asks no site and draws nothing. Six fields of
PeopleInputs come back: residents and employed from
pub_population_municipality, capacities from pub_census_night_people through
housing_capacities, zones from zone, and the two electricity readings from
pub_zone_utility.

Five fields stay open, so no PeopleInputs can be made yet:
* population_2020: no release table counts the people of a zone.
* occupations_2020: the frame reports this breakdown as not loaded, and
  pub_census_zone holds only the employees of a zone in all and its households.
* sectors_2020: not loaded either, for the same reason.
* labour_weights: the counts of gatherings come from a held layer and a
  reviewed mapping, not from a table.
* exponent: the calibration manifest has no entry for it.

The people of the housing table are counted on the census night, so check
F3 stays withheld (decision 0219).
"""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from eii_custodian.mobility.door import number, text, typed_mapping, whole
from eii_custodian.mobility.models import MobilityRefusal
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.residence.margins import KINDS, housing_capacities
from eii_custodian.worldgen.residence.people import _Silent

# Periods are texts of the tables. The levels are those of 2025, the housing
# shares those of the census night of 2020, the readings those of 2021 and 2025.
LEVEL_YEAR = "2025"
SHARE_YEAR = "2020"
READING_START = "2021"
READING_END = "2025"
PERSONS = "persons"
KWH = "kWh"
ELECTRICITY = "electricity"
INDICATORS = ("residents", "employed")
# Document 05, section 5: the census type and the housing class that it maps to.
HOUSING = {
    "households": "family_housing",
    "labour_camps": "labour_accommodation",
    "public_housing": "institution",
}
POPULATION_COLUMNS = frozenset(
    {"municipality_code", "period", "indicator", "value", "unit"}
)
CENSUS_COLUMNS = frozenset(
    {"municipality_code", "period", "household_type", "value", "unit"}
)
ZONE_COLUMNS = frozenset({"zone_code", "municipality_code"})
UTILITY_COLUMNS = frozenset(
    {"zone_code", "period", "utility", "value", "unit", "partial_year"}
)
REFUSALS = frozenset(
    {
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
    }
)


class ResidentsError(WorldRefusal):
    """A closed word, and never a value, a row or a place."""

    def __init__(self, code: str) -> None:
        super().__init__(
            code if type(code) is str and code in REFUSALS else "residents_shape"
        )


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class MunicipalPart(_Silent):
    """Whole persons by municipality: the levels and the housing margins."""

    residents: dict[str, int]
    employed: dict[str, int]
    capacities: dict[str, dict[str, int]]


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class ZonePart(_Silent):
    """A zone's municipality and readings in kWh; left_out has no row in zone."""

    zones: dict[str, str]
    electricity_2021: dict[str, int | Fraction]
    electricity_2025: dict[str, int | Fraction]
    left_out: tuple[str, ...]


def _read[T](check: Callable[[object], T], value: object, word: str) -> T:
    """A check of the movement door, refused under a closed word of this module."""
    try:
        return check(value)
    except MobilityRefusal:
        pass
    raise ResidentsError(word)


def _word(value: object) -> str:
    return _read(text, value, "residents_shape")


def _rows(rows: object, columns: frozenset[str]) -> Iterator[dict[object, object]]:
    """Each row of a table, with every column that this module reads."""
    if not isinstance(rows, Iterable):
        raise ResidentsError("residents_shape")
    for row in rows:
        record = _read(typed_mapping, row, "residents_shape")
        if not columns <= record.keys():
            raise ResidentsError("residents_column")
        yield record


def _once[T](held: dict[str, T], key: str, value: T) -> None:
    """A key that stood twice would replace a number or count people twice."""
    if key in held:
        raise ResidentsError("residents_repeat")
    held[key] = value


def _number(row: dict[object, object], unit: str) -> Fraction:
    """The exact value of a used row in its one unit, never below nought."""
    if row["unit"] != unit:
        raise ResidentsError("residents_unit")
    value = row["value"]
    stored: int | Decimal = (
        _read(whole, value, "residents_number")
        if type(value) is int
        else _read(number, value, "residents_number")
    )
    exact = Fraction(stored)
    if exact < 0:
        raise ResidentsError("residents_number")
    return exact


def _persons(row: dict[object, object]) -> int:
    """Whole persons. A part of a person refuses; it is never rounded."""
    exact = _number(row, PERSONS)
    if exact.denominator != 1:
        raise ResidentsError("residents_whole")
    return exact.numerator


def _reading(row: dict[object, object]) -> int | Fraction:
    """A full year in kWh, as published: whole, or an exact fraction."""
    if row["partial_year"] is not False:
        raise ResidentsError("residents_partial")
    exact = _number(row, KWH)
    return exact.numerator if exact.denominator == 1 else exact


def _levels(population_rows: object) -> tuple[dict[str, int], dict[str, int]]:
    """Residents and employed of 2025 by municipality, in the order of the codes."""
    levels: dict[str, dict[str, int]] = {indicator: {} for indicator in INDICATORS}
    for row in _rows(population_rows, POPULATION_COLUMNS):
        year, indicator = _word(row["period"]), _word(row["indicator"])
        if year == LEVEL_YEAR and indicator in levels:
            _once(levels[indicator], _word(row["municipality_code"]), _persons(row))
    residents, employed = (
        dict(sorted(levels[indicator].items())) for indicator in INDICATORS
    )
    return residents, employed


def _municipalities(zone_rows: object) -> dict[str, str]:
    """The municipality of each zone."""
    zones: dict[str, str] = {}
    for row in _rows(zone_rows, ZONE_COLUMNS):
        _once(zones, _word(row["zone_code"]), _word(row["municipality_code"]))
    if not zones:
        raise ResidentsError("residents_missing")
    return zones


def level_targets(
    population_rows: object, zone_rows: object
) -> tuple[dict[str, int], dict[str, int], dict[str, str]]:
    """What the fit compares a world with: the levels of 2025 and the zones' places.

    Both indicators and the zones must cover exactly the same municipalities.
    """
    residents, employed = _levels(population_rows)
    zones = _municipalities(zone_rows)
    if not residents:
        raise ResidentsError("residents_missing")
    if not residents.keys() == employed.keys() == set(zones.values()):
        raise ResidentsError("residents_places")
    return residents, employed, zones


def municipal_part(
    population_rows: object, census_rows: object, drift_points: str
) -> MunicipalPart:
    """Residents and employed of 2025, and the housing margins on the 2020 shares.

    housing_capacities does the arithmetic and its one rounding (decision 0219
    items 2 to 6). Its own refusal passes through unchanged.
    """
    if type(drift_points) is not str:
        raise ResidentsError("residents_shape")
    residents, employed = _levels(population_rows)
    counts: dict[str, dict[str, int]] = {}
    for row in _rows(census_rows, CENSUS_COLUMNS):
        if _word(row["period"]) != SHARE_YEAR:
            continue
        kind = row["household_type"]
        if type(kind) is not str or kind not in HOUSING:
            raise ResidentsError("residents_type")
        municipality = counts.setdefault(_word(row["municipality_code"]), {})
        _once(municipality, HOUSING[kind], _persons(row))
    if not (residents and employed and counts):
        raise ResidentsError("residents_missing")
    if any(row.keys() != set(KINDS) for row in counts.values()):
        raise ResidentsError("residents_missing")
    if not residents.keys() == employed.keys() == counts.keys():
        raise ResidentsError("residents_places")
    try:
        capacities = housing_capacities(residents, counts, drift_points)
    except WorldRefusal as refusal:
        word = refusal.args
    else:
        return MunicipalPart(
            residents=residents, employed=employed, capacities=capacities
        )
    # Raised outside the except: the error of the parsing holds the text.
    raise WorldRefusal(*word)


def zone_part(zone_rows: object, utility_rows: object) -> ZonePart:
    """Each zone's municipality and its electricity readings of 2021 and 2025.

    A zone with a used reading but without a row in zone is left out and named.
    """
    zones = _municipalities(zone_rows)
    readings: dict[str, dict[str, int | Fraction]] = {
        READING_START: {},
        READING_END: {},
    }
    for row in _rows(utility_rows, UTILITY_COLUMNS):
        year, utility = _word(row["period"]), _word(row["utility"])
        if utility == ELECTRICITY and year in readings:
            _once(readings[year], _word(row["zone_code"]), _reading(row))
    if any(not zones.keys() <= held.keys() for held in readings.values()):
        raise ResidentsError("residents_missing")
    read = readings[READING_START].keys() | readings[READING_END].keys()
    return ZonePart(
        zones=dict(sorted(zones.items())),
        electricity_2021={z: readings[READING_START][z] for z in sorted(zones)},
        electricity_2025={z: readings[READING_END][z] for z in sorted(zones)},
        left_out=tuple(sorted(read - zones.keys())),
    )


def public_parts(
    population_rows: object,
    census_rows: object,
    drift_points: str,
    zone_rows: object,
    utility_rows: object,
) -> tuple[MunicipalPart, ZonePart]:
    """Both parts, and only when the zones lie in exactly the same municipalities."""
    municipal = municipal_part(population_rows, census_rows, drift_points)
    zone = zone_part(zone_rows, utility_rows)
    if set(zone.zones.values()) != municipal.residents.keys():
        raise ResidentsError("residents_places")
    return municipal, zone
