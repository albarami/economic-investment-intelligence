"""Hand-made aggregate fixtures. Counts are invented. No fetched value is stored."""

import calendar
import hashlib
import json
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory

from custodian.tests.visitor_fixtures import bound_month_shape

from eii_custodian.mobility import cube
from eii_custodian.mobility.events import SlotKey, relocate_counted
from eii_custodian.mobility.inputs import CheckedInputs
from eii_custodian.mobility.models import (
    AgeCount,
    BoundSeasons,
    BoundShapes,
    BuildMetadata,
    Calibration,
    CategoryLevel,
    CategoryWeight,
    CellWeight,
    EventNumbers,
    FrameCell,
    GenderCount,
    LabourPlacement,
    MobilityRefusal,
    NationalityCount,
    PresenceRequest,
    ShapeWeight,
    SourceChain,
    TravelCost,
    TripStart,
    ZoneStock,
)
from eii_custodian.mobility.trips import all_trips
from eii_custodian.mobility.visitors import (
    load_scorecard,
    read_summer_window,
    scorecard_row,
    season_factors,
)

ROOT = Path(__file__).resolve().parents[1]
RULES = ROOT / "src" / "eii_custodian" / "privacy" / "rules.toml"
GATE = ROOT / "src" / "eii_custodian" / "privacy" / "gate_record.json"
MANIFEST = ROOT / "worldgen" / "calibration_manifest.yaml"
SCORECARD = ROOT / "mobility" / "scorecard.yaml"
EVENTS = ROOT / "mobility" / "events.json"
CELL_A = 101
CELL_B = 102
CELL_C = 103
FLOW_A = 71
FLOW_B = 72
FLOW_C = 73
ZONE_A = "zone-alpha"
ZONE_B = "zone-beta"
ZONE_C = "zone-gamma"
PAIR_CELLS = ((CELL_A, FLOW_A), (CELL_B, FLOW_B))
SHARP_CELLS = (*PAIR_CELLS, (CELL_C, FLOW_C))
SHARP_EVENT_CELLS = {
    "national_day": [CELL_C, CELL_A],
    "match_day": [CELL_B, CELL_C, CELL_A],
    "ramadan_day": [CELL_B],
}
SHARP_ATTRACTION = (
    (CELL_B, "retail", "6.000000000000000000000000004"),
    (CELL_A, "retail", "6"),
    (CELL_B, "mosque", "5.000000000000000000000000004"),
    (CELL_C, "mosque", "7"),
    (CELL_B, "cafe", "1.000000000000000000000000006"),
)
GROUPS = ("group_alpha", "group_beta")
MUNICIPALITY = "muni-north"
ANCHOR_SOURCE = "invented_pop_muni_age_sex"


def every_trip(
    checked: CheckedInputs,
) -> tuple[dict[SlotKey, Decimal], list[TripStart], list[TripStart]]:
    """The presence and the free-time trips out of the placement, and every trip."""
    flows = cube._group_flows(checked)
    presence, outward, _ = cube._half_hours(checked, flows)
    _, steps = relocate_counted(checked, presence, flows)
    return presence, outward, all_trips(checked, flows, outward, steps)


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
    return tuple(bound_shapes(categories))


@cache
def bound_shapes(
    categories: tuple[str, ...],
    hours: tuple[int, ...] = (1,) * 24,
    days: tuple[tuple[tuple[str, str], tuple[int, ...]], ...] = (),
) -> BoundShapes:
    """One invented, verified cache per relative day, made once in this test run."""
    from custodian.tests.cache_admission_fixtures import busyness_cache

    from eii_custodian.mobility.cache_admission import (
        _admitted,
        bind_hourly_calibration,
    )

    with TemporaryDirectory(prefix="invented-hourly-") as folder:
        root = Path(folder)
        spec = busyness_cache(
            root, categories=categories, hours=dict(days) if days else hours
        )
        cache = _admitted(root / "cache", root / "repo", spec, None)
    return bind_hourly_calibration(cache, spec, "off", minimum_venues=3)


def with_shapes(
    request: PresenceRequest, rows: tuple[ShapeWeight, ...]
) -> PresenceRequest:
    """Put an admissible relative day through the same cache reader and pooling."""
    from dataclasses import replace

    categories = tuple(sorted({row.category for row in rows}))
    known = {(row.category, row.day_type, row.hour): row.weight for row in rows}
    days = tuple(
        (
            (category, source_day),
            tuple(
                int(known.get((category, day, hour), Decimal(1))) for hour in range(24)
            ),
        )
        for category in categories
        for day, source_day in (
            ("weekday", "monday"),
            ("friday", "friday"),
            ("saturday", "saturday"),
        )
    )
    binding = bound_shapes(categories, days=days)
    return replace(
        request,
        public_cache=binding.cache,
        calibration=replace(
            request.calibration, shapes=tuple(binding), shape_binding=binding
        ),
    )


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
        category_levels=tuple(
            CategoryLevel(category, Decimal(1)) for category in categories
        ),
        shape_binding=bound_shapes(categories),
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


