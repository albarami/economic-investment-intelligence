"""One month's invented residents to the presence cube (document 05 §12).

All arithmetic is in whole people. Jobs are the destination side of the
same workers. Only the home side enters the resident balance. The caller
supplies the activity map and a single month, already deduplicated.
"""

from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from eii_custodian.mobility.door import text, typed_rows, whole
from eii_custodian.mobility.models import (
    COUNT_LIMIT,
    WORKER_ACTIVITIES,
    HomeZoneCount,
    LabourPlacement,
    MobilityRefusal,
    ZoneStock,
)
from eii_custodian.worldgen.employment.constants import STOCK_ACTIVITY_KEY_LENGTH
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.residence.margins import KINDS
from eii_custodian.worldgen.residence.parameters import GROUPS
from eii_custodian.worldgen.residence.people import (
    _OCCUPATIONS,
    Coverage,
    PeopleTable,
    ResidentCount,
    _Silent,
)

type Activity = Literal["office_worker", "shift_worker", "outdoor_worker"]
type Reason = Literal["private_without_record", "no_work_zone", "labour_not_working"]


FAMILY, LABOUR, INSTITUTION = KINDS
REFUSALS = frozenset(
    {
        "stock_shape",
        "stock_zones",
        "stock_zone",
        "stock_visitors",
        "stock_number",
        "stock_codes",
        "stock_housing",
        "stock_map",
        "stock_pair",
        "stock_worker",
        "stock_resident",
        "stock_repeat",
        "stock_coverage",
        "stock_over_table",
        "stock_frame",
        "stock_cell",
        "stock_cells",
        "stock_stream",
        "stock_limit",
    }
)


class StockError(WorldRefusal):
    """A closed reason even if constructed with an unrecognised value."""

    def __init__(self, code: str) -> None:
        super().__init__(
            code if type(code) is str and code in REFUSALS else "stock_shape"
        )


@dataclass(frozen=True, slots=True, repr=False)
class WorkerCells(_Silent):
    home_cell: int
    housing: str
    job_cell: int | None
    occupation: str
    section: str


@dataclass(frozen=True, slots=True, repr=False)
class WorkerCount(_Silent):
    home_zone: str
    housing: str
    job_zone: str | None
    occupation: str
    section: str
    people: int


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class StockInputs(_Silent):
    zones: tuple[str, ...]
    table: PeopleTable
    workers: tuple[WorkerCount, ...]
    visitors: dict[str, int]
    activities: dict[tuple[str, str], Activity]


@dataclass(frozen=True, slots=True, repr=False)
class Remainder(_Silent):
    zone: str
    housing: str
    reason: Reason
    people: Decimal


@dataclass(frozen=True, slots=True, repr=False)
class InstitutionCount(_Silent):
    """People handed over from institutions, included in the family fields."""

    zone: str
    people: Decimal


@dataclass(frozen=True, slots=True, repr=False)
class OccupationPair(_Silent):
    """Workers with a record versus private employees of the resident table."""

    zone: str
    occupation: str
    observed: Decimal
    expected: Decimal


@dataclass(frozen=True, slots=True, repr=False)
class Balance(_Silent):
    zone: str
    housing: str
    observed: Decimal
    expected: Decimal


@dataclass(frozen=True, slots=True, repr=False)
class StockResult(_Silent):
    stocks: tuple[ZoneStock, ...]
    labour: tuple[LabourPlacement, ...]
    institutions: tuple[InstitutionCount, ...]
    remainder: tuple[Remainder, ...]
    occupations: tuple[OccupationPair, ...]
    gaps: tuple[str, ...] = ("student_split_missing", "nationality_margin_missing")
    home_zone: tuple[HomeZoneCount, ...] = ()


def _codes(occupation: str, section: str) -> None:
    # Private worker groups and section letters of worldgen/isic_rev4.toml.
    if (
        type(occupation) is not str
        or occupation not in GROUPS
        or type(section) is not str
        or len(section) != 1
        or not "A" <= section <= "U"
    ):
        raise StockError("stock_codes")


def _housing(value: str) -> None:
    if type(value) is not str or value not in KINDS:
        raise StockError("stock_housing")


def _frame(zones: dict[int, str]) -> None:
    if type(zones) is dict:
        try:
            for cell, zone in zones.items():
                whole(cell)
                text(zone)
            return
        except MobilityRefusal:
            pass
    raise StockError("stock_frame")


def _lookup(cell: int, zones: dict[int, str]) -> str:
    if type(cell) is not int or cell not in zones:
        raise StockError("stock_cell")
    return zones[cell]


