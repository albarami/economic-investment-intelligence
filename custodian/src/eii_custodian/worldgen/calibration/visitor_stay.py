"""Disabled mean-stay declaration and its byte-only adapter.

The real export's labels have not been read or reviewed. No reviewed list is
installed here, and no real-table label is a default. This row is deliberately
outside COMPUTED. Reviewed bytes must be one JSON object with exactly months,
guests_label, nights_label, definition, nights_from_year, file_years,
description_years and difference. The definition holds the publisher's words
with page, date and file hash; a second maker reads whether those words say
enough. The existing method still selects the latest complete year of the
file; this adapter refuses unless that year is admitted and every judged
complete year has at least as many nights as guests. This row therefore takes
no complete_years selection.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from fractions import Fraction

from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.series.stay_length import (
    _labels,
    _rows,
    mean_length_of_stay,
)
from eii_custodian.worldgen.calibration.computed import ComputedRow
from eii_custodian.worldgen.calibration.manifest import PublicAnchor
from eii_custodian.worldgen.employment.constants import (
    MONTHS_PER_YEAR,
    RECORD_PAIR,
    WRITTEN_YEAR_FIRST,
    WRITTEN_YEAR_LAST,
)
from eii_custodian.worldgen.sealed import json_object, valid_hash

_LIST_FIELDS = frozenset(
    {
        "months",
        "guests_label",
        "nights_label",
        "definition",
        "nights_from_year",
        "file_years",
        "description_years",
        "difference",
    }
)
_DEFINITION_FIELDS = frozenset({"words", "page", "date", "sha256"})
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _whole(value: object) -> int:
    if type(value) is not int:
        raise ValueError
    return value


def _year(value: object) -> int:
    year = _whole(value)
    if year < WRITTEN_YEAR_FIRST or year > WRITTEN_YEAR_LAST:
        raise ValueError
    return year


def _span(value: object) -> tuple[int, int]:
    if type(value) is not list or len(value) != RECORD_PAIR:
        raise ValueError
    first, last = _year(value[0]), _year(value[1])
    if first > last:
        raise ValueError
    return first, last


def _calendar(value: object) -> None:
    if type(value) is not str or _DATE.fullmatch(value) is None:
        raise ValueError
    date.fromisoformat(value)


def _letters(text: str) -> str:
    return "".join(sign for sign in text.casefold() if sign.isalnum())


def _only_labels(text: str, labels: tuple[str, ...]) -> bool:
    """Whether the text is nothing but the labels, one after another, in any order.

    The places that a run of whole labels can reach are followed from the start,
    so labels that begin or end alike leave no rest behind.
    """
    reached = {0}
    for place in range(len(text)):
        if place in reached:
            reached |= {place + len(x) for x in labels if text.startswith(x, place)}
    return len(text) in reached


def _definition(value: object, guests: str, nights: str) -> None:
    if type(value) is not dict or set(value) != _DEFINITION_FIELDS:
        raise ValueError
    words = value["words"]
    if type(words) is not str:
        raise ValueError
    # The labels alone define nothing, in any order and with any signs between.
    if _only_labels(_letters(words), (_letters(guests), _letters(nights))):
        raise ValueError
    page = _whole(value["page"])
    if page < 1:
        raise ValueError
    _calendar(value["date"])
    if not valid_hash(value["sha256"]):
        raise ValueError


def _reviewed(
    body: bytes | None,
) -> tuple[tuple[str, ...], str, str, int | None, tuple[int, int]]:
    failed = False
    months: tuple[str, ...] = ()
    guests = nights = ""
    start: int | None = None
    years = (WRITTEN_YEAR_FIRST, WRITTEN_YEAR_FIRST)
    try:
        if type(body) is not bytes:
            raise ValueError
        document = json_object(body, "WORLD_INPUT")
        if set(document) != _LIST_FIELDS:
            raise ValueError
        _labels(document["months"], document["guests_label"], document["nights_label"])
        months = tuple(document["months"])
        guests, nights = document["guests_label"], document["nights_label"]
        _definition(document["definition"], guests, nights)
        file_years = _span(document["file_years"])
        description_years = _span(document["description_years"])
        start_value = document["nights_from_year"]
        if start_value is None:
            start = None
        else:
            start = _year(start_value)
            if start < file_years[0] or start > file_years[1]:
                raise ValueError
        difference = document["difference"]
        if file_years == description_years:
            if difference is not None:
                raise ValueError
        elif type(difference) is not str or not difference.strip():
            raise ValueError
        years = file_years
    except Exception:
        failed = True
    if failed:
        raise ValueError("STAY_REVIEWED")
    return months, guests, nights, start, years


def _held(
    rows: list[dict[str, object]],
    months: tuple[str, ...],
    guests_label: str,
    nights_label: str,
) -> dict[int, dict[str, dict[str, int]]]:
    pattern = re.compile(
        r"(?P<year>[0-9]{4}) (?P<measure>"
        + re.escape(guests_label)
        + "|"
        + re.escape(nights_label)
        + ")"
    )
    years: dict[int, dict[str, dict[str, int]]] = {}
    for row in rows:
        match = pattern.fullmatch(str(row["year"]))
        if match is None:
            raise ValueError
        year, measure = int(match["year"]), match["measure"]
        month = str(row["month"])
        if month not in months:
            raise ValueError
        value = Decimal(str(row["value"]))
        if value < 0 or value != value.to_integral_value():
            raise ValueError
        held = years.setdefault(year, {}).setdefault(measure, {})
        if month in held:
            raise ValueError
        held[month] = int(value)
    if not years:
        raise ValueError
    return years


def _complete(
    measures: dict[str, dict[str, int]], guests_label: str, nights_label: str
) -> bool:
    return all(
        len(measures.get(label, {})) == MONTHS_PER_YEAR
        for label in (guests_label, nights_label)
    )


def _check_file(
    rows: list[dict[str, object]],
    months: tuple[str, ...],
    guests: str,
    nights: str,
    start: int | None,
    file_years: tuple[int, int],
) -> None:
    held = _held(rows, months, guests, nights)
    present = (min(held), max(held))
    if present != file_years:
        raise ValueError
    complete = [
        year for year, measures in held.items() if _complete(measures, guests, nights)
    ]
    # The method takes the latest complete year: it is judged, or none is left.
    judged = [year for year in complete if start is None or year >= start]
    if not judged:
        raise ValueError
    for year in judged:
        guest_total = sum(held[year][guests].values())
        night_total = sum(held[year][nights].values())
        if night_total < guest_total:
            raise ValueError


def visitor_stay(
    files: tuple[tuple[Entry, PublicAnchor], ...],
    complete_years: tuple[int, ...],
    reviewed: bytes | None,
) -> Fraction:
    """Return {guest nights}/{guests} as exact {nights per guest}, unrounded."""
    if (
        type(files) is not tuple
        or len(files) != 1
        or type(files[0]) is not tuple
        or len(files[0]) != RECORD_PAIR
        or type(files[0][0]) is not Entry
        or type(files[0][1]) is not PublicAnchor
        or type(complete_years) is not tuple
        or complete_years != ()
    ):
        raise ValueError("STAY_INPUT")
    months, guests, nights, start, file_years = _reviewed(reviewed)
    entry, anchor = files[0]
    failed = False
    result: Fraction = Fraction(0)
    try:
        if type(anchor.payload) is not bytes:
            raise ValueError
        if sha256_hex(anchor.payload) != anchor.sha256:
            raise ValueError
        rows = _rows(entry, anchor.payload)
        _check_file(rows, months, guests, nights, start, file_years)
        result = mean_length_of_stay(
            entry, anchor.payload, anchor.sha256, months, guests, nights
        ).ratio
    except Exception:
        failed = True
    if failed:
        raise ValueError("STAY_FUNCTION")
    return result


VISITOR_STAY = ComputedRow(
    key="mob.visitor_stay_nights",
    computed_by="visitor_stay",
    version="v2",
    function=visitor_stay,
    source_keys=("hotel_ext",),
    source_ids=("hotel_ext",),
    unit="nights per guest",
    result="number",
    needs_complete_years=False,
    file_keys=("hotel_ext/number-of-hotel-guests-and-nights-of-stay-by-month",),
)
