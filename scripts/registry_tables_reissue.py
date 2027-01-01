"""Lead-shell offline registry-declaration reissue for closed snapshots and citations.

CACHE OUTPUT proposes pins without installing them. CACHE --check validates
selected receipts at their consumer boundaries and active citation rows.
Run only after another maker's approval; real caches are lead-shell only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.assembly_adapters import _fsq_manifest
from eii_custodian.publicdata.completeness import receipt_disagreement
from eii_custodian.publicdata.fetch.build import _write_citation
from eii_custodian.publicdata.fetch.checks import schema_failure
from eii_custodian.publicdata.fetch.kinds import _json_rows
from eii_custodian.publicdata.fetch.registry import Entry, RegistryError, load_registry
from eii_custodian.publicdata.fetch.snapshots import (
    Snapshot,
    SnapshotError,
    _dump,
    publish_file,
    read_snapshot,
)
from private_use_reissue import Unreadable, _check_selections

TABLES_KEYS = {
    "places_ovt": "release_tables",
    "places_ovt/part-00014": "release_tables",
    "bnd_geob": "release_tables",
    "bnd_hdx": "release_tables",
    "census_hh_type_2020": "release_tables",
    "sec_hr_comp_occ": "columns",
    "util_water": "columns",
    "hotel_segment": "columns",
}
CENSUS_KEY = "census_hh_type_2020"
CENSUS_TABLES = ["pub_census_night_people"]
CHECK_KEYS = TABLES_KEYS.keys() | {"bldg_ovt", "places_fsq/copy"}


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
    if reason != TABLES_KEYS[entry.key]:
        return "refused:" + reason
    value: object
    if reason == "columns":
        if not entry.columns:
            return "refused:columns_empty"
        rows = _json_rows(held.path.read_bytes())
        failure = schema_failure(entry, rows, entry.url)
        if failure is not None:
            column = failure.expected.split(":", 1)[0]
            return f"refused:columns_unproved:{failure.check}:{column}"
        value = [{"name": name, "type": kind} for name, kind in entry.columns]
    else:
        if entry.key == CENSUS_KEY and (
            held.sidecar.get("release_tables") != []
            or list(entry.release_tables) != CENSUS_TABLES
        ):
            return "refused:release_tables"
        value = list(entry.release_tables)
    side = dict(held.sidecar, **{reason: value})
    if reason := receipt_disagreement(entry, side, observed_periods=periods):
        return "refused:" + reason
    return Reissue(entry, held, side, hashlib.sha256(_dump(side)).hexdigest())


@dataclass(frozen=True)
class Citation:
    entry: Entry
    before: bytes
    side: dict[str, object]


def _citations(entries: Sequence[Entry]) -> list[Entry]:
    return sorted(
        (
            entry
            for entry in entries
            if entry.kind == "citation_only" and not entry.skip_reason
        ),
        key=lambda entry: entry.key,
    )


def _read_citation(cache: Path, entry: Entry) -> tuple[bytes, dict[str, object]]:
    try:
        body = (cache / entry.key / "citation.json").read_bytes()
    except OSError:
        raise Unreadable("citation_missing") from None
    try:
        side = json.loads(body)
    except (UnicodeError, json.JSONDecodeError):
        raise Unreadable("citation_invalid") from None
    if not isinstance(side, dict):
        raise Unreadable("citation_invalid")
    return body, side


def _citation_identity(entry: Entry, side: dict[str, object]) -> str:
    """Validate citation identity and observation time for both command forms."""
    if (
        side.get("key") != entry.key
        or side.get("source_id") != entry.source_id
        or side.get("kind") != entry.kind
        or side.get("fetch_mode") != "citation_only"
        or side.get("sha256") != "CITATION_ONLY"
        or not isinstance(side.get("retrieved_utc"), str)
        or not side["retrieved_utc"]
    ):
        return "citation_identity"
    try:
        stamp = datetime.fromisoformat(
            str(side["retrieved_utc"]).replace("Z", "+00:00")
        )
    except ValueError:
        raise Unreadable("citation_invalid") from None
    if stamp.tzinfo is None:
        raise Unreadable("citation_invalid")
    return ""


def _prepare_citation(cache: Path, entry: Entry) -> Citation | str:
    before, side = _read_citation(cache, entry)
    if reason := _citation_identity(entry, side):
        return "refused:" + reason
    if not receipt_disagreement(entry, side):
        return "already"
    return Citation(entry, before, side)


def _publish_citation(cache: Path, item: Citation) -> dict[str, object]:
    # Use the fetch writer's form and preserve the held observation time.
    _write_citation(item.entry, cache, str(item.side["retrieved_utc"]))
    after, side = _read_citation(cache, item.entry)
    if receipt_disagreement(item.entry, side):
        raise SnapshotError("reissue_unverified")
    return dict(
        key=item.entry.key,
        fields=sorted(
            name
            for name in item.side.keys() | side.keys()
            if item.side.get(name) != side.get(name)
        ),
        old_sha256=hashlib.sha256(item.before).hexdigest(),
        new_sha256=hashlib.sha256(after).hexdigest(),
    )


def _restore_citation(cache: Path, item: Citation) -> None:
    directory = cache / item.entry.key
    partial = directory / ".citation.json.partial"
    try:
        partial.write_bytes(item.before)
        partial.replace(directory / "citation.json")
    finally:
        partial.unlink(missing_ok=True)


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
    cache: Path,
    items: Sequence[Reissue],
    pins: dict[str, str],
    output: Path,
    citations: Sequence[Citation] = (),
) -> int:
    proposal = dict(pins)
    migration: list[dict[str, object]] = []
    written: list[Citation] = []
    created: list[Path] = []
    completed = output_created = False
    try:
        for citation in citations:
            written.append(citation)
            migration.append(_publish_citation(cache, citation))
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
                    field=TABLES_KEYS[key],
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
    except (SnapshotError, AssemblyError, OSError, Unreadable):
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
            for citation in reversed(written):
                _restore_citation(cache, citation)
    issued_items: Sequence[Reissue | Citation] = (*items, *citations)
    for issued_item in issued_items:
        print(f"key={issued_item.entry.key} result=reissued")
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
    citations: list[Citation] = []
    for entry in _citations(entries):
        try:
            citation = _prepare_citation(cache, entry)
        except Unreadable as error:
            print(f"key={entry.key} unreadable={error}")
            return 2
        if isinstance(citation, str):
            print(f"key={entry.key} result={citation}")
            refused |= citation.startswith("refused:")
        else:
            citations.append(citation)
    if refused:
        print("published=0")
        return 1
    return _publish(cache, items, pins, output, citations)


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
    for entry in _citations(entries):
        try:
            _, side = _read_citation(cache, entry)
            reason = _citation_identity(entry, side) or receipt_disagreement(
                entry, side
            )
        except Unreadable as error:
            print(f"key={entry.key} unreadable={error}")
            unreadable = True
            continue
        if reason:
            print(f"key={entry.key} reason={reason}")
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
