# Decision 0146: Slice S2 open items still owed are carried to their first consumer

| | |
|---|---|
| Status | Accepted by the owner, 2026-12-01, option A ("Accept option A and record the named carries", relayed by the advisor at 06:08 Qatar); option B is not taken; each carried identity's `OPEN_ITEMS.md` entry gains the dated line of item 4 in the same pull request; proposed 2026-12-01 |
| Date | 2026-12-01 |
| Owner | The owner |
| Amends | TASKS.md S2-T10, acceptance boxes 1 to 4 (how a carried item is counted); TASKS.md S3-T11 (its goal also takes the slice S2 items this record carries to it); document 12 TST-168 and TST-280 and document 14 PLN-32, for slice S2 only: an identity this record carries counts as an item a decision record names as carried, although it is not slow work. It does not amend REV-41 or REV-42, decision 0055 or decision 0098. |
| Purpose | Let the slice S2 gate count each proposed open item that is still owed as carried, by name, to the first task that consumes it, so that no item is dropped, closed without its fix, or left to hold the first public launch when a later task is its real consumer. |
| Read first | TASKS.md S2-T10 and S3-T11; document 12 TST-168 and TST-280; document 15 REV-41 and REV-42; document 14 PLN-32 and **ENHANCEMENT BACKLOG**; [decision 0085](0085-the-slice-s2-gate-wording-under-the-slow-work-rule.md); [decision 0098](0098-s2-sources-follow-their-first-field-reader.md) **Box carry ledger** and item 5; `OPEN_ITEMS.md` |

## Context

TST-168 refuses the slice S2 gate while a proposed open item of the slice is open. It names the routes that keep an item off the closure count: a fix or a REV-42 line inside the slice; a mutation-only item deferred under decision 0055; an item a decision record moves or carries under PLN-32 (TST-280), which at slice S2 includes the **Box carry ledger** and item 5 of decision 0098, and which PLN-32 limits to slow work; and an item raised by a follow-up task's review or a gate re-review, which goes to the next slice's follow-up task.

A census of every slice S2 identity in `OPEN_ITEMS.md` on main, read by eight readers of other makers and joined by the lead, left 167 identities to route. Four route readers then proposed one route for each, from the files on main; the lead checked each route against its raising line, its cited commit or decision and the task headings. The table below lists every identity with the route the lead took. OI-186, OI-187 and OI-190 each hold a line closing them on 2026-11-20 under decision 0074 and later lines on main that hold them again for the gate; the later lines govern, so they are carried. OI-432 has one line on main, which records it closed by a merged documents change; it is listed as closed. PO-S2-74 holds a closing line of 2026-11-20 (S2-P03), and a later reconciliation line on main says that line supersedes its earlier gate hold; it is listed as closed. OI-371, OI-372, OI-390, OI-402 and OI-409 hold lines routing them to S3-T11 under REV-41, but the review that raised each was a review of a package that the S2-T10 Delivery line does not name (S2-P41, S2-P74, S2-P79 and S2-P76), not of S2-T10 work or a gate re-review; they are carried.

Most items still owed are records, a test, or a small diagnostic change whose first consumer is the slice S2 follow-up work itself or a task of a later slice. None of them is a privacy, security or number defect that the first public launch needs closed; each keeps its full text, evidence and needed proof in `OPEN_ITEMS.md`.

## Decision

1. **What this record carries.** Only the identities in the table whose route is `CARRIED`. Identities closed by a merged fix, moved by TST-168 or excepted by another accepted decision are listed for completeness and are not changed by this record. An identity is listed as moved by TST-168 only when the RAISED BY line of its entry names a review of S2-T10 work (one of its parts, or a package that its Delivery line in `TASKS.md` names) or a gate re-review; every other identity still owed is carried.
2. **Where each goes.** Each carried identity goes to the task named in its row:
   - an item whose first consumer is a slice S2 task, or a small records, test or diagnostic change, goes to S3-T11 and is closed before the slice S3 gate, the first public launch;
   - an item whose first consumer is a task of slice S3 stays on that task's path;
   - an item whose first consumer is a task of slice S4 or later runs in the background before that task starts, ordered by the earliest slice that needs it;
   - an item whose first consumer is work that decision 0098 has already placed outside the slice S2 path goes with that work: an item of the S2-T13 tender boxes 6 and 7 to S7-T09, and an item of the S2-T48 company-web boxes to the after-go-live company-web field-review seat. Decision 0098 names those boxes, not these items; this record carries the items;
   - an item no slice needs goes to **ENHANCEMENT BACKLOG** of document 14, word for word.
