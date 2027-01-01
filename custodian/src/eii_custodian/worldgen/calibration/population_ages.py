"""Residents by age and by sex of each municipality, two held files; switched off.

The source repeats one count over several years: its rows of 2020 to 2023 are equal,
and its titles say December 2020. So the year is named here, and it is 2020.
A result row is one age group or one sex of one municipality, never both together.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import cast

import yaml

from eii_custodian.publicdata.fetch.page_schema import json_body
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.frame.checks import FrameError
from eii_custodian.publicdata.frame.crosswalk import municipality_keys
from eii_custodian.publicdata.series.parse import parse_rows
from eii_custodian.worldgen.calibration.hotel_shares import (
    MUNICIPALITY_CODES,
    _name_rows,
    _refuse_name_conflicts,
    _text_pairs,
)
from eii_custodian.worldgen.calibration.manifest import PublicAnchor
from eii_custodian.worldgen.employment.constants import FIELD_PAIR

SOURCE = "pop_muni_age_sex"
_SLUG = "{}-population-by-municipality-and-age-groups-december-2020"
FEMALE_KEY = f"{SOURCE}/{_SLUG.format('females')}"
MALE_KEY = f"{SOURCE}/{_SLUG.format('males')}"
# Each file with its sex and the name of its year column.
FILES = ((FEMALE_KEY, "female", "years"), (MALE_KEY, "male", "year"))
YEAR = "2020"
AGE_FIELDS = ("age_groups_in_years", "fy_t_l_mr_blsnwt")
NAME_FIELDS = ("municipality", "lbldy")
# As the movement reads them: "from-to" or "from+". Its "0" is written "0-0" here.
AGES = tuple(
    "0-0 1-4 5-9 10-14 15-19 20-24 25-29 30-34 35-39 40-44 45-49 "
    "50-54 55-59 60-64 65-69 70-74 75-79 80+".split()
)
SEXES = ("female", "male")
INDEX = tuple(
    f"{code} {part}" for code in MUNICIPALITY_CODES for part in (*AGES, *SEXES)
)
REVIEWED_FIELDS = frozenset({"ages", "names"})
UNIT = "persons"


def ages_reviewed_bytes(review: Path) -> bytes:
    """Build sorted reviewed JSON from the two committed review files."""
    try:
        loaded = yaml.safe_load((review / "additions_splits.yaml").read_text("utf-8"))
        vocab = loaded["vocab"]
        labels = {label: label for label in vocab["ages_population"]}
        labels |= vocab["ages_population_aliases"]
        body = {
            "ages": sorted([name, _age(held)] for name, held in labels.items()),
            "names": _name_rows(review),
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


def _age(held: str) -> str:
    text = held.replace(" ", "")
    return f"{text}-{text}" if text.isdigit() else text


def population_by_age_and_sex(
    files: tuple[tuple[Entry, PublicAnchor], ...],
    complete_years: tuple[int, ...],
    reviewed: bytes | None,
) -> tuple[tuple[str, int], ...]:
    """Return residents of 2020 by age, then by sex, for each municipality code."""
    handed = _files(files)
    if type(complete_years) is not tuple or complete_years:
        raise ValueError("public_years")
    ages, names = _reviewed(reviewed)
    try:
        counts = dict.fromkeys(INDEX, 0)
        for (entry, anchor), (_key, sex, year) in zip(handed, FILES, strict=True):
            for (code, age), count in _cells(entry, anchor, year, ages, names).items():
                counts[f"{code} {age}"] += count
                counts[f"{code} {sex}"] += count
        return tuple((label, counts[label]) for label in INDEX)
    except (
        ValueError,
        FrameError,
        KeyError,
        TypeError,
        RecursionError,
        ArithmeticError,
    ):
        pass
    # Raise outside the handler so source text is absent even from the context.
    raise ValueError("public_computation")


def _files(
    files: tuple[tuple[Entry, PublicAnchor], ...],
) -> tuple[tuple[Entry, PublicAnchor], ...]:
    if (
        type(files) is tuple
        and len(files) == len(FILES)
        and all(
            type(pair) is tuple
            and len(pair) == FIELD_PAIR
            and type(pair[0]) is Entry
            and type(pair[1]) is PublicAnchor
            for pair in files
        )
        and [entry.key for entry, _anchor in files] == [key for key, _s, _y in FILES]
        and all(entry.source_id == SOURCE for entry, _anchor in files)
    ):
        return files
    raise ValueError("public_files")


def _reviewed(reviewed: bytes | None) -> tuple[dict[str, str], list[dict[str, str]]]:
    if type(reviewed) is not bytes:
        raise ValueError("public_reviewed")
    try:
        held = json_body(reviewed)
        if type(held) is dict and set(held) == REVIEWED_FIELDS:
            pairs, names = _text_pairs(held["ages"]), _text_pairs(held["names"])
            _refuse_name_conflicts(names)
            ages = {label: age for label, age in pairs}
            if (
                len(ages) == len(pairs)
                and set(ages.values()) == set(AGES)
                and {code for _name, code in names} == set(MUNICIPALITY_CODES)
            ):
                return ages, [
                    {"name": name, "municipality_code": code} for name, code in names
                ]
    except (ValueError, RecursionError):
        pass
    raise ValueError("public_reviewed")


def _cells(
    entry: Entry,
    anchor: PublicAnchor,
    year: str,
    ages: dict[str, str],
    names: list[dict[str, str]],
) -> dict[tuple[str, str], int]:
    """Each municipality and age group of the year once, and none missing."""
    if sha256_hex(anchor.payload) != anchor.sha256:
        raise ValueError("source_hash")
    raw = json_body(anchor.payload)
    columns = {name for name, _kind in entry.columns}
    if type(raw) is not list or any(
        type(row) is not dict or set(row) != columns for row in raw
    ):
        raise ValueError("source_rows")
    # One file also carries a point and an outline of the place. The shared reader
    # has no such type, and nothing here reads them.
    read = tuple(pair for pair in entry.columns if pair[1] != "object")
    fields = {name: name for name, _kind in read}
    rows = [
        row
        for row in parse_rows(
            replace(entry, columns=read),
            [{name: row[name] for name in fields} for row in raw],
            fields,
        )
        if row[year] == YEAR
    ]
    records = [{field: cast(str, row[field]) for field in NAME_FIELDS} for row in rows]
    codes = municipality_keys(entry.source_id, records, NAME_FIELDS, names, None)
    found: dict[tuple[str, str], int] = {}
    for row, code in zip(rows, codes, strict=True):
        english, arabic = (ages[cast(str, row[field])] for field in AGE_FIELDS)
        value = row["value"]
        count = int(cast(int, value))
        if english != arabic or count != value or count < 0:
            raise ValueError("source_cell")
        if (code, english) in found:
            raise ValueError("source_twice")
        found[code, english] = count
    if len(found) != len(MUNICIPALITY_CODES) * len(AGES):
        raise ValueError("source_incomplete")
    return found
