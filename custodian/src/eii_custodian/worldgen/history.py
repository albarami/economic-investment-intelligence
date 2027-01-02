"""SYN-35/60: immutable specifications from commits before candidate access.

An ancestry relation establishes order; filesystem mtimes and commit wall-clock
dates do not. Every historical byte version is retained by its content hash.

The disk and the index are compared with the run's commit by this module's own
code, entry by entry: the kind, the executable bit and the object name worked
out from the file's own bytes. No command asked of git looks at the disk, so no
index mark, attribute, filter, clock or stat setting of the repository takes
part. The listing of the commit is proved too: its folder objects are rebuilt
from it and must hash to the tree that the commit's own bytes name. A nested
repository is judged by the same code. Named specifications also have their
working bytes checked against the committed blob.

The past is proved in the same way. Every commit behind the run's commit, each
folder on the way to a named specification and each of its versions is hashed
here to the very name it was asked by, and every parent line is followed. A
history that is cut short, forged or missing an object is refused; no commit
graph file, shallow mark, alternate store or fetch on demand takes part.

Untracked files stay out of the question. Named specifications are opened below
the root by descriptors without following links, judged as plain files and read
from those same descriptors, so a name exchanged after opening cannot redirect
their bytes. In-place writes during a read and exchanges during the whole-tree
comparison remain limits of the check.
"""

from __future__ import annotations

import hashlib
import io
import os
import re
import shutil
import stat
import subprocess
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from eii_custodian.worldgen.employment.constants import NESTED_REPOSITORY_LIMIT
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
NESTED_LIMIT = NESTED_REPOSITORY_LIMIT
PIECE = io.DEFAULT_BUFFER_SIZE
Entries = dict[bytes, tuple[bytes, str]]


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
        "GIT_NO_LAZY_FETCH": "1",
    }


def _git(root: Path, *args: str, stdin: bytes = b"") -> bytes:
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
            "-c",
            "core.commitGraph=false",
            *args,
        ],
        input=stdin,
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
    # Read includes explicitly; no other command is asked before this check.
    names = _git(root, "config", "--includes", "--null", "--name-only", "--list")
    if any(name.lower().startswith(b"filter.") for name in names.split(b"\0")):
        refuse("SPEC_HISTORY")
    return root


def _file(root: Path, name: str) -> bytes:
    parts = relative_path(name).parts
    folders = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    handles: list[int] = []
    changed = False
    body = b""
    try:
        handles.append(os.open(root, folders))
        for part in parts[:-1]:
            handles.append(os.open(part, folders, dir_fd=handles[-1]))
        handles.append(
            os.open(
                parts[-1],
                os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                dir_fd=handles[-1],
            )
        )
        info = os.fstat(handles[-1])
        # A second name could stand anywhere: nothing of such a file is read.
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            changed = True
        else:
            body = b"".join(iter(lambda: os.read(handles[-1], PIECE), b""))
    except OSError:
        changed = True
    finally:
        for handle in reversed(handles):
            os.close(handle)
    if changed:
        refuse("SPEC_CHANGED")
    return body


def _object_name(kind: bytes, size: int, pieces: Iterable[bytes], width: int) -> str:
    """The name git gives an object, worked out here from its bytes alone."""
    for algorithm in ("sha1", "sha256"):
        digest = hashlib.new(algorithm, usedforsecurity=False)
        if len(digest.hexdigest()) == width:
            break
    digest.update(kind + b" " + str(size).encode() + b"\0")
    for piece in pieces:
        digest.update(piece)
    return digest.hexdigest()


def _proved(root: Path, names: Iterable[str], kind: bytes) -> dict[str, bytes]:
    """Objects of one kind, each hashed here to the very name it was asked by."""
    wanted = sorted(set(names))
    asked = "".join(name + "\n" for name in wanted).encode()
    out = _git(root, "cat-file", "--batch", stdin=asked)
    bodies = {}
    at = 0
    for name in wanted:
        end = out.index(b"\n", at)
        head = out[at:end].split(b" ")
        if head[1:-1] != [kind]:
            refuse("SPEC_HISTORY")
        body = out[end + 1 : end + 1 + int(head[-1])]
        if _object_name(kind, len(body), [body], len(name)) != name:
            refuse("SPEC_HISTORY")
        bodies[name] = body
        at = end + 1 + len(body) + 1
    return bodies


