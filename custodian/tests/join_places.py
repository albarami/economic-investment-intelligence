"""Invented raw places cross the real build and both movement producers.

Only the category review and its two inventories are repository reference data.
All place bytes, coordinates, source receipts and movement anchors are invented.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path

from custodian.tests.fixtures.places.invented import (
    place_row,
    receipt_for,
    write_places,
)
from custodian.tests.test_mobility_world_request import (
    FRAME,
    HOMES,
    JOBS,
    _ask,
    _parts,
)
from shapely.geometry import box

import h3
from eii_custodian.mobility.place_groups import grouped_venues, read_place_groups
from eii_custodian.publicdata.places.build import build_places
from eii_custodian.publicdata.places.read import read_place_file
from eii_custodian.publicdata.places.stage import render_place_rows

REVIEW = Path("custodian/publicdata/review")
TABLE = (REVIEW / "place_category_groups.csv").read_bytes()
CATEGORIES = (REVIEW / "places_ovt_categories.csv").read_bytes()
VENUES = (REVIEW / "busy_besttime_venues.csv").read_bytes()
KEYS = ("SYN-hotel", "SYN-shop", "SYN-museum")
MISSING = "SYN-category-missing"
POINTS = ((51.5, 25.3), (51.55, 25.35))
CELLS = tuple(h3.str_to_int(h3.latlng_to_cell(lat, lon, 9)) for lon, lat in POINTS)


def groups(table=TABLE, categories=CATEGORIES, venues=VENUES):
    selected = read_place_groups(table, categories=categories, venues=venues)
    return selected


def raw_places():
    """Hotel and shop share a square; the museum stands in the other square."""
    return [
        place_row(
            place_id=key,
            names={"primary": key},
            basic_category=category,
            lon=POINTS[position][0],
            lat=POINTS[position][1],
        )
        for key, category, position in (
            (KEYS[0], "hotel", 0),
            (KEYS[1], "department_store", 0),
            (KEYS[2], "museum", 1),
            (MISSING, None, 0),
        )
    ]


def crossing(directory, raw=None):
    """No hand-written staged row: the real renderer owns every JSONL line."""
    path = directory / "SYN-raw.parquet"
    write_places(path, raw_places() if raw is None else raw)
    decoded = read_place_file(path, "ar")
    built = build_places(
        path,
        arabic_tag="ar",
        boundary=box(51.4, 25.2, 51.6, 25.4),
        grid=[{"cell": cell} for cell in CELLS],
        attribution=(("syn-source", "SYN-LICENCE"),),
        categories_path=REVIEW / "places_ovt_categories.csv",
        places_receipt=receipt_for(path),
    )
    retained = built.places
    staged = directory / "SYN-staged.jsonl"
    staged.write_text(
        render_place_rows(retained, built.display_context), encoding="utf-8"
    )
    return decoded, built, staged


def request(directory, staged, mapping=None):
    """Reuse the existing smallest request; only its place handoff is replaced."""
    first, second = CELLS
    frame = (
        replace(FRAME[0], cell=first),
        replace(FRAME[1], cell=second),
        *FRAME[2:],
    )
    selected = groups() if mapping is None else mapping
    parts = _parts(
        directory,
        places_path=staged,
        frame=frame,
        reviewed_categories=frozenset(row.category for row in selected.categories.rows),
        lodging_categories=frozenset({"hotel"}),
        mapping=selected.categories,
        homes=(replace(HOMES[0], cell=first), replace(HOMES[1], cell=second)),
        jobs=(replace(JOBS[0], cell=first), replace(JOBS[1], cell=second)),
    )
    return _ask(**parts)


@dataclass
class Seen:
    """Actual file opens and actual row arguments, before delegation."""

    reads: list
    visitors: list
    attraction: list


def observe(monkeypatch, staged):
    """Spies delegate to both real producers, retaining their exact arguments."""
    import eii_custodian.mobility.world_request as world

    seen = Seen([], [], [])
    original_open = Path.open
    original_visitors = world.visitor_levels_from_rows
    original_attraction = world.cell_pull

    def opened(path, mode="r", *args, **kwargs):
        if path == staged and mode == "r":
            seen.reads.append(path)
        return original_open(path, mode, *args, **kwargs)

    def visitors(*args, **kwargs):
        seen.visitors.append(args[4])
        return original_visitors(*args, **kwargs)

    def attraction(**kwargs):
        seen.attraction.append(kwargs["places"])
        return original_attraction(**kwargs)

    monkeypatch.setattr(Path, "open", opened)
    monkeypatch.setattr(world, "visitor_levels_from_rows", visitors)
    monkeypatch.setattr(world, "cell_pull", attraction)
    return seen


def changed_category(staged, variant):
    """Change just one field of a rendered line, retaining all other fields."""
    rows = [json.loads(line) for line in staged.read_text().splitlines()]
    if variant == "absent":
        del rows[0]["category"]
    else:
        rows[0]["category"] = {"null": None, "blank": ""}[variant]
    staged.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return rows[0]


def venues_for_trips(selected):
    return grouped_venues(VENUES, selected)
