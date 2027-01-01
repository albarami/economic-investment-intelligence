"""Municipal hotel-facility shares from a held public file; switched off."""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path
from typing import cast

import yaml

from eii_custodian.mobility.models import MobilityRefusal
from eii_custodian.mobility.visitors import _year_text, project_hotels
from eii_custodian.publicdata.fetch.page_schema import json_body
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.frame.crosswalk import (
    municipality_keys,
    normalise_name,
    read_csv,
)
from eii_custodian.publicdata.series.parse import parse_rows
from eii_custodian.worldgen.calibration.hotel_figures import municipal_hotel_shares
from eii_custodian.worldgen.calibration.manifest import PublicAnchor
from eii_custodian.worldgen.employment.constants import FIELD_PAIR

HOTEL_KEY = "hotels_muni/hotels-and-hotel-apartments-by-municipality"
HOTEL_SOURCE = "hotels_muni"
NAME_FIELDS = ("municipality", "lbldy")
NAMES_HEADER = ("name", "municipality_code")
REVIEWED_FIELDS = frozenset({"names", "facility_pairs"})
METHOD = (
    "eii_custodian.worldgen.calibration.hotel_shares.hotel_share_by_municipality@v1"
)
MUNICIPALITY_CODES = ("1", "2", "3", "4", "5", "6", "7", "8")
UNIT = "share of facilities (hotels and hotel apartments), not rooms or guests"


