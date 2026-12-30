"""Visitor season, municipal share and the annual cross-check.

The hashed payload is UTF-8 JSON. Object keys are sorted, separators are a
comma and a colon with no spaces, and a list is ordered by venue key or
municipality code, then period, then indicator or facility type. Shares and
factors stay exact rationals until a Decimal is built for the cube.
"""

from __future__ import annotations

import calendar
import hashlib
import json
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Context, Decimal, localcontext
from fractions import Fraction
from pathlib import Path

from eii_custodian.mobility.inputs import (
    _document_after_guard,
    _lookup,
    _yaml_document,
)
from eii_custodian.mobility.models import (
    S1_UNWRITTEN,
    BoundSeasons,
    CalibrationFit,
    CellWeight,
    FrameCell,
    MobilityRefusal,
    SeasonFactor,
    SourceChain,
)
from eii_custodian.publicdata.additions.common import (
    AdditionError,
    FamilyParse,
    parse_period_value,
)

MONTHS = 12
SEASONS = ("regular", "summer", "ramadan")
HOTEL_SOURCE = "hotels_muni/"
HOTEL_TYPES = frozenset({"Hotels", "Hotel Apartments"})
NAME_FIELDS = frozenset({"name", "name_en", "name_ar", "region", "place_id"})
KEPT_VISIT = (
    "indicator",
    "licence_basis",
    "licence_id",
    "method",
    "period",
    "publisher",
    "retrieved_utc",
    "sha256",
    "source_key",
    "value",
    "venue_key",
    "venue_kind",
)
KEPT_HOTEL = (
    "facility_count",
    "facility_type",
    "licence_basis",
    "licence_id",
    "method",
    "municipality_code",
    "period",
    "publisher",
    "retrieved_utc",
    "sha256",
    "source_key",
)
ROOM_KEY = "mob.rooms_per_hotel_facility"
GUEST_KEY = "mob.guests_per_occupied_room"
VISITOR_KEYS = (
    "mob.hotel_occupancy",
    "mob.visitor_month_shape",
    "mob.visitor_share_by_municipality",
    "sched.summer_end",
    "sched.summer_start",
)
SCORECARD_SECTIONS = ("calibration", "cross_check", "hold_out")
SCORECARD_IDS = frozenset({"F19", "F20", "F21", "X1", "H1", "H2", "H3"})
ROW_FIELDS = frozenset(
    {
        "classification",
        "identifier",
        "kind",
        "source_anchors",
        "target",
        "tie_rule",
        "tolerance",
        "year",
    }
)
REQUIRED_FIELDS = frozenset(
    {"identifier", "target", "kind", "source_anchors", "tolerance"}
)
MONTH_NUMBERS = {
    "january": 1,
    "february": 2,
    "march": 3,
    "april": 4,
    "may": 5,
    "june": 6,
    "july": 7,
    "august": 8,
    "september": 9,
    "october": 10,
    "november": 11,
    "december": 12,
}
PUBLIC_LABEL = ("Public", "observed", "calculated")
SIMULATED_LABEL = ("Simulated", "observed", "")
CHECK_CAVEAT = "seasonal_shape_only"
DECIMAL_CONTEXT = Context(prec=28, rounding=ROUND_HALF_EVEN)


@dataclass(frozen=True)
class Figure:
    """One emitted number with its subject and its two status fields."""

    subject_kind: str
    subject_key: str
    value: Fraction
    provenance: str
    evidence: str
    caveat: str


@dataclass(frozen=True)
class Projection:
    """Name-free rows and the chain whose payload is those rows."""

    rows: tuple[Mapping[str, object], ...]
    chain: SourceChain


@dataclass(frozen=True)
class MonthShape:
    """Twelve shares in month order, with the digests they were resolved under."""

    shares: tuple[Fraction, ...]
    figures: tuple[Figure, ...]
    provenance: str
    evidence: str
    caveat: str
    digests: tuple[str, ...]
    payload: bytes = b""


@dataclass(frozen=True)
class GapResult:
    """Largest absolute monthly gap and the test-result fact."""

    gap: Fraction
    passed: bool
    ran: bool
    provenance: str
    evidence: str
    caveat: str
    public_provenance: str
    public_evidence: str
    public_caveat: str
    simulated_provenance: str
    simulated_evidence: str
    simulated_caveat: str
    simulated_shares: tuple[Fraction, ...]


@dataclass(frozen=True)
class SeasonFactors:
    """Exact season factors, and the Decimal copies the cube can store."""

    regular: Fraction
    summer: Fraction
    ramadan: Fraction
    decimal_factors: BoundSeasons


@dataclass(frozen=True)
class RoomGuest:
    """The two ASSUMED entries, read from one manifest."""

    rooms: Fraction
    guests: Fraction
    manifest_sha256: str


@dataclass(frozen=True)
class RoomGuestCarry:
    """A typed copy of the two entries. It must match the manifest bytes."""

    rooms: Fraction
    guests: Fraction
    manifest_sha256: str


@dataclass(frozen=True)
class VisitorLevels:
    """Zone visitors, lodging weights, shares and the fallback municipalities."""

    zone_visitors: tuple[tuple[str, Fraction], ...]
    cell_visitors: tuple[tuple[str, int, Fraction], ...]
    cell_weights: tuple[CellWeight, ...]
    supply_shares: tuple[tuple[str, Fraction], ...]
    simulated_shares: tuple[tuple[str, Fraction], ...]
    fallback_codes: tuple[str, ...]
    figures: tuple[Figure, ...]
    digests: tuple[str, ...]


@dataclass(frozen=True)
class ShareCheck:
    """F20. Municipal shares match exactly, or the row says they do not."""

    rows: tuple[tuple[str, Fraction, Fraction], ...]
    matched: bool
    passed: bool
    ran: bool


@dataclass(frozen=True)
class HealthZones:
    """Latest-year patient visits summed by zone. Not a simulated figure."""

    period: str
    totals: tuple[tuple[str, Fraction], ...]
    digests: tuple[str, ...]


@dataclass(frozen=True)
class ZonePresence:
    """Simulated annual mean presence of one zone, with its period label."""

    zone: str
    period: str
    value: Fraction


