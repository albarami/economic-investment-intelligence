"""Monthly asking rents as one source publishes them: the strict reader.

The source publishes, for a month, the median asking rent, the middle half and
the number of listings by area label and type of home. An asked rent is never
an achieved rent, a tenancy or a vacancy. ``listings_counted`` counts listings
and never homes: the source does not show that two listings are two homes.

The area label stays the publisher's, letter for letter. Two spellings are two
labels, and nothing here says whether they are one place or two. An empty
Arabic name stays empty: it is never filled from another row, month or list.
No label is matched to a district, a place, a building or a company, and every
row says ``not_reviewed`` for that match. Only the label of the whole country
is reviewed, in a file of its own.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from eii_core.calc.asking_rent_compare import (
    COUNTRY,
    FACT_LABEL,
    HOME_TYPES,
    NOT_REVIEWED,
    RENT_BASIS,
)

if TYPE_CHECKING:
    from eii_custodian.publicdata.fetch.registry import Entry

SOURCE_COLUMNS = (
    "month",
    "purpose",
    "area",
    "area_ar",
    "home_type",
    "median_qar",
    "middle_half_low_qar",
    "middle_half_high_qar",
    "listings_counted",
    "price_basis",
)
REVIEW_HEADER = ("area", "area_kind")
SALE_BASIS = "median asking price"
# The floor of the source itself: it publishes no group of fewer listings.
LISTINGS_FLOOR = 5
_BASIS = {"rent": RENT_BASIS, "sale": SALE_BASIS}
_BYTE_ORDER_MARK = b"\xef\xbb\xbf"
_MONTH = re.compile(r"(?!0000)[0-9]{4}-(?:0[1-9]|1[0-2])")
# Digits alone, no leading nought, short enough to be a number of riyals.
_WHOLE = re.compile(r"[1-9][0-9]{0,14}")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class AskingRentError(Exception):
    """The file is not the published shape. Nothing of it is released.

    The text names the reason word and the line number, never a label or an
    amount. It is raised outside every handler, so that neither its cause nor
    its context keeps an error that holds bytes of the file.
    """

    def __init__(self, reason: str, line: int | None = None) -> None:
        self.reason = reason
        self.line = line
        super().__init__(reason if line is None else f"{reason} line {line}")


@dataclass(frozen=True)
class RentRow:
    """One rent row of one month, as published.

    The three amounts are whole riyals a month. ``listings_counted`` is a
    count of listings, never of homes. ``area`` is the publisher's label.
    """

    month: str
    area: str
    area_ar: str | None
    home_type: str
    median_qar: int
    middle_half_low_qar: int
    middle_half_high_qar: int
    listings_counted: int
    price_basis: str
    area_match: str = NOT_REVIEWED


@dataclass(frozen=True)
class RentFile:
    """One parsed month: rows read = rows released + sale rows left out."""

    month: str
    rows: tuple[RentRow, ...]
    rows_read: int
    rows_released: int
    sale_rows_left_out: int


def parse_asking_rents(body: bytes, month: str) -> RentFile:
    """Return the typed rent rows of one file, or refuse the whole file.

    A sale row is checked like every other row, then left out and counted. It
    never comes out as a row.
    """
    if _MONTH.fullmatch(month) is None:
        raise AskingRentError("month")
    lines = _lines(body)
    if not lines or _cells(lines[0]) != list(SOURCE_COLUMNS):
        raise AskingRentError("header", 1)
    if len(lines) == 1:
        raise AskingRentError("empty", 1)
    rows: list[RentRow] = []
    sale_rows = 0
    groups: set[tuple[str, str, str]] = set()
    names: dict[str, str] = {}
    for number, line in enumerate(lines[1:], start=2):
        purpose, row = _row(_cells(line), month, number)
        group = (row.area, row.home_type, purpose)
        if group in groups:
            raise AskingRentError("repeated", number)
        groups.add(group)
        if row.area_ar is not None and names.setdefault(row.area, row.area_ar) != (
            row.area_ar
        ):
            raise AskingRentError("area_ar", number)
        if purpose == "sale":
            sale_rows += 1
        else:
            rows.append(row)
    return RentFile(month, tuple(rows), len(lines) - 1, len(rows), sale_rows)


def load_country_labels(path: Path) -> frozenset[str]:
    """Return the area labels that the review file confirms as the whole country.

    The file has the columns ``area,area_kind`` and the only kind is
    ``country``. A label is entered by the lead and checked by another maker;
    it is never guessed here.
    """
    from eii_custodian.publicdata.frame.checks import FrameError
    from eii_custodian.publicdata.frame.crosswalk import read_csv

    rows: list[dict[str, str]] | None = None
    try:
        rows = read_csv(path, header=REVIEW_HEADER)
    except (FrameError, OSError, UnicodeDecodeError):
        pass
    if rows is None:
        raise AskingRentError("review_file")
    labels: set[str] = set()
    for row in rows:
        if row["area"].strip() == "":
            raise AskingRentError("review_file")
        if row["area_kind"] != COUNTRY:
            raise AskingRentError("area_kind")
        if row["area"] in labels:
            raise AskingRentError("area_repeated")
        labels.add(row["area"])
    return frozenset(labels)


def asking_rent_rows(
    months: Sequence[tuple[Entry, RentFile]], country_labels: frozenset[str]
) -> list[dict[str, object]]:
    """Return the rows of the table: one for each area label, month and home type.

    Each month comes with the registry row it was read under, and the country
    labels are the set that ``load_country_labels`` returns. ``listing_count``
    is a count of listings and never of homes. A row holds no key of a
    district, zone, place, building or company and no coordinate, so no join
    can hang a figure on a building. Nothing is added up, averaged or filled
    from another row, month or list.
    """
    if not isinstance(country_labels, frozenset):
        raise AskingRentError("review_file")
    seen: set[str] = set()
    table: list[dict[str, object]] = []
    for entry, parsed in months:
        if _key_month(entry) != parsed.month:
            raise AskingRentError("month")
        if parsed.month in seen:
            raise AskingRentError("repeated")
        seen.add(parsed.month)
        table.extend(_table_row(entry, row, country_labels) for row in parsed.rows)
    return table


def read_rent_month(
    cache: Path, entry: Entry, digest: str
) -> tuple[RentFile, dict[str, Any]]:
    """Return one month from its selected snapshot: the parsed file and its receipt.

    The month is the end of the registry key. A changed byte, a wrong sum and a
    missing selection refuse through the errors of the snapshot reader.
    """
    from eii_custodian.publicdata.frame.build import read_cached

    body, receipt = read_cached(cache, entry, digest=digest, decode=bytes)
    return parse_asking_rents(body, _key_month(entry)), receipt


def _key_month(entry: Entry) -> str:
    return entry.key.rpartition("/")[2]


def _table_row(
    entry: Entry, row: RentRow, country_labels: frozenset[str]
) -> dict[str, object]:
    return {
        "area_label": row.area,
        "area_label_ar": row.area_ar,
        "area_kind": COUNTRY if row.area in country_labels else NOT_REVIEWED,
        "area_match": row.area_match,
        "period": row.month,
        "home_type": row.home_type,
        "rent_median_qar_month": row.median_qar,
        "rent_low_qar_month": row.middle_half_low_qar,
        "rent_high_qar_month": row.middle_half_high_qar,
        "listing_count": row.listings_counted,
        "fact_label": FACT_LABEL,
        "source_key": entry.key,
        "source_id": entry.source_id,
    }


def _lines(body: bytes) -> list[str]:
    """The lines of a UTF-8 body without a byte order mark, each ended by CR LF."""
    if body.startswith(_BYTE_ORDER_MARK):
        raise AskingRentError("encoding", 1)
    faulty_line = None
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError as error:
        faulty_line = body.count(b"\n", 0, error.start) + 1
    if faulty_line is not None:
        raise AskingRentError("encoding", faulty_line)
    lines = text.split("\r\n")
    if lines.pop() != "":
        raise AskingRentError("line_ends", len(lines) + 1)
    for number, line in enumerate(lines, start=1):
        if "\r" in line or "\n" in line:
            raise AskingRentError("line_ends", number)
        if _CONTROL.search(line) is not None:
            raise AskingRentError("encoding", number)
    return lines


def _cells(line: str) -> list[str] | None:
    """The cells of one line; None when its quotes do not close as CSV."""
    try:
        return next(csv.reader([line], strict=True), [])
    except csv.Error:
        return None


def _row(cells: list[str] | None, month: str, number: int) -> tuple[str, RentRow]:
    """One checked row with its purpose; a sale row is checked like every other."""
    if cells is None or len(cells) != len(SOURCE_COLUMNS):
        raise AskingRentError("row_shape", number)
    row_month, purpose, area, area_ar, home_type, median, low, high, count, basis = (
        cells
    )
    if row_month != month:
        raise AskingRentError("month", number)
    if purpose not in _BASIS:
        raise AskingRentError("purpose", number)
    if area.strip() == "":
        raise AskingRentError("area", number)
    if area_ar != "" and area_ar.strip() == "":
        raise AskingRentError("area_ar", number)
    if home_type not in HOME_TYPES:
        raise AskingRentError("home_type", number)
    median_qar, low_qar, high_qar = (
        _whole(cell, "amount", number) for cell in (median, low, high)
    )
    if not low_qar <= median_qar <= high_qar:
        raise AskingRentError("order", number)
    listings = _whole(count, "count", number)
    if listings < LISTINGS_FLOOR:
        raise AskingRentError("count_small", number)
    if basis != _BASIS[purpose]:
        raise AskingRentError("price_basis", number)
    return purpose, RentRow(
        month,
        area,
        area_ar or None,
        home_type,
        median_qar,
        low_qar,
        high_qar,
        listings,
        basis,
    )


def _whole(cell: str, reason: str, number: int) -> int:
    """A whole number above nought, written in digits alone, or a refusal."""
    if _WHOLE.fullmatch(cell) is None:
        raise AskingRentError(reason, number)
    return int(cell)