def _stream(rows: Iterable[WorkerCells]) -> Iterator[WorkerCells]:
    # Iterator errors can contain raw values. Leave the handler before raising.
    try:
        yield from rows
        return
    except Exception:
        pass
    raise StockError("stock_stream")


def count_workers(
    rows: Iterable[WorkerCells], zones: dict[int, str]
) -> tuple[WorkerCount, ...]:
    """Count one row per worker in one month. Only a null job cell is unlocated."""
    _frame(zones)
    counts: Counter[tuple[str, str, str | None, str, str]] = Counter()
    for row in _stream(rows):
        if type(row) is not WorkerCells:
            raise StockError("stock_cells")
        _housing(row.housing)
        _codes(row.occupation, row.section)
        home = _lookup(row.home_cell, zones)
        job = None if row.job_cell is None else _lookup(row.job_cell, zones)
        counts[home, row.housing, job, row.occupation, row.section] += 1

    # Empty zone codes are inadmissible, so null sorts strictly first.
    keys = sorted(counts, key=lambda key: tuple(part or "" for part in key))
    return tuple(WorkerCount(*key, counts[key]) for key in keys)


def _count(n: int) -> None:
    if type(n) is not int or n < 0:
        raise StockError("stock_number")


def _zone(value: str, zones: set[str]) -> None:
    if type(value) is not str or value not in zones:
        raise StockError("stock_zone")


def _validate(data: StockInputs) -> set[str]:
    if (
        type(data) is not StockInputs
        or type(data.zones) is not tuple
        or type(data.table) is not PeopleTable
        or type(data.table.counts) is not tuple
        or type(data.workers) is not tuple
        or type(data.visitors) is not dict
        or type(data.activities) is not dict
    ):
        raise StockError("stock_shape")
    try:
        zones = {text(zone) for zone in data.zones}
    except MobilityRefusal:
        zones = set()
    if not zones or len(zones) != len(data.zones):
        raise StockError("stock_zones")
    if any(type(z) is not str for z in data.visitors) or data.visitors.keys() != zones:
        raise StockError("stock_visitors")
    for n in data.visitors.values():
        _count(n)
    for pair, activity in data.activities.items():
        if (
            type(pair) is not tuple
            or len(pair) != STOCK_ACTIVITY_KEY_LENGTH
            or type(activity) is not str
            or activity not in WORKER_ACTIVITIES
        ):
            raise StockError("stock_map")
        _codes(*pair)
    if data.table.coverage is not None:
        try:
            typed_rows(data.table.coverage, Coverage)
        except MobilityRefusal:
            pass
        else:
            return zones
        raise StockError("stock_coverage")
    return zones


def _valid_status(row: ResidentCount) -> bool:
    return type(row.activity) is str and (
        (
            row.activity == "not_employed_or_student"
            and row.occupation is None
            and row.sector is None
        )
        or (
            row.activity == "employed"
            and type(row.occupation) is str
            and row.occupation in _OCCUPATIONS
            and type(row.sector) is str
            and row.sector in ("private", "other")
        )
    )


def _residents(table: PeopleTable, zones: set[str]) -> Iterator[ResidentCount]:
    seen: set[tuple[str, str, str | None, str | None]] = set()
    for row in table.counts:
        if type(row) is not ResidentCount or not _valid_status(row):
            raise StockError("stock_resident")
        _zone(row.zone, zones)
        _housing(row.housing)
        _count(row.people)
        key = (row.zone, row.housing, row.occupation, row.sector)
        if key in seen:
            raise StockError("stock_repeat")
        seen.add(key)
        yield row


def _workers(
    data: StockInputs, zones: set[str]
) -> Iterator[tuple[WorkerCount, Activity]]:
    for row in data.workers:
        if type(row) is not WorkerCount:
            raise StockError("stock_worker")
        _zone(row.home_zone, zones)
        if row.job_zone is not None:
            _zone(row.job_zone, zones)
        _housing(row.housing)
        _count(row.people)
        _codes(row.occupation, row.section)
        activity = data.activities.get((row.occupation, row.section))
        if activity is None:
            raise StockError("stock_pair")
        yield row, activity


def _margin(n: int) -> Decimal:
    # Apply the cube's storage bound to the finished sum, including placements.
    if n >= COUNT_LIMIT:
        raise StockError("stock_limit")
    return Decimal(n)


