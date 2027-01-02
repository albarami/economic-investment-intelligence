"""Admit frame, rules, anchors and aggregates before any simulated row is read."""

import hashlib
import re
from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, fields
from decimal import Context, Decimal, InvalidOperation, getcontext
from fractions import Fraction
from pathlib import Path
from typing import cast

from eii_custodian.conformance.constants import AGE_BANDS as CONTRACT_AGE_BANDS
from eii_custodian.conformance.nationality import resolve_nationality_groups
from eii_custodian.mobility.dated import EMPTY_EVENTS, BoundEvents, check_bound_events
from eii_custodian.mobility.door import (
    file_path,
    number,
    once,
    read_json,
    read_text,
    read_yaml,
    text,
    typed_mapping,
    typed_rows,
    whole,
)
from eii_custodian.mobility.models import (
    CELL_KINDS,
    EXACT,
    EXEMPT_CATEGORIES,
    GENDER_VALUES,
    HALF_HOURS,
    HOME_KINDS,
    HOURS,
    NON_EXEMPT_CATEGORIES,
    ORDINARY_DAYS,
    S1_UNWRITTEN,
    SEASONS,
    SLOT_MINUTES,
    WORKER_ACTIVITIES,
    AgeCount,
    ArrivalsAnchor,
    BoundSeasons,
    BuildMetadata,
    BusynessRow,
    CacheEntry,
    Calibration,
    CategoryLevel,
    CategoryWeight,
    CellWeight,
    EventNumbers,
    FrameCell,
    GenderCount,
    HomeZoneCount,
    LabourPlacement,
    MobilityRefusal,
    NationalityCount,
    PlantedRecord,
    PresenceRequest,
    Schedule,
    SeasonalProfiles,
    SeasonFactor,
    ShapeWeight,
    SourceChain,
    TravelCost,
    VenueGroupLink,
    WeatherConstants,
    WeatherInput,
    ZoneStock,
)
from eii_custodian.privacy.rules_config import (
    RulesRefusal,
    compare_gate_records,
    compute_gate_record,
    load_rules,
)

SPLIT_KEY = "mob.split_nationality_from_simulated"
SPLIT_VALUE = "simulated_people"
ANCHOR_ROLE = "mob.split_anchor.population_age_sex"
ARRIVALS_ROLE = "mob.split_anchor.visitor_arrivals"
ANCHOR_SOURCE_IDS = frozenset({"pop_muni_age_sex", "invented_pop_muni_age_sex"})
ARRIVALS_SOURCE_ID = "visitors_markets"
INVENTED_ARRIVALS_ID = "invented_visitors_markets"
# The source holds a fourth file, which counts the guests of hotels and anchors nothing.
ARRIVALS_DATASETS = frozenset(
    {
        "visitor-arrivals-by-mode-of-entry",
        "visitor-arrivals-by-region",
        "visitor-arrivals-trends-by-mode-of-transport-air-land-sea",
    }
)
PRESENCE_RESOLUTIONS = frozenset({8, 9})
FLOW_RESOLUTION = 7
EVENT_DAYS = ("national_day", "match_day", "ramadan_day")
NUMBERED_EVENT_DAYS = frozenset({"national_day", "match_day"})
EVENT_ENTRY_KEYS = frozenset({"base_day_type", "cells"})
SCHEDULE_FIELDS = (
    ("sched.block_morning_start", "morning_start"),
    ("sched.block_afternoon_start", "afternoon_start"),
    ("sched.block_evening_start", "evening_start"),
    ("sched.block_late_start", "late_start"),
    ("sched.school_day_start", "school_start"),
    ("sched.school_day_end", "school_end"),
    ("sched.friday_prayer_start", "friday_prayer_start"),
    ("sched.friday_closure_minutes", "friday_closure_minutes"),
)
ANCHOR_ROW_KEYS = frozenset({"label", "municipality", "count"})
AGE_LABEL = re.compile(r"([0-9]{1,3})(?:-([0-9]{1,3})|\+)")
CLOCK = re.compile(r"([0-9]{1,2}):([0-9]{2})")
HOUR_MINUTES = 2 * SLOT_MINUTES
DAY_MINUTES = HOURS * HOUR_MINUTES
AGGREGATE_FIELDS = frozenset(
    item.name
    for cls in (
        ZoneStock,
        LabourPlacement,
        NationalityCount,
        AgeCount,
        GenderCount,
        FrameCell,
        CellWeight,
        TravelCost,
        CategoryWeight,
        CategoryLevel,
        ShapeWeight,
    )
    for item in fields(cls)
)


@dataclass(frozen=True)
class CheckedGate:
    """Rules admitted before simulated rows. Movement bases are unchanged."""

    rules_version_id: str
    export_parameter_set: str
    movement_base_a: str
    movement_base_b: str
    admitted: bool


@dataclass(frozen=True)
class GroupFlow:
    """One aggregate home-to-job flow. ``family`` takes the summer absence.

    ``home_bound`` marks people of the sector other: no job and no work trip.
    """

    activity: str
    home_zone: str
    job_zone: str
    count: Decimal
    family: bool
    home_bound: bool = False


