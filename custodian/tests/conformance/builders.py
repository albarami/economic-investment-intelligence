"""Hand-made bundles. Identifiers are assembled in the test process."""

import csv
import hashlib
import importlib
import json
from pathlib import Path
from typing import Any, cast

from eii_custodian.conformance.marker import CONTRACT_MARKERS
from eii_custodian.conformance.readers import ParquetReader, read_parquet_table
from eii_custodian.conformance.schema_check import load_schema


def ident(kind: str, body: str) -> str:
    """Assemble one synthetic identifier without storing the joined form."""
    return "SYN-" + kind + "-" + body


def token(*parts: str) -> str:
    """Assemble a stand-in registration token."""
    return "-".join(parts)


ESTABLISHMENT = ident("E", "AB7K2Q")
LEGAL = ident("L", "Q4W8NB")
GROUP = ident("G", "H2MX7R")
PERSON = ident("P", "K7Q2M9XD")
SALARY_FILE = ident("F", "ZT8KQ4WN")
MAIN_NUMBER = token("MAIN", "REG", "TOKEN")
FC_NUMBER = token("FC", "ONLY", "TOKEN")
CELL = "42"
GROUPS = ("invented_group_alpha", "invented_group_beta")


def person(index: int) -> str:
    """A distinct person identifier whose digit run stays within the limit."""
    return ident("P", f"AA{index:04d}ZZ")


def write_register(path: Path, numbers: tuple[str, ...]) -> None:
    """Write a stand-in register that exists only in the test directory."""
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["registration_number"])
        writer.writeheader()
        for number in numbers:
            writer.writerow({"registration_number": number})


def write_catalogue(path: Path, cells: tuple[tuple[str, str, str], ...]) -> None:
    """Write a cell catalogue. Each item is cell, resolution, in_greater_doha."""
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["cell", "resolution", "in_greater_doha"]
        )
        writer.writeheader()
        for cell, resolution, greater in cells:
            writer.writerow(
                {"cell": cell, "resolution": resolution, "in_greater_doha": greater}
            )


