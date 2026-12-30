"""Draft the release spec from stored phase records and receipts (lead shell).

The draft carries the tables with their owning phase, their columns and the
receipt and body references with hashes computed by the producer's own
helpers, so no hash is typed by hand. It writes no scalar except
``release_contract_version`` and never writes the approval: the lead fills the
scalars, reviews the draft and renames it to ``review/release_spec.json``.
Columns use stored bool/int/string values or WKB headers for geometry at SRID 4326.
Stored-only ``caveat_keys`` lists of strings are omitted (DAT-157). All-null
columns use the draft-only type ``unresolved`` and are listed in
``unresolved_columns``; empty tables are omitted and listed in
``omitted_empty_tables`` with their owning phase and exact source keys. The lead
resolves each type and removes both review lists before renaming the draft; the producer refuses either review key.
Its ``artefacts`` are the ``assembly/artefacts.json`` record's entries; a
built heights phase is first placed there through ``place_artefact``
(``heights_artefacts``, S3-T16; decision 0096 item 4).
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from eii_core.manifest import ColumnSpec, by_name
from eii_custodian.publicdata.fetch.registry import CITATION_PARENTS
from eii_custodian.release.assembly import decode
from eii_custodian.release.heights_artefacts import stage_heights
from eii_custodian.release.layer_withholding import (
    PLACE_TABLES,
    PRIMARY_TABLES,
    PROJECTION_TABLES,
    stage_withholding,
)
from eii_custodian.release.producer import (
    _LINEAGE_COLUMNS,
    _PRIMARY_SOURCE,
    _REGISTRY_COLUMNS,
    _STORED_MAPS,
    _STORED_ONLY,
    PHASES,
    _effective_phases,
    _held_references,
    _lineage,
    _phase,
    _read,
    _recorded_artefacts,
    _source,
    _source_key,
    _value,
    _write,
)
from eii_custodian.release.producer import _columns as _producer_columns
from eii_custodian.release.public_only import _SRID, TableWrite, _embedded_srid

DRAFT = "review/release_spec.draft.json"
_TYPES = {bool: "bool", int: "int", str: "string"}
_GEOMETRY_TYPES = {
    1: "Point",
    2: "LineString",
    3: "Polygon",
    4: "MultiPoint",
    5: "MultiLineString",
    6: "MultiPolygon",
}
_MULTI_TYPES = {
    frozenset({"Point", "MultiPoint"}): "MultiPoint",
    frozenset({"LineString", "MultiLineString"}): "MultiLineString",
    frozenset({"Polygon", "MultiPolygon"}): "MultiPolygon",
}


def _geometry_type(value: dict[str, Any]) -> str:
    """Read only the stored WKB header; reuse the writer's embedded-SRID check."""
    if set(value) != {"wkb_hex"} or not isinstance(value["wkb_hex"], str):
        raise ValueError("column_type_unknown")
    try:
        wkb = bytes.fromhex(value["wkb_hex"])
    except ValueError:
        raise ValueError("column_type_unknown") from None
    if len(wkb) < 5 or wkb[0] not in (0, 1):
        raise ValueError("column_type_unknown")
    kind = int.from_bytes(wkb[1:5], "little" if wkb[0] else "big")
    if kind & 0x20000000 and _embedded_srid(wkb) != _SRID:
        raise ValueError("column_type_unknown")
    # decode and the writer accept EWKB Z/M flags; neither changes the base type.
    try:
        return _GEOMETRY_TYPES[kind & ~0xE0000000]
    except KeyError:
        raise ValueError("column_type_unknown") from None