@dataclass(frozen=True)
class CheckedInputs:
    """Everything ``build_presence`` may read after the gate has passed."""

    gate: CheckedGate
    calibration: Calibration
    stocks: tuple[ZoneStock, ...]
    labour: tuple[LabourPlacement, ...]
    costs: dict[tuple[str, str], Decimal]
    attraction: dict[int, tuple[tuple[str, Decimal], ...]]
    shapes: dict[tuple[str, str, int], Decimal]
    weather_shapes: dict[tuple[str, str, int], Fraction]
    weather_status: str
    trip_rates: dict[str, Decimal]
    profiles: tuple[tuple[str, str], ...]
    event_numbers: dict[str, EventNumbers]
    event_cells: dict[str, tuple[int, ...]]
    event_base: dict[str, str]
    ages: tuple[AgeCount, ...]
    genders: tuple[GenderCount, ...]
    nationality: tuple[NationalityCount, ...]
    seed: str
    split_rule: str
    plant_cells: frozenset[int]
    schedule: Schedule
    visitor_seasons: dict[str, Decimal]
    dated_events: BoundEvents = EMPTY_EVENTS
    cell_weights: tuple[CellWeight, ...] = ()
    home_zone: tuple[HomeZoneCount, ...] = ()
    _frame: tuple[FrameCell, ...] = ()

    def schedule_day(self, day: str) -> str:
        """Event days take the schedule of their base day."""
        return self.event_base.get(day, day)

    def spread(
        self, zone: str, kind: str, count: Decimal, *, context: Context | None = None
    ) -> tuple[tuple[int, Decimal], ...]:
        """Spread one zone's people of one kind over its cells. The parts sum to ``count``."""
        if count == 0:
            return ()
        matched = sorted(
            (
                row
                for row in self.cell_weights
                if row.zone == zone and row.kind == kind and row.weight > 0
            ),
            key=lambda row: row.cell,
        )
        if not matched:
            raise MobilityRefusal("missing_cell_weight")
        items = tuple((row.cell, row.weight) for row in matched)
        total = sum((row.weight for row in matched), Decimal(0))
        return tuple(cell_shares(items, total, count, context or getcontext()))

    def frame_cells(self) -> frozenset[int]:
        """Every cell of the admitted frame."""
        return frozenset(cell.cell for cell in self._frame)

    def flow_of(self, zone: str) -> int:
        """The one resolution-7 cell that receives the zone's trips."""
        cells = {
            cell.flow_cell
            for cell in self._frame
            if cell.zone == zone and cell.resolution in PRESENCE_RESOLUTIONS
        }
        if len(cells) != 1:
            raise MobilityRefusal("outside_frame")
        return next(iter(cells))

    def zone_of(self, cell: int) -> str:
        for item in self._frame:
            if item.cell == cell:
                return item.zone
        raise MobilityRefusal("outside_frame")

    def municipality_of(self, cell: int) -> str:
        """Municipality of one presence cell. The anchor stays on that geography."""
        for item in self._frame:
            if item.cell == cell and item.resolution in PRESENCE_RESOLUTIONS:
                return item.municipality
        raise MobilityRefusal("anchor_municipality_missing")

    def flow_municipality(self, flow_cell: int) -> str:
        """Municipality of the presence cells that share one flow cell."""
        codes = {
            cell.municipality
            for cell in self._frame
            if cell.resolution in PRESENCE_RESOLUTIONS and cell.flow_cell == flow_cell
        }
        if len(codes) != 1:
            raise MobilityRefusal("anchor_municipality_missing")
        return next(iter(codes))


def cell_shares(
    items: tuple[tuple[int, Decimal | Fraction], ...],
    total: Decimal | Fraction,
    count: Decimal,
    context: Context,
) -> Iterator[tuple[int, Decimal]]:
    """Spread people over ordered cells, keeping the final remainder.

    A scaled visitor count can have more digits than a rounded ratio.
    Only give its remainder to a cell with weight, and never allocate
    more than the stock left by the preceding cells.
    """
    if context.prec >= EXACT.prec:
        items = tuple(item for item in items if item[1] > 0)
    placed = Decimal(0)
    for index, (cell, weight) in enumerate(items):
        if index == len(items) - 1:
            share = context.subtract(count, placed)
        else:
            if isinstance(weight, Fraction):
                from eii_custodian.mobility.visitors import fraction_to_decimal

                # Weather shapes remain exact until the final person share.
                share = fraction_to_decimal(Fraction(count) * weight / Fraction(total))
            else:
                share = count * weight / cast("Decimal", total)
            if context.prec >= EXACT.prec:
                share = min(share, context.subtract(count, placed))
            placed = context.add(placed, share)
        yield cell, share


def group_count(inputs: CheckedInputs, flow: GroupFlow, season: str) -> Decimal:
    """People in one profile. Family flows take the summer resident absence."""
    count = flow.count
    if flow.activity == "visitor":
        count = EXACT.multiply(count, inputs.visitor_seasons[season])
    elif flow.family and season == "summer":
        count = count * (1 - inputs.calibration.summer_resident_absence)
    return count


def home_zone_flow(row: HomeZoneCount) -> GroupFlow:
    """People of the sector other as office workers whose only zone is home."""
    return GroupFlow(
        "office_worker",
        row.home_zone,
        row.home_zone,
        Decimal(row.people),
        HOME_KINDS[row.housing],
        home_bound=True,
    )


def admit_gate(rules_path: Path, record: Mapping[str, object]) -> CheckedGate:
    """Load the slice S1 rules and refuse a missing, late or altered gate."""
    if not file_path(rules_path).is_file():
        raise MobilityRefusal("rules_missing")
    committed = {text(name): value for name, value in typed_mapping(record).items()}
    checked = None
    try:
        found = load_rules(rules_path)
        compare_gate_records(committed, compute_gate_record(rules_path))
        checked = found
    except (RulesRefusal, ValueError, RecursionError):
        # The reader names the field, and tomllib fails on a number too long.
        pass
    if checked is None:
        raise MobilityRefusal("gate_altered") from None
    return CheckedGate(
        rules_version_id=checked.rules_version_id,
        export_parameter_set=checked.export_parameter_set,
        movement_base_a=checked.movement_base_a,
        movement_base_b=checked.movement_base_b,
        admitted=True,
    )


def read_simulated_rows(
    gate: CheckedGate | None, rows: tuple[object, ...]
) -> tuple[object, ...]:
    """Refuse simulated rows that arrive before the gate is admitted."""
    if gate is None or not gate.admitted:
        raise MobilityRefusal("rules_late")
    return rows


def _document_after_guard(path: Path, blocked: frozenset[str] = S1_UNWRITTEN) -> object:
    """Refuse a manifest that writes a blocked key or an event key."""
    document = _yaml_document(path)
    for key, _value in _entries(document):
        if key in blocked or key.startswith("event."):
            raise MobilityRefusal("s1_value_written")
    return document


def load_split_rule(path: Path) -> str:
    """Read the nationality-split choice. A slice S1 key or an event key is refused."""
    document = _yaml_document(path)
    for key, _value in _entries(document):
        if key in S1_UNWRITTEN or key.startswith("event."):
            raise MobilityRefusal("s1_value_written")
    found = _lookup(document, SPLIT_KEY)
    if not isinstance(found, Mapping):
        raise MobilityRefusal("missing_calibration")
    value = found.get("value")
    if value != SPLIT_VALUE:
        raise MobilityRefusal("missing_calibration")
    return SPLIT_VALUE


