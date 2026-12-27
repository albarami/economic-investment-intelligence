"""Hand-made aggregate fixtures. Counts are invented. No fetched value is stored."""

import hashlib
import json
from decimal import Decimal
from pathlib import Path

from eii_custodian.mobility.models import (
    AgeCount,
    BuildMetadata,
    Calibration,
    CategoryWeight,
    CellWeight,
    EventNumbers,
    FrameCell,
    GenderCount,
    LabourPlacement,
    NationalityCount,
    PresenceRequest,
    ShapeWeight,
    SourceChain,
    TravelCost,
    ZoneStock,
)

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "src" / "eii_custodian" / "privacy" / "rules.toml"
GATE = ROOT / "src" / "eii_custodian" / "privacy" / "gate_record.json"
MANIFEST = ROOT / "worldgen" / "calibration_manifest.yaml"
EVENTS = ROOT / "mobility" / "events.json"
CELL_A = 101
CELL_B = 102
FLOW_A = 71
FLOW_B = 72
ZONE_A = "zone-alpha"
ZONE_B = "zone-beta"
GROUPS = ("group_alpha", "group_beta")
MUNICIPALITY = "muni-north"
ANCHOR_SOURCE = "invented_pop_muni_age_sex"


def gate_record() -> dict[str, object]:
    """The committed slice S1 gate record."""
    loaded = json.loads(GATE.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise RuntimeError("gate record")
    return {str(key): value for key, value in loaded.items()}


def metadata() -> BuildMetadata:
    """Fixed bundle metadata. Nothing is read from the clock."""
    return BuildMetadata(
        seed="fixture-seed",
        produced_at="2026-02-01T00:00:00Z",
        reference_period="2026-01",
        observation_start="2026-01-01",
        observation_end="2026-01-31",
    )


def chain(
    age_rows: tuple[AgeCount, ...] | None = None,
    gender_rows: tuple[GenderCount, ...] | None = None,
) -> SourceChain:
    """A visibly invented source chain whose hash is the payload's own hash."""
    ages_now = ages() if age_rows is None else age_rows
    genders_now = genders() if gender_rows is None else gender_rows
    document = {
        "ages": [
            {
                "count": format(row.count, "f"),
                "label": row.label,
                "municipality": row.municipality,
            }
            for row in ages_now
        ],
        "genders": [
            {
                "count": format(row.count, "f"),
                "label": row.label,
                "municipality": row.municipality,
            }
            for row in genders_now
        ],
    }
    payload = json.dumps(document, sort_keys=True).encode("utf-8")
    return SourceChain(
        publisher="Fixture Publisher",
        dataset="invented-age-sex",
        licence="fixture",
        retrieval_date="2026-01-15",
        sha256=hashlib.sha256(payload).hexdigest(),
        basis="fixture",
        payload=payload,
        source_id=ANCHOR_SOURCE,
    )


def ages() -> tuple[AgeCount, ...]:
    """Invented age counts. Bands below 15 fold into other."""
    return (
        AgeCount("0-4", Decimal("10")),
        AgeCount("5-9", Decimal("10")),
        AgeCount("15-24", Decimal("20")),
        AgeCount("25-34", Decimal("20")),
        AgeCount("35-44", Decimal("10")),
        AgeCount("45-54", Decimal("10")),
        AgeCount("55-64", Decimal("10")),
        AgeCount("65+", Decimal("10")),
    )


def genders() -> tuple[GenderCount, ...]:
    return (GenderCount("male", Decimal("60")), GenderCount("female", Decimal("40")))


def frame_cell(
    cell: int, flow: int, zone: str, municipality: str = MUNICIPALITY
) -> FrameCell:
    return FrameCell(
        cell=cell,
        flow_cell=flow,
        zone=zone,
        resolution=9,
        municipality=municipality,
    )


def cell_weights(frame: tuple[FrameCell, ...]) -> tuple[CellWeight, ...]:
    """One weight on each presence cell for residence, workplace and lodging."""
    rows: list[CellWeight] = []
    for cell in frame:
        if cell.resolution == 7:
            continue
        for kind in ("residence", "workplace", "lodging"):
            rows.append(CellWeight(cell.zone, cell.cell, kind, Decimal("1")))
    return tuple(rows)


def write_events(path: Path, cells: dict[str, list[int]]) -> None:
    """A temporary event file. The committed file stores no cell."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "national_day": {
                    "base_day_type": "friday",
                    "cells": cells["national_day"],
                },
                "match_day": {"base_day_type": "weekday", "cells": cells["match_day"]},
                "ramadan_day": {
                    "base_day_type": "weekday",
                    "cells": cells["ramadan_day"],
                },
            }
        ),
        encoding="utf-8",
    )


def stock(
    zone: str,
    office: str,
    resting: str,
    students: str,
    visitors: str,
    jobs: str,
) -> ZoneStock:
    return ZoneStock(
        zone=zone,
        family_office=Decimal(office),
        family_shift=Decimal(0),
        family_outdoor=Decimal(0),
        family_not_working=Decimal(resting),
        family_student=Decimal(students),
        labour_outdoor_home=Decimal(0),
        visitors=Decimal(visitors),
        jobs_office=Decimal(jobs),
        jobs_shift=Decimal(0),
        jobs_outdoor=Decimal(0),
    )


def costs(zones: tuple[str, ...]) -> tuple[TravelCost, ...]:
    rows: list[TravelCost] = []
    for origin in zones:
        for destination in zones:
            minutes = Decimal(0) if origin == destination else Decimal(30)
            rows.append(TravelCost(origin, destination, minutes))
    return tuple(rows)


def shapes(categories: tuple[str, ...]) -> tuple[ShapeWeight, ...]:
    rows: list[ShapeWeight] = []
    for category in categories:
        for day in ("weekday", "friday", "saturday"):
            for hour in range(24):
                rows.append(ShapeWeight(category, day, hour, Decimal(1)))
    return tuple(rows)


def calibration(
    cells: tuple[tuple[int, str, str], ...],
    *,
    penetration: str = "0.10",
    proxy: str = "0.80",
    absence: str = "0.10",
) -> Calibration:
    """Caller-supplied parameters. The slice S1 gaps stay empty."""
    attraction = tuple(
        CategoryWeight(cell, category, Decimal(weight))
        for cell, category, weight in cells
    )
    categories = tuple(sorted({category for _, category, _ in cells}))
    return Calibration(
        trip_rate_office=Decimal("1.5"),
        trip_rate_shift=Decimal("1.2"),
        trip_rate_outdoor=Decimal("1.0"),
        trip_rate_resident=Decimal("2.2"),
        trip_rate_student=Decimal("1.6"),
        trip_rate_visitor=Decimal("2.8"),
        friday_factor=Decimal("1.2"),
        saturday_factor=Decimal("1.1"),
        attraction=attraction,
        work_beta=Decimal("0.08"),
        discretionary_beta=Decimal("0.12"),
        panel_penetration=Decimal(penetration),
        expansion_cap=Decimal("50"),
        summer_resident_absence=Decimal(absence),
        summer_discretionary_proxy=Decimal(proxy),
        ramadan_evening_factor=Decimal("1.3"),
        split_shift_share=Decimal("0"),
        national_day_trip_factor=Decimal("1.5"),
        shapes=shapes(categories),
    )


def events() -> dict[str, EventNumbers]:
    return {
        "national_day": EventNumbers(
            attendance=Decimal("100"),
            start_slot=40,
            end_slot=44,
            arrival_slots=2,
            departure_slots=2,
        ),
        "match_day": EventNumbers(
            attendance=Decimal("80"),
            start_slot=36,
            end_slot=42,
            arrival_slots=2,
            departure_slots=2,
        ),
    }


def nationality(zones: tuple[str, ...]) -> tuple[NationalityCount, ...]:
    rows: list[NationalityCount] = []
    for zone in zones:
        rows.append(NationalityCount(zone, "group_alpha", Decimal("60")))
        rows.append(NationalityCount(zone, "group_beta", Decimal("40")))
    return tuple(rows)


def request_for(
    stocks: tuple[ZoneStock, ...],
    frame: tuple[FrameCell, ...],
    zones: tuple[str, ...],
    attraction: tuple[tuple[int, str, str], ...],
    *,
    events_path: Path,
    labour: tuple[LabourPlacement, ...] = (),
    plants: tuple[object, ...] = (),
    plant_cells: frozenset[int] = frozenset(),
    protected_total: Decimal | None = None,
    penetration: str = "0.10",
    schedule_parts: tuple[Decimal, ...] | None = None,
    arrivals: SourceChain | None = None,
) -> PresenceRequest:
    from eii_custodian.mobility.models import PlantedRecord

    planted = tuple(row for row in plants if isinstance(row, PlantedRecord))
    return PresenceRequest(
        rules_path=RULES,
        gate_record=gate_record(),
        manifest_path=MANIFEST,
        events_path=events_path,
        frame=frame,
        stocks=stocks,
        labour=labour,
        costs=costs(zones),
        calibration=calibration(attraction, penetration=penetration),
        nationality=nationality(zones),
        age_chain=chain(),
        events=events(),
        metadata=metadata(),
        cell_weights=cell_weights(frame),
        nationality_groups=GROUPS,
        arrivals_chain=arrivals,
        plant_cells=plant_cells,
        plants=planted,
        protected_total=protected_total,
        schedule_parts=schedule_parts,
    )


def one_zone_request(directory: Path) -> PresenceRequest:
    """One zone, so gravity cannot leak and panel devices stay exact."""
    path = directory / "events.json"
    write_events(
        path,
        {
            "national_day": [CELL_A],
            "match_day": [CELL_A],
            "ramadan_day": [CELL_A],
        },
    )
    return request_for(
        (stock(ZONE_A, "250", "125", "125", "250", "250"),),
        (frame_cell(CELL_A, FLOW_A, ZONE_A),),
        (ZONE_A,),
        ((CELL_A, "retail", "6"), (CELL_A, "mosque", "7")),
        events_path=path,
    )


def two_zone_request(directory: Path) -> PresenceRequest:
    """Two zones and an outdoor placement. Event cells live in the test file."""
    path = directory / "events.json"
    write_events(
        path,
        {
            "national_day": [CELL_B],
            "match_day": [CELL_B],
            "ramadan_day": [CELL_B],
        },
    )
    return request_for(
        (
            stock(ZONE_A, "4000", "2000", "2000", "4000", "4000"),
            stock(ZONE_B, "4000", "2000", "2000", "4000", "4000"),
        ),
        (
            frame_cell(CELL_A, FLOW_A, ZONE_A),
            frame_cell(CELL_B, FLOW_B, ZONE_B),
        ),
        (ZONE_A, ZONE_B),
        ((CELL_A, "retail", "6"), (CELL_B, "mosque", "7")),
        events_path=path,
        labour=(LabourPlacement(ZONE_A, ZONE_B, "outdoor_worker", Decimal("4000")),),
    )


def feed_support(directory: Path) -> tuple[Path, Path, Path]:
    """Invented cell catalogue and empty register files for a feed check."""
    import csv

    catalogue = directory / "cells.csv"
    with catalogue.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["cell", "resolution", "in_greater_doha"]
        )
        writer.writeheader()
        writer.writerow(
            {"cell": str(CELL_A), "resolution": "9", "in_greater_doha": "true"}
        )
        writer.writerow(
            {"cell": str(FLOW_A), "resolution": "7", "in_greater_doha": "false"}
        )
        writer.writerow(
            {"cell": str(CELL_B), "resolution": "9", "in_greater_doha": "true"}
        )
        writer.writerow(
            {"cell": str(FLOW_B), "resolution": "7", "in_greater_doha": "false"}
        )
    main = directory / "main.csv"
    centre = directory / "centre.csv"
    for path in (main, centre):
        path.write_text("registration_number\n", encoding="utf-8")
    return catalogue, main, centre
