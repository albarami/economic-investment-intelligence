"""Closed, hashed relative family-housing weights (SYN-85, SYN-09)."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from decimal import MAX_PREC, Context, Decimal, localcontext
from pathlib import Path

import yaml

from eii_custodian.worldgen.employment.inputs import WorldRefusal

KEY = "pop.within_zone_weight_agesex"
SOURCE = "worldpop_qat_agesex"
COLUMNS = ["grid_key", "lon", "lat", "weight"]
# S4-T03 H1 sibling pop. keys; this reader never uses them as weight inputs.
HOMES_POP = frozenset(
    {
        "pop.municipal_total",
        "pop.housing_split",
        "pop.housing_split_drift",
        "pop.labour_zone_weight",
        "pop.persons_per_small_gathering",
        "pop.persons_per_large_gathering",
        "pop.occupation_by_zone",
        "pop.residence_not_measured",
        "pop.within_zone_weight_source",
    }
)
CLOSED_POP = frozenset({KEY, "pop.coverage_exclusions"}) | HOMES_POP


@dataclass(frozen=True)
class PopulationParameters:
    source_id: str
    manifest_sha256: str


@dataclass(frozen=True)
class Weight:
    grid_key: str
    lon: Decimal
    lat: Decimal
    weight: Decimal


@dataclass(frozen=True)
class Provenance:
    source_id: str
    period: str
    sha256: str
    manifest_sha256: str


@dataclass(frozen=True)
class Weights:
    rows: tuple[Weight, ...]
    provenance: Provenance


def read_parameters(path: Path) -> PopulationParameters:
    """Hash canonical JSON of this family's closed entries, as employment does."""
    try:
        data = path.read_bytes()
        tree = yaml.compose(data)
        if isinstance(tree, yaml.MappingNode):
            keys = [node.value for node, _ in tree.value if node.value == KEY]
            if len(keys) > 1:
                raise WorldRefusal("duplicate_calibration")
        raw = yaml.safe_load(data)
    except WorldRefusal:
        raise
    except (OSError, ValueError, yaml.YAMLError):
        raise WorldRefusal("missing_calibration") from None
    if not isinstance(raw, dict):
        raise WorldRefusal("invalid_calibration")
    # S4-T03 owns this sibling entry; it is never a population-weight input.
    if any(str(key).startswith("pop.") and key not in CLOSED_POP for key in raw):
        raise WorldRefusal("unknown_calibration")
    if KEY not in raw:
        raise WorldRefusal("missing_calibration")
    entry = raw[KEY]
    if not isinstance(entry, dict) or set(entry) - {
        "status",
        "value",
        "range",
        "sweep",
        "source_ids",
        "source_keys",
        "kind",
        "rule",
    }:
        raise WorldRefusal("invalid_calibration")
    if entry.get("status") != "ANCHORED":
        raise WorldRefusal("invalid_calibration")
    if not entry.get("source_ids"):
        raise WorldRefusal("missing_calibration")
    if (
        entry.get("value") != SOURCE
        or entry.get("source_ids") != [SOURCE]
        or entry.get("kind") != "Public"
    ):
        raise WorldRefusal("input_reference")
    body = json.dumps({KEY: entry}, sort_keys=True, separators=(",", ":")).encode()
    return PopulationParameters(SOURCE, hashlib.sha256(body).hexdigest())


def _decimal(value: object) -> Decimal:
    if (
        not isinstance(value, str)
        or re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value) is None
    ):
        raise WorldRefusal("weight_value")
    return Decimal(value)