def _visitor_seasons(
    factors: tuple[SeasonFactor, ...], manifest: Path
) -> dict[str, Decimal]:
    """Exactly regular, summer and ramadan, each once, each factor non-negative.

    Bind the payload, admitted manifest and month shares to their digests.
    Recompute the factors for the carried year and the manifest's window.
    """
    from eii_custodian.mobility.visitors import (
        _factor_pair,
        _file_sha,
        _partition,
        fraction_to_decimal,
        read_summer_window,
        share_digest,
    )

    if (
        type(factors) is not BoundSeasons
        or type(factors.digests) is not tuple
        or len(factors.digests) != 3
        or factors.digests[1] != _file_sha(manifest)
    ):
        raise MobilityRefusal("source_hash")
    found: dict[str, Decimal] = {}
    for item in factors:
        if type(item) is not SeasonFactor:
            raise MobilityRefusal("person_row")
        if type(item.season) is not str or item.season not in SEASONS:
            raise MobilityRefusal("unknown_enum")
        if item.season in found:
            raise MobilityRefusal("missing_calibration")
        if type(item.factor) is not Decimal or not item.factor.is_finite():
            raise MobilityRefusal("invalid_factor")
        if item.factor < 0:
            raise MobilityRefusal("invalid_factor")
        found[item.season] = item.factor
    if found.keys() != set(SEASONS):
        raise MobilityRefusal("missing_calibration")
    shares = _partition(factors.shares if type(factors.shares) is tuple else ())
    if (
        type(factors.payload) is not bytes
        or factors.digests[0] != hashlib.sha256(factors.payload).hexdigest()
    ):
        raise MobilityRefusal("source_hash")
    if factors.digests[2] != share_digest(shares):
        raise MobilityRefusal("source_hash")
    if type(factors.year) is not int:
        raise MobilityRefusal("missing_calibration")
    regular, summer = _factor_pair(shares, read_summer_window(manifest), factors.year)
    expected = {
        season: fraction_to_decimal(value)
        for season, value in (
            ("regular", regular),
            ("summer", summer),
            ("ramadan", regular),
        )
    }
    if found != expected:
        raise MobilityRefusal("source_hash")
    return found


def load_schedule(path: Path) -> Schedule:
    """Read the published schedule clocks. Each value is the manifest entry's own."""
    return _schedule(_yaml_document(path))


def _schedule(document: object) -> Schedule:
    from eii_custodian.mobility.published_rules import cube_hours, doha_windows

    found: dict[str, int] = {}
    for key, field in SCHEDULE_FIELDS:
        entry = _lookup(document, key)
        if not isinstance(entry, dict) or "value" not in entry:
            raise MobilityRefusal("missing_calibration")
        found[field] = _clock_minutes(entry["value"])
    if not (
        found["morning_start"]
        < found["afternoon_start"]
        < found["evening_start"]
        < found["late_start"]
        and found["school_start"] < found["school_end"]
        and 0 < found["friday_closure_minutes"]
    ):
        raise MobilityRefusal("missing_calibration")
    ban_start, ban_end, ramadan_minutes = cube_hours(document)
    return Schedule(
        morning_start=found["morning_start"],
        afternoon_start=found["afternoon_start"],
        evening_start=found["evening_start"],
        late_start=found["late_start"],
        school_start=found["school_start"],
        school_end=found["school_end"],
        friday_prayer_start=found["friday_prayer_start"],
        friday_closure_minutes=found["friday_closure_minutes"],
        outdoor_ban_start=ban_start,
        outdoor_ban_end=ban_end,
        ramadan_work_minutes=ramadan_minutes,
        large_vehicle_windows=doha_windows(document),
    )


def admit_anchor(
    role: str, chain: SourceChain | None
) -> tuple[tuple[AgeCount, ...], tuple[GenderCount, ...]]:
    """Admit only the population age and sex anchor. Counts come from its payload."""
    if role == ARRIVALS_ROLE:
        raise MobilityRefusal("arrivals_not_a_stock")
    if role != ANCHOR_ROLE:
        raise MobilityRefusal("non_anchor_sex_split")
    if chain is None:
        raise MobilityRefusal("missing_basis")
    _chain_types(chain)
    if chain.basis.strip() == "" or chain.sha256.strip() == "":
        raise MobilityRefusal("missing_basis")
    if (
        chain.publisher.strip() == ""
        or chain.dataset.strip() == ""
        or chain.licence.strip() == ""
        or chain.retrieval_date.strip() == ""
    ):
        raise MobilityRefusal("missing_provenance")
    if chain.source_id not in ANCHOR_SOURCE_IDS:
        raise MobilityRefusal("non_anchor_sex_split")
    digest = hashlib.sha256(chain.payload).hexdigest()
    if digest != chain.sha256:
        raise MobilityRefusal("lineage_altered")
    return parse_anchor_payload(chain.payload)


def _chain_types(chain: object) -> None:
    """The chain is exactly its type. A missing word of it has a code of its own."""
    if type(chain) is not SourceChain:
        raise MobilityRefusal("person_row")
    for item in fields(chain):
        if type(getattr(chain, item.name)) is not item.type:
            raise MobilityRefusal("missing_provenance")


def parse_anchor_payload(
    payload: bytes,
) -> tuple[tuple[AgeCount, ...], tuple[GenderCount, ...]]:
    """One parser of the hashed age and gender bytes."""
    try:
        source = payload.decode("utf-8")
    except UnicodeError:
        source = ""
    document = read_json(source, "lineage_altered")
    if not isinstance(document, dict):
        raise MobilityRefusal("lineage_altered")
    ages = tuple(_anchor_row(item, AgeCount) for item in _anchor_list(document, "ages"))
    genders = tuple(
        _anchor_row(item, GenderCount) for item in _anchor_list(document, "genders")
    )
    if not ages or not genders:
        raise MobilityRefusal("missing_calibration")
    return ages, genders


def admit_plants(plants: tuple[PlantedRecord, ...]) -> None:
    """Refuse a person row, and any planted field outside the aggregate names."""
    if type(plants) is not tuple:
        raise MobilityRefusal("input_shape")
    for plant in plants:
        if type(plant) is not PlantedRecord:
            raise MobilityRefusal("person_row")
        if type(plant.kind) is not str or type(plant.sector) is not str:
            raise MobilityRefusal("unknown_enum")
        if type(plant.fields) is not tuple or any(
            type(name) is not str for name in plant.fields
        ):
            raise MobilityRefusal("joining_key")
        if plant.kind == "employment" and plant.sector == "government":
            raise MobilityRefusal("government_sector_worker")
        if plant.kind == "employment" and plant.sector == "other":
            raise MobilityRefusal("sector_other_employment")
        if plant.kind == "person":
            raise MobilityRefusal("person_row")
        if any(name not in AGGREGATE_FIELDS for name in plant.fields):
            raise MobilityRefusal("joining_key")
        if plant.kind not in {"", "employment", "person", "record"}:
            raise MobilityRefusal("unknown_enum")


