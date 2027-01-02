"""Admission of the world-build private inputs.

The launcher admits one folder, checks each member on its open descriptor,
and hands the set read-only to two sandboxed steps. Errors name the setting
and a closed code, nothing else.
"""

from __future__ import annotations

import errno
import fcntl
import json
import os
import re
import secrets
import stat
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn

import sandbox_launch as launch
import sandbox_profiles as tables
from operations.closed_folder import Closed, closed_folder
from operations.common import Refusal

if TYPE_CHECKING:
    import register_places

SETTING = tables.WORLD_SETTING
WORLD_OPERATION = tables.WORLD_OPERATION
ANSWER_LIMIT = 4096
ANSWER_REFUSED = "the world step answer is not accepted"
STEP_ONE_WROTE = "the first world step wrote into its folder"
STEP_SETUP_FAILED = "the world step could not enter the sandbox"
STEP_TIMED_OUT = "the world step ran past its time limit"
STEP_SANDBOX_FAILED = "the world step did not start"
SCRATCH_LEFT = "the first world step's folder was not removed"
SCRATCH_NOT_MADE = "the first world step's folder was not made"
STEP_PREFIX = "invented-world-step-"
STEP_INSIDE = "write"
CHANNEL_BUSY = "world channel descriptors are in use"
CHANNEL_FLOOR = max(tables.WORLD_CHANNEL_OUT, tables.WORLD_CHANNEL_IN) + 1
SCRATCH_OPEN = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
SCRATCH_PATH = os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
OWNER_RIGHTS = stat.S_IRWXU
CLOSED_CODES = (
    "missing_declared_format",
    "missing_sha256",
    "missing_metadata",
    "declared_format_shape",
    "declared_format_minimum",
    "declared_format_unit",
    "digest",
)
SECOND_STEP_CODES = (
    *CLOSED_CODES,
    "readable",
    "columns_known",
    "columns_present",
    "no_identifying_column",
    "rows_complete",
    "whole_numbers",
    "amounts",
    "minimums",
    "codes",
    "one_row_per_cell",
    "pooled_band_requires_pooled_activity",
    "workforce_no_payroll",
    "overlapping_cells",
    "salary_rounding",
    "missing_classification",
    "shares",
    "missing_further_entry",
    "undeclared_table",
    "sandbox_refused",
    "unmapped_category",
    "MISSING_TOLERANCE",
    "FIT_OUT_OF_TOLERANCE",
    "mismatched_period",
    "mismatched_population",
    "unsupported_coverage",
    "step_failed",
)
# Every code that a refusal of the admission or of a member can carry.
ADMISSION_CODES = frozenset(
    {
        "WORLD_INPUT_ALIAS",
        "WORLD_INPUT_KIND",
        "WORLD_INPUT_LINK",
        "WORLD_INPUT_MEMBER",
        "WORLD_INPUT_MODE",
        "WORLD_INPUT_OPERATION",
        "WORLD_INPUT_SETTING",
        "digest",
    }
)
NAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]+\.csv$")
DIGEST_PATTERN = re.compile(r"^[0-9a-f]{64}$")
ROLE_PLACES = dict(tables.WORLD_MOUNT_ROLES)
FIRST_NAMES = dict(tables.WORLD_FIRST_TABLE)
OPEN_FLAGS = launch.OPEN_FLAGS
DESCRIPTOR_LINK = launch.DESCRIPTOR_LINK


class WorldInputError(Exception):
    """A closed refusal of the calibration set."""

    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(f"{SETTING}: {code}")


class StepFolderNotMade(launch.SandboxError):
    """The write folder of the first step was not made, so no step started."""


class StepFolderStays(launch.SandboxError):
    """The write folder of the first step stays, and can hold private bytes."""


class WorldAnswerError(Exception):
    """The step answer is not accepted. The text repeats nothing of it."""

    def __init__(self) -> None:
        super().__init__(ANSWER_REFUSED)


@dataclass(frozen=True)
class WorldStepsResult:
    """What the two world steps returned."""

    code: str
    gender_drawn: bool


def _refuse(code: str) -> NoReturn:
    error = WorldInputError(code)
    error.__cause__ = None
    error.__context__ = None
    error.__suppress_context__ = True
    raise error


