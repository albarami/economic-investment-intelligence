"""Release table lists and the manifest, period and split-value helpers."""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from eii_custodian.conformance.constants import (
    AGE_BANDS,
    ATTRIBUTE_NATIONALITY,
    ATTRIBUTE_SEX,
    CONTROL_TABLES,
    FRAME_TABLES,
    GENDER_VALUES,
    SEX_GENDER_COLUMNS,
    SPLIT_KIND_VALUES,
)
from eii_custodian.conformance.models import NationalityList
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]
Json = dict[str, Any]

MONTH = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])$")
SPAN = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])/[0-9]{4}-(0[1-9]|1[0-2])$")
HOUSING = frozenset(
    {"family_housing", "labour_accommodation", "institution", "unknown", "other", "all"}
)
OCCUPATION = frozenset(
    {"0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "unmapped", "other"}
)

PROTECTED_CONTRACTS = (
    "business_register.v1",
    "employment.v1",
    "residence.v1",
    "wages.v1",
)
SITUATION_WINDOWS = (
    '{"friday_evening":{"day_type":"friday","hours":[19,20,21],"summer_values":[false,true]},'
    '"ramadan_iftar":{"day_type":"ramadan_day","hours":[17,18,19],"summer_values":[false]},'
    '"weekday_evening":{"day_type":"weekday","hours":[19,20,21],"summer_values":[false,true]},'
    '"weekday_lunch":{"day_type":"weekday","hours":[12,13],"summer_values":[false,true]}}'
)
BAND = re.compile(r"^B(0[1-9]|1[0-2])$")
ASCII_DIGITS = re.compile(r"^[0-9]+$")


@dataclass(frozen=True)
class ReleaseColumn:
    """One column of a section 7.3 table."""

    name: str
    logical: str
    null: str
    closed: tuple[str, ...]
    low: str | None
    high: str | None
    pattern: str = ""
    null_iff: tuple[str, str, tuple[str, ...]] | None = None
    null_when: tuple[str, str, tuple[str, ...]] | None = None
    inherited_from: str = ""


@dataclass(frozen=True)
class ReleaseTable:
    """One table of document 03 sections 7.2 and 7.3."""

    name: str
    release_class: str
    grain: str
    key: tuple[str, ...]
    open: bool
    columns: tuple[ReleaseColumn, ...]
    parquet_catalogue: bool = True
    writer: str = ""


def _condition(raw: object) -> tuple[str, str, tuple[str, ...]] | None:
    """A null condition: the named column is in, or not in, the listed values."""
    if not isinstance(raw, dict):
        return None
    column = raw.get("column")
    values = raw.get("in")
    kind = "in"
    if values is None:
        values = raw.get("not_in")
        kind = "not_in"
    if not isinstance(column, str) or not isinstance(values, list):
        return None
    return (column, kind, tuple(str(item) for item in values))


_REGISTRY_FILE = Path(__file__).with_name("release_registry.json")


def _load_registry(path: Path = _REGISTRY_FILE) -> dict[str, ReleaseTable]:
    """Load the snapshot the drift test compares with the document."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise TypeError("release registry must be an object")
    tables: dict[str, ReleaseTable] = {}
    for name, body in raw.items():
        if not isinstance(name, str) or not isinstance(body, dict):
            raise TypeError("release registry entries must be objects")
        columns = []
        listed = body.get("columns")
        if not isinstance(listed, list):
            raise TypeError("release registry columns must be a list")
        for item in listed:
            if not isinstance(item, dict):
                raise TypeError("release registry column must be an object")
            closed = item.get("closed")
            columns.append(
                ReleaseColumn(
                    name=str(item["name"]),
                    logical=str(item["logical"]),
                    null=str(item["null"]),
                    closed=tuple(str(value) for value in closed)
                    if isinstance(closed, list)
                    else (),
                    low=item["low"] if isinstance(item.get("low"), str) else None,
                    high=item["high"] if isinstance(item.get("high"), str) else None,
                    pattern=str(item.get("pattern") or ""),
                    null_iff=_condition(item.get("null_iff")),
                    null_when=_condition(item.get("null_when")),
                    inherited_from=str(item.get("inherited_from") or ""),
                )
            )
        key = body.get("key")
        catalogue = bool(body.get("parquet_catalogue", True))
        writer = body.get("writer")
        if not isinstance(writer, str) or (catalogue and not writer):
            # No fallback: the writer decides what a public_only release may hold.
            raise TypeError(f"release registry entry of {name} names no writer")
        tables[name] = ReleaseTable(
            name=name,
            release_class=str(body.get("class", "")),
            grain=str(body.get("grain", "")),
            key=tuple(str(part) for part in key) if isinstance(key, list) else (),
            open=bool(body.get("open")),
            columns=tuple(columns),
            parquet_catalogue=catalogue,
            writer=writer,
        )
    return tables


REGISTRY: dict[str, ReleaseTable] = _load_registry()
FEED_SPLIT_TABLES = frozenset({"presence_split_hourly", "od_split_hourly"})
PROTECTED = frozenset(
    name for name, table in REGISTRY.items() if table.release_class == "protected"
)
SIMULATED = frozenset(
    name for name, table in REGISTRY.items() if table.release_class == "simulated"
)
# DAT-70: a public_only release holds no Protected or Simulated table and no
# table that the privacy engine writes, whatever its class.
PUBLIC_ONLY_FORBIDDEN = (
    PROTECTED
    | SIMULATED
    | frozenset(name for name, table in REGISTRY.items() if table.writer == "privacy")
)
ALLOW: dict[str, frozenset[str]] = {
    name: frozenset(column.name for column in table.columns)
    for name, table in REGISTRY.items()
    if name != "release_manifest"
}
KEYS = {
    name: table.key for name, table in REGISTRY.items() if name != "release_manifest"
}
LABOUR_TABLES = PROTECTED - {"register_company_list"}


def physical_type(logical: str) -> str:
    """DuckDB type name section 1.2 gives for one logical type."""
    if logical == "bool":
        return "BOOLEAN"
    if logical in {"int", "cnt", "cell"}:
        return "BIGINT"
    if logical.startswith("decimal(") and logical.endswith(")"):
        return "DECIMAL" + logical[len("decimal") :]
    if logical == "date":
        return "DATE"
    if logical == "geometry":
        return "BLOB"
    return "VARCHAR"


def schema_column(name: str, logical: str, nullable: bool) -> dict[str, object]:
    """One DAT-82 field, retaining even unresolved section 7.3 type names.

    Section 7.3 defines Cnt as an int. The registry also names types outside
    the core writer's vocabulary (e.g. "number"). Keep those differences
    visible in the hash instead of guessing a writer type or decimal scale.
    """
    item: dict[str, object] = {
        "name": name,
        "logical_type": "int" if logical == "cnt" else logical,
        "nullable": nullable,
    }
    if logical == "geometry":
        item.update(geometry_type="Geometry", srid=4326)
    return item


def schema_document(table: ReleaseTable) -> list[dict[str, object]]:
    """The ordered registry declaration in the manifest's DAT-82 form."""
    return [
        schema_column(column.name, column.logical, column.null != "never")
        for column in table.columns
    ]


def _manifest_fields(document: Json, tally: Tally | None = None) -> bool:
    """Schema keywords plus the kind-specific fields of document 03 section 8."""
    from eii_custodian.conformance.release_checks import manifest_accepted

    if tally is None:
        tally = Tally()
    return manifest_accepted(document, tally)


def _extra_files(release: Path, manifest: Json, tally: Tally) -> None:
    """Refuse a file the manifest does not list, and an artefact whose hash differs."""
    from eii_custodian.conformance.readers import sha256_file

    listed = _listed(manifest.get("tables"), "file")
    artefacts = _listed(manifest.get("artefacts"), "path")
    if release.is_dir():
        for path in release.rglob("*"):
            if path.is_symlink():
                tally.once("DAT-81", "SYMLINK")
                continue
            if not path.is_file():
                continue
            relative = path.relative_to(release).as_posix()
            _unlisted(relative, listed, artefacts, tally)
    raw = manifest.get("artefacts")
    if not isinstance(raw, list):
        return
    for item in raw:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            tally.once("DAT-82", "ARTEFACT_MISSING")
            continue
        from eii_custodian.conformance.locate import PathRefusal, resolve_inside

        try:
            file_path = resolve_inside(release, str(item["path"]))
        except PathRefusal as exc:
            tally.once("DAT-81", exc.reason)
            continue
        digest = item.get("sha256")
        if not file_path.is_file():
            tally.once("DAT-82", "ARTEFACT_MISSING")
        elif not isinstance(digest, str) or digest != sha256_file(file_path):
            tally.once("DAT-82", "ARTEFACT_HASH")


def _listed(raw: object, field: str) -> set[str]:
    found: set[str] = set()
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict) and isinstance(item.get(field), str):
                found.add(str(item[field]))
    return found


