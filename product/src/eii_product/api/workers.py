"""Router-owned answer work: capacity and shutdown follow the native thread."""

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from anyio import CapacityLimiter, lowlevel, to_thread
from fastapi import FastAPI


class AnswerWorkers:
    """Hold capacity until work ends, even when its requesting task is cancelled.

    One case is left out: work that is itself cancelled before its first step gives
    no place back. Only a closing event loop does that, and it asks for no place again.
    """

    def __init__(self, capacity: int) -> None:
        self.limiter = CapacityLimiter(capacity)
        self._running: set[asyncio.Task[Any]] = set()

    async def run[Made](self, make: Callable[[], Made]) -> Made:
        token = object()
        # Cancellation here starts no task and borrows no capacity.
        await self.limiter.acquire_on_behalf_of(token)

        async def working() -> Made:
            try:
                return await to_thread.run_sync(make)
            finally:
                self.limiter.release_on_behalf_of(token)

        work = asyncio.create_task(working())
        self._running.add(work)
        work.add_done_callback(self._finished)
        # wait() never cancels its children or logs a late child exception.
        # The router retains the task and observes every completion itself.
        await asyncio.wait((work,))
        await lowlevel.checkpoint_if_cancelled()
        return work.result()

    def _finished(self, work: asyncio.Task[Any]) -> None:
        self._running.discard(work)
        # A cancelled host never retrieves a late failure. Observe it here;
        # the active host still receives the same exception through result().
        if not work.cancelled():
            work.exception()

    @asynccontextmanager
    async def lifespan(self, _app: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            while self._running:
                await asyncio.gather(*self._running, return_exceptions=True)
