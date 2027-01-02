"""The invented run also makes movement and vehicle trips from its own people."""

from __future__ import annotations

import csv
import json
from dataclasses import FrozenInstanceError, fields, replace
from decimal import Decimal
from fractions import Fraction
from functools import partial
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from custodian.tests.mobility_fixtures import (
    bound_seasons,
    bound_shapes,
    calibration,
    chain,
    costs,
    gate_record,
    write_events,
)
from custodian.tests.repository_root import repository_root
from custodian.tests.test_mobility_cell_weights import VALUES, levels_text, table
from custodian.tests.test_mobility_world_request import (
    LODGING,
    MAPPING_ROWS,
    MUNICIPALITY,
    NARROWED,
    REVIEWED,
    VENUE_KEYS,
    ZONE_A,
    ZONE_B,
)
from custodian.tests.visitor_fixtures import (
    HOTEL_SOURCE,
    chain_for,
    hotel_row,
    occupancy_chain,
    write_build_manifest,
    write_manifest,
)
from custodian.tests.worldgen.invented_register import FRAME_CELLS
from custodian.tests.worldgen.test_homes_months import (
    CELL_A,
    CELL_B,
    FAMILY,
    LABOUR,
    RESOLVED,
)
from custodian.tests.worldgen.test_invented_run import (
    SEED,
    again,
    files,
    inputs_of,
    nothing_left,
    people,
    rows,
)

import h3
from eii_custodian.assignment_spike.inputs import Link, Node, Roads
from eii_custodian.assignment_spike.params import Parameters
from eii_custodian.mobility.dated import EMPTY_EVENTS
from eii_custodian.mobility.models import (
    BuildMetadata,
    CategoryLevel,
    EventNumbers,
    FrameCell,
    MobilityRefusal,
    NationalityCount,
    PresenceRequest,
)
from eii_custodian.mobility.traffic import VehicleConversion
from eii_custodian.mobility.world_request import movement_request
from eii_custodian.worldgen import invented_movement, invented_run
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.invented_movement import InventedMovement, MovementPlaces
from eii_custodian.worldgen.invented_run import FEEDS, InventedInputs, run_invented
from eii_custodian.worldgen.register.reader import RegisterInputs
from eii_custodian.worldgen.register.snapshot import identifier_mapping
from eii_custodian.worldgen.residence.margins import KINDS
from eii_custodian.worldgen.residence.months import DecemberHome, PreviousHome, movers
from eii_custodian.worldgen.residence.parameters import GROUPS
from eii_custodian.worldgen.residence.people import PeopleInputs
from eii_custodian.worldgen.wages.feed import WINDOW

MONTH = WINDOW[-1]
# Set A keeps a split only when resident, worker and visitor rows of that
# cell and hour all meet 20 panel devices. The micro band holds nine jobs
# in each of 61 invented companies, so the world uses 540 people.
PANEL = "0.10"
MOVEMENT_PEOPLE = 540
MOVEMENT_COMPANIES = 61
MOVEMENT_HOTELS = 800
# All residents of the month: far more than the people with a job record.
RESIDENTS = 4000
EMPLOYED = 2000
PRESENCE = tuple(sorted(FRAME_CELLS))
FLOW = {
    cell: h3.str_to_int(h3.cell_to_parent(h3.int_to_str(cell), 7)) for cell in PRESENCE
}
ZONE_OF = {CELL_A: ZONE_A, CELL_B: ZONE_B}
ACTIVITY = "SYN Month Activity"
FREE_CAPACITY = Fraction(10**9)
PUBLISHED = Fraction(1)
RATIO = Fraction(1, 2)


def _flow_rows(directory: Path) -> tuple[FrameCell, ...]:
    rows = []
    for cell in PRESENCE:
        zone = ZONE_OF[cell]
        flow = FLOW[cell]
        resolution = h3.get_resolution(h3.int_to_str(cell))
        rows.append(FrameCell(cell, flow, zone, resolution, MUNICIPALITY))
        rows.append(FrameCell(flow, flow, zone, 7, MUNICIPALITY))
    return tuple(rows)


def _catalogue(path: Path) -> Path:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["cell", "resolution", "in_greater_doha"])
        for cell in PRESENCE:
            writer.writerow(
                [str(cell), str(h3.get_resolution(h3.int_to_str(cell))), "true"]
            )
        for flow in sorted(set(FLOW.values())):
            writer.writerow([str(flow), "7", "false"])
    return path


def _places(directory: Path) -> Path:
    path = directory / "places.jsonl"
    rows = (
        ("SYN-a-lodge", "SYN-lodging", CELL_A),
        ("SYN-a-eat", "SYN-eatery", CELL_A),
        ("SYN-b-lodge-1", "SYN-lodging", CELL_B),
        ("SYN-b-lodge-2", "SYN-lodging", CELL_B),
    )
    path.write_text(
        "".join(
            json.dumps({"place_id": key, "category": category, "cell": cell}) + "\n"
            for key, category, cell in rows
        ),
        encoding="utf-8",
    )
    return path


def _manifest(directory: Path) -> Path:
    path = directory / "manifest.yaml"
    write_manifest(path, years=(2031, 2032))
    path.write_text(path.read_text(encoding="utf-8") + levels_text(), encoding="utf-8")
    return path


