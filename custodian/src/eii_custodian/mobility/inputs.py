"""Admit frame, rules, anchors and aggregates before any simulated row is read."""

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, fields
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import cast

import yaml

from eii_custodian.conformance.constants import AGE_BANDS as CONTRACT_AGE_BANDS
from eii_custodian.conformance.nationality import resolve_nationality_groups
from eii_custodian.mobility.models import (
    ACTIVITY_SEGMENTS,
    CELL_KINDS,
    GENDER_VALUES,
    S1_UNWRITTEN,
    AgeCount,
    Calibration,
    CategoryWeight,
    CellWeight,
    EventNumbers,
    FrameCell,
    GenderCount,
    LabourPlacement,
    MobilityRefusal,
    NationalityCount,
    PlantedRecord,
    PresenceRequest,
    Schedule,
    ShapeWeight,
    SourceChain,
    TravelCost,
    ZoneStock,
)
from eii_custodian.privacy.rules_config import (
    RulesRefusal,
    compare_gate_records,
    compute_gate_record,
    load_rules,
)

SPLIT_KEY = "mob.split_nationality_from_simulated"
ANCHOR_ROLE = "mob.split_anchor.population_age_sex"
ARRIVALS_ROLE = "mob.split_anchor.visitor_arrivals"
ANCHOR_SOURCE_IDS = frozenset({"pop_muni_age_sex", "invented_pop_muni_age_sex"})
PRESENCE_RESOLUTIONS = frozenset({8, 9})
FLOW_RESOLUTION = 7
EVENT_DAYS = ("national_day", "match_day", "ramadan_day")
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
Numbered = (
    ZoneStock
    | LabourPlacement
    | TravelCost
    | NationalityCount
    | CellWeight
    | CategoryWeight
    | ShapeWeight
    | Calibration
    | EventNumbers
)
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
    """One aggregate home-to-job flow. ``family`` takes the summer absence."""

    activity: str
    home_zone: str
    job_zone: str
    count: Decimal
    family: bool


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
    cell_weights: tuple[CellWeight, ...] = ()
    _frame: tuple[FrameCell, ...] = ()

    def schedule_day(self, day: str) -> str:
        """Event days take the schedule of their base day."""
        return self.event_base.get(day, day)

    def spread(
        self, zone: str, kind: str, count: Decimal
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
        weight_sum = sum((row.weight for row in matched), Decimal(0))
        placed = Decimal(0)
        shares: list[tuple[int, Decimal]] = []
        for index, row in enumerate(matched):
            if index == len(matched) - 1:
                share = count - placed
            else:
                share = count * row.weight / weight_sum
                placed += share
            shares.append((row.cell, share))
        return tuple(shares)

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


def admit_gate(rules_path: Path, record: Mapping[str, object]) -> CheckedGate:
    """Load the slice S1 rules and refuse a missing, late or altered gate."""
    if not rules_path.is_file():
        raise MobilityRefusal("rules_missing")
    try:
        checked = load_rules(rules_path)
        compare_gate_records(record, compute_gate_record(rules_path))
    except RulesRefusal:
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


def load_split_rule(path: Path) -> str:
    """Read this task's manifest key. A slice S1 key or an event key is refused."""
    document = _yaml_document(path)
    for key in _keys(document):
        if key in S1_UNWRITTEN or key.startswith("event."):
            raise MobilityRefusal("s1_value_written")
    value = _lookup(document, SPLIT_KEY)
    if not isinstance(value, str) or value.strip() == "":
        raise MobilityRefusal("missing_calibration")
    return value


def load_schedule(path: Path) -> Schedule:
    """Read the published schedule clocks. Each value is the manifest entry's own."""
    document = _yaml_document(path)
    found: dict[str, int] = {}
    for key, field in SCHEDULE_FIELDS:
        entry = _lookup(document, key)
        if not isinstance(entry, dict) or "value" not in entry:
            raise MobilityRefusal("missing_calibration")
        found[field] = _clock_minutes(entry["value"])
    return Schedule(
        morning_start=found["morning_start"],
        afternoon_start=found["afternoon_start"],
        evening_start=found["evening_start"],
        late_start=found["late_start"],
        school_start=found["school_start"],
        school_end=found["school_end"],
        friday_prayer_start=found["friday_prayer_start"],
        friday_closure_minutes=found["friday_closure_minutes"],
    )


def admit_anchor(
    role: str, chain: SourceChain | None
) -> tuple[tuple[AgeCount, ...], tuple[GenderCount, ...]]:
    """Admit only the population age and sex anchor. Counts come from its payload."""
    if role == ARRIVALS_ROLE:
        raise MobilityRefusal("arrivals_not_a_stock")
    if role != ANCHOR_ROLE:
        raise MobilityRefusal("non_anchor_sex_split")
    if chain is None or chain.basis == "" or chain.sha256 == "":
        raise MobilityRefusal("missing_basis")
    if (
        chain.publisher == ""
        or chain.dataset == ""
        or chain.licence == ""
        or chain.retrieval_date == ""
    ):
        raise MobilityRefusal("missing_provenance")
    if chain.source_id not in ANCHOR_SOURCE_IDS:
        raise MobilityRefusal("non_anchor_sex_split")
    digest = hashlib.sha256(chain.payload).hexdigest()
    if digest != chain.sha256:
        raise MobilityRefusal("lineage_altered")
    return parse_anchor_payload(chain.payload)


def parse_anchor_payload(
    payload: bytes,
) -> tuple[tuple[AgeCount, ...], tuple[GenderCount, ...]]:
    """One parser of the hashed age and gender bytes."""
    try:
        text = payload.decode("utf-8")
    except UnicodeError:
        raise MobilityRefusal("lineage_altered") from None
    try:
        document = json.loads(text)
    except json.JSONDecodeError:
        raise MobilityRefusal("lineage_altered") from None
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
    for plant in plants:
        if type(plant) is not PlantedRecord:
            raise MobilityRefusal("person_row")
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
    if not path.is_file():
        raise MobilityRefusal("missing_calibration")
    document = _load_json_text(_read_input_text(path))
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
        if base not in {"weekday", "friday", "saturday"}:
            raise MobilityRefusal("unknown_enum")
        raw_cells = entry.get("cells", [])
        if not isinstance(raw_cells, list) or any(
            isinstance(cell, bool) or not isinstance(cell, int) for cell in raw_cells
        ):
            raise MobilityRefusal("unknown_enum")
        if len(raw_cells) == 0:
            raise MobilityRefusal("event_cell_missing")
        bases[day] = str(base)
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
        from eii_custodian.mobility.cube import (  # type: ignore[import-untyped]
            require_probability,
        )

        require_probability(request.schedule_parts)
    _exact(request.frame, FrameCell)
    _exact(request.stocks, ZoneStock)
    _exact(request.labour, LabourPlacement)
    _exact(request.costs, TravelCost)
    _exact(request.nationality, NationalityCount)
    _exact(request.cell_weights, CellWeight)
    _exact(request.calibration.attraction, CategoryWeight)
    _exact(request.calibration.shapes, ShapeWeight)
    if type(request.age_chain) is not SourceChain:
        raise MobilityRefusal("person_row")
    if type(request.calibration) is not Calibration:
        raise MobilityRefusal("person_row")
    _numbers(request)
    _once(request)
    split_rule = load_split_rule(request.manifest_path)
    schedule = load_schedule(request.manifest_path)
    ages, genders = admit_anchor(ANCHOR_ROLE, request.age_chain)
    if request.arrivals_chain is not None:
        admit_anchor(ARRIVALS_ROLE, request.arrivals_chain)
    admit_plants(request.plants)
    _nationality(request.nationality, request.stocks, request.nationality_groups)
    bases, event_cells = load_events(request.events_path)
    _frame(request.frame, event_cells, request.plant_cells)
    _cell_weights(request.cell_weights, request.frame)
    _anchor_covers(request.frame, ages, genders)
    _margins(request.stocks, request.labour)
    shapes = _shapes(request.calibration)
    attraction = _attraction(request.calibration, request.frame)
    costs = _costs(request.costs, request.stocks)
    if "national_day" not in request.events or "match_day" not in request.events:
        raise MobilityRefusal("event_numeric_unwritten")
    return CheckedInputs(
        gate=gate,
        calibration=request.calibration,
        stocks=request.stocks,
        labour=request.labour,
        costs=costs,
        attraction=attraction,
        shapes=shapes,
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
        cell_weights=request.cell_weights,
        _frame=request.frame,
    )


def _exact(rows: tuple[object, ...], typ: type[object]) -> None:
    """A subclass is not the declared aggregate type."""
    for row in rows:
        if type(row) is not typ:
            raise MobilityRefusal("person_row")


def _numbers(request: PresenceRequest) -> None:
    """Every decimal is a finite number before anything compares or adds it."""
    handed: tuple[Iterable[Numbered], ...] = (
        request.stocks,
        request.labour,
        request.costs,
        request.nationality,
        request.cell_weights,
        request.calibration.attraction,
        request.calibration.shapes,
        (request.calibration,),
        request.events.values(),
    )
    for rows in handed:
        for row in rows:
            for item in fields(row):
                value = getattr(row, item.name)
                if item.type not in (Decimal, Decimal | None):
                    continue
                if value is None and item.type != Decimal:
                    continue
                if type(value) is not Decimal or not value.is_finite():
                    raise MobilityRefusal("negative_count")


def _once(request: PresenceRequest) -> None:
    """A repeated key would replace a number, or count its people twice."""
    keys: tuple[tuple[object, ...], ...] = (
        tuple(row.zone for row in request.stocks),
        tuple((row.home_zone, row.job_zone, row.activity) for row in request.labour),
        tuple((row.origin_zone, row.destination_zone) for row in request.costs),
        tuple((row.zone, row.cell, row.kind) for row in request.cell_weights),
        tuple((row.cell, row.category) for row in request.calibration.attraction),
        tuple(
            (row.category, row.day_type, row.hour) for row in request.calibration.shapes
        ),
    )
    if any(len(set(found)) != len(found) for found in keys):
        raise MobilityRefusal("repeated_row")
    margins = tuple((row.zone, row.group) for row in request.nationality)
    if len(set(margins)) != len(margins):
        raise MobilityRefusal("missing_nationality_margin")


def _frame(
    frame: tuple[FrameCell, ...],
    event_cells: dict[str, tuple[int, ...]],
    plant_cells: frozenset[int],
) -> None:
    seen: set[int] = set()
    for cell in frame:
        if cell.cell in seen:
            raise MobilityRefusal("outside_frame")
        seen.add(cell.cell)
        if cell.resolution == FLOW_RESOLUTION:
            continue
        if cell.resolution not in PRESENCE_RESOLUTIONS:
            raise MobilityRefusal("cell_resolution")
    for cells in event_cells.values():
        if plant_cells & set(cells):
            raise MobilityRefusal("event_plant_overlap")
        for event_cell in cells:
            if event_cell not in seen:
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
    stocks: tuple[ZoneStock, ...], labour: tuple[LabourPlacement, ...]
) -> None:
    if not stocks:
        raise MobilityRefusal("missing_calibration")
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
    for placement in labour:
        if placement.activity not in ACTIVITY_SEGMENTS or placement.count < 0:
            raise MobilityRefusal("unknown_enum")


