"""Closed aggregate types for the movement generator. No person or device key."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Context, Decimal
from enum import Enum
from fractions import Fraction
from pathlib import Path
from typing import Self

# Decision 0026 item 11. One constant for both sets. The suite keeps its own floor of 20.
ACTIVE_MINIMUM = {"A": 20, "B": 30}

ACTIVITY_SEGMENTS = (
    "office_worker",
    "shift_worker",
    "outdoor_worker",
    "resident_not_working",
    "student",
    "visitor",
)
FEED_SEGMENTS = ("resident", "worker", "visitor")
WORKER_ACTIVITIES = frozenset({"office_worker", "shift_worker", "outdoor_worker"})
RESIDENT_ACTIVITIES = frozenset({"resident_not_working", "student"})
ROLLUP = {
    "office_worker": "worker",
    "shift_worker": "worker",
    "outdoor_worker": "worker",
    "resident_not_working": "resident",
    "student": "resident",
    "visitor": "visitor",
}
ORDINARY_DAYS = ("weekday", "friday", "saturday")
EVENT_DAYS = ("national_day", "match_day", "ramadan_day")
FEED_DAYS = ORDINARY_DAYS + EVENT_DAYS
SPLIT_KINDS = ("age_band", "gender", "nationality_group")
AGE_BANDS = ("15-24", "25-34", "35-44", "45-54", "55-64", "65+")
GENDER_VALUES = ("male", "female")
SEASONS = ("regular", "summer", "ramadan")
HALF_HOURS = 48
HOURS = 24
SLOT_MINUTES = 30
GRAVITY_TOLERANCE = Decimal("0.001")
DRAW_SCALE = 1_000_000
EXPANSION_QUANTUM = Decimal("0.0001")
COUNT_QUANTUM = Decimal("0.01")
# The feed stores a count of people as DECIMAL(14,2), so every handed number
# stays below this one. A whole number is stored in 64 bits.
COUNT_LIMIT = Decimal(10) ** 12
WHOLE_LIMIT = 2**63
# More places than any product of admitted numbers has. It bounds exact sums.
PLACES_LIMIT = 400
# Wide enough for every sum of admitted numbers: such a sum is never rounded.
EXACT = Context(prec=1000)
# The event move takes people in whole steps of 10^-12 of a person.
PEOPLE_PLACES = 12

# Unpinned: section 3.1 of document 05 states no value for these clocks.
# The outdoor-work ban and the private-sector Ramadan day length are section 12.5.
OUTDOOR_BAN_START = 10 * 60
OUTDOOR_BAN_END = 15 * 60 + 30
RAMADAN_WORK_MINUTES = 6 * 60
OFFICE_DAYS = frozenset({"weekday"})
SHIFT_DAYS = frozenset({"weekday", "saturday"})
NON_EXEMPT_CATEGORIES = frozenset(
    {
        "restaurant",
        "cafe",
        "grocery",
        "retail",
        "mall",
        "culture",
        "entertainment",
        "other",
    }
)
EXEMPT_CATEGORIES = frozenset({"mosque", "park"})
CELL_KINDS = (
    frozenset({"residence", "workplace", "lodging"})
    | NON_EXEMPT_CATEGORIES
    | EXEMPT_CATEGORIES
)
S1_UNWRITTEN = frozenset(
    {
        "pop.within_zone_weight_source",
        "emp.municipal_share_census_weight",
        "mob.rooms_per_hotel_facility",
        "mob.guests_per_occupied_room",
        "mob.hourly_shape_min_venues",
        "mob.movement_age_bands",
        "mob.range_multiple",
        "name.min_edit_distance",
    }
)
DIAL = (
    ("weekday_lunch", "weekday", False, (12, 13)),
    ("weekday_lunch", "weekday", True, (12, 13)),
    ("weekday_evening", "weekday", False, (19, 20, 21)),
    ("weekday_evening", "weekday", True, (19, 20, 21)),
    ("friday_evening", "friday", False, (19, 20, 21)),
    ("friday_evening", "friday", True, (19, 20, 21)),
    ("ramadan_iftar", "ramadan_day", False, (17, 18, 19)),
)


class MobilityRefusal(Exception):
    """The movement generator refuses an input or a planted violation."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


class ParameterSet(Enum):
    """The active privacy parameter set. The minimum follows decision 0026 W11."""

    A = "A"
    B = "B"


def minimum_for(parameter_set: str) -> int:
    """Return the count-table minimum of the active set."""
    if parameter_set not in ACTIVE_MINIMUM:
        raise MobilityRefusal("parameter_set")
    return ACTIVE_MINIMUM[parameter_set]


def check_panel_minima(records: Sequence[Mapping[str, object]]) -> None:
    """Each present ``min_panel_devices`` value equals its own parameter set.

    A file with no such row passes. A row for a set without a minimum, or a
    value other than that set's minimum, is refused.
    """
    for record in records:
        if record.get("rule_code") != "min_panel_devices":
            continue
        parameter_set = record.get("parameter_set")
        value = record.get("value")
        if (
            not isinstance(parameter_set, str)
            or parameter_set not in ACTIVE_MINIMUM
            or value != str(ACTIVE_MINIMUM[parameter_set])
        ):
            raise MobilityRefusal("min_panel_devices")