def read_weights(cache: Path, parameters: PopulationParameters) -> Weights:
    """Read only the manifest and its hashed collapsed file, with closed columns."""
    folder = cache / "grids"
    manifest = folder / "manifest.json"
    try:
        if not manifest.resolve().is_relative_to(cache.resolve()):
            raise WorldRefusal("weight_path")
    except (OSError, ValueError):
        raise WorldRefusal("weight_path") from None
    try:
        raw = json.loads(manifest.read_bytes())
    except (OSError, ValueError):
        raise WorldRefusal("weight_manifest") from None
    if not isinstance(raw, dict) or not isinstance(raw.get("collapsed"), dict):
        raise WorldRefusal("weight_manifest")
    item = raw["collapsed"]
    name = item.get("file")
    if (
        not isinstance(name, str)
        or not name
        or name in {".", ".."}
        or "/" in name
        or "\\" in name
    ):
        raise WorldRefusal("weight_path")
    path = folder / name
    try:
        if path.resolve().parent != cache.resolve() / "grids":
            raise WorldRefusal("weight_path")
        body = path.read_bytes()
    except (OSError, ValueError):
        raise WorldRefusal("weight_path") from None
    digest = hashlib.sha256(body).hexdigest()
    if digest != item.get("sha256"):
        raise WorldRefusal("weight_hash")
    try:
        doc = json.loads(body)
    except ValueError:
        raise WorldRefusal("weight_document") from None
    if not isinstance(doc, dict) or set(doc) != {
        "source_id",
        "period",
        "columns",
        "rows",
    }:
        raise WorldRefusal("weight_document")
    if doc["columns"] != COLUMNS:
        raise WorldRefusal("weight_columns")
    if (
        doc["source_id"] != parameters.source_id
        or item.get("source_id") != doc["source_id"]
    ):
        raise WorldRefusal("weight_source")
    period = doc["period"]
    if (
        not isinstance(period, str)
        or re.fullmatch(r"[0-9]{4}", period) is None
        or item.get("period") != period
    ):
        raise WorldRefusal("weight_period")
    if not isinstance(doc["rows"], list):
        raise WorldRefusal("weight_row")
    rows: list[Weight] = []
    seen: set[str] = set()
    for row in doc["rows"]:
        if not isinstance(row, list) or len(row) != len(COLUMNS):
            raise WorldRefusal("weight_row")
        key, lon, lat, value = row
        if not isinstance(key, str) or re.fullmatch(r"wa_[0-9]+_[0-9]+", key) is None:
            raise WorldRefusal("weight_key")
        if key in seen:
            raise WorldRefusal("weight_duplicate")
        seen.add(key)
        weight = _decimal(value)
        if weight < 0:
            raise WorldRefusal("weight_value")
        rows.append(Weight(key, _decimal(lon), _decimal(lat), weight))
    return Weights(
        tuple(rows),
        Provenance(parameters.source_id, period, digest, parameters.manifest_sha256),
    )


@dataclass(frozen=True)
class BaseWeight:
    zone: str
    cell: int
    kind: str
    weight: Decimal


@dataclass(frozen=True)
class BaseWeights:
    rows: tuple[BaseWeight, ...]
    total: Decimal
    left_out_count: int
    left_out_weight: Decimal
    provenance: Provenance


def base_weights(weights: Weights, frame: list[dict[str, object]]) -> BaseWeights:
    """Assign whole cells by the frame lookup; never substitute a neighbour."""
    from eii_custodian.publicdata.frame.grid import ownership_index, point_cell

    if not frame:
        raise WorldRefusal("weight_frame_empty")
    zones: dict[int, str] = {}
    for row in frame:
        cell = int(str(row["cell"]))
        if cell in zones:
            raise WorldRefusal("weight_frame_duplicate")
        zone = row.get("zone_code")
        if not isinstance(zone, str) or not zone:
            raise WorldRefusal("weight_frame_zone")
        zones[cell] = zone
    stored = ownership_index(frame)
    sums: dict[int, Decimal] = {}
    total = Decimal(0)
    left_out_weight = Decimal(0)
    left_out_count = 0
    with localcontext(Context(prec=MAX_PREC)):
        for weight_row in weights.rows:
            total += weight_row.weight
            owner = point_cell(float(weight_row.lon), float(weight_row.lat), stored)
            if owner is None:
                left_out_count += 1
                left_out_weight += weight_row.weight
            else:
                sums[owner] = sums.get(owner, Decimal(0)) + weight_row.weight
    return BaseWeights(
        tuple(
            BaseWeight(zones[cell], cell, "residence", sums[cell])
            for cell in sorted(sums)
        ),
        total,
        left_out_count,
        left_out_weight,
        weights.provenance,
    )