def _shapes(calibration: Calibration) -> dict[tuple[str, str, int], Decimal]:
    if not calibration.shapes:
        raise MobilityRefusal("missing_shape")
    found: dict[tuple[str, str, int], Decimal] = {}
    for shape in calibration.shapes:
        if shape.weight < 0:
            raise MobilityRefusal("invalid_probability")
        found[(shape.category, shape.day_type, shape.hour)] = shape.weight
    return found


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
    costs: tuple[TravelCost, ...], stocks: tuple[ZoneStock, ...]
) -> dict[tuple[str, str], Decimal]:
    table = {(row.origin_zone, row.destination_zone): row.minutes for row in costs}
    zones = [stock.zone for stock in stocks]
    for origin in zones:
        for destination in zones:
            if (origin, destination) not in table:
                raise MobilityRefusal("missing_cost")
            if table[(origin, destination)] < 0:
                raise MobilityRefusal("invalid_probability")
    return table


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
    if any(rate < 0 for rate in rates.values()):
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
    if not rows:
        raise MobilityRefusal("missing_calibration")
    for row in rows:
        if row.count < 0:
            raise MobilityRefusal("negative_count")
        target = _age_target(row.label, bands)
        bucket = folded.setdefault(
            row.municipality, {name: Decimal(0) for name in names}
        )
        bucket[target] += row.count
    if not folded or all(
        sum(bucket.values(), Decimal(0)) == 0 for bucket in folded.values()
    ):
        raise MobilityRefusal("impossible_margin")
    return folded


