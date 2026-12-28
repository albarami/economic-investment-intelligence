"""Complete two-build byte comparison and retained SYN-65 hash lists.

This is an evidence harness, never a generator launcher. The caller supplies
two independently produced, authorized destinations. The world builder is
separate from this comparison.
"""

from __future__ import annotations

import ast
import io
import os
import stat
from dataclasses import dataclass
from pathlib import Path

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.sealed import SealedWorldError, relative_path, sha256


class _ReproError(SealedWorldError):
    """Keep comparison codes separate from the sealed scenario vocabulary."""

    def __init__(self, code: str) -> None:
        if type(code) is str and code in {
            "REPRO_DESTINATION",
            "REPRO_INVENTORY",
            "REPRO_BYTES",
        }:
            WorldRefusal.__init__(self, code)
        else:
            super().__init__()


@dataclass(frozen=True, slots=True)
class FileHash:
    name: str
    sha256: str


def _no_links(path: Path) -> None:
    if any(parent.is_symlink() for parent in (path, *path.parents)):
        raise _ReproError("REPRO_DESTINATION")


def require_empty_destinations(first: Path, second: Path) -> None:
    for path in (first, second):
        _no_links(path)
        if path.exists() and (not path.is_dir() or any(path.iterdir())):
            raise _ReproError("REPRO_DESTINATION")
    a, b = first.resolve(), second.resolve()
    if a == b or a in b.parents or b in a.parents:
        raise _ReproError("REPRO_DESTINATION")


def _scan_error(error: OSError) -> None:
    # os.walk otherwise omits an unreadable subtree without telling the caller.
    raise error


def _inventory(root: Path) -> tuple[tuple[FileHash, ...], tuple[str, ...]]:
    _no_links(root)
    if not root.is_dir():
        raise _ReproError("REPRO_INVENTORY")
    files, directories = [], []
    for directory, folders, names in os.walk(
        root, onerror=_scan_error, followlinks=False
    ):
        for name in sorted((*folders, *names)):
            path = Path(directory) / name
            key = path.relative_to(root).as_posix()
            relative_path(key)
            entry = path.lstat()
            if stat.S_ISDIR(entry.st_mode):
                directories.append(key)
            elif not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1:
                raise _ReproError("REPRO_INVENTORY")
            else:
                import hashlib

                with path.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                files.append(FileHash(key, digest))
    if not files:
        raise _ReproError("REPRO_INVENTORY")
    return tuple(sorted(files, key=lambda r: r.name)), tuple(sorted(directories))


def _same_bytes(first: Path, second: Path) -> bool:
    with first.open("rb") as a, second.open("rb") as b:
        while True:
            left, right = a.read(io.DEFAULT_BUFFER_SIZE), b.read(io.DEFAULT_BUFFER_SIZE)
            if left != right:
                return False
            if not left:
                return True


def compare_builds(first: Path, second: Path, evidence: Path) -> tuple[FileHash, ...]:
    try:
        a, b = first.resolve(), second.resolve()
        _no_links(evidence)
        if (
            a == b
            or a in b.parents
            or b in a.parents
            or evidence.resolve() in {a, b}
            or a in evidence.resolve().parents
            or b in evidence.resolve().parents
            or evidence.exists()
        ):
            raise _ReproError("REPRO_DESTINATION")
        left, left_dirs = _inventory(first)
        right, right_dirs = _inventory(second)
        evidence.mkdir()
        for name, rows in (("first.sha256", left), ("second.sha256", right)):
            (evidence / name).write_bytes(
                "".join(f"{row.sha256}  {row.name}\n" for row in rows).encode("utf-8")
            )
        if (
            tuple(row.name for row in left) != tuple(row.name for row in right)
            or left_dirs != right_dirs
        ):
            raise _ReproError("REPRO_INVENTORY")
        if left != right or any(
            not _same_bytes(first / row.name, second / row.name) for row in left
        ):
            raise _ReproError("REPRO_BYTES")
        if _inventory(first) != (left, left_dirs) or _inventory(second) != (
            right,
            right_dirs,
        ):
            raise _ReproError("REPRO_BYTES")
        return left
    except SealedWorldError:
        raise
    except (OSError, ValueError):
        pass
    raise _ReproError("REPRO_INVENTORY") from None


def audit_generator_source(body: bytes) -> str:
    """Deny ambient randomness and host/clock reads before fixture execution.

    This source guard supplements the enforcing launcher; it is not a sandbox.
    Existing stages must use their seed-derived stream rather than global draws.
    Hash-randomised set-iteration order is outside this source audit's reach.
    """
    try:
        tree = ast.parse(body)
        aliases = {
            "random": "random",
            "os": "os",
            "datetime": "datetime",
            "time": "time",
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for item in node.names:
                    aliases[item.asname or item.name] = item.name
            if isinstance(node, ast.ImportFrom):
                for item in node.names:
                    aliases[item.asname or item.name] = (
                        (node.module or "") + "." + item.name
                    )

        def name(node: ast.expr) -> str:
            if isinstance(node, ast.Name):
                return aliases.get(node.id, node.id)
            if isinstance(node, ast.Attribute):
                return name(node.value) + "." + node.attr
            return ""

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            called = name(node.func)
            if (
                called.startswith(("time.", "secrets.", "uuid."))
                or called
                in {"os.getpid", "os.urandom", "os.uname", "socket.gethostname"}
                or called.endswith((".now", ".utcnow", ".today"))
                or (
                    called.startswith("random.")
                    and (
                        called != "random.Random"
                        or not node.args
                        or isinstance(node.args[0], ast.Starred)
                        or (
                            isinstance(node.args[0], ast.Constant)
                            and node.args[0].value is None
                        )
                    )
                )
                or (
                    ".random." in called
                    and not (
                        called
                        in {"numpy.random.SeedSequence", "numpy.random.default_rng"}
                        and node.args
                        and not isinstance(node.args[0], ast.Starred)
                        and not (
                            isinstance(node.args[0], ast.Constant)
                            and node.args[0].value is None
                        )
                    )
                )
            ):
                raise _ReproError("REPRO_BYTES")
        return sha256(body)
    except SealedWorldError:
        raise
    except (SyntaxError, ValueError, UnicodeError):
        pass
    raise _ReproError("REPRO_BYTES") from None
