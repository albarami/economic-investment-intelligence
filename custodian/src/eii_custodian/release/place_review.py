"""Pinned local place checks for fresh and held Public frames."""

from __future__ import annotations

import csv
import io
from hashlib import sha256
from pathlib import Path
from typing import Any

from eii_custodian.publicdata.assembly_error import AssemblyError
from eii_custodian.publicdata.assembly_io import bound_files
from eii_custodian.publicdata.fetch.private_use import released_licence_id
from eii_custodian.publicdata.fetch.registry import registry_path

# PUB-53/PUB-54. This local review is a release input, never a fetch entry.
PLACE_REVIEW_KEY = "verified_places"
VERIFICATION_TABLE = "pub_place_verification"
PLACE_REVIEW_PATH = registry_path().parent / "review" / "verified_places.csv"
_REVIEW_BLOB = (
    "https://github.com/albarami/economic-investment-intelligence/blob/"
    "8461307b783c61e0275a31b86bb3add065a578c0/"
)
PLACE_REVIEW: dict[str, Any] = {
    "key": PLACE_REVIEW_KEY,
    "source_id": PLACE_REVIEW_KEY,
    "kind": "reviewed_config",
    "title_en": "Economic Investment Intelligence place verification register (PUB-53/PUB-54)",
    "publisher": "Economic Investment Intelligence (project review)",
    "fetch_url": _REVIEW_BLOB + "custodian/publicdata/review/verified_places.csv",
    "licence_id": "All rights reserved",
    "licence_basis": "dataset",
    "terms_url": _REVIEW_BLOB + "LICENSE",
    "terms_words": (
        "No permission is granted to use, copy, modify or distribute this repository "
        "or any part of it without prior written permission from the copyright holder."
    ),
    "terms_read_on": "2026-12-22",
    # The tracked file's publication instant. Each check keeps its own date.
    "retrieved_utc": "2026-12-11T06:21:52Z",
    "sha256": "bea9110aa6d371b442a1f964391909e561db1b481905f6126869c9de064256c1",
    "commit_allowed": False,
}


def place_review_body(rows: list[dict[str, Any]]) -> bytes:
    """Check the staged bases and all six fields against the same pinned bytes."""
    from eii_custodian.release import pinned

    from ..publicdata.places.review import ACCEPTED_SOURCES, VERIFIED_COLUMNS

    path = PLACE_REVIEW_PATH
    with (
        pinned.root(path.parent, "assembly_path_invalid") as root,
        pinned.target(root, path.name, create=False) as leaf,
    ):
        body = pinned.read(leaf)
    if body is None or sha256(body).hexdigest() != PLACE_REVIEW["sha256"]:
        raise AssemblyError("assembly_input_refused")
    if not isinstance(rows, list) or any(
        not isinstance(row, dict)
        or not isinstance(row.get("source_id"), str)
        or row["source_id"] not in ACCEPTED_SOURCES
        for row in rows
    ):
        raise ValueError("lineage_inputs_incomplete")
    # The stage preserves the loader's file order and trims each field.
    reader = csv.DictReader(io.StringIO(body.decode("utf-8"), newline=""))
    columns = (*VERIFIED_COLUMNS[:-1], "source_id")
    if [tuple(row.get(field) for field in columns) for row in rows] != [
        tuple(item[field].strip() for field in VERIFIED_COLUMNS) for item in reader
    ]:
        raise ValueError("lineage_table_mismatch")
    return body


def stage_place_review(cache: Path, body: bytes) -> dict[str, str]:
    """Publish only absent files. Reuse a held pair only after checking both."""
    from eii_core.manifest import canonical_json
    from eii_custodian.release import pinned

    files = {}
    with pinned.root(cache, "assembly_path_invalid") as root:
        for name, content in (
            ("reviewed_config/verified_places.csv", body),
            (
                "reviewed_config/verified_places.meta.json",
                canonical_json(PLACE_REVIEW).encode(),
            ),
        ):
            with pinned.target(root, name) as leaf:
                if leaf.identity is None:
                    with pinned.publish(leaf, replace=False) as stream:
                        stream.write(content)
                files[name] = sha256(content).hexdigest()
    bound_files(cache, files)
    return files


def bind_place_review(data: dict[str, Any]) -> None:
    """Extend only the release frame. Fetch completeness still audits Overture."""
    data["source_chain"][PLACE_REVIEW_KEY] = source_link(PLACE_REVIEW)
    bindings = data["table_sources"]
    bindings[VERIFICATION_TABLE].append(PLACE_REVIEW_KEY)
    if "source_tables" in data:
        data["source_tables"].setdefault(PLACE_REVIEW_KEY, []).append(
            VERIFICATION_TABLE
        )
    else:
        inverse: dict[str, list[str]] = {}
        for name, keys in bindings.items():
            for key in keys:
                inverse.setdefault(key, []).append(name)
        data["source_tables"] = inverse


def source_link(receipt: dict[str, Any], *, terms: bool = True) -> dict[str, Any]:
    fields: tuple[str, ...] = (
        "source_id",
        "publisher",
        "licence_id",
        "licence_basis",
        "retrieved_utc",
        "sha256",
        "fetch_url",
    )
    # Terms travel with the source-bearing phase records. The frozen draw
    # envelopes keep their historical source-chain bytes.
    if terms:
        fields += ("terms_words", "terms_read_on")
    return {
        field: released_licence_id(receipt, "")
        if field == "licence_id"
        else receipt.get(field, "")
        for field in fields
    }