@dataclass(frozen=True)
class AnnualCrossCheck:
    """Coefficient, tolerance outcome and run flag. No paired zone values."""

    coefficient: Decimal
    passed: bool
    ran: bool


@dataclass(frozen=True)
class ScorecardRow:
    """One scorecard row. A null tolerance is unwritten."""

    identifier: str
    target: str
    kind: str
    source_anchors: tuple[tuple[str, str], ...]
    tolerance: Fraction | None
    tie_rule: str
    year: int | None
    classification: str


@dataclass(frozen=True)
class Scorecard:
    """Calibration, cross-check and hold-out rows remain separate."""

    calibration: tuple[ScorecardRow, ...]
    cross_check: tuple[ScorecardRow, ...]
    hold_out: tuple[ScorecardRow, ...] = ()


@dataclass(frozen=True)
class ReportRow:
    """One scorecard line: anchors, target, result, whether it ran, outcome."""

    source_anchors: tuple[str, ...]
    target: str
    classification: str
    result: str
    ran: bool
    passed: bool | None


@dataclass(frozen=True)
class CalibrationReport:
    """Calibration and cross-check stay in separate sections."""

    calibration: tuple[ReportRow, ...]
    cross_check: tuple[ReportRow, ...]


def seasonal_gap(
    public: Sequence[Fraction],
    simulated: Sequence[Fraction],
    tolerance: Fraction | None,
) -> GapResult:
    """Largest absolute monthly gap. Passes when the gap is at most the tolerance."""
    if type(tolerance) is not Fraction:
        raise MobilityRefusal("missing_calibration")
    public_shares = _as_shares(public)
    simulated_shares = _as_shares(simulated)
    gap = max(
        abs(left - right)
        for left, right in zip(public_shares, simulated_shares, strict=True)
    )
    return GapResult(
        gap=gap,
        passed=gap <= tolerance,
        ran=True,
        provenance="",
        evidence="",
        caveat=CHECK_CAVEAT,
        public_provenance=PUBLIC_LABEL[0],
        public_evidence=PUBLIC_LABEL[1],
        public_caveat=PUBLIC_LABEL[2],
        simulated_provenance=SIMULATED_LABEL[0],
        simulated_evidence=SIMULATED_LABEL[1],
        simulated_caveat=SIMULATED_LABEL[2],
        simulated_shares=simulated_shares,
    )


def project_venue_visits(
    parsed: FamilyParse, crosswalk: Sequence[Mapping[str, str]]
) -> Projection:
    """Drop names and place fields. Keep the reviewed venue key and the value."""
    if parsed.table != "pub_venue_visits":
        raise MobilityRefusal("wrong_series")
    projected = tuple(
        _project_visit(row, crosswalk) for row in sorted(parsed.rows, key=_sort_key)
    )
    if not projected:
        raise MobilityRefusal("missing_calibration")
    _one_lineage_hash(projected)
    return Projection(projected, _chain(projected))


def project_hotels(parsed: Sequence[Mapping[str, object]]) -> Projection:
    """Keep the hotel fields. A broken lineage, year or duplicate refuses."""
    if not parsed:
        raise MobilityRefusal("missing_calibration")
    projected = tuple({key: row.get(key) for key in KEPT_HOTEL} for row in parsed)
    _one_lineage_hash(projected)
    _hotel_periods(projected)
    return Projection(projected, _chain(projected))


def month_shape(
    rows: Sequence[Mapping[str, object]], chain: SourceChain, manifest: Path
) -> MonthShape:
    """Mean of each month's share of its year, over the manifest's years."""
    for row in rows:
        _refuse_names(row)
    admitted = admit_rows(chain)
    for row in admitted:
        _refuse_names(row)
        _require_visit(row, "museum_or_exhibition", "visitors")
    years = read_complete_years(manifest)
    by_period: dict[tuple[int, int], list[int]] = defaultdict(list)
    for row in admitted:
        period = _text(row, "period")
        parsed = _year_month(period)
        if parsed is None:
            raise MobilityRefusal("missing_calibration")
        if parsed[0] not in years:
            continue
        amount = _whole(row, "value")
        if amount < 0:
            raise MobilityRefusal("negative_count")
        by_period[parsed].append(amount)
    totals = [Fraction(0) for _ in range(MONTHS)]
    for year in years:
        month_sums: list[int] = []
        for month in range(1, MONTHS + 1):
            values = by_period.get((year, month))
            if not values:
                raise MobilityRefusal("missing_month")
            month_sums.append(sum(values))
        year_total = sum(month_sums)
        if year_total == 0:
            raise MobilityRefusal("missing_calibration")
        for index, amount in enumerate(month_sums):
            totals[index] += Fraction(amount, year_total)
    shares = tuple(item / len(years) for item in totals)
    if sum(shares, Fraction(0)) != 1:
        raise MobilityRefusal("shape_not_partition")
    figures = tuple(
        Figure(
            "national",
            f"month-{index + 1:02d}",
            share,
            PUBLIC_LABEL[0],
            PUBLIC_LABEL[1],
            PUBLIC_LABEL[2],
        )
        for index, share in enumerate(shares)
    )
    return MonthShape(
        shares,
        figures,
        PUBLIC_LABEL[0],
        PUBLIC_LABEL[1],
        PUBLIC_LABEL[2],
        (chain.sha256, _file_sha(manifest), share_digest(shares)),
        chain.payload,
    )