def _presence_manifest(directory: Path) -> Path:
    path = directory / "presence.yaml"
    write_build_manifest(path, years=(2031, 2032))
    path.write_text(path.read_text(encoding="utf-8") + levels_text(), encoding="utf-8")
    return path


def _events(directory: Path) -> Path:
    path = directory / "events.json"
    write_events(
        path,
        {"national_day": [CELL_A], "match_day": [CELL_B], "ramadan_day": [CELL_A]},
    )
    return path


def _calibration():
    groups = ("other", "restaurant")
    shapes = bound_shapes(groups)
    return replace(
        calibration((), penetration=PANEL),
        attraction=(),
        shapes=tuple(shapes),
        category_levels=tuple(
            CategoryLevel(group, Decimal(VALUES[group])) for group in groups
        ),
        shape_binding=shapes,
    )


def _nationality(groups: tuple[str, ...]) -> tuple[NationalityCount, ...]:
    share = Decimal(100) / Decimal(len(groups))
    return tuple(
        NationalityCount(zone, group, share)
        for zone in (ZONE_A, ZONE_B)
        for group in groups
    )


def _roads() -> Roads:
    flow_a, flow_b = FLOW[CELL_A], FLOW[CELL_B]
    return Roads(
        (
            Node("SYN-A", Fraction(0), Fraction(0)),
            Node("SYN-B", Fraction(0), Fraction(1)),
        ),
        (
            Link("SYN-AB", "SYN-A", "SYN-B", Fraction(1000), "primary"),
            Link("SYN-BA", "SYN-B", "SYN-A", Fraction(1000), "primary"),
        ),
        {
            str(flow_a): (Fraction(0), Fraction(0)),
            str(flow_b): (Fraction(0), Fraction(1)),
        },
    )


def _parameters() -> Parameters:
    return Parameters(
        Fraction(1),
        2,
        {"primary": Fraction(60)},
        {"primary": FREE_CAPACITY},
        (),
        1,
        Fraction(10),
    )