def load_events(path: Path) -> tuple[dict[str, str], dict[str, tuple[int, ...]]]:
    """Read area-only event cells. Any other key is a venue attribute."""
    if not file_path(path).is_file():
        raise MobilityRefusal("missing_calibration")
    document = read_json(read_text(path), "input_unparsable")
    if not isinstance(document, dict):
        raise MobilityRefusal("unknown_enum")
    if set(document) - set(EVENT_DAYS):
        raise MobilityRefusal("venue_attribute")
    bases: dict[str, str] = {}
    cells: dict[str, tuple[int, ...]] = {}
    for day in EVENT_DAYS:
        entry = document.get(day)
        if not isinstance(entry, dict):
            raise MobilityRefusal("missing_calibration")
        if set(entry) - EVENT_ENTRY_KEYS:
            raise MobilityRefusal("venue_attribute")
        base = entry.get("base_day_type")
        if type(base) is not str or base not in ORDINARY_DAYS:
            raise MobilityRefusal("unknown_enum")
        raw_cells = entry.get("cells", [])
        if not isinstance(raw_cells, list) or any(
            isinstance(cell, bool) or not isinstance(cell, int) for cell in raw_cells
        ):
            raise MobilityRefusal("unknown_enum")
        if len(raw_cells) == 0:
            raise MobilityRefusal("event_cell_missing")
        once(tuple(raw_cells))
        bases[day] = base
        cells[day] = tuple(raw_cells)
    return bases, cells


def admit_inputs(request: object) -> CheckedInputs:
    """Check the gate, then the aggregates. A protected total is refused."""
    if type(request) is not PresenceRequest:
        raise MobilityRefusal("person_row")
    if request.protected_total is not None:
        raise MobilityRefusal("protected_total")
    gate = admit_gate(request.rules_path, request.gate_record)
    read_simulated_rows(gate, request.stocks)
    if request.schedule_parts is not None:
        from eii_custodian.mobility.cube import require_probability

        require_probability(request.schedule_parts)
    _types(request)
    _once(request)
    split_rule = load_split_rule(request.manifest_path)
    schedule = load_schedule(request.manifest_path)
    from eii_custodian.mobility.presence_settings import read_age_bands

    if read_age_bands(request.manifest_path) != tuple(
        name for _lo, _hi, name in contract_age_bands()
    ):
        raise MobilityRefusal("missing_calibration")
    ages, genders = admit_anchor(ANCHOR_ROLE, request.age_chain)
    fold_age(ages)
    fold_gender(genders)
    if request.arrivals_chain is not None:
        admit_anchor(ARRIVALS_ROLE, request.arrivals_chain)
    admit_plants(request.plants)
    _nationality(request.nationality, request.stocks, request.nationality_groups)
    bases, event_cells = load_events(request.events_path)
    _frame(request.frame, event_cells, request.plant_cells)
    _cell_weights(request.cell_weights, request.frame)
    _anchor_covers(request.frame, ages, genders)
    _margins(request.stocks, request.labour, request.frame)
    home_zone = _home_zone(request.home_zone, request.stocks)
    shapes = _shapes(request.calibration)
    from eii_custodian.mobility.cache_admission import require_hourly_binding

    binding = require_hourly_binding(request)
    from eii_custodian.mobility.cube import _weather_shapes

    weather_shapes = _weather_shapes(binding)
    attraction = _attraction(request.calibration, request.frame)
    _category_levels(request.calibration)
    costs = _costs(request.costs, request.stocks, request.frame, event_cells)
    _event_numbers(request.events)
    return CheckedInputs(
        gate=gate,
        calibration=request.calibration,
        stocks=request.stocks,
        labour=request.labour,
        costs=costs,
        attraction=attraction,
        shapes=shapes,
        weather_shapes=weather_shapes,
        weather_status=binding.weather_status,
        trip_rates=_rates(request.calibration),
        profiles=(
            ("weekday", "regular"),
            ("weekday", "summer"),
            ("friday", "regular"),
            ("friday", "summer"),
            ("saturday", "regular"),
            ("saturday", "summer"),
            ("weekday", "ramadan"),
            ("saturday", "ramadan"),
            ("national_day", "regular"),
            ("match_day", "regular"),
        ),
        event_numbers=dict(request.events),
        event_cells=event_cells,
        event_base=bases,
        ages=ages,
        genders=genders,
        nationality=request.nationality,
        seed=request.metadata.seed,
        split_rule=split_rule,
        plant_cells=request.plant_cells,
        schedule=schedule,
        visitor_seasons=_visitor_seasons(
            request.visitor_seasons, request.manifest_path
        ),
        dated_events=check_bound_events(request.dated_events),
        cell_weights=request.cell_weights,
        home_zone=home_zone,
        _frame=request.frame,
    )


def _types(request: PresenceRequest) -> None:
    """Every value of a request has its declared type before anything reads it."""
    typed_rows((request.calibration,), Calibration)
    _chain_types(request.age_chain)
    typed_rows(request.frame, FrameCell)
    typed_rows(request.stocks, ZoneStock)
    typed_rows(request.labour, LabourPlacement)
    typed_rows(request.home_zone, HomeZoneCount)
    typed_rows(request.costs, TravelCost)
    typed_rows(request.nationality, NationalityCount)
    typed_rows(request.cell_weights, CellWeight)
    typed_rows(request.calibration.attraction, CategoryWeight)
    typed_rows(request.calibration.category_levels, CategoryLevel)
    typed_rows(request.calibration.shapes, ShapeWeight)
    typed_rows((request.metadata,), BuildMetadata)
    typed_rows(tuple(typed_mapping(request.events).values()), EventNumbers)
    file_path(request.manifest_path)
    file_path(request.events_path)
    if type(request.plant_cells) is not frozenset:
        raise MobilityRefusal("input_shape")
    for cell in request.plant_cells:
        whole(cell)
    groups = request.nationality_groups
    if groups is not None:
        if type(groups) is not tuple:
            raise MobilityRefusal("input_shape")
        for name in groups:
            text(name)