def season_factors(shape: object, manifest: Path, card: Scorecard) -> SeasonFactors:
    """Mean daily rate over summer days, and over the other days, divided by L.

    The shares must arrive as the ``MonthShape`` this manifest resolved: its
    first digest is the source payload's own hash, its second the manifest's
    own hash and its third the canonical hash of those shares. Shares
    detached from that binding, or a substituted manifest, refuse.
    """
    if (
        type(shape) is not MonthShape
        or len(shape.digests) != 3
        or shape.digests[1] != _file_sha(manifest)
    ):
        raise MobilityRefusal("source_hash")
    shares = _partition(shape.shares)
    if (
        type(shape.payload) is not bytes
        or shape.digests[0] != hashlib.sha256(shape.payload).hexdigest()
    ):
        raise MobilityRefusal("source_hash")
    if shape.digests[2] != share_digest(shares):
        raise MobilityRefusal("source_hash")
    window = read_summer_window(manifest)
    year = _bound_year(card)
    regular, summer = _factor_pair(shares, window, year)
    decimals = BoundSeasons(
        tuple(
            SeasonFactor(season, fraction_to_decimal(value))
            for season, value in (
                ("regular", regular),
                ("summer", summer),
                ("ramadan", regular),
            )
        ),
        shape.shares,
        shape.digests,
        year,
        shape.payload,
    )
    return SeasonFactors(regular, summer, regular, decimals)


def simulated_month_shape(
    daily_by_season: Mapping[str, Fraction], manifest: Path, card: Scorecard
) -> MonthShape:
    """Each month's share of the year's visitor-days. Ramadan has no calendar days."""
    daily = _daily_levels(daily_by_season)
    window = read_summer_window(manifest)
    year = _bound_year(card)
    if year < 1:
        raise MobilityRefusal("missing_calibration")
    totals = [Fraction(0) for _ in range(MONTHS)]
    for month in range(1, MONTHS + 1):
        for day in range(1, calendar.monthrange(year, month)[1] + 1):
            season = "summer" if _in_window(month, day, window) else "regular"
            totals[month - 1] += daily[season]
    shares = _as_shares(totals)
    return MonthShape(
        shares,
        (),
        SIMULATED_LABEL[0],
        SIMULATED_LABEL[1],
        SIMULATED_LABEL[2],
        (_file_sha(manifest),),
    )


def read_room_guest(
    path: Path,
    *,
    refused_keys: frozenset[str] = S1_UNWRITTEN,
    carry: RoomGuestCarry | None = None,
) -> RoomGuest:
    """Read the two ASSUMED entries. The default key set still refuses them."""
    return _read_room_guest(path, refused_keys, carry)


def visitor_levels(
    hotels: SourceChain,
    occupancy: SourceChain | None,
    manifest: Path,
    frame: tuple[FrameCell, ...],
    places: Sequence[Mapping[str, object]],
    *,
    refused_keys: frozenset[str] = S1_UNWRITTEN,
    carry: RoomGuestCarry | None = None,
    venue_keys: frozenset[str],
) -> VisitorLevels:
    """Municipal level from hotel supply, then an equal share per place used."""
    if occupancy is None:
        raise MobilityRefusal("missing_calibration")
    if hotels.publisher == "" or hotels.licence == "" or hotels.retrieval_date == "":
        raise MobilityRefusal("missing_calibration")
    hotel_rows = admit_rows(hotels)
    _one_lineage_hash(hotel_rows)
    _require_hotel_source(hotels, hotel_rows)
    _hotel_periods(hotel_rows)
    occupied = _occupancy(occupancy)
    assumed = _read_room_guest(manifest, refused_keys, carry)
    counted = _place_counts(places)
    located = _frame_index(frame)
    supplies = _hotel_supply(hotel_rows, located)
    levels, fallback = _allocate(
        supplies, occupied, assumed.rooms, assumed.guests, counted, located
    )
    return _level_result(
        levels, supplies, fallback, hotels, occupancy, manifest, venue_keys
    )


def municipal_share_check(
    simulated: Mapping[str, Fraction], target: Mapping[str, Fraction]
) -> ShareCheck:
    """F20. Shares of visitors and of hotel supply are equal as rationals."""
    if set(simulated) != set(target) or not simulated:
        raise MobilityRefusal("missing_calibration")
    rows = tuple(
        (code, Fraction(simulated[code]), Fraction(target[code]))
        for code in sorted(simulated)
    )
    matched = all(left == right for _code, left, right in rows)
    return ShareCheck(rows, matched, matched, True)


def health_visits_by_zone(
    rows: Sequence[Mapping[str, object]],
    chain: SourceChain,
    mapping: Sequence[Mapping[str, str]],
) -> HealthZones:
    """Sum the latest annual patient visits by the reviewed centre zone."""
    for row in rows:
        _refuse_names(row)
    admitted = admit_rows(chain)
    for row in admitted:
        _refuse_names(row)
        _require_visit(row, "health_centre", "patient_visits")
        if _year_text(_text(row, "period")) is None:
            raise MobilityRefusal("not_annual")
    links = _centre_links(mapping)
    period = max(_text(row, "period") for row in admitted)
    totals: dict[str, Fraction] = defaultdict(lambda: Fraction(0))
    for row in admitted:
        if _text(row, "period") != period:
            continue
        venue = _text(row, "venue_key")
        zone = links.get(venue)
        if zone is None:
            raise MobilityRefusal("unmapped_centre")
        count = _whole(row, "value")
        if count < 0:
            raise MobilityRefusal("negative_count")
        totals[zone] += Fraction(count)
    ordered = tuple(sorted(totals.items()))
    return HealthZones(period, ordered, (chain.sha256,))


def annual_crosscheck(
    health: HealthZones,
    presence: Sequence[ZonePresence],
    tolerance: Fraction | None,
) -> AnnualCrossCheck:
    """Spearman correlation with average ranks. A constant series is undefined."""
    if type(tolerance) is not Fraction:
        raise MobilityRefusal("missing_calibration")
    centre_zones = {zone for zone, _value in health.totals}
    kept: dict[str, Fraction] = {}
    seen: set[str] = set()
    for row in sorted(presence, key=lambda item: item.zone):
        if type(row.value) is not Fraction or row.value < 0:
            raise MobilityRefusal("missing_calibration")
        if row.zone in seen:
            raise MobilityRefusal("missing_calibration")
        seen.add(row.zone)
        if row.period != health.period:
            raise MobilityRefusal("mixed_period")
        if row.zone not in centre_zones:
            continue
        kept[row.zone] = row.value
    if any(zone not in kept for zone in centre_zones):
        raise MobilityRefusal("missing_calibration")
    if len(kept) < 2:
        raise MobilityRefusal("undefined_correlation")
    zones = tuple(sorted(kept))
    present = tuple(kept[zone] for zone in zones)
    paired_visits = tuple(dict(health.totals)[zone] for zone in zones)
    if len(set(paired_visits)) < 2 or len(set(present)) < 2:
        raise MobilityRefusal("undefined_correlation")
    coefficient = _pearson(_average_ranks(paired_visits), _average_ranks(present))
    limit = fraction_to_decimal(tolerance)
    return AnnualCrossCheck(coefficient, coefficient >= limit, True)


