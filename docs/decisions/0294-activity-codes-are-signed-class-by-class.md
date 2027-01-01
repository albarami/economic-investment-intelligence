# Decision 0294: Activity codes are signed class by class, and the first real world build names what is unjudged

| | |
|---|---|
| Status | Proposed, 2026-12-28; items 1 and 6 changed on 2027-01-01 and proposed anew. It changes how decision 0075 forms and audits a batch, so it takes effect only when it is accepted; an independent read by a maker other than its writer comes first, for the changed items too |
| Date | 2026-12-28 |
| Owner | albarami |
| Amends | [Decision 0075](0075-activity-mappings-signed-by-model-review.md) item 3, only as to what one batch is and that all its codes are audited; [decision 0231](0231-the-rows-that-decision-0217-did-not-name-and-two-carries-of-slice-s2.md) item 3, only as to the first task that waits for boxes 1 and 2 of S2-T04; `scripts/spine_triage.md` and its tool, only as to what one batch covers |
| Builds on | Decision 0075 items 2 and 4; [decision 0103](0103-model-signer-acknowledges-derived-rows.md) |
| Does not amend | The audit with zero errors; the rule that signer, auditor and preparer come from three makers; the derived seed; the archive of refusals; any gate |
| Purpose | Let the signing end, without a weaker audit, and let the first build run without calling an unjudged class known |

## Why

Four rounds were signed and all four were refused: 6, 4, 4 and 6 of the 30 drawn codes were judged differently by the auditor. That is 20 of 120, one code in six. Each round held all 296 codes. If one code in six is judged differently, a draw of thirty has no difference about once in 240 rounds. Another round of the same kind would be refused again, and nobody could say which of the codes outside the draw were sound.

In the first three rounds one signer judged the same codes under rules that were made clearer each time, and 46 of the 271 codes that can be mapped changed their answer at least once. So part of the difference lies in names that two careful readers can read two ways, and no better reader removes it.

The four rounds are a small count, and the codes of one class resemble each other; the figure of 240 is an order of size and no forecast.

Two tasks of slice S4 read the class of a company, the workforce and its later feeds (S4-T02 and S4-T11). They can be built on invented stand-ins. The first full build on the real register reads the real classes. It can start before every class is judged only if it says, company by company in its count, whose class is not known.

## Decision

1. **The place.** A class is judged to its end when it is admitted, or when it is refused twice under item 5.
   - The first full build of the world on the real register (S4-T05) may start with the classes that are admitted at that hour. A company whose class is not admitted, whether it is not judged yet, refused once or refused twice, is treated in one way, that of item 6.
   - No box that rests on a figure by activity is ticked on such a build while a queued class is not judged to its end.
   - No figure by activity from such a build is published or shown to a visitor while a queued class is not judged to its end or the final rows of the category list have not passed. The page names the figure as not available; it shows no part of it.
   - Slice S4 does not close before every queued class is judged to its end and the final rows of the category list have passed. Boxes 1 and 2 of S2-T04, OI-203 and PO-S2-52 are decided there, and no longer only before S6-T38. What rests on a class refused twice stays open and does not hold the slice: box 1, OI-203 for that class, and PO-S2-52 if the class is 5610.
   - Building S4-T02 and S4-T11 on invented stand-ins does not wait. S6-T38 keeps its condition.
2. **One batch is one class.** A batch holds every queued code of one four-digit class, and no code of another. The codes that carry a derived status form batches of their own, by status. Who prepares the queue forms the batches by this rule from the codes alone, before any code is signed.
3. **Every code of the batch is audited.** Decision 0075 item 3 asks this for a batch of fewer than thirty codes. In the last frozen queue the largest class held 29. A class of thirty or more is audited whole too. So two makers have judged each admitted code, where the draw of thirty left nine of ten codes to one.
4. **One difference refuses the batch,** as today, and only that batch. Its codes stay `unreviewed` and visible as unmapped. No batch is divided, joined or reduced after its first signature, so that no code can be left out to save the others.
5. **A refused batch comes back once,** and only after its differences are named, code by code with the reason of each side, and answered in the common rules of judgement by the scope of the class and never by the name of the code. Both sides then judge the whole class anew under the new text. The auditor does not see the signer's answers; the earlier record stays in the archive. If the second judgement differs again, the class stays unmapped until a new decision, so that nobody asks until the answer fits.
6. **What counts as done, and what the build says.** Box 1 asks that the codes are reviewed: a rejected code counts, an `unreviewed` one does not. If a class is refused twice, the box stays unticked. The build names every company whose code is not admitted as without a class, with their number and with the number of all companies beside it. None of them enters a figure by activity as if its class were known. If they are more than half of all companies, the build proves the chain from the inputs to the release and nothing about the economy by activity, and its report says so in its first lines.