def _unlisted(
    relative: str, tables: set[str], artefacts: set[str], tally: Tally
) -> None:
    parts = relative.split("/")
    if len(parts) == 1:
        if parts[0] not in {"manifest.json", "release.duckdb", "load_receipt.json"}:
            tally.once("DAT-70", "EXTRA_FILE")
        return
    if parts[0] == "tables" and relative not in tables:
        tally.once("DAT-70", "EXTRA_FILE")
    elif parts[0] == "artefacts" and relative not in artefacts:
        tally.once("DAT-81", "EXTRA_FILE")
    elif parts[0] not in {"tables", "artefacts"}:
        tally.once("DAT-70", "EXTRA_FILE")


def _window(value: object) -> tuple[int, int] | None:
    if not isinstance(value, str) or SPAN.fullmatch(value) is None:
        return None
    left, right = value.split("/")
    return (_month_index(left), _month_index(right))


def _month_index(text: str) -> int:
    year, month = text.split("-")
    return int(year) * 12 + int(month)


def _adjacent(period: str) -> bool:
    left, right = period.split("/")
    return _month_index(right) - _month_index(left) == 1


def _outside(period: str, window: tuple[int, int], span: bool) -> bool:
    start, end = window
    if span:
        left, right = period.split("/")
        return _month_index(left) < start or _month_index(right) > end
    index = _month_index(period)
    return index < start or index > end