def _once(request: PresenceRequest) -> None:
    """A repeated key would replace a number, or count its people twice."""
    keys: tuple[tuple[object, ...], ...] = (
        tuple(row.zone for row in request.stocks),
        tuple((row.home_zone, row.job_zone, row.activity) for row in request.labour),
        tuple((row.home_zone, row.housing) for row in request.home_zone),
        tuple((row.origin_zone, row.destination_zone) for row in request.costs),
        tuple((row.zone, row.cell, row.kind) for row in request.cell_weights),
        tuple((row.cell, row.category) for row in request.calibration.attraction),
        tuple(row.category for row in request.calibration.category_levels),
        tuple(
            (row.category, row.day_type, row.hour) for row in request.calibration.shapes
        ),
    )
    for found in keys:
        once(found)
    margins = tuple((row.zone, row.group) for row in request.nationality)
    if len(set(margins)) != len(margins):
        raise MobilityRefusal("missing_nationality_margin")


def _frame(
    frame: tuple[FrameCell, ...],
    event_cells: dict[str, tuple[int, ...]],
    plant_cells: frozenset[int],
) -> None:
    """Cells stand once. An event moves people, so its cells hold presence."""
    seen: set[int] = set()
    presence: set[int] = set()
    for cell in frame:
        if cell.cell in seen:
            raise MobilityRefusal("outside_frame")
        seen.add(cell.cell)
        if cell.resolution == FLOW_RESOLUTION:
            continue
        if cell.resolution not in PRESENCE_RESOLUTIONS:
            raise MobilityRefusal("cell_resolution")
        presence.add(cell.cell)
    for cells in event_cells.values():
        if plant_cells & set(cells):
            raise MobilityRefusal("event_plant_overlap")
        for event_cell in cells:
            if event_cell not in presence:
                raise MobilityRefusal("outside_frame")


def _cell_weights(
    weights: tuple[CellWeight, ...], frame: tuple[FrameCell, ...]
) -> None:
    presence = {
        cell.cell: cell for cell in frame if cell.resolution in PRESENCE_RESOLUTIONS
    }
    for row in weights:
        if row.kind not in CELL_KINDS:
            raise MobilityRefusal("unknown_enum")
        if row.weight < 0:
            raise MobilityRefusal("invalid_probability")
        owner = presence.get(row.cell)
        if owner is None or owner.zone != row.zone:
            raise MobilityRefusal("cell_weight_outside_zone")


def _anchor_covers(
    frame: tuple[FrameCell, ...],
    ages: tuple[AgeCount, ...],
    genders: tuple[GenderCount, ...],
) -> None:
    age_codes = {row.municipality for row in ages}
    gender_codes = {row.municipality for row in genders}
    for cell in frame:
        if cell.resolution not in PRESENCE_RESOLUTIONS:
            continue
        if cell.municipality not in age_codes or cell.municipality not in gender_codes:
            raise MobilityRefusal("anchor_municipality_missing")


def _margins(
    stocks: tuple[ZoneStock, ...],
    labour: tuple[LabourPlacement, ...],
    frame: tuple[FrameCell, ...],
) -> None:
    if not stocks:
        raise MobilityRefusal("missing_calibration")
    placed = {cell.zone for cell in frame if cell.resolution in PRESENCE_RESOLUTIONS}
    zones = {stock.zone for stock in stocks}
    if not zones <= placed:
        raise MobilityRefusal("outside_frame")
    for stock in stocks:
        counts = (
            stock.family_office,
            stock.family_shift,
            stock.family_outdoor,
            stock.family_not_working,
            stock.family_student,
            stock.labour_outdoor_home,
            stock.visitors,
            stock.jobs_office,
            stock.jobs_shift,
            stock.jobs_outdoor,
        )
        if any(count < 0 for count in counts):
            raise MobilityRefusal("negative_count")
        if stock.labour_outdoor_home > 0:
            raise MobilityRefusal("labour_without_workplace")
    for placement in labour:
        if placement.activity not in WORKER_ACTIVITIES or placement.count < 0:
            raise MobilityRefusal("unknown_enum")
        if not {placement.home_zone, placement.job_zone} <= zones:
            raise MobilityRefusal("outside_frame")


def _home_zone(
    rows: tuple[HomeZoneCount, ...], stocks: tuple[ZoneStock, ...]
) -> tuple[HomeZoneCount, ...]:
    """Admit people of the sector other in one fixed order. They enter no margin."""
    zones = {stock.zone for stock in stocks}
    for row in rows:
        if row.housing not in HOME_KINDS:
            raise MobilityRefusal("unknown_enum")
        if row.home_zone not in zones:
            raise MobilityRefusal("outside_frame")
        number(Decimal(row.people))  # The bound of every other count of people.
    return tuple(sorted(rows, key=lambda row: (row.home_zone, row.housing)))


def _shapes(calibration: Calibration) -> dict[tuple[str, str, int], Decimal]:
    if not calibration.shapes:
        raise MobilityRefusal("missing_shape")
    found: dict[tuple[str, str, int], Decimal] = {}
    for shape in calibration.shapes:
        if (
            shape.category not in CELL_KINDS
            or shape.day_type not in ORDINARY_DAYS
            or shape.hour >= HOURS
        ):
            raise MobilityRefusal("unknown_enum")
        if shape.weight < 0:
            raise MobilityRefusal("invalid_probability")
        found[(shape.category, shape.day_type, shape.hour)] = shape.weight
    return found


def _category_levels(calibration: Calibration) -> None:
    """Admit each timing level separately from the attraction of its cells."""
    levels = {row.category: row.level for row in calibration.category_levels}
    for category, level in levels.items():
        if category not in NON_EXEMPT_CATEGORIES | EXEMPT_CATEGORIES:
            raise MobilityRefusal("unknown_enum")
        if level < 0:
            raise MobilityRefusal("invalid_probability")
    for row in calibration.attraction:
        if row.category not in levels:
            raise MobilityRefusal("missing_calibration")
        if row.weight > 0 and levels[row.category] == 0:
            raise MobilityRefusal("invalid_probability")


