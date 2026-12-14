"""Adapt stored S2 tables and authenticated receipts to the reviewed envelope.

The local release spec supplies schemas, build metadata and explicit receipt
references, never rows or citations. Approval is supplied by another maker over
the exact prepared envelope; this adapter cannot mint or refresh an approval.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from eii_core.manifest import ColumnSpec, by_name, canonical_json, schema_document
from eii_core.source_chain import ChainTable, SourceChainRefusal, require_public_chain
from eii_custodian.publicdata.assembly_io import local
from eii_custodian.publicdata.assembly_reports import require_complete
from eii_custodian.publicdata.fetch.allowlist import approve as approve_url
from eii_custodian.publicdata.fetch.registry import (
    PUBLIC_RECEIPT_KINDS,
    TERMS_READ_ON_PENDING,
)
from eii_custodian.publicdata.fetch.snapshots import utc
from eii_custodian.release.assembly import decode, read_assembly
from eii_custodian.release.public_only import (
    TableWrite,
    WriterRefusal,
    _refuse_scalars,
    _refuse_table,
)

SPEC = "review/release_spec.json"
APPROVAL = "review/release_approval.json"
PHASES = (
    "reviewed_selections",
    "frame",
    "spine_graph",
    "gis_property_singles",
    "fsq",
    "series_stage",
    "additions",
    "busyness",
)
_HASH = re.compile(r"[a-f0-9]{64}\Z")
_COMMIT = re.compile(r"[a-f0-9]{40}\Z")
_TERMS_DATE = re.compile(r"\A[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
_SOURCE_FIELDS = (
    "source_id",
    "publisher",
    "licence_id",
    "licence_basis",
    "retrieved_utc",
    "sha256",
    "fetch_url",
)
_REGISTRY_COLUMNS = (
    ColumnSpec("source_id", "string", False),
    ColumnSpec("kind", "string", False),
    ColumnSpec("title", "string", False),
    ColumnSpec("publisher", "string", False),
    ColumnSpec("url", "string", False),
    ColumnSpec("licence", "string", False),
    ColumnSpec("licence_basis", "string", False),
    ColumnSpec("terms_words", "string", True),
    ColumnSpec("terms_read_on", "string", True),
    ColumnSpec("retrieved_on", "date", False),
    ColumnSpec("sha256", "string", False),
    ColumnSpec("commit_allowed", "bool", False),
    ColumnSpec("attribution", "string", False),
    ColumnSpec("public_splits", "string", True),
)
_LINEAGE_COLUMNS = tuple(
    ColumnSpec(name, "string", nullable)
    for name, nullable in (
        ("lineage_id", False),
        ("table_name", False),
        ("partition_id", True),
        ("measure", True),
        ("breakdown", True),
        ("family_role", True),
        ("source_id", False),
        ("input_class", False),
        ("transform", False),
        ("rules_version_id", True),
    )
)


def _path(cache: Path, name: str) -> Path:
    try:
        if not isinstance(name, str) or any(
            part == ".private" or part.startswith(".env") for part in Path(name).parts
        ):
            raise ValueError
        return local(cache, name)
    except ValueError:
        raise ValueError("producer_path_refused") from None


def _read(cache: Path, name: str, files: dict[str, str]) -> dict[str, Any]:
    path = _path(cache, name)
    try:
        body = path.read_bytes()
    except OSError:
        raise ValueError("producer_receipt_missing") from None
    try:
        value = json.loads(body, parse_float=Decimal)
        if not isinstance(value, dict):
            raise ValueError
    except (ValueError, UnicodeError):
        raise ValueError("producer_schema_refused") from None
    files[name] = hashlib.sha256(body).hexdigest()
    return value


def _bound(cache: Path, ref: Any, files: dict[str, str]) -> bytes:
    if (
        not isinstance(ref, dict)
        or set(ref) != {"path", "sha256"}
        or not isinstance(ref["sha256"], str)
        or _HASH.fullmatch(ref["sha256"]) is None
    ):
        raise ValueError("producer_schema_refused")
    path = _path(cache, ref["path"])
    try:
        body = path.read_bytes()
    except OSError:
        raise ValueError("producer_receipt_missing") from None
    if hashlib.sha256(body).hexdigest() != ref["sha256"]:
        raise ValueError("producer_hash_mismatch")
    files[ref["path"]] = ref["sha256"]
    return body


def _source(
    cache: Path, key: str, ref: Any, files: dict[str, str]
) -> tuple[dict[str, Any], dict[str, Any]]:
    if not isinstance(ref, dict) or set(ref) != {"format", "receipt", "body"}:
        raise ValueError("producer_schema_refused")
    try:
        receipt = json.loads(_bound(cache, ref["receipt"], files))
        if ref["format"] == "manifest":
            receipt = receipt["receipt"]
        elif ref["format"] != "sidecar":
            raise ValueError
        if not isinstance(receipt, dict):
            raise ValueError
    except (KeyError, TypeError, ValueError, UnicodeError) as error:
        if isinstance(error, ValueError) and str(error).startswith("producer_"):
            raise
        raise ValueError("producer_schema_refused") from None
    if receipt.get("kind") not in PUBLIC_RECEIPT_KINDS or any(
        receipt.get(field, "public") != "public"
        for field in ("origin", "provenance", "input_class")
    ):
        raise ValueError("producer_non_public")
    body = _bound(cache, ref["body"], files)
    required = (
        *(
            field
            for field in _SOURCE_FIELDS
            if field not in {"licence_id", "licence_basis"}
        ),
        "title_en",
        "key",
    )
    if (
        any(
            not isinstance(receipt.get(field), str) or not receipt[field].strip()
            for field in required
        )
        or receipt.get("key") != key
        or receipt.get("switched_off", False) is not False
        or any(
            not isinstance(receipt.get(field), str)
            for field in ("licence_id", "licence_basis")
        )
        or not (receipt["licence_id"].strip() or receipt["licence_basis"].strip())
    ):
        raise ValueError("producer_chain_incomplete")
    if receipt["sha256"] != hashlib.sha256(body).hexdigest():
        raise ValueError("producer_chain_incomplete")
    url = approve_url(receipt["fetch_url"])
    if (
        not url.host
        or url.reason not in {"", "host_refused"}
        or any(ord(character) <= 32 for character in receipt["fetch_url"])
    ):
        raise ValueError("producer_chain_incomplete")
    try:
        retrieved = utc(receipt["retrieved_utc"]).date().isoformat()
    except ValueError:
        raise ValueError("producer_chain_incomplete") from None
    words, read_on = _terms_pair(receipt)
    row = dict(
        source_id=key,
        kind="reviewed_config"
        if receipt["kind"] == "reviewed_config"
        else "public_document"
        if receipt["kind"] in {"public_document", "public_page", "terms_page"}
        else "public_dataset",
        title=receipt["title_en"],
        publisher=receipt["publisher"],
        url=receipt["fetch_url"],
        licence=receipt["licence_id"],
        licence_basis=receipt["licence_basis"],
        terms_words=words,
        terms_read_on=read_on,
        retrieved_on=retrieved,
        sha256=receipt["sha256"],
        commit_allowed=receipt.get("commit_allowed", False),
        attribution=receipt["publisher"],
        public_splits=";".join(receipt.get("public_splits", [])) or None,
    )
    return row, receipt


def _terms_pair(receipt: dict[str, Any]) -> tuple[str, str]:
    """Copy one receipt's terms. A public receipt may not invent or derive them."""
    if "terms_words" not in receipt or "terms_read_on" not in receipt:
        raise ValueError("producer_chain_incomplete")
    words = receipt["terms_words"]
    read_on = receipt["terms_read_on"]
    if type(words) is not str or words.strip() == "":
        raise ValueError("producer_chain_incomplete")
    if (
        type(read_on) is not str
        or read_on.strip() == ""
        or (read_on != TERMS_READ_ON_PENDING and not _terms_calendar(read_on))
    ):
        raise ValueError("producer_chain_incomplete")
    return words, read_on