def _period(
    name: str, period: str, window: tuple[int, int] | None, tally: Tally
) -> None:
    span = name == "month_change"
    pattern = SPAN if span else MONTH
    if pattern.fullmatch(period) is None:
        tally.once("DAT-136", "PERIOD_FORMAT")
        return
    if span and not _adjacent(period):
        tally.once("DAT-136", "SPAN_NOT_ADJACENT")
    if window is None or _outside(period, window, span):
        tally.once("DAT-136", "PERIOD_OUTSIDE_WINDOW")


def _split_value(
    name: str, row: Row, nationality: NationalityList, tally: Tally
) -> None:
    del name, nationality
    kind = row.get("split_kind", "")
    if kind not in SPLIT_KIND_VALUES:
        tally.once("DAT-169", "SPLIT_KIND")
        return
    value = row.get("split_value", "")
    if kind == "age_band" and value not in AGE_BANDS:
        tally.once("DAT-169", "SPLIT_VALUE_NOT_IN_LIST")
    if kind == "gender" and value not in GENDER_VALUES:
        tally.once("DAT-169", "SPLIT_VALUE_NOT_IN_LIST")


def _attribute_parts(name: str, header: set[str], tally: Tally) -> None:
    if name not in PROTECTED | FRAME_TABLES | CONTROL_TABLES:
        return
    allowed = ALLOW.get(name, frozenset())
    tokens: set[str] = set()
    for column in header:
        if column in allowed:
            continue
        tokens.update(part for part in column.split("_") if part in SEX_GENDER_COLUMNS)
    if tokens & ATTRIBUTE_SEX:
        tally.once("DAT-141", "SEX_OR_GENDER_COLUMN")
    if tokens & ATTRIBUTE_NATIONALITY:
        tally.once("DAT-141", "NATIONALITY_COLUMN")