def _attraction(
    calibration: Calibration, frame: tuple[FrameCell, ...]
) -> dict[int, tuple[tuple[str, Decimal], ...]]:
    known = {cell.cell for cell in frame}
    grouped: dict[int, list[tuple[str, Decimal]]] = defaultdict(list)
    for item in calibration.attraction:
        if item.category not in CELL_KINDS or item.category in {
            "residence",
            "workplace",
            "lodging",
        }:
            raise MobilityRefusal("unknown_enum")
        if item.cell not in known:
            raise MobilityRefusal("outside_frame")
        if item.weight < 0:
            raise MobilityRefusal("invalid_probability")
        grouped[item.cell].append((item.category, item.weight))
    if not grouped:
        raise MobilityRefusal("missing_calibration")
    return {cell: tuple(pairs) for cell, pairs in grouped.items()}


def _costs(
    costs: tuple[TravelCost, ...],
    stocks: tuple[ZoneStock, ...],
    frame: tuple[FrameCell, ...],
    event_cells: dict[str, tuple[int, ...]],
) -> dict[tuple[str, str], Decimal]:
    """Every home zone has a cost to every other one and to every event cell."""
    table = {(row.origin_zone, row.destination_zone): row.minutes for row in costs}
    if any(minutes < 0 for minutes in table.values()):
        raise MobilityRefusal("invalid_probability")
    origins = [stock.zone for stock in stocks]
    asked = {cell for cells in event_cells.values() for cell in cells}
    destinations = {*origins, *(cell.zone for cell in frame if cell.cell in asked)}
    for origin in origins:
        for destination in destinations:
            if (origin, destination) not in table:
                raise MobilityRefusal("missing_cost")
    return table


def _event_numbers(events: dict[str, EventNumbers]) -> None:
    """The two days that move people, each with a load inside one day."""
    if set(events) - NUMBERED_EVENT_DAYS:
        raise MobilityRefusal("unknown_enum")
    if NUMBERED_EVENT_DAYS - set(events):
        raise MobilityRefusal("event_numeric_unwritten")
    for numbers in events.values():
        if numbers.attendance < 0:
            raise MobilityRefusal("negative_count")
        if not numbers.start_slot < numbers.end_slot <= HALF_HOURS:
            raise MobilityRefusal("impossible_margin")


def _nationality(
    rows: tuple[NationalityCount, ...],
    stocks: tuple[ZoneStock, ...],
    groups: tuple[str, ...] | None,
) -> None:
    if not rows:
        raise MobilityRefusal("missing_nationality_margin")
    resolved = resolve_nationality_groups(groups)
    if resolved.refusal is not None or not resolved.values:
        raise MobilityRefusal("nationality_not_in_list")
    allowed = set(resolved.values)
    zones = {stock.zone for stock in stocks}
    for row in rows:
        if row.group == "international_visitors":
            raise MobilityRefusal("international_visitors_unapproved")
        if row.group not in allowed:
            raise MobilityRefusal("nationality_not_in_list")
        if row.zone not in zones:
            raise MobilityRefusal("nationality_zone_outside_frame")
        if row.count < 0:
            raise MobilityRefusal("negative_count")


def _rates(calibration: Calibration) -> dict[str, Decimal]:
    rates = {
        "office_worker": calibration.trip_rate_office,
        "shift_worker": calibration.trip_rate_shift,
        "outdoor_worker": calibration.trip_rate_outdoor,
        "resident_not_working": calibration.trip_rate_resident,
        "student": calibration.trip_rate_student,
        "visitor": calibration.trip_rate_visitor,
    }
    factors = (
        calibration.friday_factor,
        calibration.saturday_factor,
        calibration.work_beta,
        calibration.discretionary_beta,
        calibration.expansion_cap,
        calibration.summer_discretionary_proxy,
        calibration.ramadan_evening_factor,
        calibration.national_day_trip_factor or Decimal(0),
    )
    shares = (calibration.summer_resident_absence, calibration.split_shift_share)
    if any(value < 0 for value in (*rates.values(), *factors, *shares)):
        raise MobilityRefusal("invalid_probability")
    if calibration.ramadan_evening_factor < 1:
        raise MobilityRefusal("invalid_probability")
    if any(share > 1 for share in shares):
        raise MobilityRefusal("invalid_probability")
    if calibration.panel_penetration <= 0 or calibration.panel_penetration > 1:
        raise MobilityRefusal("invalid_probability")
    if calibration.national_day_trip_factor is None:
        raise MobilityRefusal("event_numeric_unwritten")
    return rates


def contract_age_bands() -> tuple[tuple[int, int | None, str], ...]:
    """Band edges taken from the feed contract's one closed set, ordered by start age."""
    found: list[tuple[int, int | None, str]] = []
    for label in CONTRACT_AGE_BANDS:
        if label == "other":
            continue
        parsed = _parse_age(label)
        if parsed is None:
            continue
        lo, hi = parsed
        found.append((lo, hi, label))
    found.sort(key=lambda item: (item[0], item[1] is None, item[1] or 0))
    return tuple(found)


def fold_age(rows: tuple[AgeCount, ...]) -> dict[str, dict[str, Decimal]]:
    """Add each source interval to the band that wholly contains it."""
    bands = contract_age_bands()
    names = (*(name for _lo, _hi, name in bands), "other")
    folded: dict[str, dict[str, Decimal]] = {}
    if not typed_rows(rows, AgeCount):
        raise MobilityRefusal("missing_calibration")
    once(tuple((row.municipality, row.label) for row in rows))
    for row in rows:
        if row.count < 0:
            raise MobilityRefusal("negative_count")
        target = _age_target(row.label, bands)
        bucket = folded.setdefault(
            row.municipality, {name: Decimal(0) for name in names}
        )
        bucket[target] = EXACT.add(bucket[target], row.count)
    if not folded or all(
        sum(bucket.values(), Decimal(0)) == 0 for bucket in folded.values()
    ):
        raise MobilityRefusal("impossible_margin")
    return folded


def fold_gender(rows: tuple[GenderCount, ...]) -> dict[str, dict[str, Decimal]]:
    """One-way gender counts on each municipality. A foreign label is refused."""
    folded: dict[str, dict[str, Decimal]] = {}
    if not typed_rows(rows, GenderCount):
        raise MobilityRefusal("missing_calibration")
    once(tuple((row.municipality, row.label) for row in rows))
    for row in rows:
        if row.label not in GENDER_VALUES:
            raise MobilityRefusal("non_anchor_sex_split")
        if row.count < 0:
            raise MobilityRefusal("negative_count")
        bucket = folded.setdefault(
            row.municipality, {label: Decimal(0) for label in GENDER_VALUES}
        )
        bucket[row.label] = EXACT.add(bucket[row.label], row.count)
    if not folded or all(
        sum(bucket.values(), Decimal(0)) == 0 for bucket in folded.values()
    ):
        raise MobilityRefusal("impossible_margin")
    return folded


