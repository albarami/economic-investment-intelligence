"""SYN-35/60: immutable specifications from commits before candidate access.

An ancestry relation establishes order; filesystem mtimes and commit wall-clock
dates do not. Every historical byte version is retained by its content hash.

Status does not see changes to non-specification files hidden by index flags
such as assume-unchanged or skip-worktree. Named specifications also have their
working bytes checked against the committed blob.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from eii_custodian.worldgen.sealed import (
    SealedWorldError,
    error_code,
    refuse,
    relative_path,
    sha256,
)


@dataclass(frozen=True, slots=True)
class SpecFile:
    name: str
    sha256: str
    introduced_commit: str
    versions: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class FrozenSpecs:
    run_commit: str
    files: tuple[SpecFile, ...]


GIT_PATH = "/usr/bin:/bin"


def _git_binary() -> str:
    found = shutil.which("git", path=GIT_PATH)
    if found is None or not Path(found).is_absolute():
        refuse("SPEC_HISTORY")
    return found


def _closed_env() -> dict[str, str]:
    """Git settings come from this map alone: no user, system or caller value."""
    return {
        "PATH": GIT_PATH,
        "LANG": "C",
        "LC_ALL": "C",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_NO_REPLACE_OBJECTS": "1",
        "GIT_GRAFT_FILE": os.devnull,
    }


def _git(root: Path, *args: str) -> bytes:
    result = subprocess.run(
        [
            _git_binary(),
            "-C",
            str(root),
            "--git-dir=" + str(root / ".git"),
            "--work-tree=" + str(root),
            "-c",
            "core.fsmonitor=false",
            "-c",
            "core.hooksPath=" + os.devnull,
            *args,
        ],
        capture_output=True,
        check=False,
        env=_closed_env(),
    )
    if result.returncode != 0:
        refuse("SPEC_HISTORY")
    return result.stdout


def _repository(root: Path) -> Path:
    root = root.resolve(strict=True)
    if not (root / ".git").exists():
        refuse("SPEC_HISTORY")
    # Read includes explicitly; no status/diff command runs before this check.
    names = _git(root, "config", "--includes", "--null", "--name-only", "--list")
    if any(name.lower().startswith(b"filter.") for name in names.split(b"\0")):
        refuse("SPEC_HISTORY")
    return root


def _file(root: Path, name: str) -> bytes:
    path = root
    for part in relative_path(name).parts:
        path = path / part
        if path.is_symlink():
            refuse("SPEC_CHANGED")
    return path.read_bytes()


def freeze_specs(root: Path, run_commit: str, names: tuple[str, ...]) -> FrozenSpecs:
    """All named specifications must already exist in a strict ancestor commit."""
    pending: str | None = None
    frozen: FrozenSpecs | None = None
    try:
        root = _repository(root)
        if (
            not re.fullmatch(r"[a-f0-9]{40}", run_commit)
            or not names
            or len(set(names)) != len(names)
            or _git(root, "rev-parse", "HEAD").decode().strip() != run_commit
        ):
            refuse("SPEC_HISTORY")
        if _git(
            root,
            "status",
            "--porcelain",
            "--untracked-files=no",
        ).strip():
            refuse("SPEC_CHANGED")
        files = []
        for name in sorted(names):
            relative_path(name)
            versions = []
            commits = (
                _git(root, "rev-list", run_commit, "--", name).decode().splitlines()
            )
            if not commits or commits[0] == run_commit:
                refuse("SPEC_NOT_BEFORE_RUN")
            for commit in commits:
                _git(root, "merge-base", "--is-ancestor", commit, run_commit)
                versions.append(
                    (commit, sha256(_git(root, "cat-file", "blob", f"{commit}:{name}")))
                )
            body = _git(root, "cat-file", "blob", f"{run_commit}:{name}")
            if sha256(_file(root, name)) != sha256(body):
                refuse("SPEC_CHANGED")
            files.append(SpecFile(name, sha256(body), commits[0], tuple(versions)))
        frozen = FrozenSpecs(run_commit, tuple(files))
    except SealedWorldError as error:
        pending = error_code(error, "SPEC_HISTORY")
    except Exception:
        pending = "SPEC_HISTORY"
    if pending is not None:
        refuse(pending)
    if frozen is None:
        refuse("SPEC_HISTORY")
    return frozen


def verify_specs(root: Path, frozen: FrozenSpecs) -> None:
    pending: str | None = None
    try:
        if type(frozen) is not FrozenSpecs:
            refuse("SPEC_HISTORY")
        if (
            freeze_specs(root, frozen.run_commit, tuple(f.name for f in frozen.files))
            != frozen
        ):
            refuse("SPEC_CHANGED")
    except SealedWorldError as error:
        pending = error_code(error, "SPEC_HISTORY")
    except Exception:
        pending = "SPEC_HISTORY"
    if pending is not None:
        refuse(pending)
