"""Places-stage paths, listings and partitions. Not part of the product.

Outputs of ``run_places_stage`` (stage.py) and ``commit_files`` (stage.py):
``_OUTPUTS`` is written under ``places_s2_t06/`` and nowhere else.
``render_place_rows`` writes ``pub_place.jsonl``.
``render_verification_rows`` writes ``pub_place_verification.jsonl``.
``_points`` and ``_district_points`` feed ``place_points.json``.
The dict in ``run_places_stage`` is ``build_report.json``.
``_check_text`` is ``flagship_check.json``. ``_manifest_sha`` fills
``manifest_sha256`` from ``places_s2_t06/areas/manifest.json``, not from review.
``_decision_against_file`` writes only inside a temporary directory.

``caveat_key`` is the constant ``CAVEAT_KEY`` in ``_points``, ``_district_points``,
``_check_text`` and the build-report dict. Review files cannot change it.
``manifest_sha256`` is the area manifest digest. Review files cannot change it.
``body.method`` in ``flagship_check.json`` is the constant ``METHOD``.
All rows in ``place_points.json`` are compared by ``source_id`` and
``record_key``, including every producer column. A point list
of a different length does not match. ``pub_place.jsonl`` keeps
``source_release`` and the other source columns (``place_id``, ``name``,
``category``, ``lon``, ``lat``, ``confidence``, ``source_provider``) for each
``place_id``, with identical membership. ``name_ar``, ``licence``, ``cell`` and ``merged_ids`` may
change. Verification rows may change. The build report's ``decision`` may
change. ``build-run.json`` is the cache run record the stage date is read from.

Review inputs, by the function that reads them:
``integrate._tag`` reads ``arabic_tag.txt``.
``load_attribution`` reads ``places_ovt_attribution.csv``.
``load_categories`` reads ``places_ovt_categories.csv``.
``load_showcase_gazetteer`` reads ``showcase_gazetteer.yaml``.
``load_showcase_areas`` reads ``showcase_areas.yaml``.
``run_places_stage`` reads ``verified_places.csv`` and ``flagship_candidates.yaml``.
``_decision_against_file`` reads ``flagship.yaml``.
``frame_grid`` reads ``municipality_names.csv`` and ``zone_crosswalk.csv``.
``district_aliases`` reads ``district_layer_aliases.csv``.
``greater_doha_keys`` reads ``greater_doha_municipalities.csv``.
``district_free_zones`` reads ``zones_without_districts.csv``.
``load_indicators`` reads ``population_indicators.csv``.

Cache inputs: ``reviewed_selections`` reads ``snapshot_pins.json``.
``FILE_KEYS`` names the places and building parts. ``RELEASE_KEY`` names the
fsq copy. ``ROAD_KEY`` names the road graph. ``FileAreaProvider`` and
``_manifest_sha`` read ``places_s2_t06/areas/``. ``district_aliases`` also
reads ``review/district_layer_aliases.csv`` in the cache.
``frame_grid`` reads the boundary, zone, district and population snapshots
through ``read_cached`` (``bnd_hdx``, ``bnd_zone_2020``, ``bnd_district_2020``,
``census_district_pop``, ``bnd_muni_2025``, ``pop_muni``). ``frame_grid`` with
``output=None`` writes nothing (its own docstring). ``areas_before_stage`` is
not called: ``produce_areas`` writes area files, and a completed cache already
holds the files the stage reads.

Downstream names come from ``assembly_inventory.INVENTORY`` items ``frame``,
``spine_graph``, ``fsq``, ``draw`` and ``gis_property_singles``, plus the draw
copy ``assembly/s2_t08_draw.json`` and ``MUNICIPALITY_OUTPUT``. The places
stage does not run those writers. ``assembly_reports`` keeps the frame
gazetteer and checks it again in ``gis_property_singles``.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from eii_custodian.publicdata.assembly_inventory import INVENTORY
from eii_custodian.publicdata.fetch.bounded import file_hash
from eii_custodian.publicdata.frame.municipality_output import MUNICIPALITY_OUTPUT
from eii_custodian.publicdata.places.stage import _OUTPUTS, PLACE_COLUMNS

REVIEW_INPUTS = (
    "custodian/publicdata/review/arabic_tag.txt",
    "custodian/publicdata/review/district_layer_aliases.csv",
    "custodian/publicdata/review/flagship.yaml",
    "custodian/publicdata/review/flagship_candidates.yaml",
    "custodian/publicdata/review/greater_doha_municipalities.csv",
    "custodian/publicdata/review/municipality_names.csv",
    "custodian/publicdata/review/places_ovt_attribution.csv",
    "custodian/publicdata/review/places_ovt_categories.csv",
    "custodian/publicdata/review/population_indicators.csv",
    "custodian/publicdata/review/showcase_areas.yaml",
    "custodian/publicdata/review/showcase_gazetteer.yaml",
    "custodian/publicdata/review/verified_places.csv",
    "custodian/publicdata/review/zone_crosswalk.csv",
    "custodian/publicdata/review/zones_without_districts.csv",
)

_DRAW_COPY = "assembly/s2_t08_draw.json"
_UNREACHED_ITEMS = ("frame", "spine_graph", "fsq", "draw", "gis_property_singles")
_PREFIXES = (
    "places_ovt/",
    "bldg_ovt/",
    "places_fsq/",
    "roads_osm/",
    "bnd_hdx/",
    "bnd_zone_2020/",
    "bnd_district_2020/",
    "census_district_pop/",
    "bnd_muni_2025/",
    "pop_muni/",
    "places_s2_t06/areas/",
)
_EXACT = frozenset(
    {
        "snapshot_pins.json",
        "review/district_layer_aliases.csv",
        "roads_osm",
        "build-run.json",
    }
)
_REGISTRY_KEY = "tree:custodian/publicdata/sources.yaml"
# PLACE_COLUMNS is the bound producer's schema. These four values are selected
# by its review readers; every remaining source-derived column is held.
_PLACE_REVIEW = frozenset({"name_ar", "licence", "cell", "merged_ids"})
_PLACE_HELD = tuple(column for column in PLACE_COLUMNS if column not in _PLACE_REVIEW)
_POINT_COLUMNS = frozenset({"source_id", "record_key", "lon", "lat", "caveat_key"})
_PROTECTED = {
    "places_s2_t06/build_report.json": frozenset({"caveat_key"}),
    "places_s2_t06/flagship_check.json": frozenset({"caveat_key", "manifest_sha256"}),
}
MISSING = "-"


class ContractError(Exception):
    """A closed listing or hash refusal."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def places_outputs() -> tuple[str, ...]:
    """Paths ``commit_files`` writes under ``places_s2_t06``."""
    return tuple(f"places_s2_t06/{name}" for name in _OUTPUTS)


