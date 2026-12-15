# Decision 0183: The C37 clauses of S3-T14 box 7 and S3-T10 box 5 move with decision 0169

| | |
|---|---|
| Status | Owner decision of 2026-12-15 (“For this yes to both” in the owner receipt), scoped to the C37 clauses of S3-T14 box 7 and S3-T10 box 5 and recorded by the lead as lead ruling L-5887. It gives no checkbox credit. |
| Date | 2026-12-15 |
| Scope | The C37 catalogue and bilingual display criteria and the corresponding words of the slice S3 gate |
| Amends | [TASKS.md](../../TASKS.md) S3-T14 and S3-T10 by one amendment line each, the slice S3 gate in TASKS.md and [document 14](../14_IMPLEMENTATION_PLAN.md) by one sentence each, **Work moved by decision 0169** in document 14 by one paragraph, [OPEN_ITEMS.md](../../OPEN_ITEMS.md) PO-S3-T14-B7 and OI-495 by one dated line each and the [decision index](../README.md) by one row |
| Does not amend | Decision 0169, decisions 0019, 0031, 0035, 0042, 0064 and 0154, any catalogue, code or test, S3-T14 box 10 or anything about FDI |

## Context and authority

[Decision 0169](0169-besttime-card-after-go-live.md) items 1 to 4 place the BestTime relative-busyness card C37 after go-live and require its absence from the first live map. S3-T14 box 7 still names its catalogue family and S3-T10 box 5 still names its display in both languages. [Document 07](../07_ECONOMIC_METHODS.md) MTH-110 and [document 09](../09_AI_ASSISTANT.md) section 5.1 identify both as C37.

On 15 December 2026 the owner chose option A in both drafts 3 and 4 under “BestTime relative busyness, C37”. Read this record with decision 0169. OI-495 remains the single delivery item. [PROGRESS.md](../../PROGRESS.md) records the outstanding proof under “S3-T14 acceptance boxes decided on the train S3-6 head”, rows 3 and 7, and “S3-T10 acceptance boxes decided on the train S3-7 head”, row 5 and its correction.

## Decision

1. Only the following two clauses move word for word, unticked, to the same C37 delivery after go-live under decision 0169 and OI-495.
   - From S3-T14 box 7, only the family `venue_busyness` in “the claims, components, fragments and caveat keys of the families `night_lights`, `venue_busyness` and `population_age_sex` exist in the closed catalogues”.
   - From the bilingual end-to-end requirement of S3-T10 box 5, only the words “relative busyness” in “the living map's Public layers, the cards of night-time radiance, relative busyness and population by age and sex, and area drawing pass end to end in both languages.”
2. In slice S3, box 7 still requires the production claims, components, fragments and caveat keys for `night_lights` and `population_age_sex`. Box 5 still requires the living map's Public layers, the cards of night-time radiance (C36) and population by age and sex (C38), and area drawing to pass end to end in English and Arabic against the built bundle and real API. Prove in both languages the absence of any C37 card, figure, placeholder or claim. All attribution checks remain, including [decision 0154](0154-s2-t21-visible-credit-moved-to-s3.md) items 3 to 5 and planted cases P1 and P6. S3-T14 box 10 stays required in full. Nothing here extends to FDI.
3. No dormant C37 catalogue entry is required to satisfy slice S3.
4. At C37 delivery the S3-T14 lead owes production catalogue and typed-binding checks, acquisition and later refresh receipts, display and absent-source cases in both languages, credit, caveat, tests and independent review under 0169. No new API call or spending is approved.
5. For the slice S3 gate only, PLN-32 and [document 12](../12_TESTING_AND_QUALITY.md) TST-280 exclude the two clauses in item 1 from TST-165 and TST-168 as moved criteria with OI-495. In both gate statements the relative busyness of named venues is shown with C37 after go-live. Every other word stays required. Missing evidence never counts as a pass, and a moved item is never recorded as closed.
6. Three gaps remain with the owning tasks. S3-T14 box 7 has no recorded run proving the two remaining catalogue families together with C37 absence. For S3-T10 box 5, `web/tests/e2e/opening.spec.ts` still asserts a visible `venue_busyness` card, contrary to item 2. The implementing task owns that test change. The opening end-to-end run has yet to pass in both languages on the same head. This record closes none of these gaps.

## Change triggers and rollback

C37 delivery after go-live triggers the checks in item 4 and decision 0169 item 4. Any wider change requires a new decision record. To roll back, revert this record and its task, gate, plan, open-item and index additions in one reviewed pull request. Decision 0169 and its original carry remain in force.
