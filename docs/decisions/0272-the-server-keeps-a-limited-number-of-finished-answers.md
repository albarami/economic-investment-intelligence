# Decision 0272: The server keeps a limited number of finished answers

| | |
|---|---|
| Status | Proposed |
| Date | 2026-12-27 |
| Owner | Lead 1 |
| Amends | [Document 08](../08_BACKEND.md), BE-66 |
| Does not amend | Session admission, Fact identifiers, source chains, accounting checks, release tables or pages |
| Purpose | Bound the replay histories that visits leave in a serving process |
| Read first | Document 08, BE-65 and BE-66; [decision 0230](0230-the-server-keeps-the-finished-area-around-a-named-place.md) |

## Context

The playbook router keeps answers for reconnection. Without limits, each visit
leaves another answer, including the bundle used to make it, until the process ends.

## Decision

1. **Two limits.** Each router keeps at most 256 answers and at most 64 MiB of
   their event text, counted as the UTF-8 frames actually retained and sent.
2. **What goes first.** The oldest eligible answer goes first, in creation order.
   An answer that nobody has opened is eligible too.
3. **What never goes.** An answer being made or with an open event reader stays,
   even when the limits must temporarily be exceeded. Completion and reader
   closure apply the limits again. A disconnected reader releases its hold.
4. **What a finished answer keeps.** Its serialized events and the state needed
   for replay; its bundle, draft and production inputs are released. Evicting an
   answer does not remove the session's Facts or their source chains.
5. **What a gone answer says.** Its events address gives the existing unknown-answer
   response: HTTP 404, `NOT_FOUND`. A kept answer replays identical bytes from the
   start or a valid `Last-Event-ID`, without running its tools again.
6. **The scope of BE-66.** It gains the words “while the process keeps the answer”.

## Consequences and what is not decided

A sufficiently old answer may no longer reconnect. There is no time limit,
persistence, new process or limit on a session's distinct Facts. The session cap
stays as decided. These limits do not measure the real release's answer sizes or
decide a page change or a full garbage-collection setting.
