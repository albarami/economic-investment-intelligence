"""Invented visitor inputs. No fetched count and no real venue or municipality."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from eii_custodian.mobility.models import FrameCell, SourceChain
from eii_custodian.mobility.visitors import canonical_rows

MUSEUM_SOURCE = "visits_museum/visitors-of-museums-and-exhibition-by-month-and-museum"
HEALTH_SOURCE = "visits_phcc/phcc-patient-visits-by-health-center-and-region"
HOTEL_SOURCE = "hotels_muni/hotels-and-hotel-apartments-by-municipality"
LINEAGE_SHA = "ab" * 32
MONTH_NAMES = (
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
)


def lineage(source_key: str, digest: str = LINEAGE_SHA) -> dict[str, object]:
    """One invented source chain. The digest is not a fetched file hash."""
    return {
        "source_key": source_key,
        "publisher": "Fixture Publisher",
        "licence_id": "fixture",
        "licence_basis": "fixture",
        "retrieved_utc": "2026-01-15T00:00:00Z",
        "sha256": digest,
        "method": "invented",
    }


def chain_for(rows: tuple[dict[str, object], ...], source_id: str) -> SourceChain:
    """A chain whose digest is the canonical payload of these rows."""
    payload = canonical_rows(rows)
    return SourceChain(
        publisher="Fixture Publisher",
        dataset=source_id,
        licence="fixture",
        retrieval_date="2026-01-15T00:00:00Z",
        sha256=hashlib.sha256(payload).hexdigest(),
        basis="fixture",
        payload=payload,
        source_id=source_id,
    )


BOUND_MONTH_PAYLOAD = b"invented bound month-shape fixture payload"


def bound_month_shape(shares, manifest: Path):
    """A month shape bound to a manifest's bytes for the factor tests."""
    from fractions import Fraction

    from eii_custodian.mobility.visitors import MonthShape, share_digest

    resolved = tuple(Fraction(item) for item in shares)
    return MonthShape(
        resolved,
        (),
        "Public",
        "observed",
        "calculated",
        (
            hashlib.sha256(BOUND_MONTH_PAYLOAD).hexdigest(),
            hashlib.sha256(manifest.read_bytes()).hexdigest(),
            share_digest(resolved),
        ),
        BOUND_MONTH_PAYLOAD,
    )


