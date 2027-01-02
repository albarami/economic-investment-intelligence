"""Join the finished homes readers into one typed value. No second reader."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.intake import (
    at_door,
    entries,
    exact,
    handed_rows,
    plain_rows,
)
from eii_custodian.worldgen.population_weights import Weights, base_weights
from eii_custodian.worldgen.residence.december import HomesSources
from eii_custodian.worldgen.residence.parameters import HomesParameters
from eii_custodian.worldgen.residence.public import (
    eligible_cells,
    read_gathering_mapping,
    read_gatherings,
    read_land_use,
    read_occupations,
    read_prices,
)
from eii_custodian.worldgen.residents import (
    REFUSALS,
    level_targets,
    municipal_part,
)

SHAPE = "homes_sources_shape"
CELL = "homes_sources_cell"
ZONE = "homes_sources_zone"
FIELD = "homes_sources_field"
ZONES = "homes_sources_zones"
INPUT = "homes_sources_input"

# What each called reader can refuse with. Any other word becomes INPUT.
LEVEL_WORDS = REFUSALS - {"residents_partial", "residents_type"}
MUNICIPAL_WORDS = LEVEL_WORDS | {"residents_type", "housing_share_out_of_range"}
WEIGHT_WORDS = frozenset(
    {"weight_frame_empty", "weight_frame_duplicate", "weight_frame_zone"}
)
GATHERING_WORDS = frozenset(
    {
        "homes_gatherings_missing",
        "homes_gatherings_hash",
        "homes_gatherings_shape",
        "homes_gatherings_zone",
        "homes_gatherings_mapping",
    }
)
OCCUPATION_WORDS = frozenset(
    {
        "homes_occupation_missing",
        "homes_occupation_hash",
        "homes_occupation_shape",
        "homes_occupation_zone",
    }
)
MAPPING_WORDS = frozenset({"homes_gatherings_mapping"})
LAND_WORDS = frozenset(
    {"homes_land_use_missing", "homes_land_use_hash", "homes_land_use_shape"}
)
PRICE_WORDS = frozenset(
    {"homes_prices_missing", "homes_prices_hash", "homes_prices_shape"}
)
CELL_WORDS = frozenset({"homes_land_use_unknown", "homes_land_use_conflict"})


@dataclass(frozen=True, repr=False)
class HandedFile:
    """One handed file: its path and the expected digest. No printed value."""

    path: Path
    sha256: str

    def __repr__(self) -> str:
        return "HandedFile()"


@dataclass(frozen=True, repr=False)
class HomesHanded:
    """What the finished readers take. No folder, search or environment."""

    gatherings: HandedFile
    occupations: HandedFile
    gathering_mapping: HandedFile
    land_use: HandedFile
    prices: HandedFile
    price_period: str
    property_type: str
    grid_rows: Iterable[Mapping[str, object]]
    land_use_areas: Iterable[tuple[str, str, bytes]]
    population_rows: Iterable[Mapping[str, object]]
    census_rows: Iterable[Mapping[str, object]]
    zone_rows: Iterable[Mapping[str, object]]
    weights: Weights

    def __repr__(self) -> str:
        return "HomesHanded()"


@dataclass(frozen=True)
class _GridRow:
    cell: int
    zone: str
    district: str | None
    raw: dict[str, object]


def _refuse(code: str) -> NoReturn:
    raise WorldRefusal(code) from None


def _own_word(refusal: WorldRefusal, words: frozenset[str]) -> str:
    """The one word of a refusal, looked at once, when the reader's list holds it."""
    (word,) = exact(refusal.args, tuple)
    return word if exact(word, str) in words else INPUT


def _called[T](call: Callable[[], T], words: frozenset[str]) -> T:
    """A reader's own closed word passes alone; anything else becomes INPUT."""
    word = INPUT
    try:
        return call()
    except WorldRefusal as refusal:
        try:
            word = _own_word(refusal, words)
        except Exception:  # its words cannot be read, or are not one plain word
            pass
    except Exception:
        pass
    # Raised outside the handlers: it keeps no cause and no context.
    raise WorldRefusal(word)


def _file(value: object) -> HandedFile:
    handed = exact(value, HandedFile)
    if not isinstance(handed.path, Path):
        raise TypeError
    exact(handed.sha256, str)
    return handed


def _checked(handed: object, parameters: object) -> tuple[HomesHanded, HomesParameters]:
    value = exact(handed, HomesHanded)
    rules = exact(parameters, HomesParameters)
    for item in (
        value.gatherings,
        value.occupations,
        value.gathering_mapping,
        value.land_use,
        value.prices,
    ):
        _file(item)
    exact(value.price_period, str)
    exact(value.property_type, str)
    exact(value.weights, Weights)
    for rows in (
        value.grid_rows,
        value.land_use_areas,
        value.population_rows,
        value.census_rows,
        value.zone_rows,
    ):
        if not isinstance(rows, Iterable):
            raise TypeError
    return value, rules


