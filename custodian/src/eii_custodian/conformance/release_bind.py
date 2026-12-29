"""Manifest identities and the registry's column checks."""

import hashlib
import json
import re
from decimal import Decimal, InvalidOperation
from typing import Literal

from eii_core.manifest import by_name, engine_versions_reason
from eii_core.source_chain import SOURCE_KEYS
from eii_custodian.conformance.constants import SUPPRESSION_CODES
from eii_custodian.conformance.marker import MARKER_KEYS
from eii_custodian.conformance.release_tables import (
    ASCII_DIGITS,
    BAND,
    PROTECTED,
    PROTECTED_CONTRACTS,
    REGISTRY,
    ReleaseColumn,
    physical_type,
    schema_document,
)
from eii_custodian.conformance.schema_check import normalise_parquet_type
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]
Json = dict[str, object]


def canonical(value: object) -> str:
    """Canonical JSON: sorted keys, no extra space, UTF-8 text."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def schema_sha256(name: str) -> str:
    """SHA-256 of the DAT-82 column list for one registry table."""
    return hashlib.sha256(
        canonical(schema_document(REGISTRY[name])).encode("utf-8")
    ).hexdigest()


def release_id_of(document: Json) -> str:
    """SHA-256 of the manifest with release_id, build_id and built_at removed."""
    body = {
        key: value
        for key, value in document.items()
        if key not in {"release_id", "build_id", "built_at"}
    }
    return hashlib.sha256(canonical(body).encode("utf-8")).hexdigest()


def window_key_of(document: Json) -> str | None:
    """SHA-256 of the section 8 window object, or None when an input is missing."""
    contracts = document.get("contracts")
    period = document.get("window_period")
    if not isinstance(contracts, list) or not isinstance(period, str):
        return None
    hashes: dict[str, str] = {}
    for item in contracts:
        if not isinstance(item, dict):
            continue
        name = item.get("name")
        digest = item.get("feed_sha256")
        if isinstance(name, str) and isinstance(digest, str):
            hashes[name] = digest
    if any(name not in hashes for name in PROTECTED_CONTRACTS):
        return None
    body = {
        "period": period,
        "protected_inputs": [
            {"name": name, "sha256": hashes[name]} for name in PROTECTED_CONTRACTS
        ],
    }
    return hashlib.sha256(canonical(body).encode("utf-8")).hexdigest()


def protected_sha256_of(document: Json) -> str | None:
    """SHA-256 of the protected tables' name and file hash, ordered by name."""
    raw = document.get("tables")
    if not isinstance(raw, list):
        return None
    selected: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict) or item.get("name") not in PROTECTED:
            continue
        name = item.get("name")
        digest = item.get("sha256")
        if isinstance(name, str) and isinstance(digest, str):
            selected.append({"name": name, "sha256": digest})
    selected.sort(key=lambda item: item["name"])
    return hashlib.sha256(canonical(selected).encode("utf-8")).hexdigest()


_TABLE_KEYS = frozenset(
    {
        "name",
        "file",
        "provenance_class",
        "sha256",
        "row_count",
        "schema_sha256",
        "grain",
    }
)
_CONTRACT_KEYS = frozenset({"name", "revision", "feed_sha256", "reference_period"})
_SOURCE_KEYS = frozenset(SOURCE_KEYS)
# Decision 0301: only these may be null, and only for a source of these kinds.
_NULLABLE_SOURCE_KEYS = ("publisher", "title", "licence_basis")
# The whole form of an entry before decision 0301. It stays valid in version 1.
_OLD_SOURCE_KEYS = _SOURCE_KEYS.difference(_NULLABLE_SOURCE_KEYS)
_UNPUBLISHED_KINDS = frozenset({"synthetic_feed", "simulation_output"})
_ARTEFACT_KEYS = frozenset({"path", "sha256"})
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_NESTED = ("STRUCT", "LIST", "MAP", "[]")