def write_bundle(
    directory: Path,
    contract: str,
    tables: dict[str, list[dict[str, str]]],
    adapter: str = "synthetic",
    *,
    coverage: dict[str, object] | None = None,
    file_override: dict[str, str] | None = None,
    extra_columns: dict[str, tuple[str, ...]] | None = None,
    reference_period: str = "2026-01/2026-01",
) -> Path:
    """Write a feed bundle whose manifest hashes match the files."""
    directory.mkdir(parents=True, exist_ok=True)
    marks = CONTRACT_MARKERS.get(contract, {})
    manifest_tables: list[dict[str, object]] = []
    for name, supplied_rows in tables.items():
        rows = [{**marks, **row} for row in supplied_rows]
        schema = load_schema(contract, name)
        header = list(schema["properties"].keys()) + list(
            (extra_columns or {}).get(name, ())
        )
        suffix = ".parquet" if marks and not rows else ".csv"
        relative = (file_override or {}).get(name, f"{name}{suffix}")
        path = directory / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix == ".parquet":
            from eii_custodian.conformance.schema_check import parquet_type

            types = {column: parquet_type(schema, column) for column in header}
            write_parquet(path, tuple(header), rows, types, metadata=marks)
        else:
            with path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(
                    handle, fieldnames=header, extrasaction="ignore"
                )
                writer.writeheader()
                for row in rows:
                    writer.writerow({column: row.get(column, "") for column in header})
        payload = path.read_bytes()
        manifest_tables.append(
            {
                "name": name,
                "file": relative,
                **marks,
                "format": path.suffix.lstrip("."),
                "row_count": len(rows),
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
        )
    manifest = {
        **marks,
        "contract": contract,
        "contract_revision": "1",
        "reference_period": reference_period,
        "adapter": adapter,
        "produced_at": "2026-02-01T00:00:00Z",
        "seed": "stand-in",
        "tables": manifest_tables,
    }
    (directory / "feed_manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    document = {**marks, **(coverage or _coverage(contract, reference_period))}
    (directory / "coverage.json").write_text(json.dumps(document), encoding="utf-8")
    return directory


def _coverage(
    contract: str, reference_period: str = "2026-01/2026-01"
) -> dict[str, object]:
    from eii_custodian.conformance.coverage_check import span_months

    months = span_months(reference_period) or ("2026-01",)
    return {
        "contract": contract,
        "reference_period": reference_period,
        "in_scope": "Invented stand-in coverage for the conformance suite.",
        "exclusions": [
            {
                "code": "outside",
                "description": "Not in the stand-in.",
                "estimated_share": None,
            }
        ],
        "exclusions_none_reason": None,
        "known_gaps": ["Employment gender: not drawn"]
        if contract == "employment.v1"
        else [],
        "months": [{"month": month, "status": "complete"} for month in months],
    }


def employment_row(**overrides: str) -> dict[str, str]:
    """One private-sector spell with a blank close date."""
    row = {
        "reference_month": "2026-01",
        "person_id": PERSON,
        "establishment_id": ESTABLISHMENT,
        "spell_start": "2026-01-01",
        "spell_end": "",
        "occupation_text": "stand in title",
        "occupation_code": "1111",
        "employer_sector": "private",
        "worksite_basis": "registered_address",
        "gender": "",
        "nationality_group": GROUPS[0],
    }
    row.update(overrides)
    return row


def write_parquet(
    path: Path,
    columns: tuple[str, ...],
    rows: list[dict[str, str]],
    types: dict[str, str] | None = None,
    *,
    geoparquet: bool = True,
    connection: Any = None,
    metadata: dict[str, str | bytes] | None = None,
) -> None:
    """Write a Parquet file. Columns without a type are text.

    Without a supplied connection it opens one of its own and closes it.
    """
    if connection is not None:
        _write_parquet(connection, path, columns, rows, types, geoparquet, metadata)
        return
    own = importlib.import_module("duckdb").connect()
    try:
        _write_parquet(own, path, columns, rows, types, geoparquet, metadata)
    finally:
        own.close()


def _write_parquet(
    connection: Any,
    path: Path,
    columns: tuple[str, ...],
    rows: list[dict[str, str]],
    types: dict[str, str] | None,
    geoparquet: bool,
    metadata: dict[str, str | bytes] | None,
) -> None:
    logical = types or {}
    if not rows:
        selected = ", ".join(
            f"CAST(NULL AS {logical.get(column, 'VARCHAR')}) AS {column}"
            for column in columns
        )
        relation = connection.sql(f"SELECT {selected} WHERE FALSE")
    else:
        values = []
        for row in rows:
            quoted = ", ".join(
                "'" + row.get(column, "").replace("'", "''") + "'" for column in columns
            )
            values.append(f"({quoted})")
        names = ", ".join(columns)
        casts = ", ".join(_parquet_cast(column, logical) for column in columns)
        relation = connection.sql(
            f"SELECT {casts} FROM (VALUES {', '.join(values)}) AS t({names})"
        )
    geo = [column for column in columns if logical.get(column) == "BLOB"]
    if geo and geoparquet:
        _copy_geoparquet(connection, relation, path, geo, metadata)
    elif metadata:
        _copy_metadata(connection, relation, path, metadata)
    else:
        relation.write_parquet(str(path))


def _parquet_cast(column: str, logical: dict[str, str]) -> str:
    """One SELECT expression. Geometry markers become WKB blobs."""
    kind = logical.get(column, "VARCHAR")
    if kind == "BLOB":
        return (
            f"CASE WHEN t.{column} = '' THEN CAST(NULL AS BLOB) "
            f"WHEN starts_with(t.{column}, 'WKB:') THEN from_hex(substr(t.{column}, 5)) "
            f"WHEN starts_with(t.{column}, 'RAW:') THEN from_hex(substr(t.{column}, 5)) "
            f"ELSE CAST(NULL AS BLOB) END AS {column}"
        )
    return f"CAST(NULLIF(t.{column}, '') AS {kind}) AS {column}"


def _copy_geoparquet(
    connection: object,
    relation: object,
    path: Path,
    columns: list[str],
    metadata: dict[str, str | bytes] | None = None,
) -> None:
    """Write GeoParquet 1.1. The geometry bytes stay WKB; the geo key names the encoding."""
    meta = json.dumps(
        {
            "version": "1.1.0",
            "primary_column": columns[0],
            "columns": {
                name: {"encoding": "WKB", "geometry_types": ["Point"]}
                for name in columns
            },
        },
        separators=(",", ":"),
    )
    _copy_metadata(connection, relation, path, {**(metadata or {}), "geo": meta})


def _copy_metadata(
    connection: object,
    relation: object,
    path: Path,
    metadata: dict[str, str | bytes],
) -> None:
    """Use the existing COPY path for text or deliberately malformed footer bytes."""
    engine = cast(Any, connection)
    engine.register("specimen", relation)
    target = str(path).replace("'", "''")
    fields: list[str] = []
    for key, value in metadata.items():
        quoted_key = "'" + key.replace("'", "''") + "'"
        if isinstance(value, bytes):
            quoted_value = "'" + "".join(f"\\x{byte:02X}" for byte in value) + "'::BLOB"
        else:
            quoted_value = "'" + value.replace("'", "''") + "'"
        fields.append(f"{quoted_key}: {quoted_value}")
    payload = "{" + ", ".join(fields) + "}"
    try:
        engine.execute(
            f"COPY specimen TO '{target}' (FORMAT parquet, KV_METADATA {payload})"
        )
    finally:
        engine.unregister("specimen")


def write_release(
    directory: Path,
    kind: str,
    tables: dict[str, list[dict[str, str]]],
    *,
    empty_columns: dict[str, tuple[str, ...]] | None = None,
    window_period: str | None = None,
    complete: bool = False,
    omit: tuple[str, ...] = (),
) -> Path:
    """Write a release specimen whose table hashes match the Parquet files.

    A table named in `omit` is left out after the padding, with its lineage row.
    """
    from release_builders import (
        attach_chains,
        column_types,
        contracts,
        finish_manifest,
        root_markers,
        table_item,
        table_markers,
    )

    window = window_period or "2026-01/2026-01"
    supplied_rules = bool(tables.get("rules_version"))
    filled = _complete_release(kind, tables) if complete else tables
    if complete and not supplied_rules:
        _align_window(filled.get("rules_version", []), window)
    filled = {name: rows for name, rows in filled.items() if name not in omit}
    filled = attach_chains(filled)
    directory.mkdir(parents=True, exist_ok=True)
    table_dir = directory / "tables"
    table_dir.mkdir()
    listed: list[dict[str, object]] = []
    columns_for_empty = _pad_columns(filled)
    forced = empty_columns or {}
    columns_for_empty.update(forced)
    writer = importlib.import_module("duckdb").connect()
    try:
        with ParquetReader() as reader:
            for name, rows in filled.items():
                if name in forced:
                    chosen = forced[name]
                elif rows:
                    chosen = tuple(rows[0].keys())
                else:
                    chosen = columns_for_empty.get(name, ())
                columns = _column_order(name, chosen)
                relative = f"tables/{name}.parquet"
                path = directory / relative
                write_parquet(
                    path,
                    columns,
                    rows,
                    column_types(name, columns, rows),
                    connection=writer,
                    metadata=table_markers(name),
                )
                payload = path.read_bytes()
                item = table_item(
                    name, relative, hashlib.sha256(payload).hexdigest(), len(rows)
                )
                item["schema_sha256"] = _file_schema(name, path, reader)
                listed.append(item)
    finally:
        writer.close()
    manifest: dict[str, object] = {
        **root_markers(kind, filled),
        "release_kind": kind,
        "release_id": "ab" * 32,
        "release_contract_version": "release.v1",
        "build_id": "stand-in-build",
        "built_at": "2026-01-31T00:00:00Z",
        "code_version": "cd" * 20,
        "rules_version_id": "stand-in-rules",
        "engine_versions": {
            "duckdb": "2.0.0",
            "postgis_target": "3",
            "python": "3.11",
        },
        "tables": listed,
        "sources": [],
        "artefacts": _artefacts(directory, kind),
    }
    if kind == "protected":
        manifest.update(
            {
                "parameter_set": "A",
                "world_seed": "stand-in-world",
                "spare_seeds": ["stand-in-spare"],
                "scenario_sha256": "ef" * 32,
                "window_period": window,
                "window_key": "12" * 32,
                "protected_sha256": "34" * 32,
                "contracts": contracts(window),
            }
        )
    elif window_period is not None:
        manifest["window_period"] = window_period
    finish_manifest(manifest)
    (directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return directory


def _column_order(name: str, columns: tuple[str, ...]) -> tuple[str, ...]:
    from eii_custodian.conformance.release_tables import REGISTRY

    table = REGISTRY.get(name)
    if table is None:
        return columns
    known = [column.name for column in table.columns if column.name in columns]
    extra = [column for column in columns if column not in known]
    return tuple([*known, *extra])


def _file_schema(name: str, path: Path, reader: ParquetReader | None = None) -> str:
    from eii_custodian.conformance.release_bind import file_schema_sha256
    from eii_custodian.conformance.release_tables import REGISTRY

    if name not in REGISTRY:
        return "00" * 32
    header, _rows, physical = read_parquet_table(path, reader)
    return file_schema_sha256(name, header, physical)


def _align_window(rows: list[dict[str, str]], window: str) -> None:
    left, right = window.split("/")
    start_year, start_month = (int(part) for part in left.split("-"))
    end_year, end_month = (int(part) for part in right.split("-"))
    count = str((end_year * 12 + end_month) - (start_year * 12 + start_month) + 1)
    for row in rows:
        if (
            row.get("rule_code") == "window_months"
            and row.get("parameter_set") == "shared"
        ):
            row["value"] = count


def _artefacts(directory: Path, kind: str) -> list[dict[str, str]]:
    if kind != "protected":
        return []
    from eii_custodian.conformance.release_pass import REQUIRED_ARTEFACTS

    body = b"{}"
    digest = hashlib.sha256(body).hexdigest()
    listed: list[dict[str, str]] = []
    for relative in REQUIRED_ARTEFACTS:
        path = directory / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        listed.append({"path": relative, "sha256": digest})
    return listed


def _pad_columns(
    tables: dict[str, list[dict[str, str]]],
) -> dict[str, tuple[str, ...]]:
    from eii_custodian.conformance.release_tables import KEYS, REGISTRY

    columns: dict[str, tuple[str, ...]] = {}
    for name, rows in tables.items():
        if rows:
            continue
        table = REGISTRY.get(name)
        if table is not None:
            columns[name] = tuple(column.name for column in table.columns)
        else:
            columns[name] = KEYS.get(name, ())
    return columns


def _complete_release(
    kind: str, tables: dict[str, list[dict[str, str]]]
) -> dict[str, list[dict[str, str]]]:
    """Pad a specimen with the tables a passing release of this kind must hold."""
    from eii_custodian.conformance.constants import (
        PARAMETER_SET_RULES,
        SHARED_RULES,
    )
    from eii_custodian.conformance.models import ReleaseDependencies
    from eii_custodian.conformance.release_checks import (
        UNIT_FIELDS,
        required_tables,
        suppression_codes,
    )

    filled = dict(tables)
    for name in sorted(required_tables(kind, ReleaseDependencies())):
        filled.setdefault(name, [])
    from release_builders import release_unit_row, suppression_row

    if "suppression_reason" in filled and not filled["suppression_reason"]:
        filled["suppression_reason"] = [
            suppression_row(code) for code in suppression_codes()
        ]
    if "rules_version" in filled and not filled["rules_version"]:
        filled["rules_version"] = _rule_rows(PARAMETER_SET_RULES, SHARED_RULES)
    referenced: set[str] = set()
    for name, rows in tables.items():
        for row in rows:
            for field in UNIT_FIELDS.get(name, ()):
                if row.get(field, "") != "":
                    referenced.add(row[field])
    if referenced and not filled.get("release_unit"):
        filled["release_unit"] = [
            release_unit_row(unit_id) for unit_id in sorted(referenced)
        ]
    return filled


def _rule_rows(
    parameter_rules: frozenset[str], shared_rules: frozenset[str]
) -> list[dict[str, str]]:
    from release_builders import rule_value

    rows: list[dict[str, str]] = []
    groups = (("A", parameter_rules), ("B", parameter_rules), ("shared", shared_rules))
    for parameter_set, codes in groups:
        for code in sorted(codes):
            value, unit = rule_value(code)
            rows.append(
                {
                    "rules_version_id": "stand-in-rules",
                    "parameter_set": parameter_set,
                    "rule_code": code,
                    "value": value,
                    "unit": unit,
                    "description_en": "stand-in",
                }
            )
    return rows
