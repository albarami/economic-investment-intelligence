# Decision 0273: A visit without a request for two hours ends

| | |
|---|---|
| Status | Proposed |
| Date | 2026-12-27 |
| Owner | Lead 1 |
| Amends | [Decision 0061](0061-public-routes-of-slice-s3.md) item 6; [document 08](../08_BACKEND.md), BE-109 |
| Does not amend | The number of sessions, the cookie, seat isolation, Fact identifiers, source chains, the limits of [decision 0272](0272-the-server-keeps-a-limited-number-of-finished-answers.md), release tables |
| Purpose | Give the place of a visitor who has left to the next visitor |
| Read first | Decision 0061 item 6; document 08, BE-109 |

## Context

A browser that asks a question, presses a place or draws an area takes one of
1,000 session places. Decision 0061 lets no live session be evicted, and nothing
says when a session stops being live. So a place comes back only when the process
starts again. Once 1,000 browsers have asked, every new visitor's question,
pressed place and drawn area is refused.

## Decision

1. **When a session ends.** A session is live while its last request is less than
   two hours old. After that it has ended, whether or not its place is needed.
2. **What counts as a request.** Each request that shows the key of a live session
   to the session store: a question, a pressed place, a drawn area, a read for that
   area, and the opening of the source of a figure. A request with an unknown or an
   ended key renews nothing.
3. **What goes with it.** The drawn areas of the session, and the Facts and source
   chains that the process keeps for that session alone. Nothing that belongs to
   another session or to all visitors goes.
4. **When it is carried out.** At the next admission and at the next look at that
   session, under the lock that admits. No timer and no thread of its own. The time
   is a clock that only goes forward.
5. **The full list stays a refusal.** When 1,000 sessions are live, a new one gets
   `RATE_LIMITED` as before. No live session gives way to a new one.
   [Decision 0310](0310-a-visit-that-never-came-back-makes-room.md) amends this
   item: on a full list the oldest visit that never came back makes room.
6. **An ended key is an unknown key.** It is never taken up again. The next
   question gets a new session, as after a restart.

## Consequences and what is not decided

A page that was left open for more than two hours keeps its picture. A source of
an answer that belonged to the session no longer opens there, a drawn area has to
be drawn again, and a question has to be asked again.

One client that never returns its cookie can still take many places; a limit for
each visitor is a matter of its own. The words of the page for a full list and for
an ended session are a part of S3-T46 and are written with the page. The time is
one named value in the code, not a setting of the installation.