def _terms_calendar(value: str) -> bool:
    """True only for a real YYYY-MM-DD date, written as that text."""
    if _TERMS_DATE.fullmatch(value) is None:
        return False
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return False
    return parsed.isoformat() == value


def _table(
    name: str, columns: tuple[ColumnSpec, ...], rows: list[dict[str, Any]]
) -> dict[str, Any]:
    return dict(name=name, columns=schema_document(columns), rows=rows)


def _columns(value: Any) -> tuple[ColumnSpec, ...]:
    if not isinstance(value, list) or not value:
        raise ValueError("producer_schema_refused")
    result = tuple(ColumnSpec(**column) for column in value)
    if len({column.name for column in result}) != len(result) or any(
        not isinstance(column.name, str)
        or not column.name
        or not isinstance(column.logical_type, str)
        or type(column.nullable) is not bool
        for column in result
    ):
        raise ValueError("producer_schema_refused")
    try:
        schema_document(result)
    except ValueError:
        raise ValueError("producer_schema_refused") from None
    return result


def _value(value: Any, column: ColumnSpec) -> Any:
    """Encode typed source values without implicit driver coercion or rounding."""
    if value is None:
        if not column.nullable:
            raise ValueError("producer_schema_refused")
        return None
    logical = column.logical_type
    if logical.startswith("decimal("):
        if type(value) not in (str, int, Decimal):
            raise ValueError("producer_schema_refused")
        try:
            number = Decimal(value)
        except InvalidOperation:
            raise ValueError("producer_schema_refused") from None
        if not number.is_finite():
            raise ValueError("producer_schema_refused")
        precision, scale = map(int, logical[8:-1].split(","))
        parts = number.as_tuple()
        exponent = int(parts.exponent)
        digits = list(parts.digits)
        while digits and digits[-1] == 0:
            digits.pop()
            exponent += 1
        if (
            scale > precision
            or precision < 1
            or (
                digits
                and (-exponent > scale or len(digits) + exponent > precision - scale)
            )
        ):
            raise ValueError("producer_schema_refused")
        return str(value)
    if logical in {"int", "cell"}:
        if type(value) is not int or not -(2**63) <= value < 2**63:
            raise ValueError("producer_schema_refused")
    elif logical == "bool":
        if type(value) is not bool:
            raise ValueError("producer_schema_refused")
    elif logical in {"string", "month", "date", "timestamp"}:
        if not isinstance(value, str):
            raise ValueError("producer_schema_refused")
        try:
            decode(value, column)
        except (ValueError, TypeError):
            raise ValueError("producer_schema_refused") from None
    elif logical == "geometry":
        try:
            decode(value, column)
        except (ValueError, TypeError):
            raise ValueError("producer_schema_refused") from None
    return value