def load_scorecard(path: Path) -> Scorecard:
    """Read closed sections. An unknown identifier or missing field is refused."""
    document = _yaml_document(path)
    if not isinstance(document, dict):
        raise MobilityRefusal("missing_calibration")
    # Retain the original closed format for existing calibration-only callers.
    # The complete scorecard adds one separately checked hold-out section.
    if set(document) not in (
        set(SCORECARD_SECTIONS),
        set(SCORECARD_SECTIONS) - {"hold_out"},
    ):
        raise MobilityRefusal("missing_calibration")
    rows = {
        section: _scorecard_rows(document[section], section)
        for section in SCORECARD_SECTIONS
        if section in document
    }
    calibration = rows["calibration"]
    cross_check = rows["cross_check"]
    if tuple(row.identifier for row in calibration) != ("F19", "F20", "F21"):
        raise MobilityRefusal("unknown_enum")
    if tuple(row.identifier for row in cross_check) != ("X1",):
        raise MobilityRefusal("unknown_enum")
    hold_out = rows.get("hold_out", ())
    if "hold_out" in rows and tuple(row.identifier for row in hold_out) != (
        "H1",
        "H2",
        "H3",
    ):
        raise MobilityRefusal("unknown_enum")
    return Scorecard(calibration, cross_check, hold_out)


def require_tolerance(card: Scorecard, identifier: str) -> Fraction:
    """Return one tolerance. A null tolerance is the owner's unwritten value."""
    row = scorecard_row(card, identifier)
    if row.tolerance is None:
        raise MobilityRefusal("missing_calibration")
    return row.tolerance


def _bound_year(card: Scorecard) -> int:
    """The year named on the F19 row. A missing year refuses."""
    year = scorecard_row(card, "F19").year
    if year is None:
        raise MobilityRefusal("missing_calibration")
    return year


def scorecard_row(card: Scorecard, identifier: str) -> ScorecardRow:
    """One known row. Any other identifier is refused."""
    if identifier not in SCORECARD_IDS:
        raise MobilityRefusal("unknown_enum")
    for row in (*card.calibration, *card.cross_check, *card.hold_out):
        if row.identifier == identifier:
            return row
    raise MobilityRefusal("unknown_enum")


def calibration_report(
    card: Scorecard,
    *,
    f19: GapResult | None,
    f20: ShareCheck | None,
    fallback_count: int | None,
    x1: AnnualCrossCheck | None,
    f21: CalibrationFit | None = None,
) -> CalibrationReport:
    """Two sections. An unrun check has no pass or fail."""
    f19_row = scorecard_row(card, "F19")
    f20_row = scorecard_row(card, "F20")
    f21_row = scorecard_row(card, "F21")
    x1_row = scorecard_row(card, "X1")
    calibration = (
        _report_row(f19_row, None if f19 is None else str(f19.gap), f19),
        _report_row(f20_row, None if f20 is None else str(f20.matched), f20),
        ReportRow(
            _anchor_text(f20_row),
            "municipalities with hotels and no lodging place",
            "",
            "" if fallback_count is None else str(fallback_count),
            fallback_count is not None,
            None,
        ),
        _report_row(
            f21_row,
            None if f21 is None else str(f21.gap),
            f21,
        ),
    )
    cross_check = (
        _report_row(x1_row, None if x1 is None else format(x1.coefficient, "f"), x1),
    )
    return CalibrationReport(calibration, cross_check)


def admit_simulated_figure(figure: Figure, venue_keys: frozenset[str]) -> Figure:
    """A Simulated figure stays on an area, and never on a venue key."""
    if figure.provenance != "Simulated":
        return figure
    if figure.subject_kind != "area" or figure.subject_key in venue_keys:
        raise MobilityRefusal("named_place")
    return figure


def admit_rows(chain: SourceChain) -> tuple[dict[str, object], ...]:
    """Read the projected rows back from the payload after the digest check."""
    loaded = _load_payload(chain)
    if not isinstance(loaded, list) or any(
        not isinstance(item, dict) for item in loaded
    ):
        raise MobilityRefusal("source_hash")
    return tuple(dict(item) for item in loaded if isinstance(item, dict))


def read_complete_years(path: Path) -> tuple[int, ...]:
    """Years of ``mob.visitor_month_shape``. Absent, empty or not a list refuses."""
    entry = _entry(path, "mob.visitor_month_shape")
    years = entry.get("complete_years")
    if not isinstance(years, list) or not years:
        raise MobilityRefusal("missing_calibration")
    parsed: list[int] = []
    seen: set[int] = set()
    for year in years:
        if isinstance(year, bool) or not isinstance(year, int) or year <= 0:
            raise MobilityRefusal("missing_calibration")
        if year in seen:
            raise MobilityRefusal("missing_calibration")
        seen.add(year)
        parsed.append(year)
    return tuple(parsed)


def read_summer_window(path: Path) -> tuple[tuple[int, int], tuple[int, int]]:
    """Inclusive start and end as month, day. An unreadable value refuses."""
    start = _clock_day(_entry_value(path, "sched.summer_start"))
    end = _clock_day(_entry_value(path, "sched.summer_end"))
    if start > end:
        raise MobilityRefusal("missing_calibration")
    return start, end


def visitor_entry_keys(path: Path) -> tuple[str, ...]:
    """The visitor entries this task appends. A missing one refuses."""
    document = _yaml_document(path)
    found: list[str] = []
    for key in VISITOR_KEYS:
        if _lookup(document, key) is None:
            raise MobilityRefusal("missing_calibration")
        found.append(key)
    return tuple(found)


