"""Launcher-only, descriptor-bound register inputs (decision 0323).

Only invented inputs may exercise these places until the decision and its
security proof are accepted. This module does not enable the world command.
"""

from __future__ import annotations

import errno
import hashlib
import os
import stat
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import NoReturn, Self

import sandbox_launch as launch
import sandbox_profiles as tables
import world_inputs as world

SETTING = "EII_REGISTER_BUNDLE"
ACTIVITY_MAP = Path("custodian/register_activity_map.json")
ACTIVITY_DIGEST = Path("custodian/register_activity_map.json.sha256")
BUNDLE_ROLES = (
    "bundle_manifest",
    "bundle_company",
    "bundle_snapshot",
    "pin",
    "activity_map",
)
SNAPSHOT_ROLES = (
    "snapshot_manifest",
    "snapshot_coverage",
    "snapshot_entity",
    "snapshot_establishment",
    "snapshot_activity",
)
_BUNDLE_NAMES = (
    ("bundle_manifest", "manifest.json"),
    ("bundle_company", "pub_register_company.parquet"),
    ("bundle_snapshot", "pub_register_snapshot.parquet"),
)
_SNAPSHOT_NAMES = (
    ("snapshot_manifest", "feed_manifest.json"),
    ("snapshot_coverage", "coverage.json"),
    ("snapshot_entity", "legal_entity.csv"),
    ("snapshot_establishment", "establishment.csv"),
    ("snapshot_activity", "establishment_activity.csv"),
)
_READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
Identity = tuple[int, int]


def _refuse(code: str) -> NoReturn:
    error = world.WorldInputError(code)
    error.args = ("register: " + code,)
    raise error


def _operation(operation: str, step: str, expected: str) -> None:
    if operation != "build-world" or step != expected:
        _refuse("WORLD_INPUT_OPERATION")


def admit(operation: str, environ: Mapping[str, str]) -> Path:
    """Apply the existing setting admission rules to the launcher-only setting."""
    problem = None
    folder = None
    try:
        folder = world.admit(operation, {world.SETTING: environ.get(SETTING, "")})
    except world.WorldInputError as error:
        problem = error.code
    except (OSError, ValueError, TypeError):
        problem = "WORLD_INPUT_SETTING"
    if problem is not None or folder is None:
        _refuse(problem or "WORLD_INPUT_SETTING")
    return folder


def _identity(descriptor: int) -> Identity:
    status = os.fstat(descriptor)
    return status.st_dev, status.st_ino


def _parents(descriptor: int) -> set[Identity]:
    """Walk '..' from the held directory; aliases have the same identities."""
    found: set[Identity] = set()
    current = world._hold_apart(os.dup(descriptor))
    try:
        while (identity := _identity(current)) not in found:
            found.add(identity)
            parent = world._hold_apart(
                os.open("..", world.SCRATCH_OPEN, dir_fd=current)
            )
            previous, current = current, parent
            os.close(previous)
    finally:
        os.close(current)
    return found


@dataclass(repr=False)
class Opened:
    """Own each descriptor exactly once, including those not handed to the child."""

    members: dict[str, int] = field(default_factory=dict)
    _owned: list[int] = field(default_factory=list)
    _roots: set[Identity] = field(default_factory=set)
    _protected: list[int] = field(default_factory=list)
    _seen: set[Identity] = field(default_factory=set)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *ignored: object) -> None:
        self.close()

    def close(self) -> None:
        """Forget an owned number before closing it; a second close is harmless."""
        while self._owned:
            world._close_quietly(self._owned.pop())
        self.members.clear()

    def keep(self, descriptor: int) -> int:
        descriptor = world._hold_apart(descriptor)
        self._owned.append(descriptor)
        return descriptor

    def protect(self, descriptor: int) -> None:
        self._roots.add(_identity(descriptor))
        self._protected.append(descriptor)

    def check_aliases(self, descriptors: Mapping[Path, int]) -> None:
        """Check every actual directory bind, regardless of its path or role."""
        problem = None
        try:
            ancestors = set().union(*(_parents(fd) for fd in self._protected))
            for descriptor in descriptors.values():
                if not stat.S_ISDIR(os.fstat(descriptor).st_mode):
                    continue
                if _identity(descriptor) in ancestors or self._roots.intersection(
                    _parents(descriptor)
                ):
                    problem = "WORLD_INPUT_ALIAS"
                    break
        except OSError:
            problem = "WORLD_INPUT_ALIAS"
        if problem is not None:
            _refuse(problem)

    def check_layout(
        self,
        profile: tables.Profile,
        layout: launch.Layout,
        interpreter: launch.Interpreter,
    ) -> None:
        """Give alias refusal priority over the launcher's generic overlap check.

        The actual bound descriptors are checked again before binding, so this
        early check cannot authorise a changed directory.
        """
        with Opened() as temporary:
            problem = None
            try:
                folders = {
                    path: temporary.keep(os.open(path, world.SCRATCH_OPEN))
                    for path, is_folder in launch.mount_sources(
                        profile, layout, interpreter
                    )
                    if is_folder and path != layout.extensions
                }
                self.check_aliases(folders)
            except world.WorldInputError as error:
                problem = error.code
            except OSError:
                problem = "WORLD_INPUT_ALIAS"
            if problem is not None:
                _refuse(problem)


