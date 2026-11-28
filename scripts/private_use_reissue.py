"""Lead-shell, offline decision 0135 reissue proposal and selected-receipt check.

`CACHE OUTPUT` reissues each of the eleven listed keys' currently selected
original-format receipt in the private format, for the same held bytes, and
writes a pin proposal with a migration record to a new file outside CACHE. It
never installs or changes a pin, an old receipt, an index row or a body.

`CACHE --check` mirrors the assembly's registry/selection admission predicate
after the company-web filter, then applies read_cached validation to its owned
selections: exit 0 when all pass, 1 on disagreement and 2 on unreadable input.

Output holds keys, field names, closed reasons and counts, never a value.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

from eii_custodian.publicdata.assembly_native import NATIVE_SOURCES
from eii_custodian.publicdata.confirm_s2_t13 import (
    Confirmation,
    load_confirmation,
    own_run_pending,
)
from eii_custodian.publicdata.fetch.own_run import (
    is_own_run_entry,
    is_tender_entry,
    own_run_cache,
)
from eii_custodian.publicdata.fetch.private_use import (
    PRIVATE_USE_KEYS,
    PRIVATE_USE_MARKER,
    REGISTRY_FIELD,
    apply_private_use_licence,
)
from eii_custodian.publicdata.fetch.registry import Entry, RegistryError, load_registry
from eii_custodian.publicdata.fetch.snapshots import (
    Snapshot,
    SnapshotError,
    publish_snapshot,
    read_snapshot,
    reviewed_selections,
)
from eii_custodian.publicdata.frame.build import check_receipt_fields
from eii_custodian.publicdata.frame.checks import FrameError

# The assembly reads these selections through their own dedicated readers
# (assembly_adapters.Production.reviewed_selections), not through read_cached.
DEDICATED_KEYS = frozenset({"places_fsq/copy", "places_ovt", "bldg_ovt"})
EVIDENCE_SOURCES = frozenset({"fdi_projects", "investqa_pages"})
CONFIRMATION_FILE = (
    Path(__file__).resolve().parents[1]
    / "custodian/publicdata/review/s2_t13_confirmation.yaml"
)


class Unreadable(Exception):
    """A selection that cannot be read or names a key the assembly refuses."""


def _source_cache(cache: Path, entry: Entry) -> Path:
    return own_run_cache(cache) if is_own_run_entry(entry) else cache


def _reader_reason(cache: Path, entry: Entry, identity: str) -> str:
    """read_cached's own validation of one selection; its closed reason or ''."""
    source_cache = _source_cache(cache, entry)
    try:
        selected = read_snapshot(source_cache / entry.key, identity)
    except (SnapshotError, OSError) as error:
        reason = str(error) if isinstance(error, SnapshotError) else "snapshot_missing"
        raise Unreadable(reason) from None
    try:
        check_receipt_fields(entry, selected.sidecar)
    except FrameError as error:
        return str(error).removeprefix(entry.source_id + ": ")
    return ""


def _is_private(side: dict[str, object]) -> bool:
    return side.get("licence_id") == PRIVATE_USE_MARKER or REGISTRY_FIELD in side


def _reissue_receipt(entry: Entry, held: Snapshot) -> tuple[dict[str, object], str]:
    side = apply_private_use_licence(entry, dict(held.sidecar))
    receipt = (json.dumps(side, sort_keys=True, ensure_ascii=True) + "\n").encode()
    return side, hashlib.sha256(receipt).hexdigest()


def _classify(
    cache: Path, entry: Entry, selections: dict[str, str]
) -> tuple[str, Snapshot | None]:
    identity = selections.get(entry.key)
    if identity is None:
        return "not_selected", None
    try:
        held = read_snapshot(cache / entry.key, identity)
    except (SnapshotError, OSError) as error:
        reason = str(error) if isinstance(error, SnapshotError) else "snapshot_missing"
        raise Unreadable(reason) from None
    if _is_private(held.sidecar):
        reason = _reader_reason(cache, entry, identity)
        return ("already", None) if not reason else ("refused:" + reason, None)
    # The original format: every field but the licence agrees as read_cached
    # requires; the licence is the one field the reissue replaces.
    held_licence = held.sidecar.get("licence_id")
    if not isinstance(held_licence, str):
        return "refused:receipt licence_id mismatch", None
    reason = _reader_reason(cache, replace(entry, licence_id=held_licence), identity)
    return ("reissue", held) if not reason else ("refused:" + reason, None)


