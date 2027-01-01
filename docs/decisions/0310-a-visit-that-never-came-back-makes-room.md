# Decision 0310: A visit that never came back makes room

| | |
|---|---|
| Status | Proposed |
| Date | 2026-12-30 |
| Owner | Lead 1 |
| Amends | [Decision 0273](0273-a-visit-without-a-request-for-two-hours-ends.md) item 5; [decision 0061](0061-public-routes-of-slice-s3.md) item 6; [document 08](../08_BACKEND.md), BE-109, in this one point |
| Does not amend | The number of sessions, the two hours, the cookie, seat isolation, what goes with an ended session, Fact identifiers, source chains, release tables |
| Purpose | Keep the page open for new visitors when the places are taken by clients that never return |
| Read first | Decision 0273; decision 0061 item 6; document 08, BE-109 |

## Context

The server keeps at most 1,000 sessions, and each lives for two hours after its
last request. A client that sends back no cookie takes a new place with every
question, pressed place or drawn area. Decision 0273 item 5 lets no live session
give way, and its last part leaves this client open. So one simple program with
a thousand calls shuts these three for every new visitor for two hours. On a
test copy, on 30 December 2026, each new visitor got `RATE_LIMITED` for a
pressed place after about a thousand calls without a cookie.

## Decision

1. **What "came back" means.** A visit came back when its own live key was
   shown to the session store in a later request: a question, a pressed place
   or a drawn area with that key, or a read for its area or the opening of the
   source of a figure with that key and its own seat. A foreign seat, an unknown
   key and an ended key change nothing. Once a visit came back, it stays so
   until it ends.
2. **Who makes room.** After the ended sessions have gone, and only when the
   list is full and the caller has no live key: the visit that never came back
   and whose first request is the oldest ends, whole, as a session ends after
   two hours (decision 0273 item 3), and the new one gets its place. Exactly one
   ends for one admission. A visit that came back is never ended for a new one.
3. **The refusal that stays.** Only when the list is still full after the ended
   sessions have gone, and every visit left on it came back, a new one gets
   `RATE_LIMITED` as before, and nothing is touched.
4. **What stays as it is.** One lock, no timer and no thread; no address of a
   client is read or kept and nothing is logged; no new setting; 1,000 places
   and two hours. A new key is never one that a client chose. If the release of
   what is kept for the chosen visit fails, that visit stays listed and whole
   and nobody is admitted in its place. A request that fails after its admission
   gives back its own place alone; the visit that made room stays ended.
5. **What its own client sees.** The same as after two hours: its key is an
   unknown key (decision 0273 item 6), and nothing more is kept for it.

## Consequences and what is not decided

A client that does return its cookies can still take many places: a program
that asks twice with each key fills the list as before, and a limit for each
visitor stays a matter of its own.

A person whose first answer stands alone while a thousand others arrive has to
ask again: until the second request, the visit can make room, and then the
source of that answer no longer opens and a drawn area has to be drawn again.
When all other places are held by visits that came back, each new visitor takes
the place of the new visitor before it, also of one whose answer is only a
moment old. A question that is sent with an ended key is the question of a new
visitor and takes a place in the same way.

The words of the page stay those of S3-T46.