def fraction_to_decimal(value: Fraction) -> Decimal:
    """One conversion at the boundary. The rational stays exact until here."""
    with localcontext(DECIMAL_CONTEXT):
        return Decimal(value.numerator) / Decimal(value.denominator)


def canonical_rows(rows: Sequence[Mapping[str, object]]) -> bytes:
    """Canonical payload bytes of the projected rows."""
    keys = [_sort_key(row) for row in rows]
    if len(keys) != len(set(keys)):
        raise MobilityRefusal("missing_calibration")
    prepared = [
        {key: _json_ready(row[key]) for key in sorted(row)}
        for row in sorted(rows, key=_sort_key)
    ]
    text = json.dumps(
        prepared, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return text.encode("utf-8")


def _project_visit(
    row: Mapping[str, object], crosswalk: Sequence[Mapping[str, str]]
) -> dict[str, object]:
    venue = row.get("venue_key")
    if not isinstance(venue, str) or venue == "":
        raise MobilityRefusal("unmapped_venue_name")
    matched = [link for link in crosswalk if link.get("venue_key") == venue]
    if not matched:
        raise MobilityRefusal("unmapped_venue_name")
    if any(not _reviewed(link) for link in matched):
        raise MobilityRefusal("unreviewed_venue")
    projected = {key: row.get(key) for key in KEPT_VISIT}
    for key in NAME_FIELDS:
        projected.pop(key, None)
    return projected


def _reviewed(row: Mapping[str, str]) -> bool:
    role = row.get("reviewer_role", "")
    reviewed = row.get("reviewed_on", "")
    if role == "" or reviewed == "":
        return False
    try:
        parse_period_value(reviewed, "date")
    except AdditionError:
        return False
    return True


def _chain(rows: Sequence[Mapping[str, object]]) -> SourceChain:
    payload = canonical_rows(rows)
    first = rows[0]
    return SourceChain(
        publisher=_text(first, "publisher"),
        dataset=_text(first, "source_key"),
        licence=_text(first, "licence_id"),
        retrieval_date=_text(first, "retrieved_utc"),
        sha256=hashlib.sha256(payload).hexdigest(),
        basis=_text(first, "licence_basis"),
        payload=payload,
        source_id=_text(first, "source_key"),
    )


def _one_lineage_hash(rows: Sequence[Mapping[str, object]]) -> None:
    found: list[str] = []
    publishers: list[str] = []
    licences: list[str] = []
    retrieved: list[str] = []
    for row in rows:
        value = row.get("sha256")
        if not isinstance(value, str) or value == "":
            raise MobilityRefusal("missing_calibration")
        found.append(value)
        publishers.append(_lineage_text(row, "publisher"))
        licences.append(_lineage_text(row, "licence_id"))
        retrieved.append(_lineage_text(row, "retrieved_utc"))
    if (
        len(set(found)) != 1
        or len(set(publishers)) != 1
        or len(set(licences)) != 1
        or len(set(retrieved)) != 1
    ):
        raise MobilityRefusal("source_hash")


def _lineage_text(row: Mapping[str, object], key: str) -> str:
    value = row.get(key)
    if not isinstance(value, str) or value == "":
        raise MobilityRefusal("missing_calibration")
    return value


def _hotel_periods(rows: Sequence[Mapping[str, object]]) -> None:
    seen: set[tuple[str, str, str]] = set()
    for row in rows:
        period = _text(row, "period")
        if _year_text(period) is None:
            raise MobilityRefusal("missing_calibration")
        key = (_text(row, "municipality_code"), period, _text(row, "facility_type"))
        if key in seen:
            raise MobilityRefusal("missing_calibration")
        seen.add(key)


def _require_visit(row: Mapping[str, object], kind: str, indicator: str) -> None:
    if _text(row, "venue_kind") != kind or _text(row, "indicator") != indicator:
        raise MobilityRefusal("wrong_series")


def _require_hotel_source(
    chain: SourceChain, rows: Sequence[Mapping[str, object]]
) -> None:
    if not chain.source_id.startswith(HOTEL_SOURCE):
        raise MobilityRefusal("wrong_source")
    for row in rows:
        _refuse_names(row)
        if "venue_key" in row or "venue_kind" in row or "indicator" in row:
            raise MobilityRefusal("wrong_source")
        facility = _text(row, "facility_type")
        if facility not in HOTEL_TYPES:
            raise MobilityRefusal("unknown_enum")
        if _whole(row, "facility_count") < 0:
            raise MobilityRefusal("negative_count")


def _occupancy(chain: SourceChain) -> Fraction:
    if chain.basis == "" or chain.sha256 == "":
        raise MobilityRefusal("missing_calibration")
    loaded = _load_payload(chain)
    if not isinstance(loaded, dict):
        raise MobilityRefusal("source_hash")
    value = loaded.get("value")
    if not isinstance(value, str):
        raise MobilityRefusal("missing_calibration")
    try:
        number = Fraction(value)
    except (ValueError, ZeroDivisionError):
        raise MobilityRefusal("missing_calibration") from None
    if number < 0 or number > 1:
        raise MobilityRefusal("missing_calibration")
    return number


def _read_room_guest(
    path: Path, blocked: frozenset[str], carry: RoomGuestCarry | None
) -> RoomGuest:
    document = _document_after_guard(path, blocked)
    rooms = _assumed(document, ROOM_KEY)
    guests = _assumed(document, GUEST_KEY)
    digest = _file_sha(path)
    if carry is not None:
        if carry.manifest_sha256 != digest:
            raise MobilityRefusal("source_hash")
        if carry.rooms != rooms or carry.guests != guests:
            raise MobilityRefusal("missing_calibration")
    return RoomGuest(rooms, guests, digest)


def _assumed(document: object, key: str) -> Fraction:
    found = _lookup(document, key)
    if not isinstance(found, dict):
        raise MobilityRefusal("missing_calibration")
    if found.get("status") != "ASSUMED":
        raise MobilityRefusal("missing_calibration")
    number = _number(found.get("value"))
    if number <= 0:
        raise MobilityRefusal("missing_calibration")
    low, high = _range_ends(found.get("range"))
    if number < low or number > high:
        raise MobilityRefusal("missing_calibration")
    sweep = found.get("sweep")
    if not isinstance(sweep, list) or not sweep:
        raise MobilityRefusal("missing_calibration")
    allowed = {_number(item) for item in sweep}
    if number not in allowed:
        raise MobilityRefusal("missing_calibration")
    return number


def _place_counts(
    rows: Sequence[Mapping[str, object]],
) -> tuple[tuple[str, int, str, int], ...]:
    counted: list[tuple[str, int, str, int]] = []
    for row in rows:
        _refuse_names(row)
        if "venue_key" in row or "indicator" in row or "venue_kind" in row:
            raise MobilityRefusal("wrong_source")
        if set(row) != {"zone", "cell", "kind", "count"}:
            raise MobilityRefusal("named_place")
        zone = row.get("zone")
        cell = row.get("cell")
        kind = row.get("kind")
        count = row.get("count")
        if not isinstance(zone, str) or zone == "":
            raise MobilityRefusal("missing_calibration")
        if isinstance(cell, bool) or not isinstance(cell, int):
            raise MobilityRefusal("missing_calibration")
        if not isinstance(kind, str) or kind == "":
            raise MobilityRefusal("missing_calibration")
        if isinstance(count, bool) or not isinstance(count, int):
            raise MobilityRefusal("missing_calibration")
        if count < 0:
            raise MobilityRefusal("negative_count")
        identity = (zone, cell, kind)
        if identity in {item[:3] for item in counted}:
            raise MobilityRefusal("missing_calibration")
        counted.append((zone, cell, kind, count))
    return tuple(sorted(counted))


def _frame_index(frame: tuple[FrameCell, ...]) -> dict[int, tuple[str, str]]:
    by_zone: dict[str, set[str]] = defaultdict(set)
    located: dict[int, tuple[str, str]] = {}
    for cell in sorted(frame, key=lambda item: item.cell):
        by_zone[cell.zone].add(cell.municipality)
        located[cell.cell] = (cell.zone, cell.municipality)
    for municipalities in by_zone.values():
        if len(municipalities) > 1:
            raise MobilityRefusal("mixed_municipality")
    return located


def _hotel_supply(
    rows: Sequence[Mapping[str, object]], located: Mapping[int, tuple[str, str]]
) -> dict[str, int]:
    if not rows:
        raise MobilityRefusal("missing_calibration")
    known = {municipality for _zone, municipality in located.values()}
    period = max(_text(row, "period") for row in rows)
    supplies: dict[str, int] = defaultdict(int)
    for row in rows:
        if _text(row, "period") != period:
            continue
        code = _text(row, "municipality_code")
        if code not in known:
            raise MobilityRefusal("unmapped_municipality")
        supplies[code] += _whole(row, "facility_count")
    if not supplies:
        raise MobilityRefusal("missing_calibration")
    return dict(sorted(supplies.items()))


def _allocate(
    supplies: Mapping[str, int],
    occupancy: Fraction,
    rooms: Fraction,
    guests: Fraction,
    places: Sequence[tuple[str, int, str, int]],
    located: Mapping[int, tuple[str, str]],
) -> tuple[dict[str, list[tuple[str, int, Fraction, int]]], tuple[str, ...]]:
    by_municipality: dict[str, list[tuple[str, int, str, int]]] = defaultdict(list)
    for zone, cell, kind, count in places:
        found = located.get(cell)
        if found is None or found[0] != zone:
            raise MobilityRefusal("outside_frame")
        by_municipality[found[1]].append((zone, cell, kind, count))
    levels: dict[str, list[tuple[str, int, Fraction, int]]] = {}
    fallback: list[str] = []
    for code in sorted(supplies):
        level = Fraction(supplies[code]) * rooms * occupancy * guests
        rows = by_municipality.get(code, [])
        lodging = [row for row in rows if row[2] == "lodging" and row[3] > 0]
        if lodging:
            used = lodging
        else:
            used = [row for row in rows if row[3] > 0]
            fallback.append(code)
        if not used:
            raise MobilityRefusal("missing_calibration")
        grouped: dict[tuple[str, int], int] = {}
        for zone, cell, _kind, count in used:
            grouped[(zone, cell)] = grouped.get((zone, cell), 0) + count
        total = sum(grouped.values())
        levels[code] = [
            (zone, cell, level * Fraction(count, total), count)
            for (zone, cell), count in sorted(grouped.items())
        ]
    return levels, tuple(fallback)


def _level_result(
    levels: Mapping[str, list[tuple[str, int, Fraction, int]]],
    supplies: Mapping[str, int],
    fallback: tuple[str, ...],
    hotels: SourceChain,
    occupancy: SourceChain,
    manifest: Path,
    venue_keys: frozenset[str],
) -> VisitorLevels:
    zone_sums: dict[str, Fraction] = defaultdict(lambda: Fraction(0))
    cell_rows: list[tuple[str, int, Fraction]] = []
    weights: list[CellWeight] = []
    supply_shares: list[tuple[str, Fraction]] = []
    simulated_shares: list[tuple[str, Fraction]] = []
    municipal_levels = {
        code: sum((item[2] for item in rows), Fraction(0))
        for code, rows in levels.items()
    }
    total_level = sum(municipal_levels.values(), Fraction(0))
    total_supply = sum(supplies[code] for code in levels)
    if total_level == 0 or total_supply == 0:
        raise MobilityRefusal("missing_calibration")
    for code in sorted(levels):
        supply_shares.append((code, Fraction(supplies[code], total_supply)))
        simulated_shares.append((code, municipal_levels[code] / total_level))
        for zone, cell, visitors, count in sorted(levels[code]):
            cell_rows.append((zone, cell, visitors))
            weights.append(CellWeight(zone, cell, "lodging", Decimal(count)))
            zone_sums[zone] += visitors
    figures: list[Figure] = []
    for code, share in supply_shares:
        figures.append(Figure("area", code, share, *PUBLIC_LABEL))
    for code, share in simulated_shares:
        figures.append(
            admit_simulated_figure(
                Figure("area", code, share, *SIMULATED_LABEL), venue_keys
            )
        )
    for zone, visitors in sorted(zone_sums.items()):
        figures.append(
            admit_simulated_figure(
                Figure("area", zone, visitors, *SIMULATED_LABEL), venue_keys
            )
        )
    return VisitorLevels(
        tuple(sorted(zone_sums.items())),
        tuple(cell_rows),
        tuple(weights),
        tuple(supply_shares),
        tuple(simulated_shares),
        fallback,
        tuple(figures),
        (hotels.sha256, occupancy.sha256, _file_sha(manifest)),
    )


def _as_shares(values: Sequence[Fraction]) -> tuple[Fraction, ...]:
    if len(values) != MONTHS:
        raise MobilityRefusal("shape_not_partition")
    shares = tuple(Fraction(item) for item in values)
    if any(item < 0 for item in shares):
        raise MobilityRefusal("shape_not_partition")
    total = sum(shares, Fraction(0))
    if total == 0:
        raise MobilityRefusal("shape_not_partition")
    return tuple(item / total for item in shares)


def _partition(shape: Sequence[Fraction]) -> tuple[Fraction, ...]:
    if len(shape) != MONTHS or any(type(item) is not Fraction for item in shape):
        raise MobilityRefusal("shape_not_partition")
    shares = tuple(shape)
    if any(item < 0 for item in shares) or sum(shares, Fraction(0)) != 1:
        raise MobilityRefusal("shape_not_partition")
    return shares


def _factor_pair(
    shares: Sequence[Fraction],
    window: tuple[tuple[int, int], tuple[int, int]],
    year: int,
) -> tuple[Fraction, Fraction]:
    if year < 1:
        raise MobilityRefusal("missing_calibration")
    days_in_year = 366 if calendar.isleap(year) else 365
    summer_sum = Fraction(0)
    regular_sum = Fraction(0)
    summer_days = 0
    regular_days = 0
    for month in range(1, MONTHS + 1):
        length = calendar.monthrange(year, month)[1]
        daily = Fraction(days_in_year) * shares[month - 1] / length
        for day in range(1, length + 1):
            if _in_window(month, day, window):
                summer_sum += daily
                summer_days += 1
            else:
                regular_sum += daily
                regular_days += 1
    if summer_days == 0 or regular_days == 0:
        raise MobilityRefusal("missing_calibration")
    return regular_sum / regular_days, summer_sum / summer_days


def _daily_levels(values: Mapping[str, Fraction]) -> dict[str, Fraction]:
    if set(values) != set(SEASONS):
        raise MobilityRefusal("missing_calibration")
    daily = {season: Fraction(values[season]) for season in SEASONS}
    if any(item < 0 for item in daily.values()):
        raise MobilityRefusal("invalid_factor")
    return daily


def _in_window(
    month: int, day: int, window: tuple[tuple[int, int], tuple[int, int]]
) -> bool:
    return window[0] <= (month, day) <= window[1]


def _average_ranks(values: Sequence[Fraction]) -> tuple[Fraction, ...]:
    order = sorted(range(len(values)), key=lambda index: (values[index], index))
    ranks = [Fraction(0) for _ in values]
    start = 0
    while start < len(values):
        end = start
        while end + 1 < len(values) and values[order[end + 1]] == values[order[start]]:
            end += 1
        average = Fraction(sum(range(start + 1, end + 2)), end - start + 1)
        for cursor in range(start, end + 1):
            ranks[order[cursor]] = average
        start = end + 1
    return tuple(ranks)


def _pearson(left: Sequence[Fraction], right: Sequence[Fraction]) -> Decimal:
    count = len(left)
    mean_left = sum(left, Fraction(0)) / count
    mean_right = sum(right, Fraction(0)) / count
    covariance = sum(
        ((x - mean_left) * (y - mean_right) for x, y in zip(left, right, strict=True)),
        Fraction(0),
    )
    left_square = sum(((item - mean_left) ** 2 for item in left), Fraction(0))
    right_square = sum(((item - mean_right) ** 2 for item in right), Fraction(0))
    if left_square == 0 or right_square == 0:
        raise MobilityRefusal("undefined_correlation")
    product = left_square * right_square
    with localcontext(DECIMAL_CONTEXT):
        numerator = Decimal(covariance.numerator) / Decimal(covariance.denominator)
        denominator = Decimal(product.numerator) / Decimal(product.denominator)
        return numerator / denominator.sqrt()


def _centre_links(mapping: Sequence[Mapping[str, str]]) -> dict[str, str]:
    links: dict[str, str] = {}
    for row in mapping:
        if not _reviewed(row):
            raise MobilityRefusal("unreviewed_venue")
        venue = row.get("venue_key", "")
        zone = row.get("zone", "")
        if venue == "" or zone == "":
            raise MobilityRefusal("unmapped_centre")
        if venue in links:
            raise MobilityRefusal("missing_calibration")
        links[venue] = zone
    return links


def _scorecard_rows(value: object, section: str) -> tuple[ScorecardRow, ...]:
    if not isinstance(value, list) or not value:
        raise MobilityRefusal("missing_calibration")
    kind = {
        "calibration": "calibration_fit",
        "cross_check": "annual_cross_check",
        "hold_out": "hold_out",
    }[section]
    return tuple(_scorecard_row(item, kind) for item in value)


def _scorecard_row(value: object, kind: str) -> ScorecardRow:
    if (
        not isinstance(value, dict)
        or set(value) - ROW_FIELDS
        or REQUIRED_FIELDS - set(value)
    ):
        raise MobilityRefusal("missing_calibration")
    identifier = value.get("identifier")
    if not isinstance(identifier, str) or identifier not in SCORECARD_IDS:
        raise MobilityRefusal("unknown_enum")
    if value.get("kind") != kind:
        raise MobilityRefusal("unknown_enum")
    target = value.get("target")
    classification = value.get("classification")
    if not isinstance(target, str) or not isinstance(classification, str):
        raise MobilityRefusal("missing_calibration")
    tie_rule = value.get("tie_rule", "")
    if not isinstance(tie_rule, str):
        raise MobilityRefusal("missing_calibration")
    if identifier in {"X1", "H1", "H2"} and tie_rule != "average_ranks":
        raise MobilityRefusal("unknown_enum")
    year = _optional_year(value.get("year")) if "year" in value else None
    if identifier == "F19" and year is None:
        raise MobilityRefusal("missing_calibration")
    return ScorecardRow(
        identifier,
        target,
        kind,
        _anchors(value.get("source_anchors")),
        _tolerance(value.get("tolerance")),
        tie_rule,
        year,
        classification,
    )


def _anchors(value: object) -> tuple[tuple[str, str], ...]:
    if not isinstance(value, list) or not value:
        raise MobilityRefusal("missing_calibration")
    anchors: list[tuple[str, str]] = []
    for item in value:
        if not isinstance(item, dict):
            raise MobilityRefusal("missing_calibration")
        section = item.get("section")
        if not isinstance(section, str) or section == "":
            raise MobilityRefusal("missing_calibration")
        if "source_id" not in item:
            anchors.append(("", section))
            continue
        source = item.get("source_id")
        if not isinstance(source, str) or source == "":
            raise MobilityRefusal("missing_calibration")
        anchors.append((source, section))
    return tuple(anchors)


def _tolerance(value: object) -> Fraction | None:
    if value is None:
        return None
    if isinstance(value, bool):
        raise MobilityRefusal("missing_calibration")
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, str):
        try:
            return Fraction(value)
        except (ValueError, ZeroDivisionError):
            raise MobilityRefusal("missing_calibration") from None
    raise MobilityRefusal("missing_calibration")