def _ancestors(root: Path, run_commit: str) -> dict[str, str]:
    """The tree of every commit behind the run's commit, by proved parent lines."""
    listed = _git(root, "rev-list", run_commit).decode().split()
    bodies = _proved(root, listed, b"commit")
    trees: dict[str, str] = {}
    queue = [run_commit]
    while queue:
        commit = queue.pop()
        if commit in trees:
            continue
        if commit not in bodies:
            refuse("SPEC_HISTORY")
        head = bodies[commit].split(b"\n\n", 1)[0].split(b"\n")
        trees[commit] = head[0].removeprefix(b"tree ").decode()
        queue.extend(
            line.removeprefix(b"parent ").decode()
            for line in head
            if line.startswith(b"parent ")
        )
    return trees


def _at_path(
    root: Path, trees: dict[str, str], parts: tuple[str, ...]
) -> dict[str, str]:
    """The file object that one path names in each commit, through proved folders."""
    at = dict(trees)
    for index, part in enumerate(parts):
        folders = _proved(root, at.values(), b"tree")
        last = index + 1 == len(parts)
        found = {}
        for commit, tree in at.items():
            body = folders[tree]
            start = 0
            while start < len(body):
                space = body.index(b" ", start)
                end = body.index(b"\0", space)
                stop = end + 1 + len(bytes.fromhex(tree))
                mode = body[start:space]
                if body[space + 1 : end] == part.encode() and last == (
                    mode not in (b"40000", b"160000")
                ):
                    found[commit] = body[end + 1 : stop].hex()
                start = stop
        at = found
    return at


def _rows(listing: bytes) -> list[tuple[bytes, list[bytes]]]:
    """The path and the fields of each row of a listing that ends rows with NUL."""
    rows = []
    for row in listing.split(b"\0")[:-1]:
        fields, _, name = row.partition(b"\t")
        rows.append((name, fields.split(b" ")))
    return rows


def _tree_name(entries: Entries, width: int) -> str:
    """Rebuild every folder object of a full listing; the name of the top one."""
    folders: dict[bytes, Entries] = {b"": {}}
    for path, entry in entries.items():
        folder, _, leaf = path.rpartition(b"/")
        folders.setdefault(folder, {})[leaf] = entry
        while folder:
            folder = folder.rpartition(b"/")[0]
            folders.setdefault(folder, {})
    name = ""
    for folder in sorted(folders, key=lambda item: -len(item.split(b"/")) * bool(item)):
        rows = sorted(
            (leaf + b"/" * (mode == b"40000"), mode, leaf, oid)
            for leaf, (mode, oid) in folders[folder].items()
        )
        body = b"".join(
            mode + b" " + leaf + b"\0" + bytes.fromhex(oid)
            for _key, mode, leaf, oid in rows
        )
        name = _object_name(b"tree", len(body), [body], width)
        if folder:
            parent, _, leaf = folder.rpartition(b"/")
            folders[parent][leaf] = (b"40000", name)
    return name


def _entries(root: Path, commit: str) -> Entries:
    """Mode and object name of every path of the commit, proved by our own hash."""
    body = _proved(root, [commit], b"commit")[commit]
    listing = _git(root, "ls-tree", "-r", "-z", "--full-tree", commit)
    entries = {
        name: (mode, oid.decode()) for name, (mode, _kind, oid) in _rows(listing)
    }
    if b"tree " + _tree_name(entries, len(commit)).encode() != body.split(b"\n")[0]:
        refuse("SPEC_HISTORY")
    return entries


