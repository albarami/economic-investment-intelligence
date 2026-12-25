# Decision 0226: The server keeps each finished map layer

| | |
|---|---|
| Status | Proposed, 2026-12-24. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-24 |
| Owner | Lead 1 |
| Amends | [Document 08](../08_BACKEND.md), its row `GET /api/layers/{layer}` and its section S3 re-cut exact membership integration |
| Does not amend | [Decision 0223](0223-an-area-leaves-out-the-places-that-the-map-withholds.md), whose item 3 this record extends to the finished layers; any check of a row, a fact, a source or an outline; any table, contract, release or page; the public entry and its limit for packing |
| Purpose | Make the finished answer of a map layer once in a serving product and give it to every later visitor |
| Read first | Decision 0223 item 3; document 08, the row `GET /api/layers/{layer}`; open item OI-541 |

## Context

Each request for a map layer read all its rows, checked every fact and every outline, and wrote the whole answer as text. The observer measured this on the real release `d2c69818aaa5` on 24 December 2026. Two requests for `parcels`, one after the other, took 62.1 and 57.8 seconds. Two for `zoning` took 59.6 and 62.8 seconds. Four requests for `parcels` at the same moment took 272 to 281 seconds each. For each of the sixteen layers the second answer had the same bytes as the first.

One process serves one immutable release (decision 0223 item 3). A layer that is made again from it is the same answer, after the same wait.

## Decision

1. **What is kept.** When the product serves a mounted release, each of the sixteen Public layers is made once, at the first request that asks it without any argument, and kept for the life of the process. Kept are the finished bytes of the answer, packed once with gzip. No header, cookie, seat or area is kept with them. Each application keeps its own.
2. **Every check still runs.** The one making is the whole path of before: the same reads, the same checks of rows, facts, sources and outlines, and the same registration of the facts, so that the source of each figure still opens. Every later answer is that checked answer. The release does not change under the process, so a second check of the same rows could only repeat the first.
3. **A refusal is not kept.** An answer that refuses or fails gives the error of before, and the next request makes the layer again.
4. **What is never kept.** A request with `month_key` or `area_id` reads the release each time, also when the answer of its layer is kept. The answer of a drawn area belongs to its seat and never becomes a kept answer. A wrong argument is refused before any read, as before. Without a mounted release nothing is kept. `fc_firms_per_tower` is not one of the sixteen and is not kept.
5. **Requests at the same moment** for one layer wait for its one making. Two different layers do not wait for each other.
6. **Packed or plain.** A client whose `Accept-Encoding` allows gzip gets the kept bytes with `Content-Encoding: gzip`. Every other client gets the same answer unpacked, also one that sends `gzip;q=0` or only `*`. Both answers carry `Vary: Accept-Encoding`. The header is read by the rule of the public entry, and the entry passes an answer that already has an encoding unchanged. The packed bytes hold no time, so each start makes the same ones.

There is no setting, no time limit, no switch and no work before the first request.

## Consequences

A repair of a table under a running product is not seen once its layer has been made. Damage to a table is not seen either. A new release is served by a new process.

An answer with status 200 that withholds rows, or that holds no data, says what the release holds. It is kept like any other.

The first request for a layer after a start waits as long as before. The operator can ask each layer once after a start, so that no visitor has this wait.

The packed answers stay in memory until the process ends. The observer measured 138 MB for all sixteen, for about 919 MB of text, on the same release and day. The registered facts stay in memory too, as they did before. For a client that does not take gzip the answer is unpacked again at each request. While a layer is made, each request that waits for it holds one worker thread, as each making did before.

A kept month, a kept area, a limit in time or a switch needs a new decision.
