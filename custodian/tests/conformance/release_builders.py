"""Typed columns and manifest identities for a release specimen."""

import json
import re
from pathlib import Path

from eii_custodian.conformance.marker import CONTRACT_MARKERS
from eii_custodian.conformance.models import ReleaseDependencies
from eii_custodian.conformance.release_bind import (
    manifest_grain,
    protected_sha256_of,
    release_id_of,
    schema_sha256,
    window_key_of,
)
from eii_custodian.conformance.release_pass import _has_measure
from eii_custodian.conformance.release_tables import (
    ASCII_DIGITS,
    PROTECTED,
    PROTECTED_CONTRACTS,
    REGISTRY,
    SIMULATED,
    SITUATION_WINDOWS,
    physical_type,
)

CHAIN_SOURCE = "src-stand-in"
# DAT-105: the privacy engine writes these tables from the generated records.
FROM_RECORDS = frozenset({"release_unit", "unit_member", "survival_report"})

POINT = "WKB:010100000000000000000000000000000000000000"
_DECIMAL = re.compile(r"^-?[0-9]+(\.[0-9]+)?$")
_DATE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
_HEX = re.compile(r"^[0-9a-fA-F]+$")


def table_markers(name: str) -> dict[str, str]:
    """The existing generators' markers, only for generated release tables."""
    if name in PROTECTED:
        return CONTRACT_MARKERS["employment.v1"]
    if name in SIMULATED:
        return CONTRACT_MARKERS["mobility.v1"]
    return {}


def root_markers(kind: str, names: dict[str, list[dict[str, str]]]) -> dict[str, str]:
    """An invented protected release takes the whole least-real marker."""
    if kind != "protected":
        return {}
    contract = "mobility.v1" if SIMULATED.intersection(names) else "employment.v1"
    return CONTRACT_MARKERS[contract]


def column_types(
    name: str, columns: tuple[str, ...], rows: list[dict[str, str]]
) -> dict[str, str]:
    """Physical type for each column, or text when a value is not a valid literal."""
    table = REGISTRY.get(name)
    logical = {column.name: column.logical for column in table.columns} if table else {}
    types: dict[str, str] = {}
    for column in columns:
        kind = logical.get(column, "string")
        values = [row.get(column, "") for row in rows]
        if all(_literal(kind, value) for value in values):
            types[column] = physical_type(kind)
        else:
            types[column] = "VARCHAR"
    return types


def _literal(kind: str, value: str) -> bool:
    if value == "":
        return True
    if kind == "bool":
        return value in {"true", "false"}
    if kind in {"int", "cnt", "cell"}:
        return ASCII_DIGITS.fullmatch(value) is not None
    if kind.startswith("decimal"):
        return _DECIMAL.fullmatch(value) is not None
    if kind == "date":
        return _DATE.fullmatch(value) is not None
    if kind == "geometry":
        marker = value.startswith("WKB:") or value.startswith("RAW:")
        return marker and _HEX.fullmatch(value[4:]) is not None
    return True


def table_item(name: str, relative: str, digest: str, count: int) -> dict[str, object]:
    """One manifest tables item. An unknown name keeps a specimen class."""
    table = REGISTRY.get(name)
    if table is None:
        return {
            "name": name,
            "file": relative,
            "provenance_class": "validator_specimen",
            "sha256": digest,
            "row_count": count,
            "schema_sha256": "00" * 32,
            "grain": "unknown",
        }
    return {
        **table_markers(name),
        "name": name,
        "file": relative,
        "provenance_class": table.release_class,
        "sha256": digest,
        "row_count": count,
        "schema_sha256": schema_sha256(name),
        "grain": manifest_grain(name),
    }


def contracts(window: str) -> list[dict[str, str]]:
    """The four protected feeds, each with a visibly synthetic hash."""
    return [
        {
            "name": name,
            "revision": "1",
            "feed_sha256": "ab" * 32,
            "reference_period": window,
        }
        for name in PROTECTED_CONTRACTS
    ]


def _registry_row(source_id: str) -> dict[str, str]:
    return {
        "source_id": source_id,
        "kind": "public_dataset",
        "title": "stand-in dataset",
        "publisher": "stand-in publisher",
        "url": "https://example.invalid/stand-in",
        "licence": "stand-in licence",
        "licence_basis": "owner_decision",
        "retrieved_on": "2026-01-15",
        "sha256": "ab" * 32,
        "commit_allowed": "true",
        "attribution": "stand-in",
        "public_splits": "",
        "terms_words": "terms to be read",
        "terms_read_on": "2026-01-15",
    }