def admit(operation: str, environ: Mapping[str, str]) -> Path:
    """Admit the production world build and return its calibration folder.

    Args:
        operation: The command or profile that asks for the set.
        environ: The environment to read. Only ``EII_CALIBRATION_TABLE`` is looked up.

    Returns:
        The admitted folder.

    Raises:
        WorldInputError: The operation or the setting is refused.
    """
    if operation != WORLD_OPERATION:
        _refuse("WORLD_INPUT_OPERATION")
    raw = environ.get(SETTING)
    if raw is None or raw == "":
        _refuse("WORLD_INPUT_SETTING")
    folder = Path(raw)
    if not folder.is_absolute() or ".." in folder.parts:
        _refuse("WORLD_INPUT_SETTING")
    try:
        status = os.lstat(folder)
    except OSError:
        status = None
    if status is None or not stat.S_ISDIR(status.st_mode):
        _refuse("WORLD_INPUT_SETTING")
    root = launch.ROOT
    resolved = Path(os.path.abspath(folder))
    inside_repo = resolved == root or root in resolved.parents
    if inside_repo or resolved in root.parents:
        _refuse("WORLD_INPUT_SETTING")
    return folder


def check_member(role: str, file_name: str, mode: str) -> None:
    """Refuse an unlisted role, a bad name or a writable mode, before opening.

    Args:
        role: The closed role.
        file_name: The host file name of that role.
        mode: The requested mount mode.

    Raises:
        WorldInputError: The role, the name or the mode is refused.
    """
    if role not in ROLE_PLACES:
        _refuse("WORLD_INPUT_MEMBER")
    if role == "declaration":
        if file_name != tables.WORLD_DECLARATION_NAME:
            _refuse("WORLD_INPUT_MEMBER")
    elif role in FIRST_NAMES:
        if file_name != FIRST_NAMES[role]:
            _refuse("WORLD_INPUT_MEMBER")
    else:
        if (
            NAME_PATTERN.fullmatch(file_name) is None
            or file_name in tables.WORLD_FIXED_NAMES
        ):
            _refuse("WORLD_INPUT_MEMBER")
    if mode != "read-only":
        _refuse("WORLD_INPUT_MODE")


def _close_quietly(descriptor: int) -> None:
    if descriptor >= 0:
        try:
            os.close(descriptor)
        except OSError:
            return


def _hold_apart(descriptor: int) -> int:
    """Move a descriptor off the two fixed channel numbers and close the first."""
    if descriptor not in (tables.WORLD_CHANNEL_OUT, tables.WORLD_CHANNEL_IN):
        return descriptor
    try:
        moved = fcntl.fcntl(descriptor, fcntl.F_DUPFD_CLOEXEC, CHANNEL_FLOOR)
    except OSError:
        _close_quietly(descriptor)
        raise
    try:
        os.close(descriptor)
    except OSError:
        # Linux gives the number free also when a close fails: never close it again.
        _close_quietly(moved)
        raise
    return moved


def _target_held(target: int) -> bool:
    try:
        os.fstat(target)
    except OSError:
        return False
    return True


def _readable(status: os.stat_result) -> bool:
    mode = status.st_mode
    if status.st_uid == os.geteuid():
        return bool(mode & stat.S_IRUSR)
    if status.st_gid == os.getegid():
        return bool(mode & stat.S_IRGRP)
    return bool(mode & stat.S_IROTH)


def _judge_member(
    descriptor: int,
    folder: Path,
    folder_status: os.stat_result,
    file_name: str,
    seen: set[tuple[int, int]],
) -> None:
    try:
        status = os.fstat(descriptor)
        seen_path = os.readlink(DESCRIPTOR_LINK.format(descriptor))
    except OSError:
        status = None
        seen_path = ""
    if status is None:
        _refuse("WORLD_INPUT_MEMBER")
    if stat.S_ISLNK(status.st_mode):
        _refuse("WORLD_INPUT_LINK")
    if not stat.S_ISREG(status.st_mode):
        _refuse("WORLD_INPUT_KIND")
    if status.st_nlink != 1:
        _refuse("WORLD_INPUT_LINK")
    expected = str(folder / file_name)
    identity = (status.st_dev, status.st_ino)
    if (
        seen_path != expected
        or status.st_dev != folder_status.st_dev
        or identity in seen
    ):
        _refuse("WORLD_INPUT_ALIAS")
    if not _readable(status):
        _refuse("WORLD_INPUT_MEMBER")
    seen.add(identity)


