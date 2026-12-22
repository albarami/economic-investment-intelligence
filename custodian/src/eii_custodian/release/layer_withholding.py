"""Count layer published-text refusal events from decoded release tables."""

from __future__ import annotations

import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path

from pydantic import ValidationError

from eii_core.manifest import canonical_json
from eii_custodian.release.public_only import TableWrite

PATH = "artefacts/reports/layer_withholding.json"
LAYER_KEYS = (
    "commercial_points",
    "landmarks",
    "fdi_projects",
    "public_places",
    "health_centres",
    "rail_plan",
)
REASON_KEYS = (
    "published_text_length",
    "published_text_form",
    "published_text_identifier",
)
PRIMARY_TABLES = (
    "pub_poi_comm",
    "gazetteer",
    "fdi_projects",
    "pub_health_centre",
    "pub_rail_plan",
)
PLACE_TABLES = ("pub_place", "pub_place_fsq")
PROJECTION_TABLES = (*PRIMARY_TABLES, *PLACE_TABLES)
QUARANTINE_KEYS = (
    "pub_place.name",
    "pub_place_fsq.name",
    "gazetteer_landmark.name_en",
    "fdi_projects.description",
)


def has_layer_coverage(tables: Sequence[TableWrite]) -> bool:
    names = {table.name for table in tables}
    return all(name in names for name in PRIMARY_TABLES) and any(
        name in names for name in PLACE_TABLES
    )


def _by_name(tables: Sequence[TableWrite]) -> dict[str, TableWrite]:
    result = {table.name: table for table in tables}
    if len(result) != len(tables) or not has_layer_coverage(tables):
        raise ValueError("producer_chain_incomplete")
    if "source_registry" not in result or "fact_lineage" not in result:
        raise ValueError("producer_chain_incomplete")
    return result


def _check_chains(tables: Mapping[str, TableWrite]) -> None:
    from eii_core.facts import validate_chain

    registry = tables["source_registry"].rows
    lineage = tables["fact_lineage"].rows
    for name in (*PRIMARY_TABLES, *(n for n in PLACE_TABLES if n in tables)):
        lines = [row for row in lineage if row.get("table_name") == name]
        refs = {row.get("lineage_id") for row in lines}
        if len(refs) != 1:
            raise ValueError("producer_chain_incomplete")
        ref = next(iter(refs))
        if (
            type(ref) is not str
            or validate_chain(ref, lines, registry, require_credit=True) is not None
        ):
            raise ValueError("producer_chain_incomplete")
        sources = {row.get("source_id") for row in lines}
        if any(row.get("source_id") not in sources for row in tables[name].rows):
            raise ValueError("producer_chain_incomplete")


def _identifier(layer: str, row: Mapping[str, object]) -> tuple[str, str]:
    from eii_core.layer_text import _key_published_text_refusal

    raw = (
        row["project_key"]
        if layer == "fdi_projects"
        else str(
            next(
                row[key]
                for key in (
                    "place_id",
                    "fsq_place_id",
                    "feature_key",
                    "place_key",
                    "project_key",
                )
                if key in row
            )
        )
    )
    text = str(raw)
    emitted = (
        text
        if layer not in {"fdi_projects", "landmarks"}
        or _key_published_text_refusal(text) is None
        else "opaque-identity"
    )
    return text, emitted


def _primary_refusal(layer: str, row: Mapping[str, object]) -> tuple[str, str | None]:
    from eii_core.layer_text import _key_published_text_refusal

    raw, emitted = _identifier(layer, row)
    value = row.get("name") or row.get("name_en") or row.get("company") or emitted
    return raw, _key_published_text_refusal(str(value))


def _events(
    tables: Mapping[str, TableWrite],
) -> tuple[dict[str, list[str]], dict[str, int]]:
    from eii_core.layer_text import (
        FDI_FIELDS,
        _key_published_text_refusal,
        _published_text_quarantine,
    )

    events: dict[str, list[str]] = {key: [] for key in LAYER_KEYS}
    quarantine = {key: 0 for key in QUARANTINE_KEYS}
    for layer, name in (
        ("commercial_points", "pub_poi_comm"),
        ("public_places", "pub_place"),
        ("public_places", "pub_place_fsq"),
        ("health_centres", "pub_health_centre"),
        ("rail_plan", "pub_rail_plan"),
    ):
        for row in tables.get(name, TableWrite(name, (), ())).rows:
            if name in PLACE_TABLES:
                try:
                    _, refusal = _primary_refusal(layer, row)
                except ValidationError:
                    _, emitted = _identifier(layer, row)
                    value = (
                        row.get("name")
                        or row.get("name_en")
                        or row.get("company")
                        or emitted
                    )
                    field_key = name + ".name"
                    if not _published_text_quarantine(field_key, str(value)):
                        raise
                    quarantine[field_key] += 1
                    continue
            else:
                _, refusal = _primary_refusal(layer, row)
            if refusal is not None:
                events[layer].append(refusal)
    for row in tables["gazetteer"].rows:
        if row.get("kind") != "landmark":
            continue
        raw, emitted = _identifier("landmarks", row)
        value = row.get("name") or row.get("name_en") or row.get("company") or emitted
        try:
            refusal = _key_published_text_refusal(str(value))
        except ValidationError:
            field_key = "gazetteer_landmark.name_en"
            if not _published_text_quarantine(field_key, str(value)):
                raise
            quarantine[field_key] += 1
            continue
        if refusal is not None:
            events["landmarks"].append(refusal)
            continue
        key_refusal = _key_published_text_refusal(raw)
        if key_refusal is not None:
            events["landmarks"].append(key_refusal)
    for row in tables["fdi_projects"].rows:
        _, refusal = _primary_refusal("fdi_projects", row)
        if refusal is not None:
            events["fdi_projects"].append(refusal)
            continue
        for field in FDI_FIELDS:
            value = row.get(field)
            if value is None:
                continue
            if field == "description":
                try:
                    field_refusal = _key_published_text_refusal(str(value))
                except ValidationError:
                    field_key = "fdi_projects.description"
                    if not _published_text_quarantine(field_key, str(value)):
                        raise
                    quarantine[field_key] += 1
                    continue
            else:
                field_refusal = _key_published_text_refusal(str(value))
            if field_refusal is not None:
                events["fdi_projects"].append(field_refusal)
    return events, quarantine


def record_bytes(tables: Sequence[TableWrite]) -> bytes:
    """Return canonical bytes; each integer counts refusal events, never rows."""
    indexed = _by_name(tables)
    _check_chains(indexed)
    events, quarantine = _events(indexed)
    record: dict[str, object] = {
        "version": 1,
        "layers": {
            key: {
                "withheld_count": len(events[key]),
                "by_reason_key": {
                    reason: events[key].count(reason) for reason in REASON_KEYS
                },
            }
            for key in LAYER_KEYS
        },
    }
    if any(quarantine[key] != 0 for key in QUARANTINE_KEYS):
        record["version"] = 2
        record["quarantine"] = quarantine
    return canonical_json(record).encode("utf-8")


def stage_withholding(
    cache: Path, tables: Sequence[TableWrite]
) -> list[dict[str, str]]:
    """Place the G1 report when all six layer keys have release coverage."""
    from eii_custodian.release.artefacts import place_artefact

    if not has_layer_coverage(tables):
        return []
    body = record_bytes(tables)
    with tempfile.TemporaryDirectory(prefix=".layer-withholding-", dir=cache) as folder:
        source = Path(folder) / "layer_withholding.json"
        source.write_bytes(body)
        return [place_artefact(cache, PATH, source)]


__all__ = ["PATH", "record_bytes", "stage_withholding"]
