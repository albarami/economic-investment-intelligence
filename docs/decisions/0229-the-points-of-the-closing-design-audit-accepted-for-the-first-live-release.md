# Decision 0229: The points of the closing design audit that the first live release carries

| | |
|---|---|
| Status | Decided by lead 1 in rulings L-7300 and L-7302 of 2026-12-24; the advisor accepted the deviation of item 4 the same day. It takes effect when this record merges with the advisor's signature after an independent read by a maker other than its writer. It ticks no box and approves neither the gate nor a release |
| Date | 2026-12-24 |
| Owner | Lead 1, who is accountable for every point |
| Scope | The first live release only: the corrected release of ruling L-7297, built from main after train fourteen, its retries included |
| Amends | For that release only: the clause "the design audit has no Blocker or Major finding" of the slice S3 gate in [TASKS.md](../../TASKS.md), [document 14](../14_IMPLEMENTATION_PLAN.md) and document 12, and in [document 11](../11_DESIGN_DIRECTION.md) DES-160 and the sentence on open findings under **In brief**, each read with items 1 to 3; REV-06 of document 15 for the Major findings of table A; [decision 0216](0216-two-gate-clauses-the-next-public-release-cannot-show.md) item 3, third point, by item 4; [decision 0217](0217-the-open-rows-and-boxes-of-slice-s3-and-where-each-one-goes.md) table D, the place of S3-T10 box 4 |
| Does not amend | Any design rule, token or severity; any acceptance criterion of a task; the other points of decision 0216; the other clauses of the gate; decision 0140; any code, test, limit or pin; AGENTS.md and CLAUDE.md |
| Purpose | Name every open point of the audit with its reason, its place and its owner, so that none is lost and none is called met |
| Read first | The slice S3 gate; document 11 DES-160 to DES-162; decision 0216 |

## Context

The closing design audit was held early, on 257 pictures of a staged release that does not go live, with the page of commit `96fe1b7b03c9`. The reader, of another maker than the page, found 3 Blocker, 17 Major and 3 Minor points and returned REJECTED (S3L2-CLOSEAUDRD.rv2, 2026-12-24).

The owner has ruled that five failures stop the first live release: a broken page or layer; a wrong number or one without a source; a breach of privacy or security; a failing required test or hosted check; no proven way back. The reader named such a failure for two points, A1 and A2, and wrote "none" for each of the other 21.

## Decision

1. **The three Blockers are not carried.**
   - A1, the figures of the night-lights key ran over each other, and A2, the layer of property transactions showed no area. Both are repaired in train fourteen (commits `7c1114abf83a`, `eaf5f1d7dcb7` and `90997bcace86`). Both are looked at again on the staged page of the new release, in both languages, before the gate is signed.
   - A3, Arabic texts without a recorded review. The signer decided 26 texts by name on 2026-12-24 at 12:26, on commit `db5cab8b60c0`; PROGRESS.md, **S3-T10: the Arabic texts outside the string file, read under decision 0140 (2026-12-24)**, lists the verdict of each key and the revision of both string files. The gate needs the same texts on the release commit. No review mark changes without that evidence.
2. **The 17 Major points of table A are carried as unmet, for the first live release only.** The risk is accepted; no point is called wrong, repaired or met. For this release the clause on the design audit is satisfied when no Blocker is open and no Major is open outside table A, as item 3 extends it. The three Minor points are recorded as DES-160 asks.
3. **The audit is confirmed on the staged page of the new release** by the same maker: the three points of item 1, the pictures of item 4, OI-164, and every difference of the page since `96fe1b7b03c9`. A new Blocker there is repaired first. A new Major joins table A for this release only on three conditions: it stands in the audit of the independent maker, in that reader's own words; lead 1 and the advisor both accept it by name in the gate record before the signature, with its reason, its place and its owner; and that line shows that it is none of the five failures. Without all three it stays open and the clause is not satisfied.
4. **One named deviation from decision 0216 item 3.** That record asks that the tower layer says that there is no data.
   - Company points says "No data for this request." and meets it.
   - Firms by tower says "This map layer is unavailable." and in Arabic "طبقة الخريطة هذه غير متاحة.". It shows no figure, no zero and no point. The server answers `NO_DATA`; the page does not read that answer and falls back to its general sentence.
   - The gate table says: **not met word for word, accepted by the signer for this release.** Nobody calls the condition met. The staged pictures show both sentences in both languages, and the second look quotes both sentences.
   - The repair is OI-547.
5. **S3-T10 box 4 stays open.** Its place is no longer "before the gate". It is ticked when the points of table A are repaired and audited again (OI-548).
6. **The second live release needs its own decision.** Nothing here carries over to it.

### Table A: the Major points that are carried

"Owner failure" is the reader's own column: none for every point of this table. The owner of every row is lead 1.