## What has to change

| Item | Place | Change |
|---|---|---|
| 1 | TASKS.md S2-T04, S4-T05, S6-T38; document 14; OI-203, PO-S2-52 | the line of item 1 |
| 2 | `scripts/spine_triage.py`, `scripts/spine_review.py` | preparation writes one packet for each class and one for each derived status, from the codes alone and before any signature; signing, audit and assembly take one batch; today a signed file must hold the whole queue |
| 3 | `custodian/src/eii_custodian/publicdata/review/activity.py` | the sample is every code of the batch, of a class and of a derived status alike; today it is thirty at most |
| 4 | `scripts/spine_review.py` | a refused batch leaves the other batches as they are; after its first signature a batch keeps exactly its codes |
| 5 | the record of a refusal | the codes that differed, without the reasons; today only their number. The reasons of both sides stand in a file of their own |
| 5 | `scripts/spine_refusals.py` | it reads and checks the codes that differed in the record of a refusal; the records of the first rounds, which hold only the number, stay valid as they are |
| 5 | the common rules of judgement | one tracked file that the packets of signer and auditor both carry; the answer to a refusal is a change of it by the scope of the class |
| 5 | `scripts/spine_triage.py` | a refused batch is prepared once more, and only with its named differences and the changed rules; after a second refusal it is not prepared again |
| 1, 6 | the report of the world build (S4-T05); document 05, SYN-16 | the companies whose code is not admitted, as without a class, with their number and the number of all |
| 1 | the release step and the answers that show a figure by activity | they refuse such a figure while a queued class is not judged to its end or the final rows of the category list have not passed |
| 1 | TASKS.md S4-T20 and document 14 | what S4-T20 waits for when box 1 of S2-T04 stays unticked after two refusals |
| 2 to 5 | `scripts/spine_triage.md`; document 04, PUB-33 and PUB-35 | the words on a batch, its audit and its return |

Each guard keeps a planted case:

- item 2: a class divided over two batches; a class with one code left out; a code of another class in a batch; a batch of derived status that also holds another status or an eligible code; a batch formed after a code was signed;
- item 3: a class of thirty codes with a draw only; a batch of derived status with a draw only; the maker of the signer as auditor;
- item 4: one difference; a refused batch beside an agreed one, which stays admitted; a batch divided, joined or made smaller after its first signature;
- item 5: a return without a named difference or a reason; a return under unchanged rules; a return that keeps an earlier judgement; the signer's answers or the file of reasons in the auditor's packet; a third attempt;
- items 1 and 6: a company of a class that is not admitted, one case each for not judged, refused once and refused twice, that gets a class, enters a figure by activity, or is missing from the number; an `unreviewed` code counted as reviewed; a box on a figure by activity ticked while a queued class is not judged to its end; slice S4 closed while a queued class is not judged to its end, and the same while the final rows of the category list are open; a figure by activity from such a build in an answer to a visitor, once for each of these two states; a report without its first lines when more than half of the companies have no class.

The first draft let the build wait for every class. The change of 2027-01-01 moves that wait from the start of the build to the boxes on figures by activity and to the end of the slice. The audit, its zero differences and the three makers are as before.

## What this will not do

It will not admit most of the large classes soon. At one difference in six codes, a class of 24 codes passes about once in 80 rounds. Four classes hold 22 to 29 codes each, 102 of the 271 together: short stays (5510) and three of wholesale trade (4630, 4641, 4649). 37 of the 74 classes hold one code and 14 hold two: these can end soon.

## The other way, not chosen here

A code could be admitted alone when both makers agree on it, and stay unmapped when they do not. Every code would be judged twice, as here, and far more codes would pass. But a signer who is often wrong would then still have the agreed codes admitted, while the rule of zero differences stops such a signer. That is a change of the owner's answer of 2026-11-20 and needs the owner's own word.

## What stays open

- The number of companies that would stand without a class in the first build today is not known here. Only the lead who may read the register counts it, and it is put beside this record before it is accepted.
- The queue is counted anew with the suppliers of the reviewed baskets (OI-203). Until then the number of classes and codes is that of the queue of 2026-11-24.
- Two readings of one Arabic name can both be right. Such a code stays unmapped. That is the right end for it.

## Sources

`custodian/publicdata/review/activity_spine_refusals.json` (the first three rounds); the record of the fourth round of 2026-12-18; decisions 0075, 0103, 0113 and 0231.
