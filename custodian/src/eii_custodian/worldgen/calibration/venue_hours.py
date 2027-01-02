"""Public venue-hour shares, without any ASSUMED entry or flat fallback.

The repository's provider groups do not map to the ten mobility groups: no
approved mapping exists, so that reviewed list is refused. Venue-to-place
matches and the projection/receipt checks belong before this call, in the
existing admission path; this function does neither check.
"""

from dataclasses import fields
from fractions import Fraction
from pathlib import Path
from typing import cast

from eii_custodian.mobility.cache_admission import _BytesFile
from eii_custodian.mobility.cell_weights import GROUPS
from eii_custodian.mobility.hourly import DAY_TYPES, pool_venue_shapes
from eii_custodian.mobility.models import (
    HOURS,
    BusynessRow,
    MobilityRefusal,
    VenueGroupLink,
)
from eii_custodian.publicdata.busyness.review import load_venues
from eii_custodian.publicdata.fetch.page_schema import json_body
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.worldgen.calibration.computed import NO_SHAPE
from eii_custodian.worldgen.calibration.manifest import PublicAnchor
from eii_custodian.worldgen.calibration.weekly_hours import _file

MEMBERS = tuple(f"{group}.{day}" for group in GROUPS for day in DAY_TYPES)
PARTS = tuple(str(hour) for hour in range(HOURS))
UNIT = "share of one hour in the day's relative busyness, never a number of people"


def hourly_shape_by_category(
    files: tuple[tuple[Entry, PublicAnchor], ...],
    complete_years: tuple[int, ...],
    reviewed: bytes | None,
) -> tuple[tuple[str, int, tuple[tuple[str, Fraction], ...] | str], ...]:
    """Pool exact daily shares and count kept venues; fewer than two has no shape."""
    entry, anchor = _file(files)
    if type(complete_years) is not tuple or complete_years:
        raise ValueError("public_years")
    if reviewed is None:
        raise ValueError("public_reviewed_missing")
    venues = None
    try:
        if type(reviewed) is bytes:
            venues = load_venues(cast(Path, _BytesFile(reviewed)))
    except (ValueError, UnicodeError):
        pass
    if venues is None:
        raise ValueError("public_reviewed")
    if any(venue["category_group"] not in GROUPS for venue in venues):
        raise ValueError("public_group")
    if entry.source_id != "busy_besttime" or entry.key != "busy_besttime":
        raise ValueError("public_source")
    links = tuple(
        VenueGroupLink(venue["place_id"], venue["category_group"]) for venue in venues
    )
    known = {link.place_id for link in links}
    columns = {field.name for field in fields(BusynessRow)}
    reason = "public_row_json"
    try:
        rows = []
        seen = set()
        for line in anchor.payload.splitlines():
            reason = "public_row_json"
            raw = json_body(line)
            reason = "public_row_object"
            if type(raw) is not dict:
                raise ValueError
            reason = "public_row_missing"
            if columns - raw.keys():
                raise ValueError
            reason = "public_row_extra"
            if raw.keys() - columns:
                raise ValueError
            reason = "public_source"
            if raw["source_id"] != "busy_besttime":
                raise ValueError
            reason = "public_venue"
            if raw["place_id"] not in known:
                raise ValueError
            reason = "public_duplicate"
            identity = (raw["place_id"], raw["day_of_week"], raw["hour"])
            if identity in seen:
                raise ValueError
            seen.add(identity)
            rows.append(BusynessRow(**raw))
        reason = "public_computation"
        pooled = pool_venue_shapes(rows, links)
        found = {f"{day.category}.{day.day_type}": day for day in pooled.days}
        # Shares are {relative index / daily relative-index sum}, not weights
        # scaled by HOURS and never {people}. Counts are {kept venues}.
        return tuple(
            (
                member,
                found[member].kept_venues,
                NO_SHAPE
                if found[member].shares is None
                else tuple(
                    zip(
                        PARTS,
                        cast(tuple[Fraction, ...], found[member].shares),
                        strict=True,
                    )
                ),
            )
            if member in found
            else (member, 0, NO_SHAPE)
            for member in MEMBERS
        )
    except (
        ValueError,
        TypeError,
        KeyError,
        RecursionError,
        ArithmeticError,
        MobilityRefusal,
    ):
        pass
    # Outside the handler: no venue, group, value or inner exception chain escapes.
    raise ValueError(reason)