def residents_of(employed: int = EMPLOYED, private: int = EMPLOYED) -> PeopleInputs:
    """Margins of all invented residents, alike in both zones."""
    zones = (ZONE_A, ZONE_B)
    family = RESIDENTS // 2
    homes = dict(zip(KINDS, (family, RESIDENTS - family, 0), strict=True))
    jobs = dict.fromkeys(("0", *GROUPS), 0) | {"1": employed // 2}
    sectors = {"private": private // 2, "other": (employed - private) // 2}
    return PeopleInputs(
        zones=dict.fromkeys(zones, MUNICIPALITY),
        population_2020=dict.fromkeys(zones, RESIDENTS // 2),
        electricity_2021=dict.fromkeys(zones, 1),
        electricity_2025=dict.fromkeys(zones, 1),
        exponent="0",
        residents={MUNICIPALITY: RESIDENTS},
        employed={MUNICIPALITY: employed},
        capacities={MUNICIPALITY: homes},
        labour_weights=dict.fromkeys(zones, 1),
        occupations_2020={zone: dict(jobs) for zone in zones},
        sectors_2020={zone: dict(sectors) for zone in zones},
    )


def movement_of(directory: Path, groups: tuple[str, ...], **changed: object):
    directory.mkdir(parents=True, exist_ok=True)
    registers = directory / "main.csv"
    centre = directory / "centre.csv"
    for path in (registers, centre):
        path.write_text("registration_number\n", encoding="utf-8")
    run_manifest = _manifest(directory)
    presence_manifest = _presence_manifest(directory)
    held = InventedMovement(
        month=MONTH,
        residents=residents_of(),
        activities={("1", "A"): "office_worker"},
        sections={ACTIVITY: "A"},
        presence=PresenceRequest(
            rules_path=Path(__file__).resolve().parents[2]
            / "src"
            / "eii_custodian"
            / "privacy"
            / "rules.toml",
            gate_record=gate_record(),
            manifest_path=presence_manifest,
            events_path=_events(directory),
            metadata=BuildMetadata(
                seed=SEED,
                produced_at="2026-02-01T00:00:00Z",
                reference_period=MONTH,
                observation_start=f"{MONTH}-01",
                observation_end=f"{MONTH}-31",
            ),
            frame=_flow_rows(directory),
            stocks=(),
            labour=(),
            costs=costs((ZONE_A, ZONE_B)),
            calibration=_calibration(),
            nationality=_nationality(groups),
            age_chain=chain(),
            events={
                "national_day": EventNumbers(
                    attendance=Decimal("1"),
                    start_slot=40,
                    end_slot=44,
                    arrival_slots=2,
                    departure_slots=2,
                ),
                "match_day": EventNumbers(
                    attendance=Decimal("1"),
                    start_slot=36,
                    end_slot=42,
                    arrival_slots=2,
                    departure_slots=2,
                ),
            },
            visitor_seasons=bound_seasons(presence_manifest),
            dated_events=EMPTY_EVENTS,
            public_cache=bound_shapes(("other", "restaurant")).cache,
            nationality_groups=groups,
            arrivals_chain=None,
        ),
        visitor_manifest=run_manifest,
        places=MovementPlaces(
            places_path=_places(directory),
            reviewed_categories=REVIEWED,
            lodging_categories=LODGING,
            hotels=chain_for(
                (hotel_row(MUNICIPALITY, "2024", "Hotels", MOVEMENT_HOTELS),),
                HOTEL_SOURCE,
            ),
            occupancy=occupancy_chain("1"),
            carry=None,
            venue_keys=VENUE_KEYS,
            mapping=table(MAPPING_ROWS),
            sweep_points={},
        ),
        catalogue=_catalogue(directory / "move-cells.csv"),
        register_file=registers,
        fc_register_file=centre,
        conversion=VehicleConversion(RATIO),
        roads=_roads(),
        parameters=_parameters(),
        published_ratio=PUBLISHED,
    )
    return replace(held, **changed) if changed else held


def two_zone_rows(registers: RegisterInputs) -> RegisterInputs:
    placed = []
    index = 0
    for row in registers.rows:
        if row.cell is None:
            placed.append(row)
            continue
        placed.append(replace(row, cell=PRESENCE[index % 2]))
        index += 1
    return replace(registers, rows=tuple(placed))


def homes_across(registers: RegisterInputs, seed: str):
    names = identifier_mapping(registers, seed)
    cells = {names[f"{row.source}:{row.key}"][0]: row.cell for row in registers.rows}

    def handed(walk, _pay):
        december = []
        jobs = {}
        for spell in walk.spells:
            if spell.first <= 24 <= (spell.last or 24):
                jobs[spell.row["person_id"]] = cells.get(spell.row["establishment_id"])
        for index, person in enumerate(people(walk)):
            job = jobs.get(person)
            home = CELL_B if job == CELL_A else CELL_A
            december.append(
                DecemberHome(person, home, RESOLVED, FAMILY if index % 2 else LABOUR)
            )
        by_person = {row.person_id: row for row in december}
        previous = [
            PreviousHome(
                person,
                CELL_A if by_person[person].cell == CELL_B else CELL_B,
                RESOLVED,
            )
            for person in movers(walk, december)
        ]
        return invented_run.HandedHomes(december, previous)

    return handed


def ready_movement(root: Path, monkeypatch, **changes: object) -> InventedInputs:
    base = inputs_of(root, monkeypatch)
    registers = two_zone_rows(base.registers)
    movement = movement_of(root / "move", base.groups.keys)
    table = replace(
        base.table,
        companies=(replace(base.table.companies[0], companies=MOVEMENT_COMPANIES),),
        workforce=(replace(base.table.workforce[0], employees=MOVEMENT_PEOPLE),),
    )
    return replace(
        base,
        registers=registers,
        table=table,
        homes=homes_across(registers, base.seed),
        movement=movement,
        **changes,
    )


@pytest.fixture(scope="module")
def ready(tmp_path_factory) -> InventedInputs:
    with pytest.MonkeyPatch.context() as patch:
        # Rooms and guests have their record (decision 0334); invented values stand in.
        narrowed = partial(movement_request, refused_keys=NARROWED)
        patch.setattr(invented_movement, "movement_request", narrowed)
        yield ready_movement(tmp_path_factory.mktemp("move-run"), patch)


@pytest.fixture(scope="module")
def world(ready):
    return run_invented(ready)


def test_r1_without_movement_the_record_stays_as_today(tmp_path, monkeypatch):
    inputs = inputs_of(tmp_path, monkeypatch)
    result = run_invented(inputs)
    record = json.loads((inputs.destination / "run_record.json").read_text("utf-8"))
    assert record["steps_not_called"] == [
        "december_homes",
        "movement",
        "vehicle_trips",
        "calibration_fit",
        "fidelity_report",
    ]
    assert set(record["feeds"]) == set(FEEDS)
    assert set(result.feeds) == set(FEEDS)
    assert not (inputs.destination / "movement").exists()
    assert (inputs.destination / "run_record.json").read_bytes() == (
        json.dumps(record, sort_keys=True, indent=1) + "\n"
    ).encode()


def test_r1_handed_movement_is_frozen_and_holds_no_people_fields(ready):
    held = {field.name for field in fields(InventedMovement)}
    assert held.isdisjoint({"homes", "jobs", "workers", "stocks"})
    assert {field.name for field in fields(MovementPlaces)}.isdisjoint(
        {"homes", "jobs", "jobs_without_cell"}
    )
    with pytest.raises(FrozenInstanceError):
        ready.movement.month = "2025-11"
    assert ready.destination.as_posix() not in repr(ready.movement)
    assert all(
        field.name not in repr(ready.movement) for field in fields(ready.movement)
    )


def test_r1_with_movement_both_steps_run_after_the_four_feeds(world, ready):
    assert (ready.destination / "movement").is_dir()
    assert "mobility.v1" in world.feeds
    assert world.record["steps_not_called"] == [
        "december_homes",
        "calibration_fit",
        "fidelity_report",
    ]


def test_r1_a_failed_movement_step_leaves_nothing(ready, tmp_path):
    inputs = again(
        ready,
        tmp_path,
        movement=replace(ready.movement, conversion=None),
    )
    with pytest.raises(MobilityRefusal, match=r"^vehicle_conversion_missing$"):
        run_invented(inputs)
    assert nothing_left(inputs)


def test_r2_homes_jobs_and_workers_come_from_this_run(
    ready, world, tmp_path, monkeypatch
):
    seen = []
    real = invented_run.evaluate_invented_movement

    def watching(movement, root, titles, seed):
        seen.append(
            {
                row["person_id"]
                for row in rows(root / FEEDS["employment.v1"], "employment_spell")
                if row["reference_month"] == MONTH
            }
        )
        return real(movement, root, titles, seed)

    monkeypatch.setattr(invented_run, "evaluate_invented_movement", watching)
    inputs = again(ready, tmp_path)
    run_invented(inputs)
    homes_feed = {
        row["person_id"]
        for row in rows(world.feeds["residence.v1"], "residence")
        if row["as_of_date"].startswith(MONTH)
    }
    jobs_feed = {
        row["person_id"]
        for row in rows(world.feeds["employment.v1"], "employment_spell")
        if row["reference_month"] == MONTH
    }
    assert homes_feed and jobs_feed
    assert seen == [jobs_feed]
    lived = {
        row["residence_cell"]
        for row in rows(world.feeds["residence.v1"], "residence")
        if row["as_of_date"].startswith(MONTH)
    }
    assert {str(CELL_A), str(CELL_B)} <= lived


def test_r2_a_month_outside_the_window_is_refused(ready, tmp_path):
    inputs = again(ready, tmp_path, movement=replace(ready.movement, month="2023-12"))
    with pytest.raises(WorldRefusal, match=r"^invented_movement_month$"):
        run_invented(inputs)
    assert nothing_left(inputs)


def test_r2_jobs_without_a_cell_are_counted(ready, tmp_path, monkeypatch):
    from eii_custodian.worldgen import invented_movement

    seen = []
    real = invented_movement.movement_request

    def watching(**kwargs):
        seen.append(kwargs["places"].jobs_without_cell)
        return real(**kwargs)

    monkeypatch.setattr(invented_movement, "movement_request", watching)
    inputs = again(ready, tmp_path)
    result = run_invented(inputs)
    jobs = [
        row
        for row in rows(result.feeds["employment.v1"], "employment_spell")
        if row["reference_month"] == MONTH
    ]
    register = {
        row["establishment_id"]: row["registered_cell"]
        for row in rows(result.feeds["business_register.v1"], "establishment")
        if row["as_of_date"].startswith(MONTH)
    }
    missing = sum(1 for row in jobs if not register.get(row["establishment_id"]))
    assert missing
    assert seen == [missing]
    pull = json.loads((inputs.destination / "run_record.json").read_text("utf-8"))
    assert "jobs_without_cell" not in json.dumps(pull)


def _workers_of_the_rows(result) -> dict[str, int]:
    """Where the workers of the month belong, counted from the feeds' rows alone."""
    cells = {
        row["establishment_id"]: row["registered_cell"]
        for row in rows(result.feeds["business_register.v1"], "establishment")
        if row["as_of_date"].startswith(MONTH)
    }
    housing = {
        row["person_id"]: row["housing_class"]
        for row in rows(result.feeds["residence.v1"], "residence")
        if row["as_of_date"].startswith(MONTH)
    }
    found = {"family": 0, "labour": 0, "without_cell": 0}
    for row in rows(result.feeds["employment.v1"], "employment_spell"):
        if row["reference_month"] == MONTH:
            if not cells.get(row["establishment_id"]):
                found["without_cell"] += 1
            elif housing[row["person_id"]] == LABOUR:
                found["labour"] += 1
            else:
                found["family"] += 1
    assert all(found.values()) and sum(found.values()) == MOVEMENT_PEOPLE
    return found


def _placed(stocked) -> dict[str, int]:
    return {
        "family": sum(
            int(row.family_office + row.family_shift + row.family_outdoor)
            for row in stocked.stocks
        ),
        "labour": sum(int(row.count) for row in stocked.labour),
        "without_cell": sum(
            int(row.people) for row in stocked.remainder if row.reason == "no_work_zone"
        ),
    }


def test_r3_residents_of_other_sectors_are_no_workers_of_the_feed(
    ready, tmp_path, monkeypatch
):
    seen: dict[str, object] = {}
    real_stock = invented_movement.zone_stock
    real_ask = invented_movement.movement_request

    def watching_stock(inputs):
        seen["stock"] = real_stock(inputs)
        return seen["stock"]

    def watching_ask(**kwargs):
        seen["home_zone"] = kwargs["home_zone"]
        return real_ask(**kwargs)

    monkeypatch.setattr(invented_movement, "zone_stock", watching_stock)
    monkeypatch.setattr(invented_movement, "movement_request", watching_ask)
    movement = replace(ready.movement, residents=residents_of(2400, 2000))
    result = run_invented(again(ready, tmp_path, movement=movement))
    stocked = seen["stock"]
    assert sum(row.people for row in stocked.home_zone) == 2400 - 2000
    assert seen["home_zone"] == stocked.home_zone
    assert _placed(stocked) == _workers_of_the_rows(result)
    assert result.trips.vehicle_trips.rows


def test_r3_zone_people_match_the_stock_balances(ready, tmp_path, monkeypatch):
    from eii_custodian.worldgen import invented_movement
    from eii_custodian.worldgen.zone_stock import balances

    seen: dict[str, object] = {}
    real_stock = invented_movement.zone_stock
    real_ask = invented_movement.movement_request

    def watching_stock(inputs):
        result = real_stock(inputs)
        seen["stock"] = result
        seen["table"] = inputs.table
        return result

    def watching_ask(**kwargs):
        seen["stocks"] = kwargs["stocks"]
        seen["labour"] = kwargs["labour"]
        seen["homes"] = kwargs["places"].homes
        return real_ask(**kwargs)

    monkeypatch.setattr(invented_movement, "zone_stock", watching_stock)
    monkeypatch.setattr(invented_movement, "movement_request", watching_ask)
    inputs = again(ready, tmp_path)
    result = run_invented(inputs)
    stocked = seen["stock"]
    table = seen["table"]
    assert all(row.observed == row.expected for row in balances(stocked, table))
    assert seen["stocks"] == stocked.stocks
    assert seen["labour"] == stocked.labour
    lived = sum(
        1
        for row in rows(result.feeds["residence.v1"], "residence")
        if row["as_of_date"].startswith(MONTH)
    )
    # Decision 0219 item 6: the level is every resident, never the feed's rows.
    assert lived == MOVEMENT_PEOPLE < RESIDENTS
    assert sum(row.people for row in table.counts) == RESIDENTS
    idle = sum(
        row.people
        for row in table.counts
        if row.activity == "not_employed_or_student" and row.housing == FAMILY
    )
    assert idle > 0
    assert sum(int(row.family_not_working) for row in stocked.stocks) == idle
    unrecorded = sum(
        int(row.people)
        for row in stocked.remainder
        if row.reason == "private_without_record"
    )
    assert unrecorded == EMPLOYED - MOVEMENT_PEOPLE
    assert stocked.home_zone == ()
    assert _placed(stocked) == _workers_of_the_rows(result)


def test_r3_a_broken_balance_stops_the_run(ready, tmp_path, monkeypatch):
    from eii_custodian.worldgen import invented_movement
    from eii_custodian.worldgen.zone_stock import Balance

    real = invented_movement.balances

    def broken(result, table):
        found = real(result, table)
        first = found[0]
        return (
            Balance(first.zone, first.housing, first.observed + 1, first.expected),
            *found[1:],
        )

    monkeypatch.setattr(invented_movement, "balances", broken)
    inputs = again(ready, tmp_path)
    with pytest.raises(WorldRefusal, match=r"^invented_movement_balance$"):
        run_invented(inputs)
    assert nothing_left(inputs)


def test_r4_the_movement_feed_stands_beside_the_four(world, ready):
    assert set(world.feeds) == set(FEEDS) | {"mobility.v1"}
    assert set(world.record["feeds"]) == set(FEEDS) | {"mobility.v1"}
    assert world.record["feeds"]["mobility.v1"]
    linked = {name: count for name, count in world.linkage.unlinked if count}
    assert linked == {}
    assert (ready.destination / "linked").exists()


def test_r5_missing_ratio_is_the_producer_refusal(ready, tmp_path):
    inputs = again(ready, tmp_path, movement=replace(ready.movement, conversion=None))
    with pytest.raises(MobilityRefusal, match=r"^vehicle_conversion_missing$"):
        run_invented(inputs)
    assert nothing_left(inputs)


def test_r5_trips_use_the_handed_ratio_roads_and_published_ratio(
    ready, tmp_path, monkeypatch
):
    seen = []
    from eii_custodian.worldgen import invented_movement

    real = invented_movement.build_traffic_flows

    def watching(request, conversion, roads, parameters, published_ratio):
        seen.append((conversion, roads, parameters, published_ratio))
        return real(request, conversion, roads, parameters, published_ratio)

    monkeypatch.setattr(invented_movement, "build_traffic_flows", watching)
    run_invented(again(ready, tmp_path))
    assert seen
    conversion, roads, parameters, published = seen[0]
    assert conversion == ready.movement.conversion
    assert roads is ready.movement.roads
    assert parameters is ready.movement.parameters
    assert published == ready.movement.published_ratio


def test_r5_the_run_hands_the_checked_trips_on(ready, world):
    trips = world.trips
    assert trips is not None
    assert trips.published_ratio == PUBLISHED
    assert trips.vehicle_trips.conversion == ready.movement.conversion
    assert trips.vehicle_trips.rows
    cells = {str(cell) for cell in FLOW.values()}
    for row in trips.vehicle_trips.rows:
        assert {row.origin, row.destination} <= cells
    assert sum(row.estimate for row in trips.vehicle_trips.rows) > 0


def test_r6_steps_not_called_names_exactly_the_steps_that_did_not_run(world):
    assert world.record["steps_not_called"] == [
        "december_homes",
        "calibration_fit",
        "fidelity_report",
    ]
    assert "movement" not in world.record["steps_not_called"]
    assert "vehicle_trips" not in world.record["steps_not_called"]


def test_r7_same_seed_writes_the_same_movement_bytes(ready, world, tmp_path):
    second = again(ready, tmp_path)
    run_invented(second)
    first = ready.destination / "movement"
    other = second.destination / "movement"
    names = sorted(p.relative_to(first) for p in files(first))
    assert names == sorted(p.relative_to(other) for p in files(other))
    for name in names:
        assert (first / name).read_bytes() == (other / name).read_bytes(), name
    assert world.record["feeds"]["mobility.v1"]


def test_r7_another_seed_writes_another_movement_feed(ready, tmp_path):
    other = again(
        ready,
        tmp_path,
        seed="SYN-418",
        movement=replace(
            ready.movement,
            presence=replace(
                ready.movement.presence,
                metadata=replace(ready.movement.presence.metadata, seed="SYN-418"),
            ),
        ),
        homes=homes_across(ready.registers, "SYN-418"),
    )
    result = run_invented(other)
    assert result.record["feeds"]["mobility.v1"] != "0" * 64
    first = json.loads((ready.destination / "run_record.json").read_text("utf-8"))
    assert result.record["feeds"]["mobility.v1"] != first["feeds"]["mobility.v1"]


def test_r8_errors_and_reprs_hold_no_value(ready, tmp_path):
    inputs = again(ready, tmp_path, movement=replace(ready.movement, month="2023-12"))
    with pytest.raises(WorldRefusal, match=r"^invented_movement_month$") as caught:
        run_invented(inputs)
    text = str(caught.value) + repr(caught.value) + repr(ready.movement)
    for token in (
        str(CELL_A),
        str(CELL_B),
        "2023-12",
        str(ready.destination),
        str(MOVEMENT_PEOPLE),
    ):
        assert token not in text


def test_r8_the_trips_show_no_row_and_no_ratio(world):
    trips = world.trips
    for held in (trips, trips.vehicle_trips):
        # The plain text of an object: its type and its address, nothing it holds.
        assert repr(held) == object.__repr__(held)
        assert str(held) == object.__repr__(held)
    text = str(world)
    for value in (trips.vehicle_trips.rows[0].origin, "Fraction", "Flow("):
        assert value not in text


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("seed", "SYN-418"),
        ("reference_period", WINDOW[-2]),
        ("observation_start", f"{MONTH}-02"),
        ("observation_end", f"{MONTH}-30"),
    ],
)
def test_guard_metadata_of_another_run_or_month(ready, tmp_path, field, value):
    presence = ready.movement.presence
    metadata = replace(presence.metadata, **{field: value})
    movement = replace(ready.movement, presence=replace(presence, metadata=metadata))
    inputs = again(ready, tmp_path, movement=movement)
    with pytest.raises(WorldRefusal, match=r"^invented_movement_metadata$"):
        run_invented(inputs)
    assert nothing_left(inputs)


@pytest.mark.parametrize(
    ("month", "last"), [("2024-02", 29), ("2025-02", 28), ("2024-04", 30)]
)
def test_guard_metadata_ends_on_the_last_day_of_its_own_month(month, last):
    def held(day):
        ends = f"{month}-{day}"
        metadata = SimpleNamespace(
            seed=SEED,
            reference_period=month,
            observation_start=f"{month}-01",
            observation_end=ends,
        )
        presence = SimpleNamespace(metadata=metadata)
        return SimpleNamespace(presence=presence, month=month)

    invented_movement._require_metadata(held(last), SEED)
    for day in (last - 1, last + 1):
        with pytest.raises(WorldRefusal, match=r"^invented_movement_metadata$"):
            invented_movement._require_metadata(held(day), SEED)


@pytest.mark.parametrize("month", ["", "2024", "2024-0"])
def test_guard_month_outside_the_window(ready, tmp_path, month):
    """A part of a month begins the stamps of several months; only the window stops it."""
    inputs = again(ready, tmp_path, movement=replace(ready.movement, month=month))
    with pytest.raises(WorldRefusal, match=r"^invented_movement_month$"):
        run_invented(inputs)
    assert nothing_left(inputs)


def test_guard_homes_and_jobs_exchanged(ready, tmp_path, monkeypatch):
    from eii_custodian.worldgen import invented_movement

    real = invented_movement._cell_counts

    def exchanged(homes, jobs, missing):
        return real(jobs, homes, missing)

    monkeypatch.setattr(invented_movement, "_cell_counts", exchanged)
    inputs = again(ready, tmp_path)
    with pytest.raises(WorldRefusal, match=r"^invented_movement_cells$"):
        run_invented(inputs)
    assert nothing_left(inputs)


def test_guard_a_resident_counted_twice(ready, tmp_path, monkeypatch):
    from eii_custodian.worldgen import invented_movement

    real = invented_movement.people_table

    def doubled(margins):
        found = real(margins)
        first = found.counts[0]
        return replace(
            found, counts=(replace(first, people=first.people + 1), *found.counts[1:])
        )

    monkeypatch.setattr(invented_movement, "people_table", doubled)
    inputs = again(ready, tmp_path)
    with pytest.raises(WorldRefusal, match=r"^invented_movement_balance$"):
        run_invented(inputs)
    assert nothing_left(inputs)


@pytest.mark.parametrize(
    ("employed", "private"), [(MOVEMENT_PEOPLE // 2, MOVEMENT_PEOPLE // 2), (2000, 200)]
)
def test_guard_more_workers_than_the_table_holds(ready, tmp_path, employed, private):
    """Few jobs in all, or enough jobs of which few are private."""
    movement = replace(ready.movement, residents=residents_of(employed, private))
    inputs = again(ready, tmp_path, movement=movement)
    with pytest.raises(WorldRefusal, match=r"^stock_over_table$"):
        run_invented(inputs)
    assert nothing_left(inputs)


@pytest.mark.parametrize("fault", ["twice", "sector"])
def test_guard_a_job_row_that_is_no_private_worker_of_the_month(
    ready, tmp_path, monkeypatch, fault
):
    from eii_custodian.worldgen import invented_movement

    real = invented_movement._month_rows

    def planted(folder, table, month, field):
        found = real(folder, table, month, field)
        if table != "employment_spell":
            return found
        if fault == "twice":
            return (*found, found[0])
        return (found[0] | {"employer_sector": "SYN other"}, *found[1:])

    monkeypatch.setattr(invented_movement, "_month_rows", planted)
    inputs = again(ready, tmp_path)
    with pytest.raises(WorldRefusal, match=r"^invented_movement_worker$"):
        run_invented(inputs)
    assert nothing_left(inputs)


def test_guard_job_without_a_cell_dropped(ready, tmp_path, monkeypatch):
    from eii_custodian.worldgen import invented_movement

    monkeypatch.setattr(
        invented_movement, "_jobs_without_cell", lambda *_args, **_kwargs: 0
    )
    inputs = again(ready, tmp_path)
    with pytest.raises(WorldRefusal, match=r"^invented_movement_unlocated$"):
        run_invented(inputs)
    assert nothing_left(inputs)


@pytest.mark.parametrize(
    "foreign",
    ["residence", "employment_spell", "establishment", "establishment_activity"],
)
def test_guard_rows_of_another_month(ready, tmp_path, monkeypatch, foreign):
    from eii_custodian.worldgen import invented_movement

    real = invented_movement._month_rows

    def other(folder, table, month, field):
        rows = real(folder, table, month, field)
        extra = real(folder, table, WINDOW[0], field) if table == foreign else ()
        return (*rows, *extra)

    monkeypatch.setattr(invented_movement, "_month_rows", other)
    inputs = again(ready, tmp_path)
    with pytest.raises(WorldRefusal, match=r"^invented_movement_month$"):
        run_invented(inputs)
    assert nothing_left(inputs)


def test_guard_feed_written_before_its_check(ready, tmp_path, monkeypatch):
    from eii_custodian.mobility import feed

    def early(
        build,
        staging,
        metadata,
        catalogue,
        register_file,
        fc_register_file,
        nationality_groups=None,
    ):
        staging.mkdir(parents=True)
        (staging / "presence_hourly.csv").write_text("SYN planted\n", encoding="utf-8")
        raise MobilityRefusal("feed_refused")

    from eii_custodian.worldgen import invented_movement

    monkeypatch.setattr(feed, "write_feed", early)
    monkeypatch.setattr(invented_movement, "write_feed", early)
    inputs = again(ready, tmp_path)
    with pytest.raises(MobilityRefusal, match=r"^feed_refused$"):
        run_invented(inputs)
    assert nothing_left(inputs)
    assert not (tmp_path / "world" / "movement").exists()


def test_guard_called_step_still_named_as_not_called(world):
    assert "movement" not in world.record["steps_not_called"]
    assert "vehicle_trips" not in world.record["steps_not_called"]


def test_an_entry_without_a_record_still_refuses_outside_a_test(
    ready, tmp_path, monkeypatch
):
    """The step itself narrows nothing: with the real producer it refuses."""
    monkeypatch.setattr(invented_movement, "movement_request", movement_request)
    manifest = tmp_path / "one-entry-too-many.yaml"
    text = ready.movement.visitor_manifest.read_text("utf-8")
    manifest.write_text(text + "emp.municipal_share_census_weight: 1\n", "utf-8")
    movement = replace(ready.movement, visitor_manifest=manifest)
    inputs = again(ready, tmp_path, movement=movement)
    with pytest.raises(MobilityRefusal) as refused:
        run_invented(inputs)
    assert refused.value.reason == "s1_value_written"
    assert nothing_left(inputs)


def test_ruled_name_distance_is_taken_outside_a_test(ready, tmp_path, monkeypatch):
    monkeypatch.setattr(invented_movement, "movement_request", movement_request)
    committed = (
        repository_root(Path(__file__)) / "custodian/worldgen/calibration_manifest.yaml"
    )
    name_entry = yaml.safe_load(committed.read_bytes())["name.min_edit_distance"]
    manifest = tmp_path / "with-name-distance.yaml"
    manifest.write_text(
        ready.movement.visitor_manifest.read_text("utf-8")
        + yaml.safe_dump({"name.min_edit_distance": name_entry}),
        "utf-8",
    )
    inputs = again(
        ready, tmp_path, movement=replace(ready.movement, visitor_manifest=manifest)
    )
    run_invented(inputs)
    assert (inputs.destination / "run_record.json").is_file()


@pytest.mark.parametrize(
    "name,value",
    [
        ("stocks", ("SYN",)),
        ("labour", ("SYN",)),
        ("home_zone", ("SYN",)),
        ("cell_weights", ("SYN",)),
        ("plant_cells", frozenset({0})),
        ("plants", ("SYN",)),
        ("protected_total", Decimal(0)),
        ("schedule_parts", ()),
    ],
)
def test_people_or_plants_handed_in_beside_the_feeds_are_refused(
    ready, tmp_path, name, value
):
    presence = replace(ready.movement.presence, **{name: value})
    movement = replace(ready.movement, presence=presence)
    inputs = again(ready, tmp_path, movement=movement)
    with pytest.raises(WorldRefusal) as refused:
        run_invented(inputs)
    assert refused.value.args == ("invented_movement_handed",)
    assert nothing_left(inputs)


def _refused(inputs, reason):
    with pytest.raises(WorldRefusal, match=rf"^{reason}$") as caught:
        run_invented(inputs)
    assert caught.value.__cause__ is None
    assert nothing_left(inputs)


def _patched_rows(monkeypatch, wanted, change):
    real = invented_movement._month_rows

    def planted(folder, table, month, field):
        found = real(folder, table, month, field)
        return change(found) if table == wanted else found

    monkeypatch.setattr(invented_movement, "_month_rows", planted)


def test_guard_movement_of_another_type(ready, tmp_path):
    _refused(again(ready, tmp_path, movement=object()), "invented_movement_month")


def test_guard_an_unexpected_fault_shows_nothing(ready, tmp_path, monkeypatch):
    def broken(_margins):
        raise RuntimeError("SYN value")

    monkeypatch.setattr(invented_movement, "people_table", broken)
    _refused(again(ready, tmp_path), "invented_movement_refused")


def test_guard_a_feed_report_that_does_not_pass(ready, tmp_path, monkeypatch):
    real = invented_movement.write_feed

    def failing(*args):
        return replace(real(*args), verdict="fail")

    monkeypatch.setattr(invented_movement, "write_feed", failing)
    _refused(again(ready, tmp_path), "invented_movement_feed")


def test_guard_a_frame_without_a_presence_cell(ready, tmp_path):
    presence = ready.movement.presence
    coarse = tuple(row for row in presence.frame if row.resolution == 7)
    assert coarse
    movement = replace(ready.movement, presence=replace(presence, frame=coarse))
    _refused(again(ready, tmp_path, movement=movement), "invented_movement_refused")


def test_guard_no_row_of_the_month(ready, tmp_path, monkeypatch):
    real = invented_run.evaluate_invented_movement

    def emptied(movement, root, titles, seed):
        path = root / FEEDS["residence.v1"] / "residence.csv"
        with path.open(newline="", encoding="utf-8") as handle:
            head, *held = csv.reader(handle)
        at = head.index("as_of_date")
        kept = [row for row in held if not row[at].startswith(MONTH)]
        assert 0 < len(kept) < len(held)
        path.chmod(0o600)
        with path.open("w", newline="", encoding="utf-8") as handle:
            csv.writer(handle).writerows([head, *kept])
        return real(movement, root, titles, seed)

    monkeypatch.setattr(invented_run, "evaluate_invented_movement", emptied)
    _refused(again(ready, tmp_path), "invented_movement_month")


@pytest.mark.parametrize(
    "change",
    [
        lambda found: (*found, found[0]),
        lambda found: (found[0] | {"person_id": ""}, *found[1:]),
        lambda found: (found[0] | {"residence_cell": ""}, *found[1:]),
        lambda found: (found[0] | {"residence_cell": "1"}, *found[1:]),
        lambda found: (found[0] | {"housing_class": "SYN other"}, *found[1:]),
    ],
    ids=["twice", "nobody", "no_cell", "outside", "housing"],
)
def test_guard_a_home_that_is_not_one_known_home(ready, tmp_path, monkeypatch, change):
    _patched_rows(monkeypatch, "residence", change)
    _refused(again(ready, tmp_path), "invented_movement_home")


def test_guard_one_title_for_two_occupations(ready, tmp_path, monkeypatch):
    real = invented_movement._people

    def doubled(movement, homes, jobs, companies, activities, titles, zones):
        title = next(iter(titles.values()))
        two = {**titles, "SYN other": title}
        return real(movement, homes, jobs, companies, activities, two, zones)

    monkeypatch.setattr(invented_movement, "_people", doubled)
    _refused(again(ready, tmp_path), "invented_movement_refused")


@pytest.mark.parametrize(
    ("wanted", "field", "value"),
    [
        ("employment_spell", "person_id", "SYN nobody"),
        ("employment_spell", "occupation_text", "SYN unknown"),
        ("establishment_activity", "activity_text", "SYN unknown"),
        ("establishment", "registered_cell", "1"),
    ],
    ids=["resident", "occupation", "section", "outside"],
)
def test_guard_a_worker_without_a_known_place(
    ready, tmp_path, monkeypatch, wanted, field, value
):
    def change(found):
        return tuple(row | {field: value} if row.get(field) else row for row in found)

    _patched_rows(monkeypatch, wanted, change)
    _refused(again(ready, tmp_path), "invented_movement_worker")


@pytest.mark.parametrize("side", [0, 1], ids=["homes", "jobs"])
def test_guard_cell_counts_of_one_side_changed(ready, tmp_path, monkeypatch, side):
    real = invented_movement._cell_counts

    def changed(homes, jobs, missing):
        found = list(real(homes, jobs, missing))
        first = found[side][0]
        found[side] = (replace(first, count=first.count + 1), *found[side][1:])
        return tuple(found)

    monkeypatch.setattr(invented_movement, "_cell_counts", changed)
    _refused(again(ready, tmp_path), "invented_movement_cells")


def test_guard_a_worker_lost_before_the_stock(ready, tmp_path, monkeypatch):
    real = invented_movement._workers

    def lost(*args):
        workers, homes, jobs, missing = real(*args)
        at = next(i for i, row in enumerate(workers) if row.job_cell is not None)
        return (*workers[:at], *workers[at + 1 :]), homes, jobs, missing

    monkeypatch.setattr(invented_movement, "_workers", lost)
    _refused(again(ready, tmp_path), "invented_movement_workers")


def test_guard_a_worker_lost_on_the_way_to_the_stock(ready, tmp_path, monkeypatch):
    real = invented_movement.count_workers

    def lost(workers, zones):
        return real(workers[1:], zones)

    monkeypatch.setattr(invented_movement, "count_workers", lost)
    _refused(again(ready, tmp_path), "invented_movement_workers")
