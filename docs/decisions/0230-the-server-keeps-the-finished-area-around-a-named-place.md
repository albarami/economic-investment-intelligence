# Decision 0230: The server keeps the finished area around a named place

| | |
|---|---|
| Status | Accepted by lead 1 on 2026-12-25 (ruling L-7314), after an independent read by another maker; in force since the public start of the release of that day |
| Date | 2026-12-24 |
| Owner | Lead 1 |
| Amends | [Document 08](../08_BACKEND.md), its part `make_area` |
| Does not amend | [Decision 0223](0223-an-area-leaves-out-the-places-that-the-map-withholds.md) and [decision 0226](0226-the-server-keeps-each-finished-map-layer.md), whose kept reads and kept layers stay as they are; the method and the bytes of an area; any check of a request or of an `area_id`; the ledger; the session store; any table, contract, release or page |
| Purpose | Make the area around a named place of the release once in a serving product and give every later request its own copy |
| Read first | Decision 0223 item 3; decision 0226, its last line; [decision 0227](0227-an-answer-in-the-making-no-longer-holds-the-other-requests.md); document 08, the part `make_area` and section 11.1 |

## Context

On the real release one area of ten minutes by car takes 8.5 seconds. The guided story makes the same area again after "Next"; that is 8.5 of the 23 seconds that a visitor waits there. Another seat measured both on the real release on 24 December 2026. Every card that gets an `area_id` makes the area again too, and a second visitor who opens the same place pays the same price.

One process serves one immutable release (decision 0223 item 3). An area that is made again from it is the same answer, after the same wait. Decision 0226 keeps the finished map layers and asks a new decision for a kept area. This is that decision.

## Decision

1. **One keeper for each application.** A product that serves a mounted release makes one keeper of finished areas and hands it over with the area context. No caller has its own, there is none at module level, and two applications share nothing. A context without a keeper makes each area at each call, as before. Without a mounted release nothing is kept.
2. **What is kept.** Only an answer with the status `OK` for a pin that is a named place of this release. A pin is a named place when the request names a gazetteer key, or when its point, after the server's reduction to six decimals, is the stored point of a gazetteer place. The points are compared as the answer writes them, so a zero with a minus sign is not the zero without one. The stored points are read once from the release, by the existing read of the gazetteer. A read that refuses names no place: the area is made as before and the next request reads again. A place without a stored point names no point.
3. **Why only named places.** The named places are Public rows of the release, the same for every visitor. A pin that a visitor sets anywhere else is that visitor's own chosen position, and the server holds it no longer than its answer: such an area is made at each call, and no key, no answer and no count of it stays behind. The gain was measured on named places.
4. **What is never kept.** A drawing of a visitor, asked by its `shape_id` or by its `area_id`; a refusal, which is `OUT_OF_SCOPE`, `NO_DATA`, `INVALID_ARGUMENT` or the status of another release mode; a fault; a drive with a `situation`, an `hour_key` or a `day_key`; and an answer above the limit in bytes.
5. **The key** holds the release, the mode, the cut-off and the reduced point as it is written. The answer with its points is kept beside the answer without them, and its key ends with the snapshot that supplied the points, so another source of points gets its own answer. Points that a caller hands over as a list are tested at each call. The release mode, the cut-offs of the playbook and the lists of hours and days are not in the key, because every request is checked against them before the keeper is asked.
6. **The checks come first.** A request is validated, and the release, the cell and the spelling of an `area_id` are compared, before a kept answer is given. A wrong or foreign identifier gets the refusal of before, also when its area is kept.
7. **One making for one area.** Requests for the same area at the same moment make it once, and the others wait for that making. When it fails, the next of them makes the area itself. Different areas do not wait for each other. A maker never asks the keeper again, so the decoding of an `area_id` never waits for itself.
8. **Nobody changes a kept answer.** The keeper holds a copy of its own and gives every caller a copy of its own, at every depth.
9. **Two limits.** The keeper holds at most 512 answers and at most 128 MiB of their canonical payload. The least recently used answer goes first. An answer above the limit in bytes is given and not kept.
10. **The parity comparison** of the two stores takes no keeper. It makes every area on each store itself.

There is no setting, no time limit, no switch and no work before the first request.

## How the two limits were chosen

All sizes were measured on the invented release of the tests on 24 December 2026. None of them is a size of the real release.

The limit in number. The guided story of one place makes two areas, a drive of ten minutes and a walk of five. Each is kept without and with its points, which is four answers for a place. 512 answers are the story areas of 128 places.

The limit in bytes. The engine's own outline on the invented road extract is written with 110 to 131 bytes for one point, in six outlines of 6 to 79 points, and a payload holds its outline twice. An answer whose outline has 2,000 points of that form weighed 441,734 bytes. One cell is written with 22 bytes, twice, and one member point with 38 bytes. 128 MiB are 512 answers of 256 KiB each, so a keeper that is full in number stays within the limit in bytes while an outline has about 1,100 points on average. They are also about 300 answers with an outline of 2,000 points.

The memory. A keeper that was full in number held 2,005,736 bytes of memory for 491,520 bytes of payload with the answers of the invented release itself. With 128 answers whose outlines have 2,000 points in the engine's form it held 55,700,388 bytes for 56,541,952 bytes of payload, one byte of memory for one byte of payload. With 512 answers whose outlines have 2,000 points of six decimals, a form that only the routing stand-in of the tests gives, it held 222,796,284 bytes for 41,017,344 bytes of payload, 5.4 bytes for one.

## Consequences

A repair of a table under a running product is not seen in an area that is already kept. That holds for the grid, the land outline, the point of a gazetteer place, the routing tiles and the public points. An area that is made after the repair reads the grid and the point of its place again, so two areas of one process can then disagree until it ends. Damage to a table is not seen in a kept area either. A new release is served by a new process.

The first request for an area after a start waits as long as before, and the first pin that is given by its point also reads the gazetteer once. Every request for a pin that is no named place, for a drawing and for a drive with a situation, an hour or a day waits as before.

Each call still writes its own ledger row, with the hashes of before, and gets a new call identifier. Nothing of a key or of an answer is written to a log, a file or an error.

While an area is made, each request that waits for it holds one worker thread, as each making did before (decision 0227).

The answer without the points is asked first, so it is the older of the two and goes first when a limit is reached. An area whose answer without the points has gone is made again at its next request, also while its answer with the points is still kept.

The real release was not measured for this record. The sizes of its answers, the time of a second request and the memory of a real process are still to be measured there, and the two limits are to be compared with them.

An area that is made before anybody asks, an area that is kept over a restart, a kept area for a pin that is no named place, a limit in time or a switch needs a new decision.