def _chain_lineage(name: str) -> dict[str, str]:
    if name in PROTECTED:
        partition, breakdown, role = "px_base", "none", "single"
        input_class = "synthetic"
    elif name in SIMULATED:
        partition, breakdown, role = "", "", ""
        input_class = "simulated"
    elif name in FROM_RECORDS:
        partition, breakdown, role = "", "", ""
        input_class = "synthetic"
    else:
        partition, breakdown, role = "", "", ""
        input_class = "public"
    return {
        "lineage_id": f"lin_{name}",
        "table_name": name,
        "partition_id": partition,
        "measure": "net" if _has_measure(name) else "",
        "breakdown": breakdown,
        "family_role": role,
        "source_id": CHAIN_SOURCE,
        "input_class": input_class,
        "transform": "module.function@1",
        "rules_version_id": "",
    }


def attach_chains(
    tables: dict[str, list[dict[str, str]]],
) -> dict[str, list[dict[str, str]]]:
    """Give every listed table a lineage row and every named source a registry row."""
    filled = {
        name: [
            {**(table_markers(name) if name in PROTECTED else {}), **row}
            for row in rows
        ]
        for name, rows in tables.items()
    }
    registry = list(filled.get("source_registry", []))
    known = {row.get("source_id", "") for row in registry}
    needed = {CHAIN_SOURCE}
    for name, rows in filled.items():
        table = REGISTRY.get(name)
        if table is None or table.release_class != "public":
            continue
        for row in rows:
            source = row.get("source_id", "")
            if source:
                needed.add(source)
    lineage = list(filled.get("fact_lineage", []))
    for row in lineage:
        source = row.get("source_id", "")
        if source:
            needed.add(source)
    for source in sorted(needed):
        if source not in known:
            registry.append(_registry_row(source))
            known.add(source)
    filled["source_registry"] = registry
    covered = {row.get("table_name", "") for row in lineage if row.get("table_name")}
    filled["fact_lineage"] = lineage
    for name in list(filled):
        if name not in covered:
            lineage.append(_chain_lineage(name))
            covered.add(name)
    return filled


def finish_manifest(manifest: dict[str, object]) -> None:
    """Write the three identities the checker recomputes."""
    if manifest.get("release_kind") == "protected":
        window = window_key_of(manifest)
        protected = protected_sha256_of(manifest)
        if isinstance(window, str):
            manifest["window_key"] = window
        if isinstance(protected, str):
            manifest["protected_sha256"] = protected
    manifest["release_id"] = release_id_of(manifest)


def restate_manifest(release: Path, **fields: object) -> dict[str, object]:
    """Set fields in the manifest of a written release and restate its release_id."""
    path = release / "manifest.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(document, dict)
    document.update(fields)
    finish_manifest(document)
    path.write_text(json.dumps(document), encoding="utf-8")
    return document


def release_unit_row(unit_id: str) -> dict[str, str]:
    """A published count-tier cell with a stand-in point."""
    return {
        "unit_id": unit_id,
        "partition_id": "px_base",
        "unit_kind": "cell",
        "resolution": "9",
        "municipality_code": "M-ALPHA",
        "rule_tier": "count",
        "status": "published",
        "suppression_reason_code": "",
        "geometry": POINT,
    }


def suppression_row(code: str) -> dict[str, str]:
    """One suppression code with stand-in labels. The words are not a language claim."""
    return {
        "code": code,
        "label_en": "label",
        "label_ar": "label",
        "explanation_en": "text",
        "explanation_ar": "text",
    }


def rule_value(code: str) -> tuple[str, str]:
    """Value and unit for one rule row of a passing specimen."""
    if code == "min_full_month_days":
        return "20", "days"
    if code == "window_months":
        return "24", "months"
    if code == "situation_windows":
        return SITUATION_WINDOWS, "canonical_json"
    if code == "round_movement":
        return "1", "count"
    if code == "export_parameter_set":
        return "A", "set"
    return "stand-in", "stand-in"


def release_pairs(
    release: Path, dependencies: ReleaseDependencies | None = None
) -> set[tuple[str, str]]:
    """Every rule and reason the suite refuses a written release with."""
    from eii_custodian.conformance.release import check_release

    report = check_release(release, dependencies)
    return {(entry.rule_id, entry.reason) for entry in report.entries}


def manifest_schema_errors(document: dict[str, object]) -> tuple[str, ...]:
    """What the release.v1 manifest schema refuses in a decoded manifest."""
    from eii_custodian.conformance.schema_check import (
        document_errors,
        load_json_schema,
    )

    return document_errors(load_json_schema("release.v1", "manifest"), document)


def loader_text_reason(text: str) -> str | None:
    """The reason main's loader refuses manifest text with, or None when it does not.

    These are the loader's manifest rules that read no file: its decoder, which
    refuses a doubled member, and then its closed document shape.
    """
    from eii_product.store.release_check import ReleaseRefusal, _loads, refuse_document

    try:
        document = _loads(text)
        assert isinstance(document, dict)
        refuse_document(document)
    except ReleaseRefusal as refusal:
        return refusal.reason
    return None


def loader_reason(document: dict[str, object]) -> str | None:
    """The same for a decoded manifest."""
    return loader_text_reason(json.dumps(document))