def _columns(rows: Any) -> list[dict[str, Any]]:
    """Draft stored types, leaving null-only types for review."""
    if not isinstance(rows, list) or not rows:
        raise ValueError("column_type_unknown")
    names: dict[str, set[type]] = {}
    for row in rows:
        for name, value in row.items():
            names.setdefault(name, set()).add(type(value))
    columns = []
    for name, types in names.items():
        nullable = type(None) in types or any(name not in row for row in rows)
        if name in _STORED_MAPS and types - {type(None)} <= {dict}:
            continue
        if types == {type(None)}:
            columns.append(dict(name=name, logical_type="unresolved", nullable=True))
            continue
        if name in _STORED_ONLY and all(
            isinstance(row[name], list)
            and all(isinstance(item, str) for item in row[name])
            for row in rows
            if row.get(name) is not None
        ):
            continue
        if types - {type(None)} == {dict}:
            geometries = {
                _geometry_type(row[name]) for row in rows if row.get(name) is not None
            }
            geometry = (
                next(iter(geometries))
                if len(geometries) == 1
                else _MULTI_TYPES.get(frozenset(geometries))
            )
            if geometry is None:
                # R1 (L-1985): a layer mixing point, line and polygon features.
                geometry = "Geometry"
            columns.append(
                dict(
                    name=name,
                    logical_type="geometry",
                    nullable=nullable,
                    srid=_SRID,
                    geometry_type=geometry,
                )
            )
            continue
        if types - {type(None)} == {int, str}:
            # R1 (L-1985): whole numbers and decimal text; the lead's review types it.
            columns.append(dict(name=name, logical_type="string", nullable=nullable))
            continue
        logical = {_TYPES.get(kind) for kind in types - {type(None)}}
        if len(logical) != 1 or None in logical:
            raise ValueError("column_type_unknown")
        columns.append(dict(name=name, logical_type=logical.pop(), nullable=nullable))
    return columns


def _keys(name: str, data: dict[str, Any]) -> list[str]:
    if name in data.get("table_sources", {}):
        keys = data["table_sources"][name]
    else:
        keys = [
            key for key, names in data.get("source_tables", {}).items() if name in names
        ]
    if not keys or len(set(keys)) != len(keys):
        raise ValueError("producer_chain_incomplete")
    return sorted(keys)


def _sources(
    cache: Path, listing: Mapping[str, Any], chains: list[dict[str, Any]]
) -> dict[str, Any]:
    chain: dict[str, Any] = {}
    for record in chains:
        chain.update(record)
    sources, receipts = {}, {}
    for key, paths in sorted(listing.items()):
        if not isinstance(paths, dict) or set(paths) != {"format", "receipt", "body"}:
            raise ValueError("producer_schema_refused")
        if key not in chain:
            raise ValueError("producer_chain_incomplete")
        files: dict[str, str] = {}
        receipt = _read(cache, paths["receipt"], files)
        if paths["format"] == "manifest":
            receipt = receipt["receipt"]
        # Citation-only chain digests are metadata, never body hashes. The
        # shared source check below resolves and verifies the citation sibling.
        digest = (
            receipt.get("sha256")
            if key in CITATION_PARENTS
            else chain[key].get("sha256")
        )
        body = dict(path=paths["body"], sha256=digest)
        ref = dict(
            format=paths["format"],
            receipt=dict(path=paths["receipt"], sha256=files[paths["receipt"]]),
            body=body,
        )
        # The producer's own source check binds both files, so a body that
        # differs from the phase record's hash fails here.
        _, receipts[key] = _source(cache, key, ref, files)
        sources[key] = ref
    # A later phase must not hide different terms recorded by an earlier one.
    _held_references(sources, receipts, chains)
    return sources


def draft(cache: Path, listing: Mapping[str, Any]) -> dict[str, Any]:
    """Write ``review/release_spec.draft.json``; refuse to replace an existing one.

    ``listing`` maps each source key to its receipt format and the cache paths
    of its receipt and body, with no hash: hashes come from the files and the
    phase records only.
    """
    try:
        document = _document(cache, listing)
    except (KeyError, TypeError, AttributeError):
        raise ValueError("producer_schema_refused") from None
    # Only pinned publication decides whether the draft already exists;
    # it never replaces an existing leaf.
    _write(cache, DRAFT, document, exists="spec_draft_exists")
    return document


