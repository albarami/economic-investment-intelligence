"""Builders for the fourth-pass feed fixtures. Hand-made and visibly invented."""

import hashlib
import json
from pathlib import Path

from builders import (
    CELL,
    ESTABLISHMENT,
    LEGAL,
    MAIN_NUMBER,
    PERSON,
    token,
    write_bundle,
    write_catalogue,
    write_parquet,
    write_register,
)

from eii_custodian.conformance.marker import CONTRACT_MARKERS
from eii_custodian.conformance.schema_check import load_schema

ORIGIN = "43"
DEST = "44"


def registers(directory: Path) -> tuple[Path, Path]:
    """A main register holding the stand-in token and an empty centre file."""
    directory.mkdir(parents=True, exist_ok=True)
    main = directory / "main.csv"
    centre = directory / "centre.csv"
    write_register(main, (MAIN_NUMBER,))
    write_register(centre, ())
    return main, centre


def catalogue(
    directory: Path, rows: tuple[tuple[str, str, str], ...] | None = None
) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "cells.csv"
    write_catalogue(path, rows or ((CELL, "9", "true"),))
    return path


def legal_entity(as_of_date: str = "2026-01-31", **overrides: str) -> dict[str, str]:
    row = {"as_of_date": as_of_date, "legal_entity_id": LEGAL}
    row.update(overrides)
    return row


def establishment(as_of_date: str = "2026-01-31", **overrides: str) -> dict[str, str]:
    row = {
        "as_of_date": as_of_date,
        "establishment_id": ESTABLISHMENT,
        "legal_entity_id": LEGAL,
        "registration_number": MAIN_NUMBER,
        "trade_name": token("STAND", "IN", "FIRM"),
        "address_status": "resolved",
        "licence_status": "active",
        "registered_cell": CELL,
    }
    row.update(overrides)
    return row


def activity(as_of_date: str = "2026-01-31", **overrides: str) -> dict[str, str]:
    row = {
        "as_of_date": as_of_date,
        "establishment_id": ESTABLISHMENT,
        "activity_text": "stand in",
        "is_primary": "true",
        "activity_basis": "register",
    }
    row.update(overrides)
    return row


def register_feed(
    directory: Path,
    legal_rows: list[dict[str, str]] | None = None,
    establishment_rows: list[dict[str, str]] | None = None,
    activity_rows: list[dict[str, str]] | None = None,
    *,
    coverage: dict[str, object] | None = None,
    file_override: dict[str, str] | None = None,
    extra_columns: dict[str, tuple[str, ...]] | None = None,
    reference_period: str = "2026-01/2026-01",
) -> Path:
    return write_bundle(
        directory,
        "business_register.v1",
        {
            "legal_entity": ([legal_entity()] if legal_rows is None else legal_rows),
            "establishment": (
                [establishment()] if establishment_rows is None else establishment_rows
            ),
            "establishment_activity": (
                [activity()] if activity_rows is None else activity_rows
            ),
        },
        coverage=coverage,
        file_override=file_override,
        extra_columns=extra_columns,
        reference_period=reference_period,
    )


def residence_row(as_of_date: str = "2026-01-31", **overrides: str) -> dict[str, str]:
    row = {
        "as_of_date": as_of_date,
        "person_id": PERSON,
        "residence_cell": CELL,
        "cell_status": "resolved",
        "housing_class": "family_housing",
    }
    row.update(overrides)
    return row


def residence_feed(
    directory: Path,
    rows: list[dict[str, str]],
    *,
    coverage: dict[str, object] | None = None,
    file_override: dict[str, str] | None = None,
    extra_columns: dict[str, tuple[str, ...]] | None = None,
    reference_period: str = "2026-01/2026-01",
) -> Path:
    return write_bundle(
        directory,
        "residence.v1",
        {"residence": rows},
        coverage=coverage,
        file_override=file_override,
        extra_columns=extra_columns,
        reference_period=reference_period,
    )


def presence_row(segment: str = "resident", **overrides: str) -> dict[str, str]:
    row = {
        "observation_start": "2026-01-01",
        "observation_end": "2026-01-31",
        "cell": CELL,
        "day_type": "weekday",
        "summer": "false",
        "hour": "8",
        "segment": segment,
        "panel_devices": "25",
        "expansion_factor": "1",
        "expanded_presence": "20",
    }
    row.update(overrides)
    return row


