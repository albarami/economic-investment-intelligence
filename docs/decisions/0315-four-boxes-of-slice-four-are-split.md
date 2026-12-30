# Decision 0315: Four boxes of slice four are split, and the part that needs a release or a search goes to its task

| | |
|---|---|
| Status | Accepted by the owner on 2026-12-30 at 17:13, under PLN-32. It takes effect when this change is on the base branch, after a read by another maker |
| Date | 2026-12-30 |
| Owner | Lead 1 |
| Scope | S4-T04 box 7, S4-T08 boxes 3 and 7, S4-T20 box 1, and no other box |
| Amends | TASKS.md: the tasks S4-T04, S4-T08, S4-T20, S5-T09 and S6-T38 |
| Does not amend | Document 06; PRV-34, PRV-57, PRV-58, PRV-126 and PRV-134; SYN-57, SYN-89 and DAT-169; TST-260 to TST-262; any test, planted fault, bound, minimum, gate or dependency |
| Purpose | Let slice four prove what it makes, and keep what a later slice makes as an open box of that slice |
| Read first | PLN-32 in [document 14](../14_IMPLEMENTATION_PLAN.md); the five tasks in [TASKS.md](../../TASKS.md) |

## Context

Each of the four boxes holds two things. One is made in slice four and can be shown there. The other needs something that slice four does not make: a treated release of movement (S5-T09), or the search in both languages (S6-T38). S5-T09 depends on S4-T04 and S4-T08, so those boxes could never close before the task that waits for them.

PLN-32 leaves such a change of scope to the owner. The owner was asked whether slice four keeps the data and name checks, slice five tests the published movement figures and slice six tests the search in both languages. The owner decided on 2026-12-30 at 17:13: the four boxes are split as proposed, and every requirement and every test stays.

## Decision

1. **Seven of seventeen clauses move, word for word.** No clause is dropped, added or changed, and each has one home.

   | Box | Stays | Moves |
   |---|---|---|
   | S4-T04 box 7 | the three splits of the generator; `panel_devices` on each row; the planted gender attribute; the omission and kept-cell rule | to S5-T09: how shares are computed; the planted stored share and the planted share from unreleased counts |
   | S4-T08 box 3 | the panel devices and the omission of the count tables; the split tables of kept cells; the two planted rows | to S5-T09: no split feed row leaves the custodian plane; the pooling, the suppression and the minimum of the release |
   | S4-T08 box 7 | the three splits of person trips | to S5-T09: how shares are computed; the same two planted faults |
   | S4-T20 box 1 | the reviewed English name of each code with its source and its reader; the order of the codes | to S6-T38: an activity is found by its English name and by a part of either name; a code without a reviewed name shows its Arabic name |

2. **A clause that moves is an open box of the task that gets it,** with its planted faults, and is owed before that task's gate.
3. **The split gives no credit.** No box is ticked by this record. What stays is ticked only on its own tests and an independent read.
4. **No movement figure goes live before the tests of S5-T09 pass.** Until then the movement splits stay in the custodian plane, and the feed goes on refusing a stored share and a share from unreleased counts. The two tests of that, `test_a_stored_share_is_refused` and `test_a_share_from_unreleased_counts_is_refused` in `custodian/tests/test_mobility_first_half.py`, stay as they are; they prove the feed and not the release.
5. **A check holds the split.** `scripts/tests/test_four_boxes_split.py` holds each clause with its home. It goes red and names the clause when one is left out, changed, doubled or put into another task. It also goes red when a moved box is ticked and its proof is not named: the change that ticks such a box names, in the same check, the test file that proves it.

## Consequences

- S5-T09 has three more open boxes and S6-T38 has one more. The number of open requirements does not fall.
- No dependency changes. S5-T09 already waits for S4-T04 and S4-T08. S6-T38 uses the reviewed names that S4-T20 makes one slice earlier; without a name its clause asks for the Arabic name alone.
- A later change of one of these clauses changes the check with it, in the same pull request.
- On the base branch today the tool `resolve` finds an activity by its whole Arabic or English name, after folding the spelling. It does not find one by a part of a name. The clause on the search is therefore not proved yet and moves whole.

## Alternatives

- **Leave the boxes whole.** Slice four would wait for a release of slice five that itself waits for slice four.
- **Call the boxes proved by the tests of the feed.** No released share exists that a test could hold.
- **Put the clauses that speak of the feed and of the release into both tasks.** The first draft did so. Two homes would let each task point at the other.

## Not checked

- No protected release exists yet, so nothing here shows how S5-T09 will pass its three boxes.

## Sources

TASKS.md, document 06 and document 14 of this repository; `product/src/eii_product/tools/resolve.py`; the owner's decision of 2026-12-30. No external source is used.
