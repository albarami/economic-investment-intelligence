"""Origin markers at independent feed levels (decision 0220 items 1 to 3)."""

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from eii_custodian.conformance.constants import CONTRACT_TABLES
from eii_custodian.conformance.locate import PathRefusal, resolve_inside
from eii_custodian.conformance.readers import (
    ParquetReader,
    ReadFailure,
    parquet_kv,
    read_table,
)
from eii_custodian.conformance.tally import Tally

MARKER_KEYS = ("origin", "generator_name", "generator_version")
_WORLDGEN = dict(zip(MARKER_KEYS, ("synthetic", "worldgen", "va"), strict=True))
_MOBILITY = dict(zip(MARKER_KEYS, ("simulated", "mobility", "va"), strict=True))
CONTRACT_MARKERS = {
    "employment.v1": _WORLDGEN,
    "wages.v1": _WORLDGEN,
    "residence.v1": _WORLDGEN,
    "mobility.v1": _MOBILITY,
}
# Only a decision record may add a real-source adapter name.
NULL_ADAPTERS: frozenset[str] = frozenset()
# The level a missing marker belongs to, as a reason of its own for each.
MISSING_AT = {
    level: "MARKER_MISSING_" + level.upper()
    for level in ("record", "table", "file", "bundle", "coverage", "release")
}
_VERSION = re.compile(r"v[a-z]{1,4}")


def _text(key: str, value: object) -> bool:
    return (
        isinstance(value, str)
        and bool(value.strip())
        and (key != "generator_version" or _VERSION.fullmatch(value) is not None)
    )


def _formed(key: str, value: object) -> bool:
    if not _text(key, value):
        return False
    if key == "generator_version":
        return True
    return any(value == marks[key] for marks in CONTRACT_MARKERS.values())


def _differs(
    document: Mapping[str, object],
    manifest: Mapping[str, object],
    *,
    known_only: bool = False,
) -> bool:
    valid = _formed if known_only else _text
    return any(
        valid(key, document.get(key))
        and valid(key, manifest.get(key))
        and document[key] != manifest[key]
        for key in MARKER_KEYS
    )


def check_level(
    tally: Tally,
    contract: str,
    document: Mapping[str, object],
    manifest: Mapping[str, object] | None,
    rule: str,
    missing: str,
    *,
    level: str,
    marker_rule: str = "DAT-173",
    independent: bool = False,
) -> None:
    """Check one level's own keys, then compare every nonblank name and origin."""
    expected = CONTRACT_MARKERS.get(contract)
    if expected is None:
        if contract == "business_register.v1" and any(
            key in document for key in MARKER_KEYS
        ):
            tally.once(marker_rule, "MARKER_ON_PUBLIC")
        return
    if any(not _text(key, document.get(key)) for key in MARKER_KEYS):
        tally.once(rule, missing)
        tally.once(marker_rule, MISSING_AT[level])
    if manifest is None or independent:
        if any(
            _text(key, document.get(key)) and document[key] != expected[key]
            for key in MARKER_KEYS[:2]
        ):
            tally.once(marker_rule, "MARKER_DIFFERS")
    if manifest is not None and _differs(document, manifest):
        tally.once(marker_rule, "MARKER_DIFFERS")


def _footer(path: Path, reader: ParquetReader) -> dict[str, str]:
    """The footer's pairs; one that is no text keeps its keys, never a value."""
    try:
        return parquet_kv(path, reader)
    except UnicodeError:
        return parquet_kv(path, reader, keys_only=True)


class CsvFileMarker:
    """Accumulate a CSV file marker one row at a time."""

    def __init__(self) -> None:
        self.first: dict[str, str] = {}
        self.mixed: set[str] = set()
        self.seen = False

    def add(self, row: Mapping[str, str]) -> None:
        """Take one row into the file marker."""
        self.seen = True
        for key in MARKER_KEYS:
            if key not in row or self.first.setdefault(key, row[key]) != row[key]:
                self.mixed.add(key)

    def document(self) -> dict[str, str]:
        """Only a uniform, well-formed column can speak for a CSV file."""
        return {
            key: self.first[key]
            for key in MARKER_KEYS
            if key in self.first
            and key not in self.mixed
            and _formed(key, self.first[key])
        }


def _csv_file_marker(rows: tuple[dict[str, str], ...]) -> CsvFileMarker:
    """Accumulate the marker of rows already read whole."""
    marker = CsvFileMarker()
    for row in rows:
        marker.add(row)
    return marker


