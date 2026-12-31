"""The month shape of museum and exhibition visits from a held file; switched off.

Decision 0314 gives the years. The manifest names them, and a list that is not the
answer of the rule refuses. The result is a shape: no count of a venue leaves.
"""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path
from typing import cast

import yaml

from eii_custodian.mobility.models import MobilityRefusal
from eii_custodian.publicdata.additions.common import AdditionError
from eii_custodian.publicdata.additions.property_venues import (
    load_venue_crosswalk,
    museum_cells,
)
from eii_custodian.publicdata.fetch.page_schema import json_body
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.worldgen.calibration.manifest import PublicAnchor
from eii_custodian.worldgen.calibration.visitor_years import (
    MONTHS,
    exclusions,
    month_means,
    year_rule,
)
from eii_custodian.worldgen.employment.constants import FIELD_PAIR

MUSEUM_KEY = "visits_museum/visitors-of-museums-and-exhibition-by-month-and-museum"
MUSEUM_SOURCE = "visits_museum"
MEASURE = "number"
REVIEWED_FIELDS = frozenset({"closures", "excluded_years", "missing_forms", "venues"})
MONTH_INDEX = tuple(sorted(MONTHS))
UNIT = "share of the visits of a year"


def month_reviewed_bytes(review: Path, years: Path) -> bytes:
    """Build sorted reviewed JSON from the three committed review files."""
    try:
        field_map = yaml.safe_load(
            (review / "additions_property_venues.yaml").read_text("utf-8")
        )
        measure = field_map["missing_measures"][MUSEUM_KEY]
        if measure["field"] != MEASURE:
            raise ValueError("public_reviewed")
        named = yaml.safe_load(years.read_text("utf-8"))
        body = {
            "closures": named["closures"],
            "excluded_years": named["excluded_years"],
            "missing_forms": measure["forms"],
            "venues": sorted(
                [row["published_name"], row["venue_key"]]
                for row in load_venue_crosswalk(review / "venue_crosswalk.csv")
                if row["source_key"] == MUSEUM_KEY
            ),
        }
        packed = json.dumps(
            body, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
        _reviewed(packed)
    except (OSError, ValueError, yaml.YAMLError, KeyError, TypeError, AdditionError):
        pass
    else:
        return packed
    raise ValueError("public_reviewed")


def visitor_month_shape(
    files: tuple[tuple[Entry, PublicAnchor], ...],
    complete_years: tuple[int, ...],
    reviewed: bytes | None,
) -> tuple[tuple[str, Fraction], ...]:
    """Return the mean over the years of each month's share, from January on."""
    entry, anchor = _file(files)
    if type(complete_years) is not tuple:
        raise ValueError("public_years")
    held = _reviewed(reviewed)
    try:
        cells = _cells(entry, anchor, held)
        rule = year_rule(cells, *exclusions(_years(held)))
        named = tuple(sorted(complete_years)) == rule.admitted
        shares = month_means(cells, rule) if named else []
    except (
        ValueError,
        MobilityRefusal,
        AdditionError,
        RecursionError,
        KeyError,
        TypeError,
        ArithmeticError,  # a number whose exponent is too large
    ):
        pass
    else:
        if not named:
            raise ValueError("public_years")
        return tuple(zip(MONTH_INDEX, shares, strict=True))
    # Raise outside the handler so source text is absent even from the context.
    raise ValueError("public_computation")


def _file(files: tuple[tuple[Entry, PublicAnchor], ...]) -> tuple[Entry, PublicAnchor]:
    if type(files) is tuple and len(files) == 1:
        pair = files[0]
        if (
            type(pair) is tuple
            and len(pair) == FIELD_PAIR
            and type(pair[0]) is Entry
            and type(pair[1]) is PublicAnchor
        ):
            return pair
    raise ValueError("public_files")


def _years(held: dict[str, object]) -> dict[str, object]:
    return {name: held[name] for name in ("excluded_years", "closures")}


def _reviewed(reviewed: bytes | None) -> dict[str, object]:
    if type(reviewed) is not bytes:
        raise ValueError("public_reviewed")
    try:
        held = json_body(reviewed)
        if type(held) is dict and set(held) == REVIEWED_FIELDS:
            exclusions(_years(held))
            forms, venues = held["missing_forms"], held["venues"]
            if _texts(forms) and type(venues) is list and venues:
                if all(_texts(pair) and len(pair) == FIELD_PAIR for pair in venues):
                    if len({name for name, _key in venues}) == len(venues):
                        return held
    except (ValueError, RecursionError, TypeError, MobilityRefusal):
        pass
    raise ValueError("public_reviewed")


def _texts(value: object) -> bool:
    return (
        type(value) is list
        and bool(value)
        and all(type(item) is str and item.strip() for item in value)
    )


def _cells(
    entry: Entry, anchor: PublicAnchor, held: dict[str, object]
) -> tuple[tuple[str, str, int | None, str], ...]:
    if entry.source_id != MUSEUM_SOURCE or entry.key not in {MUSEUM_KEY, MUSEUM_SOURCE}:
        raise ValueError("wrong_source")
    if type(anchor.payload) is not bytes or sha256_hex(anchor.payload) != anchor.sha256:
        raise ValueError("source_hash")
    raw = json_body(anchor.payload)
    if type(raw) is not list or not raw or any(type(row) is not dict for row in raw):
        raise ValueError("source_rows")
    links = tuple(
        {
            "source_key": entry.key,
            "published_name": name,
            "venue_key": key,
            "place_id": "",
        }
        for name, key in cast(list[list[str]], held["venues"])
    )
    measure = {"field": MEASURE, "forms": held["missing_forms"]}
    return museum_cells(
        entry,
        cast(list[dict[str, object]], raw),
        {"missing_measures": {entry.key: measure}},
        {"venues": links},
    )
