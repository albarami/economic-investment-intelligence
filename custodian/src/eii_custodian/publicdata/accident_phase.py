"""The one required child of final audit. Imported after the last fetch proof."""

from __future__ import annotations

import json
from collections.abc import Callable
from copy import deepcopy
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

from eii_core.manifest import (
    CatalogueTable,
    ColumnSpec,
    by_name,
    canonical_json,
    schema_document,
)

from . import accident_producer as producer
from . import accident_start as start
from . import completeness
from .accident_producer import PHASE, PHASE_RECORD, TABLE_NAME, build_accident_zones
from .accidents import (
    AccidentReview,
    _year,
    accident_zone_rows,
    split_zone_missing,
    zone_missing_report,
)
from .assembly import AssemblyError
from .assembly_inventory import INVENTORY
from .assembly_io import bound_files, local, read_object, record_encoder
from .fetch import partitions
from .fetch.bounded import file_hash
from .fetch.fingerprint import closed_encode
from .fetch.private_use import released_licence_id
from .fetch.receipts import sha256_hex
from .fetch.registry import Entry, load_registry, registry_path
from .fetch.snapshots import read_snapshot, reviewed_selections
from .stage import SECTION_10_IDS

if TYPE_CHECKING:
    from .assembly_adapters import Production

_KEY = "accident"
_INTAKE = "assembly/intake_evidence.json"
_FETCH = "assembly/fetch_archive.json"
_SELECTIONS = "assembly/reviewed_selections.json"
_FRAME = "assembly/frame.json"
_PINS = "snapshot_pins.json"


@dataclass(frozen=True)
class Phase:
    version: str
    parent: str
    order: str
    name: str
    required: bool
    key: str
    source_id: str
    kind: str
    source_keys: tuple[str, ...]
    dispatch: Callable[[Production], dict[str, str]]
    method: str
    method_version: str
    output: str
    derived_release_tables: tuple[str, ...]
    inputs: tuple[str, ...]
    schema: tuple[ColumnSpec, ...]

    def descriptor(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "dispatch": self.dispatch.__module__ + "." + self.dispatch.__name__,
            "schema": schema_document(self.schema),
        }


POST_FETCH_PHASES = (
    Phase(
        version="v1",
        parent="final_audit",
        order="after_regression_before_commit",
        name=PHASE,
        required=True,
        key=_KEY,
        source_id=_KEY,
        kind="portal_dataset",
        source_keys=(_KEY,),
        dispatch=build_accident_zones,
        method="public-assembly.accident_zones",
        method_version="2",
        output=PHASE_RECORD,
        derived_release_tables=(TABLE_NAME,),
        inputs=(
            _PINS,
            "selected_index",
            "selected_receipt",
            "selected_body",
            "requests",
            "accident_spans",
            _INTAKE,
            _FETCH,
            _SELECTIONS,
            _FRAME,
            "zone",
            producer.REVIEW_NAME,
        ),
        schema=(
            ColumnSpec("source_zone", "string", False),
            ColumnSpec("period", "string", False),
            ColumnSpec("zone_code", "string", True),
            ColumnSpec("accident_count", "int", True),
            ColumnSpec("coverage_key", "string", False),
            ColumnSpec("as_of", "date", False),
            ColumnSpec("source_id", "string", False),
        ),
    ),
)

# Independent canonical v2 contract, including order, inputs and schema.
_DESCRIPTOR = "3c877b5aa73edc3f2ddb5ddc1fcaa211386c3c87f067d094878405628291b4d4"


def _digest(value: object) -> str:
    return sha256_hex(canonical_json(value).encode())


def declaration() -> Phase:
    plan = globals().get("POST_FETCH_PHASES")
    if (
        type(plan) is not tuple
        or len(plan) != 1
        or type(plan[0]) is not Phase
        or plan[0].dispatch is not producer.build_accident_zones
        or _digest(plan[0].descriptor()) != _DESCRIPTOR
        or any(plan[0].output in item.outputs for item in INVENTORY)
    ):
        raise AssemblyError("phase_manifest_invalid")
    return plan[0]


def _check_consumers(build: Production, draw: tuple[str, ...]) -> None:
    from eii_custodian.release import producer as release
    from eii_custodian.release import spec_draft

    if by_name(TABLE_NAME) != CatalogueTable(
        TABLE_NAME,
        "Public",
        "source zone x source year",
        ("source_zone", "period"),
        "publicdata",
        "public",
    ):
        raise AssemblyError("phase_catalogue_invalid")
    if draw.count(PHASE) != 1:
        raise AssemblyError("phase_draw_missing")
    for reader in (release, spec_draft):
        phases = reader._effective_phases(build.cache, reader.PHASES)
        if phases.count(PHASE) != 1:
            raise AssemblyError("phase_release_missing")