def presence_table(expanded: str = "20") -> list[dict[str, str]]:
    return [
        presence_row(segment, expanded_presence=expanded)
        for segment in ("resident", "worker", "visitor")
    ]


def split_row(
    kind: str,
    value: str,
    count: str,
    *,
    flow: bool = False,
    **overrides: str,
) -> dict[str, str]:
    row = {
        "observation_start": "2026-01-01",
        "observation_end": "2026-01-31",
        "day_type": "weekday",
        "summer": "false",
        "hour": "8",
        "split_kind": kind,
        "split_value": value,
        "count": count,
        "panel_devices": "20",
    }
    if flow:
        row["origin_cell"] = ORIGIN
        row["destination_cell"] = DEST
    else:
        row["cell"] = CELL
    row.update(overrides)
    return row


def presence_splits(
    count: str = "60", groups: tuple[str, ...] = ()
) -> list[dict[str, str]]:
    return [
        split_row("age_band", "other", count),
        split_row("gender", "other", count),
        split_row("nationality_group", groups[0] if groups else "other", count),
    ]


def od_row(**overrides: str) -> dict[str, str]:
    row = {
        "observation_start": "2026-01-01",
        "observation_end": "2026-01-31",
        "origin_cell": ORIGIN,
        "destination_cell": DEST,
        "day_type": "weekday",
        "summer": "false",
        "hour": "8",
        "panel_devices": "25",
        "expansion_factor": "1",
        "expanded_trips": "30",
    }
    row.update(overrides)
    return row


def od_splits(count: str = "30", groups: tuple[str, ...] = ()) -> list[dict[str, str]]:
    return [
        split_row("age_band", "other", count, flow=True),
        split_row("gender", "other", count, flow=True),
        split_row(
            "nationality_group",
            groups[0] if groups else "other",
            count,
            flow=True,
        ),
    ]


def mobility_feed(
    directory: Path,
    presence: list[dict[str, str]] | None = None,
    flows: list[dict[str, str]] | None = None,
    presence_split: list[dict[str, str]] | None = None,
    od_split: list[dict[str, str]] | None = None,
    groups: tuple[str, ...] = (),
    *,
    coverage: dict[str, object] | None = None,
    file_override: dict[str, str] | None = None,
    extra_columns: dict[str, tuple[str, ...]] | None = None,
    reference_period: str = "2026-01/2026-01",
) -> Path:
    return write_bundle(
        directory,
        "mobility.v1",
        {
            "presence_hourly": presence if presence is not None else presence_table(),
            "od_hourly": flows if flows is not None else [od_row()],
            "presence_split_hourly": (
                presence_split
                if presence_split is not None
                else presence_splits(groups=groups)
            ),
            "od_split_hourly": (
                od_split if od_split is not None else od_splits(groups=groups)
            ),
        },
        coverage=coverage,
        file_override=file_override,
        extra_columns=extra_columns,
        reference_period=reference_period,
    )