@dataclass(frozen=True)
class PresenceCount:
    """One aggregate presence count row, before or after omission."""

    cell: int
    day_type: str
    summer: bool
    hour: int
    segment: str
    panel_devices: int
    expanded: Decimal


@dataclass(frozen=True)
class FlowCount:
    """One aggregate origin-destination count row."""

    origin_cell: int
    destination_cell: int
    day_type: str
    summer: bool
    hour: int
    panel_devices: int
    expanded: Decimal


@dataclass(frozen=True)
class SplitCount:
    """One one-way split row. Presence uses ``cell``; flows use the pair."""

    cell: int | None
    origin_cell: int | None
    destination_cell: int | None
    day_type: str
    summer: bool
    hour: int
    split_kind: str
    split_value: str
    count: Decimal
    panel_devices: int


@dataclass(frozen=True)
class Retention:
    """Count rows that survive the active minimum, and the splits of those cells."""

    presence: tuple[PresenceCount, ...]
    flows: tuple[FlowCount, ...]
    presence_splits: tuple[SplitCount, ...]
    flow_splits: tuple[SplitCount, ...]
    withheld_presence_rows: int
    withheld_flow_rows: int
    parameter_set: str
    minimum: int


@dataclass(frozen=True)
class FrameCell:
    """One frame cell the caller supplies. This task does not build geography."""

    cell: int
    flow_cell: int
    zone: str
    resolution: int
    municipality: str


@dataclass(frozen=True)
class ZoneStock:
    """Typed zone aggregates. Counts are people, never person rows."""

    zone: str
    family_office: Decimal
    family_shift: Decimal
    family_outdoor: Decimal
    family_not_working: Decimal
    family_student: Decimal
    labour_outdoor_home: Decimal
    visitors: Decimal
    jobs_office: Decimal
    jobs_shift: Decimal
    jobs_outdoor: Decimal


@dataclass(frozen=True)
class LabourPlacement:
    """Aggregate labour-accommodation workers already placed at an employer zone."""

    home_zone: str
    job_zone: str
    activity: str
    count: Decimal


@dataclass(frozen=True)
class TravelCost:
    """Free-flow minutes between two zones."""

    origin_zone: str
    destination_zone: str
    minutes: Decimal


@dataclass(frozen=True)
class CellWeight:
    """Supplied weight of one kind of place in one cell of a zone."""

    zone: str
    cell: int
    kind: str
    weight: Decimal


@dataclass(frozen=True)
class CategoryWeight:
    """Attraction of one category group in one cell. No venue key."""

    cell: int
    category: str
    weight: Decimal


@dataclass(frozen=True)
class ShapeWeight:
    """Pooled hour-of-day shape for one category and base day. No venue shape."""

    category: str
    day_type: str
    hour: int
    weight: Decimal


@dataclass(frozen=True)
class SeasonFactor:
    """One cube-season multiplier applied to visitor counts only."""

    season: str
    factor: Decimal


class BoundSeasons(tuple[SeasonFactor, ...]):
    """Season factors still bound to the calibration they were resolved from.

    A plain tuple of ``SeasonFactor`` rows is an unbound invented input; this
    subclass carries the twelve month shares, the ``(source, manifest, share)``
    digest triple, the source payload the resolution read and the calendar
    year of the ``season_factors`` resolution so build admission can re-check
    the whole resolved calibration before the factors are used.
    """

    shares: tuple[Fraction, ...]
    digests: tuple[str, ...]
    year: int | None
    payload: bytes

    def __new__(
        cls,
        factors: Sequence[SeasonFactor],
        shares: tuple[Fraction, ...],
        digests: tuple[str, ...],
        year: int | None = None,
        payload: bytes = b"",
    ) -> Self:
        instance = super().__new__(cls, tuple(factors))
        instance.shares = shares
        instance.digests = digests
        instance.year = year
        instance.payload = payload
        return instance


EMPTY_SEASONS = BoundSeasons((), (), ())


@dataclass(frozen=True)
class SourceChain:
    """Provenance for one admitted aggregate. Fixtures are visibly invented."""

    publisher: str
    dataset: str
    licence: str
    retrieval_date: str
    sha256: str
    basis: str
    payload: bytes
    source_id: str = ""


@dataclass(frozen=True)
class Schedule:
    """Clocks read from the calibration manifest. Minutes from midnight, or a duration."""

    morning_start: int
    afternoon_start: int
    evening_start: int
    late_start: int
    school_start: int
    school_end: int
    friday_prayer_start: int
    friday_closure_minutes: int


@dataclass(frozen=True)
class AgeCount:
    """One age category on the source's own municipality, before under-15 is folded."""

    label: str
    count: Decimal
    municipality: str = "muni-north"


@dataclass(frozen=True)
class GenderCount:
    """One gender category on the source's own municipality."""

    label: str
    count: Decimal
    municipality: str = "muni-north"