def _open(held: Opened, name: Path | str, parent: int | None) -> int:
    descriptor = -1
    problem = None
    try:
        descriptor = os.open(name, _READ, dir_fd=parent)
    except OSError as error:
        problem = (
            "WORLD_INPUT_LINK" if error.errno == errno.ELOOP else "WORLD_INPUT_MEMBER"
        )
    if problem is not None:
        _refuse(problem)
    return held.keep(descriptor)


def _directory(held: Opened, path: Path, parent: int | None = None) -> int:
    descriptor = _open(held, path if parent is None else path.name, parent)
    status = os.fstat(descriptor)
    if not stat.S_ISDIR(status.st_mode):
        _refuse("WORLD_INPUT_KIND")
    if os.readlink(world.DESCRIPTOR_LINK.format(descriptor)) != str(path):
        _refuse("WORLD_INPUT_ALIAS")
    return descriptor


def _listing(descriptor: int, names: set[str]) -> None:
    if set(os.listdir(descriptor)) != names:
        _refuse("WORLD_INPUT_MEMBER")


def _member(held: Opened, parent: int, folder: Path, name: str, role: str) -> int:
    descriptor = _open(held, name, parent)
    world._judge_member(descriptor, folder, os.fstat(parent), name, held._seen)
    held.members[role] = descriptor
    return descriptor


def _hash(descriptor: int) -> str:
    """Hash the admitted object without another open or a shared file offset."""
    value = hashlib.sha256()
    offset = 0
    while body := os.pread(descriptor, 1024 * 1024, offset):
        value.update(body)
        offset += len(body)
    return value.hexdigest()


def _digest(descriptor: int) -> str:
    text = ""
    try:
        text = world._read_channel(descriptor).decode("ascii")
    except (OSError, world.WorldAnswerError, UnicodeError, ValueError, TypeError):
        pass
    if world.DIGEST_PATTERN.fullmatch(text) is None:
        _refuse("digest")
    return text


def _map(held: Opened, code_root: Path) -> None:
    path = code_root / ACTIVITY_MAP
    parent = _directory(held, path.parent)
    descriptor = _member(held, parent, path.parent, path.name, "activity_map")
    checksum = _member(held, parent, path.parent, ACTIVITY_DIGEST.name, "map_digest")
    del held.members["map_digest"]
    if _hash(descriptor) != _digest(checksum):
        _refuse("digest")


def _bundle(held: Opened, folder: Path) -> None:
    root = _directory(held, folder)
    _listing(root, {"register_bundle", "register_bundle_pin.json"})
    sub = folder / "register_bundle"
    bundle = _directory(held, sub, root)
    _listing(bundle, {"manifest.json", "tables"})
    tab = _directory(held, sub / "tables", bundle)
    _listing(tab, {"pub_register_company.parquet", "pub_register_snapshot.parquet"})
    for role, name in _BUNDLE_NAMES:
        _member(
            held,
            bundle if role == "bundle_manifest" else tab,
            sub if role == "bundle_manifest" else sub / "tables",
            name,
            role,
        )
    _member(held, root, folder, "register_bundle_pin.json", "pin")
    held.protect(root)


def open_bundle(
    operation: str,
    environ: Mapping[str, str],
    layout: launch.Layout,
    reviewed_pin_fd: int | None,
    *,
    step: str = "second",
    mode: str = "read-only",
) -> Opened:
    """Open the closed bundle, pin and repository map; never retain a refusal."""
    _operation(operation, step, "second")
    folder = admit(operation, environ)
    if mode != "read-only":
        _refuse("WORLD_INPUT_MODE")
    held = Opened()
    complete = False
    problem = None
    try:
        _bundle(held, folder)
        _map(held, layout.code_root)
        if reviewed_pin_fd is None or _hash(held.members["pin"]) != _digest(
            reviewed_pin_fd
        ):
            _refuse("digest")
        complete = True
    except world.WorldInputError as error:
        problem = error.code
    except (world.WorldAnswerError, UnicodeError):
        problem = "digest"
    except (OSError, ValueError, TypeError):
        problem = "WORLD_INPUT_MEMBER"
    finally:
        if not complete:
            held.close()
    if problem is not None:
        _refuse(problem)
    return held


