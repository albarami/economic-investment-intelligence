"""Closed aggregate types for the movement generator. No person or device key."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Context, Decimal
from enum import Enum
from fractions import Fraction
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Self

from eii_custodian.mobility.dated import EMPTY_EVENTS, BoundEvents

if TYPE_CHECKING:
    from eii_custodian.mobility.cache_admission import (
        BusynessCacheSpec,
        WeatherCacheSpec,
        WeatherSource,
    )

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
# Whether residents of each kind of home take the summer absence. Section 3.1 of
# document 05 names family housing; that institutions follow it is a proposal.
HOME_KINDS = {
    "family_housing": True,
    "labour_accommodation": False,
    "institution": True,
}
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

# Government working hours of section 12.5: every season, and Ramadan [S22, S27].
GOVERNMENT_WORK = 7 * 60, 14 * 60
GOVERNMENT_RAMADAN_WORK = 9 * 60, 14 * 60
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
    # Must be zero. Use LabourPlacement with the employer's job zone.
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


@dataclass(frozen=True, slots=True, repr=False)
class HomeZoneCount:
    """Whole people of the sector other by home zone and kind of home. No job."""

    home_zone: str
    housing: str
    people: int

    def __repr__(self) -> str:
        return ""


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
class CategoryLevel:
    """One group level for timing, independent of its cells and place counts."""

    category: str
    level: Decimal


@dataclass(frozen=True)
class ShapeWeight:
    """Pooled hour-of-day shape for one category and base day. No venue shape."""

    category: str
    day_type: str
    hour: int
    weight: Decimal
    pooled: bool | None = None
    kept_venues: int | None = None
    minimum: int | None = None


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
    outdoor_ban_start: int
    outdoor_ban_end: int
    ramadan_work_minutes: int
    # Closed to large vehicles inside Doha, in the order of the day [S26].
    large_vehicle_windows: tuple[tuple[int, int], ...]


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
class CacheEntry:
    """One public-cache member: name and expected SHA-256 hex."""

    name: str
    sha256: str


@dataclass(frozen=True)
class VerifiedPublicCache:
    """Name-sorted verified membership and immutable bytes, never a scenario seal."""

    members: tuple[CacheEntry, ...]
    dependencies: tuple[CacheEntry, ...]
    public_cache_identity: str
    contents: tuple[tuple[str, bytes], ...]

    def __post_init__(self) -> None:
        import hashlib
        from pathlib import PurePosixPath

        from eii_custodian.mobility.hourly import public_cache_identity

        entries = (*self.members, *self.dependencies)
        if (
            not self.members
            or not self.dependencies
            or self.members != tuple(sorted(self.members, key=lambda e: e.name))
            or self.dependencies
            != tuple(sorted(self.dependencies, key=lambda e: e.name))
            or public_cache_identity(entries) != self.public_cache_identity
            or len(self.contents) != len(entries)
        ):
            raise MobilityRefusal("cache_identity_mismatch")
        bodies = dict(self.contents)
        if len(bodies) != len(entries):
            raise MobilityRefusal("cache_identity_mismatch")
        for entry in entries:
            path = PurePosixPath(entry.name)
            if (
                len(path.parts) < 2
                or path.parts[0] not in {"repo", "cache"}
                or ".." in path.parts
                or path.as_posix() != entry.name
                or ":" in entry.name
                or "\\" in entry.name
                or type(bodies.get(entry.name)) is not bytes
                or hashlib.sha256(bodies[entry.name]).hexdigest() != entry.sha256
            ):
                raise MobilityRefusal("cache_identity_mismatch")

    def read(self, name: str) -> bytes:
        """Consume the admitted bytes even if the underlying cache later changes."""
        for key, body in self.contents:
            if key == name:
                return body
        raise MobilityRefusal("cache_identity_mismatch")


@dataclass(frozen=True)
class SeasonalProfiles:
    """Typical local hourly temperatures by season. No calendar date survives."""

    regular: tuple[Decimal, ...]
    summer: tuple[Decimal, ...]

    def for_season(self, season: str) -> tuple[Decimal, ...]:
        """Ramadan and the event days take the regular profile."""
        if season == "summer":
            return self.summer
        return self.regular


@dataclass(frozen=True)
class WeatherConstants:
    """The two manifest weather constants, ranges and declared sweeps."""

    heat_threshold: Decimal
    threshold_range: tuple[Decimal, Decimal]
    threshold_sweep: tuple[Decimal, ...]
    heat_reduction: Decimal
    reduction_range: tuple[Decimal, Decimal]
    reduction_sweep: tuple[Decimal, ...]


@dataclass(frozen=True)
class WeatherInput:
    """The cube's weather input: profiles and the two manifest constants."""

    profiles: SeasonalProfiles
    heat_threshold: Decimal
    heat_reduction: Decimal


