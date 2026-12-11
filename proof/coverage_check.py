"""Check one places-stage proof. Not part of the product.

Exit 0 when every binding and the places output contract hold.
Exit 1 when a binding or an output comparison refuses.
Exit 2 for usage or an operational refusal.

Exit 1 reasons: receipt_stale, receipt_malformed, receipt_not_object,
receipt_wrong_kind, replay_failed, replay_rc_type, seed_missing, seed_present,
parent_mismatch, reference_listing, module_hash, module_receipt, copy_listing,
output_manifest, output_missing, unclassified, unrelated_part,
unexpected_change, registry_drift, production_drift, and input_hash:<path>.
Exit 2 reasons: usage, cache_missing, unsupported_layout, listing_failed,
hash_failed, git_failed, module_missing, write_failed, parse_failed,
read_failed, run_record_missing, run_record_drift.

Expected values are arguments: the acquisition parent (reference listing
digest) and the stage-calling module hash. The checker recomputes both and
does not treat the receipt as that source. Head and tree are recomputed with
git. Input hashes are recomputed from the repository and the caches.
``seed`` must be null: ``run_places_stage`` takes no seed.

``--list ROOT [inputs|outputs]`` prints one listing digest.
``--inputs REPO CACHE`` prints the input map. A different repository is
production_drift, exit 2.
``--preflight COPY REFERENCE`` prints ok, or a closed reason with exit 2:
registry_drift, production_drift, run_record_drift, run_record_missing,
unsupported_layout, hash_failed or git_failed. An unavailable/unreadable or
invalid production import at startup is production_drift, exit 2.
``--write-receipt`` records the wrapper receipt. It sets ``seed`` to null.
"""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

try:
    from closure import BindingError, preflight, tree_drift
    from repo_root import RootError
    from repo_root import repository_root as clone_root
    from stage_contract import (
        MISSING,
        ContractError,
        _files,
        classify,
        input_map,
        listing_digest,
        places_outputs,
        protected_hold,
        unreached_names,
    )

    from eii_custodian.publicdata.fetch.bounded import file_hash
except (ImportError, OSError, UnicodeError, SyntaxError):
    print("production_drift")
    raise SystemExit(2) from None

KIND = "places_stage_scoped"


@dataclass(frozen=True)
class ComparedFile:
    """One cache path and the two digests."""

    name: str
    status: str
    reference_sha256: str
    copy_sha256: str


def repository_root() -> Path:
    """Clone root that holds this helper. A parent checkout does not count."""
    try:
        return clone_root(Path(__file__).resolve().parents[1])
    except RootError as exc:
        raise ContractError(exc.reason) from exc


def git_value(root: Path, revision: str) -> str:
    """One git revision, or git_failed."""
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "rev-parse", revision],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, UnicodeError, subprocess.CalledProcessError) as exc:
        raise ContractError("git_failed") from exc
    return result.stdout.strip()


