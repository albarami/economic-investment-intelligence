"""Optional movement and vehicle trips of the invented producer run."""

from __future__ import annotations

import calendar
import csv
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date
from fractions import Fraction
from pathlib import Path

from eii_custodian.assignment_spike.inputs import Roads
from eii_custodian.assignment_spike.params import Parameters
from eii_custodian.mobility.cell_weights import CellCount, GroupTable
from eii_custodian.mobility.cube import build_presence
from eii_custodian.mobility.feed import write_feed
from eii_custodian.mobility.inputs import PRESENCE_RESOLUTIONS
from eii_custodian.mobility.models import (
    FrameCell,
    MobilityRefusal,
    PresenceRequest,
    SourceChain,
)
from eii_custodian.mobility.traffic import (
    CongestionCheck,
    VehicleConversion,
    build_traffic_flows,
)
from eii_custodian.mobility.visitors import RoomGuestCarry
from eii_custodian.mobility.world_request import (
    PlaceInputs,
    RunInputs,
    movement_request,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.residence.people import (
    PeopleInputs,
    PeopleTable,
    people_table,
)
from eii_custodian.worldgen.wages.feed import WINDOW
from eii_custodian.worldgen.zone_stock import (
    Activity,
    StockInputs,
    StockResult,
    WorkerCells,
    balances,
    count_workers,
    zone_stock,
)

MOVEMENT = "mobility.v1"
FOLDER = "movement"
FEED_NAMES = {
    "business_register.v1": "register",
    "employment.v1": "jobs",
    "residence.v1": "homes",
}
HOUSING = frozenset({"family_housing", "labour_accommodation", "institution"})


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class MovementPlaces:
    """Place-file inputs. Homes, jobs and unlocated jobs are not fields."""

    places_path: Path
    reviewed_categories: frozenset[str]
    lodging_categories: frozenset[str]
    hotels: SourceChain | None
    occupancy: SourceChain | None
    carry: RoomGuestCarry | None
    venue_keys: frozenset[str]
    mapping: GroupTable | None
    sweep_points: Mapping[str, str]

    def __repr__(self) -> str:
        return "MovementPlaces()"


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class InventedMovement:
    """What the caller hands in. Homes, jobs and workers are not fields.

    ``residents`` holds the margins of all residents of the month. The residence
    feed has rows for the persons of the employment feed only, so it is never
    the resident level (decision 0219 item 6). ``presence`` holds the public and
    assumed inputs of the presence build; its people, homes and weights come from
    this run only and must be empty.
    """

    month: str
    residents: PeopleInputs
    activities: Mapping[tuple[str, str], Activity]
    sections: Mapping[str, str]
    presence: PresenceRequest
    visitor_manifest: Path
    places: MovementPlaces
    catalogue: Path
    register_file: Path
    fc_register_file: Path
    conversion: VehicleConversion | None
    roads: Roads
    parameters: Parameters
    published_ratio: Fraction | None

    def __repr__(self) -> str:
        return "InventedMovement()"


def evaluate_invented_movement(
    movement: InventedMovement,
    root: Path,
    titles: Mapping[str, str],
    seed: str,
) -> CongestionCheck:
    """Read this run's feeds, write the movement feed, then make the trips."""
    if type(movement) is not InventedMovement or movement.month not in WINDOW:
        raise WorldRefusal("invented_movement_month")
    try:
        _require_metadata(movement, seed)
        return _evaluate(movement, root, titles)
    except (WorldRefusal, MobilityRefusal):
        raise
    except Exception:
        pass
    raise WorldRefusal("invented_movement_refused")


def _require_metadata(movement: InventedMovement, seed: str) -> None:
    """The feed carries the seed and the whole month of this run, no other."""
    held, month = movement.presence.metadata, movement.month
    first = date.fromisoformat(f"{month}-01")
    days = calendar.monthrange(first.year, first.month)[1]
    if (
        held.seed != seed
        or held.reference_period != month
        or held.observation_start != f"{month}-01"
        or held.observation_end != f"{month}-{days:02d}"
    ):
        raise WorldRefusal("invented_movement_metadata")


def _evaluate(
    movement: InventedMovement, root: Path, titles: Mapping[str, str]
) -> CongestionCheck:
    held = movement.presence
    _refuse_handed(held)
    zones = _zones(held.frame)
    homes = _month_rows(
        root / FEED_NAMES["residence.v1"], "residence", movement.month, "as_of_date"
    )
    jobs = _month_rows(
        root / FEED_NAMES["employment.v1"],
        "employment_spell",
        movement.month,
        "reference_month",
    )
    companies = _month_rows(
        root / FEED_NAMES["business_register.v1"],
        "establishment",
        movement.month,
        "as_of_date",
    )
    activities = _month_rows(
        root / FEED_NAMES["business_register.v1"],
        "establishment_activity",
        movement.month,
        "as_of_date",
    )
    _one_month(homes, jobs, companies, activities, movement.month)
    counted_homes, counted_jobs, counted_missing, stocked = _people(
        movement, homes, jobs, companies, activities, titles, zones
    )
    asked = movement_request(
        run=RunInputs(
            rules_path=held.rules_path,
            gate_record=held.gate_record,
            manifest_path=movement.visitor_manifest,
            events_path=held.events_path,
            metadata=held.metadata,
        ),
        places=PlaceInputs(
            places_path=movement.places.places_path,
            reviewed_categories=movement.places.reviewed_categories,
            lodging_categories=movement.places.lodging_categories,
            hotels=movement.places.hotels,
            occupancy=movement.places.occupancy,
            carry=movement.places.carry,
            venue_keys=movement.places.venue_keys,
            mapping=movement.places.mapping,
            sweep_points=movement.places.sweep_points,
            homes=counted_homes,
            jobs=counted_jobs,
            jobs_without_cell=counted_missing,
        ),
        frame=held.frame,
        stocks=stocked.stocks,
        labour=stocked.labour,
        costs=held.costs,
        calibration=held.calibration,
        nationality=held.nationality,
        age_chain=held.age_chain,
        events=held.events,
        visitor_seasons=held.visitor_seasons,
        dated_events=held.dated_events,
        home_zone=stocked.home_zone,
        public_cache=held.public_cache,
        nationality_groups=held.nationality_groups,
        arrivals_chain=held.arrivals_chain,
        cell_weights=(),
    )
    # The presence build reads its own manifest, not the visitor stand-in.
    request = replace(asked.request, manifest_path=held.manifest_path)
    built = build_presence(request)
    report = write_feed(
        built,
        root / FOLDER,
        held.metadata,
        movement.catalogue,
        movement.register_file,
        movement.fc_register_file,
        held.nationality_groups,
    )
    if getattr(report, "verdict", None) != "pass":
        raise WorldRefusal("invented_movement_feed")
    return build_traffic_flows(
        request,
        movement.conversion,
        movement.roads,
        movement.parameters,
        movement.published_ratio,
    )


def _people(
    movement: InventedMovement,
    homes: tuple[dict[str, str], ...],
    jobs: tuple[dict[str, str], ...],
    companies: tuple[dict[str, str], ...],
    activities: tuple[dict[str, str], ...],
    titles: Mapping[str, str],
    zones: dict[int, str],
) -> tuple[tuple[CellCount, ...], tuple[CellCount, ...], int, StockResult]:
    residents = _residents(homes, movement.month, zones)
    workers, home_counts, job_counts, missing = _workers(
        jobs, residents, companies, activities, titles, movement.sections, zones
    )
    counted_homes, counted_jobs, counted_missing = _cell_counts(
        home_counts, job_counts, missing
    )
    _require_cells(counted_homes, counted_jobs, home_counts, job_counts)
    if counted_missing != missing or counted_missing != _jobs_without_cell(workers):
        raise WorldRefusal("invented_movement_unlocated")
    table = people_table(movement.residents)
    _require_people(table, movement.residents, workers, jobs)
    groups = tuple(sorted(set(zones.values())))
    stocked = zone_stock(
        StockInputs(
            zones=groups,
            table=table,
            workers=count_workers(workers, zones),
            visitors=dict.fromkeys(groups, 0),
            activities=dict(movement.activities),
        )
    )
    _require_balances(stocked, table)
    _require_workers(workers, stocked)
    return counted_homes, counted_jobs, counted_missing, stocked


def _refuse_handed(held: PresenceRequest) -> None:
    """People, homes, weights and plants are never handed in beside the feeds."""
    if type(held) is not PresenceRequest or any(
        (
            held.stocks,
            held.labour,
            held.home_zone,
            held.cell_weights,
            held.plant_cells,
            held.plants,
            held.protected_total is not None,
            held.schedule_parts is not None,
        )
    ):
        raise WorldRefusal("invented_movement_handed")


def _zones(frame: tuple[FrameCell, ...]) -> dict[int, str]:
    found = {
        row.cell: row.zone for row in frame if row.resolution in PRESENCE_RESOLUTIONS
    }
    if not found:
        raise WorldRefusal("invented_movement_refused")
    return found


def _month_rows(
    folder: Path, table: str, month: str, field: str
) -> tuple[dict[str, str], ...]:
    path = folder / f"{table}.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        rows = tuple(csv.DictReader(handle))
    kept = tuple(row for row in rows if str(row.get(field, "")).startswith(month))
    if not kept:
        raise WorldRefusal("invented_movement_month")
    return kept


def _one_month(
    homes: tuple[dict[str, str], ...],
    jobs: tuple[dict[str, str], ...],
    companies: tuple[dict[str, str], ...],
    activities: tuple[dict[str, str], ...],
    month: str,
) -> None:
    stamps = (
        *(row.get("as_of_date", "") for row in homes),
        *(row.get("reference_month", "") for row in jobs),
        *(row.get("as_of_date", "") for row in companies),
        *(row.get("as_of_date", "") for row in activities),
    )
    if any(not stamp.startswith(month) for stamp in stamps):
        raise WorldRefusal("invented_movement_month")


def _residents(
    rows: tuple[dict[str, str], ...], month: str, zones: Mapping[int, str]
) -> dict[str, tuple[int, str]]:
    found: dict[str, tuple[int, str]] = {}
    for row in rows:
        if not str(row.get("as_of_date", "")).startswith(month):
            raise WorldRefusal("invented_movement_month")
        person = row.get("person_id", "")
        cell_text = row.get("residence_cell", "")
        housing = row.get("housing_class", "")
        if not person or person in found or not cell_text:
            raise WorldRefusal("invented_movement_home")
        cell = int(cell_text)
        if cell not in zones or housing not in HOUSING:
            raise WorldRefusal("invented_movement_home")
        found[person] = (cell, housing)
    return found


def _workers(
    jobs: tuple[dict[str, str], ...],
    residents: Mapping[str, tuple[int, str]],
    companies: tuple[dict[str, str], ...],
    activities: tuple[dict[str, str], ...],
    titles: Mapping[str, str],
    sections: Mapping[str, str],
    zones: Mapping[int, str],
) -> tuple[
    tuple[WorkerCells, ...],
    Counter[int],
    Counter[int],
    int,
]:
    by_title = {title: group for group, title in titles.items()}
    if len(by_title) != len(titles):
        raise WorldRefusal("invented_movement_refused")
    place = {
        row["establishment_id"]: row.get("registered_cell", "") for row in companies
    }
    text = {
        row["establishment_id"]: row.get("activity_text", "")
        for row in activities
        if row.get("is_primary") == "true"
    }
    counted: set[str] = set()
    workers: list[WorkerCells] = []
    homes: Counter[int] = Counter(cell for cell, _housing in residents.values())
    jobs_at: Counter[int] = Counter()
    missing = 0
    for row in jobs:
        person = row.get("person_id", "")
        if person not in residents or person in counted:
            raise WorldRefusal("invented_movement_worker")
        home, housing = residents[person]
        occupation = by_title.get(row.get("occupation_text", ""))
        section = sections.get(text.get(row.get("establishment_id", ""), ""))
        if occupation is None or section is None:
            raise WorldRefusal("invented_movement_worker")
        if row.get("employer_sector") != "private":
            raise WorldRefusal("invented_movement_worker")
        counted.add(person)
        cell_text = place.get(row.get("establishment_id", ""), "")
        job = int(cell_text) if cell_text else None
        if job is None:
            missing += 1
        elif job not in zones:
            raise WorldRefusal("invented_movement_worker")
        else:
            jobs_at[job] += 1
        workers.append(WorkerCells(home, housing, job, occupation, section))
    return tuple(workers), homes, jobs_at, missing


def _cell_counts(
    homes: Counter[int], jobs: Counter[int], missing: int
) -> tuple[tuple[CellCount, ...], tuple[CellCount, ...], int]:
    return (
        tuple(CellCount(cell, homes[cell]) for cell in sorted(homes) if homes[cell]),
        tuple(CellCount(cell, jobs[cell]) for cell in sorted(jobs) if jobs[cell]),
        missing,
    )


def _require_cells(
    counted_homes: tuple[CellCount, ...],
    counted_jobs: tuple[CellCount, ...],
    homes: Counter[int],
    jobs: Counter[int],
) -> None:
    if {row.cell: row.count for row in counted_homes} != {
        cell: homes[cell] for cell in homes if homes[cell]
    }:
        raise WorldRefusal("invented_movement_cells")
    if {row.cell: row.count for row in counted_jobs} != {
        cell: jobs[cell] for cell in jobs if jobs[cell]
    }:
        raise WorldRefusal("invented_movement_cells")


def _jobs_without_cell(workers: tuple[WorkerCells, ...]) -> int:
    return sum(1 for row in workers if row.job_cell is None)


def _require_people(
    table: PeopleTable,
    residents: PeopleInputs,
    workers: tuple[WorkerCells, ...],
    jobs: tuple[dict[str, str], ...],
) -> None:
    if sum(row.people for row in table.counts) != sum(residents.residents.values()):
        raise WorldRefusal("invented_movement_balance")
    if len(workers) != len(jobs):
        raise WorldRefusal("invented_movement_workers")


def _require_balances(stocked: StockResult, table: PeopleTable) -> None:
    if any(row.observed != row.expected for row in balances(stocked, table)):
        raise WorldRefusal("invented_movement_balance")


def _require_workers(workers: tuple[WorkerCells, ...], stocked: StockResult) -> None:
    """Each worker of the feed is placed once.

    ``home_zone`` holds the residents who work in another sector. They come from
    the table, have no job row in the feed and are no part of this count.
    """
    placed = sum(
        int(row.family_office + row.family_shift + row.family_outdoor)
        for row in stocked.stocks
    )
    placed += sum(int(row.count) for row in stocked.labour)
    placed += sum(
        int(row.people) for row in stocked.remainder if row.reason == "no_work_zone"
    )
    if placed != len(workers):
        raise WorldRefusal("invented_movement_workers")
