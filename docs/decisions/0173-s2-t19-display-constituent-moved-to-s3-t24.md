# Decision 0173: The display constituent of S2-T19's first box moves to S3-T24, beside the one decision 0154 moved

| | |
|---|---|
| Status | Lead decision, 2026-12-11, under the owner's standing direction (go live; only real blockers in slice S2; display work in slice S3) and decision 0154; implementation requires a different-maker review |
| Date | 2026-12-11 |
| Owner | The lead, under the standing direction recorded in L-4794 |
| Amends | [TASKS.md](../../TASKS.md): one new line in S2-T19 after its Acceptance criteria line and one in S3-T24 after the decision 0154 item 3 line; [docs/README.md](../README.md): one decision-index row |
| Does not amend | Decision 0154 and its lines; the words or state of any existing box; `custodian/publicdata/sources.yaml`; the allow-list; every pin; AGENTS.md and CLAUDE.md; any code, test or other record |
| Purpose | Move the one display constituent of S2-T19's first box, unticked and word for word, to the task that already owns the visitor's source credit, without counting it as met |
| Read first | TASKS.md **S2-T19 — The national GIS centre's layers, property sales, bank credit, tenders, district cooling and the ten open-data families**, Acceptance criteria, first box; **S2-T21**, decision 0154 Moved constituent line; **S3-T24 — Mounted Public release and source-chain transport with live parity**, decision 0154 item 3 line; [decision 0154](0154-s2-t21-visible-credit-moved-to-s3.md) items 1 to 4 |

## Context and evidence

- S2-T19's first box ends with "every visitor-readable source is used and shown in full whatever its reuse terms". It is the same clause as in S2-T21's first box.
- Decision 0154 item 1 moved S2-T21's display constituent, "shown in full whatever its reuse terms", to S3-T24. There a visitor sees each released source's credit, read from the released lineage. Decision 0154 moved no constituent of S2-T19.
- A reader of another maker on main 1dfce6859f17 found S2-T19's display constituent unmet and unmoved. The application mounts no released-source credit yet: `web/src/app/App.tsx` renders an empty main element, and `product/src/eii_product/api/app.py` registers no credit read. That reader rejected box 1 on it (lead plane, 11 Dec).
- S3-T24's decision 0154 item 3 box already requires a credit for "every source of the verified mounted release that a visitor's view draws on". S2-T19's sources are released sources, so the work and the proof are the same. Only the box that owes them for S2-T19 is missing.

## Decision

1. **What moves.** Exactly the display constituent of S2-T19's first box: that every visitor-readable source is "shown in full whatever its reuse terms". It moves unticked and word for word to S3-T24. Insert this line immediately after S3-T24's decision 0154 item 3 line. In TASKS.md the link reads from the repository root; every other byte is as quoted:
   "- Moved from S2-T19 by [decision 0173](0173-s2-t19-display-constituent-moved-to-s3-t24.md) item 1: [ ] S2-T19's first box, for its display constituent, word for word: "every visitor-readable source is used and shown in full whatever its reuse terms", here for every released source of S2-T19 (the national GIS centre's layers, the two sales bulletins' measures, bank credit, tenders, district cooling and the ten open-data families of decision 0023): each shows the visitor the credit of decision 0154 item 3, through the same projections and the same browser run, and planted P1 to P8 of decision 0154 item 5 each fail for an S2-T19 source."
2. **What stays in slice S2.** Every other constituent of S2-T19's first box stays: the registry row, the terms record, the basis of use, the three planted cases and "used ... in full whatever its reuse terms". The last means every visitor-readable source is in the selected release or is absent with its recorded technical reason, as decision 0154 item 2 states it for S2-T21. Insert this line immediately after S2-T19's Acceptance criteria line, with item 1's link convention:
   "- Moved constituent ([decision 0173](0173-s2-t19-display-constituent-moved-to-s3-t24.md) item 1): the display constituent of the first box, that every visitor-readable source is shown in full whatever its reuse terms, moved unticked and word for word to S3-T24, beside the constituent decision 0154 moved from S2-T21. The box's words stay here; the gate record ticks it on its other constituents and their own evidence, and never records the moved constituent as met."
3. **The lead's confirmation.** On the merged head the lead reads TASKS.md and confirms in writing that S3-T24 holds the carried criterion word for word. S2-T19's first box is not ticked before that confirmation, nor before its other constituents are read as met by a reader of another maker.
4. **Reserved to the owner and not proposed.** Cutting the display criterion; any change to the allow-list, the pins or the registry.

## What does not change

- The words and state of every existing box, S2-T19's first box included; the display constituent is moved, never met.
- Decision 0154 and its five TASKS.md lines; its S3-T24 box is the model, and this record adds one box beside it.

## Consequences

- S3-T24 owes the visitor's credit for S2-T19's sources together with S2-T21's; the S2 gate no longer waits on the slice S3 display for S2-T19.
- Slice S2 keeps every other constituent of S2-T19's first box and its evidence; this record alone ticks nothing.

## Sources

- Lead ruling L-4794.
- [Decision 0154](0154-s2-t21-visible-credit-moved-to-s3.md) items 1 to 5, the model for the move, the receiving box and the plants.
- [TASKS.md](../../TASKS.md), **S2-T19**, Acceptance criteria; **S2-T21**, decision 0154 Moved constituent line; **S3-T24**, decision 0154 item 3 line.
