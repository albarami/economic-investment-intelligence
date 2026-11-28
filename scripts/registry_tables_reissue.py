"""Lead-shell offline release_tables reissue for two held places snapshots.

CACHE OUTPUT proposes pins without installing them. CACHE --check validates
selected receipts at the dedicated places/buildings reader boundaries.
Run only after another maker's approval; real caches are lead-shell only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.assembly_adapters import _fsq_manifest
from eii_custodian.publicdata.completeness import receipt_disagreement
from eii_custodian.publicdata.fetch.registry import Entry, RegistryError, load_registry
from eii_custodian.publicdata.fetch.snapshots import (
    Snapshot,
    SnapshotError,
    _dump,
    publish_file,
    read_snapshot,
)
from private_use_reissue import Unreadable, _check_selections

TABLES_KEYS = frozenset({"places_ovt", "places_ovt/part-00014"})
CHECK_KEYS = TABLES_KEYS | {"bldg_ovt", "places_fsq/copy"}


def _directory(cache: Path, key: str) -> Path:
    # assembly_adapters.Production.reviewed_selections reads parent listings
    # from KEY/listing; this exemption applies only to the two parent keys.
    return cache / key / "listing" if key in {"places_ovt", "bldg_ovt"} else cache / key


def _read(
    cache: Path, key: str, identity: str
) -> tuple[Snapshot, tuple[str, str] | None]:
    if key == "places_fsq/copy":
        # assembly_adapters._fsq_manifest resolves the selected dated manifest;
        # assembly_reports.observed_periods supplies its release as both bounds.
        held, release = _fsq_manifest(cache, key, identity)
        return held, (release, release)
    return read_snapshot(_directory(cache, key), identity), None


@dataclass(frozen=True)
class Reissue:
    entry: Entry
    held: Snapshot
    side: dict[str, object]
    identity: str


def _prepare(cache: Path, entry: Entry, identity: str) -> Reissue | str:
    held, periods = _read(cache, entry.key, identity)
    reason = receipt_disagreement(entry, held.sidecar, observed_periods=periods)
    if not reason:
        return "already"
    if reason != "release_tables":
        return "refused:" + reason
    side = dict(held.sidecar, release_tables=list(entry.release_tables))
    if reason := receipt_disagreement(entry, side, observed_periods=periods):
        return "refused:" + reason
    return Reissue(entry, held, side, hashlib.sha256(_dump(side)).hexdigest())


def _publication_paths(directory: Path, item: Reissue) -> tuple[Path, ...]:
    """Exactly the immutable receipt, index and check event the helper writes."""
    day = item.held.receipt_path.parent.name
    check = dict(
        item.side,
        identity=item.identity,
        sha256=item.held.sha256,
        bytes=item.held.path.stat().st_size,
    )
    check_hash = hashlib.sha256(_dump(check)).hexdigest()
    return (
        directory / day / f"{item.identity}.meta.json",
        directory / "index" / f"{item.identity}.json",
        directory / "checks" / f"{check_hash}.json",
    )


def _publish(
    cache: Path, items: Sequence[Reissue], pins: dict[str, str], output: Path
) -> int:
    proposal = dict(pins)
    migration = []
    created: list[Path] = []
    completed = output_created = False
    try:
        for item in items:
            key = item.entry.key
            directory = _directory(cache, key)
            created.extend(
                path
                for path in _publication_paths(directory, item)
                if not path.exists()
            )
            issued = publish_file(
                directory,
                item.held.path.name.split(".", 1)[1],
                item.held.path,
                item.side,
                identity=item.identity,
            )
            selected, _ = _read(cache, key, item.identity)
            if (
                issued.sha256 != item.held.sha256
                or hashlib.sha256(issued.receipt_path.read_bytes()).hexdigest()
                != item.identity
                or receipt_disagreement(item.entry, selected.sidecar)
            ):
                print(f"key={key} result=refused:reissue_unverified")
                return 1
            proposal[key] = item.identity
            migration.append(
                dict(
                    key=key,
                    old_identity=pins[key],
                    new_identity=item.identity,
                    field="release_tables",
                    body_sha256=item.held.sha256,
                )
            )
        with output.open("x", encoding="utf-8") as stream:
            output_created = True
            stream.write(
                json.dumps(
                    dict(pins=proposal, migration=migration), indent=2, sort_keys=True
                )
                + "\n"
            )
        completed = True
    except (SnapshotError, AssemblyError, OSError):
        print("result=refused:reissue_unverified")
        return 1
    finally:
        if not completed:
            if output_created:
                output.unlink()
            # L-2665: on refusal undo only this invocation's new publications;
            # never remove or modify any pre-existing receipt/index/check/body.
            for path in reversed(created):
                path.unlink(missing_ok=True)
    for item in items:
        print(f"key={item.entry.key} result=reissued")
    print(f"published={len(migration)}")
    return 0


def reissue(cache: Path, entries: Sequence[Entry], output: Path) -> int:
    """Preflight the whole closed batch before publishing any receipt."""
    if output.resolve().is_relative_to(cache.resolve()):
        print("refused=output_in_cache")
        return 2
    if output.exists():
        print("refused=output_exists")
        return 2
    rows = {row.key: row for row in entries}
    try:
        pins, _ = _check_selections(cache, None)
    except Unreadable as error:
        print(f"selections unreadable={error}")
        return 2
    items: list[Reissue] = []
    refused = False
    for key in sorted(TABLES_KEYS):
        if key not in rows or key not in pins:
            print(f"key={key} unreadable=selection_missing")
            return 2
        try:
            result = _prepare(cache, rows[key], pins[key])
        except (SnapshotError, AssemblyError, OSError):
            print(f"key={key} unreadable=snapshot_missing")
            return 2
        if isinstance(result, str):
            print(f"key={key} result={result}")
            refused |= result.startswith("refused:")
        else:
            items.append(result)
    if refused:
        print("published=0")
        return 1
    return _publish(cache, items, pins, output)


def check(cache: Path, entries: Sequence[Entry], expected: str | None = None) -> int:
    """Validate every dedicated selection using its actual consumer path."""
    try:
        pins, digest = _check_selections(cache, expected)
    except Unreadable as error:
        print(f"selections unreadable={error}")
        return 2
    print(f"selection_sha256={digest}")
    rows = {row.key: row for row in entries}
    refused = unreadable = False
    for key in sorted(CHECK_KEYS):
        # assembly_adapters.Production.reviewed_selections requires selections
        # for active dedicated entries; no unpinned dedicated key is exempted.
        if key not in pins or key not in rows:
            print(f"key={key} unreadable=selection_missing")
            unreadable = True
            continue
        try:
            held, periods = _read(cache, key, pins[key])
        except (SnapshotError, AssemblyError, OSError):
            print(f"key={key} unreadable=snapshot_missing")
            unreadable = True
            continue
        reason = receipt_disagreement(rows[key], held.sidecar, observed_periods=periods)
        if reason:
            print(f"key={key} reason={reason}")
            refused = True
    return 2 if unreadable else int(refused)


def main(argv: Sequence[str] | None = None) -> int:
    """Explicit cache, optional fixture registry, and exactly one command form."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--expect-selection-sha256")
    parser.add_argument("--registry", type=Path)
    args = parser.parse_args(argv)
    if args.check == (args.output is not None):
        parser.error("give exactly one of OUTPUT or --check")
    if args.expect_selection_sha256 is not None and not args.check:
        parser.error("--expect-selection-sha256 requires --check")
    try:
        entries = load_registry(args.registry)
    except RegistryError:
        print("refused=registry_invalid")
        return 2
    if args.check:
        return check(args.cache, entries, args.expect_selection_sha256)
    return reissue(args.cache, entries, args.output)


if __name__ == "__main__":
    raise SystemExit(main())