def _optional_year(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise MobilityRefusal("missing_calibration")
    return value


def _report_row(
    row: ScorecardRow,
    result: str | None,
    outcome: GapResult | ShareCheck | AnnualCrossCheck | CalibrationFit | None,
) -> ReportRow:
    if outcome is None or result is None:
        return ReportRow(
            _anchor_text(row), row.target, row.classification, "", False, None
        )
    passed = outcome.passed
    return ReportRow(
        _anchor_text(row), row.target, row.classification, result, True, passed
    )


def _anchor_text(row: ScorecardRow) -> tuple[str, ...]:
    return tuple(
        section if source == "" else f"{source} {section}"
        for source, section in row.source_anchors
    )


def _entry(path: Path, key: str) -> Mapping[str, object]:
    found = _lookup(_yaml_document(path), key)
    if not isinstance(found, dict):
        raise MobilityRefusal("missing_calibration")
    return found


def _entry_value(path: Path, key: str) -> object:
    entry = _entry(path, key)
    if "value" not in entry:
        raise MobilityRefusal("missing_calibration")
    return entry["value"]


def _clock_day(value: object) -> tuple[int, int]:
    if not isinstance(value, str):
        raise MobilityRefusal("missing_calibration")
    parts = value.split(" ")
    if len(parts) != 2 or not parts[0].isdigit():
        raise MobilityRefusal("missing_calibration")
    day = int(parts[0])
    month = MONTH_NUMBERS.get(parts[1].casefold())
    if month is None:
        raise MobilityRefusal("missing_calibration")
    try:
        date(2024 if month == 2 else 2023, month, day)
    except ValueError:
        raise MobilityRefusal("missing_calibration") from None
    return month, day


def _load_payload(chain: SourceChain) -> object:
    if chain.basis == "" or chain.sha256 == "":
        raise MobilityRefusal("missing_calibration")
    digest = hashlib.sha256(chain.payload).hexdigest()
    if digest != chain.sha256:
        raise MobilityRefusal("source_hash")
    try:
        text = chain.payload.decode("utf-8")
    except UnicodeError:
        raise MobilityRefusal("source_hash") from None
    try:
        loaded: object = json.loads(text)
    except json.JSONDecodeError:
        raise MobilityRefusal("source_hash") from None
    return loaded


def _refuse_names(row: Mapping[str, object]) -> None:
    if any(key in NAME_FIELDS for key in row):
        raise MobilityRefusal("named_place")


def _text(row: Mapping[str, object], key: str) -> str:
    value = row.get(key)
    if not isinstance(value, str) or value == "":
        raise MobilityRefusal("missing_calibration")
    return value


def _whole(row: Mapping[str, object], key: str) -> int:
    value = row.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise MobilityRefusal("missing_calibration")
    return value


def _number(value: object) -> Fraction:
    if isinstance(value, bool) or value is None:
        raise MobilityRefusal("missing_calibration")
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, str):
        try:
            return Fraction(value)
        except (ValueError, ZeroDivisionError):
            raise MobilityRefusal("missing_calibration") from None
    raise MobilityRefusal("missing_calibration")