def bind_manifest(
    document: Json, kind: str, tally: Tally, registry: tuple[Row, ...] = ()
) -> None:
    """Item shapes, class, grain, schema hash and the three manifest identities.

    ``registry`` holds the rows of ``source_registry``. A source without a row
    there counts as a published one.
    """
    _engines(document.get("engine_versions"), tally)
    _source_items(document.get("sources"), kind, registry, tally)
    _object_items(document.get("artefacts"), _ARTEFACT_KEYS, "ARTEFACT_ITEM", tally)
    _listed_inputs(document, tally)
    _table_items(document.get("tables"), tally)
    if kind == "protected":
        _contracts(document, tally)
        expected_window = window_key_of(document)
        if expected_window is None or document.get("window_key") != expected_window:
            tally.once("DAT-80", "WINDOW_KEY_MISMATCH")
        expected_protected = protected_sha256_of(document)
        if document.get("protected_sha256") != expected_protected:
            tally.once("DAT-80", "PROTECTED_SHA_MISMATCH")
    if document.get("release_id") != release_id_of(document):
        tally.once("DAT-80", "RELEASE_ID_MISMATCH")


def _engines(value: object, tally: Tally) -> None:
    """The loader's own rule: exactly the three engines, each a non-empty text."""
    if engine_versions_reason(value) is not None:
        tally.once("DAT-80", "ENGINE_VERSIONS")


def manifest_grain(name: str) -> str:
    """The grain a manifest entry states for one registry table.

    The writer takes the exact words of the core catalogue. A table the core
    catalogue does not name keeps the registry's words.
    """
    catalogue = by_name(name)
    return REGISTRY[name].grain if catalogue is None else catalogue.grain


def _listed_inputs(document: Json, tally: Tally) -> None:
    """Section 8: the list is absent, or it names each listed input once.

    The manifest schema refuses a wrong entry. It cannot state an empty list
    or a repeated name, so both are refused here.
    """
    value = document.get("listed_inputs")
    if "listed_inputs" not in document or not isinstance(value, list):
        return
    names = [
        item["name"]
        for item in value
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    ]
    if not value or len(names) != len(set(names)):
        tally.once("DAT-80", "LISTED_INPUTS")


def _object_items(
    value: object, keys: frozenset[str], reason: str, tally: Tally
) -> None:
    if not isinstance(value, list):
        return
    for item in value:
        if not isinstance(item, dict) or set(item) != keys:
            tally.once("DAT-80", reason)


def _source_items(
    value: object, kind: str, registry: tuple[Row, ...], tally: Tally
) -> None:
    """Decision 0301: each entry holds the eight names, and a published source
    holds no null and no empty text where the source chain of core refuses one.

    A list whose every entry holds exactly the five names of before was valid in
    this version and stays so. The loader and the writer still refuse it.
    """
    if not isinstance(value, list):
        return
    if all(isinstance(item, dict) and set(item) == _OLD_SOURCE_KEYS for item in value):
        return
    kinds: dict[str, set[str]] = {}
    for row in registry:
        kinds.setdefault(row.get("source_id", ""), set()).add(row.get("kind", ""))
    for item in value:
        if not isinstance(item, dict) or set(item) != _SOURCE_KEYS:
            tally.once("DAT-80", "SOURCE_ITEM")
        elif _published(item.get("source_id"), kind, kinds) and _incomplete(item):
            tally.once("DAT-80", "SOURCE_ITEM")


def _published(source: object, kind: str, kinds: dict[str, set[str]]) -> bool:
    """False only where nobody published the source (decision 0301, item 4).

    That takes a protected release and an id whose every registry row is a
    synthetic feed or a simulation output.
    """
    if kind != "protected" or not isinstance(source, str):
        return True
    found = kinds.get(source)
    if found is None:
        return True
    return not found <= _UNPUBLISHED_KINDS


def _incomplete(item: dict[str, object]) -> bool:
    """A null in one of the three names, or a text that may not be empty.

    The texts follow ``eii_core.source_chain``: ``licence`` or
    ``licence_basis`` may be empty when the other is not.
    """
    if any(item.get(name) is None for name in _NULLABLE_SOURCE_KEYS):
        return True
    if item.get("licence") == "" and item.get("licence_basis") == "":
        return True
    texts = ("publisher", "title", "url", "source_id")
    return any(item.get(name) == "" for name in texts)


