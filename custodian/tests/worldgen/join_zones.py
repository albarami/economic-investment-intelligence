"""Invented-only handoffs; helpers compose producers without replacing them."""

import json
from collections import Counter
from dataclasses import astuple, dataclass
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from custodian.tests.test_mobility_world_request import (
    CELL_A,
    CELL_B,
    FLOW_A,
    FLOW_B,
    ZONE_A,
    ZONE_B,
    _ask,
    _parts,
)
from custodian.tests.visitor_fixtures import HOTEL_SOURCE, chain_for, hotel_row
from custodian.tests.worldgen.test_all_residents import weights
from custodian.tests.worldgen.test_residents_inputs import (
    _level,
    _nights,
    _reading,
    _zone,
)

from eii_custodian.mobility.cell_weights import CellCount
from eii_custodian.mobility.models import FrameCell
from eii_custodian.mobility.travel_times import (
    MatrixAnswer,
    PopulationCell,
    RoutingSource,
    build_travel_times,
)
from eii_custodian.worldgen.all_residents import place_residents
from eii_custodian.worldgen.isic import IsicReference
from eii_custodian.worldgen.residence.margins import KINDS
from eii_custodian.worldgen.residence.parameters import GROUPS
from eii_custodian.worldgen.residence.people import PeopleInputs, people_table
from eii_custodian.worldgen.residents import public_parts
from eii_custodian.worldgen.worker_activities import read_worker_activities
from eii_custodian.worldgen.zone_stock import (
    StockInputs,
    WorkerCells,
    count_workers,
    zone_stock,
)

FAMILY, LABOUR, INSTITUTION = KINDS
ZONES = (ZONE_A, ZONE_B)
MUNICIPALITIES = ("SYN-MA", "SYN-MB")
OWNERS = {CELL_A: ZONE_A, 103: ZONE_A, CELL_B: ZONE_B, 104: ZONE_B}
XY = {
    CELL_A: (200000, 300000),
    103: (200400, 300800),
    CELL_B: (202000, 302000),
    104: (202400, 302800),
}
ISIC = IsicReference(("A", "B"), {}, {})


def public_rows():
    # SYN country: 240 + 160 = 400 persons; 120 + 80 = 200 workers.
    # MA: 120 + 96 + 24 = 240; MB: 96 + 48 + 16 = 160.
    population = [
        _level(m, indicator, Decimal(n))
        for m, resident, employed in zip(
            MUNICIPALITIES, (240, 160), (120, 80), strict=True
        )
        for indicator, n in (("residents", resident), ("employed", employed))
    ]
    night = [
        *_nights(MUNICIPALITIES[0], (120, 96, 24)),
        *_nights(MUNICIPALITIES[1], (96, 48, 16)),
    ]
    zones = [_zone(z, m) for z, m in zip(ZONES, MUNICIPALITIES, strict=True)]
    utility = [
        _reading(z, year, Decimal(1)) for z in ZONES for year in ("2021", "2025")
    ]
    return population, night, zones, utility


def resident_table(rows=None):
    population, night, zones, utility = public_rows() if rows is None else rows
    municipal, zone = public_parts(population, night, "0", zones, utility)
    # One zone per municipality, no growth; half employed, all private.
    # A's 120 workers are group 1; B's 80 are group 5.
    occupations = {z: dict.fromkeys(("0", *GROUPS), 0) for z in ZONES}
    occupations[ZONE_A]["1"] = 120
    occupations[ZONE_B]["5"] = 80
    return people_table(
        PeopleInputs(
            zones=zone.zones,
            residents=municipal.residents,
            employed=municipal.employed,
            capacities=municipal.capacities,
            electricity_2021=zone.electricity_2021,
            electricity_2025=zone.electricity_2025,
            exponent="0",
            population_2020={ZONE_A: 240, ZONE_B: 160},
            occupations_2020=occupations,
            sectors_2020={
                ZONE_A: {"private": 120, "other": 0},
                ZONE_B: {"private": 80, "other": 0},
            },
            labour_weights={ZONE_A: 1, ZONE_B: 1},
        )
    )


def workers():
    # Half of each housing margin, once: A 60+48+12=120, B 48+24+8=80.
    # Distinct invented worker tokens make duplication visible before aggregation.
    rows = []
    for zone, cells, numbers, group, section, job in (
        (ZONE_A, (CELL_A, 103), ((20, 40), (12, 36), (4, 8)), "1", "A", CELL_B),
        (ZONE_B, (CELL_B, 104), ((24, 24), (12, 12), (4, 4)), "5", "B", CELL_A),
    ):
        for housing, counts in zip(KINDS, numbers, strict=True):
            for cell, count in zip(cells, counts, strict=True):
                for index in range(count):
                    token = f"SYN-worker-{zone}-{housing}-{cell}-{index}"
                    rows.append(
                        (token, WorkerCells(cell, housing, job, group, section))
                    )
    return tuple(rows)


