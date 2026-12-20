"""Build ``pub_accident_zone`` from the selected accident snapshot.

The lead-reviewed file is ``accident_review.json`` beside the assembly review.
It is absent until the lead writes it. Absence confirms nothing and names no
zone code. The file's identity and body digest must be the selected snapshot's.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import TYPE_CHECKING

from .accidents import (
    AccidentReview,
    accident_zone_rows,
    split_zone_missing,
    zone_missing_report,
)
from .assembly import AssemblyError
from .fetch.snapshots import SnapshotError, read_snapshot, reviewed_selections, utc

if TYPE_CHECKING:
    from collections.abc import Mapping

    from .assembly_adapters import Production

TABLE_NAME = "pub_accident_zone"
REVIEW_NAME = "accident_review.json"
PHASE = "accident_zones"
PHASE_RECORD = "assembly/accident_zones.json"
_SOURCE_KEY = "accident"
_REVIEW_KEYS = frozenset({"crosswalk", "identity", "measure_confirmed", "sha256"})
_HEX = re.compile(r"[0-9a-f]{64}")
_ZONE_KEY = re.compile(r"0|[1-9][0-9]*")


def build_accident_zones(build: Production) -> dict[str, str]:
    """Write the zone table for the reviewed accident selection, or nothing."""
    entry = next((item for item in build.entries if item.key == _SOURCE_KEY), None)
    if entry is None:
        return {}
    try:
        identity = reviewed_selections(build.cache).get(_SOURCE_KEY)
    except SnapshotError:
        raise AssemblyError("accident_receipt_invalid") from None
    if identity is None:
        return {}
    try:
        snapshot = read_snapshot(build.cache / _SOURCE_KEY, identity)
    except (SnapshotError, OSError):
        raise AssemblyError("accident_receipt_invalid") from None
    verified_body_sha256 = snapshot.sha256
    review = _review(build.review / REVIEW_NAME, identity, verified_body_sha256)
    if review is None:
        review = AccidentReview(False, {})
    records = _records(snapshot.body)
    passed, missing = split_zone_missing(
        records, frozenset(name for name, _kind in entry.columns)
    )
    rows = accident_zone_rows(
        passed,
        review,
        _zone_codes(build.tables.get("zone")),
        frozenset(name for name, _kind in entry.columns),
        entry.source_id,
        _as_of(snapshot.sidecar.get("retrieved_utc")),
    )
    zone_missing = zone_missing_report(records, passed, missing)
    build.receipts[entry.key] = snapshot.sidecar
    build.selection_reads[entry.key] = (identity, verified_body_sha256)
    build.table(TABLE_NAME, rows, (entry.key,))
    return build.record(
        PHASE,
        {
            "state": "built",
            "method_version": "2",
            "identity": identity,
            "sha256": verified_body_sha256,
            "years": sorted(zone_missing),
            "zone_missing": zone_missing,
            "tables": {TABLE_NAME: build.tables[TABLE_NAME]},
        },
    )


def binding_agrees(cache: Path, started: Mapping[str, object]) -> None:
    """Refuse when the producer bound a different identity, digest or year list."""
    try:
        value = json.loads((cache / PHASE_RECORD).read_bytes())
    except (OSError, ValueError, UnicodeError):
        raise AssemblyError("accident_binding_disagreement") from None
    if not isinstance(value, dict):
        raise AssemblyError("accident_binding_disagreement")
    years = started.get("years")
    bound = value.get("years")
    if (
        value.get("identity") != started.get("identity")
        or value.get("sha256") != started.get("sha256")
        or not isinstance(years, list)
        or not isinstance(bound, list)
        or [str(year) for year in years] != [str(year) for year in bound]
    ):
        raise AssemblyError("accident_binding_disagreement")


def _review(path: Path, identity: str, digest: str) -> AccidentReview | None:
    if not path.exists():
        return None
    if path.is_symlink() or not path.is_file():
        raise AssemblyError("accident_review_invalid")
    try:
        value = json.loads(path.read_bytes())
    except (OSError, ValueError, UnicodeError):
        raise AssemblyError("accident_review_invalid") from None
    if not isinstance(value, dict) or set(value) != _REVIEW_KEYS:
        raise AssemblyError("accident_review_invalid")
    review_identity = value["identity"]
    review_digest = value["sha256"]
    confirmed = value["measure_confirmed"]
    if (
        not isinstance(review_identity, str)
        or _HEX.fullmatch(review_identity) is None
        or not isinstance(review_digest, str)
        or _HEX.fullmatch(review_digest) is None
        or type(confirmed) is not bool
    ):
        raise AssemblyError("accident_review_invalid")
    crosswalk = _crosswalk(value["crosswalk"])
    if review_identity != identity:
        raise AssemblyError("accident_review_stale")
    if review_digest != digest:
        raise AssemblyError("accident_review_foreign")
    return AccidentReview(confirmed, crosswalk)


def _crosswalk(value: object) -> dict[int, str]:
    if not isinstance(value, dict):
        raise AssemblyError("accident_review_invalid")
    result: dict[int, str] = {}
    for key, code in value.items():
        if (
            not isinstance(key, str)
            or _ZONE_KEY.fullmatch(key) is None
            or not isinstance(code, str)
            or code == ""
            or code.strip() != code
        ):
            raise AssemblyError("accident_review_invalid")
        result[int(key)] = code
    return result


def _records(body: bytes) -> list[object]:
    try:
        value = json.loads(body)
    except (ValueError, UnicodeError):
        raise AssemblyError("accident_record_invalid") from None
    if not isinstance(value, list):
        raise AssemblyError("accident_record_invalid")
    return value


def _zone_codes(rows: object) -> set[str]:
    if not isinstance(rows, list) or not rows:
        raise AssemblyError("accident_zone_table_missing")
    codes: set[str] = set()
    for row in rows:
        code = row.get("zone_code") if isinstance(row, dict) else None
        if not isinstance(code, str) or code == "":
            raise AssemblyError("accident_zone_table_missing")
        codes.add(code)
    return codes


def _as_of(stamp: object) -> str:
    try:
        return utc(stamp).date().isoformat()
    except (SnapshotError, TypeError, ValueError):
        raise AssemblyError("accident_as_of_invalid") from None
