# Decision 0185: S3-T22 box A20 reads the one outline filter

| | |
|---|---|
| Status | Lead decision, 2026-12-15, accepted by lead ruling L-6036 under the owner's authority of 2026-12-04 that the supervisors decide without waiting, after the advisor's concurrence. A reader of another maker (native Kimi K3.1 Pro, job S3L2-T22A20.rv1u) confirmed F1 to F5 and F7 to F9 of item 2 and recorded F6 as not shown, as item 2 states; its verdict was REJECTED on two records findings, both closed by a checked records correction. It gives no checkbox credit. Proposal ruling scope: L-6011, L-6012, L-6013 and L-6014 |
| Date | 2026-12-15 |
| Owner | The lead |
| Scope | The words of [TASKS.md](../../TASKS.md) task S3-T22, box A20, that name `filterCircle` beside `filterPublicToOutline` |
| Amends | Nothing while proposed. On acceptance, the acceptance commit adds one amendment line to [TASKS.md](../../TASKS.md) task S3-T22 and one dated line to [OPEN_ITEMS.md](../../OPEN_ITEMS.md) entry PO-S3-T22-A20 (rule 46). Until that acceptance, box A20 is not reworded. The index row, the dated proposal line under PO-S3-T22-A20, and the evidence section in PROGRESS.md are this proposal's record, not that amendment |
| Does not amend | Every other clause of box A20; boxes A11 and A21; [decision 0079](0079-dated-gis-snapshot-and-structured-address-search.md); DAT-147; any code, test or fixture |
| Purpose | Read the two function names in that one sentence as the one function `filterPublicToOutline` for both outline forms, and leave the box unticked until acceptance and a later citing commit |
| Read first | TASKS.md task S3-T22 box A20; OPEN_ITEMS.md heading PO-S3-T22-A20; `web/src/stage/layers/area-filter.ts`, function `filterPublicToOutline` |

## Context and authority

- Box A20 of task S3-T22 is unticked. One sentence names both `filterPublicToOutline` and `filterCircle` for the retention of each source-geography layer as the same object.
- OPEN_ITEMS.md, heading PO-S3-T22-A20, is NEEDS-DECISION. It asks whether the unified function supersedes those words. It says the box was not reworded and stays unticked.
- On this base the only position filter is `filterPublicToOutline`. `circleBoundary`, in the same file, draws a screen ring. The proof run of job S3L2-T22A20.b1, and the gaps it leaves, are in PROGRESS.md under the heading "S3L2-T22A20.b1".
- This proposal's index row, the dated line under PO-S3-T22-A20, and that evidence section are the record of the proposal. They do not reword box A20 and they do not tick it.

## Decision