def reissue(cache: Path, entries: Sequence[Entry], output: Path) -> int:
    """Publish private-format receipts for the eleven keys and propose pins."""
    if output.resolve().is_relative_to(cache.resolve()):
        print("refused=output_in_cache")
        return 2
    if output.exists():
        print("refused=output_exists")
        return 2
    rows = {entry.key: entry for entry in entries}
    try:
        selections = reviewed_selections(cache)
    except SnapshotError as error:
        print(f"selections unreadable={error}")
        return 2
    outcomes: dict[str, tuple[str, Snapshot | None]] = {}
    for key in sorted(PRIVATE_USE_KEYS):
        if key not in rows:
            print(f"key={key} result=unregistered")
            return 2
        try:
            outcomes[key] = _classify(cache, rows[key], selections)
        except Unreadable as error:
            print(f"key={key} result=unreadable:{error}")
            return 2
    for key, (result, _) in outcomes.items():
        print(f"key={key} result={'reissued' if result == 'reissue' else result}")
    if any(result.startswith("refused:") for result, _ in outcomes.values()):
        print("published=0")
        return 1
    proposal = dict(selections)
    migration = []
    for key, (result, held) in outcomes.items():
        if result != "reissue" or held is None:
            continue
        side, identity = _reissue_receipt(rows[key], held)
        extension = held.path.name.split(".", 1)[1]
        issued = publish_snapshot(
            cache / key, extension, held.body, side, identity=identity
        )
        if (
            issued.sha256 != held.sha256
            or hashlib.sha256(issued.receipt_path.read_bytes()).hexdigest() != identity
            or _reader_reason(cache, rows[key], identity)
        ):
            print(f"key={key} result=refused:reissue_unverified")
            return 1
        proposal[key] = identity
        migration.append(
            {
                "key": key,
                "old_identity": selections[key],
                "new_identity": identity,
                "utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
        )
    body = json.dumps(
        {"pins": proposal, "migration": migration}, indent=2, sort_keys=True
    )
    with output.open("x", encoding="utf-8") as stream:
        stream.write(body + "\n")
    print(f"published={len(migration)}")
    return 0


def _admitted(entries: Sequence[Entry]) -> set[str]:
    """Mirror fetch/build.py build()'s company_web filter before assembly admission."""
    entries = tuple(e for e in entries if e.kind != "company_web")
    keys = {entry.key for entry in entries}
    return keys | {
        e.key + "/evidence" for e in entries if e.source_id in EVIDENCE_SOURCES
    }


def _check_selections(cache: Path, expected: str | None) -> tuple[dict[str, str], str]:
    """Validate and fingerprint the same single read of the pins bytes."""
    path = cache / "snapshot_pins.json"
    if not path.exists():
        raise Unreadable("selection_absent")
    try:
        body = path.read_bytes()
        row = json.loads(body)
    except (OSError, ValueError):
        raise Unreadable("snapshot_index_invalid") from None
    if not isinstance(row, dict):
        raise Unreadable("snapshot_index_invalid")
    if any(
        not isinstance(v, str) or re.fullmatch(r"[a-f0-9]{64}", v) is None
        for v in row.values()
    ):
        raise Unreadable("snapshot_selection_invalid")
    if not row:
        raise Unreadable("selection_empty")
    digest = hashlib.sha256(body).hexdigest()
    if expected is not None and digest != expected:
        raise Unreadable("selection_not_intended")
    return row, digest


def _skipped(entry: Entry) -> bool:
    """The command's existing dedicated-reader and unused-entry skip class."""
    return bool(
        entry.key in DEDICATED_KEYS
        or entry.source_id in NATIVE_SOURCES
        or entry.skip_reason
        or entry.kind in {"besttime", "citation_only"}
    )


def _pin_exempt(entry: Entry, confirmation: Confirmation | None) -> bool:
    """Only own_run_pending or excluded company-web needs no main pin.

    assembly_adapters.Production.reviewed_selections permits own_run_pending;
    fetch.build excludes company_web, assembly_reports accounts for its absence.
    Selected entries still receive every existing check.
    """
    return entry.kind == "company_web" or (
        confirmation is not None and own_run_pending(confirmation, entry, None)
    )


def check(
    cache: Path,
    entries: Sequence[Entry],
    expected: str | None = None,
    *,
    confirmation_file: Path = CONFIRMATION_FILE,
) -> int:
    """Mirror assembly registry/selection admission after its company-web filter, then validate owned receipts."""
    rows = {entry.key: entry for entry in entries}
    try:
        selections, digest = _check_selections(cache, expected)
    except Unreadable as error:
        print(f"selections unreadable={error}")
        return 2
    try:
        confirmation = (
            load_confirmation(confirmation_file)
            if any(is_own_run_entry(entry) for entry in entries)
            else None
        )
        exempt = {entry.key for entry in entries if _pin_exempt(entry, confirmation)}
    except Exception:
        print("selections unreadable=confirmation_invalid")
        return 2
    print(f"selection_sha256={digest}")
    admitted = _admitted(entries)
    counts = dict(checked=0, passed=0, refused=0, unreadable=0, skipped=0, missing=0)
    blocked: set[str] = set()
    for required in entries:
        missing_key = None
        if is_tender_entry(required) and not is_own_run_entry(required):
            print(f"key={required.key} unreadable=snapshot_selection_invalid")
            counts["unreadable"] += 1
            blocked.add(required.key)
            continue
        active = not (
            required.skip_reason or required.kind in {"besttime", "citation_only"}
        )
        if required.key not in selections and active and required.key not in exempt:
            missing_key = required.key
        elif (
            required.key in selections
            and active
            and required.source_id in EVIDENCE_SOURCES
            and required.key + "/evidence" not in selections
        ):
            missing_key = required.key + "/evidence"
        if missing_key is not None:
            print(f"key={missing_key} unreadable=selection_missing")
            counts["unreadable"] += 1
            counts["missing"] += 1
            blocked.add(required.key)
    for key in sorted(selections):
        if key in blocked:
            continue
        entry = rows.get(key)
        if key not in admitted:
            print(f"key={key} unreadable=unknown_key")
            counts["unreadable"] += 1
            continue
        if entry is None or _skipped(entry):
            counts["skipped"] += 1
            continue
        counts["checked"] += 1
        try:
            reason = _reader_reason(cache, entry, selections[key])
        except Unreadable as error:
            print(f"key={key} unreadable={error}")
            counts["unreadable"] += 1
            continue
        if reason:
            print(f"key={key} refused={reason}")
            counts["refused"] += 1
        else:
            counts["passed"] += 1
    print(" ".join(f"{name}={value}" for name, value in counts.items()))
    if counts["unreadable"]:
        return 2
    return 1 if counts["refused"] else 0


def main(argv: Sequence[str] | None = None) -> int:
    """Explicit cache and either an output path or --check."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--expect-selection-sha256", default=None)
    parser.add_argument("--registry", type=Path, default=None)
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