def _table_items(value: object, tally: Tally) -> None:
    _declared_schema.clear()
    if not isinstance(value, list):
        return
    seen: set[str] = set()
    for item in value:
        if not isinstance(item, dict) or set(item) - set(MARKER_KEYS) != _TABLE_KEYS:
            tally.once("DAT-80", "TABLE_ITEM")
            if not isinstance(item, dict):
                continue
        name = item.get("name")
        relative = item.get("file")
        if isinstance(name, str) and isinstance(relative, str):
            if relative in seen:
                tally.once("DAT-70", "DUPLICATE_FILE")
            seen.add(relative)
            if relative != f"tables/{name}.parquet":
                tally.once("DAT-70", "TABLE_PATH")
        table = REGISTRY.get(name) if isinstance(name, str) else None
        if table is None:
            continue
        if item.get("provenance_class") != table.release_class:
            tally.once("DAT-71", "PROVENANCE_CLASS")
        if item.get("grain") != manifest_grain(table.name):
            tally.once("DAT-71", "GRAIN")
        digest = item.get("schema_sha256")
        if isinstance(digest, str):
            _declared_schema[table.name] = digest


def _contracts(document: Json, tally: Tally) -> None:
    raw = document.get("contracts")
    if not isinstance(raw, list):
        tally.once("DAT-80", "CONTRACT_SET")
        return
    names: list[str] = []
    for item in raw:
        if not isinstance(item, dict) or set(item) != _CONTRACT_KEYS:
            tally.once("DAT-80", "CONTRACT_ITEM")
            continue
        name = item.get("name")
        digest = item.get("feed_sha256")
        if isinstance(name, str):
            names.append(name)
        if not isinstance(digest, str) or _HEX64.fullmatch(digest) is None:
            tally.once("DAT-80", "CONTRACT_ITEM")
        if item.get("reference_period") != document.get("window_period"):
            tally.once("DAT-80", "CONTRACT_ITEM")
        if not isinstance(item.get("revision"), str):
            tally.once("DAT-80", "CONTRACT_ITEM")
    if sorted(names) != sorted(PROTECTED_CONTRACTS) or len(names) != len(set(names)):
        tally.once("DAT-80", "CONTRACT_SET")


_declared_schema: dict[str, str] = {}


def take_declared_schemas() -> dict[str, str]:
    """Manifest schema hashes collected by the last manifest bind."""
    found = dict(_declared_schema)
    _declared_schema.clear()
    return found


def file_schema_sha256(
    name: str, header: tuple[str, ...], physical: tuple[str, ...]
) -> str:
    """SHA-256 of the file's own ordered header and physical types (DAT-82)."""
    return hashlib.sha256(
        canonical(_file_document(name, header, physical)).encode("utf-8")
    ).hexdigest()


def compare_file_schema(
    name: str,
    header: tuple[str, ...],
    physical: tuple[str, ...],
    declared: str | None,
    tally: Tally,
) -> None:
    """The manifest hash is the file hash; a closed table also matches the registry."""
    table = REGISTRY.get(name)
    if table is None or not physical or not isinstance(declared, str):
        return
    digest = file_schema_sha256(name, header, physical)
    if declared != digest:
        tally.once("DAT-82", "SCHEMA_SHA")
    if not table.open and declared != schema_sha256(name):
        tally.once("DAT-82", "SCHEMA_SHA")


def _file_document(
    name: str, header: tuple[str, ...], physical: tuple[str, ...]
) -> dict[str, object]:
    table = REGISTRY.get(name)
    known = {column.name: column for column in table.columns} if table else {}
    columns: list[dict[str, object]] = []
    for column_name, declared in zip(header, physical, strict=False):
        column = known.get(column_name)
        logical = _logical_from_file(column, declared)
        item: dict[str, object] = {
            "name": column_name,
            "null": "N" if column is not None and column.null == "never" else "Y",
            "type": logical,
        }
        if logical == "geometry":
            item["geometry_type"] = "Geometry"
            item["srid"] = 4326
        columns.append(item)
    return {"columns": columns}


