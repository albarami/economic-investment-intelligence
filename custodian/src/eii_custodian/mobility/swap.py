"""Admit hourly movement sources into the shared aggregate finalizer (S4-T17).

Only closed mobility.v1 CSV-shaped aggregates are admitted. Imported expansion
and one-way splits are preserved; no panel draw or vehicle conversion occurs.
The source marker in the sidecar binds the complete inventory. Each CSV row
also carries the current mobility.v1 marker, checked before projection.
"""

import hashlib
import json
import re
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, fields, is_dataclass, replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

from eii_custodian.conformance.identifiers import (
    normalise,
    read_registration_numbers,
)
from eii_custodian.conformance.locate import repository_root
from eii_custodian.conformance.schema_check import (
    header_names,
    load_schema,
    row_errors,
)
from eii_custodian.mobility.cube import CubeResult
from eii_custodian.mobility.door import read_json
from eii_custodian.mobility.feed import (
    CONTRACT,
    MARKS,
    RELEASED,
    TABLES,
    _quantize,
    _row_factor,
    write_feed,
)
from eii_custodian.mobility.finalize import finalize_aggregates
from eii_custodian.mobility.inputs import CheckedInputs
from eii_custodian.mobility.models import (
    EXPANSION_QUANTUM,
    FEED_SEGMENTS,
    HOURS,
    AggregateSplits,
    BuildMetadata,
    FlowCount,
    HourlyAggregates,
    MobilityRefusal,
    PresenceCount,
    SourceChain,
    SplitCount,
)

GENERATOR_NAME = "mobility_cpu"
GENERATOR_VERSION = "1"
METHOD_VERSION = "1"
KEY_FIELDS = {
    "presence_hourly": ("cell", "day_type", "summer", "hour", "segment"),
    "od_hourly": ("origin_cell", "destination_cell", "day_type", "summer", "hour"),
    "presence_split_hourly": (
        "cell",
        "day_type",
        "summer",
        "hour",
        "split_kind",
        "split_value",
    ),
    "od_split_hourly": (
        "origin_cell",
        "destination_cell",
        "day_type",
        "summer",
        "hour",
        "split_kind",
        "split_value",
    ),
}
FEED_FILES = frozenset(
    {*(f"{name}.csv" for name in TABLES), "feed_manifest.json", "coverage.json"}
)
_BARE_ID = re.compile(r"(?<![0-9])(?<!\d\.)(?:\d{8}|\d{11})(?![0-9]|\.\d)")
_DECIMAL_FIELDS = frozenset(
    {"expanded_presence", "expanded_trips", "count", "expansion_factor"}
)
RawTables = Mapping[str, tuple[Mapping[str, str], ...]]


@dataclass(frozen=True)
class OriginMarker:
    """Decision 0035 item 3; same three fields as the sibling swap markers."""

    origin: str
    generator_name: str
    generator_version: str


@dataclass(frozen=True)
class InputTable:
    """Hash of one supplied aggregate table and its actual producing source."""

    name: str
    source_id: str
    sha256: str


@dataclass(frozen=True)
class SourceReference:
    """Attribution without any source payload or record in the sidecar."""

    source_id: str
    publisher: str
    dataset: str
    licence: str
    retrieval_date: str
    sha256: str


def source_reference(chain: SourceChain) -> SourceReference:
    """Verify source bytes before reducing the chain to metadata."""
    if (
        type(chain) is not SourceChain
        or type(chain.payload) is not bytes
        or _sha(chain.payload) != chain.sha256
    ):
        raise MobilityRefusal("source_chain")
    reference = SourceReference(
        chain.source_id,
        chain.publisher,
        chain.dataset,
        chain.licence,
        chain.retrieval_date,
        chain.sha256,
    )
    _reference(reference)
    return reference


