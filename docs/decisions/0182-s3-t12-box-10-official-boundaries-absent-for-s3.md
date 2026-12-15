# Decision 0182: Official district and zone boundaries absent for slice S3, S3-T12 box 10

| | |
|---|---|
| Status | Owner decision of 2026-12-15 (“For this yes to both” in the owner receipt), scoped to the official-boundary clause of S3-T12 box 10 and recorded by the lead as lead ruling L-5887. It gives no checkbox credit. |
| Date | 2026-12-15 |
| Scope | The absence of official district and zone boundaries in slice S3 and their delivery after go-live |
| Amends | [TASKS.md](../../TASKS.md) S3-T12 by one amendment line, [document 14](../14_IMPLEMENTATION_PLAN.md) **ENHANCEMENT BACKLOG** by one subsection, [OPEN_ITEMS.md](../../OPEN_ITEMS.md) PO-S3-T12-B10 by one dated line and the [decision index](../README.md) by one row |
| Does not amend | Decisions 0023, 0026, 0068, 0079, 0154 and 0173, the settled S3-T12 entry in document 08, the boundary row in document 10, any other clause of box 10 or any code or test |

## Context and authority

The S3-T12 amendment for [decision 0023](0023-ten-additions-and-the-data-rule.md) items A3 and 12 includes the official boundaries among the national GIS centre's layers. The official source is absent. [Document 08](../08_BACKEND.md) leaves the key out of the closed list in section 8.1, as explained in “Settled (task S3-T12)”. [Document 10](../10_FRONTEND.md) section 6, “Official district and zone boundaries”, specifies the sentence and forbids a frame outline under the centre's source line. PO-S3-T12-B10 asks how that absence counts towards box 10.

On 15 December 2026 the owner chose draft 2, option B under “Official district and zone boundaries”. The owner accepted verified absence for slice S3 and retained delivery as a dated obligation after launch. [PROGRESS.md](../../PROGRESS.md), “S3-T12 public-layer geography and refusal boxes decided on the train head”, row 10 and its correction, leave the box unticked.

## Decision

1. For slice S3, only the absence state meets the clause “and the official district and zone boundaries” of S3-T12 box 10. The map shows the catalogue absence sentence, with no official boundary layer key and no outline. A substitute frame must never pass as official geometry.
2. Every other clause of box 10 stays required as written. Keep every other GIS layer on its published geography, all source credits and limits, the original planted station and parcel cases and independent review.
3. Under PLN-32 and [document 12](../12_TESTING_AND_QUALITY.md) TST-280, the S3-T12 delivery lead carries official district and zone boundary delivery after go-live. The obligation remains unticked, carried on 2026-12-15. Keep PO-S3-T12-B10 open in `OPEN_ITEMS.md`, date the follow-up at the first post-launch review and record the delivery date when verified. The owner set no fixed calendar deadline.
4. Close PO-S3-T12-B10 only on verified official district and zone data. Verify the source and licence, geography, retrieval date and hash. Trace the data from the release through the API to the map, demonstrate display and attribution in both languages, and supply passing tests and independent review.
5. Before ticking the amended box, prove the catalogue absence sentence, no official boundary key or geometry, and refusal of a planted substitute frame. Prove every unaffected layer, its credits and limits, and the original refusals for a planned station shown as operating and a parcel labelled approved, available or for sale. Three proofs remain open for S3-T12. No planted case yet tries to pass a substitute frame as official geometry (`frame_under_source` alone must fail with `boundaries_absent`). The parcel plants in `web/tests/unit/layers.fix2.test.ts` have yet to run with `layers.test.ts` on a decision head. Independent review of box 10 is still owed. This record supplies none of those proofs. Even proof of the amended box gives no credit for the original full display.
6. This decision authorises no new source, permission or spend and changes no registry, allow-list or pin.

## Change triggers and rollback

A verified official source triggers the carried delivery under items 3 and 4. Any wider change requires a new decision record. To roll back, revert this record and its task, plan, open-item and index additions in one reviewed pull request.
