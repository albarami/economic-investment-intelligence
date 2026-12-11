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
Every column of ``pub_place.jsonl`` and ``pub_place_verification.jsonl`` can
change: ``build_places`` (``_keep``, ``_verifications``, ``_flagship``) reads
``verified_places.csv``, the category and attribution tables, showcase areas
and flagship candidates.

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
import os
from pathlib import Path

from eii_custodian.publicdata.assembly_inventory import INVENTORY
from eii_custodian.publicdata.fetch.bounded import file_hash
from eii_custodian.publicdata.frame.municipality_output import MUNICIPALITY_OUTPUT
from eii_custodian.publicdata.places.stage import _OUTPUTS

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
    }
)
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
    return found


def protected_hold(name: str, reference: bytes, copy: bytes) -> bool:
    """True when every part review cannot change is still equal."""
    if name == "places_s2_t06/place_points.json":
        return _point_caveats(reference, copy)
    keys = _PROTECTED.get(name)
    if keys is None:
        return True
    return _object_keys(reference, copy, keys)


def _object_keys(reference: bytes, copy: bytes, keys: frozenset[str]) -> bool:
    import json

    try:
        left = json.loads(reference)
        right = json.loads(copy)
    except json.JSONDecodeError:
        return False
    if not isinstance(left, dict) or not isinstance(right, dict):
        return False
    return all(left.get(key) == right.get(key) for key in keys)


def _point_caveats(reference: bytes, copy: bytes) -> bool:
    import json

    try:
        left = json.loads(reference)
        right = json.loads(copy)
    except json.JSONDecodeError:
        return False
    if not isinstance(left, list) or not isinstance(right, list):
        return False
    for old, new in zip(left, right, strict=False):
        if not isinstance(old, dict) or not isinstance(new, dict):
            return False
        if old.get("caveat_key") != new.get("caveat_key"):
            return False
    return True
