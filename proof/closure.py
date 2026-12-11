"""Registry, run-record and production-byte bindings for the places proof."""

from __future__ import annotations

import ast
import hashlib
import json
import subprocess
from datetime import date, datetime
from pathlib import Path

from eii_custodian.publicdata.fetch.bounded import file_hash
from eii_custodian.publicdata.fetch.registry import _REGISTRY

RUN_RECORD = "build-run.json"
REGISTRY_KEY = "tree:custodian/publicdata/sources.yaml"
_PACKAGE = "eii_custodian"
_SOURCE = Path("custodian") / "src"
_CALLER = "places_stage_call.py"

_PATHS: tuple[Path, ...] | None = None
_BLOBS: dict[str, str] | None = None


class BindingError(Exception):
    """A closed binding or run-record refusal."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


def registry_path() -> Path:
    """Return the sources file ``load_registry`` opens."""
    return _REGISTRY


def package_root() -> Path:
    """Return the repository that contains the sources file."""
    return registry_path().resolve().parents[2]


def production_paths() -> tuple[Path, ...]:
    """Return every package module the stage caller imports, in path order."""
    global _PATHS
    if _PATHS is None:
        _PATHS = tuple(sorted(_walk(package_root()), key=lambda path: path.as_posix()))
    return _PATHS


def tree_drift() -> str | None:
    """Return registry_drift or production_drift when bytes are not the tree blob."""
    root = package_root()
    blobs = _head_blobs(root)
    registry = registry_path()
    paths = [registry, *production_paths()]
    hashed = _hash_objects(root, paths)
    if not _blob_matches(root, registry, blobs, hashed):
        return "registry_drift"
    for path in production_paths():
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
    production = hashlib.sha256()
    for path in production_paths():
        production.update(file_hash(path).encode("ascii"))
    return {
        "production": production.hexdigest(),
        "record": run_record_digest(cache),
        "registry": file_hash(registry_path()),
    }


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
    production = hashlib.sha256()
    for path in production_paths():
        production.update(file_hash(path).encode("ascii"))
    return {
        "production": production.hexdigest(),
        "record": run_record_digest(cache),
        "registry": file_hash(registry_path()),
    }


def _walk(root: Path) -> set[Path]:
    caller = root / "proof" / _CALLER
    pending = [(_CALLER, caller, False)]
    seen: set[str] = set()
    found: set[Path] = set()
    while pending:
        name, path, is_package = pending.pop()
        if name in seen or path.is_symlink() or not path.is_file():
            continue
        seen.add(name)
        if name.startswith(_PACKAGE):
            found.add(path)
        for imported in _imported(
            path, name if name.startswith(_PACKAGE) else "", is_package
        ):
            if not imported.startswith(_PACKAGE) or imported in seen:
                continue
            located = _module_file(root, imported)
            if located is None:
                continue
            file_path, package = located
            pending.append((imported, file_path, package))
    return found


def _imported(path: Path, module: str, is_package: bool) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, SyntaxError):
        return []
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.extend(_from_import(node, module, is_package))
    return names


def _from_import(node: ast.ImportFrom, module: str, is_package: bool) -> list[str]:
    if node.level:
        base = _relative_base(module, is_package, node.level)
        if node.module:
            return [f"{base}.{node.module}" if base else node.module]
        return [f"{base}.{alias.name}" if base else alias.name for alias in node.names]
    if node.module:
        return [node.module]
    return []


def _relative_base(module: str, is_package: bool, level: int) -> str:
    parts = module.split(".")
    if not is_package and parts:
        parts = parts[:-1]
    drop = level - 1
    if drop > 0:
        if drop > len(parts):
            return ""
        parts = parts[:-drop]
    return ".".join(parts)


def _module_file(root: Path, name: str) -> tuple[Path, bool] | None:
    relative = root / _SOURCE / Path(*name.split("."))
    module_file = relative.with_suffix(".py")
    package_file = relative / "__init__.py"
    if module_file.is_file() and not module_file.is_symlink():
        return module_file, False
    if package_file.is_file() and not package_file.is_symlink():
        return package_file, True
    return None


def _head_blobs(root: Path) -> dict[str, str]:
    global _BLOBS
    if _BLOBS is None:
        text = _git(root, "ls-tree", "-r", "HEAD")
        found: dict[str, str] = {}
        for line in text.splitlines():
            meta, _sep, rel = line.partition("\t")
            parts = meta.split(" ")
            if len(parts) == 3 and rel:
                found[rel] = parts[2]
        _BLOBS = found
    return _BLOBS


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
    except (OSError, subprocess.CalledProcessError) as exc:
        raise BindingError("git_failed") from exc
    return result.stdout