3. **S3-T11 takes the S2 items.** The goal of S3-T11 also covers the slice S2 identities this record sends to it. Its criteria apply to them unchanged: each is closed by a fix or by one REV-42 line, the reviewer checks every closure, and none is deferred out of the task.
4. **How the S2 gate counts them.** Under TST-280, as this record amends it for slice S2, a carried identity is excluded from the open-item closure condition of TST-168 for slice S2 only. The S2 gate record lists each carried identity with its destination task and lane. A carried identity is never recorded as closed; its `OPEN_ITEMS.md` entry gains one dated line naming this record and its destination.
5. **Nothing is weakened.** Apart from the counting amendment named in the Amends line and item 4, no criterion, test, plant, bound, hosted check, whole test or review is removed or loosened. Every item keeps its owner role, its evidence and the proof it asks for. A later task that finds an item invalid closes it by its own REV-42 line, reviewed as usual.

## Options

- **A (recommended).** Carry each item to its first consumer, as above. The S2 gate is decided on the work that the first launch needs; nothing is lost.
- **B.** Fix every owed item inside slice S2 before the gate. Each would need its own build and review round, and the slice S2 gate would wait for work that no task before the slice S3 gate consumes.

## Consequences

- The slice S2 gate no longer waits for the carried items; S3-T11 grows by the identities sent to it.
- The background items join the queue of the slice that needs them; the backlog items join **ENHANCEMENT BACKLOG**.
- The owner decides. Until then every carried item stays open on slice S2.

## Sources and limits

The routes come from four read-only readers of other makers and the lead's checks against `OPEN_ITEMS.md`, `TASKS.md` and the decision records on main. A route is a proposal for the owner, not a closure. Nothing here ticks a box.

## Carry table

