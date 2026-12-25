"""Finished areas around the named places of one release (decision 0230).

One application makes one keeper and hands it over with the area context. The
release does not change while the process serves it, so a kept answer has no
age limit; the keeper is bounded in number and in bytes instead, and the least
recently used answer goes first. Nothing here writes a key or an answer to a
log, a file or an error.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Hashable
from copy import deepcopy
from threading import Event, Lock

from eii_product.store.protocol import StoreRefusal

# Decision 0230 says how both limits were chosen. The bytes are those of the
# canonical payload of an answer: 512 answers of 256 KiB on average.
MAX_AREAS = 512
MAX_BYTES = 128 * 1024 * 1024


class KeptAreas[Answer]:
    """Answers by key: each is made once, and every caller gets its own copy."""

    def __init__(self, points: Callable[[], frozenset[tuple[str, str]]]) -> None:
        self.max_areas = MAX_AREAS
        self.max_bytes = MAX_BYTES
        self._points = points
        # Held for a look or a change of the two tables, never during a making.
        self._lock = Lock()
        self._kept: OrderedDict[Hashable, tuple[Answer, int]] = OrderedDict()
        self._making: dict[Hashable, Event] = {}
        self._bytes = 0

    def __len__(self) -> int:
        with self._lock:
            return len(self._kept)

    def named(self, point: tuple[str, str]) -> bool:
        """Whether a written point is the stored point of a place of the release.

        A refused read names no place: the area is made as before and not kept.
        """
        try:
            return point in self._points()
        except StoreRefusal:
            return False

    def area(
        self,
        key: Hashable,
        make: Callable[[], Answer],
        weigh: Callable[[Answer], int | None],
    ) -> Answer:
        """The kept answer of a key, or the one that ``make`` returns.

        Callers of one key at the same moment make it once, and the others wait
        for that making; when it fails, the next of them makes it. ``weigh``
        gives the bytes of an answer that may be kept, and None for any other.
        A maker never asks the keeper again, so no caller waits for itself.
        """
        while True:
            with self._lock:
                held = self._kept.get(key)
                if held is not None:
                    self._kept.move_to_end(key)
                waited = self._making.get(key)
                if held is None and waited is None:
                    self._making[key] = Event()
            if held is not None:
                # Copied outside the lock: nobody changes a kept answer.
                return deepcopy(held[0])
            if waited is None:
                break
            waited.wait()
        try:
            answer = make()
            size = weigh(answer)
            if size is not None:
                self._keep(key, answer, size)
            return answer
        finally:
            with self._lock:
                made = self._making.pop(key)
            made.set()

    def _keep(self, key: Hashable, answer: Answer, size: int) -> None:
        """Keep a copy within both limits. Only the one maker of a key keeps it."""
        if size > self.max_bytes:
            return
        held = deepcopy(answer)
        with self._lock:
            self._kept[key] = (held, size)
            self._bytes += size
            while len(self._kept) > self.max_areas or self._bytes > self.max_bytes:
                _, (_, gone) = self._kept.popitem(last=False)
                self._bytes -= gone