def _copied(row: Mapping[str, object]) -> dict[str, object]:
    """A handed row read once; every later reader sees this one copy."""
    return {exact(name, str): value for name, value in entries(row).items()}


def _grid_row(record: dict[str, object]) -> _GridRow:
    cell = record.get("cell")
    if type(cell) is not int:
        _refuse(FIELD)
    if "zone_code" not in record:
        _refuse(ZONE)
    zone = record["zone_code"]
    if type(zone) is not str:
        _refuse(FIELD)
    if not zone:
        _refuse(ZONE)
    if "district_key" not in record:
        _refuse(FIELD)
    district = record["district_key"]
    if district is not None and type(district) is not str:
        _refuse(FIELD)
    if "municipality_code" in record and type(record["municipality_code"]) is not str:
        _refuse(FIELD)
    return _GridRow(cell, zone, district or None, record)


def _grid(rows: Iterable[Mapping[str, object]]) -> tuple[_GridRow, ...]:
    parsed: list[_GridRow] = []
    seen: set[int] = set()
    for record in plain_rows(handed_rows(rows, SHAPE), _copied, FIELD):
        item = _grid_row(record)
        if item.cell in seen:
            _refuse(CELL)
        seen.add(item.cell)
        parsed.append(item)
    return tuple(parsed)


def _area(item: object) -> tuple[str, str, bytes]:
    if not isinstance(item, tuple):
        raise TypeError
    layer, code, outline = item
    return exact(layer, str), exact(code, str), exact(outline, bytes)


def _plain(rows: Iterable[Mapping[str, object]]) -> tuple[dict[str, object], ...]:
    return plain_rows(handed_rows(rows, SHAPE), _copied, SHAPE)


def read_homes_sources(
    handed: HomesHanded, parameters: HomesParameters
) -> HomesSources:
    """Call the finished readers and return one HomesSources.

    What the caller is handling at that moment is taken off a refusal, so that
    nothing of it stands behind the word.
    """
    try:
        return _joined(handed, parameters)
    except WorldRefusal as refusal:
        refusal.__cause__ = None
        refusal.__context__ = None
        raise


def _joined(handed: HomesHanded, parameters: HomesParameters) -> HomesSources:
    value, rules = at_door(lambda: _checked(handed, parameters), SHAPE)
    grid = _grid(value.grid_rows)
    areas = plain_rows(handed_rows(value.land_use_areas, SHAPE), _area, SHAPE)
    population = _plain(value.population_rows)
    census = _plain(value.census_rows)
    zones = _plain(value.zone_rows)
    frame = [row.raw for row in grid]
    _residents, _employed, zone_municipalities = _called(
        lambda: level_targets(population, zones), LEVEL_WORDS
    )
    grid_zones = {row.zone for row in grid}
    if grid_zones != set(zone_municipalities):
        _refuse(ZONES)
    municipal = _called(
        lambda: municipal_part(population, census, rules.housing_split_drift),
        MUNICIPAL_WORDS,
    )
    weights = _called(lambda: base_weights(value.weights, frame), WEIGHT_WORDS)
    zone_set = set(zone_municipalities)
    gatherings = _called(
        lambda: read_gatherings(
            value.gatherings.path, value.gatherings.sha256, zone_set
        ),
        GATHERING_WORDS,
    )
    occupations = _called(
        lambda: read_occupations(
            value.occupations.path, value.occupations.sha256, zone_set
        ),
        OCCUPATION_WORDS,
    )
    mapping = _called(
        lambda: read_gathering_mapping(
            value.gathering_mapping.path, value.gathering_mapping.sha256
        ),
        MAPPING_WORDS,
    )
    land = _called(
        lambda: read_land_use(value.land_use.path, value.land_use.sha256), LAND_WORDS
    )
    cells = {row.cell: row.zone for row in grid}
    districts = {row.cell: row.district for row in grid}
    wanted = {district for district in districts.values() if district}
    prices = _called(
        lambda: read_prices(
            value.prices.path,
            value.prices.sha256,
            wanted,
            value.price_period,
            value.property_type,
        ),
        PRICE_WORDS,
    )
    eligible = _called(lambda: eligible_cells(cells, areas, land), CELL_WORDS)
    return HomesSources(
        occupations=occupations,
        zone_municipalities=dict(sorted(zone_municipalities.items())),
        gatherings=gatherings,
        gathering_mapping=mapping,
        capacities=municipal.capacities,
        base_weights=weights,
        cell_districts=districts,
        prices=prices,
        eligible_cells=eligible,
    )