def open_snapshot(
    operation: str,
    folder: Path,
    expected_digest: str,
    *,
    step: str = "snapshot",
    mode: str = "read-only",
) -> Opened:
    """Open exactly the sealed snapshot, checked against the sealing digest."""
    _operation(operation, step, "snapshot")
    if mode != "read-only":
        _refuse("WORLD_INPUT_MODE")
    held = Opened()
    complete = False
    problem = None
    try:
        root = _directory(held, folder)
        _listing(root, {name for _, name in _SNAPSHOT_NAMES})
        for role, name in _SNAPSHOT_NAMES:
            _member(held, root, folder, name, role)
        held.protect(root)
        if (
            not isinstance(expected_digest, str)
            or world.DIGEST_PATTERN.fullmatch(expected_digest) is None
            or _hash(held.members["snapshot_manifest"]) != expected_digest
        ):
            _refuse("digest")
        complete = True
    except world.WorldInputError as error:
        problem = error.code
    except (OSError, ValueError, TypeError):
        problem = "WORLD_INPUT_MEMBER"
    finally:
        if not complete:
            held.close()
    if problem is not None:
        _refuse(problem)
    return held


def register_argv(
    operation: str, step: str | None, members: Mapping[str, int]
) -> list[str]:
    """Build only a complete, read-only role set, with its own sealed root."""
    if not members:
        return []
    if operation != "build-world" or step not in {"second", "snapshot"}:
        _refuse("WORLD_INPUT_OPERATION")
    roles = BUNDLE_ROLES if step == "second" else SNAPSHOT_ROLES
    if set(members) != set(roles) or any(
        type(fd) is not int or fd < 3 for fd in members.values()
    ):
        _refuse("WORLD_INPUT_MEMBER")
    argv = ["--tmpfs", "/register"]
    folders = (
        ("/register/bundle", "/register/bundle/tables")
        if step == "second"
        else ("/register/snapshot",)
    )
    for folder in folders:
        argv += [tables.MAKE_FOLDER, folder]
    for role, destination in tables.REGISTER_MOUNT_ROLES:
        if role in members:
            argv += [tables.READ_ONLY_BIND, str(members[role]), destination]
    return [*argv, "--remount-ro", "/register"]


def run_snapshot_step(
    layout: launch.Layout,
    command: Sequence[str],
    folder: Path,
    writable: Path,
    expected_digest: str,
    timeout: float = tables.TIMEOUT_SECONDS,
) -> str:
    """Run a later step, returning only its closed answer through private pipes."""
    if world._channel_busy():
        raise launch.SandboxError(world.CHANNEL_BUSY)
    problem = None
    failure: Exception = launch.SandboxError(world.STEP_SANDBOX_FAILED)
    try:
        return _snapshot_step(
            layout, command, folder, writable, expected_digest, timeout
        )
    except world.WorldInputError as error:
        problem = error.code
    except world.WorldAnswerError:
        failure = world.WorldAnswerError()
    except launch.SandboxError as error:
        failure = type(error)(world.STEP_SANDBOX_FAILED, cause=error.cause)
    except Exception:
        pass
    if problem is not None:
        _refuse(problem)
    raise failure


def _snapshot_step(
    layout: launch.Layout,
    command: Sequence[str],
    folder: Path,
    writable: Path,
    expected_digest: str,
    timeout: float,
) -> str:
    with open_snapshot("build-world", folder, expected_digest) as held:
        incoming, writer, reader, outgoing = (world._End() for _ in range(4))
        try:
            incoming.number, writer.number = world._held_pipe()
            reader.number, outgoing.number = world._held_pipe()
            world._write_channel(writer.number, expected_digest.encode("ascii"))
            os.close(writer.give_up())
            world._bind_channel(incoming, tables.WORLD_CHANNEL_IN)
            world._bind_channel(outgoing, tables.WORLD_CHANNEL_OUT)
            ended = world._run_world_step(
                replace(layout, vault=writable),
                command,
                timeout,
                {},
                {"in": tables.WORLD_CHANNEL_IN, "out": tables.WORLD_CHANNEL_OUT},
                register_inputs=held,
                register_step="snapshot",
            )
            world._close_quietly(incoming.give_up())
            world._close_quietly(outgoing.give_up())
            answer = world._parse_step_two(world._read_channel(reader.number))
        finally:
            for end in (incoming, writer, reader, outgoing):
                world._close_quietly(end.give_up())
        if answer == "passed" and ended.returncode != 0:
            raise world.WorldAnswerError
        return answer