def _csv_marker(rows: tuple[dict[str, str], ...]) -> dict[str, str]:
    """Only a uniform, well-formed column can speak for a CSV file."""
    return _csv_file_marker(rows).document()


def check_csv_file(
    tally: Tally,
    contract: str,
    marker: CsvFileMarker,
    manifest: Mapping[str, object],
) -> None:
    """Say the CSV file marker from rows already walked one at a time."""
    if contract not in CONTRACT_MARKERS:
        return
    if not marker.seen:
        tally.once("DAT-173", "MARKER_MISSING")
        tally.once("DAT-173", MISSING_AT["file"])
    elif _differs(marker.document(), manifest, known_only=True):
        tally.once("DAT-173", "MARKER_DIFFERS")


def check_file(
    tally: Tally,
    contract: str,
    path: Path,
    rows: tuple[dict[str, str], ...],
    manifest: Mapping[str, object],
    reader: ParquetReader,
) -> None:
    """Read the footer, or the CSV's own rows; never borrow manifest keys."""
    if path.suffix == ".parquet":
        check_level(
            tally,
            contract,
            _footer(path, reader),
            manifest,
            "DAT-173",
            "MARKER_MISSING",
            level="file",
        )
    elif contract in CONTRACT_MARKERS:
        check_csv_file(tally, contract, _csv_file_marker(rows), manifest)


def check_row(
    tally: Tally,
    contract: str,
    table: str,
    index: int,
    row: Mapping[str, str],
    adapter: str,
    manifest: Mapping[str, object],
) -> None:
    """Compare one row, including a row quarantined by an earlier check."""
    if contract not in CONTRACT_MARKERS:
        return
    if adapter not in NULL_ADAPTERS and any(
        key in row and not row[key].strip() for key in MARKER_KEYS
    ):
        tally.hit("DAT-173", "MARKER_BLANK", table, index)
    if _differs(row, manifest, known_only=True):
        tally.hit("DAT-173", "MARKER_DIFFERS", table, index)


def check_rows(
    tally: Tally,
    contract: str,
    table: str,
    rows: tuple[dict[str, str], ...],
    adapter: str,
    manifest: Mapping[str, object],
) -> None:
    """Compare every row, including rows quarantined by an earlier check."""
    for index, row in enumerate(rows):
        check_row(tally, contract, table, index, row, adapter, manifest)


def _json(path: Path) -> dict[str, Any]:
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _keys(document: Mapping[str, object]) -> dict[str, Any]:
    return {key: document[key] for key in MARKER_KEYS if key in document}


def _evidence_member(
    bundle: Path, name: str, listed: object, reader: ParquetReader
) -> tuple[dict[str, Any], dict[str, Any], tuple[dict[str, str], ...]]:
    entries = listed if isinstance(listed, list) else []
    entry = next(
        (
            item
            for item in entries
            if isinstance(item, dict) and item.get("name") == name
        ),
        {},
    )
    relative = entry.get("file")
    if not isinstance(relative, str):
        relative = next(
            (
                name + suffix
                for suffix in (".csv", ".parquet")
                if (bundle / (name + suffix)).is_file()
            ),
            name + ".parquet",
        )
    table = {**_keys(entry), "name": name}
    try:
        path = resolve_inside(bundle, relative)
        _header, rows, _physical = read_table(path, reader)
        metadata = (
            _footer(path, reader) if path.suffix == ".parquet" else _csv_marker(rows)
        )
    except (PathRefusal, ReadFailure):
        rows, metadata = (), {}
    file = {**_keys(metadata), "name": relative}
    return file, table, rows


def bundle_evidence(bundle: Path, contract: str) -> dict[str, Any] | None:
    """Project only the generated contract inventory, preserving absent keys.

    Nonempty members form a bundle/files/tables/records tree. Empty members
    stand beside it, with their own file and table evidence, because a tree
    walk requires records. Coverage is a separate JSON document at its root.
    """
    if contract not in CONTRACT_MARKERS:
        return None
    manifest = _json(bundle / "feed_manifest.json")
    tree = {**_keys(manifest), "files": []}
    empty: list[dict[str, Any]] = []
    with ParquetReader() as reader:
        for name in CONTRACT_TABLES[contract]:
            file, table, rows = _evidence_member(
                bundle, name, manifest.get("tables"), reader
            )
            if rows:
                table["records"] = [dict(row) for row in rows]
                file["tables"] = [table]
                tree["files"].append(file)
            else:
                empty.append({"name": name, "file": file, "table": table})
    return {
        "bundle": tree,
        "coverage": _json(bundle / "coverage.json"),
        "empty_tables": empty,
    }