def _age_target(label: str, bands: tuple[tuple[int, int | None, str], ...]) -> str:
    parsed = _parse_age(label)
    if parsed is None:
        raise MobilityRefusal("unknown_age_category")
    lo, hi = parsed
    if hi is not None and hi < 15:
        return "other"
    containing = [name for blo, bhi, name in bands if _band_contains(blo, bhi, lo, hi)]
    if len(containing) != 1:
        raise MobilityRefusal("unknown_age_category")
    return containing[0]


def _parse_age(label: str) -> tuple[int, int | None] | None:
    found = AGE_LABEL.fullmatch(label)
    if found is None:
        return None
    lo = int(found[1])
    if found[2] is None:
        return lo, None
    hi = int(found[2])
    return None if hi < lo else (lo, hi)


def _band_contains(blo: int, bhi: int | None, lo: int, hi: int | None) -> bool:
    if lo < blo:
        return False
    if bhi is None:
        return True
    if hi is None:
        return False
    return hi <= bhi


def _yaml_document(path: Path) -> object:
    if not file_path(path).is_file():
        raise MobilityRefusal("missing_calibration")
    loaded = read_yaml(read_text(path))
    if loaded is None:
        raise MobilityRefusal("missing_calibration")
    return loaded


def _entries(node: object) -> Iterator[tuple[str, object]]:
    """Every entry at any depth, its name in small letters. A key is a text here."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield key.casefold(), value
            yield from _entries(value)
    elif isinstance(node, list):
        for item in node:
            yield from _entries(item)


def _lookup(node: object, wanted: str) -> object | None:
    """The one entry of this name, in any case of its letters and at any depth."""
    found = [value for name, value in _entries(node) if name == wanted]
    if len(found) > 1:
        raise MobilityRefusal("repeated_row")
    return found[0] if found else None


def _clock_minutes(value: object) -> int:
    """Minutes from midnight, or of a duration, within one day."""
    minutes = value
    if type(value) is str:
        found = CLOCK.fullmatch(value)
        if found is None or int(found[2]) >= HOUR_MINUTES:
            raise MobilityRefusal("missing_calibration")
        minutes = int(found[1]) * HOUR_MINUTES + int(found[2])
    if type(minutes) is not int or not 0 <= minutes < DAY_MINUTES:
        raise MobilityRefusal("missing_calibration")
    return minutes


def _anchor_list(document: Mapping[str, object], name: str) -> list[object]:
    raw = document.get(name)
    if not isinstance(raw, list):
        raise MobilityRefusal("lineage_altered")
    return list(raw)


def _anchor_row[AnchorRow: (AgeCount, GenderCount)](
    item: object, typ: type[AnchorRow]
) -> AnchorRow:
    if not isinstance(item, dict):
        raise MobilityRefusal("lineage_altered")
    if set(item) - ANCHOR_ROW_KEYS:
        raise MobilityRefusal("joining_key")
    label = item.get("label")
    municipality = item.get("municipality")
    raw_count = item.get("count")
    if not isinstance(label, str) or not isinstance(municipality, str):
        raise MobilityRefusal("lineage_altered")
    if isinstance(raw_count, bool) or not isinstance(raw_count, (int, str)):
        raise MobilityRefusal("lineage_altered")
    try:
        count = Decimal(raw_count)
    except InvalidOperation:
        count = Decimal("NaN")
    if not count.is_finite():
        raise MobilityRefusal("lineage_altered")
    return typ(label, number(count), municipality)


def _exact(rows: tuple[object, ...], typ: type[object]) -> None:
    """A subclass is not the declared aggregate type."""
    for row in rows:
        if type(row) is not typ:
            raise MobilityRefusal("person_row")


def admit_busyness_rows(
    rows: tuple[object, ...], links: tuple[object, ...]
) -> tuple[tuple[BusynessRow, ...], dict[str, str]]:
    """Admit typed busyness rows and the reviewed venue-to-group links."""
    _exact(rows, BusynessRow)
    _exact(links, VenueGroupLink)
    typed_links = cast(tuple[VenueGroupLink, ...], links)
    typed_rows = cast(tuple[BusynessRow, ...], rows)
    link: dict[str, str] = {}
    for item in typed_links:
        if not item.place_id or not item.category_group:
            raise MobilityRefusal("invalid_probability")
        link[item.place_id] = item.category_group
    for row in typed_rows:
        if (
            type(row.hour) is not int
            or not 0 <= row.hour < HOURS
            or type(row.busyness_index) is not int
            or not 0 <= row.busyness_index <= 100
            or row.day_of_week
            not in (
                "sunday",
                "monday",
                "tuesday",
                "wednesday",
                "thursday",
                "friday",
                "saturday",
            )
            or not row.place_id
            or not row.source_id
        ):
            raise MobilityRefusal("invalid_probability")
    return typed_rows, link


def admit_weather_input(
    value: object, constants: WeatherConstants | None = None
) -> WeatherInput | None:
    """Admit the cube's weather input; a dated value refuses weather_datetime.

    With the manifest ``constants`` the two weather values must lie inside
    their declared ranges; the same ranges are re-checked at the modulation
    boundary in ``weather_factors``.
    """
    if value is None:
        return None
    if type(value) is not WeatherInput:
        raise MobilityRefusal("weather_datetime")
    if type(value.profiles) is not SeasonalProfiles:
        raise MobilityRefusal("missing_calibration")
    for profile in (value.profiles.regular, value.profiles.summer):
        if len(profile) != HOURS or any(type(v) is not Decimal for v in profile):
            raise MobilityRefusal("missing_calibration")
    if (
        type(value.heat_threshold) is not Decimal
        or type(value.heat_reduction) is not Decimal
    ):
        raise MobilityRefusal("invalid_probability")
    if constants is not None:
        if type(constants) is not WeatherConstants:
            raise MobilityRefusal("invalid_probability")
        if (
            not constants.threshold_range[0]
            <= value.heat_threshold
            <= constants.threshold_range[1]
            or not constants.reduction_range[0]
            <= value.heat_reduction
            <= constants.reduction_range[1]
        ):
            raise MobilityRefusal("invalid_probability")
    return value


def _weather_decimal(value: object) -> Decimal:
    """One manifest string as a finite Decimal, or missing_calibration."""
    if type(value) is not str:
        raise MobilityRefusal("missing_calibration")
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise MobilityRefusal("missing_calibration") from exc
    if not number.is_finite():
        raise MobilityRefusal("missing_calibration")
    return number


def _weather_range(value: object) -> tuple[Decimal, Decimal]:
    """A declared ``range`` member: "low to high", lower not above upper."""
    if type(value) is not str or " to " not in value:
        raise MobilityRefusal("missing_calibration")
    low, high = value.split(" to ", 1)
    bounds = (_weather_decimal(low), _weather_decimal(high))
    if not bounds[0] <= bounds[1]:
        raise MobilityRefusal("missing_calibration")
    return bounds


def _weather_constant(
    document: object, entry: str
) -> tuple[Decimal, tuple[Decimal, Decimal], tuple[Decimal, ...]]:
    """One declared weather constant with its declared range and sweep."""
    member = _lookup(document, entry)
    if not isinstance(member, dict):
        raise MobilityRefusal("missing_calibration")
    number = _weather_decimal(member.get("value"))
    bounds = _weather_range(member.get("range"))
    sweep_member = member.get("sweep")
    if not isinstance(sweep_member, list) or not sweep_member:
        raise MobilityRefusal("missing_calibration")
    sweep = tuple(_weather_decimal(item) for item in sweep_member)
    if not bounds[0] <= number <= bounds[1] or any(
        not bounds[0] <= item <= bounds[1] for item in sweep
    ):
        raise MobilityRefusal("invalid_probability")
    return number, bounds, sweep


def read_weather_constants(manifest_path: Path) -> WeatherConstants:
    """The manifest's two weather constants with their declared ranges.

    A missing or malformed entry refuses ``missing_calibration``; a declared
    value outside its declared range refuses ``invalid_probability``.
    """
    return _weather_constants(_yaml_document(manifest_path))


def _weather_constants(document: object) -> WeatherConstants:
    """Parse the same declarations from a manifest or an admitted cache dependency."""
    threshold, threshold_range, threshold_sweep = _weather_constant(
        document, "weather.heat_threshold"
    )
    reduction, reduction_range, reduction_sweep = _weather_constant(
        document, "weather.heat_outdoor_reduction"
    )
    return WeatherConstants(
        heat_threshold=threshold,
        threshold_range=threshold_range,
        threshold_sweep=threshold_sweep,
        heat_reduction=reduction,
        reduction_range=reduction_range,
        reduction_sweep=reduction_sweep,
    )


def read_cache_member(root: Path, entry: CacheEntry) -> bytes:
    """Resolve the member inside the cache root and return verified bytes."""
    if type(entry) is not CacheEntry or not entry.name:
        raise MobilityRefusal("cache_identity_mismatch")
    resolved = root.resolve()
    candidate = resolved / entry.name
    if (
        "://" in entry.name
        or entry.name.startswith("/vsi")
        or not candidate.resolve().is_relative_to(resolved)
    ):
        raise MobilityRefusal("cache_identity_mismatch")
    try:
        content = candidate.read_bytes()
    except OSError as exc:
        raise MobilityRefusal("input_unreadable") from exc
    if hashlib.sha256(content).hexdigest() != entry.sha256:
        raise MobilityRefusal("cache_identity_mismatch")
    return content


def require_cache_membership(
    entries: tuple[CacheEntry, ...], required: tuple[str, ...]
) -> None:
    """Every required cache name must appear in the supplied entry set."""
    names = {entry.name for entry in entries}
    if any(name not in names for name in required):
        raise MobilityRefusal("cache_identity_mismatch")


def admit_arrivals_anchor(chain: SourceChain) -> ArrivalsAnchor:
    """Admit one arrivals table as ``mob.split_anchor.visitor_arrivals``.

    It is the one anchor of the share of international visitors. The dataset is
    the name of the file in the source registry, and the closed list holds no
    other file of the same source.
    """
    from datetime import date

    _chain_types(chain)
    if chain.source_id not in {ARRIVALS_SOURCE_ID, INVENTED_ARRIVALS_ID}:
        raise MobilityRefusal("MISSING_DECLARATIONS")
    if (
        chain.source_id == ARRIVALS_SOURCE_ID
        and chain.dataset not in ARRIVALS_DATASETS
        and chain.dataset.strip()
    ):
        raise MobilityRefusal("MISSING_DECLARATIONS")
    if not all(
        field.strip()
        for field in (
            chain.publisher,
            chain.dataset,
            chain.licence,
            chain.retrieval_date,
            chain.basis,
        )
    ):
        raise MobilityRefusal("missing_provenance")
    if hashlib.sha256(chain.payload).hexdigest() != chain.sha256:
        raise MobilityRefusal("lineage_altered")
    try:
        source = chain.payload.decode("utf-8")
    except UnicodeError:
        source = ""
    document = read_json(source, "input_unparsable")
    required = {
        "table",
        "period",
        "geography",
        "period_start",
        "period_end",
        "unit",
        "categories",
    }
    if not isinstance(document, dict) or set(document) != required:
        raise MobilityRefusal("MISSING_DECLARATIONS")
    if document["unit"] != "arrivals":
        raise MobilityRefusal("MISSING_METHOD")
    for name in ("table", "period", "geography", "period_start", "period_end"):
        if not isinstance(document[name], str) or not document[name].strip():
            raise MobilityRefusal("MISSING_DECLARATIONS")
    try:
        if date.fromisoformat(document["period_start"]) > date.fromisoformat(
            document["period_end"]
        ):
            raise ValueError
        categories = document["categories"]
        if not isinstance(categories, list) or not categories:
            raise ValueError
        rows: list[tuple[str, Decimal]] = []
        for row in categories:
            if not isinstance(row, dict) or set(row) != {"category", "count"}:
                raise ValueError
            if not isinstance(row["category"], str) or not row["category"].strip():
                raise ValueError
            if type(row["count"]) is not str:
                raise ValueError
            count = Decimal(row["count"])
            if not count.is_finite() or number(count) < 0:
                raise ValueError
            rows.append((row["category"], count))
        if len({name for name, _count in rows}) != len(rows):
            raise ValueError
    except (ValueError, InvalidOperation):
        pass
    else:
        return ArrivalsAnchor(
            chain,
            document["table"],
            document["period"],
            document["geography"],
            document["period_start"],
            document["period_end"],
            tuple(rows),
        )
    raise MobilityRefusal("MISSING_DECLARATIONS")