def unreached_names() -> tuple[str, ...]:
    """Downstream files this proof does not run and does not call equal."""
    names = [
        path
        for item in INVENTORY
        if item.name in _UNREACHED_ITEMS
        for path in item.outputs
    ]
    names.append(_DRAW_COPY)
    names.append(MUNICIPALITY_OUTPUT.as_posix())
    return tuple(sorted(set(names)))


def is_cache_prerequisite(rel: str) -> bool:
    """True when the stage or ``frame_grid`` reads this cache-relative path."""
    if rel in places_outputs():
        return False
    if rel in _EXACT:
        return True
    return rel.startswith(_PREFIXES)


def classify(rel: str) -> str:
    """One closed class for a cache-relative path."""
    if rel in places_outputs():
        return "output"
    if rel in unreached_names():
        return "unreached"
    if is_cache_prerequisite(rel):
        return "prerequisite"
    if rel.startswith("places_s2_t06/"):
        return "unclassified"
    return "untouched"


def _files(root: Path) -> list[Path]:
    if root.is_symlink() or not root.is_dir():
        if root.is_symlink():
            raise ContractError("unsupported_layout")
        raise ContractError("cache_missing")
    found: list[Path] = []

    def _raise(error: OSError) -> None:
        raise error

    try:
        for dirpath, dirnames, filenames in os.walk(
            root, followlinks=False, onerror=_raise
        ):
            for name in [*dirnames, *filenames]:
                path = Path(dirpath) / name
                if path.is_symlink() or not (path.is_dir() or path.is_file()):
                    raise ContractError("unsupported_layout")
                if path.is_file():
                    found.append(path)
    except ContractError:
        raise
    except OSError as exc:
        raise ContractError("listing_failed") from exc
    return found


def _row(path: Path, root: Path) -> tuple[str, str]:
    rel = path.relative_to(root).as_posix()
    try:
        digest = file_hash(path)
        size = path.stat().st_size
    except OSError as exc:
        raise ContractError("hash_failed") from exc
    return rel, f"{digest} {size} {rel}"


def listing_bytes(root: Path, mode: str) -> bytes:
    """Deterministic listing. ``inputs`` omits places outputs; ``outputs`` keeps them."""
    outputs = set(places_outputs())
    rows: list[tuple[str, str]] = []
    for path in _files(root):
        rel, line = _row(path, root)
        is_output = rel in outputs
        if mode == "inputs" and is_output:
            continue
        if mode == "outputs" and not is_output:
            continue
        rows.append((rel, line))
    rows.sort()
    if not rows:
        return b""
    return ("".join(f"{line}\n" for _rel, line in rows)).encode("utf-8")


def listing_digest(root: Path, mode: str) -> str:
    """SHA-256 of ``listing_bytes``."""
    return hashlib.sha256(listing_bytes(root, mode)).hexdigest()


