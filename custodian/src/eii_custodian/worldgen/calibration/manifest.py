"""Whole-manifest SYN-06/69/83 gate, independent of private table contents.

Computed declarations are checked against a closed build table without calling
its functions. Undeclared methods and mixed producer metadata still refuse.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import MAXYEAR, date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from types import MappingProxyType
from typing import Any, cast

import yaml

from eii_custodian.mobility.models import DIAL, CacheEntry, VerifiedPublicCache
from eii_custodian.publicdata.fetch.registry import Entry, RegistryError, load_registry
from eii_custodian.worldgen.calibration.computed import COMPUTED, ComputedRow
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.sealed import (
    json_object,
    sha256,
    valid_hash,
)

REFUSALS = frozenset(
    {
        "MANIFEST_ASSUMED_DEPENDENCY",
        "MANIFEST_CONTRACT_PIN",
        "MANIFEST_DERIVED_DECLARATION_REQUIRED",
        "MANIFEST_DUPLICATE",
        "MANIFEST_METADATA_DECLARATION_REQUIRED",
        "MANIFEST_MISSING_KEY",
        "MANIFEST_SHAPE",
        "MANIFEST_SOURCE_CHAIN",
    }
)


class ManifestError(WorldRefusal):
    """Only manifest refusals cross this boundary."""

    def __init__(self, code: str) -> None:
        super().__init__(
            code if type(code) is str and code in REFUSALS else "MANIFEST_SHAPE"
        )


_FIELDS = frozenset(
    {
        "status",
        "value",
        "range",
        "sweep",
        "source_ids",
        "source_keys",
        "computed_by",
        "computed_version",
        "complete_years",
        "unit",
        "rule",
        "affects",
        "kind",
        "pinned_to",
    }
)
_COMPUTED_FIELDS = _FIELDS - {"value", "range", "sweep", "pinned_to", "kind"}
_PINS = MappingProxyType(
    {
        "sched.block_lunch_start": "weekday_lunch",
        "sched.block_evening_start": "weekday_evening",
    }
)
_METADATA = frozenset({"s4_t04", "s4_t12_fit"})


class _UniqueLoader(yaml.SafeLoader):
    pass


def _mapping(loader: _UniqueLoader, node: yaml.MappingNode) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=True)
        if type(key) is not str or key in result or key == "<<":
            raise ManifestError("MANIFEST_DUPLICATE")
        result[key] = loader.construct_object(value_node, deep=True)
    return result


_UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def _decimal(loader: _UniqueLoader, node: yaml.ScalarNode) -> Decimal:
    return Decimal(loader.construct_scalar(node))


_UniqueLoader.add_constructor("tag:yaml.org,2002:float", _decimal)


@dataclass(frozen=True, repr=False)
class PublicAnchor:
    source_id: str
    file_key: str
    publisher: str
    dataset: str
    url: str
    licence: str
    retrieved_on: str
    sha256: str
    payload: bytes
    receipt: bytes

    def verify(self) -> None:
        fields = {
            key: getattr(self, key)
            for key in (
                "source_id",
                "file_key",
                "publisher",
                "dataset",
                "url",
                "licence",
                "retrieved_on",
                "sha256",
            )
        }
        try:
            if not (
                any(type(v) is not str or not v.strip() for v in fields.values())
                # A registry key is its source_id, or begins with it and a slash.
                or self.file_key.split("/")[0] != self.source_id
                or not self.url.startswith("https://")
                or not valid_hash(self.sha256)
                or type(self.payload) is not bytes
                or type(self.receipt) is not bytes
                or sha256(self.payload) != self.sha256
                or date.fromisoformat(self.retrieved_on).isoformat()
                != self.retrieved_on
                or json_object(self.receipt, "MANIFEST_SOURCE_CHAIN") != fields
            ):
                return
        except (ValueError, TypeError, AttributeError):
            pass
        raise ManifestError("MANIFEST_SOURCE_CHAIN")


@dataclass(frozen=True, slots=True)
class Parameter:
    key: str
    status: str
    value: str | int | bool | Decimal
    source_ids: tuple[str, ...]
    sweep: tuple[str | int | bool | Decimal, ...]


@dataclass(frozen=True, slots=True)
class ComputedEntry:
    key: str
    computed_by: str
    computed_version: str
    source_keys: tuple[str, ...]
    source_ids: tuple[str, ...]
    unit: str
    rule: str
    complete_years: tuple[int, ...]
    affects: tuple[str, ...]


@dataclass(frozen=True)
class Manifest:
    sha256: str
    parameters: tuple[Parameter, ...] = field(repr=False)
    computed_entries: tuple[ComputedEntry, ...] = field(default=(), repr=False)

    def parameter(self, key: str) -> Parameter:
        for entry in self.parameters:
            if entry.key == key:
                return entry
        raise ManifestError("MANIFEST_MISSING_KEY")


def _scalar(value: object) -> bool:
    return (
        type(value) in {str, int, bool, Decimal}
        and (type(value) is not str or bool(value.strip()))
        and (not isinstance(value, Decimal) or value.is_finite())
    )


def _bounds(value: str | int | bool | Decimal) -> Decimal | str:
    try:
        number = Decimal(str(value))
        if not number.is_finite():
            raise ManifestError("MANIFEST_SHAPE")
        return number
    except InvalidOperation:
        return str(value)


def _assumed(key: str, row: dict[str, Any]) -> tuple[str | int | bool | Decimal, ...]:
    if (
        row.get("source_ids")
        or "source_keys" in row
        or ("pinned_to" in row and key not in _PINS)
    ):
        raise ManifestError("MANIFEST_SHAPE")
    if key in _PINS:
        situation = _PINS[key]
        windows = tuple(
            hours
            for label, _day, _summer, hours in DIAL
            if label == situation
            or (key == "sched.block_evening_start" and label == "friday_evening")
        )
        starts = {f"{min(hours):02}:00" for hours in windows}
        if len(starts) != 1:
            raise ManifestError("MANIFEST_CONTRACT_PIN")
        value = starts.pop()
        if (
            row.get("value") != value
            or row.get("pinned_to") != situation
            or {"range", "sweep"} & row.keys()
        ):
            raise ManifestError("MANIFEST_CONTRACT_PIN")
        return ()
    bounds, sweep = row.get("range"), row.get("sweep")
    if type(bounds) is str and " to " in bounds:
        bounds = bounds.split(" to ")
    if (
        type(bounds) is not list
        or not bounds
        or type(sweep) is not list
        or not sweep
        or any(not _scalar(v) for v in (*bounds, *sweep))
        or row["value"] not in sweep
        or any(endpoint not in sweep for endpoint in bounds)
        or (
            len(set(map(type, (*bounds, *sweep, row["value"])))) != 1
            and not all(
                type(v) in {int, Decimal} for v in (*bounds, *sweep, row["value"])
            )
        )
    ):
        raise ManifestError("MANIFEST_SHAPE")
    comparable = [_bounds(v) for v in bounds]
    current = _bounds(row["value"])
    clock = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")
    if all(
        type(v) is str and clock.fullmatch(v) for v in (*bounds, *sweep, row["value"])
    ):
        if not bounds[0] <= row["value"] <= bounds[-1] or any(
            not bounds[0] <= v <= bounds[-1] for v in sweep
        ):
            raise ManifestError("MANIFEST_SHAPE")
    elif all(type(v) is Decimal for v in comparable):
        numbers = [v for v in comparable if isinstance(v, Decimal)]
        if numbers[0] != min(numbers) or numbers[-1] != max(numbers):
            raise ManifestError("MANIFEST_SHAPE")
        if not isinstance(current, Decimal) or not min(numbers) <= current <= max(
            numbers
        ):
            raise ManifestError("MANIFEST_SHAPE")
        for candidate in sweep:
            measured = _bounds(candidate)
            if not isinstance(measured, Decimal) or not min(numbers) <= measured <= max(
                numbers
            ):
                raise ManifestError("MANIFEST_SHAPE")
    elif row["value"] not in bounds or any(v not in bounds for v in sweep):
        raise ManifestError("MANIFEST_SHAPE")
    return tuple(sweep)


def _source_chain(row: dict[str, Any], anchors: dict[str, PublicAnchor]) -> None:
    """Marks retain their form; registry keys resolve the verified anchors."""
    for name in ("source_ids", "source_keys"):
        values = row.get(name)
        if (
            type(values) is not list
            or not values
            or any(type(v) is not str or not v for v in values)
            or len(set(values)) != len(values)
        ):
            raise ManifestError("MANIFEST_SOURCE_CHAIN")
    if set(row["source_keys"]) - anchors.keys():
        raise ManifestError("MANIFEST_SOURCE_CHAIN")


def _assumed_dependency(text: str, assumed: set[str]) -> None:
    if any(
        re.search(r"(?<![\w.])" + re.escape(name) + r"(?![\w.])", text)
        for name in assumed
    ):
        raise ManifestError("MANIFEST_ASSUMED_DEPENDENCY")


def _computed_entry(
    key: str,
    row: dict[str, Any],
    table: tuple[ComputedRow, ...],
    anchors: dict[str, PublicAnchor],
) -> ComputedEntry:
    if (
        row["status"] != "ANCHORED"
        or set(row) - _COMPUTED_FIELDS
        or any(
            type(row.get(k)) is not str or not row[k].strip() for k in ("rule", "unit")
        )
    ):
        raise ManifestError("MANIFEST_SHAPE")
    declared = next(
        (item for item in table if item.computed_by == row["computed_by"]), None
    )
    if (
        declared is None
        or declared.key != key
        or row.get("computed_version") != declared.version
        or row["unit"] != declared.unit
    ):
        raise ManifestError("MANIFEST_SHAPE")
    years = row.get("complete_years", [])
    if declared.needs_complete_years:
        if (
            type(years) is not list
            or not years
            or any(type(year) is not int or not 1 <= year <= MAXYEAR for year in years)
            or len(set(years)) != len(years)
        ):
            raise ManifestError("MANIFEST_SHAPE")
    elif "complete_years" in row:
        raise ManifestError("MANIFEST_SHAPE")
    _source_chain(row, anchors)
    if (
        tuple(row["source_keys"]) != declared.source_keys
        or tuple(row["source_ids"]) != declared.source_ids
    ):
        raise ManifestError("MANIFEST_SOURCE_CHAIN")
    return ComputedEntry(
        key,
        declared.computed_by,
        declared.version,
        declared.source_keys,
        declared.source_ids,
        declared.unit,
        row["rule"],
        tuple(years) if declared.needs_complete_years else (),
        tuple(row.get("affects", [])),
    )


def _entry_shape(key: str, row: dict[str, Any]) -> None:
    if row.get("status") not in {"ANCHORED", "ASSUMED"}:
        raise ManifestError("MANIFEST_SHAPE")
    if key in _PINS and row["status"] != "ASSUMED":
        raise ManifestError("MANIFEST_CONTRACT_PIN")
    if row["status"] == "ANCHORED" and "value" not in row and "computed_by" not in row:
        raise ManifestError("MANIFEST_DERIVED_DECLARATION_REQUIRED")
    if "affects" in row and (
        type(row["affects"]) is not list
        or any(type(v) is not str or not v for v in row["affects"])
    ):
        raise ManifestError("MANIFEST_SHAPE")


def _literal_parameter(
    key: str, row: dict[str, Any], anchors: dict[str, PublicAnchor], assumed: set[str]
) -> Parameter:
    if {"computed_version", "complete_years"} & row.keys():
        raise ManifestError("MANIFEST_SHAPE")
    if any(type(row.get(k, "")) is not str for k in ("rule", "unit")):
        raise ManifestError("MANIFEST_SHAPE")
    if "value" not in row or not _scalar(row["value"]):
        raise ManifestError("MANIFEST_SHAPE")
    if "kind" in row and row["kind"] not in {"PRIVATE", "Public"}:
        raise ManifestError("MANIFEST_SHAPE")
    source_ids = row.get("source_ids", [])
    if (
        type(source_ids) is not list
        or any(type(v) is not str for v in source_ids)
        or len(set(source_ids)) != len(source_ids)
    ):
        raise ManifestError("MANIFEST_SOURCE_CHAIN")
    if row["status"] == "ANCHORED":
        _source_chain(row, anchors)
        if {"range", "sweep", "pinned_to"} & row.keys() or row.get("kind") == "PRIVATE":
            raise ManifestError("MANIFEST_SOURCE_CHAIN")
        _assumed_dependency(str(row["value"]) + " " + row.get("rule", ""), assumed)
        sweep: tuple[str | int | bool | Decimal, ...] = ()
    else:
        sweep = _assumed(key, row)
    return Parameter(key, row["status"], row["value"], tuple(source_ids), sweep)


def validate_manifest(
    body: bytes,
    sources: tuple[PublicAnchor, ...],
    computed_table: tuple[ComputedRow, ...] = COMPUTED,
) -> Manifest:
    """Validate all entries before any generator; errors are value free."""
    if type(body) is not bytes:
        raise ManifestError("MANIFEST_SHAPE")
    try:
        document = yaml.load(body, Loader=_UniqueLoader)
        if type(document) is not dict or not document or type(sources) is not tuple:
            raise ManifestError("MANIFEST_SHAPE")
        anchors: dict[str, PublicAnchor] = {}
        # One source may have several files; the same file twice refuses.
        read: set[str] = set()
        for source in sources:
            if type(source) is not PublicAnchor or source.file_key in read:
                raise ManifestError("MANIFEST_SOURCE_CHAIN")
            source.verify()
            read.add(source.file_key)
            anchors[source.source_id] = source
        assumed = {
            key
            for key, row in document.items()
            if type(row) is dict and row.get("status") == "ASSUMED"
        }
        parameters = []
        computed_entries = []
        for key, row in document.items():
            if key in _METADATA:
                raise ManifestError("MANIFEST_METADATA_DECLARATION_REQUIRED")
            if (
                not re.fullmatch(r"[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)+", key)
                or type(row) is not dict
                or not row
                or set(row) - _FIELDS
            ):
                raise ManifestError("MANIFEST_SHAPE")
            _entry_shape(key, row)
            if "computed_by" in row:
                computed = _computed_entry(key, row, computed_table, anchors)
                _assumed_dependency(row["rule"], assumed)
                computed_entries.append(computed)
                continue
            parameters.append(_literal_parameter(key, row, anchors, assumed))
        return Manifest(
            sha256(body),
            tuple(sorted(parameters, key=lambda p: p.key)),
            tuple(sorted(computed_entries, key=lambda p: p.key)),
        )
    except ManifestError:
        raise
    except (
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        yaml.YAMLError,
        RecursionError,
        UnicodeError,
        ArithmeticError,
    ):
        pass
    # Raise outside the handler so the parser and its input are not chained.
    raise ManifestError("MANIFEST_SHAPE")


@dataclass(frozen=True, repr=False)
class _RegistryBytes:
    """Feed admitted bytes to the existing file loader without opening a path."""

    body: bytes

    def read_text(self, encoding: str = "utf-8") -> str:
        return self.body.decode(encoding)


def anchor_from_cache(
    cache: VerifiedPublicCache,
    entry: Entry,
    payload: CacheEntry,
    receipt: CacheEntry,
    registry: CacheEntry,
) -> PublicAnchor:
    """Adapt T09-admitted bytes and the existing S2 registry/receipt contract.

    Registry must be a frozen dependency; payload and receipt are members.
    Attribution comes only from the validated registry bytes and receipt.
    """
    try:
        if type(cache) is not VerifiedPublicCache or type(entry) is not Entry:
            raise ManifestError("MANIFEST_SOURCE_CHAIN")
        if (
            any(type(item) is not CacheEntry for item in (payload, receipt, registry))
            or payload not in cache.members
            or receipt not in cache.members
            or registry not in cache.dependencies
        ):
            raise ManifestError("MANIFEST_SOURCE_CHAIN")
        contents = dict(cache.contents)
        registry_body = contents[registry.name]
        if sha256(registry_body) != registry.sha256:
            raise ManifestError("MANIFEST_SOURCE_CHAIN")
        entries = load_registry(cast(Path, _RegistryBytes(registry_body)))
        selected = next(
            (
                item
                for item in entries
                if item.key == entry.key and item.source_id == entry.source_id
            ),
            None,
        )
        if selected is None or selected != entry:
            raise ManifestError("MANIFEST_SOURCE_CHAIN")
        body = contents[payload.name]
        sidecar = json_object(contents[receipt.name], "MANIFEST_SOURCE_CHAIN")
        if (
            sha256(body) != payload.sha256
            or sha256(contents[receipt.name]) != receipt.sha256
            or sidecar.get("source_id") != selected.source_id
            or sidecar.get("key") != selected.key
            or sidecar.get("publisher") != selected.publisher
            or sidecar.get("title_en") != selected.title_en
            or sidecar.get("licence_id") != selected.licence_id
            or sidecar.get("sha256") != payload.sha256
            or sidecar.get("bytes") != len(body)
            or sidecar.get("switched_off") is not False
        ):
            raise ManifestError("MANIFEST_SOURCE_CHAIN")
        retrieved = sidecar["retrieved_utc"]
        from datetime import datetime

        datetime.strptime(retrieved, "%Y-%m-%dT%H:%M:%SZ")
        fields = dict(
            source_id=selected.source_id,
            file_key=selected.key,
            publisher=selected.publisher,
            dataset=selected.title_en,
            url=sidecar["fetch_url"],
            licence=selected.licence_id,
            retrieved_on=retrieved.split("T")[0],
            sha256=payload.sha256,
        )
        from eii_custodian.worldgen.sealed import canonical

        result = PublicAnchor(**fields, payload=body, receipt=canonical(fields))
        result.verify()
        return result
    except ManifestError:
        raise
    except (
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        RegistryError,
        RecursionError,
        ArithmeticError,
        UnicodeError,
    ):
        pass
    raise ManifestError("MANIFEST_SOURCE_CHAIN")