def worker_homes(rows):
    return Counter((OWNERS[r.home_cell], r.housing, r.home_cell) for _, r in rows)


def placed(table, rows):
    base = weights(
        ((ZONE_A, CELL_A, 1), (ZONE_A, 103, 3), (ZONE_B, CELL_B, 1), (ZONE_B, 104, 1))
    )
    return place_residents(
        table, base, {ZONE_A: (CELL_A, 103), ZONE_B: (CELL_B, 104)}, worker_homes(rows)
    )


def population_cells(placement):
    # Only placed persons enter the centre: aggregate housing, never add workers.
    totals = Counter()
    for row in placement.counts:
        totals[row.cell] += row.people
    return tuple(
        PopulationCell(
            cell,
            OWNERS[cell],
            Decimal(XY[cell][0]),
            Decimal(XY[cell][1]),
            Decimal(totals[cell]),
        )
        for cell in sorted(OWNERS)
    )


def activity_bytes():
    # This is a complete invented file, not a production proposal or held input.
    groups = {
        g: {
            s: {
                "kind": "office_worker" if s == "A" else "shift_worker",
                "reason": "ASSUMPTION SYN invented schedule.",
            }
            for s in ISIC.sections
        }
        for g in GROUPS
    }
    return json.dumps({"status": "PROPOSED", "groups": groups}, sort_keys=True).encode()


def activities(body):
    return read_worker_activities(
        body, sha256(body).hexdigest(), ISIC, status="PROPOSED"
    )


def activity_table(directory):
    body = activity_bytes()
    path = directory / "SYN-worker-activities.yaml"
    path.write_bytes(body)
    return read_worker_activities(
        path.read_bytes(), sha256(body).hexdigest(), ISIC, status="PROPOSED"
    )


def stock_inputs(table, rows, mapping):
    return StockInputs(
        zones=ZONES,
        table=table,
        workers=count_workers((r for _, r in rows), OWNERS),
        visitors=dict.fromkeys(ZONES, 0),
        activities=mapping,
    )


def matrix_answer():
    # Seconds: AA 120/60=2 min, AB 420/60=7, BA 660/60=11, BB 180/60=3.
    return MatrixAnswer(
        "seconds",
        {
            "units": "kilometers",
            "sources_to_targets": [
                [{"from_index": i, "to_index": j, "time": n} for j, n in enumerate(row)]
                for i, row in enumerate(((120, 420), (660, 180)))
            ],
        },
    )


def travel(cells, answer=None):
    source = RoutingSource(
        "pyvalhalla",
        "3.9.1",
        sha256(b"SYN-roads").hexdigest(),
        "auto-free-flow-v1",
        sha256(serial(cells)).hexdigest(),
    )
    return build_travel_times(
        cells,
        source=source,
        block_size=2,
        matrix=lambda question: matrix_answer() if answer is None else answer,
    )


def request(directory, placement, result, times):
    frame = tuple(
        FrameCell(
            c, FLOW_A if z == ZONE_A else FLOW_B, z, 9, MUNICIPALITIES[ZONES.index(z)]
        )
        for c, z in OWNERS.items()
    )
    frame += (
        FrameCell(FLOW_A, FLOW_A, ZONE_A, 7, MUNICIPALITIES[0]),
        FrameCell(FLOW_B, FLOW_B, ZONE_B, 7, MUNICIPALITIES[1]),
    )
    homes = Counter()
    for row in placement.counts:
        homes[row.cell] += row.people
    jobs = Counter(r.job_cell for _, r in workers())
    parts = _parts(
        directory,
        frame=frame,
        stocks=result.stocks,
        labour=result.labour,
        home_zone=result.home_zone,
        costs=times.costs,
        homes=tuple(CellCount(c, n) for c, n in sorted(homes.items())),
        jobs=tuple(CellCount(c, n) for c, n in sorted(jobs.items())),
        hotels=chain_for(
            tuple(hotel_row(m, "2024", "Hotels", 1) for m in MUNICIPALITIES),
            HOTEL_SOURCE,
        ),
    )
    return _ask(**parts).request


@dataclass(frozen=True)
class Crossing:
    table: object
    placement: object
    cells: tuple[PopulationCell, ...]
    travel: object
    stocks: object
    request: object


def crossing(directory: Path):
    table, rows = resident_table(), workers()
    placement = placed(table, rows)
    cells = population_cells(placement)
    times = travel(cells)
    mapping = activity_table(directory)
    stocks = zone_stock(stock_inputs(table, rows, mapping))
    return Crossing(
        table,
        placement,
        cells,
        times,
        stocks,
        request(directory, placement, stocks, times),
    )


def serial(rows):
    return json.dumps(
        [astuple(row) for row in rows], default=str, separators=(",", ":")
    ).encode()