def input_map(repo: Path, cache: Path) -> dict[str, str]:
    """Hashes of review files and cache prerequisites. Absent review files are ``absent``."""
    found: dict[str, str] = {}
    for rel in REVIEW_INPUTS:
        path = repo / rel
        key = f"tree:{rel}"
        if path.is_symlink():
            raise ContractError("unsupported_layout")
        if not path.is_file():
            found[key] = "absent"
            continue
        try:
            found[key] = file_hash(path)
        except OSError as exc:
            raise ContractError("hash_failed") from exc
    for path in _files(cache):
        rel = path.relative_to(cache).as_posix()
        if is_cache_prerequisite(rel):
            try:
                found[f"cache:{rel}"] = file_hash(path)
            except OSError as exc:
                raise ContractError("hash_failed") from exc
    registry = repo / "custodian/publicdata/sources.yaml"
    if registry.is_symlink():
        raise ContractError("unsupported_layout")
    if not registry.is_file():
        raise ContractError("hash_failed")
    try:
        found[_REGISTRY_KEY] = file_hash(registry)
    except OSError as exc:
        raise ContractError("hash_failed") from exc
    return found


def protected_hold(name: str, reference: bytes, copy: bytes) -> bool:
    """True when every part review cannot change is still equal."""
    if name == "places_s2_t06/place_points.json":
        return _point_hold(reference, copy)
    if name == "places_s2_t06/pub_place.jsonl":
        return _place_hold(reference, copy)
    if name == "places_s2_t06/flagship_check.json":
        return _flagship_hold(reference, copy)
    keys = _PROTECTED.get(name)
    if keys is None:
        return True
    return _object_keys(reference, copy, keys)


def _json_value(data: bytes) -> object | None:
    try:
        return json.loads(data)
    except UnicodeDecodeError as exc:
        raise ContractError("parse_failed") from exc
    except json.JSONDecodeError:
        return None


def _object_keys(reference: bytes, copy: bytes, keys: frozenset[str]) -> bool:
    left = _json_value(reference)
    right = _json_value(copy)
    if not isinstance(left, dict) or not isinstance(right, dict):
        return False
    return all(left.get(key) == right.get(key) for key in keys)


def _point_hold(reference: bytes, copy: bytes) -> bool:
    left = _json_value(reference)
    right = _json_value(copy)
    if not isinstance(left, list) or not isinstance(right, list):
        return False
    if len(left) != len(right):
        return False
    return _buildings_match(left, right)


def _buildings_match(left: list[object], right: list[object]) -> bool:
    old = _building_index(left)
    new = _building_index(right)
    return old is not None and new is not None and old == new


def _building_index(rows: list[object]) -> dict[tuple[str, str], dict] | None:
    """Index ALL producer point rows by source/record, with their full schema.

    No membership change is exempted by this scoped comparison. The producer
    gets coordinates from source places/buildings or reviewed district members;
    the proof withholds credit if those identities or coordinates change.
    """
    found = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != _POINT_COLUMNS:
            return None
        source, record = row.get("source_id"), row.get("record_key")
        if not isinstance(source, str) or not isinstance(record, str):
            return None
        key = (source, record)
        if key in found:
            return None
        found[key] = row
    return found


def _place_hold(reference: bytes, copy: bytes) -> bool:
    left = _jsonl(reference)
    right = _jsonl(copy)
    if left is None or right is None:
        return False
    if any(
        set(row) != set(PLACE_COLUMNS) or not isinstance(row.get("source_release"), str)
        for row in [*left, *right]
    ):
        return False
    allowed = {row.get("source_release") for row in left}
    if any(row.get("source_release") not in allowed for row in right):
        return False
    left_by = _by_place(left)
    right_by = _by_place(right)
    if left_by is None or right_by is None:
        return False
    if set(left_by) != set(right_by):
        return False
    for key in left_by:
        for field in _PLACE_HELD:
            if (
                field not in left_by[key]
                or field not in right_by[key]
                or left_by[key][field] != right_by[key][field]
            ):
                return False
    return True


def _jsonl(data: bytes) -> list[dict[str, object]] | None:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ContractError("parse_failed") from exc
    rows: list[dict[str, object]] = []
    for line in text.splitlines():
        if line == "":
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            return None
        if not isinstance(item, dict):
            return None
        rows.append(item)
    return rows


def _by_place(rows: list[dict[str, object]]) -> dict[str, dict[str, object]] | None:
    found: dict[str, dict[str, object]] = {}
    for row in rows:
        key = row.get("place_id")
        if not isinstance(key, str) or key in found:
            return None
        found[key] = row
    return found


def _flagship_hold(reference: bytes, copy: bytes) -> bool:
    keys = _PROTECTED["places_s2_t06/flagship_check.json"]
    if not _object_keys(reference, copy, keys):
        return False
    left = _json_value(reference)
    right = _json_value(copy)
    if not isinstance(left, dict) or not isinstance(right, dict):
        return False
    return _body_method(left) == _body_method(right)


def _body_method(payload: dict[str, object]) -> object:
    body = payload.get("body")
    if not isinstance(body, dict):
        return None
    return body.get("method")
