"""OPS-74 budget journal. Missing state never means a fresh budget.

The journal is outside releases and stores. A pending record is synced before
sending; an interrupted exchange disables the mode rather than forgetting cost.
No API creates, truncates or restores this file.
"""

from __future__ import annotations

import fcntl
import os
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from threading import RLock
from typing import TextIO, TypeVar

T = TypeVar("T")
LOCK = RLock()
COUNT_PATH = Path(__file__).resolve().parents[4] / "data" / "photoreal-count.log"
VIEW_LIMIT = 600


class BudgetFailure(Exception):
    """Closed refusal; no provider details."""


def billable_limit(price: Decimal) -> int:
    """L-717 item 3: USD twenty, ignoring the free allowance."""
    if not price.is_finite() or price <= 0:
        raise BudgetFailure("count_unavailable")
    return int(Decimal(20) * 1000 / max(price, Decimal(6)))


class Budget:
    """Serialize check, provider exchange and append across threads/processes."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._seen = ""
        self._broken = False

    def _read(self, stream: TextIO) -> int:
        raw = stream.read()
        if self._broken or not raw.startswith(self._seen) or not raw.endswith("\n"):
            raise BudgetFailure("count_unavailable")
        lines = raw.splitlines()
        if not lines or lines[0] != "ready:0":
            raise BudgetFailure("count_unavailable")
        count = 0
        pending = False
        for line in lines[1:]:
            kind, sep, value = line.partition(":")
            if not sep or not value.isascii() or not value.isdecimal():
                raise BudgetFailure("count_unavailable")
            next_count = int(value)
            if not pending and kind == "pending" and next_count == count:
                pending = True
            elif pending and kind == "ready" and next_count in (count, count + 1):
                pending = False
                count = next_count
            else:
                raise BudgetFailure("count_unavailable")
        if pending:
            raise BudgetFailure("count_unavailable")
        self._seen = raw
        return count

    def _append(self, stream: TextIO, line: str) -> None:
        stream.write(line)
        stream.flush()
        os.fsync(stream.fileno())
        self._seen += line

    def available(self, limit: int) -> None:
        with LOCK:
            try:
                with self.path.open("r+", encoding="ascii") as stream:
                    fcntl.flock(stream, fcntl.LOCK_EX)
                    if self._read(stream) >= limit:
                        raise BudgetFailure("cap_reached")
            except (OSError, UnicodeError, ValueError):
                raise BudgetFailure("count_unavailable") from None

    def request(
        self, limit: int, send: Callable[[], T], billable: Callable[[T], bool]
    ) -> T:
        with LOCK:
            try:
                with self.path.open("r+", encoding="ascii") as stream:
                    fcntl.flock(stream, fcntl.LOCK_EX)
                    count = self._read(stream)
                    if count >= limit:
                        raise BudgetFailure("cap_reached")
                    self._append(stream, f"pending:{count}\n")
                    result = send()
                    self._append(stream, f"ready:{count + int(billable(result))}\n")
                    return result
            except BudgetFailure:
                raise
            except Exception:
                self._broken = True
                raise BudgetFailure("count_unavailable") from None
