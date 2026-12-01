"""Offline handoff from the pinned register projection to the award archive."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import NoReturn

from eii_custodian.publicdata.fetch.snapshots import SnapshotError, publish_snapshot

from .bundle import Bundle, load_bundle
from .contracts import RegisterError, refuse
from .intake import read_file
from .provenance import Frame, digest

SOURCES = ("biz_register", "fc_register")
KEY = "{source}/projection"


def handoff_rows(bundle: Bundle, source: str) -> list[dict[str, str]]:
    """Keep every card in order, selecting exactly one stored name per card."""
    rows: list[dict[str, str]] = []
    for row in bundle.tables["pub_register_company"]:
        if row["source_id"] != source:
            continue
        name = row["name_en"]
        if not isinstance(name, str) or not name.strip():
            name = row["name_ar"]
        if not isinstance(name, str) or not name.strip():
            refuse("handoff_name_missing")
        registration = row["registration_number"]
        if not isinstance(registration, str) or not registration.strip():
            refuse("handoff_registration_missing")
        rows.append({"registration_number": registration, "name": name})
    return rows


def publish_handoff(cache: Path, bundle: Bundle) -> list[dict[str, str]]:
    """Archive the verified current projection with its source receipt chain."""
    if cache.is_symlink() or not cache.is_dir():
        refuse("handoff_cache_invalid")
    selections: list[dict[str, str]] = []
    for source in SOURCES:
        receipts = [
            entry
            for entry in bundle.receipts
            if entry["use"] == "current" and entry["receipt"]["source_id"] == source
        ]
        if len(receipts) != 1:
            refuse("handoff_receipt_missing")
        entry = receipts[0]
        sidecar = {
            field: entry["receipt"][field]
            for field in (
                "source_id",
                "publisher",
                "dataset",
                "licence_id",
                "licence_basis",
                "retrieved_utc",
            )
        }
        key = KEY.format(source=source)
        sidecar.update(
            key=key,
            projection_manifest_sha256=bundle.manifest_sha256,
            receipt_sha256=entry["receipt_sha256"],
        )
        body = json.dumps(
            handoff_rows(bundle, source),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        snapshot = publish_snapshot(cache / key, "json", body, sidecar)
        selections.append(
            {
                "key": key,
                "identity": snapshot.sha256,
                "format": "json_records",
                "registration_column": "registration_number",
                "name_column": "name",
            }
        )
    return selections


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        refuse("register_arguments")


def main(argv: list[str]) -> int:
    """Verify pinned inputs before publishing; print only selections or a reason."""
    try:
        parser = _Parser(description=__doc__)
        for flag in ("--bundle", "--pin", "--frame-cells", "--frame-sha256", "--cache"):
            parser.add_argument(flag, required=True)
        args = parser.parse_args(argv)
        body = read_file(Path(args.frame_cells), 32 * 1024 * 1024)
        if digest(body) != args.frame_sha256:
            refuse("frame_hash_mismatch")
        cells = json.loads(body)
        if (
            not isinstance(cells, list)
            or any(type(cell) is not int for cell in cells)
            or len(cells) != len(set(cells))
        ):
            refuse("frame_schema")
        frame = Frame(frozenset(cells))
        bundle = load_bundle(Path(args.bundle), Path(args.pin), frame.cells)
        selections = publish_handoff(Path(args.cache), bundle)
    except (RegisterError, SnapshotError) as error:
        print(str(error), file=sys.stderr)
        return 1
    except Exception:
        print("register_verification_failed", file=sys.stderr)
        return 1
    print(json.dumps(selections, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
