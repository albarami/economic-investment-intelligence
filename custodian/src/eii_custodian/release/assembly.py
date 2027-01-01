"""Consume a reviewed, hash-bound Public assembly envelope inside the sandbox.

The envelope is an explicit input contract. Missing schemas, review, files or
lineage refuse the build; this module never invents a table or source record.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from eii_core.manifest import ColumnSpec, canonical_json_chunks
from eii_core.reasons import reason
from eii_custodian.release.approval import approval_reason
from eii_custodian.release.cancelled_flags import refuse_cancelled_faults
from eii_custodian.release.declared_keys import refuse_key_faults
from eii_custodian.release.layer_withholding import PATH as WITHHOLDING_PATH
from eii_custodian.release.layer_withholding import (
    has_layer_coverage,
    record_bytes,
)
from eii_custodian.release.public_only import TableWrite, write_public_only


def read_assembly(cache: Path) -> dict[str, Any]:
    try:
        value = json.loads((cache / "assembly/release.json").read_bytes())
        review = json.loads((cache / "assembly/release_review.json").read_bytes())
        if (
            type(value) is not dict
            or set(value) - {"listed_inputs"}
            != {"version", "scalars", "sources", "tables", "artefacts", "files"}
            or value["version"] != 1
            or not isinstance(value["files"], dict)
            or "assembly/final_audit.json" not in value["files"]
        ):
            raise ValueError("assembly_input_refused")
        digest = hashlib.sha256()
        for chunk in canonical_json_chunks(value):
            digest.update(chunk)
        refusal = approval_reason(
            review,
            value["scalars"]["code_version"],
            digest.hexdigest(),
        )
        if refusal is not None:
            raise ValueError(refusal)
        for name, digest in value["files"].items():
            path = cache / name
            if (
                Path(name).is_absolute()
                or ".." in Path(name).parts
                or path.is_symlink()
                or not path.resolve().is_relative_to(cache.resolve())
            ):
                raise ValueError("assembly_path_refused")
            if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
                raise ValueError("assembly_file_hash_mismatch")
        from eii_custodian.publicdata.assembly_reports import release_input

        release_input(json.loads((cache / "assembly/final_audit.json").read_bytes()))
        return value
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ValueError(reason(error, "assembly_input_refused")) from None


def decode(value: object, column: ColumnSpec) -> object:
    if value is None:
        return None
    if column.logical_type.startswith("decimal("):
        return Decimal(str(value))
    if column.logical_type == "date":
        return date.fromisoformat(str(value))
    if column.logical_type == "timestamp":
        return datetime.fromisoformat(str(value))
    if column.logical_type == "geometry":
        if not isinstance(value, dict) or set(value) != {"wkb_hex"}:
            raise ValueError("assembly_input_refused")
        return bytes.fromhex(value["wkb_hex"])
    return value


def _block_accident_start(cache: Path, document: dict[str, Any]) -> None:
    """Refuse a selected accident snapshot before its table is decoded."""
    from eii_custodian.publicdata.accident_producer import (
        PHASE_RECORD,
        TABLE_NAME,
        binding_agrees,
    )
    from eii_custodian.publicdata.accident_start import accident_start_check
    from eii_custodian.publicdata.fetch.snapshots import (
        SnapshotError,
        reviewed_selections,
    )

    try:
        selected = reviewed_selections(cache)
    except SnapshotError:
        accident_start_check(cache)
        return
    if "accident" not in selected:
        return
    started = accident_start_check(cache)
    binding_agrees(cache, started)
    if PHASE_RECORD not in document.get("files", {}):
        raise ValueError("phase_output_missing")
    tables = document.get("tables")
    if not isinstance(tables, list):
        raise ValueError("phase_table_shape")
    owned = [
        item
        for item in tables
        if isinstance(item, dict) and item.get("name") == TABLE_NAME
    ]
    if not owned:
        raise ValueError("phase_table_missing")
    if len(owned) != 1:
        raise ValueError("phase_table_shape")


def _check_layer_withholding(
    cache: Path, document: dict[str, Any], tables: list[TableWrite]
) -> None:
    refs = [item for item in document["artefacts"] if item["path"] == WITHHOLDING_PATH]
    if not refs and not has_layer_coverage(tables):
        return
    if len(refs) != 1:
        raise ValueError("assembly_input_refused")
    try:
        expected = record_bytes(tables)
        actual = (cache / WITHHOLDING_PATH).read_bytes()
    except (OSError, ValueError, KeyError, TypeError):
        raise ValueError("assembly_input_refused") from None
    if actual != expected:
        raise ValueError("assembly_input_refused")


def build(cache: Path, destination: Path) -> str:
    document = read_assembly(cache)
    _block_accident_start(cache, document)
    tables = []
    try:
        for item in document["tables"]:
            if set(item) != {"name", "columns", "rows"}:
                raise ValueError
            columns = tuple(ColumnSpec(**column) for column in item["columns"])
            rows = tuple(
                {column.name: decode(row[column.name], column) for column in columns}
                for row in item["rows"]
            )
            if any(
                set(row) != {column.name for column in columns} for row in item["rows"]
            ):
                raise ValueError
            table = TableWrite(item["name"], columns, rows)
            refuse_cancelled_faults(table)
            refuse_key_faults(table)
            tables.append(table)
    except (ValueError, KeyError, TypeError) as error:
        raise ValueError(reason(error, "assembly_input_refused")) from None
    _check_layer_withholding(cache, document, tables)
    identity = write_public_only(
        destination,
        document["scalars"],
        document["sources"],
        tables,
        artefacts=document["artefacts"],
        listed_inputs=document.get("listed_inputs", ()),
    )
    # Artefacts are copied only from the reviewed, bound inventory.
    for item in document["artefacts"]:
        name = item["path"]
        if name not in document["files"] or item["sha256"] != document["files"][name]:
            raise ValueError("assembly_input_refused")
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((cache / name).read_bytes())
    return identity