def _lineage(name: str, keys: list[str], transform: str) -> list[dict[str, Any]]:
    return [
        dict(
            lineage_id="lin_" + name,
            table_name=name,
            partition_id=None,
            measure=None,
            breakdown=None,
            family_role=None,
            source_id=key,
            input_class="public",
            transform=transform,
            rules_version_id=None,
        )
        for key in keys
    ]


def _phase(cache: Path, name: str, files: dict[str, str]) -> dict[str, Any]:
    data = _read(cache, "assembly/" + name + ".json", files)
    if name == "spine_graph":
        from eii_custodian.publicdata.review.cache_fixture import read_parquet

        tables = {}
        for table in ("graph_node", "graph_edge"):
            relative = "assembly/graph/" + table + ".parquet"
            try:
                body = _path(cache, relative).read_bytes()
            except OSError:
                raise ValueError("producer_receipt_missing") from None
            files[relative] = hashlib.sha256(body).hexdigest()
            tables[table] = list(read_parquet(body))
        data["tables"] = tables
    return data


def _source_key(tag: Any, keys: list[str], receipts: dict[str, Any]) -> str:
    matches = (
        [key for key in keys if tag in {key, receipts[key]["source_id"]}]
        if tag
        else keys
    )
    if len(matches) != 1:
        raise ValueError("producer_chain_incomplete")
    return matches[0]


