# Decision 0214: The credit of the imagery history moves with its first view

| | |
|---|---|
| Status | Ordered by lead 1 in ruling L-7287, 2026-12-23. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-23 |
| Owner | Lead 1 |
| Amends | [TASKS.md](../../TASKS.md): one line in S3-T24 after the line of decision 0211, and one box in S3-T16. [docs/README.md](../README.md): one index row |
| Does not amend | [Decision 0211](0211-the-credits-of-released-sources-without-a-view-move-with-their-first-view.md) and its 62 keys; the words or state of any existing box; decisions 0064, 0065, 0079, 0154 and 0173; the imagery rule, the licence text, any pin, the allow-list, any registry row; any code or test |
| Purpose | Send the visitor's credit of `gis_imagery_history` to the change that first shows the imagery history to a visitor |
| Read first | TASKS.md S3-T24, the lines of decisions 0154, 0173 and 0211; TASKS.md S3-T16; [decision 0154](0154-s2-t21-visible-credit-moved-to-s3.md) items 3 and 5; decision 0211, **The evidence each receiving task owes** |

## Context

S3-T24 carries S2-T19's display constituent (decision 0173): every released source of S2-T19 shows the visitor its credit. Decision 0211 moves that constituent for 62 sources without a view. It does not name `gis_imagery_history`, because a component for it exists: the before-and-after swipe.

No visitor reaches that component. Read at `c20c65a3769a`:

- `web/src/stage/Stage.tsx` draws the swipe only when it is given a `comparison`. `web/src/shell/AnswerShell.tsx`, the one place that mounts the stage, gives none.
- Neither `scripts/operations/serve.py` nor `scripts/operations/development.py` passes released imagery to `create_app`.

So no run of the mounted page can prove this credit today. PROGRESS.md says the same in its section "S3-T24, the visible-credit box of decision 0154: correction on the imagery swipe (2026-12-23)".

The component also shows less than the box asks. For each picture it shows the publisher, the service, the terms and the basis that its caller hands to it. It does not show the date on which the terms were read. The server has a route for these credits, `GET /api/gis-imagery/credit`; no file under `web/src` asks it, and it is not one of the two projections that decision 0154 item 3 names.

Earlier work exists and is extended, not repeated. The free choice between released dates is built in the component, with component tests that also check its credits (PROGRESS.md, "S3-T16 free choice of released imagery dates, ported (2026-12-14)"). Those tests run on the component, not on the mounted page, so they do not prove this credit to a visitor. Decision 0079 item 4 already asks for publisher, service, date, terms and basis credits while a picture is displayed. That stands, and this record adds the terms-read date and the run of the mounted page.

## Decision

1. **What moves.** For `gis_imagery_history`, exactly the constituent that S3-T24 holds under decision 0173 item 1. It moves unticked and word for word to S3-T16. It stays in slice S3, and nothing is cut.
2. **Who owes it.** The change that first gives the swipe of the imagery history to a visitor, in S3-T16. S7-T31, the later swipe over two imagery layers, depends on S3-T16 and does not take this debt over.
3. **What the change owes.** All four fields of decision 0154 item 3: publisher, basis of use, the publisher's terms in its own words, and the date they were read. They come from the mounted release's own `source_registry` row, through the two projections which that item names.
4. **The evidence.** One browser run of the mounted page, on the built page and a mounted invented release that holds the key, in English and Arabic. It opens the credit from the swipe and compares the four fields with the key's own row. P1 to P8 of decision 0154 item 5 are each planted at this view, red with the fault and green without it. P4 credits a family's name in place of its released child key. `gis_imagery_history` is a key without a family above it, like `tenders_pub` in decision 0211, so P4 cannot be planted on it unless a release gives it child keys; the change says which case holds, and owes the other seven in either case.
5. **What stays as it is.** The ticked boxes of S3-T16 on the swipe and on the GIS centre's source line were proved on the component, and this record neither changes nor widens them. The open box on the free choice of imagery dates (decision 0064 item 30) stays open in its own words. The count of open boxes in that task's status line is of 2026-12-19 and is not rewritten here.
6. **The gate.** S3-T16 is a task of slice S3, so the new box is an ordinary open box of that slice, not a criterion moved out of it.
7. **What still holds S3-T24's box open.** This record and decision 0211 on main, and the credit proofs of the ten sources of S2-T19 that neither record moves. This record ticks nothing.

## What would change this decision

A change that shows the imagery history to a visitor outside S3-T16. That change then owes the credit, the evidence and the plants of items 3 and 4.

## Sources

- L-7287 items 1 to 6, 2026-12-23.
- `web/src/stage/Stage.tsx`, `web/src/stage/Swipe.tsx`, `web/src/shell/AnswerShell.tsx`, `product/src/eii_product/api/gis_imagery.py`, `scripts/operations/serve.py` and `scripts/operations/development.py` at `c20c65a3769a`.
- PROGRESS.md, the section named above, and note N6 of the S3-T16 record.
- Decisions 0064 item 30, 0065 item 5, 0079 item 4, 0154 items 3 and 5, 0173 item 1 and 0211; TASKS.md, S3-T16, S3-T24 and S7-T31.
- The search before writing covered the hosted pull requests, main, the local clones, the knowledge base and the held data index. No earlier record gives this credit to a task. The held data index knows the key and holds no data for it. Choice: extend the form of decision 0211 to one more key, in a record of its own.