1. **The reading.** The words "In both `filterPublicToOutline` and `filterCircle`" of box A20 are read as "In `filterPublicToOutline`, for both outline forms (Polygon and Circle)". No `filterCircle` is added, and the retention that sentence describes is required of the one function for both forms.
2. **The facts behind item 1.** Each was read on this proposal's base, commit `2baa57accfc63f8dc0cb967a020f176eec76a99c`, except the history fact, which this clone cannot show. A reader of another maker returns CONFIRMED or REFUTED for each. If any fact is REFUTED, item 1 does not apply.
   - (F1) The one position filter is the function `filterPublicToOutline` in `web/src/stage/layers/area-filter.ts`. Its outline argument is an `AreaOutline`. The function does not branch on Polygon or Circle. The tests `preserves land_prices source geography under Polygon` and `preserves land_prices source geography under Circle`, and the same pair for `zone_electricity_growth` and for `zoning`, in `web/tests/unit/area-filter-classed.test.ts`, each call that one function.
   - (F2) TASKS.md, task S3-T22, box A20, is unticked. The sentence "In both `filterPublicToOutline` and `filterCircle`, retain each such layer as the same object, including all its geometry and metadata; classed layers retain `class_breaks` and the hero retains `not_ranked`." names `filterCircle`.
   - (F3) OPEN_ITEMS.md, heading PO-S3-T22-A20, has TYPE NEEDS-DECISION. Its NEEDED line asks whether the unified function supersedes those words, and says the box was not reworded and stays unticked.
   - (F4) `git grep -n filterCircle -- web` printed no line and exited 1. The function `circleBoundary` in `web/src/stage/layers/area-filter.ts` returns a ring of screen coordinates. It does not take a layer payload.
   - (F5) `web/src/state/area-actions.ts`, function `publish`, calls `filterPublicToOutline` for the submitted area when the presented answer has an outline. Function `submitArea` sends tool `polygon` to `submitPolygon` and every other tool to `submitPin`. Both call `publish`. The filter is not chosen by outline form.
   - (F6) `git rev-list --count HEAD` is 1, so this clone cannot show an earlier removal of a private `filterCircle`. That removal is the lead's statement. It was not confirmed from a commit in this clone.
   - (F7) The only file matching `docs/decisions/018*.md` on the base is [decision 0180](0180-c31-issued-calendar.md). No 0185 file existed before this record. Numbers 0181 to 0184 are not in this clone.
   - (F8) The proving files named for this box are present: `web/tests/unit/area-filter-classed.test.ts`, `web/tests/component/area-classed-filter.test.tsx`, `web/tests/unit/area-filter.test.ts`, `web/tests/unit/geometry-membership.test.ts` and `web/tests/unit/area-membership-http.test.ts`.
   - (F9) PROGRESS.md, heading "S3-T22 pass 3 — build, plants and checks", records plant `F15-blanket` on `web/src/stage/layers/area-filter.ts`. That record's red result is 0 passed and 10 failed, on `tests/unit/area-filter-classed.test.ts` and `tests/component/area-classed-filter.test.tsx`.
3. **What stays required.** Every other clause of box A20 stays required as written. The box is ticked only by a later commit, after acceptance, that cites a green run of each clause's proving test and the F15 plant on that commit's head. Each gap below is named by clause and stays open. A gap is not a pass.
   - (a) The five files prove position filtering for `public_places`, and they prove that the Simulated layer `presence` and the carried non-point layers are not reduced to a point-id list. Gap: no assertion in those files filters `commercial_points`, `address_points`, `landmarks` or `fdi_projects`, or shows a Public point layer outside that set left unfiltered.
   - (b) The tests carry `zoning`, `land_prices`, `zone_electricity_growth`, and a `rail_plan` line in the test `P4: keeps Public rings and paths unchanged on their own geography`. Gap: parcels, protection zones, health-centre catchments, and property-price fills (`property_prices`) are not carried by those tests.
   - (f) The test `keeps a public feature inside the outline and drops one outside` checks the feature ids of the Simulated layer `presence`. Gap: no assertion shows that the `presence` layer object is untouched, such as an identity assertion against the captured input layer, and no other non-Public layer is covered.
   - (g) Same-object retention and the test `P4: keeps Public rings and paths unchanged on their own geography` show that the carried source geography is not clipped, and `P5: renders server edge and vertex membership without a browser intersection` keeps only the supplied ids. Gap: no assertion says that a boundary fact is absent, and no assertion says that an apportionment is absent.
   - (h) Gap: no assertion in the five files shows that area cards calculate over the exact chosen outline under box A11.
   - (i) The mounted polygon case `keeps zoning whole through mounted polygon submission` includes zoning and an inside and an outside Public point. Gap: the only mounted circle case is `keeps land_prices whole through mounted empty circle submission`. It does not include zoning, and it expects the inside Public point to be absent.
   - (j) On this head the restored blanket filter fails the retained-geometry same-object assertion `expect(result.layers[1]).toBe(body.payload.layers[1])` in all six tests of `web/tests/unit/area-filter-classed.test.ts`. Gap: the selectable-row expects in `web/tests/component/area-classed-filter.test.tsx` (the `data-feature`, `data-fact-id` and `data-not-ranked` queries) were not the thrown lines. Three mounted tests threw first at the layer-refusal expect, and the zoning mounted test threw first at deep equality of the layer.
4. **No new machinery.** No new filter, harness, permission, source or spend.

## Change triggers and rollback

Any wider change needs a new record. Rollback reverts this record and its index row in [docs/README.md](../README.md) in one reviewed pull request.
