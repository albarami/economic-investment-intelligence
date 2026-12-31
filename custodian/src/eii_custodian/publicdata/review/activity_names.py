"""Reviewed English names of activity codes.

The committed file holds one reviewed English name for each code, with its
source and its reader. A signed spine batch is admitted only when each of its
codes has such a row. A code without a row stays usable with its Arabic name.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from eii_custodian.publicdata.review.activity import (
    FOOD_PREFIX,
    PLAYBOOK_CLASSES,
    SpineError,
    decode_review_code,
)

NAMES_COLUMNS = (
    "code",
    "name_en",
    "source",
    "source_place",
    "written_by_role",
    "written_by_maker",
    "read_by_role",
    "read_by_maker",
    "read_on",
)
_ISO_DATE = re.compile(r"\A[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
_MAKER = re.compile(r"\A[A-Za-z][A-Za-z0-9_-]*\Z")
_REVIEW = Path(__file__).resolve().parents[4] / "publicdata" / "review"


class NamesError(Exception):
    """The English-name file or a batch name check is not acceptable."""

    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(detail)


@dataclass(frozen=True)
class EnglishName:
    """One reviewed English name of one activity code."""

    code: str
    name_en: str
    source: str
    source_place: str
    written_by_role: str
    written_by_maker: str
    read_by_role: str
    read_by_maker: str
    read_on: str


def names_path() -> Path:
    """Return the committed English-name file path."""
    return _REVIEW / "activity_names_en.csv"


def read_english_names(
    path: Path,
    spine_codes: Collection[str],
    class_titles: Sequence[str] | None = None,
) -> tuple[EnglishName, ...]:
    """Read the English-name file and refuse every malformed row."""
    try:
        handle = path.open("r", encoding="utf-8", newline="")
    except OSError as error:
        raise NamesError("names_file_missing") from error
    with handle:
        reader = csv.DictReader(handle)
        header = tuple(reader.fieldnames or ())
        _require_header(header)
        rows = tuple(_name_row(item, spine_codes, class_titles) for item in reader)
    codes = [row.code for row in rows]
    if len(codes) != len(set(codes)):
        raise NamesError("names_code_duplicate")
    return rows


def codes_lacking_english_names(
    spine_codes: Sequence[str], named_codes: Collection[str]
) -> tuple[tuple[str, ...], int]:
    """Return unnamed codes: food service, then playbook classes, then the rest."""
    named = set(named_codes)
    missing = tuple(code for code in spine_codes if code not in named)
    food = tuple(sorted(code for code in missing if _food_service(code)))
    playbook = tuple(
        sorted(code for code in missing if _playbook(code) and not _food_service(code))
    )
    rest = tuple(
        sorted(
            code for code in missing if not _food_service(code) and not _playbook(code)
        )
    )
    ordered = food + playbook + rest
    return ordered, len(ordered)


def require_batch_english_names(
    batch_codes: Sequence[str],
    names: Sequence[EnglishName],
    *,
    signer_maker: str,
) -> None:
    """Refuse a batch whose codes lack a name or whose reader is the signer."""
    by_code = {row.code: row for row in names}
    signer = signer_maker.casefold()
    for code in batch_codes:
        held = by_code.get(code)
        if held is None:
            raise NamesError("names_batch_code_missing")
        if held.read_by_maker.casefold() == signer:
            raise NamesError("names_batch_reader")


def admit_batch_english_names(
    names_file: Path,
    spine_codes: Collection[str],
    class_titles: Sequence[str],
    batch_codes: Sequence[str],
    signer_maker: str,
) -> tuple[EnglishName, ...]:
    """Read names beside a review and refuse a batch they do not cover."""
    if not names_file.is_file():
        names: tuple[EnglishName, ...] = ()
    else:
        names = read_english_names(names_file, spine_codes, class_titles)
    require_batch_english_names(batch_codes, names, signer_maker=signer_maker)
    return names


def _require_header(header: tuple[str, ...]) -> None:
    extra = tuple(name for name in header if name not in NAMES_COLUMNS)
    missing = tuple(name for name in NAMES_COLUMNS if name not in header)
    if extra:
        raise NamesError("names_header_unknown")
    if missing or header != NAMES_COLUMNS:
        raise NamesError("names_header_missing")


def _name_row(
    item: dict[str, str | None],
    spine_codes: Collection[str],
    class_titles: Sequence[str] | None,
) -> EnglishName:
    values = {name: _cell(item.get(name)) for name in NAMES_COLUMNS}
    code = _code(values["code"])
    if code not in spine_codes:
        raise NamesError("names_code_not_in_spine")
    name_en = values["name_en"]
    if name_en.strip() == "":
        raise NamesError("names_name_empty")
    if _has_arabic_letter(name_en):
        raise NamesError("names_name_arabic")
    if class_titles is not None and name_en in class_titles:
        raise NamesError("names_class_title")
    if values["source"].strip() == "":
        raise NamesError("names_source_missing")
    if values["source_place"].strip() == "":
        raise NamesError("names_source_place_missing")
    if values["read_by_role"].strip() == "" or values["read_by_maker"].strip() == "":
        raise NamesError("names_reader_missing")
    writer = _maker(values["written_by_maker"])
    reader = _maker(values["read_by_maker"])
    if writer == reader:
        raise NamesError("names_reader_same_maker")
    _require_date(values["read_on"])
    return EnglishName(
        code=code,
        name_en=name_en,
        source=values["source"],
        source_place=values["source_place"],
        written_by_role=values["written_by_role"],
        written_by_maker=values["written_by_maker"],
        read_by_role=values["read_by_role"],
        read_by_maker=values["read_by_maker"],
        read_on=values["read_on"],
    )


def _cell(value: str | None) -> str:
    if value is None:
        return ""
    return value


def _code(token: str) -> str:
    try:
        return decode_review_code(token)
    except SpineError as error:
        raise NamesError("names_code_not_in_spine") from error


def _maker(value: str) -> str:
    if _MAKER.fullmatch(value) is None:
        raise NamesError("names_reader_missing")
    return value.casefold()


def _require_date(value: str) -> None:
    if _ISO_DATE.fullmatch(value) is None:
        raise NamesError("names_date_invalid")
    try:
        date.fromisoformat(value)
    except ValueError as error:
        raise NamesError("names_date_invalid") from error


def _has_arabic_letter(text: str) -> bool:
    for char in text:
        if not unicodedata.category(char).startswith("L"):
            continue
        name = unicodedata.name(char, "")
        if name.startswith("ARABIC"):
            return True
    return False


def _food_service(code: str) -> bool:
    return len(code) == 7 and code.startswith(FOOD_PREFIX)


def _playbook(code: str) -> bool:
    return len(code) == 7 and code[:4] in PLAYBOOK_CLASSES