def _range_ends(value: object) -> tuple[Fraction, Fraction]:
    if not isinstance(value, str) or " to " not in value:
        raise MobilityRefusal("missing_calibration")
    low, high = value.split(" to ", 1)
    if low == "" or high == "":
        raise MobilityRefusal("missing_calibration")
    return _number(low), _number(high)


def _year_month(period: str) -> tuple[int, int] | None:
    if len(period) != 7 or period[4] != "-":
        return None
    year, month = period[:4], period[5:]
    if not (year.isdigit() and month.isdigit()):
        return None
    month_number = int(month)
    if not 1 <= month_number <= MONTHS:
        return None
    return int(year), month_number


def _year_text(period: str) -> str | None:
    if len(period) == 4 and period.isdigit():
        return period
    return None


def _json_ready(value: object) -> object:
    if value is None or isinstance(value, str):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise MobilityRefusal("missing_calibration")


def _sort_key(row: Mapping[str, object]) -> tuple[str, str, str]:
    venue = row.get("venue_key")
    municipality = row.get("municipality_code")
    identity = venue if isinstance(venue, str) and venue != "" else municipality
    period = row.get("period")
    indicator = row.get("indicator", row.get("facility_type"))
    return (
        identity if isinstance(identity, str) else "",
        period if isinstance(period, str) else "",
        indicator if isinstance(indicator, str) else "",
    )


def _file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def share_digest(shares: Sequence[Fraction]) -> str:
    """The SHA-256 of the canonical JSON of the shares, in month order."""
    text = json.dumps(
        [f"{item.numerator}/{item.denominator}" for item in shares],
        separators=(",", ":"),
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