@dataclass(frozen=True)
class NationalityCount:
    """Counts by nationality group and zone. Not a person row."""

    zone: str
    group: str
    count: Decimal


@dataclass(frozen=True)
class Calibration:
    """Caller-supplied parameters. Slice S1 values are not filled in here."""

    trip_rate_office: Decimal
    trip_rate_shift: Decimal
    trip_rate_outdoor: Decimal
    trip_rate_resident: Decimal
    trip_rate_student: Decimal
    trip_rate_visitor: Decimal
    friday_factor: Decimal
    saturday_factor: Decimal
    attraction: tuple[CategoryWeight, ...]
    work_beta: Decimal
    discretionary_beta: Decimal
    panel_penetration: Decimal
    expansion_cap: Decimal
    summer_resident_absence: Decimal
    summer_discretionary_proxy: Decimal
    ramadan_evening_factor: Decimal
    split_shift_share: Decimal
    national_day_trip_factor: Decimal | None
    shapes: tuple[ShapeWeight, ...]


@dataclass(frozen=True)
class EventNumbers:
    """Numeric event entries. They stay out of the committed manifest."""

    attendance: Decimal
    start_slot: int
    end_slot: int
    arrival_slots: int
    departure_slots: int


@dataclass(frozen=True)
class PlantedRecord:
    """A specimen the generator must refuse. Production requests leave this empty."""

    kind: str
    sector: str = ""
    fields: tuple[str, ...] = ()


@dataclass(frozen=True)
class BuildMetadata:
    """Reproducible bundle metadata. ``produced_at`` is not the wall clock."""

    seed: str
    produced_at: str
    reference_period: str
    observation_start: str
    observation_end: str
    contract_revision: str = "1"


@dataclass(frozen=True)
class HalfHourPresence:
    """Expected people of one activity segment in one cell and half-hour."""

    cell: int
    day_type: str
    season: str
    slot: int
    activity: str
    people: Decimal


@dataclass(frozen=True)
class TripStart:
    """Person trips starting in one half-hour, before the hourly sum."""

    origin_flow: int
    destination_flow: int
    day_type: str
    season: str
    slot: int
    trips: Decimal
    visitor: bool = False
    origin_zone: str = ""


@dataclass(frozen=True)
class SituationValue:
    """Mean of the hourly presence values inside one dial window. Not a feed row."""

    name: str
    cell: int
    day_type: str
    summer: bool
    segment: str
    value: Decimal


@dataclass(frozen=True)
class CalibrationFit:
    """One F21 outcome. The gap is in percentage points of shares."""

    category: str
    day_type: str
    gap: Fraction
    tolerance: Fraction
    passed: bool


@dataclass(frozen=True)
class PresenceRequest:
    """Closed inputs of one presence build. Person rows are not a field."""

    rules_path: Path
    gate_record: Mapping[str, object]
    manifest_path: Path
    events_path: Path
    frame: tuple[FrameCell, ...]
    stocks: tuple[ZoneStock, ...]
    labour: tuple[LabourPlacement, ...]
    costs: tuple[TravelCost, ...]
    calibration: Calibration
    nationality: tuple[NationalityCount, ...]
    age_chain: SourceChain
    events: dict[str, EventNumbers]
    metadata: BuildMetadata
    cell_weights: tuple[CellWeight, ...] = ()
    nationality_groups: tuple[str, ...] | None = None
    arrivals_chain: SourceChain | None = None
    plant_cells: frozenset[int] = frozenset()
    plants: tuple[PlantedRecord, ...] = ()
    protected_total: Decimal | None = None
    schedule_parts: tuple[Decimal, ...] | None = None
    visitor_seasons: BoundSeasons = EMPTY_SEASONS


PresenceKey = tuple[int, str, bool, int]
FlowKey = tuple[int, int, str, bool, int]
ComputationKey = tuple[str, str, int, str]
EventKey = tuple[str, str, int]
PeopleParts = Mapping[str, Mapping[str, Decimal]]


@dataclass(frozen=True)
class AggregateSplits:
    """Admitted hourly source splits, already expanded; never drawn again."""

    presence: tuple[SplitCount, ...]
    flows: tuple[SplitCount, ...]


@dataclass(frozen=True)
class HourlyAggregates:
    """C1 producer/finalizer seam; count rows already carry panel and expanded counts.

    Presence expanded counts are persons; flow expanded counts are person-trips.
    Contribution maps retain pre-panel persons/person-trips inside the custodian.
    """

    presence: tuple[PresenceCount, ...]
    flows: tuple[FlowCount, ...]
    home_people: Mapping[PresenceKey, PeopleParts]
    flow_people: Mapping[FlowKey, PeopleParts]
    computed: frozenset[ComputationKey]
    event_grid: Mapping[EventKey, Decimal]
    half_hours: tuple[HalfHourPresence, ...]
    dropped_zones: tuple[str, ...]
    withheld_flow_rows: int
    aggregate_splits: AggregateSplits | None = None