def fold_gender(rows: tuple[GenderCount, ...]) -> dict[str, dict[str, Decimal]]:
    """One-way gender counts on each municipality. A foreign label is refused."""
    folded: dict[str, dict[str, Decimal]] = {}
    if not rows:
        raise MobilityRefusal("missing_calibration")
    for row in rows:
        if row.label not in GENDER_VALUES:
            raise MobilityRefusal("non_anchor_sex_split")
        if row.count < 0:
            raise MobilityRefusal("negative_count")
        bucket = folded.setdefault(
            row.municipality, {label: Decimal(0) for label in GENDER_VALUES}
        )
        bucket[row.label] += row.count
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
    if label.endswith("+") and label[:-1].isdigit():
        return int(label[:-1]), None
    if "-" not in label:
        return None
    left, right = label.split("-", 1)
    if not left.isdigit() or not right.isdigit():
        return None
    lo = int(left)
    hi = int(right)
    if hi < lo:
        return None
    return lo, hi


def _band_contains(blo: int, bhi: int | None, lo: int, hi: int | None) -> bool:
    if lo < blo:
        return False
    if bhi is None:
        return True
    if hi is None:
        return False
    return hi <= bhi


def _yaml_document(path: Path) -> object:
    if not path.is_file():
        raise MobilityRefusal("missing_calibration")
    try:
        loaded = yaml.safe_load(_read_input_text(path))
    except yaml.YAMLError:
        raise MobilityRefusal("input_unparsable") from None
    if loaded is None:
        raise MobilityRefusal("missing_calibration")
    return loaded


