"""BE-109 memory-only shapes behind a bounded, locked session-key port."""

import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from itertools import takewhile

from starlette.responses import Response

from eii_core.shapes import Ring, ring_sha256
from eii_product.config import ConfigError
from eii_product.tools.make_area import RegisteredShape, ShapeMiss

SESSION_CAP = 1_000
# A session is live while its last request is less than this many seconds old;
# at exactly this age it has ended (decision 0273 item 1).
SESSION_IDLE_SECONDS = 2 * 60 * 60
SHAPES_PER_SESSION = 50


class ShapeLimit(ValueError):
    """No new shape fits; no existing shape is removed."""


class SessionShapes:
    def __init__(self, seat: str | None = None) -> None:
        self.seat = seat
        self._rings: dict[str, Ring] = {}
        self._lock = threading.Lock()

    def __len__(self) -> int:
        with self._lock:
            return len(self._rings)

    def find(self, shape_id: str) -> RegisteredShape | ShapeMiss:
        with self._lock:
            ring = self._rings.get(shape_id)
            return ShapeMiss("unknown") if ring is None else RegisteredShape(ring)

    def add(self, ring: Ring) -> str:
        identity = ring_sha256(ring)
        with self._lock:
            if identity in self._rings:
                return identity
            if len(self._rings) >= SHAPES_PER_SESSION:
                raise ShapeLimit("shape_limit")
            self._rings[identity] = ring
        return identity


@dataclass(frozen=True)
class CapReached:
    """Admission refused before token generation or allocation."""


@dataclass(frozen=True)
class SessionKey:
    key: str
    shapes: SessionShapes
    created: bool

    def keep(self, response: Response) -> None:
        """Hand a newly admitted session's key to its client."""
        if self.created:
            response.set_cookie(
                "eii_session", self.key, httponly=True, samesite="strict", path="/"
            )


class SessionStore:
    """Sessions under one lock; each ends two hours after its last request.

    An end is carried out at the next admission, for every ended session, and
    at the next look at that session: no timer and no thread (decision 0273).
    `forget` is told the key of an ended session before its place is given
    back. It is called under the lock, so it must not call the store, and it
    may be called again for the same key: when it raises, that session stays
    listed, ended and whole, and the next pass tries again.
    """

    def __init__(
        self,
        cap: int = SESSION_CAP,
        *,
        clock: Callable[[], float] = time.monotonic,
        forget: Callable[[str], object] | None = None,
    ) -> None:
        if type(cap) is not int or cap <= 0:
            raise ConfigError("session_cap")
        self._cap = cap
        self._clock = clock
        self.forget = forget
        # The oldest last request comes first: a renewed session moves to the end.
        self._sessions: OrderedDict[str, SessionShapes] = OrderedDict()
        # The time of the last request of each listed session, in clock seconds.
        self._seen: dict[str, float] = {}
        self._lock = threading.Lock()

    @property
    def count(self) -> int:
        with self._lock:
            return len(self._sessions)

    def _ended(self, key: str, now: float) -> bool:
        return now - self._seen[key] >= SESSION_IDLE_SECONDS

    def _end(self, key: str) -> None:
        """Forget first: a refusal there leaves this session listed and whole."""
        if self.forget is not None:
            self.forget(key)
        del self._sessions[key], self._seen[key]

    def _renew(self, key: str, now: float) -> SessionShapes:
        self._seen[key] = now
        self._sessions.move_to_end(key)
        return self._sessions[key]

    def shapes(self, value: str | None, seat: str | None = None) -> SessionShapes:
        """A look never allocates or admits; an ended session ends here.

        Only a live key shown with its own seat is a request of its session.
        """
        with self._lock:
            if value is None or value not in self._sessions:
                return SessionShapes()
            now = self._clock()
            if self._ended(value, now):
                self._end(value)
                return SessionShapes()
            if self._sessions[value].seat != (seat if seat is not None else value):
                return SessionShapes()
            return self._renew(value, now)

    def admit(self, value: str | None) -> SessionKey | CapReached:
        with self._lock:
            now = self._clock()
            # Every ended session gives its place back before the list is judged
            # full. The oldest come first, so the pass stops at the first live one.
            for key in list(
                takewhile(lambda key: self._ended(key, now), self._sessions)
            ):
                self._end(key)
            if value is not None and value in self._sessions:
                return SessionKey(value, self._renew(value, now), False)
            if len(self._sessions) >= self._cap:
                return CapReached()
            key = secrets.token_urlsafe(32)
            while key in self._sessions or key == value:
                key = secrets.token_urlsafe(32)
            shapes = SessionShapes(key)
            self._sessions[key] = shapes
            self._seen[key] = now
            return SessionKey(key, shapes, True)

    def while_live(self, key: str, write: Callable[[str], object]) -> None:
        """Make a write that belongs to one session, only while it is live.

        The write is made under the admitting lock, so it and the end of its
        session come one after the other: nothing is kept for an ended key.
        It is no request of the session and renews nothing.
        """
        with self._lock:
            if key in self._sessions and not self._ended(key, self._clock()):
                write(key)

    def release(self, found: SessionKey) -> None:
        """Undo one request's own new allocation; an existing session stays."""
        with self._lock:
            if found.created and self._sessions.get(found.key) is found.shapes:
                del self._sessions[found.key], self._seen[found.key]