def mobility_catalogue(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "cells.csv"
    write_catalogue(
        path, ((CELL, "9", "true"), (ORIGIN, "7", "false"), (DEST, "7", "false"))
    )
    return path


def rehash(bundle: Path, name: str) -> None:
    """Refresh the manifest hash and row count of one CSV table after an edit."""
    path = bundle / "feed_manifest.json"
    loaded = json.loads(path.read_text(encoding="utf-8"))
    tables = loaded.get("tables") if isinstance(loaded, dict) else None
    if isinstance(tables, list):
        for item in tables:
            if not isinstance(item, dict) or item.get("name") != name:
                continue
            file_name = item.get("file")
            if not isinstance(file_name, str):
                continue
            table_path = bundle / file_name
            item["sha256"] = hashlib.sha256(table_path.read_bytes()).hexdigest()
            lines = table_path.read_text(encoding="utf-8").splitlines()
            item["row_count"] = max(len(lines) - 1, 0)
    path.write_text(json.dumps(loaded), encoding="utf-8")


def write_coverage(
    bundle: Path, months: list[dict[str, object]], **fields: object
) -> None:
    manifest = json.loads((bundle / "feed_manifest.json").read_text(encoding="utf-8"))
    document: dict[str, object] = {
        **CONTRACT_MARKERS.get(manifest["contract"], {}),
        "contract": manifest["contract"],
        "reference_period": manifest["reference_period"],
        "in_scope": "Invented stand-in coverage for the conformance suite.",
        "exclusions": [
            {
                "code": "outside",
                "description": "Not in the stand-in.",
                "estimated_share": None,
            }
        ],
        "exclusions_none_reason": None,
        "known_gaps": [],
        "months": months,
    }
    document.update(fields)
    (bundle / "coverage.json").write_text(json.dumps(document), encoding="utf-8")


def parquet_feed(
    directory: Path,
    contract: str,
    typed: dict[str, dict[str, str]],
    rows: dict[str, list[dict[str, str]]],
    adapter: str = "synthetic",
    reference_period: str = "2026-01/2026-01",
) -> Path:
    """Write a Parquet feed bundle with declared DuckDB types per column."""
    directory.mkdir(parents=True, exist_ok=True)
    marks = CONTRACT_MARKERS.get(contract, {})
    listed: list[dict[str, object]] = []
    for name, supplied_rows in rows.items():
        table_rows = [{**marks, **row} for row in supplied_rows]
        schema = load_schema(contract, name)
        columns = tuple(schema["properties"].keys())
        relative = f"{name}.parquet"
        path = directory / relative
        write_parquet(path, columns, table_rows, typed.get(name), metadata=marks)
        listed.append(
            {
                **marks,
                "name": name,
                "file": relative,
                "format": "parquet",
                "row_count": len(table_rows),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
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
        "tables": listed,
    }
    (directory / "feed_manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )
    (directory / "coverage.json").write_text(
        json.dumps(
            {
                **marks,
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
                "known_gaps": [],
                "months": [
                    {"month": month, "status": "complete"}
                    for month in _span(reference_period)
                ],
            }
        ),
        encoding="utf-8",
    )
    return directory


def _span(period: str) -> tuple[str, ...]:
    from eii_custodian.conformance.coverage_check import span_months

    return span_months(period) or ("2026-01",)


def occupation_map(path: Path, rows: tuple[tuple[str, str, str, str], ...]) -> Path:
    lines = ["raw_normalised,target_code,status,reviewed_on"]
    lines.extend(",".join(row) for row in rows)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def change_marker(
    bundle: Path,
    level: str,
    key: str,
    value: str | bytes | None,
    *,
    table: str | None = None,
    indices: tuple[int, ...] | None = None,
) -> None:
    """Change or drop one key at exactly one level of an invented feed."""
    from eii_custodian.conformance.readers import parquet_kv, read_table

    manifest_path = bundle / "feed_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if level in {"bundle", "coverage", "table"}:
        path = bundle / "coverage.json" if level == "coverage" else manifest_path
        document = json.loads(path.read_text(encoding="utf-8"))
        target = document
        if level == "table":
            target = next(item for item in document["tables"] if item["name"] == table)
        if value is None:
            target.pop(key, None)
        else:
            target[key] = value
        path.write_text(json.dumps(document), encoding="utf-8")
        return
    item = next(item for item in manifest["tables"] if item["name"] == table)
    path = bundle / item["file"]
    header, original, physical = read_table(path)
    rows = [dict(row) for row in original]
    columns = list(header)
    metadata = parquet_kv(path) if path.suffix == ".parquet" else {}
    if level == "file":
        if value is None:
            metadata.pop(key, None)
        else:
            metadata[key] = value
    elif level == "record":
        if value is None:
            columns = [column for column in columns if column != key]
        elif key not in columns:
            columns.append(key)
        for index, row in enumerate(rows):
            if indices is None or index in indices:
                if value is None:
                    row.pop(key, None)
                else:
                    row[key] = value
    else:
        raise ValueError("invented level unknown")
    if path.suffix == ".parquet":
        types = dict(zip(header, physical, strict=True))
        write_parquet(path, tuple(columns), rows, types, metadata=metadata)
    else:
        import csv

        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
    item["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    item["row_count"] = len(rows)
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