def _file_name(path: bytes, executable: bool, width: int, *, single: bool) -> str:
    """Object name of a plain file, read in pieces; a link is never followed.

    A named specification has one name only: with a second one no byte is read.
    """
    handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        state = os.fstat(handle)
        if (
            not stat.S_ISREG(state.st_mode)
            or bool(state.st_mode & stat.S_IXUSR) != executable
            or (single and state.st_nlink != 1)
        ):
            refuse("SPEC_CHANGED")
        pieces = iter(lambda: os.read(handle, PIECE), b"")
        return _object_name(b"blob", state.st_size, pieces, width)
    finally:
        os.close(handle)


def _same_on_disk(
    root: Path, entries: Entries, single: frozenset[bytes] = frozenset()
) -> list[tuple[Path, str]]:
    """Kind, executable bit and bytes of every entry, none of them outside the root.

    No link is followed, on the way to an entry or at it. The nested repositories
    are returned for the caller to judge.
    """
    base = os.fsencode(root)
    folders: set[bytes] = set()
    nested = []
    changed = False
    try:
        # Before any byte of any file: another entry can be the second name.
        if any(os.lstat(os.path.join(base, name)).st_nlink != 1 for name in single):
            refuse("SPEC_CHANGED")
        for name, (mode, wanted) in entries.items():
            if not {b"", b".", b".."}.isdisjoint(name.split(b"/")):
                refuse("SPEC_CHANGED")
            folder = name.rpartition(b"/")[0]
            while folder and folder not in folders:
                if not stat.S_ISDIR(os.lstat(os.path.join(base, folder)).st_mode):
                    refuse("SPEC_CHANGED")
                folders.add(folder)
                folder = folder.rpartition(b"/")[0]
            path = os.path.join(base, name)
            if mode == b"160000":
                if not stat.S_ISDIR(os.lstat(path).st_mode):
                    refuse("SPEC_CHANGED")
                nested.append((Path(os.fsdecode(path)), wanted))
            elif mode == b"120000":
                goal = os.readlink(path)
                if _object_name(b"blob", len(goal), [goal], len(wanted)) != wanted:
                    refuse("SPEC_CHANGED")
            elif (
                _file_name(path, mode == b"100755", len(wanted), single=name in single)
                != wanted
            ):
                refuse("SPEC_CHANGED")
    except OSError:
        changed = True
    if changed:
        refuse("SPEC_CHANGED")
    return nested


def _unchanged(
    root: Path, commit: str, single: frozenset[bytes], depth: int = 0
) -> None:
    """The index and the disk of one repository hold exactly its commit's tree."""
    if depth > NESTED_LIMIT:
        refuse("SPEC_HISTORY")
    entries = _entries(root, commit)
    rows = _rows(_git(root, "ls-files", "--stage", "-z"))
    staged = {
        name: (mode, oid.decode()) for name, (mode, oid, stage) in rows if stage == b"0"
    }
    if len(rows) != len(entries) or staged != entries:
        refuse("SPEC_CHANGED")
    for path, wanted in _same_on_disk(root, entries, single):
        if not os.path.lexists(path / ".git"):
            refuse("SPEC_CHANGED")
        nested = _repository(path)
        if _git(nested, "rev-parse", "HEAD").decode().strip() != wanted:
            refuse("SPEC_CHANGED")
        _unchanged(nested, wanted, frozenset(), depth + 1)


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
        _unchanged(root, run_commit, frozenset(map(os.fsencode, names)))
        past = _ancestors(root, run_commit)
        files = []
        for name in sorted(names):
            parts = relative_path(name).parts
            commits = (
                _git(root, "rev-list", run_commit, "--", name).decode().splitlines()
            )
            if not commits or commits[0] == run_commit:
                refuse("SPEC_NOT_BEFORE_RUN")
            blobs = _at_path(root, past, parts)
            if any(commit not in blobs for commit in (*commits, run_commit)):
                refuse("SPEC_HISTORY")
            bodies = _proved(root, blobs.values(), b"blob")
            versions = [(commit, sha256(bodies[blobs[commit]])) for commit in commits]
            body = bodies[blobs[run_commit]]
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
