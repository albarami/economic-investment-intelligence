"""Registry, run-record and production-byte bindings for the places proof."""

from __future__ import annotations

import ast
import hashlib
import importlib
import importlib.util
import json
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

from repo_root import RootError, repository_root

from eii_custodian.publicdata.fetch.bounded import file_hash
from eii_custodian.publicdata.fetch.fingerprint import (
    CodeRoots,
    FingerprintUnavailable,
    _Closure,
)
from eii_custodian.publicdata.fetch.registry import _REGISTRY

RUN_RECORD = "build-run.json"
REGISTRY_KEY = "tree:custodian/publicdata/sources.yaml"
_PACKAGE = "eii_custodian"
_CALLER = "places_stage_call.py"

_BLOBS: dict[tuple[Path, str], dict[str, str]] = {}


class BindingError(Exception):
    """A closed binding or run-record refusal."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def registry_path() -> Path:
    """Return the sources file ``load_registry`` opens."""
    return _REGISTRY


def package_root() -> Path:
    """The reviewed repository is fixed by this helper, never by imported code."""
    try:
        return repository_root(Path(__file__).resolve().parents[1])
    except RootError as exc:
        raise BindingError("git_failed") from exc


def production_paths(
    root: Path | None = None, tree: str | None = None
) -> tuple[Path, ...]:
    """Resolved production closure of the caller in the reviewed tree."""
    root = package_root() if root is None else root
    tree = _git(root, "rev-parse", "HEAD^{tree}").strip() if tree is None else tree
    return tuple(sorted(_walk(root, tree)))


def tree_drift(root: Path | None = None, tree: str | None = None) -> str | None:
    """Bind the registry and executed production origins to one repository/tree."""
    root = package_root() if root is None else root
    registry = root / "custodian/publicdata/sources.yaml"
    if registry_path() != registry:
        return "production_drift"
    try:
        _member(root, registry)
    except BindingError:
        return "registry_drift"
    tree = _git(root, "rev-parse", "HEAD^{tree}").strip() if tree is None else tree
    paths = [registry, *production_paths(root, tree)]
    blobs = _head_blobs(root, tree)
    hashed = _hash_objects(root, paths)
    if not _blob_matches(root, registry, blobs, hashed):
        return "registry_drift"
    for path in paths[1:]:
        if not _blob_matches(root, path, blobs, hashed):
            return "production_drift"
    return None


def run_record_digest(cache: Path) -> str:
    """Return the hash of ``build-run.json``.

    Args:
        cache: Cache directory that should hold the run record.

    Returns:
        The ``file_hash`` digest of that file.

    Raises:
        BindingError: The file is missing, a link, or unreadable.
    """
    path = cache / RUN_RECORD
    if path.is_symlink():
        raise BindingError("unsupported_layout")
    if not path.is_file():
        raise BindingError("run_record_missing")
    try:
        return file_hash(path)
    except OSError as exc:
        raise BindingError("hash_failed") from exc


def calendar_date(cache: Path) -> date:
    """Return the calendar date of the run record's ``started_utc`` field.

    The expression is the frame stamp's date expression: the stored text is
    parsed, and the ``Z`` replacement applies only when that text is empty.

    Args:
        cache: Cache whose ``build-run.json`` holds ``started_utc``.

    Returns:
        The calendar date of that field.

    Raises:
        BindingError: The file, the field, or the value cannot be used.
    """
    path = cache / RUN_RECORD
    if path.is_symlink() or not path.is_file():
        raise BindingError("run_record_missing")
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise BindingError("run_record_unparsed") from exc
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise BindingError("run_record_unparsed") from exc
    if not isinstance(payload, dict):
        raise BindingError("run_record_unparsed")
    started = payload.get("started_utc")
    if not isinstance(started, str) or started == "":
        raise BindingError("run_record_field")
    try:
        return datetime.fromisoformat(started or started.replace("Z", "+00:00")).date()
    except ValueError as exc:
        raise BindingError("run_record_unparsed") from exc


def preflight(copy: Path, reference: Path) -> str | None:
    """Return a closed reason when the tree or the two run records disagree.

    Args:
        copy: Cache the stage would read.
        reference: Cache the copy was taken from.

    Returns:
        A closed reason, or None when the bindings hold.
    """
    try:
        reason = tree_drift()
        if reason is not None:
            return reason
        if run_record_digest(copy) != run_record_digest(reference):
            return "run_record_drift"
    except BindingError as exc:
        return exc.reason
    return None


def snapshot(cache: Path) -> dict[str, str]:
    """Hash the registry, the production closure and the run record.

    Args:
        cache: Cache whose run record is part of the snapshot.

    Returns:
        Digests keyed by ``registry``, ``production`` and ``record``.

    Raises:
        BindingError: The tree does not match or the run record is unusable.
    """
    reason = tree_drift()
    if reason is not None:
        raise BindingError(reason)
    return _hashes(cache)


def changed(previous: dict[str, str], cache: Path) -> str | None:
    """Return the drift reason when ``cache`` no longer matches ``previous``.

    Args:
        previous: A snapshot taken before the readers ran.
        cache: The same cache after the readers ran.

    Returns:
        A closed drift reason, or None when the snapshot still matches.
    """
    try:
        fresh = _hashes(cache)
    except BindingError as exc:
        return exc.reason
    if fresh["registry"] != previous["registry"]:
        return "registry_drift"
    if fresh["production"] != previous["production"]:
        return "production_drift"
    if fresh["record"] != previous["record"]:
        return "run_record_drift"
    return None


def _hashes(cache: Path) -> dict[str, str]:
    reason = tree_drift()
    if reason is not None:
        raise BindingError(reason)
    production = hashlib.sha256()
    try:
        for path in production_paths():
            production.update(file_hash(path).encode("ascii"))
        return {
            "production": production.hexdigest(),
            "record": run_record_digest(cache),
            "registry": file_hash(registry_path()),
        }
    except OSError as exc:
        raise BindingError("hash_failed") from exc


def _member(root: Path, path: Path) -> Path:
    """Reject links, missing/unreadable members and origins outside the tree."""
    try:
        path.relative_to(root)
        if any(part.is_symlink() for part in (path, *path.parents)):
            raise BindingError("production_drift")
        if not path.resolve(strict=True).is_relative_to(root.resolve()):
            raise BindingError("production_drift")
        if not path.is_file():
            raise BindingError("production_drift")
        path.read_bytes()
    except (OSError, ValueError) as exc:
        raise BindingError("production_drift") from exc
    return path


class _ReviewedClosure(_Closure):
    """Reuse the production traversal, with the proof's stricter origin boundary."""

    def _resolve_target(self, name: str) -> Path | None:
        resolved = super()._resolve_target(name)
        if not name.startswith(("eii_custodian", "eii_core")):
            return resolved
        try:
            spec = importlib.util.find_spec(name)
        except (ImportError, AttributeError, ValueError):
            spec = None
        if spec is None:
            parent, _, attribute = name.rpartition(".")
            try:
                module = importlib.import_module(parent)
                if not hasattr(module, attribute):
                    raise BindingError("production_drift")
            except (ImportError, AttributeError, ValueError) as exc:
                raise BindingError("production_drift") from exc
            return resolved
        origin = getattr(spec, "origin", None)
        if origin is None and spec.submodule_search_locations:
            for location in spec.submodule_search_locations:
                directory = Path(location)
                if (
                    not directory.is_relative_to(self.roots.code_root)
                    or not directory.resolve(strict=True).is_relative_to(
                        self.roots.code_root.resolve()
                    )
                    or any(
                        part.is_symlink() for part in (directory, *directory.parents)
                    )
                    or not directory.is_dir()
                ):
                    raise BindingError("production_drift")
            return None
        if not isinstance(origin, str):
            raise BindingError("production_drift")
        raw = _member(self.roots.code_root, Path(origin))
        if resolved != raw:
            raise BindingError("production_drift")
        loaded = sys.modules.get(name)
        if loaded is not None and getattr(loaded, "__file__", None) != str(raw):
            raise BindingError("production_drift")
        return resolved