def _open_folder(folder: Path) -> tuple[int, os.stat_result]:
    descriptor = -1
    try:
        descriptor = os.open(folder, OPEN_FLAGS)
        status = os.fstat(descriptor)
        os.readlink(DESCRIPTOR_LINK.format(descriptor))
    except OSError:
        _close_quietly(descriptor)
        descriptor = -1
        status = None
    if descriptor < 0 or status is None:
        _refuse("WORLD_INPUT_SETTING")
    if stat.S_ISLNK(status.st_mode) or not stat.S_ISDIR(status.st_mode):
        _close_quietly(descriptor)
        _refuse("WORLD_INPUT_SETTING")
    return _hold_apart(descriptor), status


def _open_member(
    folder_fd: int,
    folder: Path,
    folder_status: os.stat_result,
    role: str,
    file_name: str,
    seen: set[tuple[int, int]],
    *,
    absent_ok: bool,
) -> int | None:
    check_member(role, file_name, "read-only")
    descriptor = -1
    missing = False
    failed = False
    try:
        descriptor = os.open(file_name, OPEN_FLAGS, dir_fd=folder_fd)
    except FileNotFoundError:
        missing = True
    except OSError as error:
        if error.errno == errno.ENOENT:
            missing = True
        else:
            failed = True
    if missing:
        if absent_ok or role == "declaration":
            return None
        _refuse("WORLD_INPUT_MEMBER")
    if failed:
        _refuse("WORLD_INPUT_MEMBER")
    problem = None
    try:
        _judge_member(descriptor, folder, folder_status, file_name, seen)
    except WorldInputError as error:
        problem = error.code
        _close_quietly(descriptor)
    if problem is not None:
        _refuse(problem)
    return _hold_apart(descriptor)


def _pairs_hook(pairs: list[tuple[str, object]]) -> dict[str, object]:
    found: dict[str, object] = {}
    for key, value in pairs:
        if key in found:
            raise WorldAnswerError
        found[key] = value
    return found