def _reference(reference: SourceReference) -> None:
    if (
        type(reference) is not SourceReference
        or any(
            type(value) is not str or not value.strip()
            for value in asdict(reference).values()
        )
        or re.fullmatch(r"[0-9a-f]{64}", reference.sha256) is None
    ):
        raise MobilityRefusal("source_chain")
    _check_date(reference.retrieval_date, "source_chain")


def _check_date(value: str, reason: str) -> None:
    try:
        date.fromisoformat(value)
        return
    except ValueError:
        pass
    raise MobilityRefusal(reason)


@dataclass(frozen=True)
class SourceIdentity:
    """Producer, method, source-table hashes and pinned run context."""

    producer: OriginMarker
    method: str
    method_version: str
    tables: tuple[InputTable, ...]
    context_sha256: str
    publisher: str
    licence: str
    retrieval_date: str
    upstream: tuple[SourceReference, ...]


@dataclass(frozen=True)
class SwapRequest:
    """An invented aggregate source and explicit external conformance inputs."""

    inputs: CheckedInputs
    tables: RawTables
    metadata: BuildMetadata
    marker: OriginMarker
    source: SourceIdentity
    row_ceilings: Mapping[str, int]
    output: Path
    catalogue: Path
    register_file: Path
    fc_register_file: Path
    nationality_groups: tuple[str, ...]
    forbidden_tokens: frozenset[str] = frozenset()


@dataclass(frozen=True)
class SwapResult:
    """Custodian-only paths, aggregate result and the real conformance report."""

    output: Path
    bundle: Path
    adapter_manifest: Path
    build: CubeResult
    conformance: object


def _plain(value: object) -> object:
    if is_dataclass(value) and not isinstance(value, type):
        return _plain(
            {field.name: getattr(value, field.name) for field in fields(value)}
        )
    if isinstance(value, Mapping):
        return {
            str(key): _plain(item)
            for key, item in sorted(value.items(), key=lambda pair: str(pair[0]))
        }
    if isinstance(value, (tuple, list)):
        return [_plain(item) for item in value]
    if isinstance(value, (frozenset, set)):
        return [_plain(item) for item in sorted(value, key=str)]
    if isinstance(value, Decimal):
        return str(value)
    return value


