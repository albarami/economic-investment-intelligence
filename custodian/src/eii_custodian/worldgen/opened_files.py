"""SYN-04 evidence from one handed trace. No filesystem or tracing operations.

Proposed capture contract, pending a trial in the build's mount namespace:
numeric PID prefixes, C strings, -y directories and N</absolute/path> results.
Trace open, openat, openat2, creat, open_by_handle_at and execve. Even execve
needs evidence of the resolved place. Bare successes, successful handles and
ambiguous deleted names refuse. Failed attempts count separately and refuse
in the calibration folder. The input record alone holds private file digests.

The exact trace digest accompanies the canonical, order-independent summary.
The latter binds the multiset of judged opens without retaining an argument,
outside name, PID, timestamp or file content. Keep both inside the build.
"""

from __future__ import annotations

import errno
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from io import BytesIO
from signal import Signals
from typing import Literal, NamedTuple, get_args

from eii_custodian.worldgen.employment.constants import (
    TRACE_BYTE_MAX,
    TRACE_HEX_BASE,
    TRACE_HEX_TOKEN_LENGTH,
    TRACE_MAX_BYTES,
    TRACE_MAX_LINE_BYTES,
    TRACE_OCTAL_BASE,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.input_record import CALIBRATION_ROLES
from eii_custodian.worldgen.sealed import canonical, sha256

MAX_TRACE_BYTES = TRACE_MAX_BYTES
MAX_LINE_BYTES = TRACE_MAX_LINE_BYTES

Mode = Literal["read", "write"]
Kind = Literal[
    "code",
    "system",
    "public_cache",
    "scenario",
    "manifest",
    "group_list",
    "calibration",
    "output",
]
_INPUTS = {"public_cache", "scenario", "manifest", "calibration", "group_list"}
_CALIBRATION = frozenset(
    "/calibration/declared_format.json"
    if role == "declaration"
    else f"/calibration/{role}.csv"
    for role in CALIBRATION_ROLES
)
REFUSALS = frozenset(
    {
        "TRACE_SHAPE",
        "TRACE_MOUNTS",
        "TRACE_SIZE",
        "TRACE_EMPTY",
        "TRACE_END",
        "TRACE_LINE_SIZE",
        "TRACE_TEXT",
        "TRACE_LINE",
        "TRACE_BUSY",
        "TRACE_RESUME",
        "TRACE_INCOMPLETE",
        "TRACE_EXITED",
        "TRACE_CALL",
        "TRACE_ARGUMENTS",
        "TRACE_FLAGS",
        "TRACE_RESULT",
        "TRACE_ESCAPE",
        "TRACE_PATH",
        "TRACE_RELATIVE",
        "TRACE_DELETED",
        "TRACE_HANDLE",
        "TRACE_DESCRIPTOR",
        "TRACE_CALIBRATION",
        "TRACE_OUTSIDE",
        "TRACE_WRITE",
        "TRACE_NO_SUCCESS",
        "TRACE_NO_PUBLIC",
    }
)


class TraceError(WorldRefusal):
    """Expose only this reader's closed words, including on direct construction."""

    def __init__(self, code: str) -> None:
        super().__init__(
            code if type(code) is str and code in REFUSALS else "TRACE_SHAPE"
        )


class Mount(NamedTuple):
    place: str
    mode: Mode
    kind: Kind


@dataclass(frozen=True, slots=True, repr=False)
class TraceSummary:
    """The digest of the supplied bytes and the canonical inventory are separate."""

    trace_sha256: str
    body: bytes
    _inputs: tuple[str, ...]

    def input_places(self) -> tuple[str, ...]:
        """Pair each place with its independently obtained digest for check_opened."""
        return self._inputs


def _under(place: str, root: str) -> bool:
    return place == root or place.startswith(root + "/")


def _absolute(place: str) -> bool:
    return place == "/" or (
        place.startswith("/")
        and all(part not in {"", ".", ".."} for part in place[1:].split("/"))
    )


def _valid_mount(mount: Mount) -> bool:
    return (
        type(mount) is Mount
        and type(mount.place) is str
        and type(mount.mode) is str
        and mount.mode in get_args(Mode)
        and type(mount.kind) is str
        and mount.kind in get_args(Kind)
        and mount.place != "/"
        and _absolute(mount.place)
        and mount.place.isprintable()
        and (mount.mode == "read" or mount.kind == "output")
        and (
            mount.place in _CALIBRATION
            if mount.kind == "calibration"
            else not _under(mount.place, "/calibration")
        )
    )


def _mount_for(place: str, mounts: tuple[Mount, ...]) -> Mount | None:
    # In reverse lexical order a descendant always precedes its ancestor.
    for mount in reversed(mounts):
        if place == mount.place or (
            mount.kind != "calibration" and _under(place, mount.place)
        ):
            return mount
    return None


def _text(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    # Raise outside the handler. A decode exception retains the offending bytes.
    raise TraceError("TRACE_TEXT")


_SIGNAL_NAME = "|".join(signal.name for signal in Signals)
_SIGNAL = re.compile(
    rf"--- ({_SIGNAL_NAME}) "
    r"\{si_signo=\1(?:, (?:si_[a-z]+=[A-Za-z0-9_-]+|\.\.\.))*\} ---"
)
_EXIT = re.compile(
    rf"\+\+\+ (?:exited with [0-9]{{1,3}}|killed by (?:{_SIGNAL_NAME})) \+\+\+"
)
_NAME = r"[a-z_][a-z0-9_]*"
_CUT = " <unfinished ...>"


def _calls(trace: bytes, processes: set[str]) -> Iterator[tuple[str, str]]:
    pending: dict[str, tuple[str, str]] = {}
    exited: set[str] = set()
    for raw in BytesIO(trace):
        if len(raw) > MAX_LINE_BYTES:
            raise TraceError("TRACE_LINE_SIZE")
        line = _text(raw[:-1])
        if re.search(r"[\x00-\x1f\x7f]", line):
            raise TraceError("TRACE_TEXT")
        prefix = re.fullmatch(r"([1-9][0-9]{0,9}) +(.+)", line)
        if prefix is None:
            raise TraceError("TRACE_LINE")
        pid, body = prefix.groups()
        if pid in exited:
            raise TraceError("TRACE_EXITED")
        processes.add(pid)
        if _SIGNAL.fullmatch(body):
            continue
        resumed = re.fullmatch(rf"<\.\.\. ({_NAME}) resumed>(.*)", body)
        if resumed:
            saved = pending.pop(pid, None)
            name, rest = resumed.groups()
            if saved is None or saved[0] != name:
                raise TraceError("TRACE_RESUME")
            body = saved[1] + rest
            if len(f"{pid} {body}\n".encode()) > MAX_LINE_BYTES:
                raise TraceError("TRACE_LINE_SIZE")
        elif pid in pending:
            raise TraceError("TRACE_BUSY")
        elif _EXIT.fullmatch(body):
            exited.add(pid)
            continue
        elif body.endswith(_CUT) and (head := re.match(rf"({_NAME})\(", body)):
            pending[pid] = (head[1], body.removesuffix(_CUT))
            continue
        call = re.fullmatch(rf"({_NAME})\((.*)", body)
        if call is None:
            raise TraceError("TRACE_LINE")
        name, rest = call.groups()
        yield name, rest
    if pending:
        raise TraceError("TRACE_INCOMPLETE")


_ESCAPES = dict(zip(b"abfnrtv'?\\\"", b"\a\b\f\n\r\t\v'?\\\"", strict=True))


def _byte(match: re.Match[bytes]) -> bytes:
    token = match[1]
    if token.startswith(b"x") and len(token) == TRACE_HEX_TOKEN_LENGTH:
        value = int(token[1:], TRACE_HEX_BASE)
    elif token.isdigit() and token[0] <= ord("7"):
        value = int(token, TRACE_OCTAL_BASE)
    else:
        value = _ESCAPES.get(token[0], -1)
    if not 0 <= value <= TRACE_BYTE_MAX:
        raise TraceError("TRACE_ESCAPE")
    return bytes([value])


def _path(token: str, *, absolute: bool) -> str:
    raw = re.sub(rb"\\([0-7]{1,3}|x[0-9A-Fa-f]{2}|.)", _byte, token.encode())
    path = _text(raw)
    if path.endswith(" (deleted)"):
        raise TraceError("TRACE_DELETED")
    if (
        not path
        or "\0" in path
        or path.endswith("...")
        or (absolute and not _absolute(path))
    ):
        raise TraceError("TRACE_PATH")
    return path


# Delimiters are part of the grammar. An escaped quote or comma never splits
# an argument, and neither a second call nor a truncated suffix can be ignored.
_STRING = r'"(?:[^"\\]|\\.)*+"'
_ANGLE = r"<((?:[^<>\\]|\\.)*+)>"
_DIR = rf"(?:AT_FDCWD|[0-9]+)(?:{_ANGLE})?, "
_FLAGS = r"(?P<flags>[A-Z0-9_|]+)"
_MODE = r"(?P<mode>0[0-7]{0,4})"
_OPEN = rf"(?P<path>{_STRING}), {_FLAGS}(?:, {_MODE})?"
_VECTOR = rf"\[(?:{_STRING}(?:, {_STRING})*)?\]"
_RESOLVE = r"RESOLVE_(?:BENEATH|IN_ROOT|NO_XDEV|NO_MAGICLINKS|NO_SYMLINKS|CACHED)"


def _grammar(arguments: str) -> re.Pattern[str]:
    # Only a complete argument list can delimit the result. Either path
    # may itself contain the characters ") = ".
    return re.compile(arguments + r" *\) += (?P<result>.+)")


_ARGUMENTS = {
    "open": _grammar(_OPEN),
    "openat": _grammar(_DIR + _OPEN),
    "openat2": _grammar(
        _DIR + rf"(?P<path>{_STRING}), \{{flags={_FLAGS}(?:, mode={_MODE})?"
        rf"(?:, resolve=(?:0|{_RESOLVE}(?:\|{_RESOLVE})*))?\}}, 24"
    ),
    "creat": _grammar(rf"(?P<path>{_STRING}), {_MODE}"),
    "execve": _grammar(
        rf"(?P<path>{_STRING}), {_VECTOR}, (?:{_VECTOR}|0x[0-9a-f]+ /\* [0-9]+ vars \*/)"
    ),
    "open_by_handle_at": _grammar(
        rf"[0-9]+(?:{_ANGLE})?, \{{handle_bytes=[0-9]+, handle_type=[0-9]+, "
        rf"f_handle={_STRING}\}}, {_FLAGS}"
    ),
}
_ACCESS = {"O_RDONLY", "O_WRONLY", "O_RDWR", "O_PATH"}
_CREATE = {"O_CREAT", "O_TMPFILE"}
_WRITE = _CREATE | {"O_WRONLY", "O_RDWR", "O_APPEND", "O_TRUNC"}
_ALLOWED = (
    _ACCESS
    | _WRITE
    | {
        "O_CLOEXEC",
        "O_DIRECTORY",
        "O_LARGEFILE",
        "O_NOFOLLOW",
        "O_NONBLOCK",
        "O_DIRECT",
        "O_NOATIME",
        "O_NOCTTY",
        "O_SYNC",
        "O_DSYNC",
        "O_ASYNC",
        "O_EXCL",
    }
)


def _arguments(name: str, tail: str) -> tuple[str | None, set[str], str]:
    grammar = _ARGUMENTS.get(name)
    if grammar is None:
        raise TraceError("TRACE_CALL")
    match = grammar.fullmatch(tail)
    if match is None:
        raise TraceError("TRACE_ARGUMENTS")
    fields = match.groupdict()
    words = fields.get(
        "flags", "O_CREAT|O_WRONLY" if name == "creat" else "O_RDONLY"
    ).split("|")
    flags = set(words)
    if (
        not flags <= _ALLOWED
        or len(flags) != len(words)
        or len(flags & _ACCESS) != 1
        or bool(flags & _CREATE) != bool(fields.get("mode"))
    ):
        raise TraceError("TRACE_FLAGS")
    folder = None
    if name in {"openat", "openat2", "open_by_handle_at"} and match[1] is not None:
        folder = _path(match[1], absolute=True)
    if name == "open_by_handle_at":
        return None, flags, match["result"]
    asked = _path(fields["path"][1:-1], absolute=False)
    if not asked.startswith("/"):
        if folder is None:
            raise TraceError("TRACE_RELATIVE")
        asked = folder.rstrip("/") + "/" + asked
    return asked, flags, match["result"]


def _result(name: str, asked: str | None, result: str) -> str | None:
    failure = re.fullmatch(r"-1 (E[A-Z0-9]+) \([^()]+\)", result)
    if failure and failure[1] in errno.errorcode.values():
        if asked is not None:
            if not _absolute(asked):
                raise TraceError("TRACE_PATH")
            if _under(asked, "/calibration"):
                raise TraceError("TRACE_CALIBRATION")
        return None
    number = "0" if name == "execve" else "[0-9]+"
    success = re.fullmatch(rf"{number}(?:{_ANGLE})?", result)
    if success is None:
        raise TraceError("TRACE_RESULT")
    if asked is None:
        raise TraceError("TRACE_HANDLE")
    if success[1] is None:
        raise TraceError("TRACE_DESCRIPTOR")
    return _path(success[1], absolute=True)


def read_trace(trace: bytes, mounts: tuple[Mount, ...]) -> TraceSummary:
    """Check every complete call against fixed sandbox mounts, or refuse all."""
    if type(trace) is not bytes:
        raise TraceError("TRACE_SHAPE")
    if not trace:
        raise TraceError("TRACE_EMPTY")
    if len(trace) > MAX_TRACE_BYTES:
        raise TraceError("TRACE_SIZE")
    if not trace.endswith(b"\n"):
        raise TraceError("TRACE_END")
    if (
        type(mounts) is not tuple
        or not mounts
        or not all(_valid_mount(m) for m in mounts)
        or len({m.place for m in mounts}) != len(mounts)
    ):
        raise TraceError("TRACE_MOUNTS")
    mounts = tuple(sorted(mounts))
    processes: set[str] = set()
    failed: Counter[str] = Counter()
    opened: dict[Mount, set[str]] = {m: set() for m in mounts}
    events: list[str] = []
    inputs: set[str] = set()
    saw_public_file = False
    for name, tail in _calls(trace, processes):
        asked, flags, result = _arguments(name, tail)
        actual = _result(name, asked, result)
        place = actual if actual is not None else asked
        mount = _mount_for(place, mounts) if place is not None else None
        write = bool(flags & _WRITE)
        events.append(sha256(canonical((name, place, write, actual is not None))))
        if actual is None:
            kind = mount.kind if mount else ("outside" if asked else "unknown")
            failed[kind] += 1
            continue
        if mount is None:
            raise TraceError("TRACE_OUTSIDE")
        if write and mount.mode == "read":
            raise TraceError("TRACE_WRITE")
        opened[mount].add(actual)
        if mount.kind == "public_cache":
            if actual != mount.place and "O_DIRECTORY" not in flags:
                inputs.add(actual)
                # A metadata-only open is still checked for extra places.
                if "O_PATH" not in flags:
                    saw_public_file = True
        elif mount.kind in _INPUTS:
            inputs.add(actual)
    if not any(opened.values()):
        raise TraceError("TRACE_NO_SUCCESS")
    if not saw_public_file:
        raise TraceError("TRACE_NO_PUBLIC")

    return TraceSummary(
        sha256(trace),
        _summary(opened, events, len(processes), failed),
        tuple(sorted(inputs)),
    )


def _summary(
    opened: dict[Mount, set[str]],
    events: list[str],
    process_count: int,
    failed: Counter[str],
) -> bytes:
    rows: list[dict[str, object]] = []
    for mount, places in opened.items():
        if mount.kind in _INPUTS:
            rows.append({"class": mount.kind, "places": sorted(places)})
        else:
            rows.append({"class": mount.kind, "count": len(places)})
    return canonical(
        {
            "mounts_sha256": sha256(canonical(tuple(opened))),
            "opens_sha256": sha256(canonical(sorted(events))),
            "processes": process_count,
            "failed": failed,
            "mounts": rows,
        }
    )
