"""Unconnected extract door: no product or world build calls this module yet.

Only an already restricted, company-level UTF-8 CSV extract is admitted here.
"""

import csv
import io
from dataclasses import dataclass
from pathlib import Path

from eii_custodian.worldgen.employment.inputs import WorldRefusal

# Decision 0074 item 1: world build and counting.
WORLD_COLUMNS = (
    "company_name",
    "registration_number",
    "establishment_identity_number",
    "address",
    "financial_centre_link",
    "size_band",
)
# Decision 0074 item 6: additional columns for counting alone.
COUNTING_COLUMNS = (*WORLD_COLUMNS, "activity", "activity_group", "sector")


@dataclass(frozen=True, repr=False)
class CompanyExtract:
    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]

    def __repr__(self) -> str:
        return "CompanyExtract()"


def _header(raw: bytes, allowed: tuple[str, ...]) -> tuple[str, ...]:
    try:
        columns = tuple(next(csv.reader([raw.decode("utf-8")], strict=True)))
    except (UnicodeError, csv.Error):
        raise WorldRefusal("extract_header") from None
    if (
        not columns
        or len(set(columns)) != len(columns)
        or any(c not in allowed for c in columns)
    ):
        raise WorldRefusal("extract_header")
    return columns


def _rows(handle: io.TextIOWrapper, width: int) -> tuple[tuple[str, ...], ...]:
    rows = []
    try:
        for row in csv.reader(handle, strict=True):
            if len(row) != width:
                raise WorldRefusal("extract_rows")
            rows.append(tuple(row))
    except (UnicodeError, csv.Error):
        raise WorldRefusal("extract_rows") from None
    return tuple(rows)


def read_company_extract(path: Path, reader: str) -> CompanyExtract:
    """Admit the header before reading rows; return only unchanged text fields."""
    if reader not in ("world_build", "counting"):
        raise WorldRefusal("extract_reader")
    allowed = WORLD_COLUMNS if reader == "world_build" else COUNTING_COLUMNS
    try:
        # FileIO.readline has no read-ahead buffer. Wrap text only after admission.
        with path.open("rb", buffering=0) as source:
            columns = _header(source.readline(), allowed)
            with io.TextIOWrapper(source, encoding="utf-8", newline="") as text:
                rows = _rows(text, len(columns))
        return CompanyExtract(columns, rows)
    except OSError:
        raise WorldRefusal("extract_io") from None
