"""Pure construction from public labels, without files or calibration inputs."""

from __future__ import annotations

import csv
import io
import re
import unicodedata

from eii_custodian.worldgen.calibration.further import _CATEGORY
from eii_custodian.worldgen.calibration.table import _parse

_SOURCE_COLUMNS = ["m49", "item", "labelEn", "labelAr", "peopleEn"]
_WORD_COLUMNS = (
    "code",
    "kind",
    "name_en",
    "name_ar",
    "qatari",
    "overlaps",
    "source",
    "reviewed_on",
)


def _source_rows(source: bytes) -> list[dict[str, str]]:
    header, rows = _parse(source) or ([], [])
    if (
        header != _SOURCE_COLUMNS
        or not rows
        or any(
            len(cells) != len(header) or any(not value for value in cells[:-1])
            for cells in rows
        )
        or len({cells[0] for cells in rows}) != len(rows)
        or len({cells[1] for cells in rows}) != len(rows)
    ):
        raise ValueError("source_shape")
    return sorted(
        (dict(zip(header, cells, strict=True)) for cells in rows),
        key=lambda row: row["m49"],
    )


def _code(word: str) -> str:
    unaccented = "".join(
        char
        for char in unicodedata.normalize("NFKD", word)
        if not unicodedata.combining(char)
    )
    return re.sub(r"[^a-z0-9]+", "_", unaccented.lower()).strip("_")


def _words(row: dict[str, str]) -> tuple[str, ...]:
    return (row["labelEn"], *filter(None, row["peopleEn"].split("|")))


def _codes(row: dict[str, str]) -> set[str]:
    return {code for word in _words(row) if _CATEGORY.fullmatch(code := _code(word))}


def omitted_group_words(source: bytes) -> tuple[str, ...]:
    """Name source words whose normalized code cannot enter the closed form."""
    return tuple(
        sorted(
            {
                word
                for row in _source_rows(source)
                for word in _words(row)
                if _CATEGORY.fullmatch(_code(word)) is None
            }
        )
    )


def make_group_words(source: bytes, reviewed_on: str = "") -> bytes:
    """Make a stable UTF-8 CSV; only an explicit review date enables its reader."""
    owners: dict[str, list[dict[str, str]]] = {}
    overlaps: dict[str, set[str]] = {}
    for row in _source_rows(source):
        codes = _codes(row)
        for code in codes:
            owners.setdefault(code, []).append(row)
            overlaps.setdefault(code, set()).update(codes - {code})
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(_WORD_COLUMNS)
    for code, rows in sorted(owners.items()):
        writer.writerow(
            (
                code,
                "group",
                " / ".join(row["labelEn"] for row in rows),
                " / ".join(row["labelAr"] for row in rows),
                "yes" if code == "qatari" else "",
                ";".join(sorted(other for other in overlaps[code] if code < other)),
                " ".join(row["item"] for row in rows),
                reviewed_on,
            )
        )
    writer.writerow(
        (
            "other_nationalities",
            "rest",
            "Other nationalities",
            "جنسيات أخرى",
            "",
            "",
            "decision 0241",
            reviewed_on,
        )
    )
    return stream.getvalue().encode("utf-8")
