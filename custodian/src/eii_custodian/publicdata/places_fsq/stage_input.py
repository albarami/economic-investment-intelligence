"""Read the selected dated FSQ copy for the places stage, without discovery."""

from __future__ import annotations

import json
import re
from pathlib import Path

import duckdb

from eii_custodian.publicdata.fetch.snapshots import SnapshotError, read_snapshot
from eii_custodian.publicdata.places import PlacesError
from eii_custodian.publicdata.places_fsq.constants import RELEASE_KEY
from eii_custodian.publicdata.places_fsq.errors import PlacesFsqError
from eii_custodian.publicdata.places_fsq.parse import ParsedRow, parse_file
from eii_custodian.publicdata.places_fsq.releases import validate_release


class _PathRefused(ValueError):
    pass


def local(root: Path, relative: str) -> Path:
    if root.is_symlink() or any(parent.is_symlink() for parent in root.parents):
        raise _PathRefused
    name = Path(relative)
    if (
        not relative
        or name.is_absolute()
        or ".." in name.parts
        or name.as_posix() != relative
        or relative == "."
    ):
        raise _PathRefused
    path = root / name
    if not path.resolve().is_relative_to(root.resolve()):
        raise _PathRefused
    current = root
    for part in name.parts:
        current = current / part
        if current.is_symlink():
            raise _PathRefused
    return path


def selected_rows(cache: Path, identity: str) -> tuple[tuple[ParsedRow, ...], str]:
    """Verify exactly one selected manifest and every listed file before parsing."""
    try:
        if re.fullmatch(r"[a-f0-9]{64}", identity) is None:
            raise ValueError
        matches = sorted(
            local(cache, RELEASE_KEY).glob(f"*/manifests/index/{identity}.json")
        )
        if len(matches) != 1:
            raise ValueError
        directory = matches[0].parent.parent
    except (_PathRefused, OSError, ValueError):
        raise PlacesError("places_fsq_manifest_missing") from None
    try:
        release = validate_release(directory.parent.name)
    except PlacesFsqError:
        raise PlacesError("places_fsq_release_invalid") from None
    try:
        manifest = json.loads(read_snapshot(directory, identity).body)
        if not isinstance(manifest, dict) or manifest.get("release") != release:
            raise ValueError
        files = manifest.get("files")
        if not isinstance(files, list):
            raise ValueError
        names: set[str] = set()
        for item in files:
            if not isinstance(item, dict):
                raise ValueError
            name, digest = item.get("name"), item.get("sha256")
            if not isinstance(name, str) or not name or name in names:
                raise ValueError
            if (
                not isinstance(digest, str)
                or re.fullmatch(r"[a-f0-9]{64}", digest) is None
            ):
                raise ValueError
            names.add(name)
    except (SnapshotError, OSError, ValueError, _PathRefused):
        raise PlacesError("places_fsq_manifest_missing") from None
    rows: list[ParsedRow] = []
    for item in files:
        rows.extend(_file_rows(cache, release, item["sha256"]))
    return tuple(rows), release


def _file_rows(cache: Path, release: str, digest: str) -> tuple[ParsedRow, ...]:
    try:
        snapshot = read_snapshot(local(cache, f"{RELEASE_KEY}/{release}/files"), digest)
        if snapshot.sha256 != digest:
            raise SnapshotError("snapshot_hash_mismatch")
    except (SnapshotError, OSError, _PathRefused):
        raise PlacesError("places_fsq_file_mismatch") from None
    try:
        return parse_file(snapshot.path)
    except (PlacesFsqError, OSError, ValueError, duckdb.Error):
        raise PlacesError("places_fsq_parse_refused") from None
