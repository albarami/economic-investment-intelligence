"""Offline replay assembly of the next Public release (decision 0204)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import traceback
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NoReturn

INPUT_KEYS = (
    "decision",
    "ruling",
    "commit",
    "seed",
    "origins",
    "trees",
    "proposal",
    "selection_sha256",
    "receipt_identity",
    "height_manifest",
    "height_manifest_sha256",
    "profile",
    "omitted",
    "first_records",
    "evidence",
    "build_log",
)
CENSUS_INPUT_KEYS = ("release", "previous_identity")
PAIR_KEYS = {
    ("0204", "L-7276"): "bnd_hdx",
    ("0321", "L-7333"): "census_hh_type_2020",
}
KNOWN_DECISIONS = frozenset({"0204", "0321"})
BUILD_LOG_KEYS = ("lines", "lines_sha256", "output_sha256", "sha256")
DERIVED_LOG = "build-log.json"
LINE_PREFIXES = (
    "HELD hotel_segment ",
    "COVERAGE hotel_segment publisher_rows_hidden ",
    "EVIDENCE hotel_segment ",
)
LABEL_KEY = "hotel_segment.publisher_rows_hidden"
LABEL_FIELD = "coverage/" + LABEL_KEY
TREE_KEYS = (
    "listing",
    "listing_sha256",
    "required",
    "required_sha256",
    "missing",
    "remade",
    "remade_sha256",
)
TREE_NAMES = ("public_cache", "assets")
FORMS = ("source", "select", "run", "compare")
EXPECTED_STAGES = frozenset(
    {"frame", "gis_property_singles", "final_audit", "draw", "reports"}
)
HEX = re.compile(r"^[0-9a-f]{64}$")
COMMIT = re.compile(r"^[0-9a-f]{40}$")
TIME = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d")
SHAPE = "<shape>"
TIME_WORD = "<time>"
BYTES = "<bytes>"
CHUNK = 1 << 20
CAUSE_LIMIT = 6
FRAME_LIMIT = 10
KEPT = ("fetch_archive.json", "investment_capture.json")
REMADE_FORBIDDEN = frozenset(
    {
        "snapshot_pins.json",
        "assembly/fetch_archive.json",
        "assembly/investment_capture.json",
        DERIVED_LOG,
    }
)
UNAVAILABLE = re.compile(
    r"UNAVAILABLE (?P<key>\S+) (?P<reason>http_status) observed=(?:500|502|504) "
    r"coverage=NO_DATA refetch=after_go_live"
    r"|UNAVAILABLE (?P<key2>\S+) (?P<reason2>unreachable) "
    r"coverage=NO_DATA refetch=after_go_live"
)


class ReplayError(RuntimeError):
    """Closed refusal of one replay form."""


def clone_root() -> Path:
    """Return the clone that holds this script."""
    return Path(__file__).resolve().parents[1]


def _refuse(reason: str) -> NoReturn:
    raise ReplayError(reason)


def _require(condition: object, reason: str) -> None:
    if not condition:
        _refuse(reason)


def _sha_bytes(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def _sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def _hex(value: object) -> bool:
    return isinstance(value, str) and HEX.fullmatch(value) is not None


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    converted = dict(pairs)
    if len(converted) != len(pairs):
        raise ValueError("duplicate")
    return converted


def _json(body: bytes) -> dict[str, Any]:
    value = json.loads(body, object_pairs_hook=_object)
    if not isinstance(value, dict):
        _refuse("inputs_shape")
    json.dumps(value, allow_nan=False)
    return value


def load_inputs(path: Path, expected: str) -> dict[str, Any]:
    """Admit the inputs file only when its hash and closed shape hold."""
    _require(_hex(expected), "inputs_hash")
    try:
        body = path.read_bytes()
    except OSError:
        _refuse("inputs_unreadable")
    _require(_sha_bytes(body) == expected, "inputs_hash")
    try:
        doc = _json(body)
    except (UnicodeError, json.JSONDecodeError, ValueError):
        _refuse("inputs_shape")
    _require(set(INPUT_KEYS) <= doc.keys(), "inputs_shape")
    _require(doc["decision"] in KNOWN_DECISIONS, "decision")
    pair = (doc["decision"], doc["ruling"])
    _require(pair in PAIR_KEYS, "ruling")
    extra = CENSUS_INPUT_KEYS if doc["decision"] == "0321" else ()
    _require(doc.keys() == set(INPUT_KEYS) | set(extra), "inputs_shape")
    if extra:
        _require(doc["release"] == "sixteen", "release")
        _require(_hex(doc["previous_identity"]), "inputs_shape")
    _require(
        isinstance(doc["commit"], str) and COMMIT.fullmatch(doc["commit"]), "commit"
    )
    _require(type(doc["seed"]) is int, "inputs_shape")
    _require(
        isinstance(doc["origins"], list)
        and doc["origins"]
        and all(isinstance(item, str) and item for item in doc["origins"]),
        "inputs_shape",
    )
    trees = doc["trees"]
    _require(isinstance(trees, dict) and set(trees) == set(TREE_NAMES), "inputs_shape")
    for name in TREE_NAMES:
        tree = trees[name]
        _require(isinstance(tree, dict) and set(tree) == set(TREE_KEYS), "inputs_shape")
        _require(
            all(isinstance(tree[key], str) for key in TREE_KEYS if key != "missing")
            and type(tree["missing"]) is int
            and tree["missing"] >= 0
            and _hex(tree["listing_sha256"])
            and _hex(tree["required_sha256"])
            and _hex(tree["remade_sha256"]),
            "inputs_shape",
        )
    for key in (
        "proposal",
        "height_manifest",
        "first_records",
        "evidence",
        "profile",
    ):
        _require(isinstance(doc[key], str) and doc[key], "inputs_shape")
    _require(_hex(doc["selection_sha256"]), "inputs_shape")
    _require(_hex(doc["receipt_identity"]), "inputs_shape")
    _require(_hex(doc["height_manifest_sha256"]), "inputs_shape")
    _require(doc["profile"] == "full", "profile")
    _require(
        isinstance(doc["omitted"], list)
        and all(isinstance(item, str) for item in doc["omitted"])
        and doc["omitted"] == sorted(doc["omitted"]),
        "inputs_shape",
    )
    _require(doc["omitted"] == [], "omitted")
    block = doc["build_log"]
    _require(
        isinstance(block, dict) and set(block) == set(BUILD_LOG_KEYS), "inputs_shape"
    )
    _require(isinstance(block["lines"], str) and block["lines"], "inputs_shape")
    _require(
        _hex(block["lines_sha256"])
        and _hex(block["output_sha256"])
        and _hex(block["sha256"]),
        "inputs_shape",
    )
    evidence = Path(doc["evidence"]).resolve()
    data = (clone_root() / "data").resolve()
    try:
        evidence.relative_to(data)
    except ValueError:
        return doc
    _refuse("evidence_under_data")


def _safe_relative(raw: str) -> str:
    _require(not raw.startswith("/") and not Path(raw).is_absolute(), "path_absolute")
    text = raw[2:] if raw.startswith("./") else raw
    _require(text and ".." not in Path(text).parts, "path_dotdot")
    _require(not text.startswith("/"), "path_absolute")
    return text


def _no_symlink(path: Path) -> None:
    current = path
    for _ in range(len(path.parts)):
        _require(not current.is_symlink(), "path_symlink")
        if current.parent == current:
            break
        current = current.parent


def _read_checked(path: Path, digest: str, reason: str) -> bytes:
    try:
        body = path.read_bytes()
    except OSError:
        _refuse(reason)
    _require(_sha_bytes(body) == digest, reason)
    return body


def _listing(
    path: Path, digest: str, reason: str = "listing_hash"
) -> list[tuple[int, str, str]]:
    body = _read_checked(path, digest, reason)
    rows: list[tuple[int, str, str]] = []
    try:
        text = body.decode("utf-8")
    except UnicodeError:
        _refuse(reason)
    seen: set[str] = set()
    for line in text.splitlines():
        if not line:
            continue
        parts = line.split(None, 2)
        _require(len(parts) == 3, reason)
        size_text, sha, raw = parts[0], parts[1], parts[2].strip()
        _require(size_text.isdigit() and _hex(sha) and raw, reason)
        relative = _safe_relative(raw)
        _require(relative not in seen, reason)
        seen.add(relative)
        rows.append((int(size_text), sha, relative))
    return rows


def _required(path: Path, digest: str) -> list[str]:
    body = _read_checked(path, digest, "required_hash")
    try:
        lines = [line for line in body.decode("utf-8").splitlines() if line]
    except UnicodeError:
        _refuse("required_hash")
    return [_safe_relative(line) for line in lines]


def _origin_file(origin: Path, tree: str, relative: str) -> Path | None:
    path = origin / tree / relative
    if not path.exists() and not path.is_symlink():
        return None
    _no_symlink(path)
    return path


def _copy_checked(source: Path, dest: Path, size: int, digest: str) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".replay-tmp")
    tmp.unlink(missing_ok=True)
    hasher = hashlib.sha256()
    written = 0
    with source.open("rb") as incoming, tmp.open("xb") as outgoing:
        while chunk := incoming.read(CHUNK):
            hasher.update(chunk)
            outgoing.write(chunk)
            written += len(chunk)
    if written != size or hasher.hexdigest() != digest:
        tmp.unlink(missing_ok=True)
        return False
    tmp.replace(dest)
    return True


def _remade_paths(
    listing: Sequence[tuple[int, str, str]],
    remade: Sequence[tuple[int, str, str]],
    required: Sequence[str],
) -> set[str]:
    listed = {relative: (size, digest) for size, digest, relative in listing}
    names: set[str] = set()
    for size, digest, relative in remade:
        _require(listed.get(relative) == (size, digest), "remade_listing")
        _require(
            relative not in required and relative not in REMADE_FORBIDDEN,
            "remade_path",
        )
        names.add(relative)
    return names


def _rebuild_tree(
    origins: Sequence[Path],
    tree: str,
    listing: list[tuple[int, str, str]],
    required: Sequence[str],
    missing_expected: int,
    remade: set[str],
    staging: Path,
    evidence: Path,
) -> None:
    missing: list[str] = []
    different: list[str] = []
    remade_held: list[str] = []
    for size, digest, relative in listing:
        if tree == "public_cache" and relative == DERIVED_LOG:
            continue
        copied = False
        seen = False
        for origin in origins:
            held = _origin_file(origin, tree, relative)
            if held is None:
                continue
            seen = True
            if not held.is_file() or held.stat().st_size != size:
                continue
            if _copy_checked(held, staging / relative, size, digest):
                copied = True
                break
        if copied:
            continue
        if relative in remade:
            remade_held.append(relative)
            continue
        if seen:
            different.append(relative)
        else:
            missing.append(relative)
    label = "PUBLIC_CACHE" if tree == "public_cache" else "ASSETS"
    (evidence / f"missing.{label}.txt").write_text(
        "".join(name + "\n" for name in missing), encoding="utf-8"
    )
    (evidence / f"remade.{label}.txt").write_text(
        "".join(name + "\n" for name in remade_held), encoding="utf-8"
    )
    if different:
        (evidence / "different.txt").write_text(
            "".join(name + "\n" for name in different), encoding="utf-8"
        )
        _refuse("file_different")
    if any(name in missing for name in required):
        _refuse("required_missing")
    _require(len(missing) == missing_expected, "missing_count")


def _admit_lines(path: Path, digest: str) -> list[str]:
    from eii_custodian.publicdata.fetch.report import selected_result

    body = _read_checked(path, digest, "derived_lines")
    try:
        text = body.decode("utf-8")
    except UnicodeError:
        _refuse("derived_lines")
    _require(text.endswith("\n") and "\r" not in text, "derived_lines")
    lines = text[:-1].split("\n")
    _require(len(lines) == 3, "derived_lines")
    for line, prefix in zip(lines, LINE_PREFIXES, strict=True):
        _require(line.startswith(prefix), "derived_lines")
    try:
        held_hash, label = selected_result(lines, "hotel_segment")
    except ValueError:
        _refuse("derived_lines")
    _require(label is not None, "derived_lines")
    marker = "sha256="
    start = lines[0].find(marker)
    _require(start >= 0, "derived_lines")
    held_in_line = lines[0][start + len(marker) :].split(" ", 1)[0]
    _require(held_hash == held_in_line, "derived_lines")
    return lines


def _derived_bytes(lines: Sequence[str]) -> bytes:
    return (
        json.dumps({"lines": list(lines)}, indent=1, ensure_ascii=False) + "\n"
    ).encode()


def _listing_row(
    listing: Sequence[tuple[int, str, str]], relative: str
) -> tuple[int, str]:
    for size, digest, name in listing:
        if name == relative:
            return size, digest
    _refuse("derived_lines")


def source(doc: Mapping[str, Any]) -> int:
    """Rebuild the source folder from hashed origin files."""
    root = clone_root()
    cache = root / "data" / "public_cache"
    assets = root / "data" / "assets"
    evidence = Path(doc["evidence"])
    evidence.mkdir(parents=True, exist_ok=True)
    _require(not cache.exists(), "cache_exists")
    _require(not assets.exists(), "assets_exists")
    origins = [Path(item) for item in doc["origins"]]
    staging_cache = root / "data" / "public_cache.replay-building"
    staging_assets = root / "data" / "assets.replay-building"
    shutil.rmtree(staging_cache, ignore_errors=True)
    shutil.rmtree(staging_assets, ignore_errors=True)
    cache_spec = doc["trees"]["public_cache"]
    cache_listing = _listing(Path(cache_spec["listing"]), cache_spec["listing_sha256"])
    kept = {relative: digest for _size, digest, relative in cache_listing}
    for name in KEPT:
        _require("assembly/" + name in kept, "kept_record")
    _require(DERIVED_LOG in kept, "derived_lines")
    block = doc["build_log"]
    lines = _admit_lines(Path(block["lines"]), block["lines_sha256"])
    try:
        for tree, staging in (
            ("public_cache", staging_cache),
            ("assets", staging_assets),
        ):
            spec = doc["trees"][tree]
            listing = (
                cache_listing
                if tree == "public_cache"
                else _listing(Path(spec["listing"]), spec["listing_sha256"])
            )
            required = _required(Path(spec["required"]), spec["required_sha256"])
            remade_rows = _listing(
                Path(spec["remade"]), spec["remade_sha256"], "remade_listing"
            )
            remade = _remade_paths(listing, remade_rows, required)
            staging.mkdir(parents=True)
            _rebuild_tree(
                origins,
                tree,
                listing,
                required,
                spec["missing"],
                remade,
                staging,
                evidence,
            )
        for name in KEPT:
            relative = "assembly/" + name
            held = staging_cache / relative
            _require(held.is_file(), "kept_record")
            _require(_sha_file(held) == kept[relative], "kept_record")
            (evidence / name).write_bytes(held.read_bytes())
        body = _derived_bytes(lines)
        _require(_sha_bytes(body) == block["sha256"], "derived_hash")
        (staging_cache / DERIVED_LOG).write_bytes(body)
        listing_size, listing_sha = _listing_row(cache_listing, DERIVED_LOG)
        derived = {
            "path": DERIVED_LOG,
            "sha256": _sha_bytes(body),
            "lines_sha256": block["lines_sha256"],
            "output_sha256": block["output_sha256"],
            "listing_size": listing_size,
            "listing_sha256": listing_sha,
        }
        (evidence / "derived.json").write_text(
            json.dumps(derived, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        staging_cache.replace(cache)
        staging_assets.replace(assets)
    except BaseException:
        shutil.rmtree(staging_cache, ignore_errors=True)
        shutil.rmtree(staging_assets, ignore_errors=True)
        shutil.rmtree(cache, ignore_errors=True)
        shutil.rmtree(assets, ignore_errors=True)
        raise
    print(f"source=ok missing_cache={doc['trees']['public_cache']['missing']}")
    return 0


def _pins_bytes(pins: Mapping[str, str]) -> bytes:
    return (json.dumps(dict(pins), indent=1, sort_keys=True) + "\n").encode()


def select(doc: Mapping[str, Any]) -> int:
    """Install the selection file when the one-key change hashes as recorded."""
    cache = clone_root() / "data" / "public_cache"
    pins_path = cache / "snapshot_pins.json"
    try:
        old = json.loads(pins_path.read_bytes())
        proposal = json.loads(Path(doc["proposal"]).read_bytes())
    except (OSError, UnicodeError, json.JSONDecodeError):
        _refuse("proposal_shape")
    _require(isinstance(old, dict) and isinstance(proposal, dict), "proposal_shape")
    new = proposal.get("pins")
    _require(isinstance(new, dict) and set(new) == set(old), "proposal_shape")
    changed = sorted(key for key in old if old[key] != new[key])
    key = PAIR_KEYS[(str(doc["decision"]), str(doc["ruling"]))]
    _require(changed == [key], "pins_change")
    if key == "census_hh_type_2020":
        _require(old[key] == doc["previous_identity"], "previous_identity")
    _require(new[key] == doc["receipt_identity"], "receipt_identity")
    body = _pins_bytes({str(key): str(value) for key, value in new.items()})
    _require(_sha_bytes(body) == doc["selection_sha256"], "selection_hash")
    tmp = pins_path.with_name(".snapshot_pins.json.replay-tmp")
    tmp.write_bytes(body)
    tmp.replace(pins_path)
    print("select=ok keys=1")
    return 0


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(root), *args],
        check=False,
        capture_output=True,
        text=True,
    )
    _require(done.returncode == 0, "commit")
    return done.stdout.strip()


def _height_attempts(path: Path, digest: str) -> tuple[dict[str, object], ...]:
    body = _read_checked(path, digest, "height_manifest_hash")
    try:
        doc = json.loads(body)
    except (UnicodeError, json.JSONDecodeError):
        _refuse("height_manifest_hash")
    credits = doc.get("credits") if isinstance(doc, dict) else None
    if not isinstance(credits, dict):
        _refuse("terms_attempts")
    found: list[dict[str, object]] = []
    for source_id in ("bldg_3dglobfp", "bldg_wsf3d"):
        block = credits.get(source_id)
        rows = block.get("terms_attempts") if isinstance(block, dict) else None
        if not isinstance(rows, list):
            _refuse("terms_attempts")
        for row in rows:
            if not isinstance(row, dict):
                _refuse("terms_attempts")
            found.append(row)
    _require(len(found) == 3, "terms_attempts")
    return tuple(found)


def recorded_outcome(evidence: Path, height_manifest: Path, digest: str = "") -> Any:
    """Build the frozen fetch result from the two kept records."""
    from eii_custodian.publicdata.fetch.build import BuildOutcome
    from eii_custodian.publicdata.investment_contracts import FetchAttempt

    try:
        archive = json.loads((evidence / "fetch_archive.json").read_bytes())
        capture = json.loads((evidence / "investment_capture.json").read_bytes())
    except (OSError, UnicodeError, json.JSONDecodeError):
        _refuse("fetch_record")
    _require(isinstance(archive, dict) and isinstance(capture, dict), "fetch_record")
    lines = archive.get("lines")
    unavailable = archive.get("unavailable")
    manifests = archive.get("manifests")
    attempts = capture.get("attempts")
    _require(
        isinstance(lines, list)
        and isinstance(unavailable, list)
        and isinstance(manifests, dict)
        and isinstance(attempts, list),
        "fetch_record",
    )
    reasons: dict[str, str] = {}
    marked = [
        line
        for line in lines
        if isinstance(line, str) and line.startswith("UNAVAILABLE ")
    ]
    for key in unavailable:
        _require(isinstance(key, str), "unavailable_reason")
        found = []
        for line in marked:
            match = UNAVAILABLE.fullmatch(line)
            if match and (match.group("key") or match.group("key2")) == key:
                found.append(match.group("reason") or match.group("reason2"))
        named = [line for line in marked if line.split(" ")[1:2] == [key]]
        _require(len(found) == 1 and len(named) == 1, "unavailable_reason")
        reasons[key] = found[0]
    pin = digest or _sha_file(height_manifest)
    return BuildOutcome(
        lines=tuple(str(line) for line in lines),
        failure=None,
        manifests={str(key): str(value) for key, value in manifests.items()},
        investment_attempts=tuple(FetchAttempt(**item) for item in attempts),
        terms=(),
        terms_attempts=_height_attempts(height_manifest, pin),
        unavailable=tuple(str(key) for key in unavailable),
        unavailable_reasons=reasons,
    )


class NoNetwork:
    """Refuse every transport call and count the attempt."""

    def __init__(self, counter: Callable[[], None]) -> None:
        self._counter = counter

    def __call__(self, *_a: object, **_k: object) -> NoReturn:
        self._counter()
        raise RuntimeError("replay_network_refused")

    def __getattr__(self, _name: str) -> NoReturn:
        self._counter()
        raise RuntimeError("replay_network_refused")


@contextmanager
def _no_sockets(counter: Callable[[], None]) -> Iterator[None]:
    original_connect = socket.socket.connect
    original_ex = socket.socket.connect_ex
    original_create = socket.create_connection

    def refuse(*_a: object, **_k: object) -> NoReturn:
        counter()
        raise OSError("replay_network_refused")

    socket.socket.connect = refuse  # type: ignore[method-assign]
    socket.socket.connect_ex = refuse  # type: ignore[method-assign]
    socket.create_connection = refuse
    try:
        yield
    finally:
        socket.socket.connect = original_connect  # type: ignore[method-assign]
        socket.socket.connect_ex = original_ex  # type: ignore[method-assign]
        socket.create_connection = original_create


def _next_run(evidence: Path) -> Path:
    index = 1
    while (evidence / f"run-{index}").exists():
        index += 1
    folder = evidence / f"run-{index}"
    folder.mkdir()
    return folder


def _rel_frame(filename: str) -> str:
    try:
        return str(Path(filename).resolve().relative_to(clone_root()))
    except ValueError:
        return "outside"


def _cause_record(exc: BaseException) -> dict[str, Any]:
    classes: list[str] = []
    frames: list[list[dict[str, object]]] = []
    seen: set[int] = set()
    current: BaseException | None = exc
    while (
        current is not None and id(current) not in seen and len(classes) < CAUSE_LIMIT
    ):
        seen.add(id(current))
        classes.append(type(current).__module__ + "." + type(current).__qualname__)
        extracted = traceback.extract_tb(current.__traceback__)[-FRAME_LIMIT:]
        frames.append(
            [
                {
                    "file": _rel_frame(frame.filename),
                    "line": frame.lineno,
                    "function": frame.name,
                }
                for frame in extracted
            ]
        )
        current = current.__cause__ or current.__context__
    return {"classes": classes, "frames": frames}


def _write_run_record(
    folder: Path,
    lines: Sequence[str],
    doc: Mapping[str, Any],
    inputs_hash: str,
    attempts: int,
    started: str,
    result: str,
    cause: Mapping[str, Any] | None = None,
    derived_sha: str = "",
) -> None:
    (folder / "build.log").write_text(
        "".join(line + "\n" for line in lines), encoding="utf-8"
    )
    counts: dict[tuple[str, str], int] = {}
    for line in lines:
        if line.startswith("REFUSED "):
            parts = line.split(" ", 2)
            if len(parts) == 3:
                key = (parts[1], parts[2])
                counts[key] = counts.get(key, 0) + 1
    rows = ["stage\treason\tcount\n"]
    for (stage, reason), count in sorted(counts.items()):
        rows.append(f"{stage}\t{reason}\t{count}\n")
    (folder / "refused.tsv").write_text("".join(rows), encoding="utf-8")
    record: dict[str, Any] = {
        "commit": doc["commit"],
        "inputs_sha256": inputs_hash,
        "seed": doc["seed"],
        "profile": doc["profile"],
        "omitted": list(doc["omitted"]),
        "network_attempts": attempts,
        "terms_empty": True,
        "terms_empty_reason": "no_assembly_stage_reads_terms",
        "started_utc": started,
        "ended_utc": _now(),
        "result": result,
        "derived_log": DERIVED_LOG,
        "derived_sha256": derived_sha,
    }
    if cause is not None:
        record["cause"] = dict(cause)
    (folder / "run.json").write_text(
        json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


def _planned_omitted(doc: Mapping[str, Any]) -> list[str]:
    from eii_custodian.publicdata.assembly_adapters import Production
    from eii_custodian.publicdata.fetch.build import _review_dir
    from eii_custodian.publicdata.fetch.registry import load_registry
    from eii_custodian.publicdata.method_pin_config import load_generation_config
    from eii_custodian.publicdata.release_profile import parse

    root = clone_root()
    cache = root / "data" / "public_cache"
    entries = tuple(
        entry
        for entry in load_registry()
        if entry.kind not in {"cdse_backup", "company_web"}
    )
    build = Production(
        entries,
        cache,
        _review_dir(),
        root,
        NoNetwork(lambda: None),
        _now,
        lambda _seconds: None,
        int(doc["seed"]),
        {},
        pin_generation_config=load_generation_config(root),
        pin_auto_supply=True,
        profile=parse(doc["profile"]),
    )
    build.profile = parse(doc["profile"])
    try:
        return sorted(build._plan())
    except Exception:
        _refuse("omitted")


def _prove_derived(doc: Mapping[str, Any], cache: Path, evidence: Path) -> str:
    try:
        record = json.loads((evidence / "derived.json").read_bytes())
    except (OSError, UnicodeError, json.JSONDecodeError):
        _refuse("derived_changed")
    _require(isinstance(record, dict), "derived_changed")
    block = doc["build_log"]
    log = cache / DERIVED_LOG
    _require(log.is_file(), "derived_changed")
    digest = _sha_file(log)
    _require(digest == record.get("sha256"), "derived_changed")
    _require(record.get("lines_sha256") == block["lines_sha256"], "derived_changed")
    _require(record.get("output_sha256") == block["output_sha256"], "derived_changed")
    return digest


def run(doc: Mapping[str, Any], inputs_hash: str) -> int:
    """Run Production once, offline, from the kept fetch records."""
    from eii_custodian.publicdata.assembly_adapters import Production
    from eii_custodian.publicdata.fetch.build import _review_dir
    from eii_custodian.publicdata.fetch.registry import load_registry
    from eii_custodian.publicdata.method_pin_config import load_generation_config
    from eii_custodian.publicdata.release_profile import SETTING, parse

    root = clone_root()
    cache = root / "data" / "public_cache"
    evidence = Path(doc["evidence"])
    _require(_git(root, "rev-parse", "HEAD") == doc["commit"], "commit")
    _require(_git(root, "status", "--porcelain") == "", "dirty")
    pins = cache / "snapshot_pins.json"
    _require(
        pins.is_file() and _sha_file(pins) == doc["selection_sha256"], "selection_hash"
    )
    _require(not (evidence / "complete.json").exists(), "complete")
    _require(_planned_omitted(doc) == list(doc["omitted"]), "omitted")
    carried = os.environ.get(SETTING)
    _require(carried is None or carried == "full", "profile")
    outcome = recorded_outcome(
        evidence, Path(doc["height_manifest"]), doc["height_manifest_sha256"]
    )
    derived_sha = _prove_derived(doc, cache, evidence)
    folder = _next_run(evidence)
    started = _now()
    attempts = 0
    lines: list[str] = []
    _write_run_record(
        folder, lines, doc, inputs_hash, attempts, started, "started", None, derived_sha
    )

    def count() -> None:
        nonlocal attempts
        attempts += 1

    result = "refused"
    cause: dict[str, Any] | None = None
    try:
        with _no_sockets(count):
            entries = tuple(
                entry
                for entry in load_registry()
                if entry.kind not in {"cdse_backup", "company_web"}
            )
            build = Production(
                entries,
                cache,
                _review_dir(),
                root,
                NoNetwork(count),
                _now,
                lambda _seconds: None,
                int(doc["seed"]),
                {},
                fetcher=lambda: outcome,
                pin_generation_config=load_generation_config(root),
                pin_auto_supply=True,
                profile=parse(doc["profile"]),
            )
            try:
                build.run()
                result = "complete"
            finally:
                lines = list(build.lines)
    except ReplayError:
        raise
    except Exception as error:
        result = "refused"
        cause = _cause_record(error)
        _write_run_record(
            folder,
            lines,
            doc,
            inputs_hash,
            attempts,
            started,
            result,
            cause,
            derived_sha,
        )
        _refuse("assembly_refused")
    except BaseException as error:
        result = "refused"
        cause = _cause_record(error)
        _write_run_record(
            folder,
            lines,
            doc,
            inputs_hash,
            attempts,
            started,
            result,
            cause,
            derived_sha,
        )
        raise
    _write_run_record(
        folder, lines, doc, inputs_hash, attempts, started, result, None, derived_sha
    )
    if result == "complete":
        (evidence / "complete.json").write_text(
            json.dumps({"result": "complete", "run": folder.name}, sort_keys=True)
            + "\n",
            encoding="utf-8",
        )
        print(f"run=complete network_attempts={attempts}")
        return 0
    _refuse("assembly_refused")


def _canon(value: object) -> bytes:
    return json.dumps(
        value, sort_keys=True, default=str, separators=(",", ":")
    ).encode()


def _summary(path: Path) -> dict[str, Any]:
    from eii_custodian.release import phase_stream as stream

    with path.open("rb") as handle:
        text = stream._Text(handle, stream._CHUNK)

        def rows(_name: str) -> object:
            if text.peek() != "[":
                return ("value", text.value())
            text.take("[")
            count, cols = 0, {SHAPE: (hashlib.sha256(), hashlib.sha256())}
            if text.peek() == "]":
                text.position += 1
            else:
                while True:
                    row = text.value(enclosing_list=False)
                    if isinstance(row, dict):
                        cols[SHAPE][0].update(_canon([count, sorted(row)]) + b"\n")
                        cols[SHAPE][1].update(_canon([count, sorted(row)]) + b"\n")
                        for key, item in row.items():
                            pair = cols.setdefault(
                                key, (hashlib.sha256(), hashlib.sha256())
                            )
                            pair[0].update(_canon([count, item]) + b"\n")
                            timed = (
                                TIME_WORD
                                if isinstance(item, str) and TIME.match(item)
                                else item
                            )
                            pair[1].update(_canon([count, timed]) + b"\n")
                    else:
                        cols[SHAPE][0].update(_canon([count, None]) + b"\n")
                        cols[SHAPE][1].update(_canon([count, None]) + b"\n")
                        pair = cols.setdefault(
                            "<row>", (hashlib.sha256(), hashlib.sha256())
                        )
                        pair[0].update(_canon([count, row]) + b"\n")
                        timed_row = (
                            TIME_WORD
                            if isinstance(row, str) and TIME.match(row)
                            else row
                        )
                        pair[1].update(_canon([count, timed_row]) + b"\n")
                    count += 1
                    char = text.peek()
                    text.position += 1
                    if char == "]":
                        break
                    if char != ",":
                        raise ValueError("record_malformed")
            return (
                "rows",
                count,
                {
                    key: (first.hexdigest(), second.hexdigest())
                    for key, (first, second) in cols.items()
                },
            )

        def top(key: str) -> object:
            if key == "tables" and text.peek() == "{":
                return ("tables", stream._members(text, rows))
            return text.value()

        return stream._members(text, top)


def _leaves(
    value: object, path: tuple[str, ...] = ()
) -> Iterator[tuple[tuple[str, ...], object]]:
    if isinstance(value, dict):
        if not value:
            yield path, value
            return
        for key in value:
            yield from _leaves(value[key], (*path, str(key)))
    elif isinstance(value, list):
        if not value:
            yield path, value
            return
        for index, item in enumerate(value):
            yield from _leaves(item, (*path, f"[{index}]"))
    else:
        yield path, value


def _drop_list(text: Any) -> None:
    text.take("[")
    if text.peek() == "]":
        text.position += 1
        return
    while True:
        text.value(enclosing_list=False)
        char = text.peek()
        text.position += 1
        if char == "]":
            return
        if char != ",":
            raise ValueError("record_malformed")


def _drop_tables(stream: Any, text: Any) -> None:
    def rows(_name: str) -> None:
        if text.peek() != "[":
            text.value()
            return
        _drop_list(text)

    stream._members(text, rows)


def _closed_record(path: Path, top: Callable[[Any, Any, str], object]) -> None:
    from eii_custodian.release import phase_stream as stream

    with path.open("rb") as handle:
        text = stream._Text(handle, stream._CHUNK)
        if text.peek() != "{":
            raise ValueError("record_malformed")
        stream._members(text, lambda key: top(stream, text, key))
        if text.peek() != "":
            raise ValueError("record_malformed")


def _owner() -> dict[str, str]:
    from eii_custodian.publicdata.assembly_inventory import INVENTORY

    return {output: item.name for item in INVENTORY for output in item.outputs}


def _stage_of(relative: str, owner: Mapping[str, str]) -> str:
    return owner.get("assembly/" + relative, owner.get(relative, "<unowned>"))


def _held_label(path: Path) -> dict[str, object] | None:
    coverage: object = None

    def top(stream: Any, text: Any, key: str) -> object:
        nonlocal coverage
        if key == "tables" and text.peek() == "{":
            _drop_tables(stream, text)
            return None
        value = text.value()
        if key == "coverage":
            coverage = value
        return None

    try:
        _closed_record(path, top)
    except (OSError, UnicodeError, ValueError):
        return None
    if not isinstance(coverage, dict):
        return None
    label = coverage.get(LABEL_KEY)
    return label if isinstance(label, dict) else None


def _audit_record(path: Path) -> tuple[bool, dict[str, str], bool]:
    found: dict[str, str] = {}
    seen: set[str] = set()
    fault = False
    has_scope = False
    completeness_list = False

    def take_completeness(text: Any) -> None:
        nonlocal fault, completeness_list
        if text.peek() != "[":
            text.value()
            return
        completeness_list = True
        text.take("[")
        if text.peek() == "]":
            text.position += 1
            return
        while True:
            row = text.value(enclosing_list=False)
            if isinstance(row, dict) and row.get("state") == "NO_DATA":
                ident = row.get("id")
                reason = row.get("reason")
                if not isinstance(ident, str) or ident in seen:
                    fault = True
                else:
                    seen.add(ident)
                    found[ident] = reason if isinstance(reason, str) else ""
            char = text.peek()
            text.position += 1
            if char == "]":
                return
            if char != ",":
                raise ValueError("record_malformed")

    def top(stream: Any, text: Any, key: str) -> object:
        nonlocal has_scope
        if key == "release_scope":
            has_scope = True
        if key == "tables" and text.peek() == "{":
            _drop_tables(stream, text)
            return None
        if key == "completeness":
            take_completeness(text)
            return None
        text.value()
        return None

    try:
        _closed_record(path, top)
    except (OSError, UnicodeError, ValueError):
        return True, {}, False
    if not completeness_list:
        fault = True
    return fault, found, has_scope


def _label_rows(
    stage: str,
    name: str,
    left: Path | None,
    right: Path | None,
) -> list[str]:
    left_label = _held_label(left) if left is not None else None
    right_label = _held_label(right) if right is not None else None
    if left_label is None or right_label is None:
        return [f"{stage}\t{name}\t\t{LABEL_FIELD}\toutside\n"]
    written: list[str] = []
    for key in sorted(set(left_label) | set(right_label)):
        if left_label.get(key) != right_label.get(key):
            written.append(f"{stage}\t{name}\t\t{LABEL_FIELD}/{key}\toutside\n")
    return written


def compare(doc: Mapping[str, Any]) -> int:
    """Compare the new assembly records with the first release."""
    evidence = Path(doc["evidence"])
    _require((evidence / "complete.json").is_file(), "complete_missing")
    assembly = clone_root() / "data" / "public_cache" / "assembly"
    first = Path(doc["first_records"])
    owner = _owner()
    left = {
        path.relative_to(assembly).as_posix(): path
        for path in assembly.rglob("*")
        if path.is_file()
    }
    right = {
        path.relative_to(first).as_posix(): path
        for path in first.rglob("*")
        if path.is_file()
    }
    rows = ["stage\tfile\ttable\tfield\tclass\n"]
    outside = 0
    for name in sorted(set(left) | set(right)):
        stage = _stage_of(name, owner)
        expected = stage in EXPECTED_STAGES
        if name not in left or name not in right:
            klass = "expected" if expected else "outside"
            rows.append(f"{stage}\t{name}\t\tfile\t{klass}\n")
            outside += klass == "outside"
            if name == "series_stage.json":
                extra = _label_rows(stage, name, left.get(name), right.get(name))
                rows.extend(extra)
                outside += len(extra)
            continue
        if name == "series_stage.json":
            extra = _label_rows(stage, name, left[name], right[name])
            rows.extend(extra)
            outside += len(extra)
        audit_fault = False
        old_audit_rows: dict[str, str] = {}
        new_audit_rows: dict[str, str] = {}
        left_release_scope = False
        if name == "final_audit.json":
            left_fault, new_audit_rows, left_release_scope = _audit_record(left[name])
            right_fault, old_audit_rows, _ = _audit_record(right[name])
            audit_fault = left_fault or right_fault
        if name == "final_audit.json" and audit_fault:
            rows.append(f"{stage}\t{name}\t\tcompleteness\tno_data\n")
            outside += 1
            continue
        if _sha_file(left[name]) == _sha_file(right[name]):
            continue
        written = 0
        if not name.endswith(".json"):
            klass = "expected" if expected else "outside"
            rows.append(f"{stage}\t{name}\t\tfile\t{klass}\n")
            outside += klass == "outside"
            continue
        try:
            before, after = _summary(right[name]), _summary(left[name])
        except (OSError, ValueError):
            if name == "final_audit.json":
                rows.append(f"{stage}\t{name}\t\tcompleteness\tno_data\n")
                outside += 1
                continue
            klass = "expected" if expected else "outside"
            rows.append(f"{stage}\t{name}\t\tfile\t{klass}\n")
            outside += klass == "outside"
            continue
        tables_a = before.pop("tables", ("tables", {}))
        tables_b = after.pop("tables", ("tables", {}))
        table_map_a = tables_a[1] if isinstance(tables_a, tuple) else {}
        table_map_b = tables_b[1] if isinstance(tables_b, tuple) else {}
        for table in sorted(set(table_map_a) | set(table_map_b)):
            one, two = table_map_a.get(table), table_map_b.get(table)
            if one == two:
                continue
            shape_one = one[2].get(SHAPE) if one is not None else None
            shape_two = two[2].get(SHAPE) if two is not None else None
            shape_diff = (
                one is None
                or two is None
                or one[0] != two[0]
                or one[0] != "rows"
                or one[1] != two[1]
                or shape_one != shape_two
            )
            if shape_diff:
                klass = "expected" if expected else "rows"
                rows.append(f"{stage}\t{name}\t{table}\t{SHAPE}\t{klass}\n")
                written += 1
                outside += klass != "expected" and klass != "time"
                continue
            if one is None or two is None:
                continue
            for column in sorted(set(one[2]) | set(two[2])):
                left_col, right_col = one[2].get(column), two[2].get(column)
                if left_col != right_col:
                    timed = (
                        isinstance(left_col, tuple)
                        and isinstance(right_col, tuple)
                        and left_col[1] == right_col[1]
                    )
                    klass = "expected" if expected else ("time" if timed else "outside")
                    rows.append(f"{stage}\t{name}\t{table}\t{column}\t{klass}\n")
                    written += 1
                    outside += klass == "outside"
        leaves_a, leaves_b = dict(_leaves(before)), dict(_leaves(after))
        for path in sorted(set(leaves_a) | set(leaves_b)):
            if path[:2] == ("coverage", LABEL_KEY):
                continue
            old, new = leaves_a.get(path), leaves_b.get(path)
            if path in leaves_a and path in leaves_b and old == new:
                continue
            field = "/".join(path)
            if (
                isinstance(old, str)
                and isinstance(new, str)
                and TIME.match(old)
                and TIME.match(new)
            ):
                klass = "expected" if expected else "time"
            else:
                klass = "expected" if expected else "outside"
            rows.append(f"{stage}\t{name}\t\t{field}\t{klass}\n")
            written += 1
            outside += klass == "outside"
        if name == "final_audit.json":
            for ident in sorted(set(old_audit_rows) | set(new_audit_rows)):
                if old_audit_rows.get(ident) != new_audit_rows.get(ident):
                    rows.append(f"{stage}\t{name}\t\tcompleteness/{ident}\tno_data\n")
                    written += 1
                    outside += 1
            if left_release_scope:
                rows.append(f"{stage}\t{name}\t\trelease_scope\tno_data\n")
                written += 1
                outside += 1
        if written == 0:
            klass = "expected" if expected else "outside"
            rows.append(f"{stage}\t{name}\t\t{BYTES}\t{klass}\n")
            outside += klass == "outside"
    (evidence / "compare.tsv").write_text("".join(rows), encoding="utf-8")
    print(f"compare=ok outside={outside}")
    return 0 if outside == 0 else 4


def main(argv: Sequence[str] | None = None) -> int:
    """Dispatch one of the four closed forms."""
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("form")
    parser.add_argument("--inputs", required=True, type=Path)
    parser.add_argument("--expect-inputs-sha256", required=True)
    args = parser.parse_args(argv)
    if args.form not in FORMS:
        print("refused=form")
        return 1
    try:
        doc = load_inputs(args.inputs, args.expect_inputs_sha256)
        if args.form == "source":
            return source(doc)
        if args.form == "select":
            return select(doc)
        if args.form == "run":
            return run(doc, args.expect_inputs_sha256)
        return compare(doc)
    except ReplayError as error:
        print(f"refused={error}")
        return 1
    except Exception:
        print("refused=operation_failed")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