def _logical_from_file(column: ReleaseColumn | None, declared: str) -> str:
    normal = normalise_parquet_type(declared)
    if column is not None and _type_matches(column.logical, normal):
        return column.logical
    if normal == "BOOLEAN":
        return "bool"
    if normal == "BIGINT":
        return "int"
    if normal == "DATE":
        return "date"
    if normal.startswith("DECIMAL"):
        return "decimal" + normal[len("DECIMAL") :].lower()
    if normal.startswith("GEOMETRY"):
        return "geometry"
    return "string"


def _type_matches(logical: str, normal: str) -> bool:
    if logical == "geometry":
        return normal.startswith("GEOMETRY")
    return normal == physical_type(logical)


def registry_types(
    name: str, header: tuple[str, ...], physical: tuple[str, ...], tally: Tally
) -> None:
    """Refuse a physical type that is not the section 1.2 type of the column."""
    table = REGISTRY.get(name)
    if not physical:
        return
    for current in physical:
        normal = normalise_parquet_type(current)
        if any(token in normal for token in _NESTED):
            tally.once("DAT-82", "NESTED_TYPE")
    if table is None:
        return
    found = dict(zip(header, physical, strict=False))
    for column in table.columns:
        declared = found.get(column.name)
        if declared is None:
            continue
        normal = normalise_parquet_type(declared)
        if column.logical == "geometry":
            if not normal.startswith("GEOMETRY"):
                tally.once("DAT-82", "PARQUET_TYPE")
            continue
        if any(token in normal for token in _NESTED) or normal != physical_type(
            column.logical
        ):
            tally.once("DAT-82", "PARQUET_TYPE")


def registry_rows(name: str, rows: tuple[Row, ...], tally: Tally) -> None:
    """Null rules, closed lists, ranges, bands, patterns and digit counts."""
    table = REGISTRY.get(name)
    if table is None:
        return
    for row in rows:
        for column in table.columns:
            _cell(column, row, tally)
            if column.low is not None and column.high is not None:
                _range(
                    column.name,
                    column.low,
                    column.high,
                    row.get(column.name, ""),
                    tally,
                )
        _bands(row, tally)


def _holds(rule: tuple[str, str, tuple[str, ...]], row: Row) -> bool:
    column, kind, values = rule
    inside = row.get(column, "") in values
    return inside if kind == "in" else not inside


def _cell(column: ReleaseColumn, row: Row, tally: Tally) -> None:
    name = column.name
    logical = column.logical
    null = column.null
    closed = column.closed
    value = row.get(name, "")
    status = row.get("status", "")
    if null == "never" and value == "":
        tally.once("DAT-75", "NULL_COLUMN")
    if null == "null_when_withheld" and status == "withheld" and value != "":
        tally.once("DAT-138", "WITHHELD_VALUE")
    if null == "null_when_withheld" and status == "published" and value == "":
        tally.once("DAT-138", "PUBLISHED_VALUE")
    if null == "null_when_published" and status == "published" and value != "":
        tally.once("DAT-138", "PUBLISHED_HAS_CODE")
    if null == "null_when_published" and status == "withheld" and value == "":
        tally.once("DAT-130", "WITHHELD_NEEDS_CODE")
    if (
        null == "null_when_carried_forward"
        and status == "carried_forward"
        and value != ""
    ):
        tally.once("DAT-137", "CARRIED_VALUE")
    if column.null_iff is not None and (value == "") != _holds(column.null_iff, row):
        tally.once("DAT-75", "NULL_IFF")
    if column.null_when is not None and value != "" and _holds(column.null_when, row):
        tally.once("DAT-75", "NULL_WHEN")
    if value == "":
        return
    if column.pattern and re.fullmatch(column.pattern, value) is None:
        tally.once("DAT-75", "PATTERN")
    if name == "suppression_reason_code" and value not in SUPPRESSION_CODES:
        tally.once("DAT-130", "REASON_CODE")
    if logical == "geometry" and not wkb_text(value):
        tally.once("DAT-82", "WKB_INVALID")
    if logical in {"cnt", "int", "cell"} and ASCII_DIGITS.fullmatch(value) is None:
        tally.once("DAT-75", "COUNT_TYPE")
    if name == "day_type" and closed and value not in closed:
        tally.once("DAT-138", "DAY_TYPE")
    elif name == "summer" and value not in {"true", "false"}:
        tally.once("DAT-76", "SUMMER_TYPE")
    elif closed and value not in closed:
        tally.once("DAT-127", "CLOSED_VALUE")


