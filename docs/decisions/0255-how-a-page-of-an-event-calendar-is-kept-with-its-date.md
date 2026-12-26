# Decision 0255: How a page of an event calendar is kept with its date

| | |
|---|---|
| Status | Accepted in direction, 2026-12-25: lead 1 at 20:15 and both decision seats at 20:41 answered each of the seven items with yes. It takes effect when it merges with the first piece after an independent read by a maker other than its writer and its builder. It approves no code, no capture and no public display of an event title, and it ticks no box |
| Date | 2026-12-25 |
| Owner | Lead 1 |
| Amends | [Decision 0064](0064-the-narrowing-rows-decided.md) item 22, only the words "from the publisher's metadata" and only for `events_visit_qatar`; [decision 0098](0098-s2-sources-follow-their-first-field-reader.md) item 2 and its item 4, the row "Additional pages and events, S4-T08" |
| Does not amend | Decision 0098 for any other lane; the byte bound of any other source; decisions [0026](0026-public-sources-used-in-full-locally.md), [0034](0034-licence-questions-of-public-sources-are-answered-at-a-go-live.md) and [0059](0059-publisher-terms-are-a-record-not-a-gate.md) on publishers' terms; the rule that no list of events is called complete |
| Purpose | Slice S4 may use an event only when a public page really listed it, on a day that can be named. This record settles how such a page is read, limited, kept and chosen |
| Read first | Decision 0064 item 22; decision 0098 items 2 and 4; TASKS.md S2-T29 and S4-T08; `custodian/publicdata/review/s2_t29_sources.yaml`, the two calendars |

## Context

Two calendars are registered: `events_visit_qatar` and `events_qncc`. No copy of either is known to be kept. The first waited for its byte limit alone. The second waits for the form of its nested records, and its page carries parts that must not be stored as they are.

Decision 0064 item 22 asks for each byte bound "from the publisher's metadata". The first calendar states no size. OPEN_ITEMS.md, S2-T29 build pass 5, O11, says that an observed size is not a tolerance. A limit that rests on a measurement therefore needs this record, as decision 0144 did for the accident table.

## Decision

1. **The limit of the first calendar is 4,000,000 bytes, and it rests on a measurement of this project.** Lead 1 read the page once on 2026-12-25 at 07:55 Asia/Qatar, as an ordinary visitor: HTTP 200, `text/html`, 1,322,788 bytes, uncompressed; nothing of the content was kept. Three times that size is 3,968,364, rounded up. The publisher states no size, and no text says that it does. A page of exactly the limit is kept, one byte more is refused with `metadata_bytes`, and a new limit is a new reviewed line.
2. **Event titles stay inside the owner's organisation until the publication terms of both publishers are settled.** Both calendars join the list of DHA-102 in document 17 now. Until then no title from either page is shown on a public page.
3. **For its calendar part, S4-T08 waits for the chosen copy of the first calendar only.** The insurance tables, the supplier page, the tariff page, the classified list, the private-school directory and the second calendar stay open in S2-T29 boxes 1 and 2, whole and visible, and hold back no other part of S4-T08. No box of S2-T29 is ticked by this.
4. **One small closed form reads an event page.** `./eii build-public --event-pages` and its offline listing `--event-pages --held` are started by hand from the lead's own shell only. The second piece builds them and puts the text below into rule 44 of both instruction files, byte for byte the same.
5. **The copies stay in the present archive,** `data/public_cache/<key>/`, in place of the separate folder that decision 0098 item 4 proposed for this lane. That archive never overwrites a copy, and the assembly already reads its choice there.
6. **Each calendar stands alone.** One is read, chosen and used while the other is held; the first calendar may stand alone, with no copy of the second. The rule of the prepared table code, that both must be active together, falls. The screen names the calendar that it used.
7. **The search for a sign-in page matches whole words,** in both places that hold it (`fc_register/acquire.py` and `fetch/page_records.py`), so that a title such as "design in glass" refuses no good page. Tests pin the old matcher beside the new one, and every form that only the old one found stands in a list with its reason. The tests of all other callers pass unchanged. A maker who did not build it reads it.

**The text for rule 44:** "`./eii build-public --event-pages` is the closed run of the reviewed event pages, from the lead's own shell only, started by hand, with at most one successful read of a key in a UTC day and never while a release is built, replayed, checked or signed: it reads only registry rows of the cadence family `event_pages` whose reviewed declaration has no hold, writes only their folders and its own lock file under `data/public_cache/`, starts no assembly and chooses no copy; a held declaration prints its reason and makes no request. `./eii build-public --event-pages --held` opens no connection, writes nothing and prints names, dates, counts, booleans and closed reasons only. Ordinary build-public makes no request to an event page. Never a worker, a test, a gate or CI (decision 0255)."

## The four pieces

| Piece | What it brings | What it leaves closed |
|---|---|---|
| 1. The line | The limit, the released hold, the honest reason and caveat, the two rows of document 17 | Nothing is read. The row keeps a reason, `event_copy_unselected`, so the ordinary run and the assembly pass over it |
| 2. The run | Items 4 and 7; a dated record for every refusal; the limit in each receipt | No copy is chosen |
| 3. The table | The dated events with item 6 | The row stays closed |
| 4. The start check | S4-T08 starts only while the chosen copy is there, unchanged, dated and used by the build | |

Pieces 1 and 2 change inputs of the fetch fingerprint. They merge after the switch to the second live release, and no interrupted ordinary run is resumed across their merge.

## What stays unknown

Whether the site answers the program as it answered a person; whether its page still has the form read in November 2026; how many events it does not list. The page says so in fixed words: the list may not be complete, and nothing read does not mean that no event takes place.