def _bytes(value: object) -> bytes:
    return (
        json.dumps(_plain(value), sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def _sha(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _lock_sha() -> str:
    return _sha((repository_root() / "uv.lock").read_bytes())


def context_identity(inputs: CheckedInputs, metadata: BuildMetadata) -> str:
    """Pin admitted inputs, seed, time, contract revision and the actual lock."""
    return _sha(
        _bytes(
            {
                "inputs": inputs,
                "metadata": metadata,
                "lock_sha256": _lock_sha(),
                "contract": CONTRACT,
            }
        )
    )


def table_identity(
    tables: RawTables, presence_source: str, flow_source: str
) -> tuple[InputTable, ...]:
    """Bind actual source identities to canonical supplied payloads, not output."""
    return tuple(
        InputTable(
            name,
            presence_source if name.startswith("presence") else flow_source,
            _sha(_bytes(tables[name])),
        )
        for name in TABLES
    )


def _forbidden_values(
    register_file: Path,
    fc_register_file: Path,
    tokens: frozenset[str] = frozenset(),
) -> frozenset[str]:
    forbidden = {normalise(token) for token in tokens}
    for path in (register_file, fc_register_file):
        numbers = read_registration_numbers(path)
        if numbers is not None:
            forbidden.update(numbers)
    return frozenset(forbidden)


def _identifier_value(value: str, forbidden: frozenset[str]) -> None:
    normalised = normalise(value)
    if _BARE_ID.search(normalised) or normalised in forbidden:
        raise MobilityRefusal("identifier_value")


def _metadata_identifiers(
    value: object, forbidden: frozenset[str], field: str = ""
) -> None:
    if field.endswith("sha256"):
        return
    plain = _plain(value)
    if isinstance(plain, Mapping):
        for key, item in plain.items():
            _metadata_identifiers(item, forbidden, str(key))
        return
    if isinstance(plain, list):
        for item in plain:
            _metadata_identifiers(item, forbidden)
        return
    if type(plain) is str:
        _identifier_value(plain, forbidden)


def _marker(marker: OriginMarker) -> None:
    if (
        type(marker) is not OriginMarker
        or (
            marker != OriginMarker("synthetic", "movement_swap_fixture", "1")
            and (marker.origin, marker.generator_name) != ("simulated", GENERATOR_NAME)
        )
        or any(
            type(value) is not str or not value.strip()
            for value in (marker.generator_name, marker.generator_version)
        )
    ):
        raise MobilityRefusal("origin_marker")


def _source(request: SwapRequest, forbidden: frozenset[str]) -> None:
    _marker(request.marker)
    for value in (request.marker, request.metadata, request.source):
        _metadata_identifiers(value, forbidden)
    source = request.source
    if (
        type(source) is not SourceIdentity
        or source.producer != request.marker
        or any(
            type(value) is not str or not value.strip()
            for value in (
                source.method,
                source.method_version,
                source.publisher,
                source.licence,
                source.retrieval_date,
            )
        )
        or type(source.upstream) is not tuple
        or not source.upstream
        or type(source.tables) is not tuple
        or any(type(entry) is not InputTable for entry in source.tables)
        or tuple(entry.name for entry in source.tables) != TABLES
        or any(
            type(entry.source_id) is not str
            or not entry.source_id.strip()
            or entry.sha256 != _sha(_bytes(request.tables[entry.name]))
            for entry in source.tables
        )
        or source.context_sha256 != context_identity(request.inputs, request.metadata)
        or not request.metadata.seed
        or request.metadata.seed != request.inputs.seed
        or request.metadata.contract_revision != "1"
    ):
        raise MobilityRefusal("source_identity")
    _check_date(source.retrieval_date, "source_identity")
    for reference in source.upstream:
        _reference(reference)


def _admit_rows(request: SwapRequest) -> None:
    if set(request.tables) != set(TABLES) or set(request.row_ceilings) != set(TABLES):
        raise MobilityRefusal("table_inventory")
    forbidden = _forbidden_values(
        request.register_file, request.fc_register_file, request.forbidden_tokens
    )
    window = (request.metadata.observation_start, request.metadata.observation_end)
    expected_profiles = {
        (day, str(summer).lower(), str(hour))
        for day, summer in RELEASED.values()
        for hour in range(HOURS)
    }
    for name in TABLES:
        rows = request.tables[name]
        ceiling = request.row_ceilings[name]
        if (
            type(rows) is not tuple
            or type(ceiling) is not int
            or not 0 < len(rows) <= ceiling
        ):
            raise MobilityRefusal("volume_envelope")
        schema = load_schema(CONTRACT, name)
        header = header_names(schema)
        keys: set[tuple[str, ...]] = set()
        profiles: set[tuple[str, str, str]] = set()
        for row in rows:
            if (
                not isinstance(row, Mapping)
                or tuple(row) != header
                or any(type(value) is not str for value in row.values())
            ):
                raise MobilityRefusal("aggregate_schema")
            for field, value in row.items():
                if field not in _DECIMAL_FIELDS:
                    _identifier_value(value, forbidden)
            if any(row[key] != value for key, value in MARKS.items()):
                raise MobilityRefusal("origin_marker")
            try:
                defects = row_errors(schema, dict(row))
            except ValueError:
                # An oversized integer can exceed the interpreter conversion limit.
                defects = ("integer",)
            if defects:
                raise MobilityRefusal("aggregate_schema")
            if (row["observation_start"], row["observation_end"]) != window or window[
                0
            ] > window[1]:
                raise MobilityRefusal("observation_window")
            profile = (row["day_type"], row["summer"], row["hour"])
            if profile not in expected_profiles:
                raise MobilityRefusal("profile_coverage")
            profiles.add(profile)
            key = tuple(row[field] for field in KEY_FIELDS[name])
            if key in keys:
                raise MobilityRefusal("duplicate_aggregate")
            keys.add(key)
            if "expansion_factor" in row:
                expanded = Decimal(
                    row["expanded_presence"]
                    if name == "presence_hourly"
                    else row["expanded_trips"]
                )
                panel = int(row["panel_devices"])
                factor = Decimal(row["expansion_factor"])
                if factor != _quantize(_row_factor(expanded, panel), EXPANSION_QUANTUM):
                    raise MobilityRefusal("expansion_factor")
        if profiles != expected_profiles:
            raise MobilityRefusal("profile_coverage")
    _source(request, forbidden)
    _key_coverage(request.tables, expected_profiles)


def _key_coverage(
    tables: RawTables, expected_profiles: set[tuple[str, str, str]]
) -> None:
    # Coverage is per observed spatial support; do not require unobserved OD pairs.
    for name in ("presence_hourly", "od_hourly"):
        area = (
            ("cell",)
            if name == "presence_hourly"
            else ("origin_cell", "destination_cell")
        )
        grouped: dict[tuple[str, ...], set[tuple[str, ...]]] = {}
        for row in tables[name]:
            spatial = tuple(row[key] for key in area)
            key: tuple[str, ...] = (row["day_type"], row["summer"], row["hour"])
            if name == "presence_hourly":
                key = (*key, row["segment"])
            grouped.setdefault(spatial, set()).add(key)
        expected = (
            {(*key, segment) for key in expected_profiles for segment in FEED_SEGMENTS}
            if name == "presence_hourly"
            else expected_profiles
        )
        if any(keys != expected for keys in grouped.values()):
            raise MobilityRefusal("key_coverage")


def _decode(request: SwapRequest) -> tuple[CheckedInputs, HourlyAggregates]:
    _admit_rows(request)
    presence = tuple(
        PresenceCount(
            int(row["cell"]),
            row["day_type"],
            row["summer"] == "true",
            int(row["hour"]),
            row["segment"],
            int(row["panel_devices"]),
            Decimal(row["expanded_presence"]),
        )
        for row in request.tables["presence_hourly"]
    )
    flows = tuple(
        FlowCount(
            int(row["origin_cell"]),
            int(row["destination_cell"]),
            row["day_type"],
            row["summer"] == "true",
            int(row["hour"]),
            int(row["panel_devices"]),
            Decimal(row["expanded_trips"]),
        )
        for row in request.tables["od_hourly"]
    )

    def splits(name: str) -> tuple[SplitCount, ...]:
        flow = name == "od_split_hourly"
        return tuple(
            SplitCount(
                cell=None if flow else int(row["cell"]),
                origin_cell=int(row["origin_cell"]) if flow else None,
                destination_cell=int(row["destination_cell"]) if flow else None,
                day_type=row["day_type"],
                summer=row["summer"] == "true",
                hour=int(row["hour"]),
                split_kind=row["split_kind"],
                split_value=row["split_value"],
                count=Decimal(row["count"]),
                panel_devices=int(row["panel_devices"]),
            )
            for row in request.tables[name]
        )

    aggregates = HourlyAggregates(
        presence,
        flows,
        {},
        {},
        frozenset(),
        {},
        (),
        (),
        0,
        aggregate_splits=AggregateSplits(
            splits("presence_split_hourly"), splits("od_split_hourly")
        ),
    )
    return request.inputs, aggregates


def inject_movement_swap(request: SwapRequest) -> SwapResult:
    """Decode before any writer, then use the shared finalizer and feed check."""
    inputs, aggregates = _decode(request)
    return _finish(
        inputs,
        aggregates,
        request.metadata,
        request.output,
        request.marker,
        request.source,
        request.catalogue,
        request.register_file,
        request.fc_register_file,
        request.nationality_groups,
    )


def write_generated_movement(
    inputs: CheckedInputs,
    aggregates: HourlyAggregates,
    metadata: BuildMetadata,
    output: Path,
    catalogue: Path,
    register_file: Path,
    fc_register_file: Path,
    nationality_groups: Sequence[str],
    upstream: tuple[SourceReference, ...],
) -> SwapResult:
    """Consume feed.aggregate_hourly's actual CPU output through the same stages."""
    if (
        aggregates.aggregate_splits is not None
        or inputs.seed != metadata.seed
        or not metadata.seed
        or metadata.contract_revision != "1"
    ):
        raise MobilityRefusal("source_identity")
    marker = OriginMarker("simulated", GENERATOR_NAME, GENERATOR_VERSION)
    # These are input aggregate hashes. Output CSV hashes are separate below.
    source = SourceIdentity(
        marker,
        "mobility.aggregate_hourly",
        METHOD_VERSION,
        (
            InputTable(
                "presence_hourly",
                "mobility.aggregate_hourly",
                _sha(_bytes(aggregates.presence)),
            ),
            InputTable(
                "od_hourly", "mobility.aggregate_hourly", _sha(_bytes(aggregates.flows))
            ),
        ),
        context_identity(inputs, metadata),
        GENERATOR_NAME,
        "repository-method",
        metadata.produced_at[:10],
        upstream,
    )
    if not upstream:
        raise MobilityRefusal("source_chain")
    for reference in upstream:
        _reference(reference)
    forbidden = _forbidden_values(register_file, fc_register_file)
    for value in (marker, metadata, source):
        _metadata_identifiers(value, forbidden)
    return _finish(
        inputs,
        aggregates,
        metadata,
        output,
        marker,
        source,
        catalogue,
        register_file,
        fc_register_file,
        nationality_groups,
    )


def _finish(
    inputs: CheckedInputs,
    aggregates: HourlyAggregates,
    metadata: BuildMetadata,
    output: Path,
    marker: OriginMarker,
    source: SourceIdentity,
    catalogue: Path,
    register_file: Path,
    fc_register_file: Path,
    nationality_groups: Sequence[str],
) -> SwapResult:
    build = finalize_aggregates(inputs, aggregates)
    if (
        marker.origin == "simulated"
        and marker.generator_name == GENERATOR_NAME
        and tuple(entry.name for entry in source.tables) == TABLES[:2]
    ):
        source = replace(
            source,
            tables=(
                *source.tables,
                InputTable(
                    "presence_split_hourly",
                    "mobility.aggregate_hourly",
                    _sha(_bytes(build.presence_splits)),
                ),
                InputTable(
                    "od_split_hourly",
                    "mobility.aggregate_hourly",
                    _sha(_bytes(build.flow_splits)),
                ),
            ),
        )
    if output.exists():
        raise MobilityRefusal("file_inventory")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix=".movement-swap-", dir=output.parent
    ) as temporary:
        staged_output = Path(temporary) / "output"
        bundle = staged_output / "bundle"
        report = write_feed(
            build,
            bundle,
            metadata,
            catalogue,
            register_file,
            fc_register_file,
            nationality_groups,
        )
        manifest = json.loads(
            (bundle / "feed_manifest.json").read_text(encoding="utf-8")
        )
        tables = {
            entry["name"]: {**entry, "key_fields": KEY_FIELDS[entry["name"]]}
            for entry in manifest["tables"]
        }
        sidecar = {
            **asdict(marker),
            "provenance": marker.origin.capitalize(),
            "method": source.method,
            "method_version": source.method_version,
            "seed": metadata.seed,
            "produced_at": metadata.produced_at,
            "contract": CONTRACT,
            "contract_revision": metadata.contract_revision,
            "lock_sha256": _lock_sha(),
            "context_sha256": source.context_sha256,
            "source": asdict(source),
            "tables": tables,
            "files": {
                name: _sha((bundle / name).read_bytes()) for name in sorted(FEED_FILES)
            },
            "upstream": {
                "rules_version": inputs.gate.rules_version_id,
                "inputs_sha256": _sha(_bytes(inputs)),
                "sources": [asdict(reference) for reference in source.upstream],
            },
        }
        sidecar["binding_sha256"] = _sha(_bytes(sidecar))
        path = staged_output / "adapter_manifest.json"
        path.write_bytes(_bytes(sidecar))
        verify_adapter_manifest(staged_output)
        staged_output.replace(output)
    return SwapResult(
        output, output / "bundle", output / "adapter_manifest.json", build, report
    )


def verify_adapter_manifest(output: Path) -> None:
    """Verify full inventories and record-to-table marker bindings; no signature claim."""
    try:
        _verify_adapter_manifest(output)
        return
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    raise MobilityRefusal("adapter_manifest")


def _manifest(path: Path) -> dict[str, Any]:
    """Use the same duplicate-key refusal as the generator."""
    return cast(
        "dict[str, Any]",
        read_json(path.read_text(encoding="utf-8"), "adapter_manifest"),
    )


def _verify_adapter_manifest(output: Path) -> None:
    bundle = output / "bundle"
    if {path.name for path in output.iterdir()} != {
        "bundle",
        "adapter_manifest.json",
    } or {path.name for path in bundle.iterdir()} != FEED_FILES:
        raise MobilityRefusal("file_inventory")
    sidecar = _manifest(output / "adapter_manifest.json")
    binding = sidecar.pop("binding_sha256")
    if binding != _sha(_bytes(sidecar)):
        raise MobilityRefusal("adapter_binding")
    marker = OriginMarker(
        sidecar["origin"], sidecar["generator_name"], sidecar["generator_version"]
    )
    if (
        sidecar["provenance"] != marker.origin.capitalize()
        or sidecar["source"]["producer"] != asdict(marker)
        or sidecar["lock_sha256"] != _lock_sha()
        or sidecar["contract"] != CONTRACT
        or sidecar["contract_revision"] != "1"
        or type(sidecar["method"]) is not str
        or not sidecar["method"].strip()
        or type(sidecar["method_version"]) is not str
        or not sidecar["method_version"].strip()
        or sidecar["method"] != sidecar["source"]["method"]
        or sidecar["method_version"] != sidecar["source"]["method_version"]
        or sidecar["context_sha256"] != sidecar["source"]["context_sha256"]
        or [entry["name"] for entry in sidecar["source"]["tables"]] != list(TABLES)
        or not sidecar["source"]["upstream"]
        or (
            marker.origin == "simulated"
            and marker.generator_name == GENERATOR_NAME
            and (
                marker.generator_version != GENERATOR_VERSION
                or sidecar["method_version"] != METHOD_VERSION
            )
        )
    ):
        raise MobilityRefusal("adapter_binding")
    _marker(marker)
    manifest = _manifest(bundle / "feed_manifest.json")
    if (
        any(
            sidecar[field] != manifest[field]
            for field in ("seed", "produced_at", "contract", "contract_revision")
        )
        or set(sidecar["files"]) != FEED_FILES
        or set(sidecar["tables"]) != set(TABLES)
    ):
        raise MobilityRefusal("adapter_binding")
    for name in FEED_FILES:
        if sidecar["files"][name] != _sha((bundle / name).read_bytes()):
            raise MobilityRefusal("file_hash")
    if sidecar["tables"] != {
        entry["name"]: {**entry, "key_fields": list(KEY_FIELDS[entry["name"]])}
        for entry in manifest["tables"]
    }:
        raise MobilityRefusal("record_binding")
    for entry in manifest["tables"]:
        if entry["sha256"] != sidecar["files"][entry["file"]]:
            raise MobilityRefusal("table_hash")