def _source(entries: tuple[Entry, ...]) -> Entry:
    rows = [e for e in entries if _KEY in (e.key, e.source_id)]
    if (
        len(rows) != 1
        or rows[0].kind != "portal_dataset"
        or rows[0].release_tables
        or rows[0].skip_reason
        or any(TABLE_NAME in e.release_tables for e in entries)
        or rows != [e for e in load_registry() if e.key == _KEY]
    ):
        raise AssemblyError("phase_source_invalid")
    return rows[0]


def validate_pages(
    entry: Entry, side: dict[str, Any], body: bytes, spans: dict[int, tuple[int, int]]
) -> tuple[list[object], list[str]]:
    """Replay the input-only checks. Never invoke the completed-run consumer."""
    requests = start._requests(side.get("requests"))
    pages = requests[2:]
    years = start._years(pages, spans)
    start._page_checks(pages, years, spans)
    start._counts(requests, body)
    rows = producer._records(body)
    if type(side.get("row_count")) is not int or side["row_count"] != len(rows):
        raise AssemblyError("accident_partition_count")
    base = entry.url.removesuffix("/exports/json")
    query = urlencode(
        {"select": "count(*) as n", "group_by": "year(accident_year)", "limit": "50"}
    )
    if (
        requests[0]["url"] != base
        or requests[1]["url"] != base + "/records?" + query
        or any(
            type(r["bytes"]) is not int
            or r["bytes"] <= 0
            or not isinstance(r["sha256"], str)
            or producer._HEX.fullmatch(r["sha256"]) is None
            for r in requests[:2]
        )
        or any(page["url"].partition("?")[0] != entry.url for page in pages)
    ):
        raise AssemblyError("accident_receipt_invalid")
    offset = 0
    for page, year in zip(pages, years, strict=True):
        end = offset + page["row_count"]
        for i in range(offset, end):
            row = rows[i]
            if not isinstance(row, dict) or _year(row.get("accident_year")) != str(
                year
            ):
                raise AssemblyError("accident_partition_year")
        offset = end
    return rows, [str(year) for year in sorted(years)]


def _dependencies(build: Production, spans: dict[int, tuple[int, int]]) -> None:
    intake = local(build.cache, _INTAKE)
    if (
        build.fetched is None
        or build.fetched.failure is not None
        or _KEY in build.fetched.unavailable
        or build.intake_refusal
        or not {_FETCH, _SELECTIONS, _FRAME} <= build.files.keys()
        or read_object(build.cache, _FETCH).get("method")
        != "public-assembly.fetch_archive"
        or not intake.is_file()
        or read_object(build.cache, _INTAKE).get(_KEY)
        != {"state": "accepted", "spans": {str(k): list(v) for k, v in spans.items()}}
        or _FRAME not in build.held_phases
        or build.held_phases[_FRAME].sha256 != build.files[_FRAME]
        or build.held_phases[_FRAME].verify()["tables"].get("zone")
        != build.tables.get("zone")
    ):
        raise AssemblyError("phase_dependency_missing")


def _inputs(build: Production, identity: str) -> dict[str, Any]:
    """Bind actual inputs, including the absence of an optional review."""
    review = local(build.review, producer.REVIEW_NAME)
    files = {
        "pins": _PINS,
        "intake": _INTAKE,
        "fetch": _FETCH,
        "selections": _SELECTIONS,
        "frame": _FRAME,
        "index": f"accident/index/{identity}.json",
    }
    return {
        **{
            key + "_sha256": file_hash(local(build.cache, f))
            for key, f in files.items()
        },
        "review_sha256": file_hash(review) if review.exists() else None,
        "registry_sha256": file_hash(registry_path()),
        "phase_sha256": file_hash(Path(__file__)),
        "producer_sha256": file_hash(Path(producer.__file__)),
        "spans_sha256": _digest(
            {str(k): v for k, v in partitions.load_partition_spans().items()}
        ),
    }


@dataclass
class Pending:
    phase: Phase
    inputs: dict[str, Any]
    years: list[str]
    rows: list[dict[str, object]]
    zone_missing: dict[str, dict[str, int]]
    invoked: bool = False