def clear_commute(request: PresenceRequest, directory: Path) -> PresenceRequest:
    """The same request with invented windows, clear of every way to work and back.

    An employers' bus then runs when a car does. The rest of the file stays.
    """
    source = request.manifest_path.read_text(encoding="utf-8")
    for published, invented in (
        ("06:00 to 08:00", "09:00 to 10:00"),
        ("12:00 to 15:00", "11:00 to 12:00"),
        ("17:00 to 20:00", "20:00 to 21:00"),
    ):
        entry = '  value: "{}"\n  source_ids: ["S26"]'
        if source.count(entry.format(published)) != 1:
            raise RuntimeError("closed hours")
        source = source.replace(entry.format(published), entry.format(invented))
    manifest = directory / "clear.yaml"
    manifest.write_text(source, encoding="utf-8")
    return replace(
        request, manifest_path=manifest, visitor_seasons=bound_seasons(manifest)
    )


def bound_seasons(
    manifest: Path = MANIFEST,
    *,
    regular: Fraction = Fraction(1),
    summer: Fraction = Fraction(1),
) -> BoundSeasons:
    """Factors bound to ``manifest``, resolved the way the build resolves them.

    Each invented month share is its month's length times the month's
    season weight — a month wholly inside the manifest's summer window
    takes ``summer`` and every other month ``regular``. The default flat
    weights admit exactly (1, 1, 1).
    """
    card = load_scorecard(SCORECARD)
    year = scorecard_row(card, "F19").year
    if year is None:
        raise MobilityRefusal("missing_calibration")
    window = read_summer_window(manifest)
    weighted = tuple(
        Fraction(calendar.monthrange(year, month)[1])
        * (
            summer
            if window[0] <= (month, 1)
            and (month, calendar.monthrange(year, month)[1]) <= window[1]
            else regular
        )
        for month in range(1, 13)
    )
    days = sum(weighted, Fraction(0))
    if days <= 0:
        raise MobilityRefusal("missing_calibration")
    shares = tuple(item / days for item in weighted)
    return season_factors(
        bound_month_shape(shares, manifest), manifest, card
    ).decimal_factors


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
        visitor_seasons=bound_seasons(),
        public_cache=bound_shapes(
            tuple(sorted({category for _, category, _ in attraction}))
        ).cache,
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


def sharp_labour() -> tuple[LabourPlacement, ...]:
    """Five placements, four of one home zone, listed against the fixed order.

    Three share a home zone and an activity, and two share a pair of zones.
    """
    return (
        LabourPlacement(
            ZONE_B, ZONE_A, "outdoor_worker", Decimal("300.0000000000000000000000007")
        ),
        LabourPlacement(
            ZONE_A, ZONE_C, "shift_worker", Decimal("600.0000000000000000000000002")
        ),
        LabourPlacement(
            ZONE_A, ZONE_B, "shift_worker", Decimal("500.0000000000000000000000026")
        ),
        LabourPlacement(
            ZONE_A, ZONE_B, "outdoor_worker", Decimal("1900.000000000000000000000003")
        ),
        LabourPlacement(
            ZONE_A, ZONE_A, "shift_worker", Decimal("100.0000000000000000000000006")
        ),
    )


def sharp_request(directory: Path) -> PresenceRequest:
    """Three zones whose sums have an order. Every number is invented.

    The counts and weights are unequal decimals of many digits, so the same
    numbers added in another order give another last digit. The residents of
    the first zone stand at the edge of their panel draw: one order of its
    placements draws one device more than another. The placements, the
    categories of the second cell and the event cells are listed against the
    fixed order of the build.
    """
    path = directory / "events.json"
    write_events(path, SHARP_EVENT_CELLS)
    zones = (ZONE_A, ZONE_B, ZONE_C)
    return request_for(
        (
            stock(ZONE_A, "4000", "2001.73934", "2000", "4000", "4000"),
            stock(ZONE_B, "4000", "2000", "2000", "4000", "4000"),
            stock(ZONE_C, "4000", "2000", "2000", "4000", "4000"),
        ),
        tuple(
            frame_cell(cell, flow, zone)
            for (cell, flow), zone in zip(SHARP_CELLS, zones, strict=True)
        ),
        zones,
        SHARP_ATTRACTION,
        events_path=path,
        labour=sharp_labour(),
    )


def feed_support(
    directory: Path, cells: tuple[tuple[int, int], ...] = PAIR_CELLS
) -> tuple[Path, Path, Path]:
    """Invented cell catalogue and empty register files for a feed check."""
    import csv

    catalogue = directory / "cells.csv"
    with catalogue.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["cell", "resolution", "in_greater_doha"]
        )
        writer.writeheader()
        for cell, flow in cells:
            writer.writerow(
                {"cell": str(cell), "resolution": "9", "in_greater_doha": "true"}
            )
            writer.writerow(
                {"cell": str(flow), "resolution": "7", "in_greater_doha": "false"}
            )
    main = directory / "main.csv"
    centre = directory / "centre.csv"
    for path in (main, centre):
        path.write_text("registration_number\n", encoding="utf-8")
    return catalogue, main, centre


def sharp_support(directory: Path) -> tuple[Path, Path, Path]:
    """The feed support of the sharp world: its third cell stands in the catalogue."""
    return feed_support(directory, SHARP_CELLS)