def hotel_reviewed_bytes(review: Path) -> bytes:
    """Build sorted reviewed JSON from the two committed review files."""
    try:
        names = _name_rows(review)
        pairs = _pair_rows(review)
        body = {"facility_pairs": pairs, "names": names}
        return json.dumps(
            body, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    except (OSError, UnicodeError, ValueError, yaml.YAMLError, KeyError, TypeError):
        pass
    raise ValueError("public_reviewed")


def hotel_share_by_municipality(
    files: tuple[tuple[Entry, PublicAnchor], ...],
    complete_years: tuple[int, ...],
    reviewed: bytes | None,
) -> tuple[tuple[str, Fraction], ...]:
    """Return latest-year facility shares in closed municipality-code order."""
    entry, anchor = _file(files, complete_years)
    reviewed_map = _reviewed(reviewed)
    try:
        return _shares(entry, anchor, reviewed_map)
    except (
        ValueError,
        MobilityRefusal,
        RecursionError,
        KeyError,
        TypeError,
        ArithmeticError,  # a number whose exponent is too large
    ):
        pass
    # Raise outside the handler so source text is absent even from the context.
    raise ValueError("public_computation")


def _file(
    files: tuple[tuple[Entry, PublicAnchor], ...], complete_years: tuple[int, ...]
) -> tuple[Entry, PublicAnchor]:
    if type(files) is not tuple or len(files) != 1:
        raise ValueError("public_files")
    if type(complete_years) is not tuple or complete_years:
        raise ValueError("public_years")
    pair = files[0]
    try:
        entry, anchor = pair
    except (TypeError, ValueError):
        pass
    else:
        if (
            type(pair) is tuple
            and type(entry) is Entry
            and type(anchor) is PublicAnchor
        ):
            return entry, anchor
    raise ValueError("public_files")


def _reviewed(reviewed: bytes | None) -> dict[str, list[list[str]]]:
    if type(reviewed) is not bytes:
        raise ValueError("public_reviewed")
    try:
        loaded = json_body(reviewed)
        if type(loaded) is dict and set(loaded) == REVIEWED_FIELDS:
            names = _text_pairs(loaded["names"])
            pairs = _text_pairs(loaded["facility_pairs"])
            _refuse_name_conflicts(names)
            if len({tuple(pair) for pair in pairs}) != len(pairs):
                raise ValueError("public_reviewed")
            return {"names": names, "facility_pairs": pairs}
    except (ValueError, RecursionError, ArithmeticError):
        pass
    raise ValueError("public_reviewed")


def _text_pairs(value: object) -> list[list[str]]:
    if type(value) is not list or not value:
        raise ValueError("public_reviewed")
    pairs: list[list[str]] = []
    for item in value:
        if (
            type(item) is not list
            or len(item) != FIELD_PAIR
            or any(type(part) is not str or not part.strip() for part in item)
        ):
            raise ValueError("public_reviewed")
        pairs.append([item[0], item[1]])
    return pairs


def _refuse_name_conflicts(names: list[list[str]]) -> None:
    seen: dict[str, str] = {}
    for spelling, code in names:
        key = normalise_name(spelling)
        if key in seen and seen[key] != code:
            raise ValueError("public_reviewed")
        seen[key] = code


def _name_rows(review: Path) -> list[list[str]]:
    rows = read_csv(review / "municipality_names.csv", header=NAMES_HEADER)
    if not rows:
        raise ValueError("public_reviewed")
    known = {row["municipality_code"] for row in rows}
    found: dict[str, str] = {}
    ordered: list[list[str]] = []
    for row in rows:
        spelling = normalise_name(row["name"])
        code = row["municipality_code"]
        if not spelling or not code.strip() or code not in known:
            raise ValueError("public_reviewed")
        if spelling in found and found[spelling] != code:
            raise ValueError("public_reviewed")
        if spelling not in found:
            found[spelling] = code
            ordered.append([spelling, code])
    if not ordered:
        raise ValueError("public_reviewed")
    return sorted(ordered)


def _pair_rows(review: Path) -> list[list[str]]:
    loaded = yaml.safe_load((review / "additions_municipal.yaml").read_text("utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError("public_reviewed")
    pairs = _text_pairs(loaded.get("facility_pairs"))
    if len({tuple(pair) for pair in pairs}) != len(pairs):
        raise ValueError("public_reviewed")
    return sorted(pairs)


def _shares(
    entry: Entry, anchor: PublicAnchor, reviewed: dict[str, list[list[str]]]
) -> tuple[tuple[str, Fraction], ...]:
    if entry.source_id != HOTEL_SOURCE or entry.key not in {HOTEL_KEY, HOTEL_SOURCE}:
        raise ValueError("wrong_source")
    if type(anchor.payload) is not bytes or sha256_hex(anchor.payload) != anchor.sha256:
        raise ValueError("source_hash")
    raw = json_body(anchor.payload)
    if type(raw) is not list or not raw or any(type(row) is not dict for row in raw):
        raise ValueError("source_rows")
    # hotels_muni is absent from FIELD_MAP, so confirmed_rows cannot run; parse_rows
    # checks the registry columns and types of this entry.
    confirmed = parse_rows(
        entry,
        cast(list[dict[str, object]], raw),
        {name: name for name, _kind in entry.columns},
    )
    projected = _projected_rows(entry, anchor, confirmed, reviewed)
    shares = dict(municipal_hotel_shares(project_hotels(projected)).shares)
    codes = _index(reviewed["names"])
    if set(shares) != set(codes):
        raise ValueError("incomplete_index")
    return tuple((code, shares[code]) for code in codes)


def _projected_rows(
    entry: Entry,
    anchor: PublicAnchor,
    confirmed: list[dict[str, object]],
    reviewed: dict[str, list[list[str]]],
) -> list[dict[str, object]]:
    names = [
        {"name": spelling, "municipality_code": code}
        for spelling, code in reviewed["names"]
    ]
    records = [
        {field: cast(str, row[field]) for field in NAME_FIELDS} for row in confirmed
    ]
    codes = municipality_keys(entry.source_id, records, NAME_FIELDS, names, None)
    pairs = {(english, arabic) for english, arabic in reviewed["facility_pairs"]}
    types = {english for english, _arabic in reviewed["facility_pairs"]}
    built: list[dict[str, object]] = []
    latest_rows: list[tuple[str, str, str]] = []
    years: set[str] = set()
    for row, code in zip(confirmed, codes, strict=True):
        year = cast(str, row["year"])
        # ASCII alone: years are compared as text, and other digits sort after these.
        if _year_text(year) is None or not year.isascii():
            raise ValueError("period_form")
        count = row["number"]
        if type(count) is not int or count < 0:
            raise ValueError("bad_count")
        facility = _paired(
            cast(str, row["facility_type"]), cast(str, row["nw_lmnsh"]), pairs
        )
        years.add(year)
        built.append(
            {
                "municipality_code": code,
                "period": year,
                "facility_type": facility,
                "facility_count": count,
                "source_key": HOTEL_KEY,
                "publisher": anchor.publisher,
                "licence_id": anchor.licence,
                "licence_basis": entry.licence_basis,
                "retrieved_utc": anchor.retrieved_on,
                "sha256": anchor.sha256,
                "method": METHOD,
            }
        )
        latest_rows.append((code, year, facility))
    latest = max(years)
    _complete_latest(latest_rows, latest, _index(reviewed["names"]), types)
    return built


def _paired(english: str, arabic: str, pairs: set[tuple[str, str]]) -> str:
    if (english, arabic) in pairs:
        return english
    raise ValueError("facility_pair")


def _complete_latest(
    rows: list[tuple[str, str, str]],
    latest: str,
    codes: tuple[str, ...],
    types: set[str],
) -> None:
    found = {(code, facility) for code, year, facility in rows if year == latest}
    needed = {(code, facility) for code in codes for facility in types}
    if found != needed:
        raise ValueError("incomplete_latest")
    counts: dict[tuple[str, str], int] = {}
    for code, year, facility in rows:
        if year != latest:
            continue
        key = (code, facility)
        counts[key] = counts.get(key, 0) + 1
        if counts[key] != 1:
            raise ValueError("duplicate_latest")


def _index(names: list[list[str]]) -> tuple[str, ...]:
    return tuple(sorted({code for _spelling, code in names}))