def _walk(root: Path, tree: str) -> frozenset[Path]:
    # The proof's sibling loader is a closed, non-production boundary. Seed the
    # production traversal from the caller's reviewed AST instead of scanning
    # that dynamic loader or a test's replacement stage script.
    try:
        caller = ast.parse(_git(root, "show", f"{tree}:proof/{_CALLER}"))
        seeds = {"eii_custodian.publicdata.fetch.fingerprint"}
        for node in ast.walk(caller):
            if isinstance(node, ast.Import):
                seeds.update(a.name for a in node.names if a.name.startswith(_PACKAGE))
            elif (
                isinstance(node, ast.ImportFrom)
                and node.module
                and node.module.startswith(_PACKAGE)
            ):
                seeds.add(node.module)
        roots = CodeRoots(
            root,
            root / "custodian/publicdata",
            lambda: frozenset(),
            root / "uv.lock",
            code_excludes=tuple(
                root / name for name in (".venv", ".git", "node_modules")
            ),
        )
        closure = _ReviewedClosure(roots)
        seeds.update(
            parent for name in tuple(seeds) for parent in closure._ancestors(name)
        )
        return closure.reach(sorted(seeds), scoped=False)
    except (
        FingerprintUnavailable,
        ImportError,
        OSError,
        UnicodeError,
        SyntaxError,
    ) as exc:
        raise BindingError("production_drift") from exc


def _head_blobs(root: Path, tree: str | None = None) -> dict[str, str]:
    tree = _git(root, "rev-parse", "HEAD^{tree}").strip() if tree is None else tree
    key = (root, tree)
    if key not in _BLOBS:
        text = _git(root, "ls-tree", "-r", tree)
        found: dict[str, str] = {}
        for line in text.splitlines():
            meta, _sep, rel = line.partition("\t")
            parts = meta.split(" ")
            if len(parts) != 3 or not rel:
                raise BindingError("git_failed")
            if parts[0] == "100644" or parts[0] == "100755":
                found[rel] = parts[2]
        _BLOBS[key] = found
    return _BLOBS[key]


def _hash_objects(root: Path, paths: list[Path]) -> dict[str, str]:
    existing = [path for path in paths if path.is_file() and not path.is_symlink()]
    if not existing:
        return {}
    text = _git(root, "hash-object", "--", *[str(path) for path in existing])
    lines = text.splitlines()
    if len(lines) != len(existing):
        raise BindingError("git_failed")
    return {
        str(path.resolve()): digest
        for path, digest in zip(existing, lines, strict=True)
    }


def _blob_matches(
    root: Path, path: Path, blobs: dict[str, str], hashed: dict[str, str]
) -> bool:
    if path.is_symlink() or not path.is_file():
        return False
    try:
        rel = path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return False
    recorded = blobs.get(rel)
    digest = hashed.get(str(path.resolve()))
    if recorded is None or digest is None:
        return False
    return digest == recorded


def _git(root: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, UnicodeError, subprocess.CalledProcessError) as exc:
        raise BindingError("git_failed") from exc
    return result.stdout