def _projection_tables(
    cache: Path, projections: Mapping[str, Any], sources: Mapping[str, Any]
) -> list[TableWrite]:
    if not all(name in projections for name in PRIMARY_TABLES) or not any(
        name in projections for name in PLACE_TABLES
    ):
        return []
    files: dict[str, str] = {}
    registry: dict[str, dict[str, Any]] = {}
    receipts: dict[str, Any] = {}
    for key, ref in sorted(sources.items()):
        registry[key], receipts[key] = _source(cache, key, ref, files)
    result = []
    lineage = []
    for name, item in projections.items():
        unresolved = {
            column["name"]
            for column in item["columns"]
            if column["logical_type"] == "unresolved"
        }
        resolved = [
            column
            for column in item["columns"]
            if column["logical_type"] != "unresolved"
        ]
        columns = _producer_columns(resolved)
        if all(column.name != "source_id" for column in columns):
            columns += (ColumnSpec("source_id", "string", False),)
        keys = item["source_keys"]
        stored = item["row_sources"].get(name)
        rows = []
        for index, original in enumerate(item["rows"]):
            row = dict(original)
            for key in _STORED_ONLY | _STORED_MAPS:
                if key not in {column.name for column in columns}:
                    row.pop(key, None)
            tag = row.get("source_key") or row.get("source_id")
            if not tag and stored is not None:
                tag = stored[index]
            if not tag and name in _PRIMARY_SOURCE:
                tag = _PRIMARY_SOURCE[name]
            row["source_id"] = _source_key(tag, keys, receipts)
            names = {column.name for column in columns}
            if not names <= set(row) or set(row) - names - unresolved:
                raise ValueError("producer_schema_refused")
            decoded = {
                column.name: decode(_value(row[column.name], column), column)
                for column in columns
            }
            for field in unresolved:
                decoded[field] = None
            rows.append(decoded)
        result.append(TableWrite(name, columns, tuple(rows)))
        transform = (
            "eii_custodian.publicdata.assembly_adapters.Production."
            + item["phase"]
            + "@1"
        )
        lineage.extend(_lineage(name, sorted(keys), transform))
    result.append(
        TableWrite(
            "source_registry",
            _REGISTRY_COLUMNS,
            tuple(
                {
                    column.name: decode(registry[key][column.name], column)
                    for column in _REGISTRY_COLUMNS
                }
                for key in sorted(registry)
            ),
        )
    )
    result.append(TableWrite("fact_lineage", _LINEAGE_COLUMNS, tuple(lineage)))
    return result


def _document(cache: Path, listing: Mapping[str, Any]) -> dict[str, Any]:
    files: dict[str, str] = {}
    tables: dict[str, dict[str, Any]] = {}
    projections: dict[str, dict[str, Any]] = {}
    omitted_empty_tables: dict[str, dict[str, Any]] = {}
    chains: list[dict[str, Any]] = []
    for phase in _effective_phases(cache, PHASES):
        data = _phase(cache, phase, files)
        if data is None:
            continue
        chains.append(data.get("source_chain", {}))
        for name, rows in data["tables"].items():
            if by_name(name) is None:
                raise ValueError("unknown_table")
            if isinstance(rows, list) and not rows:
                tables.pop(name, None)
                projections.pop(name, None)
                if (
                    data.get("method") != "public-assembly." + phase
                    or data.get("method_version") != "1"
                ):
                    raise ValueError("producer_schema_refused")
                keys = _keys(name, data)
                omitted_empty_tables[name] = dict(
                    name=name, phase=phase, source_keys=keys
                )
                continue
            omitted_empty_tables.pop(name, None)
            # A later phase that extends a table (the GIS gazetteer) owns it.
            columns = _columns(rows)
            keys = _keys(name, data)
            tables[name] = dict(
                name=name,
                phase=phase,
                columns=columns,
                source_keys=keys,
            )
            if name in PROJECTION_TABLES:
                projections[name] = dict(
                    rows=rows,
                    columns=columns,
                    source_keys=keys,
                    phase=phase,
                    row_sources=data.get("row_sources", {}),
                )
    if not tables and not omitted_empty_tables:
        raise ValueError("producer_chain_incomplete")
    sources = _sources(cache, listing, chains)
    if any(
        key not in sources
        for table in (*tables.values(), *omitted_empty_tables.values())
        for key in table["source_keys"]
    ):
        raise ValueError("producer_chain_incomplete")
    # Only after the draft's own checks: the recorded heights asset is placed
    # by the single artefact writer, then the record is read again (S3-T16).
    stage_heights(cache)
    stage_withholding(cache, _projection_tables(cache, projections, sources))
    placed = _phase(cache, "artefacts", {})
    return dict(
        version=1,
        scalars=dict(release_contract_version="release.v1"),
        sources=sources,
        tables=list(tables.values()),
        unresolved_columns=sorted(
            table["name"] + "." + column["name"]
            for table in tables.values()
            for column in table["columns"]
            if column["logical_type"] == "unresolved"
        ),
        omitted_empty_tables=[
            omitted_empty_tables[name] for name in sorted(omitted_empty_tables)
        ],
        artefacts=[
            dict(path=path, sha256=digest)
            for path, digest in _recorded_artefacts(
                {} if placed is None else {"artefacts": placed}
            ).items()
        ],
    )


__all__ = ["DRAFT", "draft"]