def _read_input_text(path: Path) -> str:
    """Read an input. A failure is a fixed code with no path and no source text."""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        raise MobilityRefusal("input_unreadable") from None


def _load_json_text(text: str) -> object:
    """Parse JSON text. A failure is a fixed code with none of the text."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        raise MobilityRefusal("input_unparsable") from None


def _keys(node: object) -> tuple[str, ...]:
    found: list[str] = []
    _walk_keys(node, found)
    return tuple(found)


def _walk_keys(node: object, found: list[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            found.append(str(key).casefold())
            _walk_keys(value, found)
    elif isinstance(node, list):
        for item in node:
            _walk_keys(item, found)


def _lookup(node: object, wanted: str) -> object | None:
    if isinstance(node, dict):
        for key, value in node.items():
            if str(key).casefold() == wanted:
                return cast("object", value)
            found = _lookup(value, wanted)
            if found is not None:
                return found
    elif isinstance(node, list):
        for item in node:
            found = _lookup(item, wanted)
            if found is not None:
                return found
    return None


def _clock_minutes(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise MobilityRefusal("missing_calibration")
    if isinstance(value, int):
        return value
    if ":" not in value:
        raise MobilityRefusal("missing_calibration")
    hour, minute = value.split(":", 1)
    if not hour.isdigit() or not minute.isdigit():
        raise MobilityRefusal("missing_calibration")
    return int(hour) * 60 + int(minute)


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
    label = item.get("label")
    municipality = item.get("municipality")
    raw_count = item.get("count")
    if not isinstance(label, str) or not isinstance(municipality, str):
        raise MobilityRefusal("lineage_altered")
    if isinstance(raw_count, bool) or not isinstance(raw_count, (int, str)):
        raise MobilityRefusal("lineage_altered")
    try:
        count = Decimal(str(raw_count))
    except InvalidOperation as exc:
        raise MobilityRefusal("lineage_altered") from exc
    return typ(label, count, municipality)