def _candidate(cache: Path) -> dict[str, Any]:
    files: dict[str, str] = {}
    spec = _read(cache, SPEC, files)
    if (
        set(spec) != {"version", "scalars", "sources", "tables", "artefacts"}
        or type(spec["version"]) is not int
        or spec["version"] != 1
    ):
        raise ValueError("producer_schema_refused")
    scalars = spec["scalars"]
    if (
        not isinstance(scalars, dict)
        or set(scalars)
        != {
            "build_id",
            "built_at",
            "code_version",
            "engine_versions",
            "release_contract_version",
            "release_kind",
            "rules_version_id",
        }
        or not isinstance(scalars["code_version"], str)
        or _COMMIT.fullmatch(scalars["code_version"]) is None
        or any(
            not isinstance(scalars.get(key), str) or not scalars[key].strip()
            for key in (
                "build_id",
                "built_at",
                "release_contract_version",
                "rules_version_id",
            )
        )
        or scalars["release_contract_version"] != "release.v1"
    ):
        raise ValueError("producer_schema_refused")
    _refuse_scalars(scalars)
    require_complete(_read(cache, "assembly/final_audit.json", files))
    if not isinstance(spec["sources"], dict) or not spec["sources"]:
        raise ValueError("producer_chain_incomplete")
    registry, receipts = {}, {}
    for key, ref in sorted(spec["sources"].items()):
        registry[key], receipts[key] = _source(cache, key, ref, files)
    phases = {}
    for phase in PHASES:
        name = "assembly/" + phase + ".json"
        if _path(cache, name).is_file():
            phases[phase] = _phase(cache, phase, files)
    owners: dict[str, str] = {}
    for phase, data in phases.items():
        if not isinstance(data.get("tables"), dict):
            raise ValueError("producer_schema_refused")
        for name, rows in data["tables"].items():
            if name in owners:
                # S2 appends GIS gateways to the frame gazetteer. The combined
                # stored rows must retain the complete earlier prefix.
                previous = phases[owners[name]]["tables"][name]
                if not (
                    name == "gazetteer"
                    and phase == "gis_property_singles"
                    and owners[name] == "frame"
                    and isinstance(rows, list)
                    and rows[: len(previous)] == previous
                ):
                    raise ValueError("producer_schema_refused")
            owners[name] = phase
    if not isinstance(spec["tables"], list) or not spec["tables"]:
        raise ValueError("producer_chain_incomplete")
    tables, lineage, used = [], [], set()
    for item in spec["tables"]:
        if not isinstance(item, dict) or set(item) != {
            "name",
            "phase",
            "columns",
            "source_keys",
        }:
            raise ValueError("producer_schema_refused")
        name, phase, keys = item["name"], item["phase"], item["source_keys"]
        catalogue = by_name(name)
        if (
            catalogue is None
            or catalogue.manifest_class in {"protected", "simulated", "lineage"}
            or catalogue.writer == "privacy"
        ):
            raise ValueError("producer_table_refused")
        if name in used or phase not in phases or owners.get(name) != phase:
            raise ValueError("producer_schema_refused")
        data = phases[phase]
        if (
            data.get("method") != "public-assembly." + phase
            or data.get("method_version") != "1"
            or not isinstance(keys, list)
            or not keys
            or len(set(keys)) != len(keys)
            or any(key not in receipts for key in keys)
        ):
            raise ValueError("producer_chain_incomplete")
        for key in keys:
            link = data.get("source_chain", {}).get(key, {})
            if any(link.get(field) != receipts[key][field] for field in _SOURCE_FIELDS):
                raise ValueError("producer_chain_incomplete")
        bindings = data.get("table_sources", {})
        if name in bindings and set(bindings[name]) != set(keys):
            raise ValueError("producer_chain_incomplete")
        if "source_tables" in data:
            declared = {
                key for key, names in data["source_tables"].items() if name in names
            }
            if declared != set(keys):
                raise ValueError("producer_chain_incomplete")
        columns = _columns(item["columns"])
        if catalogue.manifest_class == "public" and not any(
            column.name == "source_id" for column in columns
        ):
            columns += (ColumnSpec("source_id", "string", False),)
        original = data.get("tables", {}).get(name)
        if not isinstance(original, list):
            raise ValueError("producer_schema_refused")
        rows = []
        for original_row in original:
            row = dict(original_row)
            lineage_node = name == "graph_node" and row.get("node_type") in {
                "source",
                "table",
                "release",
            }
            lineage_edge = name == "graph_edge" and row.get("edge_type") in {
                "sourced_from",
                "contains",
            }
            allowed = (
                {"public", "lineage"} if lineage_node or lineage_edge else {"public"}
            )
            if row.get("provenance", "public") not in allowed or any(
                row.get(field, "public") != "public"
                for field in ("origin", "input_class")
            ):
                raise ValueError("producer_non_public")
            if any(column.name == "source_id" for column in columns):
                tag = row.get("source_key") or row.get("source_id")
                row["source_id"] = _source_key(tag, keys, receipts)
            if "source_ids" in row:
                if not isinstance(row["source_ids"], str) or not row["source_ids"]:
                    raise ValueError("producer_chain_incomplete")
                for tag in row["source_ids"].split(";"):
                    _source_key(tag, keys, receipts)
            if set(row) != {column.name for column in columns}:
                raise ValueError("producer_schema_refused")
            rows.append(
                {column.name: _value(row[column.name], column) for column in columns}
            )
        tables.append(_table(name, columns, rows))
        lineage.extend(
            _lineage(
                name,
                sorted(keys),
                "eii_custodian.publicdata.assembly_adapters.Production."
                + phase
                + "@"
                + data["method_version"],
            )
        )
        used.add(name)
    # An omitted phase table cannot disappear merely by omitting its spec entry.
    actual = {name for data in phases.values() for name in data.get("tables", {})}
    if actual != used:
        raise ValueError("producer_chain_incomplete")
    all_keys = sorted(registry)
    for name in ("fact_lineage", "source_registry"):
        lineage.extend(
            _lineage(name, all_keys, "eii_custodian.release.producer.prepare@1")
        )
    tables.extend(
        [
            _table(
                "source_registry",
                _REGISTRY_COLUMNS,
                [registry[key] for key in all_keys],
            ),
            _table("fact_lineage", _LINEAGE_COLUMNS, lineage),
        ]
    )
    sources = [
        {
            key: row[key]
            for key in (
                "source_id",
                "publisher",
                "title",
                "url",
                "licence",
                "licence_basis",
                "retrieved_on",
                "sha256",
            )
        }
        for row in registry.values()
    ]
    held = []
    for table in tables:
        columns = tuple(ColumnSpec(**column) for column in table["columns"])
        decoded_rows = tuple(
            {column.name: decode(row[column.name], column) for column in columns}
            for row in table["rows"]
        )
        _refuse_table(TableWrite(table["name"], columns, decoded_rows))
        held.append(ChainTable(table["name"], decoded_rows))
    require_public_chain(sources, held)
    artefacts = spec["artefacts"]
    if not isinstance(artefacts, list):
        raise ValueError("producer_schema_refused")
    for ref in artefacts:
        if not ref["path"].startswith("artefacts/"):
            raise ValueError("producer_path_refused")
        _bound(cache, ref, files)
    return dict(
        version=1,
        scalars=scalars,
        sources=sources,
        tables=sorted(tables, key=lambda table: table["name"]),
        artefacts=sorted(artefacts, key=lambda ref: ref["path"]),
        files=files,
    )