| Point | What is not met | Why the first live release can carry it | Place |
|---|---|---|---|
| A4 | On the map, company points and firms by tower do not say that they are empty; the sentence stands below the chooser | No figure and no zero is shown, and a sentence is there. For firms by tower see item 4 | First page change after the first live release (OI-547, OI-548) |
| A5 | The credit of the active layer is not always visible on a large window (DES-53, DES-212) | The reader found no number without a source in the chains that could be read. Not called met | First page change (OI-545) |
| A6 | The area view does not call the rail planned until its evidence is opened | The opening of the page names it as planned, and the evidence says it | First page change (OI-548) |
| A7 | The key, the count and the caveat of the announced projects stand behind the evidence | They are on the page, behind one or two actions | First page change (OI-548) |
| A8 | Dense points run together over Doha at a far zoom | The reader names no wrong and no missing point | Marks on the map (OI-548) |
| A9 | The note on building heights covers the map controls at 1024 by 768 | One tablet size; the page works | Phone and tablet (OI-548) |
| A10 | 23 percent of the map is free while drawing on the Arabic tablet; a quarter is asked | The corner of the drawing can be reached | Phone and tablet (OI-548) |
| A11 | The free map of the opening is about 325 px on the Arabic phone, below its floor | The centres and the rail can be reached | Phone and tablet (OI-548) |
| A12 | The square of the chosen point hides a small area under it | The area is named beside the map and its answer is shown | Marks on the map (OI-548) |
| A13 | On the Arabic phone the button that confirms a drawn area is cut, and Cancel is out of view | Both can be scrolled into view | Phone and tablet, the first one (OI-548) |
| A14 | The key on a phone gives no sign that more classes follow | The classes can be reached by scrolling | Phone and tablet (OI-548) |
| A15 | In the guided story the activity field stands before the place, and the step scrolls away on a phone | The pictured journeys reach the answer in both languages | The story card, with S3-T32 (OI-548) |
| A16 | The Arabic button that starts a search says that a search is running | The word on the button is wrong; no figure is | With the Arabic captions and their signer (OI-548) |
| A17 | The empty population card gives no reason, and its comparison speaks of "this figure" | It shows no figure, no zero and no estimate, as decision 0216 asks | The story card, with S3-T32 (OI-548) |
| A18 | Twenty-two monthly sources stand before the evidence | Every source is there; the reading is long | The story card, with S3-T32 (OI-548) |
| A19 | On a phone, Close scrolls away in the drawer of sources | One scrolls back up to it | Phone and tablet (OI-548) |
| A20 | The wall layout is not proved: small captions, narrow margins, long scrolling | The first live page is used on desks and phones; no wall showing is claimed | A piece of its own (OI-548) |

### Table B: the Minor points

| Point | What | Place |
|---|---|---|
| A21 | The date of a source wraps away from its label. The correct source is still identifiable | Slice S3, with the story card of S3-T32 (OI-548) |
| A22 | Street names over dense roofs are less distinct; their contrast stays above the floor | Slice S3, S3-T10 box 4, with the marks on the map (OI-548) |
| A23 | Open credits on a phone cover the sentence on the dashed line; one press closes them | Slice S3, S3-T10 box 4, with phone and tablet (OI-548) |

### Table C: other open items that stand beside the gate

None of these is closed by this record. [Decision 0231](0231-the-rows-that-decision-0217-did-not-name-and-two-carries-of-slice-s2.md) gives each of them its later time.

| Item | Its effect on the first live release |
|---|---|
| OI-541, five slow layers | Accepted for this release with a limit in seconds for the time to the first byte of the second answer in the private look: parcels 75, zoning 75, address points 35, night lights 15, public places 15 (ruling L-7301). Each must answer with status 200 and with features, from the new release, with no other heavy work on the machine. A layer over its limit is asked once more, alone; over it again, the switch waits and the measurements go back to lead 1. The page says that the layer is loading, and the report of the go-live names the wait. Every other layer keeps 5 seconds |
| OI-542 and OI-544, two random failures of tests | Both stay open. The required tests must be green on the release commit; a green repeat closes neither |
| OI-545, the credit of the active layer | Point A5 |
| OI-546, the word "down" in the health answer | No figure and no layer is in question. The operator asks again before acting on that word |

## Alternatives

- **Repair all 17 points before the first live release.** Rejected: the owner named the failures that stop it, and the reader found none of them in these points.
- **Call the audit passed.** Rejected: it returned REJECTED, and its Major points are open.
- **Lower the severities.** Rejected: they are the reader's, and the design rules stay as they are.

## Change triggers and rollback

A point of table A that turns out to be one of the five failures leaves the table at once and stops the release. To roll back, revert this record with its lines in TASKS.md, documents 11 and 14, the open items and the index; the clause on the design audit then applies as written.

## Sources

- Rulings L-7234, L-7297, L-7300, L-7301 and L-7302; the advisor's answer of 2026-12-24, 13:01 Qatar time, for the wording of item 4 alone.
- The return of S3L2-CLOSEAUDRD.rv2, its table of findings.
- `web/src/api/public-layer.ts`, `loadPublicLayer`: it accepts an answer with exactly four keys. `product/src/eii_product/api/layers.py`: the answer without a register has the keys `status`, `reason` and `facts`.