def load_receipt(path: Path) -> tuple[str | None, dict[str, object] | None]:
    """Parse a receipt. The reason is set when the file is not an object."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return "receipt_stale", None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return "receipt_malformed", None
    if not isinstance(data, dict):
        return "receipt_not_object", None
    return None, data


def receipt_fields(data: dict[str, object], head: str, tree: str) -> str | None:
    """Closed receipt refusals that do not read the caches."""
    if data.get("kind") != KIND:
        return "receipt_wrong_kind"
    if data.get("head") != head or data.get("tree") != tree:
        return "receipt_stale"
    if "seed" not in data:
        return "seed_missing"
    if data.get("seed") is not None:
        return "seed_present"
    rc = data.get("stage_rc")
    if type(rc) is not int:
        return "replay_rc_type"
    if rc != 0 or data.get("verdict") != "PASS":
        return "replay_failed"
    return None


def binding_reason(
    data: dict[str, object],
    *,
    reference: Path,
    copy: Path,
    repo: Path,
    expected_parent: str,
    expected_module: str,
) -> str | None:
    """Recompute each binding and compare it with the argument and the receipt."""
    module = repo / "proof" / "places_stage_call.py"
    if not module.is_file():
        raise ContractError("module_missing")
    try:
        actual_module = file_hash(module)
    except OSError as exc:
        raise ContractError("hash_failed") from exc
    if actual_module != expected_module:
        return "module_hash"
    if data.get("stage_calling_module_sha256") != actual_module:
        return "module_receipt"
    parent = listing_digest(reference, "full")
    if parent != expected_parent:
        return "parent_mismatch"
    if data.get("reference_listing_sha256") != parent:
        return "reference_listing"
    mapped = data.get("inputs_sha256")
    if not isinstance(mapped, dict):
        return "input_hash:inputs_sha256"
    try:
        drift = tree_drift(repo, str(data["tree"]))
    except BindingError as exc:
        raise ContractError(exc.reason) from exc
    if drift is not None:
        return drift
    return _input_reason(repo, reference, copy, mapped)


def _input_reason(
    repo: Path,
    reference: Path,
    copy: Path,
    mapped: dict[object, object],
) -> str | None:
    fresh = input_map(repo, copy)
    other = input_map(repo, reference)
    keys = sorted(set(fresh) | {key for key in mapped if isinstance(key, str)})
    for key in keys:
        if fresh.get(key) != mapped.get(key):
            return f"input_hash:{key}"
    for key, digest in fresh.items():
        if key.startswith("cache:") and other.get(key) != digest:
            return f"input_hash:{key}"
    for key, digest in other.items():
        if key.startswith("cache:") and fresh.get(key) != digest:
            return f"input_hash:{key}"
    return None


def listing_reason(data: dict[str, object], copy: Path) -> str | None:
    """Copy listing and output manifest, both recomputed."""
    if listing_digest(copy, "inputs") != data.get("copy_listing_sha256"):
        return "copy_listing"
    if listing_digest(copy, "outputs") != data.get("copy_output_manifest_sha256"):
        return "output_manifest"
    return None


def _digest(path: Path | None) -> str:
    if path is None or not path.is_file():
        return MISSING
    try:
        return file_hash(path)
    except OSError as exc:
        raise ContractError("hash_failed") from exc


def _status_pair(reference: Path, copy: Path, name: str) -> tuple[str, str, str]:
    ref_path = reference / name
    copy_path = copy / name
    ref_hash = _digest(ref_path if ref_path.is_file() else None)
    copy_hash = _digest(copy_path if copy_path.is_file() else None)
    if ref_hash == MISSING and copy_hash == MISSING:
        return "absent", ref_hash, copy_hash
    if ref_hash == MISSING:
        return "missing_in_reference", ref_hash, copy_hash
    if copy_hash == MISSING:
        return "missing_in_copy", ref_hash, copy_hash
    if ref_hash == copy_hash:
        return "same", ref_hash, copy_hash
    return "differ", ref_hash, copy_hash


def file_rows(
    reference: Path, copy: Path
) -> tuple[tuple[ComparedFile, ...], str | None]:
    """Classify every regular file plus the closed output and downstream names."""
    names = set(places_outputs()) | set(unreached_names())
    for root in (reference, copy):
        for path in _files(root):
            names.add(path.relative_to(root).as_posix())
    rows: list[ComparedFile] = []
    reason: str | None = None
    for name in sorted(names):
        kind = classify(name)
        state, ref_hash, copy_hash = _status_pair(reference, copy, name)
        status, found = _file_status(kind, name, state, reference, copy)
        rows.append(ComparedFile(name, status, ref_hash, copy_hash))
        if reason is None and found is not None:
            reason = found
    return tuple(rows), reason


def _file_status(
    kind: str,
    name: str,
    state: str,
    reference: Path,
    copy: Path,
) -> tuple[str, str | None]:
    if kind == "output":
        return _output_status(name, state, reference, copy)
    if kind == "unreached":
        return _unreached_status(state)
    if kind == "unclassified":
        return "unclassified", "unclassified"
    if kind == "prerequisite":
        if state != "same":
            return "changed", f"input_hash:cache:{name}"
        return "equal", None
    if state == "same":
        return "equal", None
    if state == "absent":
        return "equal", None
    return "changed", "unexpected_change"


def _output_status(
    name: str, state: str, reference: Path, copy: Path
) -> tuple[str, str | None]:
    if state != "same" and state != "differ":
        label = (
            "missing_in_copy" if state == "missing_in_copy" else "missing_in_reference"
        )
        if state == "absent":
            label = "missing_in_reference"
        return label, "output_missing"
    if state == "same":
        return "equal", None
    try:
        reference_bytes = (reference / name).read_bytes()
        copy_bytes = (copy / name).read_bytes()
    except OSError as exc:
        raise ContractError("read_failed") from exc
    if not protected_hold(name, reference_bytes, copy_bytes):
        return "changed", "unrelated_part"
    return "changed", None


def _unreached_status(state: str) -> tuple[str, str | None]:
    if state in {"same", "absent"}:
        return "unreached", None
    return "unexpected_change", "unexpected_change"


def format_row(row: ComparedFile) -> str:
    """One status line."""
    return f"{row.name} {row.status} {row.reference_sha256} {row.copy_sha256}"


def compare(
    reference: Path,
    copy: Path,
    receipt: Path,
    expected_parent: str,
    expected_module: str,
) -> int:
    """Print rows, then one closed reason. Exit 1 on a proof refusal."""
    root = repository_root()
    head = git_value(root, "HEAD")
    tree = git_value(root, "HEAD^{tree}")
    parsed, data = load_receipt(receipt)
    rows, file_reason = file_rows(reference, copy)
    for row in rows:
        print(format_row(row))
    if parsed is not None or data is None:
        print(parsed or "receipt_stale")
        return 1
    reason = receipt_fields(data, head, tree)
    if reason is None:
        reason = binding_reason(
            data,
            reference=reference,
            copy=copy,
            repo=root,
            expected_parent=expected_parent,
            expected_module=expected_module,
        )
    if reason is None:
        reason = listing_reason(data, copy)
    if reason is None:
        reason = file_reason
    if reason is None:
        return 0
    print(reason)
    return 1


def _preflight_main(argv: list[str]) -> int:
    if len(argv) != 4:
        print("usage")
        return 2
    reason = preflight(Path(argv[2]), Path(argv[3]))
    if reason is not None:
        print(reason)
        return 2
    print("ok")
    return 0


def _list_main(argv: list[str]) -> int:
    if len(argv) == 3:
        mode = "full"
    elif len(argv) == 4 and argv[3] in {"inputs", "outputs"}:
        mode = argv[3]
    else:
        print("usage")
        return 2
    print(listing_digest(Path(argv[2]), mode))
    return 0


def _inputs_main(argv: list[str]) -> int:
    if len(argv) != 4:
        print("usage")
        return 2
    repo = repository_root()
    if Path(argv[2]).resolve() != repo:
        print("production_drift")
        return 2
    print(json.dumps(input_map(repo, Path(argv[3])), sort_keys=True))
    return 0


def _write_receipt(argv: list[str]) -> int:
    if len(argv) != 14:
        print("usage")
        return 2
    (
        _flag,
        dest,
        inputs_path,
        head,
        tree,
        module,
        rc_text,
        verdict,
        started,
        ended,
        ref_list,
        copy_list,
        out_manifest,
    ) = argv[1:]
    try:
        loaded = json.loads(Path(inputs_path).read_text(encoding="utf-8"))
        rc = int(rc_text)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError):
        print("hash_failed")
        return 2
    if not isinstance(loaded, dict) or type(rc) is not int:
        print("hash_failed")
        return 2
    payload = {
        "copy_listing_sha256": copy_list,
        "copy_output_manifest_sha256": out_manifest,
        "ended_at": ended,
        "head": head,
        "inputs_sha256": loaded,
        "kind": KIND,
        "reference_listing_sha256": ref_list,
        "seed": None,
        "stage_calling_module_sha256": module,
        "stage_rc": rc,
        "started_at": started,
        "tree": tree,
        "verdict": verdict,
    }
    try:
        Path(dest).write_text(
            json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8"
        )
    except OSError:
        print("write_failed")
        return 2
    return 0


def main(argv: list[str]) -> int:
    """Dispatch list, inputs, receipt and compare. Operational errors exit 2."""
    try:
        if len(argv) >= 2 and argv[1] == "--list":
            return _list_main(argv)
        if len(argv) >= 2 and argv[1] == "--inputs":
            return _inputs_main(argv)
        if len(argv) >= 2 and argv[1] == "--write-receipt":
            return _write_receipt(argv)
        if len(argv) >= 2 and argv[1] == "--preflight":
            return _preflight_main(argv)
        if len(argv) != 6:
            print("usage")
            return 2
        return compare(Path(argv[1]), Path(argv[2]), Path(argv[3]), argv[4], argv[5])
    except ContractError as exc:
        print(exc.reason)
        return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
