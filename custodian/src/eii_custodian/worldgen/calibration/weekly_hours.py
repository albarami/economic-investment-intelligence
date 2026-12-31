"""Weekly hours by activity section from a held public file; switched off.

The categories of the source's split are summed before a figure leaves, weighted by
persons (decision 0023). Neither a category nor its count is in the result.
"""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path

import yaml

from eii_custodian.publicdata.fetch.page_schema import json_body
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.series.year_figures import weekly_hours_by_activity
from eii_custodian.worldgen.calibration.manifest import PublicAnchor
from eii_custodian.worldgen.employment.constants import FIELD_PAIR

HOURS_SOURCE = "work_hours_act"
LIST_FIELDS = frozenset({"activities", "categories", "source_key", "status"})
REVIEWED_FIELDS = frozenset({"activities", "categories"})
# ISIC Rev.4 has 21 sections. The source publishes no hours for A and for T.
SECTIONS = tuple("BCDEFGHIJKLMNOPQRSU")
UNIT = "average actual hours in a week for each employed person"


def hours_reviewed_bytes(path: Path) -> bytes:
    """Build sorted reviewed JSON from the committed list of names and sections."""
    try:
        held = yaml.safe_load(path.read_text("utf-8"))
        if set(held) != LIST_FIELDS or held["source_key"] != HOURS_SOURCE:
            raise ValueError("public_reviewed")
        body = {
            "activities": sorted(
                [name, key] for name, key in held["activities"].items()
            ),
            "categories": sorted(held["categories"]),
        }
        packed = json.dumps(
            body, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
        _reviewed(packed)
    except (OSError, ValueError, yaml.YAMLError, KeyError, TypeError, AttributeError):
        pass
    else:
        return packed
    raise ValueError("public_reviewed")


def weekly_hours_by_section(
    files: tuple[tuple[Entry, PublicAnchor], ...],
    complete_years: tuple[int, ...],
    reviewed: bytes | None,
) -> tuple[tuple[str, Fraction], ...]:
    """Return hours in a week for each published section, in the order of ISIC."""
    entry, anchor = _file(files)
    if type(complete_years) is not tuple or complete_years:
        raise ValueError("public_years")
    sections, categories = _reviewed(reviewed)
    try:
        found = weekly_hours_by_activity(
            entry, anchor.payload, anchor.sha256, set(sections), categories
        ).hours_by_activity
        hours = {sections[name]: value for name, value in found}
        return tuple((section, hours[section]) for section in SECTIONS)
    except (ValueError, KeyError, TypeError, RecursionError, ArithmeticError):
        pass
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


def _reviewed(reviewed: bytes | None) -> tuple[dict[str, str], frozenset[str]]:
    if type(reviewed) is not bytes:
        raise ValueError("public_reviewed")
    try:
        held = json_body(reviewed)
        if type(held) is dict and set(held) == REVIEWED_FIELDS:
            pairs, categories = held["activities"], held["categories"]
            if type(pairs) is list and _texts(categories):
                if all(_texts(pair) and len(pair) == FIELD_PAIR for pair in pairs):
                    sections = {name: section for name, section in pairs}
                    # One name for each section, and each section once.
                    if len(sections) == len(pairs) and (
                        sorted(sections.values()) == sorted(SECTIONS)
                    ):
                        return sections, frozenset(categories)
    except (ValueError, RecursionError, TypeError):
        pass
    raise ValueError("public_reviewed")


def _texts(value: object) -> bool:
    return (
        type(value) is list
        and bool(value)
        and all(type(item) is str and item.strip() for item in value)
        and len(set(value)) == len(value)
    )
