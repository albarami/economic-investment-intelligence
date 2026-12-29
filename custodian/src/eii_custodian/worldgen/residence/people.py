"""All residents, in counts only (document 05 sections 3.1, 5 and 9).

Proposals pending better inputs, not additional published margins:
* Until newer zone employment rates exist, scale each zone's census employment
  rate times its resident target, capped at the number of residents.
* Without joint data, start from products of the margins inside a zone.
  A reviewed cross-tabulation would replace this independence assumption.
* Until a student split exists, keep one not_employed_or_student remainder.
* Only a handed municipal covered count supports the F5 accounting split.
  A reviewed job coverage mapping could replace it. Never infer it by zone.

The caller supplies the output of housing_capacities (decision 0219) and
the gathering weights of decision 0243. No source reader or fit judgement.
"""

import re
from collections import Counter
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Context, Decimal
from fractions import Fraction
from typing import Literal

from eii_custodian.worldgen.employment.allocation import controlled_round
from eii_custodian.worldgen.employment.constants import (
    PEOPLE_BALANCING_STEPS,
    PEOPLE_POWER_PLACES,
    PEOPLE_SCALE_DENOMINATOR,
    PEOPLE_WORKING_PLACES,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.residence.margins import KINDS, _spread
from eii_custodian.worldgen.residence.parameters import GROUPS

# All employed residents include group zero, unlike the private worker feed.
_OCCUPATIONS = ("0", *GROUPS)
_SECTORS = ("private", "other")
REFUSALS = frozenset(
    {
        "people_shape",
        "people_keys",
        "people_number",
        "people_exponent",
        "people_electricity",
        "people_power",
        "people_census",
        "people_population",
        "people_capacity",
        "people_labour",
        "people_employed",
        "people_covered",
    }
)


class PeopleError(WorldRefusal):
    def __init__(self, code: str) -> None:
        super().__init__(
            code if type(code) is str and code in REFUSALS else "people_shape"
        )


class _Silent:
    __slots__ = ()

    def __repr__(self) -> str:
        return ""


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class PeopleInputs(_Silent):
    """Whole persons except for the two same-unit readings and relative weights."""

    zones: dict[str, str]
    population_2020: dict[str, int]
    electricity_2021: dict[str, int | Fraction]
    electricity_2025: dict[str, int | Fraction]
    exponent: str
    residents: dict[str, int]
    employed: dict[str, int]
    capacities: dict[str, dict[str, int]]
    labour_weights: dict[str, int | Fraction]
    occupations_2020: dict[str, dict[str, int]]
    sectors_2020: dict[str, dict[str, int]]
    covered: dict[str, int] | None = None


@dataclass(frozen=True, slots=True, repr=False)
class ResidentCount(_Silent):
    zone: str
    housing: str
    activity: Literal["employed", "not_employed_or_student"]
    occupation: str | None
    sector: str | None
    people: int


@dataclass(frozen=True, slots=True, repr=False)
class Coverage(_Silent):
    municipality: str
    covered: int
    not_measured: int


@dataclass(frozen=True, slots=True, repr=False)
class PeopleTable(_Silent):
    counts: tuple[ResidentCount, ...]
    coverage: tuple[Coverage, ...] | None


@dataclass(frozen=True, slots=True, repr=False)
class Comparison(_Silent):
    check: Literal["F1", "F2", "F3", "F4", "F5", "F7", "F8"]
    area: str
    category: str | None
    observed: int | Fraction | None
    target: int | Fraction | None
    employed: int | None = None
    gap: Literal["covered_missing"] | None = None


def _keys(row: object, keys: set[str]) -> None:
    if (
        type(row) is not dict
        or any(type(k) is not str for k in row)
        or row.keys() != keys
    ):
        raise PeopleError("people_keys")


def _numbers(
    row: dict[str, int] | dict[str, int | Fraction],
    keys: set[str],
    *,
    weights: bool = False,
) -> None:
    _keys(row, keys)
    allowed = (int, Fraction) if weights else (int,)
    if any(type(value) not in allowed or value < 0 for value in row.values()):
        raise PeopleError("people_number")


def _validate(data: PeopleInputs) -> Decimal:
    if (
        type(data) is not PeopleInputs
        or type(data.zones) is not dict
        or not data.zones
        or any(
            type(k) is not str or not k.strip()
            for pair in data.zones.items()
            for k in pair
        )
    ):
        raise PeopleError("people_shape")
    if type(data.exponent) is not str or not re.fullmatch(
        r"(?:0(?:\.[0-9]+)?|1(?:\.0+)?)", data.exponent
    ):
        raise PeopleError("people_exponent")
    power = Decimal(data.exponent)
    zones, municipalities = set(data.zones), set(data.zones.values())
    _numbers(data.residents, municipalities)
    _numbers(data.employed, municipalities)
    if data.covered is not None:
        _numbers(data.covered, municipalities)
    _keys(data.capacities, municipalities)
    for m in sorted(municipalities):
        _numbers(data.capacities[m], set(KINDS))
        if sum(data.capacities[m].values()) != data.residents[m]:
            raise PeopleError("people_capacity")
    _numbers(data.population_2020, zones)
    _numbers(data.labour_weights, zones, weights=True)
    if power:
        _numbers(data.electricity_2021, zones, weights=True)
        _numbers(data.electricity_2025, zones, weights=True)
    _keys(data.occupations_2020, zones)
    _keys(data.sectors_2020, zones)
    for z in sorted(zones):
        _numbers(data.occupations_2020[z], set(_OCCUPATIONS))
        _numbers(data.sectors_2020[z], set(_SECTORS))
        employed = sum(data.occupations_2020[z].values())
        if (
            employed != sum(data.sectors_2020[z].values())
            or employed > data.population_2020[z]
        ):
            raise PeopleError("people_census")
    return power


def _growth(data: PeopleInputs, z: str, power: Decimal) -> Fraction:
    if not power or not data.population_2020[z]:
        return Fraction(1)
    before, after = data.electricity_2021[z], data.electricity_2025[z]
    if not before or not after:
        raise PeopleError("people_electricity")
    ratio = Fraction(after, before)
    # Fixed context even under a different caller's precision, traps or rounding.
    ctx = Context(prec=PEOPLE_WORKING_PLACES, rounding=ROUND_HALF_EVEN, traps=[])
    base = ctx.divide(Decimal(ratio.numerator), Decimal(ratio.denominator))
    factor = ctx.quantize(
        ctx.power(base, power), Decimal((0, (1,), -PEOPLE_POWER_PLACES))
    )
    if not factor.is_finite() or not factor:
        raise PeopleError("people_power")
    return Fraction(factor)


def _zone_targets(data: PeopleInputs) -> dict[str, dict[str, int]]:
    power = _validate(data)
    result = {}
    for m in sorted(data.residents):
        weights = {
            z: data.population_2020[z] * _growth(data, z, power)
            for z in sorted(data.zones)
            if data.zones[z] == m
        }
        if data.residents[m] and not any(weights.values()):
            raise PeopleError("people_population")
        result[m] = _spread(data.residents[m], weights)
    return result


def _employed(
    data: PeopleInputs, residents: dict[str, int], total: int
) -> dict[str, int]:
    """Saturate excess quotas simultaneously before one largest-remainder split."""
    weights = {
        z: Fraction(n * sum(data.sectors_2020[z].values()), data.population_2020[z])
        for z, n in residents.items()
        if n and any(data.sectors_2020[z].values())
    }
    if total > sum(residents[z] for z in weights):
        raise PeopleError("people_employed")
    result = dict.fromkeys(residents, 0)
    while total:
        mass = sum(weights.values(), Fraction(0))
        full = [z for z, w in weights.items() if total * w > residents[z] * mass]
        if not full:
            result.update(_spread(total, weights))
            break
        for z in full:
            result[z] = residents[z]
            total -= residents[z]
            del weights[z]
    return result


def _labour(
    rows: tuple[int, ...], weights: tuple[Fraction, ...], wanted: int
) -> tuple[Fraction, ...]:
    """Fit the labour column in persons by iterative proportional fitting.

    Family and institution both start at row population, so their columns
    remain proportional. Carry just the labour multiplier relative to them.
    Each row step fits labour and its complement to that row's population.
    The column step multiplies the odds by the ratio of column corrections.
    Only the working multiplier has bounded precision.
    """
    room = tuple(Fraction(n if w else 0) for n, w in zip(rows, weights, strict=True))
    capacity = sum(room, Fraction(0))
    if wanted > capacity:
        raise PeopleError("people_labour")
    if wanted == capacity:
        return room
    if not wanted:
        return (Fraction(0),) * len(rows)

    total = sum(rows)
    other = total - wanted
    mass = sum(weights, Fraction(0))
    shares = tuple(w / mass for w in weights)
    scale = Fraction(total * wanted, other)
    for _ in range(PEOPLE_BALANCING_STEPS):
        fitted = tuple(
            n * scale * w / (n + scale * w) if n else Fraction(0)
            for n, w in zip(rows, shares, strict=True)
        )
        current = sum(fitted, Fraction(0))
        updated = (
            scale * wanted * (total - current) / (other * current)
        ).limit_denominator(PEOPLE_SCALE_DENOMINATOR)
        if current == wanted or updated == scale:
            break
        scale = updated

    # Exact before rounding. Move along the segment to full supported
    # occupancy (shortfall) or zero (excess), preserving every structural zero.
    if current == wanted:
        return fitted
    endpoint = room if current < wanted else (Fraction(0),) * len(rows)
    fraction = (wanted - current) / (sum(endpoint, Fraction(0)) - current)
    return tuple(
        v + fraction * (end - v) for v, end in zip(fitted, endpoint, strict=True)
    )


def _housing(
    data: PeopleInputs, m: str, residents: dict[str, int]
) -> tuple[tuple[int, ...], ...]:
    rows = tuple(residents.values())
    columns = tuple(data.capacities[m][h] for h in KINDS)
    family, labour, institution = columns
    weights = tuple(
        Fraction(data.labour_weights[z]) if n else Fraction(0)
        for z, n in residents.items()
    )
    fitted = _labour(rows, weights, labour)
    share = (
        Fraction(family, family + institution) if family + institution else Fraction(0)
    )
    matrix = tuple(
        ((n - value) * share, value, (n - value) * (1 - share))
        for n, value in zip(rows, fitted, strict=True)
    )
    return controlled_round(matrix, rows, columns)


def _product(
    rows: tuple[int, ...], columns: tuple[int, ...]
) -> tuple[tuple[int, ...], ...]:
    """The independence fit already has both margins in exact fractions."""
    total = sum(rows)
    matrix = tuple(tuple(Fraction(r * c, total) for c in columns) for r in rows)
    return controlled_round(matrix, rows, columns)


def _split(total: int, source: dict[str, int], keys: tuple[str, ...]) -> dict[str, int]:
    counts = _spread(total, {k: Fraction(source[k]) for k in keys})
    return {k: n for k, n in counts.items() if n}


def _zone_counts(
    data: PeopleInputs, z: str, homes: tuple[int, ...], employed: int
) -> list[ResidentCount]:
    """Round occupation by sector, then housing by those joint counts and the rest."""
    jobs: dict[tuple[str | None, str | None], int] = {}
    if employed:
        groups = _split(employed, data.occupations_2020[z], _OCCUPATIONS)
        sectors = _split(employed, data.sectors_2020[z], _SECTORS)
        joint = _product(tuple(groups.values()), tuple(sectors.values()))
        for occupation, row in zip(groups, joint, strict=True):
            for employer, count in zip(sectors, row, strict=True):
                if count:
                    jobs[occupation, employer] = count
    inactive = sum(homes) - employed
    if inactive:
        jobs[None, None] = inactive
    result = []
    by_home = _product(homes, tuple(jobs.values()))
    for home, row in zip(KINDS, by_home, strict=True):
        for (group, sector), count in zip(jobs, row, strict=True):
            if count:
                result.append(
                    ResidentCount(
                        z,
                        home,
                        "employed" if group is not None else "not_employed_or_student",
                        group,
                        sector,
                        count,
                    )
                )
    return result


def people_table(data: PeopleInputs) -> PeopleTable:
    """Positive cells only. Order by zone, KINDS, employed first, group, sector."""
    counts = {}
    coverage = []
    for m, residents in _zone_targets(data).items():
        workers = _employed(data, residents, data.employed[m])
        homes = _housing(data, m, residents)
        for z, row in zip(residents, homes, strict=True):
            counts[z] = _zone_counts(data, z, row, workers[z])
        if data.covered is not None:
            covered = data.covered[m]
            by_sector: Counter[str] = Counter()
            for z in residents:
                for cell in counts[z]:
                    if cell.sector is not None:
                        by_sector[cell.sector] += cell.people
            if covered > by_sector["private"]:
                raise PeopleError("people_covered")
            coverage.append(Coverage(m, covered, by_sector.total() - covered))
    cells = tuple(c for z in sorted(counts) for c in counts[z])
    return PeopleTable(cells, tuple(coverage) if data.covered is not None else None)


def _share(count: int, total: int) -> Fraction | None:
    return Fraction(count, total) if total else None


def comparisons(table: PeopleTable, data: PeopleInputs) -> tuple[Comparison, ...]:
    """F1, F2, F3, F4, F5, F7, F8, then code and category in table order.

    Recount cells for observations. Only the target side uses the handed
    margins. F5 compares the stored partition to the recounted workforce.
    F7 and F8 carry shares (undefined at zero) and the current denominator.
    """
    targets = _zone_targets(data)
    residents: Counter[str] = Counter()
    employed: Counter[str] = Counter()
    housing: Counter[tuple[str, str]] = Counter()
    population: Counter[str] = Counter()
    workers: Counter[str] = Counter()
    occupations: Counter[tuple[str, str | None]] = Counter()
    private: Counter[str] = Counter()
    for cell in table.counts:
        z, n = cell.zone, cell.people
        m = data.zones[z]
        residents[m] += n
        housing[m, cell.housing] += n
        population[z] += n
        if cell.activity == "employed":
            employed[m] += n
            workers[z] += n
            occupations[z, cell.occupation] += n
            if cell.sector == "private":
                private[z] += n

    zones = sorted(data.zones)
    result = [
        Comparison("F1", m, None, residents[m], data.residents[m]) for m in targets
    ]
    result.extend(
        Comparison("F2", m, None, employed[m], data.employed[m]) for m in targets
    )
    result.extend(
        Comparison("F3", m, h, housing[m, h], data.capacities[m][h])
        for m in targets
        for h in KINDS
    )
    result.extend(
        Comparison("F4", z, None, population[z], targets[data.zones[z]][z])
        for z in zones
    )
    if table.coverage is None:
        result.extend(
            Comparison("F5", m, None, None, employed[m], gap="covered_missing")
            for m in targets
        )
    else:
        for row in table.coverage:
            m = row.municipality
            result.append(
                Comparison("F5", m, None, row.covered + row.not_measured, employed[m])
            )
    for z in zones:
        base = data.occupations_2020[z]
        total = sum(base.values())
        for group in _OCCUPATIONS:
            result.append(
                Comparison(
                    "F7",
                    z,
                    group,
                    _share(occupations[z, group], workers[z]),
                    _share(base[group], total),
                    workers[z],
                )
            )
    for z in zones:
        base = data.sectors_2020[z]
        result.append(
            Comparison(
                "F8",
                z,
                "private",
                _share(private[z], workers[z]),
                _share(base["private"], sum(base.values())),
                workers[z],
            )
        )
    return tuple(result)