def occupancy_chain(value: str) -> SourceChain:
    """Occupancy stored in the payload. The caller does not keep a second copy."""
    payload = json.dumps(
        {"value": value}, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return SourceChain(
        publisher="Fixture Publisher",
        dataset="invented-occupancy",
        licence="fixture",
        retrieval_date="2026-01-15T00:00:00Z",
        sha256=hashlib.sha256(payload).hexdigest(),
        basis="fixture",
        payload=payload,
        source_id="S36",
    )


def hotel_row(code: str, period: str, facility: str, count: int) -> dict[str, object]:
    """One invented facility count. The labels are the parser's closed pair names."""
    row: dict[str, object] = {
        "municipality_code": code,
        "period": period,
        "facility_type": facility,
        "facility_count": count,
    }
    row.update(lineage(HOTEL_SOURCE))
    return row


def place(zone: str, cell: int, kind: str, count: int) -> dict[str, object]:
    """A count of places. No place identifier and no name."""
    return {"zone": zone, "cell": cell, "kind": kind, "count": count}


def frame_for() -> tuple[FrameCell, ...]:
    """Three invented municipalities. Counts of places differ by cell."""
    rows = (
        (201, "zone-alpha", "muni-north"),
        (202, "zone-alpha", "muni-north"),
        (203, "zone-beta", "muni-south"),
        (205, "zone-east", "muni-east"),
        (206, "zone-east", "muni-east"),
    )
    return tuple(
        FrameCell(
            cell=cell, flow_cell=70 + index, zone=zone, resolution=9, municipality=code
        )
        for index, (cell, zone, code) in enumerate(rows, start=1)
    )


def places_for() -> tuple[dict[str, object], ...]:
    """Lodging counts 1 and 2 in the north, and no lodging in the east."""
    return (
        place("zone-alpha", 201, "lodging", 1),
        place("zone-alpha", 202, "lodging", 2),
        place("zone-beta", 203, "lodging", 1),
        place("zone-east", 205, "retail", 1),
        place("zone-east", 206, "retail", 3),
    )


def hotel_rows() -> tuple[dict[str, object], ...]:
    """Two periods and both facility types. The older period must not count."""
    return (
        hotel_row("muni-north", "2023", "Hotels", 9),
        hotel_row("muni-north", "2024", "Hotels", 1),
        hotel_row("muni-north", "2024", "Hotel Apartments", 2),
        hotel_row("muni-south", "2024", "Hotels", 6),
        hotel_row("muni-east", "2024", "Hotels", 3),
    )


def write_manifest(
    path: Path,
    *,
    years: tuple[int, ...] | None,
    rooms: str | None = "1",
    guests: str | None = "1",
    room_range: str | None = "1 to 3",
    guest_range: str | None = "1 to 3",
    room_sweep: str | None = '["1", "2", "3"]',
    guest_sweep: str | None = '["1", "2", "3"]',
    room_status: str = "ASSUMED",
    summer_end: str = "15 September",
) -> None:
    """A stand-in manifest. Years, rooms and guests are visibly invented."""
    year_line = ""
    if years is not None:
        listed = ", ".join(str(year) for year in years)
        year_line = f"  complete_years: [{listed}]\n"
    rooms_block = _assumed_block(
        "mob.rooms_per_hotel_facility", rooms, room_range, room_sweep, room_status
    )
    guests_block = _assumed_block(
        "mob.guests_per_occupied_room", guests, guest_range, guest_sweep, room_status
    )
    path.write_text(
        "mob.visitor_month_shape:\n"
        "  status: ANCHORED\n"
        '  source_ids: ["S37"]\n'
        f"{year_line}"
        "  rule: mean of month shares over the listed years\n"
        "mob.visitor_share_by_municipality:\n"
        "  status: ANCHORED\n"
        '  source_ids: ["S39"]\n'
        "  rule: latest year, both facility types, as shares\n"
        "mob.hotel_occupancy:\n"
        "  status: ANCHORED\n"
        '  source_ids: ["S36"]\n'
        "  rule: typed input\n"
        f"{rooms_block}{guests_block}"
        "sched.summer_start:\n"
        "  status: ANCHORED\n"
        '  value: "1 June"\n'
        '  source_ids: ["S25"]\n'
        "sched.summer_end:\n"
        "  status: ANCHORED\n"
        f'  value: "{summer_end}"\n'
        '  source_ids: ["S25"]\n',
        encoding="utf-8",
    )


def write_build_manifest(path: Path, *, years: tuple[int, ...]) -> None:
    """The stand-in manifest plus the keys the build boundary reads."""
    write_manifest(
        path,
        years=years,
        rooms=None,
        guests=None,
        room_range=None,
        room_sweep=None,
        guest_range=None,
        guest_sweep=None,
    )
    with path.open("a", encoding="utf-8") as handle:
        handle.write(
            '"mob.split_nationality_from_simulated":\n'
            "  status: ASSUMED\n"
            "  value: simulated_people\n"
            "  range: [simulated_people]\n"
            "  sweep: [simulated_people]\n"
            "  rule: invented split rule for a test\n"
            '"mob.movement_age_bands":\n'
            "  status: ASSUMED\n"
            "  value: six_bands_from_15\n"
            "  range: [six_bands_from_15]\n"
            "  sweep: [six_bands_from_15]\n"
            '"mob.hourly_shape_min_venues":\n'
            "  status: ASSUMED\n"
            '  value: "3"\n'
            '  range: "3 to 5"\n'
            '  sweep: ["3", "4", "5"]\n'
            '"sched.block_morning_start":\n  value: "07:30"\n'
            '"sched.block_afternoon_start":\n  value: "14:15"\n'
            '"sched.block_evening_start":\n  value: "19:30"\n'
            '"sched.block_late_start":\n  value: "22:15"\n'
            '"sched.school_day_start":\n  value: "06:45"\n'
            '"sched.school_day_end":\n  value: "13:45"\n'
            '"sched.friday_prayer_start":\n  value: "11:45"\n'
            '"sched.friday_closure_minutes":\n  value: 80\n'
            'sched.outdoor_ban: {status: ANCHORED, value: "10:00 to 15:30", source_ids: [S25]}\n'
            "sched.ramadan_private_daily_hours: {status: ANCHORED, value: 6, source_ids: [S28]}\n"
            # Clear of both ways of a working day, as no visitor test asks for a bus.
            'sched.doha_morning: {status: ANCHORED, value: "09:00 to 10:00", source_ids: [S26]}\n'
            'sched.doha_midday: {status: ANCHORED, value: "11:00 to 12:00", source_ids: [S26]}\n'
            'sched.doha_evening: {status: ANCHORED, value: "20:00 to 21:00", source_ids: [S26]}\n',
        )


# The third section of every stand-in scorecard. The reader asks for all three.
HOLD_OUT = (
    "hold_out:\n"
    "  - identifier: H1\n"
    "    target: invented\n"
    "    kind: hold_out\n"
    "    source_anchors:\n"
    "      - source_id: S6\n"
    '        section: "## 16. Validation scorecard"\n'
    '    tolerance: "4/5"\n'
    "    tie_rule: average_ranks\n"
    '    classification: "hold-out, not an anchor"\n'
    "  - identifier: H2\n"
    "    target: invented\n"
    "    kind: hold_out\n"
    "    source_anchors:\n"
    "      - source_id: S33\n"
    '        section: "## 16. Validation scorecard"\n'
    '    tolerance: "3/5"\n'
    "    tie_rule: average_ranks\n"
    '    classification: "hold-out, not an anchor"\n'
    "  - identifier: H3\n"
    "    target: invented\n"
    "    kind: hold_out\n"
    "    source_anchors:\n"
    "      - source_id: S15\n"
    '        section: "## 16. Validation scorecard"\n'
    '    tolerance: "3/10"\n'
    '    classification: "hold-out, not an anchor"\n'
)


def write_scorecard(
    path: Path,
    *,
    f19: str | None,
    x1: str | None,
    f21: str | None = "1/10",
    tie_rule: str = "average_ranks",
) -> None:
    """A stand-in scorecard. Null stays the token null."""
    path.write_text(
        "calibration:\n"
        "  - identifier: F19\n"
        "    target: largest monthly difference\n"
        "    kind: calibration_fit\n"
        "    source_anchors:\n"
        "      - source_id: S37\n"
        '        section: "### 12.8 Visitors: level, municipal share and season"\n'
        f"    tolerance: {_token(f19)}\n"
        "    year: 2025\n"
        '    classification: "calibration fit, not a hold-out"\n'
        "  - identifier: F20\n"
        "    target: exact\n"
        "    kind: calibration_fit\n"
        "    source_anchors:\n"
        "      - source_id: S39\n"
        '        section: "### 12.8 Visitors: level, municipal share and season"\n'
        "    tolerance: 0\n"
        '    classification: "calibration fit, not a hold-out"\n'
        "  - identifier: F21\n"
        "    target: largest hourly difference\n"
        "    kind: calibration_fit\n"
        "    source_anchors:\n"
        "      - source_id: S41\n"
        '        section: "### 12.4 Discretionary trips over real places"\n'
        f"    tolerance: {_token(f21)}\n"
        '    classification: "calibration fit, not a hold-out"\n'
        "cross_check:\n"
        "  - identifier: X1\n"
        "    target: Spearman rank correlation\n"
        "    kind: annual_cross_check\n"
        "    source_anchors:\n"
        "      - source_id: S38\n"
        '        section: "Annual cross-check X1"\n'
        f"    tolerance: {_token(x1)}\n"
        f"    tie_rule: {tie_rule}\n"
        '    classification: "annual cross-check, not a hold-out"\n' + HOLD_OUT,
        encoding="utf-8",
    )


def museum_links() -> str:
    """Reviewed invented venue names for the museum parser."""
    source = MUSEUM_SOURCE
    return (
        f"{source},SYN Hall,venue:visits_museum:1,,reviewer,2026-01-02\n"
        f"{source},SYN Hall AR,venue:visits_museum:1,,reviewer,2026-01-02\n"
        f"{source},SYN Annex,venue:visits_museum:2,,reviewer,2026-01-02\n"
        f"{source},SYN Annex AR,venue:visits_museum:2,,reviewer,2026-01-02\n"
    )


def health_links() -> str:
    """Reviewed invented centre names for the health parser."""
    source = HEALTH_SOURCE
    return (
        f"{source},SYN-A Centre,venue:visits_phcc:1,,reviewer,2026-01-02\n"
        f"{source},SYN-B Clinic,venue:visits_phcc:2,,reviewer,2026-01-02\n"
        f"{source},SYN-C Post,venue:visits_phcc:3,,reviewer,2026-01-02\n"
    )


def museum_raw() -> list[dict[str, object]]:
    """Two venues and two complete years. Year totals are unequal on purpose."""
    rows: list[dict[str, object]] = []
    for year, january in (("2031", ("3", "1")), ("2032", ("30", "10"))):
        for index, month in enumerate(MONTH_NAMES, start=1):
            halls = january if index == 1 else ("3", "1")
            for venue, arabic, number in (
                ("SYN Hall", "SYN Hall AR", halls[0]),
                ("SYN Annex", "SYN Annex AR", halls[1]),
            ):
                rows.append(
                    {
                        "year": year,
                        "month": month,
                        "lshhr": "SYN-MONTH",
                        "museum": venue,
                        "lmthf": arabic,
                        "number": number,
                    }
                )
    rows.append(
        {
            "year": "2030",
            "month": "January",
            "lshhr": "SYN-MONTH",
            "museum": "SYN Hall",
            "lmthf": "SYN Hall AR",
            "number": "90",
        }
    )
    return rows


def health_raw() -> list[dict[str, object]]:
    """Three invented centres. The latest declared year has a tie. The earlier year differs."""
    return [
        _health("SYN-A", "Centre", "2023", 1),
        _health("SYN-A", "Centre", "2024", 5),
        _health("SYN-B", "Clinic", "2023", 40),
        _health("SYN-B", "Clinic", "2024", 5),
        _health("SYN-C", "Post", "2023", 2),
        _health("SYN-C", "Post", "2024", 9),
    ]


def _health(code: str, name: str, year: str, value: int) -> dict[str, object]:
    return {
        "year": year,
        "region": "SYN Region",
        "lmntq": "SYN Region AR",
        "health_center_code": code,
        "health_center": name,
        "lmrkz_lshy": f"SYN {name} AR",
        "number_of_patient_visits": value,
    }


def _assumed_block(
    key: str,
    value: str | None,
    range_text: str | None,
    sweep: str | None,
    status: str,
) -> str:
    if value is None:
        return ""
    lines = [f"{key}:\n", f"  status: {status}\n", f"  value: {value}\n"]
    if range_text is not None:
        lines.append(f'  range: "{range_text}"\n')
    if sweep is not None:
        lines.append(f"  sweep: {sweep}\n")
    return "".join(lines)


def _token(value: str | None) -> str:
    if value is None:
        return "null"
    return f'"{value}"'
