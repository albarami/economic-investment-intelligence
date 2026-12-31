"""Adapt stored S2 tables and authenticated receipts to the reviewed envelope.

The local release spec supplies schemas, build metadata and explicit receipt
references, never rows or citations. Approval is supplied by another maker over
the exact prepared envelope; this adapter cannot mint or refresh an approval.
"""

from __future__ import annotations

import errno
import hashlib
import json
import re
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from eii_core.manifest import (
    ColumnSpec,
    by_name,
    canonical_json_chunks,
    schema_document,
)
from eii_core.reasons import reason
from eii_core.source_chain import ChainTable, SourceChainRefusal, require_public_chain
from eii_custodian.publicdata.assembly_io import local
from eii_custodian.publicdata.assembly_reports import release_input
from eii_custodian.publicdata.assembly_sources import SOURCE_COMPONENTS
from eii_custodian.publicdata.fetch.allowlist import approve as approve_url
from eii_custodian.publicdata.fetch.private_use import (
    PRIVATE_USE_MARKER,
    REGISTRY_FIELD,
    receipt_licence_disagreement,
    released_licence_id,
)
from eii_custodian.publicdata.fetch.registry import (
    CITATION_PARENTS,
    HELD_LAYERS,
    PUBLIC_RECEIPT_KINDS,
    TERMS_READ_ON_PENDING,
    RegistryError,
    citation_sibling,
    held_layer_rows,
    load_registry,
)
from eii_custodian.publicdata.fetch.relabels import (
    ReceiptRelabelError,
    relabel_receipt,
)
from eii_custodian.publicdata.fetch.snapshots import (
    SnapshotError,
    reviewed_selections,
    utc,
)
from eii_custodian.publicdata.gis.layers import health_source, held_layer_receipt
from eii_custodian.publicdata.grids.build import FACT_LINEAGE, SOURCE_REGISTRY
from eii_custodian.publicdata.places.display import DISPLAY_CONTEXT_TRANSFORM
from eii_custodian.release import phase_stream, pinned, place_review
from eii_custodian.release.approval import approval_reason
from eii_custodian.release.assembly import decode, read_assembly
from eii_custodian.release.cancelled_flags import refuse_cancelled_faults
from eii_custodian.release.declared_keys import refuse_key_faults
from eii_custodian.release.public_only import (
    TableWrite,
    WriterRefusal,
    _refuse_scalars,
    _refuse_table,
)

SPEC = "review/release_spec.json"
APPROVAL = "review/release_approval.json"


class _AutomaticPhases(tuple[str, ...]):
    """Legacy owners plus selected post-fetch phases discovered at read time."""


