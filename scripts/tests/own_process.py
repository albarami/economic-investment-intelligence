"""Pinned ownership helpers for invented process fixtures."""

from __future__ import annotations

import os
import signal
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import NamedTuple


class Remembered(NamedTuple):
    """A fixture's process number and kernel start time, in clock ticks."""

    pid: int
    start: str | None


def read_start(pid: int, proc_root: Path = Path("/proc")) -> str | None:
    """Read field 22 after the last closing bracket, including for unusual comm."""
    try:
        fields = (proc_root / str(pid) / "stat").read_text().rpartition(")")[2].split()
    except (FileNotFoundError, ProcessLookupError):
        return None
    return fields[19] if len(fields) > 19 and fields[19].isdigit() else None


def remember(file: Path) -> Remembered:
    """Keep the identity written at startup; never infer it after collection."""
    fields = file.read_text().split()
    start = fields[1] if len(fields) == 2 and fields[1].isdigit() else None
    return Remembered(int(fields[0]), start)


def alive(record: Remembered) -> bool:
    """A different process under the remembered number is already gone."""
    return record.start is not None and read_start(record.pid) == record.start


def ended(record: Remembered, limit: float = 2.0) -> bool:
    """Wait for a signalled process: its pipes close before the kernel ends it."""
    deadline = time.monotonic() + limit
    while alive(record):
        try:
            stat = Path(f"/proc/{record.pid}/stat").read_text()
        except (FileNotFoundError, ProcessLookupError):
            return True
        if stat.rpartition(")")[2].split()[0] == "Z":
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.01)
    return True


def _signal_owned(pid: int, matches: Callable[[], bool]) -> bool:
    if pid <= 1:
        raise AssertionError("invalid fixture process number")
    try:
        descriptor = os.pidfd_open(pid)
    except ProcessLookupError:
        return False
    try:
        if not matches():
            return False
        signal.pidfd_send_signal(descriptor, signal.SIGKILL)
        return True
    except (FileNotFoundError, ProcessLookupError):
        return False
    finally:
        os.close(descriptor)


def end_leaks(
    records: list[Remembered], message: str = "a child was still running"
) -> None:
    """Report every own survivor or unjudgeable file, ending only pinned survivors."""
    leaked = False
    for record in records:
        if record.start is None:
            leaked = True
        elif _signal_owned(record.pid, partial(alive, record)):
            leaked = True
    if leaked:
        raise AssertionError(message)


def end_marked(pid: int, marker: str) -> None:
    """Recheck the unique test marker after opening the process descriptor."""
    _signal_owned(
        pid, lambda: marker.encode() in Path(f"/proc/{pid}/cmdline").read_bytes()
    )