class BoundShapes(tuple[ShapeWeight, ...]):
    """Hourly rows and their replay inputs, held independently of row ordering."""

    cache: VerifiedPublicCache
    public_cache_identity: str
    busyness_spec: BusynessCacheSpec
    weather_spec: WeatherCacheSpec | Literal["off"]
    projection: CacheEntry
    weather_source: WeatherSource | None
    weather_status: Literal["used", "off"]
    weather: WeatherInput | None
    weather_constants: WeatherConstants | None

    def __new__(
        cls,
        rows: tuple[ShapeWeight, ...],
        cache: VerifiedPublicCache,
        busyness_spec: BusynessCacheSpec,
        weather_spec: WeatherCacheSpec | Literal["off"],
        weather_source: WeatherSource | None,
        weather: WeatherInput | None = None,
        weather_constants: WeatherConstants | None = None,
    ) -> Self:
        instance = super().__new__(cls, rows)
        instance.cache = cache
        instance.public_cache_identity = cache.public_cache_identity
        instance.busyness_spec = busyness_spec
        instance.weather_spec = weather_spec
        instance.projection = busyness_spec.projection
        instance.weather_source = weather_source
        instance.weather = weather
        instance.weather_constants = weather_constants
        instance.weather_status = "off" if weather_spec == "off" else "used"
        return instance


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
    category_levels: tuple[CategoryLevel, ...]
    shape_binding: BoundShapes | None = None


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
    """Person trips starting in one half-hour, before the hourly sum.

    ``home_zone`` is where the people live. A way back starts somewhere else.
    """

    origin_flow: int
    destination_flow: int
    day_type: str
    season: str
    slot: int
    trips: Decimal
    visitor: bool = False
    origin_zone: str = ""
    destination_zone: str = ""
    home_zone: str = ""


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
    dated_events: BoundEvents = EMPTY_EVENTS
    home_zone: tuple[HomeZoneCount, ...] = ()
    public_cache: VerifiedPublicCache | None = None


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


@dataclass(frozen=True)
class BusynessRow:
    """One ``pub_venue_busyness`` row. A relative index, never a people count."""

    place_id: str
    day_of_week: str
    hour: int
    busyness_index: int
    retrieved_on: str
    provider_updated_on: str | None
    source_id: str


@dataclass(frozen=True)
class VenueGroupLink:
    """One reviewed venue-to-category-group link. ``other`` is a valid group."""

    place_id: str
    category_group: str


@dataclass(frozen=True)
class PooledDayShape:
    """One pooled shape for a category group and base day type.

    ``shares`` is the MTH-92 comparison form and sums to one. ``weights`` is the
    SYN-86 generator form, the share times the structural hour count, mean one.
    ``pooled`` is False for the flat fallback; a fallback shape is never a
    Public anchor and must not be compared by F21.
    """

    category: str
    day_type: str
    shares: tuple[Fraction, ...]
    weights: tuple[Fraction, ...]
    kept_venues: int
    pooled: bool


@dataclass(frozen=True)
class PooledShapes:
    """The one pooled result. No venue key and no venue-day shape survives.

    ``lineage`` carries the (entry key, status) pairs of the pooling inputs;
    ``input_entry`` names the cache member the rows were read from and
    ``retrieved_on`` their retrieval dates. ``pooled_shape_weights`` refuses
    a result whose provenance is missing or inconsistent.
    """

    days: tuple[PooledDayShape, ...]
    minimum: int
    source_ids: tuple[str, ...]
    lineage: tuple[tuple[str, str], ...]
    input_entry: CacheEntry | None
    retrieved_on: tuple[str, ...]

    def day(self, category: str, day_type: str) -> PooledDayShape | None:
        for row in self.days:
            if row.category == category and row.day_type == day_type:
                return row
        return None


@dataclass(frozen=True)
class WeatherHourly:
    """The ``hourly`` member of the validated weather payload: UTC stamps."""

    time: tuple[str, ...]
    temperature_2m: tuple[float, ...]


@dataclass(frozen=True)
class WeatherUnits:
    """The ``hourly_units`` member of the validated weather payload."""

    time: str
    temperature_2m: str


@dataclass(frozen=True)
class ValidatedWeather:
    """The shape ``validate_weather`` returns, admitted as a typed input."""

    source_id: str
    requested_coordinates: tuple[float, float]
    provider_coordinates: tuple[float, float]
    hourly: WeatherHourly
    hourly_units: WeatherUnits
    timezone: str
    utc_offset_seconds: int
    attribution: str
    licence_basis: str
    release_tables: tuple[str, ...]


@dataclass(frozen=True)
class WeatherHistoryRule:
    """The slice S1 history rule. Absent years or location refuse the build."""

    years: tuple[int, ...] | None
    location: tuple[Decimal, Decimal] | None


@dataclass(frozen=True)
class ArrivalsAnchor:
    """One source table's categories summed on its own geography and period."""

    source: SourceChain
    table: str
    period: str
    geography: str
    period_start: str
    period_end: str
    categories: tuple[tuple[str, Decimal], ...]

    @property
    def total(self) -> Decimal:
        """Public arrivals, a flow; never a person stock or a movement denominator."""
        total = Decimal(0)
        for _category, count in self.categories:
            total = EXACT.add(total, count)
        return total