def _range(name: str, low: str, high: str, value: str, tally: Tally) -> None:
    if value == "":
        return
    if name == "hour":
        if ASCII_DIGITS.fullmatch(value) is None or not 0 <= int(value) <= 23:
            tally.once("DAT-138", "HOUR_RANGE")
        return
    try:
        number = Decimal(value)
    except InvalidOperation:
        tally.once("DAT-139", "RANGE_VALUE")
        return
    if low == "0+":
        if number <= 0 or number > Decimal(high):
            tally.once("DAT-139", "RANGE_VALUE")
        return
    if number < Decimal(low) or number > Decimal(high):
        tally.once("DAT-75", "RANGE_VALUE")


def _bands(row: Row, tally: Tally) -> None:
    left = row.get("band_from", "")
    right = row.get("band_to", "")
    for value in (left, right):
        if value not in {"", "ALL"} and BAND.fullmatch(value) is None:
            tally.once("DAT-18", "BAND_VALUE")
    if left in {"", "ALL"} or right in {"", "ALL"}:
        if (left == "ALL") != (right == "ALL") and left != "" and right != "":
            tally.once("DAT-18", "BAND_VALUE")
        return
    if BAND.fullmatch(left) and BAND.fullmatch(right) and left > right:
        tally.once("DAT-18", "BAND_VALUE")


def wkb_text(value: str) -> bool:
    """True when the text is one well-known binary geometry and nothing after it."""
    body = value[4:] if value.startswith("WKB:") else value
    if (
        len(body) < 10
        or len(body) % 2
        or any(c not in "0123456789abcdefABCDEF" for c in body)
    ):
        return False
    try:
        end = _wkb_at(bytes.fromhex(body), 0)
    except (ValueError, IndexError):
        return False
    return end == len(body) // 2


def _wkb_at(raw: bytes, start: int) -> int:
    if start + 5 > len(raw):
        raise ValueError
    order = raw[start]
    if order not in (0, 1):
        raise ValueError
    endian: Literal["little", "big"] = "little" if order == 1 else "big"
    kind = int.from_bytes(raw[start + 1 : start + 5], endian)
    cursor = start + 5
    if kind & 0x20000000:
        cursor += 4
    dims = 2 + int(bool(kind & 0x80000000)) + int(bool(kind & 0x40000000))
    base = kind & 0xFF
    if base == 1:
        return cursor + 8 * dims
    if base == 2:
        return _points(raw, cursor, endian, dims)
    if base == 3:
        rings = _count(raw, cursor, endian)
        cursor += 4
        for _ring in range(rings):
            cursor = _points(raw, cursor, endian, dims)
        return cursor
    if base in {4, 5, 6, 7}:
        count = _count(raw, cursor, endian)
        cursor += 4
        for _item in range(count):
            cursor = _wkb_at(raw, cursor)
        return cursor
    raise ValueError


def _points(
    raw: bytes, cursor: int, endian: Literal["little", "big"], dims: int
) -> int:
    count = _count(raw, cursor, endian)
    return cursor + 4 + count * 8 * dims


def _count(raw: bytes, cursor: int, endian: Literal["little", "big"]) -> int:
    if cursor + 4 > len(raw):
        raise ValueError
    return int.from_bytes(raw[cursor : cursor + 4], endian)