def preflight(build: Production, phase: Phase, draw: tuple[str, ...]) -> Pending:
    entry = _source(build.entries)
    spans = partitions.load_partition_spans()
    _dependencies(build, spans)
    bound_files(build.cache, {k: build.files[k] for k in (_FETCH, _FRAME, _SELECTIONS)})
    identity = reviewed_selections(build.cache).get(_KEY)
    if identity is None:
        raise AssemblyError("accident_selection_missing")
    _check_consumers(build, draw)
    if local(build.cache, phase.output).exists() or phase.output in build.files:
        raise AssemblyError("phase_output_exists")
    snapshot = read_snapshot(local(build.cache, _KEY), identity)
    inputs = _inputs(build, identity)
    index = read_object(build.cache, f"accident/index/{identity}.json")
    side = snapshot.sidecar
    selections = read_object(build.cache, _SELECTIONS)
    if (
        build.selected.get(_KEY) != identity
        or selections.get("selected", {}).get(_KEY) != identity
        or selections.get("source_chain", {}).get(_KEY) != _chain({_KEY: side})[_KEY]
        or index.get("extension") != entry.extension
        or build.selection_reads.get(_KEY) != (identity, snapshot.sha256)
        or side.get("source_id") != _KEY
        or side.get("key") != _KEY
        or side.get("fetch_url") != entry.url
        or side.get("fetch_host") != entry.fetch_host
        or side.get("terms_words") != entry.terms_words
        or side.get("terms_read_on") != entry.terms_read_on
        or side.get("licence_basis") != entry.licence_basis
    ):
        raise AssemblyError("accident_binding_disagreement")
    records, years = validate_pages(entry, side, snapshot.body, spans)
    review = producer._review(
        local(build.review, producer.REVIEW_NAME), identity, snapshot.sha256
    )
    passed, missing = split_zone_missing(records, frozenset(dict(entry.columns)))
    rows = accident_zone_rows(
        passed,
        review if review is not None else AccidentReview(False, {}),
        producer._zone_codes(build.tables.get("zone")),
        frozenset(dict(entry.columns)),
        entry.source_id,
        producer._as_of(side["retrieved_utc"]),
    )
    zone_missing = zone_missing_report(records, passed, missing, years)
    inputs.update(
        entry_sha256=_digest(closed_encode(entry)),
        identity=identity,
        sha256=snapshot.sha256,
        receipt_sha256=file_hash(snapshot.receipt_path),
        retrieved_utc=side["retrieved_utc"],
        requests_sha256=_digest(side["requests"]),
    )
    return Pending(phase, inputs, years, rows, zone_missing)


def _validate_base(
    build: Production,
    frozen: dict[str, Any],
    checked: list[dict[str, str]],
    identity: str,
) -> None:
    own = [row for row in checked if row["id"] == _KEY]
    if own != [{"id": _KEY, "state": "in use", "reason": ""}]:
        reason = own[0]["reason"] if len(own) == 1 else ""
        known = {
            "source_completeness: output tables",
            "source_receipt_missing: field=release_tables",
        }
        raise AssemblyError(reason if reason in known else "phase_source_invalid")
    if (
        TABLE_NAME not in frozen["catalogue"]
        or TABLE_NAME in build.tables
        or TABLE_NAME in build.table_sources
        or PHASE_RECORD in build.held_phases
        or any(TABLE_NAME in names for names in frozen["outputs"].values())
        or frozen["outputs"].get(_KEY)
    ):
        raise AssemblyError("phase_owner_invalid")
    snapshot = read_snapshot(local(build.cache, _KEY), identity)
    if frozen["receipts"].get(_KEY) != snapshot.sidecar:
        raise AssemblyError("accident_binding_disagreement")


def _chain(receipts: dict[str, dict[str, Any]]) -> dict[str, Any]:
    fields = (
        "source_id",
        "publisher",
        "licence_basis",
        "retrieved_utc",
        "sha256",
        "fetch_url",
        "terms_words",
        "terms_read_on",
    )
    return {
        key: {
            **{field: side.get(field, "") for field in fields},
            "licence_id": released_licence_id(side, ""),
        }
        for key, side in receipts.items()
    }


def _verify_table(
    build: Production,
    pending: Pending,
    record: dict[str, Any],
    receipts: dict[str, dict[str, Any]],
) -> None:
    tables = record.get("tables")
    if not isinstance(tables, dict) or TABLE_NAME not in tables:
        raise AssemblyError("phase_table_missing")
    rows = tables.get(TABLE_NAME)
    if not rows:
        raise AssemblyError("phase_table_empty")
    if set(tables) != {TABLE_NAME} or record.get("table_sources") != {
        TABLE_NAME: [_KEY]
    }:
        raise AssemblyError("phase_owner_invalid")
    if (
        record.get("identity") != pending.inputs["identity"]
        or record.get("sha256") != pending.inputs["sha256"]
        or record.get("years") != pending.years
    ):
        raise AssemblyError("accident_binding_disagreement")
    if (
        record.get("state") != "built"
        or record.get("method") != pending.phase.method
        or record.get("method_version") != pending.phase.method_version
        or record.get("source_chain") != _chain(receipts)
        or rows != pending.rows
        or rows != build.tables.get(TABLE_NAME)
        or record_encoder().encode(rows) != record_encoder().encode(pending.rows)
        or record_encoder().encode(record.get("zone_missing"))
        != record_encoder().encode(pending.zone_missing)
        or record.get("zone_missing") != pending.zone_missing
        or set(record)
        != {
            "state",
            "method",
            "method_version",
            "source_chain",
            "table_sources",
            "tables",
            "identity",
            "sha256",
            "years",
            "zone_missing",
        }
    ):
        raise AssemblyError("phase_rows_disagree")