def _read_channel(descriptor: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        piece = os.read(descriptor, ANSWER_LIMIT + 1)
        if not piece:
            break
        total += len(piece)
        if total > ANSWER_LIMIT:
            raise WorldAnswerError
        chunks.append(piece)
    if not chunks:
        raise WorldAnswerError
    return b"".join(chunks)


def _write_channel(descriptor: int, payload: bytes) -> None:
    offset = 0
    while offset < len(payload):
        written = os.write(descriptor, payload[offset:])
        if written <= 0:
            raise OSError("channel write")
        offset += written


def _parse_step_one(payload: bytes) -> tuple[str, list[tuple[str, str]]]:
    if len(payload) > ANSWER_LIMIT:
        raise WorldAnswerError
    try:
        text = payload.decode("utf-8")
        loaded = json.loads(text, object_pairs_hook=_pairs_hook)
    except (UnicodeDecodeError, json.JSONDecodeError, WorldAnswerError):
        # Raised below, outside this handler: the caught error holds the answer.
        loaded = None
    if not isinstance(loaded, dict):
        raise WorldAnswerError
    keys = set(loaded)
    if keys == {"code"}:
        code = loaded["code"]
        if not isinstance(code, str) or code not in CLOSED_CODES:
            raise WorldAnswerError
        return code, []
    if keys != {"digest", "members"}:
        raise WorldAnswerError
    digest = loaded["digest"]
    members = loaded["members"]
    if not isinstance(digest, str) or DIGEST_PATTERN.fullmatch(digest) is None:
        raise WorldAnswerError
    if not isinstance(members, list):
        raise WorldAnswerError
    pairs: list[tuple[str, str]] = []
    roles: set[str] = set()
    names: set[str] = set()
    for item in members:
        if (
            not isinstance(item, list)
            or len(item) != 2
            or not isinstance(item[0], str)
            or not isinstance(item[1], str)
        ):
            raise WorldAnswerError
        role, name = item
        if role in roles or name in names:
            _refuse("WORLD_INPUT_MEMBER")
        check_member(role, name, "read-only")
        roles.add(role)
        names.add(name)
        pairs.append((role, name))
    if "companies" not in roles or "workforce" not in roles:
        _refuse("WORLD_INPUT_MEMBER")
    return digest, pairs


def _parse_step_two(payload: bytes) -> str:
    try:
        text = payload.decode("ascii").strip()
    except UnicodeDecodeError:
        # Raised below, outside this handler: the caught error holds the answer.
        text = ""
    if text == "passed" or text in SECOND_STEP_CODES:
        return text
    raise WorldAnswerError


def _channel_busy() -> bool:
    for number in (tables.WORLD_CHANNEL_OUT, tables.WORLD_CHANNEL_IN):
        try:
            os.fstat(number)
        except OSError:
            continue
        return True
    return False


class _End:
    """One end of a private pipe: the one number still to close here, or -1."""

    def __init__(self) -> None:
        self.number = -1

    def give_up(self) -> int:
        """Forget the number before it is closed or handed on, and return it."""
        number, self.number = self.number, -1
        return number


def _bind_channel(end: _End, target: int) -> None:
    source = end.number
    if _target_held(target) and source != target:
        raise launch.SandboxError(CHANNEL_BUSY)
    if source != target:
        os.dup2(source, target, inheritable=True)
        # The fixed number is owned from here; the source is closed once.
        end.number = target
        os.close(source)
    else:
        os.set_inheritable(target, True)


def _folder_empty(scratch_fd: int) -> bool:
    """Look through the descriptor, which reads the folder whatever its rights are."""
    try:
        return os.listdir(scratch_fd) == []
    except OSError:
        return False


def _is_folder(parent: int, name: str) -> bool:
    """Say whether a name is a real folder, and give its owner the rights back."""
    try:
        held = os.open(name, SCRATCH_PATH, dir_fd=parent)
    except NotADirectoryError:
        return False
    try:
        # The link of the descriptor names the opened folder and nothing else.
        os.chmod(DESCRIPTOR_LINK.format(held), OWNER_RIGHTS)
    finally:
        _close_quietly(held)
    return True


def _wipe_opened(top: int) -> None:
    """Empty one opened folder by names below it. A link is never followed.

    A folder inside a folder is lifted to the top before it is opened, so a
    deep nest costs neither a call nor a descriptor for each of its levels. A close
    that failed stops nothing and is an error when all is done.
    """
    closed = True
    os.fchmod(top, OWNER_RIGHTS)
    while names := os.listdir(top):
        for name in names:
            if not _is_folder(top, name):
                os.unlink(name, dir_fd=top)
                continue
            try:
                child = os.open(name, SCRATCH_OPEN, dir_fd=top)
            except NotADirectoryError:
                continue
            try:
                _lift_folders(child, top)
            finally:
                try:
                    os.close(child)
                except OSError:
                    closed = False
            with suppress(NotADirectoryError):
                os.rmdir(name, dir_fd=top)
    if not closed:
        raise OSError("a folder did not close")


def _lift_folders(folder: int, top: int) -> None:
    """Move the folders of a folder to the top and take everything else away."""
    for name in os.listdir(folder):
        if _is_folder(folder, name):
            # No name that a step could have chosen before.
            lifted = secrets.token_hex(16)
            os.rename(name, lifted, src_dir_fd=folder, dst_dir_fd=top)
        else:
            os.unlink(name, dir_fd=folder)


def step_place() -> Path:
    """The shared temporary place, by its own name.

    What a killed build left is only looked for here. So the next build finds it
    only when it runs with the same temporary place.
    """
    return Path(tempfile.gettempdir()).resolve()


class _NotPassed(Exception):
    """A result that is a refusal, so that a failed close takes no word from it."""

    def __init__(self, result: WorldStepsResult) -> None:
        super().__init__("not passed")
        self.result = result


@contextmanager
def _step_folder() -> Iterator[Closed]:
    """The write folder of the first step, in a closed folder that is not bound.

    The step can open its own folder to others while it runs. The closed one
    around it, in the shared temporary place, lets nobody else through.
    """

    def left(_before: object) -> str:
        return SCRATCH_LEFT

    try:
        with closed_folder(
            step_place(), STEP_PREFIX, STEP_INSIDE, left, file=False
        ) as own:
            yield own
    except Refusal as error:
        if error.reason == SCRATCH_LEFT:
            raise StepFolderStays(SCRATCH_LEFT) from None
        raise StepFolderNotMade(SCRATCH_NOT_MADE) from None


def _held_pipe() -> tuple[int, int]:
    # An end that could not be moved is closed already; only the other one is left.
    reader, writer = os.pipe()
    try:
        reader = _hold_apart(reader)
    except OSError:
        _close_quietly(writer)
        raise
    try:
        writer = _hold_apart(writer)
    except OSError:
        _close_quietly(reader)
        raise
    return reader, writer


def _run_world_step(
    layout: launch.Layout,
    command: Sequence[str],
    timeout: float,
    world_members: Mapping[str, int],
    world_channels: Mapping[str, int],
    *,
    register_inputs: register_places.Opened | None = None,
    register_step: str | None = None,
) -> launch.SandboxResult:
    """Run one private step and keep no output of it on a failure.

    A failure keeps its class and its closed cause. Everything else of it is
    left behind, so the new error is raised outside the handler.
    """
    failed = (launch.SandboxError, STEP_SANDBOX_FAILED)
    cause = launch.SandboxError.cause
    problem = None
    try:
        # Keep the existing call unchanged when no register setting was supplied.
        if register_inputs is not None:
            return launch.run_in_sandbox(
                "build-world",
                layout,
                command,
                timeout=timeout,
                world_members=world_members,
                world_channels=world_channels,
                register_inputs=register_inputs,
                register_step=register_step,
            )
        return launch.run_in_sandbox(
            "build-world",
            layout,
            command,
            timeout=timeout,
            world_members=world_members,
            world_channels=world_channels,
        )
    except WorldInputError as error:
        # Without register files the answer stays the closed sentence of a step.
        if register_inputs is not None:
            problem = error.code
    except launch.SandboxSetupError as error:
        failed, cause = (launch.SandboxSetupError, STEP_SETUP_FAILED), error.cause
    except launch.SandboxTimeout as error:
        failed, cause = (launch.SandboxTimeout, STEP_TIMED_OUT), error.cause
    except launch.SandboxError as error:
        cause = error.cause
    except Exception:
        pass
    if problem is not None:
        from register_places import _refuse as refuse_register

        refuse_register(problem)
    kind, sentence = failed
    raise kind(sentence, cause=cause)


def run_world_steps(
    operation: str,
    environ: Mapping[str, str],
    layout: launch.Layout,
    step_one: Sequence[str],
    step_two: Sequence[str],
    timeout: float,
    *,
    reviewed_pin_fd: int | None = None,
) -> WorldStepsResult:
    """Admit the set and run the two sandboxed steps.

    Args:
        operation: Must be the production world build.
        environ: Holds the one calibration setting.
        layout: The host folders of the world profile.
        step_one: The first inside program.
        step_two: The second inside program.
        timeout: Seconds for each step.

    Returns:
        The closed code or ``passed``, and whether gender was drawn.

    Raises:
        WorldInputError: Admission or a member is refused.
        WorldAnswerError: A step answer is not accepted.
    """
    folder = admit(operation, environ)
    if _channel_busy():
        raise launch.SandboxError(CHANNEL_BUSY)
    try:
        with _step_folder() as scratch:
            result = _run_both_steps(
                operation,
                environ,
                layout,
                (step_one, step_two),
                timeout,
                reviewed_pin_fd,
                folder,
                scratch,
            )
            if result.code != "passed":
                raise _NotPassed(result)
            return result
    except _NotPassed as ended:
        return ended.result


def _run_both_steps(
    operation: str,
    environ: Mapping[str, str],
    layout: launch.Layout,
    steps: tuple[Sequence[str], Sequence[str]],
    timeout: float,
    reviewed_pin_fd: int | None,
    folder: Path,
    scratch: Closed,
) -> WorldStepsResult:
    """The two steps of an admitted set. Every descriptor of it is closed."""
    step_one, step_two = steps
    opened: dict[str, int] = {}
    folder_fd = -1
    register_inputs = None
    try:
        import register_places

        if register_places.SETTING in environ:
            register_inputs = register_places.open_bundle(
                operation, environ, layout, reviewed_pin_fd
            )
        folder_fd, folder_status = _open_folder(folder)
        seen: set[tuple[int, int]] = set()
        declaration = _open_member(
            folder_fd,
            folder,
            folder_status,
            "declaration",
            tables.WORLD_DECLARATION_NAME,
            seen,
            absent_ok=True,
        )
        if declaration is None:
            return WorldStepsResult("missing_declared_format", False)
        opened["declaration"] = declaration
        out_r, out_w = _End(), _End()
        try:
            out_r.number, out_w.number = _held_pipe()
            _bind_channel(out_w, tables.WORLD_CHANNEL_OUT)
            step_layout = replace(
                layout,
                vault=scratch.path,
                vault_identity=launch.folder_identity(scratch.inner),
            )
            ended = _run_world_step(
                step_layout,
                step_one,
                timeout,
                {"declaration": declaration},
                {"out": tables.WORLD_CHANNEL_OUT},
                register_inputs=register_inputs,
                register_step="first",
            )
            _close_quietly(out_w.give_up())
            payload = _read_channel(out_r.number)
        finally:
            _close_quietly(out_r.give_up())
            _close_quietly(out_w.give_up())
        if not _folder_empty(scratch.inner):
            raise WorldInputError(STEP_ONE_WROTE) from None
        parsed = _parse_step_one(payload)
        if isinstance(parsed[0], str) and parsed[0] in CLOSED_CODES and not parsed[1]:
            return WorldStepsResult(parsed[0], False)
        if ended.returncode != 0:
            raise WorldAnswerError
        digest, pairs = parsed
        gender_drawn = False
        named = {role: name for role, name in pairs}
        for role, fixed in tables.WORLD_FIRST_TABLE:
            if named.get(role) != fixed:
                _refuse("WORLD_INPUT_MEMBER")
        order = ["companies", "workforce", *tables.WORLD_FURTHER_ROLES]
        for role in order:
            if role not in named:
                if role in {"companies", "workforce"}:
                    _refuse("WORLD_INPUT_MEMBER")
                continue
            absent_ok = role == "gender_mix"
            member = _open_member(
                folder_fd,
                folder,
                folder_status,
                role,
                named[role],
                seen,
                absent_ok=absent_ok,
            )
            if member is None:
                continue
            opened[role] = member
            if role == "gender_mix":
                gender_drawn = True
        in_r, in_w, out_r, out_w = _End(), _End(), _End(), _End()
        try:
            in_r.number, in_w.number = _held_pipe()
            out_r.number, out_w.number = _held_pipe()
            _write_channel(in_w.number, digest.encode("ascii"))
            os.close(in_w.give_up())
            _bind_channel(in_r, tables.WORLD_CHANNEL_IN)
            _bind_channel(out_w, tables.WORLD_CHANNEL_OUT)
            ended = _run_world_step(
                layout,
                step_two,
                timeout,
                dict(opened),
                {
                    "in": tables.WORLD_CHANNEL_IN,
                    "out": tables.WORLD_CHANNEL_OUT,
                },
                register_inputs=register_inputs,
                register_step="second",
            )
            _close_quietly(out_w.give_up())
            _close_quietly(in_r.give_up())
            answer = _parse_step_two(_read_channel(out_r.number))
        finally:
            _close_quietly(out_r.give_up())
            _close_quietly(in_r.give_up())
            _close_quietly(in_w.give_up())
            _close_quietly(out_w.give_up())
        if answer == "passed" and ended.returncode != 0:
            raise WorldAnswerError
        return WorldStepsResult(answer, gender_drawn)
    finally:
        if register_inputs is not None:
            register_inputs.close()
        for descriptor in opened.values():
            _close_quietly(descriptor)
        _close_quietly(folder_fd)