Counts: 167 identities. Carried by this record: 146 (to S3-T11 before the slice S3 gate 131; to a slice S3 task's path 1; background before slice S4 4, S5 2, S7 3 and S11 1; to the after-go-live company-web field-review seat of decision 0098 3; **ENHANCEMENT BACKLOG** 1). Not changed by this record: moved under TST-168 as follow-up-review items 12, closed by a merged fix 8, excepted by decision 0064 1.

| Identity | Route | Destination | Lane |
|---|---|---|---|
| OI-21 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-80 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-98 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-127 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-151 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-163 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-164 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-178 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-179 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-180 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-182 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-184 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-187 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-194 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-196 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-197 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-202 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-205 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-208 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-211 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-218 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-219 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-225 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-227 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-232 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-233 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-277 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-278 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-281 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-300 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-302 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-309 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-310 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-316 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-317 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-340 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-343 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-345 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-357 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-359 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-362 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-366 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-368 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-369 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-373 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-374 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-377 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-378 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-379 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-380 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-381 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-382 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-384 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-385 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-387 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-389 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-391 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-392 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-393 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-395 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-397 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-400 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-401 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-403 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-404 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-406 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-411 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-412 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-413 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-414 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-415 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-416 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-417 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-418 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-419 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-420 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-421 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-422 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-423 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-424 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-425 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-426 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-428 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-431 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-434 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-22 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-23 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-38 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-43 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-45 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-66 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-73 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-79 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-80 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-81 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-82 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-84 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-89 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-90 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-92 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-101 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-102 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-103 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-105 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-110 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-121 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-125 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-126 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-127 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-128 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-130 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-131 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-132 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-134 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-135 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-136 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-137 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-138 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-139 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-140 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-142 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-143 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-144 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-145 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-146 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-147 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-206 | CARRIED | **ENHANCEMENT BACKLOG** | after final go-live |
| OI-186 | CARRIED | S4-T02 | background S4 |
| OI-190 | CARRIED | S4-T02 | background S4 |
| OI-192 | CARRIED | S4-T02 | background S4 |
| OI-193 | CARRIED | S4-T02 | background S4 |
| OI-29 | CARRIED | S5-T06 | background S5 |
| OI-170 | CARRIED | S5-T01 | background S5 |
| OI-20 | CARRIED | S7-T01 | background S7 |
| OI-353 | CARRIED | S11-T09 | background S11 |
| OI-09 | CARRIED | S3-T10 | slice S3 path |
| OI-351 | MOVED (TST-168, follow-up review) | S3-T11 | before the slice S3 gate |
| OI-352 | MOVED (TST-168, follow-up review) | S3-T11 | before the slice S3 gate |
| OI-371 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-372 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-376 | MOVED (TST-168, follow-up review) | S3-T11 | before the slice S3 gate |
| OI-390 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-402 | CARRIED | S3-T11 | before the slice S3 gate |
| OI-409 | CARRIED | S3-T11 | before the slice S3 gate |
| PO-S2-88 | MOVED (TST-168, follow-up review) | S3-T11 | before the slice S3 gate |
| PO-S2-93 | MOVED (TST-168, follow-up review) | S3-T11 | before the slice S3 gate |
| PO-S2-94 | MOVED (TST-168, follow-up review) | S3-T11 | before the slice S3 gate |
| PO-S2-95 | MOVED (TST-168, follow-up review) | S3-T11 | before the slice S3 gate |
| PO-S2-96 | MOVED (TST-168, follow-up review) | S3-T11 | before the slice S3 gate |
| PO-S2-97 | MOVED (TST-168, follow-up review) | S3-T11 | before the slice S3 gate |
| PO-S2-98 | MOVED (TST-168, follow-up review) | S3-T11 | before the slice S3 gate |
| PO-S2-99 | MOVED (TST-168, follow-up review) | S3-T11 | before the slice S3 gate |
| PO-S2-100 | MOVED (TST-168, follow-up review) | S3-T11 | before the slice S3 gate |
| OI-354 | CARRIED | after-go-live company-web field-review seat of decision 0098 (S2-T48 boxes) | after go-live, with that seat |
| OI-355 | CARRIED | after-go-live company-web field-review seat of decision 0098 (S2-T48 boxes) | after go-live, with that seat |
| OI-356 | CARRIED | after-go-live company-web field-review seat of decision 0098 (S2-T48 boxes) | after go-live, with that seat |
| OI-370 | CARRIED | S7-T09 (with S2-T13 boxes 6 and 7 under decision 0098) | background S7 |
| OI-383 | CARRIED | S7-T09 (with S2-T13 boxes 6 and 7 under decision 0098) | background S7 |
| OI-361 | CLOSED by a merged fix | commit `2c0b9a52`, pull request 111 | — |
| OI-363 | CLOSED by a merged fix | commit `86e9f865`, pull request 158 | — |
| OI-367 | CLOSED by a merged fix | commit `7ef9dc96`, pull request 112 | — |
| OI-432 | CLOSED by a merged fix | commit `b6c283d5`, pull request 186 | — |
| PO-S2-20 | CLOSED by a merged fix | commit `b380109f`, pull request 86 | — |
| PO-S2-74 | CLOSED by a merged fix | commit `2c0b9a52`, pull request 111 | — |
| PO-S2-83 | CLOSED by a merged fix | commit `2c0b9a52`, pull request 111 | — |
| PO-S2-91 | CLOSED by a merged fix | commit `2c0b9a52`, pull request 111 | — |
| OI-84 | EXCEPTED by decision 0064 | decision 0064 item 45 | — |