def _regression_files(build: Production) -> dict[str, str]:
    paths = (
        f"{folder}/{key}.json"
        for key in SECTION_10_IDS
        for folder in ("series/regression", "local_expectations")
    )
    return {
        name: file_hash(path)
        for name in paths
        if (path := local(build.cache, name)).is_file()
    }


def _outputs(build: Production) -> set[Path]:
    return set(local(build.cache, "assembly").rglob("*"))


def _verify_output(
    build: Production,
    result: dict[str, str],
    files: dict[str, str],
    outputs: set[Path],
) -> dict[str, Any]:
    path = local(build.cache, PHASE_RECORD)
    held = build.held_phases.get(PHASE_RECORD)
    if not result or not path.is_file() or held is None:
        raise AssemblyError("phase_output_missing")
    if (
        set(result) != {PHASE_RECORD}
        or result[PHASE_RECORD] != held.sha256
        or build.files != {**files, **result}
        or _outputs(build) != outputs | {path}
        or path.stat().st_nlink != 1
    ):
        raise AssemblyError("phase_output_set")
    bound_files(build.cache, build.files)
    return held.verify()


def dispatch(
    build: Production,
    pending: Pending,
    frozen: dict[str, Any],
    checked: list[dict[str, str]],
) -> dict[str, Any]:
    """Apply one additive change. Replay the base without filtering the final maps."""
    if pending.invoked:
        raise AssemblyError("phase_already_dispatched")
    pending.invoked = True
    inputs = pending.inputs
    identity = inputs["identity"]
    _validate_base(build, frozen, checked, identity)
    files = build.files.copy()
    data_files = build.data_files.copy()
    outputs = _outputs(build)
    regressions = _regression_files(build)
    selected = build.selected.copy()
    reads = build.selection_reads.copy()
    owners = deepcopy(build.table_sources)
    tables = set(build.tables)
    held = set(build.held_phases)
    result = pending.phase.dispatch(build)
    record = _verify_output(build, result, files, outputs)
    _verify_table(build, pending, record, frozen["receipts"])
    if (
        build.source_tables != {**frozen["outputs"], _KEY: [TABLE_NAME]}
        or build.table_sources != {**owners, TABLE_NAME: {_KEY}}
        or set(build.tables) != tables | {TABLE_NAME}
        or set(build.held_phases) != held | {PHASE_RECORD}
    ):
        raise AssemblyError("phase_owner_invalid")
    bound_files(build.cache.parent, data_files)
    snapshot = read_snapshot(local(build.cache, _KEY), identity)
    if (
        build.data_files != data_files
        or build.selected != selected
        or build.selection_reads != reads
        or build.receipts != frozen["receipts"]
        or file_hash(snapshot.receipt_path) != inputs["receipt_sha256"]
        or not _inputs(build, identity).items() <= inputs.items()
        or _regression_files(build) != regressions
        or completeness.check(**frozen) != checked
    ):
        raise AssemblyError("phase_evidence_changed")
    return {
        PHASE: {
            "executions": 1,
            "descriptor": pending.phase.descriptor(),
            "descriptor_sha256": _DESCRIPTOR,
            "inputs": inputs,
            "input_sha256": _digest(inputs),
            "base_outputs": frozen["outputs"],
            "base_receipts_sha256": sha256_hex(
                record_encoder().encode(frozen["receipts"]).encode()
            ),
            "output": PHASE_RECORD,
            "output_sha256": result[PHASE_RECORD],
            "identity": identity,
            "sha256": inputs["sha256"],
            "retrieved_utc": inputs["retrieved_utc"],
            "years": pending.years,
            "zone_missing": pending.zone_missing,
            "schema": schema_document(pending.phase.schema),
            "row_count": len(pending.rows),
            "rows_sha256": _digest(json.loads(record_encoder().encode(pending.rows))),
        }
    }