PHASES = _AutomaticPhases(
    (
        "reviewed_selections",
        "frame",
        "spine_graph",
        "gis_property_singles",
        "fsq",
        "series_stage",
        "additions",
        "busyness",
        "artefacts",
        "routing",
    )
)
_ACCIDENT_PHASE = "accident_zones"
_ACCIDENT_TABLE = "pub_accident_zone"
_HEALTH_TABLE = "pub_health_centre"
_DATED_EVENT_TABLE = "pub_dated_event"
_DATED_EVENT_METHOD = "dated_event_rows@v1"
_DATED_EVENT_WRITER = "page_acquire.fetch@v2"
_DATED_EVENT_TRANSFORM = "eii_custodian.publicdata.dated_events.dated_event_rows@v1"
_HASH = re.compile(r"[a-f0-9]{64}\Z")
_COMMIT = re.compile(r"[a-f0-9]{40}\Z")
_TERMS_DATE = re.compile(r"\A[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
# DAT-157: caveats are restated by the product, not stored release columns.
_STORED_ONLY = frozenset({"caveat_keys"})
# Go-live deferral D23 (ruling L-1991, owner rule 38): the stored customs
# figures carry more decimals than their contracted decimal(18,2). Until the
# series stage rounds them at the source, the release rounds these fields of
# this table, and only these, half to even at the column's own scale. Every
# other decimal is still refused when it does not fit (``_value``).
_ROUND_AT_WRITE = {
    "pub_customs_import": frozenset({"value_qar", "weight_kg", "quantity"}),
}
# Go-live deferral D24 (ruling L-1991): a quarter row aggregates deals of both
# property sources and carries no tag. Until the aggregation records the row's
# own sources, its ``source_id`` names the primary deal source; the table's
# lineage still lists every source key of the table.
# R1 real data (2026-11-25 diagnostic): a stored place row carries no tag; it is read
# from the one data part of the places source (assembly_sources.SOURCE_COMPONENTS),
# and the table's other key is that source's listing receipt.
_PRIMARY_SOURCE = {
    "pub_property_quarter": "prop_sales",
    "pub_place": "places_ovt/part-00014",
}
# R1 real data: a stored row tag that names one layer of a receipted source
# (the reviewed district landmarks of places/review.py DISTRICT_SOURCE) maps to
# that source key; the key must still be one of the table's own source keys.
_LAYER_SOURCE = {"bnd_hdx.district": "bnd_hdx"}
# Go-live deferral D29 (2026-11-25, OWNER_RULES 38): the two tables that hold 8.8 GB
# of the 10 GB of stored phase rows stay out of the first live release, because the
# release build after the producer still holds every table in memory. Their phase
# records are still read whole (hashed, every row decoded) and their spec entries
# are still checked for their source chain; their rows are not written. Closed by
# the streaming release path; the list is closed and tested.
_DEFERRED = {
    "frame": frozenset({"pub_pop_agesex_grid"}),
    "gis_property_singles": frozenset({"pub_trade_ext"}),
}
# R1 (L-1985): stored assembly maps that no contract column carries, such as
# fdi_projects.mapping_coverage, stay in the phase record and leave the release.
_STORED_MAPS = frozenset({"mapping_coverage"})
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
    except ValueError as error:
        raise ValueError(reason(error, "producer_path_refused")) from None


def _decode(body: bytes) -> dict[str, Any]:
    try:
        value = json.loads(body, parse_float=Decimal)
        if not isinstance(value, dict):
            raise ValueError
    except (ValueError, UnicodeError) as error:
        raise ValueError(reason(error, "producer_schema_refused")) from None
    return value


def _load(cache: Path, name: str) -> bytes | None:
    """The bytes of ``name`` read through ``pinned``'s descriptors, or None.

    ``_path`` checks the name first; the read then walks the pinned cache with
    no-follow descriptors, so a root, parent or leaf swapped after the check is
    refused as ``producer_path_refused`` rather than read from elsewhere. Only
    an entry that does not exist is absent.
    """
    _path(cache, name)
    try:
        with (
            pinned.root(cache, "producer_path_refused") as root,
            pinned.target(root, name, create=False) as leaf,
        ):
            return pinned.read(leaf)
    except FileNotFoundError:
        return None
    except OSError as error:
        if error.errno in (errno.ELOOP, errno.ENOTDIR):
            raise ValueError("producer_path_refused") from None
        raise ValueError("producer_receipt_missing") from None


def _required(cache: Path, name: str) -> bytes:
    body = _load(cache, name)
    if body is None:
        raise ValueError("producer_receipt_missing")
    return body


def _record(body: bytes, name: str, files: dict[str, str]) -> dict[str, Any]:
    value = _decode(body)
    files[name] = hashlib.sha256(body).hexdigest()
    return value


def _read(cache: Path, name: str, files: dict[str, str]) -> dict[str, Any]:
    return _record(_required(cache, name), name, files)


def _bound(cache: Path, ref: Any, files: dict[str, str]) -> bytes:
    if (
        not isinstance(ref, dict)
        or set(ref) != {"path", "sha256"}
        or not isinstance(ref["sha256"], str)
        or _HASH.fullmatch(ref["sha256"]) is None
    ):
        raise ValueError("producer_schema_refused")
    body = _required(cache, ref["path"])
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
            raise ValueError("producer_receipt_format_invalid")
        if not isinstance(receipt, dict):
            raise ValueError("producer_receipt_shape_invalid")
    except (KeyError, TypeError, ValueError, UnicodeError) as error:
        raise ValueError(reason(error, "producer_receipt_shape_invalid")) from None
    if (
        key == place_review.PLACE_REVIEW_KEY
        or receipt.get("key") == place_review.PLACE_REVIEW_KEY
        or receipt.get("source_id") == place_review.PLACE_REVIEW_KEY
        or receipt.get("kind") == "reviewed_config"
    ) and (
        key != place_review.PLACE_REVIEW_KEY
        or receipt != place_review.PLACE_REVIEW
        or receipt.get("commit_allowed") is not False
    ):
        raise ValueError("source_link_mismatch")
    sibling = None
    if key in CITATION_PARENTS:
        try:
            sibling = citation_sibling(key, load_registry())
        except RegistryError:
            raise ValueError("producer_chain_incomplete") from None
        if receipt.get("key") != sibling.key:
            raise ValueError("producer_receipt_key_invalid")
        if receipt.get("fetch_url") != sibling.url:
            raise ValueError("producer_receipt_url_invalid")
        if receipt.get("source_id") != sibling.source_id:
            raise ValueError("producer_chain_incomplete")
        if receipt.get("kind") not in {"public_page", "public_document", "https_file"}:
            raise ValueError("producer_non_public")
    if receipt.get("kind") not in PUBLIC_RECEIPT_KINDS or any(
        receipt.get(field, "public") != "public"
        for field in ("origin", "provenance", "input_class")
    ):
        raise ValueError("producer_non_public")
    body = _bound(cache, ref["body"], files)
    private_format = (
        receipt.get("licence_id") == PRIVATE_USE_MARKER or REGISTRY_FIELD in receipt
    )
    listing = receipt.get("key") == key + "/listing"
    # A held layer's receipt is the receipt of the body that holds it, so that
    # row's key is the one every check below reads the receipt against.
    stored = HELD_LAYERS[key][0] if key in HELD_LAYERS else key
    entry = sibling
    if sibling is None and (private_format or not listing):
        registry_key = receipt["key"] if listing else stored
        entry = next((row for row in load_registry() if row.key == registry_key), None)
    if private_format and entry is None:
        raise ValueError("producer_receipt_registry_entry_missing")
    if entry is not None:
        if private_format and (field := receipt_licence_disagreement(entry, receipt)):
            raise ValueError(f"producer_receipt_{field}_invalid")
        if sibling is None and not listing:
            try:
                receipt = relabel_receipt(entry, receipt)
            except ReceiptRelabelError:
                # Preserve the producer's existing validation and refusal reasons.
                pass
    refusal = _receipt_reason(receipt, sibling.key if sibling is not None else stored)
    if refusal is not None:
        raise ValueError(refusal)
    if receipt["sha256"] != hashlib.sha256(body).hexdigest():
        raise ValueError("producer_receipt_body_hash_mismatch")
    if key in HELD_LAYERS:
        receipt, _ = _held_receipt(key, receipt, _decode(body).get("layers"))
    url = approve_url(receipt["fetch_url"])
    if (
        not url.host
        or url.reason not in {"", "host_refused"}
        or any(ord(character) <= 32 for character in receipt["fetch_url"])
    ):
        raise ValueError("producer_receipt_url_invalid")
    try:
        retrieved = utc(receipt["retrieved_utc"]).date().isoformat()
    except ValueError as error:
        raise ValueError(reason(error, "producer_receipt_date_invalid")) from None
    words, read_on = _terms_pair(receipt)
    address = _holder_address(key, receipt, body) or receipt["fetch_url"]
    row = dict(
        source_id=key,
        kind="reviewed_config"
        if receipt["kind"] == "reviewed_config"
        else "public_document"
        if receipt["kind"] in {"public_document", "public_page", "terms_page"}
        else "public_dataset",
        title=receipt["title_en"],
        publisher=receipt["publisher"],
        url=address,
        licence=released_licence_id(receipt),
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


def _held_receipt(
    key: str, receipt: dict[str, Any], layers: Any
) -> tuple[dict[str, Any], str]:
    """The source row of a held layer, from the verified receipt of its body.

    The body's hash already matched this receipt: one body holds both layers,
    so that hash, the retrieval day, the licence and the terms are true of both
    source rows. Only the title and the address are the held row's own. The
    second value is the registry address of the row that holds the body, which
    the same check has just compared with the receipt and that row's layer.
    """
    try:
        entry, holder = held_layer_rows(key, load_registry())
        if not isinstance(layers, list) or not all(
            isinstance(layer, dict) for layer in layers
        ):
            raise ValueError("producer_schema_refused")
        return held_layer_receipt(entry, holder, receipt, layers), holder.url
    except RegistryError:
        raise ValueError("producer_chain_incomplete") from None


def _holder_address(key: str, receipt: dict[str, Any], body: bytes) -> str | None:
    """The address the row of a holder shows, or None for the ordinary way.

    The collector reads the held layer last and keeps the last address, so the
    receipt of a body that holds it names a query of the held layer's service.
    The receipt keeps that address of the fetch. The source row of the holder
    shows the holder's own registry address instead, and only after the check
    that binds the held layer has passed. Every other source, and a holder
    whose body holds no such layer, shows the address of its fetch.
    """
    for held, (holder, path) in sorted(HELD_LAYERS.items()):
        if holder != key:
            continue
        try:
            layers = _decode(body).get("layers")
        except ValueError:
            return None
        if isinstance(layers, list) and any(
            isinstance(layer, dict) and layer.get("service_path") == path
            for layer in layers
        ):
            return _held_receipt(held, receipt, layers)[1]
    return None


def _held_references(
    sources: dict[str, Any], receipts: dict[str, Any], chains: list[dict[str, Any]]
) -> None:
    """Refuse a held layer whose reference is not its holder's in every part.

    One held body has one receipt. Each source is checked by itself first; a
    second receipt of the same body passes that with another reading of the
    terms. So the two references are compared whole: format, path and hash of
    the receipt, path and hash of the body. A held layer without its holder
    is refused as well. Even identical references can name a different
    receipt, so check both sources against every phase that records them.
    """
    for key, (holder, _path) in HELD_LAYERS.items():
        if key not in sources:
            continue
        if sources.get(holder) != sources[key]:
            raise ValueError("producer_chain_incomplete")
        for member in (key, holder):
            terms = _terms_pair(receipts[member])
            records = [chain[member] for chain in chains if member in chain]
            if not records or any(_terms_pair(record) != terms for record in records):
                raise ValueError("producer_chain_incomplete")


def _receipt_reason(receipt: dict[str, Any], key: str) -> str | None:
    """Name the missing field without ever copying its supplied value."""
    for field, code in (
        ("source_id", "producer_receipt_source_id_invalid"),
        ("publisher", "producer_receipt_publisher_invalid"),
        ("licence_id", "producer_receipt_licence_id_invalid"),
        ("retrieved_utc", "producer_receipt_retrieved_utc_invalid"),
        ("sha256", "producer_receipt_sha256_invalid"),
        ("fetch_url", "producer_receipt_fetch_url_invalid"),
        ("title_en", "producer_receipt_title_en_invalid"),
        ("key", "producer_receipt_key_invalid"),
    ):
        if not isinstance(receipt.get(field), str) or not receipt[field].strip():
            return code
    if receipt["key"] not in {key, key + "/listing"}:
        # R1 (L-1985): a listing-based source's chain row is its listing receipt.
        return "producer_receipt_key_mismatch"
    if receipt.get("switched_off", False) is not False:
        return "producer_receipt_switched_off"
    if not isinstance(receipt.get("licence_basis"), str):
        return "producer_receipt_licence_basis_invalid"
    return None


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
    except ValueError as error:
        raise ValueError(reason(error, "producer_schema_refused")) from None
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
        except InvalidOperation as error:
            raise ValueError(reason(error, "producer_schema_refused")) from None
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
        except (ValueError, TypeError) as error:
            raise ValueError(reason(error, "producer_schema_refused")) from None
    elif logical == "geometry":
        try:
            decode(value, column)
        except (ValueError, TypeError) as error:
            raise ValueError(reason(error, "producer_schema_refused")) from None
    return value


def dated_event_transform(data: dict[str, Any]) -> str:
    """Require the dated-event method and writer, then name that transform."""
    if (
        data.get("dated_event_method") != _DATED_EVENT_METHOD
        or data.get("dated_event_writer") != _DATED_EVENT_WRITER
    ):
        raise ValueError("producer_chain_incomplete")
    return _DATED_EVENT_TRANSFORM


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


def _accident_selected(cache: Path) -> bool:
    try:
        return reviewed_selections(cache).get("accident") is not None
    except SnapshotError:
        # A refused choice file is never "no accident copy": every caller ends.
        raise SnapshotError("snapshot_selection_invalid") from None


def _effective_phases(cache: Path, phases: tuple[str, ...]) -> tuple[str, ...]:
    if not _accident_selected(cache):
        return tuple(phases)
    if not isinstance(phases, _AutomaticPhases) and _ACCIDENT_PHASE not in phases:
        raise ValueError("phase_owner_missing")
    if _ACCIDENT_PHASE in phases:
        return tuple(phases)
    return (*phases, _ACCIDENT_PHASE)


class _GraphSourceError(ValueError):
    """Name only known graph tags and retain the closed command diagnostic."""

    def __init__(self, tag: str, *, ambiguous: bool) -> None:
        from eii_custodian.publicdata.review.activity import FEED_KEYS

        name = tag if tag in (*FEED_KEYS, "cls_isic4", "places_ovt") else "source"
        self.reason = "lineage_ambiguous" if ambiguous else "source_link_missing"
        detail = "ambiguous" if ambiguous else "unresolved"
        super().__init__(f"producer_graph_{name}_{detail}")


def _graph_keys(rows: list[dict[str, Any]], chain: dict[str, Any]) -> list[str]:
    """Resolve this file's tags before the row reader can prefer an exact key."""
    tags: set[str] = set()
    for row in rows:
        tag = row.get("source_id")
        if not isinstance(tag, str) or not tag.strip():
            raise ValueError("lineage_inputs_incomplete")
        tags.add(tag)

    keys: set[str] = set()
    for tag in sorted(tags):
        matches = {
            key
            for key, link in chain.items()
            if key == tag or (key != "places_ovt" and link.get("source_id") == tag)
        }
        if tag == "places_ovt":
            # The listing and part share an id. Only the pub_place part supplied rows.
            part = _PRIMARY_SOURCE["pub_place"]
            if SOURCE_COMPONENTS.get(tag) != frozenset({part}):
                raise ValueError("source_link_mismatch")
            matches.intersection_update({part})
        if not matches:
            raise _GraphSourceError(tag, ambiguous=False)
        if len(matches) > 1:
            raise _GraphSourceError(tag, ambiguous=True)
        keys.update(matches)
    return sorted(keys)


def _bind_graph_sources(data: dict[str, Any]) -> None:
    """Fill absent bindings in memory and check both forms of declaration."""
    bindings = data.setdefault("table_sources", {})
    for table, rows in data["tables"].items():
        keys = _graph_keys(rows, data.get("source_chain", {}))
        direct = bindings.setdefault(table, keys)
        if not isinstance(direct, list) or sorted(direct) != keys:
            raise ValueError("lineage_table_mismatch")
        if "source_tables" in data:
            inverse = data["source_tables"]
            if (
                any(not isinstance(names, list) for names in inverse.values())
                or sorted(key for key, names in inverse.items() if table in names)
                != keys
            ):
                raise ValueError("lineage_table_mismatch")


def _bind_place_review(cache: Path, data: dict[str, Any], *, draft: bool) -> None:
    """Complete only the original Overture frame, without changing its file."""
    table = place_review.VERIFICATION_TABLE
    key = place_review.PLACE_REVIEW_KEY
    chain = data.get("source_chain", {})
    bindings = data.get("table_sources")
    keys = bindings.get(table) if isinstance(bindings, dict) else None
    inverse = data.get("source_tables", {})
    held = isinstance(chain, dict) and key not in chain
    expected = ["places_ovt", _PRIMARY_SOURCE["pub_place"]]
    if not held:
        expected.append(key)
    if (
        not isinstance(chain, dict)
        or not isinstance(keys, list)
        or not all(isinstance(item, str) for item in keys)
        or sorted(keys) != expected
        or any(item not in chain for item in keys)
        or (
            not held
            and chain[key] != place_review.source_link(place_review.PLACE_REVIEW)
        )
        or (
            "source_tables" in data
            and (
                not isinstance(inverse, dict)
                or (held and key in inverse)
                or any(not isinstance(names, list) for names in inverse.values())
                or sorted(
                    k for k, names in inverse.items() for name in names if name == table
                )
                != expected
            )
        )
    ):
        raise ValueError("producer_chain_incomplete")
    rows = data["tables"][table]
    body = place_review.place_review_body(rows)
    if held:
        if draft:
            # Only the listing's new inputs may be absent on a pre-fix draft.
            place_review.stage_place_review(cache, body)
        place_review.bind_place_review(data)
    # The other keys establish place membership only. An explicit row key
    # must also resolve to the one reviewed source of the check.
    for row in rows:
        row["source_id"] = _source_key(row.get("source_key") or key, [key], chain)


def _bind_place_context(
    cache: Path, data: dict[str, Any], files: dict[str, str]
) -> None:
    """Only the places report bound by the frame can supply the walk method."""
    path = "places_s2_t06/build_report.json"
    recorded = data.get("files")
    digest = recorded.get(path) if isinstance(recorded, dict) else None
    body = _bound(cache, {"path": path, "sha256": digest}, files)
    transform = _decode(body).get("display_context_transform")
    if transform != DISPLAY_CONTEXT_TRANSFORM:
        raise ValueError("producer_chain_incomplete")
    data["display_context_transform"] = transform


def _phase(
    cache: Path,
    name: str,
    files: dict[str, str],
    deferred: dict[str, tuple[str, int]] | None = None,
) -> dict[str, Any] | None:
    """The phase record ``name`` and its tables, or None if it was not written.

    The record is read in bounded memory. With ``deferred`` (the producer), the
    rows of its deferred tables (D29) are decoded, counted there and dropped;
    without it (the spec draft) every table is kept."""
    relative = "assembly/" + name + ".json"
    _path(cache, relative)
    try:
        with (
            pinned.root(cache, "producer_path_refused") as root,
            pinned.target(root, relative, create=False) as leaf,
            pinned.stream(leaf) as stream,
        ):
            if stream is None:
                if name == _ACCIDENT_PHASE and _accident_selected(cache):
                    raise ValueError("phase_output_missing")
                return None
            data, digest, dropped = phase_stream.read(
                stream,
                frozenset() if deferred is None else _DEFERRED.get(name, frozenset()),
            )
    except FileNotFoundError:
        if name == _ACCIDENT_PHASE and _accident_selected(cache):
            raise ValueError("phase_output_missing") from None
        return None
    except OSError as error:
        if error.errno in (errno.ELOOP, errno.ENOTDIR):
            raise ValueError("producer_path_refused") from None
        raise ValueError("producer_receipt_missing") from None
    files[relative] = digest
    recorded_tables = data.get("tables")
    if isinstance(recorded_tables, dict) and "pub_place" in recorded_tables:
        if name != "frame":
            raise ValueError("producer_schema_refused")
        _bind_place_context(cache, data, files)
    if name == _ACCIDENT_PHASE and _accident_selected(cache):
        rows = data.get("tables", {}).get(_ACCIDENT_TABLE)
        if rows is None:
            raise ValueError("phase_table_missing")
        if not rows:
            raise ValueError("phase_table_empty")
    for table, count in dropped.items():
        deferred[table] = (name, count)  # type: ignore[index]
    if name == "artefacts":
        from eii_custodian.release.artefacts import recorded

        recorded(data)
    if name == "spine_graph":
        from eii_custodian.publicdata.review.cache_fixture import read_parquet

        tables = {}
        for table in ("graph_node", "graph_edge"):
            relative = "assembly/graph/" + table + ".parquet"
            body = _required(cache, relative)
            files[relative] = hashlib.sha256(body).hexdigest()
            tables[table] = list(read_parquet(body))
        data["tables"] = tables
        _bind_graph_sources(data)
    phase_tables = data.get("tables")
    if isinstance(phase_tables, dict):
        if name == "frame" and place_review.VERIFICATION_TABLE in phase_tables:
            _bind_place_review(cache, data, draft=deferred is None)
        data["tables"] = {
            name: rows
            for name, rows in phase_tables.items()
            if name not in {FACT_LINEAGE, SOURCE_REGISTRY}
        }
    return data


def _round_at_write(value: Any, column: ColumnSpec) -> Any:
    """Round one deferred decimal half to even at its column's scale (D23).

    A value that is not a finite decimal lexeme is returned unchanged, so
    ``_value`` refuses it by its own closed reason.
    """
    logical = column.logical_type
    if not logical.startswith("decimal(") or type(value) not in (str, int, Decimal):
        return value
    try:
        number = Decimal(value)
    except InvalidOperation:
        return value
    if not number.is_finite():
        return value
    scale = int(logical[8:-1].split(",")[1])
    return str(number.quantize(Decimal(1).scaleb(-scale), rounding=ROUND_HALF_EVEN))


def _class(value: Any) -> Any:
    """Read a stored class name in any letter case (the frame stores "Public")."""
    return value.lower() if isinstance(value, str) else value


def _source_key(tag: Any, keys: list[str], receipts: dict[str, Any]) -> str:
    if isinstance(tag, str):
        tag = _LAYER_SOURCE.get(tag, tag)
    if tag in keys:
        # A tag that is itself one of the table's keys names that key, even when
        # the building parts share its source id (R1 real data).
        return str(tag)
    matches = (
        [key for key in keys if tag in {key, receipts[key]["source_id"]}]
        if tag
        else keys
    )
    if len(matches) != 1:
        raise ValueError("producer_chain_incomplete")
    return matches[0]


def _size_lineage(receipt: dict[str, Any], version: str) -> dict[str, str]:
    """The series rows appended after the ordinary additions lineage pass."""
    entry = next((item for item in load_registry() if item.key == "sec_hr_size"), None)
    if entry is None:
        raise ValueError("producer_chain_incomplete")
    return dict(
        publisher=entry.publisher,
        licence_id=entry.licence_id,
        licence_basis=entry.licence_basis,
        retrieved_utc=receipt["retrieved_utc"],
        sha256=receipt["sha256"],
        method="eii_custodian.publicdata.series.establishment."
        "sec_hr_size_establishment_rows@" + version,
    )


def _recorded_artefacts(phases: dict[str, Any]) -> dict[str, str]:
    """Map each path of the ``artefacts`` phase record to its placed hash."""
    if "artefacts" not in phases:
        return {}
    from eii_custodian.release.artefacts import recorded

    return {item["path"]: item["sha256"] for item in recorded(phases["artefacts"])}


def _routing_chain(
    phases: dict[str, Any], artefacts: list[Any], receipts: dict[str, Any]
) -> None:
    """Bind the routing file to its build method and authenticated OSM receipt."""
    from eii_custodian.publicdata.places.area_files import ENGINE_PIN, ROAD_KEY

    routing = [ref for ref in artefacts if ref["path"] == "artefacts/routing/tiles.tar"]
    if not routing:
        return
    data = phases.get("routing", {})
    link = data.get("source_chain", {}).get(ROAD_KEY, {})
    if (
        data.get("method") != "public-assembly.routing"
        or data.get("method_version") != "1"
        or data.get("engine_version") != ENGINE_PIN
        or routing != [data.get("artefact")]
        or ROAD_KEY not in receipts
        or any(link.get(field) != receipts[ROAD_KEY][field] for field in _SOURCE_FIELDS)
    ):
        raise ValueError("producer_chain_incomplete")


def _candidate(cache: Path, fc_register_sha256: str | None) -> dict[str, Any]:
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
    release_input(_read(cache, "assembly/final_audit.json", files))
    if not isinstance(spec["sources"], dict) or not spec["sources"]:
        raise ValueError("producer_chain_incomplete")
    registry, receipts = {}, {}
    for key, ref in sorted(spec["sources"].items()):
        registry[key], receipts[key] = _source(cache, key, ref, files)
    phases = {}
    deferred: dict[str, tuple[str, int]] = {}
    for phase in _effective_phases(cache, PHASES):
        data = _phase(cache, phase, files, deferred)
        if data is not None:
            phases[phase] = data
    chains = [data.get("source_chain", {}) for data in phases.values()]
    _held_references(spec["sources"], receipts, chains)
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
    for name, (phase, _count) in deferred.items():
        if name in owners:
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
            or data.get("method_version") != ("2" if phase == _ACCIDENT_PHASE else "1")
            or not isinstance(keys, list)
            or not keys
            or len(set(keys)) != len(keys)
            or any(key not in receipts for key in keys)
        ):
            raise ValueError("producer_chain_incomplete")
        for key in keys:
            link = data.get("source_chain", {}).get(key, {})
            # A citation parent's metadata digest and retrieval describe no
            # body. Its logical identity binds to the verified sibling above.
            fields = (
                ("source_id", "fetch_url")
                if key in CITATION_PARENTS
                else _SOURCE_FIELDS
            )
            if any(
                link.get(field)
                != (
                    released_licence_id(receipts[key])
                    if field == "licence_id"
                    else receipts[key][field]
                )
                for field in fields
            ):
                raise ValueError("producer_chain_incomplete")
        bindings = data.get("table_sources", {})
        if name not in bindings and not any(
            name in names for names in data.get("source_tables", {}).values()
        ):
            raise ValueError("producer_chain_incomplete")
        if name in bindings and set(bindings[name]) != set(keys):
            raise ValueError("producer_chain_incomplete")
        if "source_tables" in data:
            declared = {
                key for key, names in data["source_tables"].items() if name in names
            }
            if declared != set(keys):
                raise ValueError("producer_chain_incomplete")
        columns = _columns(item["columns"])
        if (
            name == "pub_place"
            and ColumnSpec("display_context", "string", True) not in columns
        ):
            raise ValueError("producer_schema_refused")
        if name in deferred:
            used.add(name)
            continue
        if catalogue.manifest_class == "public" and not any(
            column.name == "source_id" for column in columns
        ):
            columns += (ColumnSpec("source_id", "string", False),)
        original = data.get("tables", {}).get(name)
        if not isinstance(original, list):
            raise ValueError("producer_schema_refused")
        # The phase record's own row tags (series_stage, register_tables): one
        # non-empty string per stored row, or none at all, as the draw reads them.
        tagged = data.get("row_sources", {})
        if not isinstance(tagged, dict):
            raise ValueError("producer_chain_incomplete")
        stored = tagged.get(name)
        if stored is not None and (
            not isinstance(stored, list)
            or len(stored) != len(original)
            or not all(isinstance(tag, str) and tag for tag in stored)
        ):
            raise ValueError("producer_chain_incomplete")
        size_lineage = None
        rounded = _ROUND_AT_WRITE.get(name, frozenset())
        rows = []
        for index, original_row in enumerate(original):
            row = dict(original_row)
            for column in columns:
                if column.name in rounded and column.name in row:
                    row[column.name] = _round_at_write(row[column.name], column)
            for key in _STORED_ONLY - {column.name for column in columns}:
                if key in row:
                    value = row[key]
                    if not isinstance(value, list) or not all(
                        isinstance(item, str) for item in value
                    ):
                        raise ValueError("producer_schema_refused")
                    del row[key]
            for key in _STORED_MAPS - {column.name for column in columns}:
                if key in row:
                    if row[key] is not None and not isinstance(row[key], dict):
                        raise ValueError("producer_schema_refused")
                    del row[key]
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
            if _class(row.get("provenance", "public")) not in allowed or any(
                _class(row.get(field, "public")) != "public"
                for field in ("origin", "input_class")
            ):
                raise ValueError("producer_non_public")
            if any(column.name == "source_id" for column in columns):
                tag = row.get("source_key") or row.get("source_id")
                if not tag and stored is not None:
                    tag = stored[index]
                if not tag and name in _PRIMARY_SOURCE:
                    tag = _PRIMARY_SOURCE[name]
                row["source_id"] = _source_key(tag, keys, receipts)
                if name == _HEALTH_TABLE and row["source_id"] != health_source(
                    row.get("feature_kind")
                ):
                    # A centre names the centres and an area names the areas:
                    # being one of the table's keys is not enough.
                    raise ValueError("producer_chain_incomplete")
                if (
                    phase == "additions"
                    and name == "pub_establishment_size"
                    and row.get("source_key") == row["source_id"] == "sec_hr_size"
                ):
                    from eii_custodian.publicdata.additions.common import (
                        AdditionError,
                        require_lineage,
                    )

                    if size_lineage is None:
                        size_lineage = _size_lineage(
                            receipts[tag], data["method_version"]
                        )
                    # Only the unadorned series rows qualify. Partial chains
                    # still fail the exact column check below.
                    if size_lineage.keys().isdisjoint(row):
                        row.update(size_lineage)
                        try:
                            require_lineage(row)
                        except AdditionError as error:
                            raise ValueError(reason(error)) from None
            if "source_ids" in row:
                if not isinstance(row["source_ids"], str) or not row["source_ids"]:
                    raise ValueError("producer_chain_incomplete")
                for tag in row["source_ids"].split(";"):
                    _source_key(tag, keys, receipts)
            if set(row) != {column.name for column in columns}:
                raise ValueError("producer_schema_refused")
            if name == "pub_place" and row["display_context"] not in (
                None,
                "absorbed",
                "showcase",
                "outside",
            ):
                raise ValueError("producer_schema_refused")
            rows.append(
                {column.name: _value(row[column.name], column) for column in columns}
            )
        tables.append(_table(name, columns, rows))
        if name == _DATED_EVENT_TABLE:
            transform = dated_event_transform(data)
        elif name == "pub_place":
            transform = data["display_context_transform"]
        elif phase == _ACCIDENT_PHASE:
            transform = (
                "eii_custodian.publicdata.accident_producer.build_accident_zones@2"
            )
        else:
            transform = (
                "eii_custodian.publicdata.assembly_adapters.Production."
                + phase
                + "@"
                + data["method_version"]
            )
        lineage.extend(_lineage(name, sorted(keys), transform))
        used.add(name)
    # An omitted phase table cannot disappear merely by omitting its spec entry.
    actual = {name for data in phases.values() for name in data.get("tables", {})}
    actual |= set(deferred)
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
        written = TableWrite(table["name"], columns, decoded_rows)
        _refuse_table(written)
        refuse_cancelled_faults(written)
        refuse_key_faults(written)
        held.append(ChainTable(table["name"], decoded_rows))
    require_public_chain(sources, held)
    artefacts = spec["artefacts"]
    if not isinstance(artefacts, list):
        raise ValueError("producer_schema_refused")
    recorded = _recorded_artefacts(phases)
    _routing_chain(phases, artefacts, receipts)
    for ref in artefacts:
        if not ref["path"].startswith("artefacts/"):
            raise ValueError("producer_path_refused")
        # Decision 0096: the spec copies the placed record; never a typed hash.
        if recorded.get(ref["path"], ref["sha256"]) != ref["sha256"]:
            raise ValueError("producer_hash_mismatch")
        _bound(cache, ref, files)
    if sorted(ref["path"] for ref in artefacts) != sorted(recorded):
        raise ValueError("producer_chain_incomplete")
    candidate = dict(
        version=1,
        scalars=scalars,
        sources=sources,
        tables=sorted(tables, key=lambda table: table["name"]),
        artefacts=sorted(artefacts, key=lambda ref: ref["path"]),
        files=files,
    )
    if fc_register_sha256 is not None:
        # Computed by the lead's release build from the file's bytes (L-1509).
        if type(fc_register_sha256) is not str or not _HASH.fullmatch(
            fc_register_sha256
        ):
            raise ValueError("producer_schema_refused")
        candidate["listed_inputs"] = [
            dict(name="fc_register", sha256=fc_register_sha256)
        ]
    return candidate


def _write(cache: Path, name: str, value: object, exists: str | None = None) -> None:
    """Publish one output through the pinned descriptors of ``pinned``; with an
    ``exists`` reason, never replace a leaf and refuse an existing one so."""
    _path(cache, name)
    try:
        with (
            pinned.root(cache, "producer_path_refused") as root,
            pinned.target(root, name) as leaf,
            pinned.publish(leaf, replace=exists is None) as stream,
        ):
            for chunk in canonical_json_chunks(value):
                stream.write(chunk)
    except FileExistsError:
        raise ValueError(exists or "producer_path_refused") from None
    except OSError:
        raise ValueError("producer_path_refused") from None


def prepare(cache: Path, *, fc_register_sha256: str | None = None) -> dict[str, Any]:
    """Write the deterministic candidate for independent review, never approval.

    ``fc_register_sha256`` is the hash the release build computed from the
    register file's bytes; the spec never supplies one.
    """
    try:
        document = _candidate(cache, fc_register_sha256)
    except (
        SourceChainRefusal,
        WriterRefusal,
        KeyError,
        TypeError,
        AttributeError,
    ) as error:
        raise ValueError(reason(error)) from None
    _write(cache, "assembly/release_candidate.json", document)
    return document


def produce(cache: Path, *, fc_register_sha256: str | None = None) -> dict[str, Any]:
    """Materialise only the exact independently approved candidate and review."""
    document = prepare(cache, fc_register_sha256=fc_register_sha256)
    approval = _path(cache, APPROVAL)
    if not approval.exists() and not approval.is_symlink():
        raise ValueError("candidate_written_approval_missing")
    review = _read(cache, APPROVAL, {})
    digest = hashlib.sha256()
    for chunk in canonical_json_chunks(document):
        digest.update(chunk)
    refusal = approval_reason(
        review,
        document["scalars"]["code_version"],
        digest.hexdigest(),
    )
    if refusal is not None:
        raise ValueError(refusal)
    _write(cache, "assembly/release.json", document)
    del document
    _write(cache, "assembly/release_review.json", review)
    return read_assembly(cache)