def _stock(
    zone: str,
    origins: Counter[tuple[str, str]],
    jobs: Counter[tuple[str, str]],
    visitors: int,
) -> ZoneStock:
    return ZoneStock(
        zone=zone,
        family_office=_margin(origins[zone, "office_worker"]),
        family_shift=_margin(origins[zone, "shift_worker"]),
        family_outdoor=_margin(origins[zone, "outdoor_worker"]),
        family_not_working=_margin(origins[zone, "resident_not_working"]),
        family_student=Decimal(0),
        # The cube makes no flow from this field. All labour workers use placements.
        labour_outdoor_home=Decimal(0),
        visitors=_margin(visitors),
        jobs_office=_margin(jobs[zone, "office_worker"]),
        jobs_shift=_margin(jobs[zone, "shift_worker"]),
        jobs_outdoor=_margin(jobs[zone, "outdoor_worker"]),
    )


def zone_stock(data: StockInputs) -> StockResult:
    """Partition the table without matching individual people or fitting a margin."""
    zones = _validate(data)
    unrecorded: Counter[tuple[str, str]] = Counter()
    expected: Counter[tuple[str, str]] = Counter()
    observed: Counter[tuple[str, str]] = Counter()
    left: Counter[tuple[str, str, Reason]] = Counter()
    institutions: Counter[str] = Counter()
    origins: Counter[tuple[str, str]] = Counter()
    jobs: Counter[tuple[str, str]] = Counter()
    fixed: Counter[tuple[str, str, Activity]] = Counter()
    held: Counter[tuple[str, str]] = Counter()

    for cell in _residents(data.table, zones):
        z, kind, n = cell.zone, cell.housing, cell.people
        if cell.sector == "private" and cell.occupation is not None:
            unrecorded[z, kind] += n
            expected[z, cell.occupation] += n
        elif cell.sector == "other":
            held[z, kind] += n
        elif kind == LABOUR:
            left[z, kind, "labour_not_working"] += n
        else:
            origins[z, "resident_not_working"] += n
            if kind == INSTITUTION:
                institutions[z] += n

    for row, activity in _workers(data, zones):
        z, kind, job, n = row.home_zone, row.housing, row.job_zone, row.people
        unrecorded[z, kind] -= n
        if unrecorded[z, kind] < 0:
            raise StockError("stock_over_table")
        observed[z, row.occupation] += n
        if job is None:
            left[z, kind, "no_work_zone"] += n
        elif kind == LABOUR:
            fixed[z, job, activity] += n
        else:
            origins[z, activity] += n
            jobs[job, activity] += n
            if kind == INSTITUTION:
                institutions[z] += n

    for (z, kind), n in unrecorded.items():
        left[z, kind, "private_without_record"] += n

    ordered = sorted(zones)
    return StockResult(
        stocks=tuple(_stock(z, origins, jobs, data.visitors[z]) for z in ordered),
        labour=tuple(
            LabourPlacement(*key, _margin(n)) for key, n in sorted(fixed.items()) if n
        ),
        institutions=tuple(
            InstitutionCount(z, Decimal(institutions[z])) for z in ordered
        ),
        remainder=tuple(
            Remainder(*key, Decimal(n)) for key, n in sorted(left.items()) if n
        ),
        occupations=tuple(
            OccupationPair(*key, Decimal(observed[key]), Decimal(expected[key]))
            for key in sorted(observed.keys() | expected.keys())
            if observed[key] or expected[key]
        ),
        home_zone=tuple(
            HomeZoneCount(zone, housing, int(_margin(n)))
            for (zone, housing), n in sorted(held.items())
            if n
        ),
    )


def balances(result: StockResult, table: PeopleTable) -> tuple[Balance, ...]:
    """Recount finished rows in whole residents. No visitors, jobs or judgement."""
    observed: Counter[tuple[str, str]] = Counter()
    expected: Counter[tuple[str, str]] = Counter()
    for stock in result.stocks:
        observed[stock.zone, FAMILY] += (
            int(stock.family_office)
            + int(stock.family_shift)
            + int(stock.family_outdoor)
            + int(stock.family_not_working)
            + int(stock.family_student)
        )
    # Only this subtotal is needed to undo the cube's pooled family fields.
    for part in result.institutions:
        observed[part.zone, FAMILY] -= int(part.people)
        observed[part.zone, INSTITUTION] += int(part.people)
    for placement in result.labour:
        observed[placement.home_zone, LABOUR] += int(placement.count)
    for row in result.remainder:
        observed[row.zone, row.housing] += int(row.people)
    for kept in result.home_zone:
        observed[kept.home_zone, kept.housing] += kept.people
    for cell in table.counts:
        expected[cell.zone, cell.housing] += cell.people
    zones = {z for z, _ in observed.keys() | expected.keys()}
    return tuple(
        Balance(z, kind, Decimal(observed[z, kind]), Decimal(expected[z, kind]))
        for z in sorted(zones)
        for kind in KINDS
    )
