"""Compare assembly outputs after a scoped replay. Not part of the product.

Paths come from the assembly inventory and from the places files named by
Production.frame. A cache listing is never the source of the path set.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from eii_custodian.publicdata.assembly_inventory import INVENTORY
from eii_custodian.publicdata.frame.municipality_output import MUNICIPALITY_OUTPUT

KIND = "assembly_replay_scoped"
MISSING = "-"
_CHUNK = 1024 * 1024

# commit_files writes these five. Production.frame reads the same five.
_PLACES = (
    "places_s2_t06/build_report.json",
    "places_s2_t06/flagship_check.json",
    "places_s2_t06/place_points.json",
    "places_s2_t06/pub_place.jsonl",
    "places_s2_t06/pub_place_verification.jsonl",
)

# Outputs derived from review/verified_places.csv, review/flagship_candidates.yaml,
# review/licences/CDLA-Permissive-2.0.txt and places/review.py.
#
# build_places reads the verified-place rows and the flagship candidates.
# run_places_stage calls build_places and load_flagship_candidates, then
# commit_files writes the five places files.
# Production.frame re-reads those files, calls read_places, and record()
# writes assembly/frame.json with the pub_place tables and the file hashes.
# Production.spine_graph calls read_places and write_graph. write_graph writes
# assembly/graph/graph_node.parquet and assembly/graph/graph_edge.parquet.
# Production.fsq calls read_places and places_fsq assemble.build_places.
# record() then writes assembly/fsq.json.
# draw_tables reads the frame-phase pub_place rows. confidence is a ratio
# figure, so a places change changes the draw. Production.draw writes
# assembly/draw.json, assembly/draw_values.json and
# assembly/draw_review_values.json.
# write_reports copies that draw sheet to assembly/s2_t08_draw.json.
AFFECTED = frozenset(
    {
        *_PLACES,
        "assembly/draw.json",
        "assembly/draw_review_values.json",
        "assembly/draw_values.json",
        "assembly/frame.json",
        "assembly/fsq.json",
        "assembly/graph/graph_edge.parquet",
        "assembly/graph/graph_node.parquet",
        "assembly/s2_t08_draw.json",
    }
)


@dataclass(frozen=True)
class ComparedFile:
    """One assembly output and the two cache digests."""

    name: str
    status: str
    reference_sha256: str
    copy_sha256: str


@dataclass(frozen=True)
class Receipt:
    """The receipt fields this check decides on."""

    kind: object
    head: object
    tree: object
    replay_rc: object
    verdict: object


def assembly_output_names() -> tuple[str, ...]:
    """Return every compared path, sorted, from assembly code constants."""
    names = [path for item in INVENTORY for path in item.outputs]
    # Production.frame calls write_municipality_output on this path.
    names.append(MUNICIPALITY_OUTPUT.as_posix())
    names.extend(_PLACES)
    return tuple(sorted(set(names)))


def sha256_file(path: Path) -> str:
    """Return the SHA-256 hex digest of one file, without printing its bytes."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            block = handle.read(_CHUNK)
            if block == b"":
                break
            digest.update(block)
    return digest.hexdigest()


def compare_file(reference: Path, copy: Path, name: str) -> ComparedFile:
    """Hash one declared output in both caches."""
    ref_path = reference / name
    copy_path = copy / name
    if not ref_path.is_file():
        copy_hash = sha256_file(copy_path) if copy_path.is_file() else MISSING
        return ComparedFile(name, "missing_in_reference", MISSING, copy_hash)
    if not copy_path.is_file():
        return ComparedFile(name, "missing_in_copy", sha256_file(ref_path), MISSING)
    ref_hash = sha256_file(ref_path)
    copy_hash = sha256_file(copy_path)
    status = "equal" if ref_hash == copy_hash else "changed"
    return ComparedFile(name, status, ref_hash, copy_hash)


def repository_root() -> Path:
    """Return the clone root that holds this helper."""
    start = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        ["git", "-C", str(start), "rev-parse", "--show-toplevel"],
        check=True,
        capture_output=True,
        text=True,
    )
    return Path(result.stdout.strip())


def git_value(root: Path, revision: str) -> str:
    """Return one git revision parsed from the clone."""
    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", revision],
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def load_receipt(path: Path) -> Receipt | None:
    """Read the receipt fields, or None when the file is not a JSON object."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    return Receipt(
        kind=data.get("kind"),
        head=data.get("head"),
        tree=data.get("tree"),
        replay_rc=data.get("replay_rc"),
        verdict=data.get("verdict"),
    )


def receipt_reason(receipt: Receipt | None, head: str, tree: str) -> str | None:
    """Return the closed receipt failure, or None when the receipt matches."""
    if receipt is None:
        return "receipt_stale"
    if receipt.kind != KIND:
        return "receipt_wrong_kind"
    if receipt.head != head:
        return "receipt_stale"
    if receipt.tree != tree:
        return "receipt_stale"
    if type(receipt.replay_rc) is not int or receipt.replay_rc != 0:
        return "replay_failed"
    if receipt.verdict != "PASS":
        return "replay_failed"
    return None


def files_reason(rows: tuple[ComparedFile, ...]) -> str | None:
    """Return the closed file failure, or None when every change is allowed."""
    if any(row.status.startswith("missing_") for row in rows):
        return "output_missing"
    for row in rows:
        if row.status == "changed" and row.name not in AFFECTED:
            return "unexpected_change"
    return None


def format_row(row: ComparedFile) -> str:
    """One status line: name, status, reference digest, copy digest."""
    return f"{row.name} {row.status} {row.reference_sha256} {row.copy_sha256}"


def main(argv: list[str]) -> int:
    """Compare the two caches and the receipt. Exit 0 only when all hold."""
    if len(argv) != 4:
        print("usage")
        return 2
    reference = Path(argv[1])
    copy = Path(argv[2])
    rows = tuple(
        compare_file(reference, copy, name) for name in assembly_output_names()
    )
    for row in rows:
        print(format_row(row))
    root = repository_root()
    reason = receipt_reason(
        load_receipt(Path(argv[3])),
        git_value(root, "HEAD"),
        git_value(root, "HEAD^{tree}"),
    )
    if reason is None:
        reason = files_reason(rows)
    if reason is None:
        return 0
    print(reason)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