def _write(cache: Path, name: str, value: object) -> None:
    path = _path(cache, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = _path(cache, name + ".partial")
    try:
        with partial.open("w", encoding="utf-8") as stream:
            stream.write(canonical_json(value))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(partial, path)
    finally:
        partial.unlink(missing_ok=True)


def prepare(cache: Path) -> dict[str, Any]:
    """Write the deterministic candidate for independent review, never approval."""
    try:
        document = _candidate(cache)
    except SourceChainRefusal:
        raise ValueError("producer_chain_incomplete") from None
    except WriterRefusal:
        raise ValueError("producer_schema_refused") from None
    except (KeyError, TypeError, AttributeError):
        raise ValueError("producer_schema_refused") from None
    _write(cache, "assembly/release_candidate.json", document)
    return document


def produce(cache: Path) -> dict[str, Any]:
    """Materialise only the exact independently approved candidate and review."""
    document = prepare(cache)
    try:
        review = _read(cache, APPROVAL, {})
        if (
            set(review)
            != {"verdict", "builder", "reviewer", "code_version", "input_sha256"}
            or review["verdict"] != "APPROVED"
            or not all(
                isinstance(review[key], str) and review[key].strip()
                for key in ("builder", "reviewer")
            )
            or review["builder"].strip().casefold()
            == review["reviewer"].strip().casefold()
            or review["code_version"] != document["scalars"]["code_version"]
            or review["input_sha256"]
            != hashlib.sha256(canonical_json(document).encode()).hexdigest()
        ):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        raise ValueError("producer_review_refused") from None
    _write(cache, "assembly/release.json", document)
    _write(cache, "assembly/release_review.json", review)
    return read_assembly(cache)
