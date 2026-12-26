# Decision 0245: Companies whose register publishes no activity

| | |
|---|---|
| Status | In force since 2026-12-26: accepted by the observer and the advisor of the build on 2026-12-25; its text and its one sentence added at the join were each read by a maker other than its writer. It ticks no box |
| Date | 2026-12-25 |
| Owner | Lead 1 |
| Decided by | Proposed by lane 2 on lead 1's order of 2026-12-25, 12:46, under AGENTS.md rule 46 |
| Amends | Document 03 section 6.1 (table `establishment_activity`, DAT-21 and DAT-23); document 06 PRV-64; the amendment lines of S4-T02 and S5-T10 in TASKS.md; OI-190; the Decision records table of docs/README.md. It is the separate decision that decision 0240 item 6 and decision 0244 item 7 ask for |
| Purpose | Let a month of the register feed be finished with every company in it, without inventing an activity for any of them |
| Read first | Decisions 0064 (item 33), 0074 (items 7 and 8), 0076, 0240 (items 6, 7 and 9) and 0244 (item 7); document 03 section 6.1; document 06 PRV-64 and PRV-125 |

## Why a record

The financial centre's public register publishes no activity for any company. The feed refuses a company without one (DAT-21) and asks for one primary activity for each company (DAT-23). So no month that holds these companies can be finished. The commerce register has an activity field, and a row can leave it empty.

The web search for company activities is allowed (decision 0074 item 8). Its tool is built and tested offline (decision 0076), and its live search and field review are planned for after go-live. The first world does not wait for it, and it must not hide what is missing.

## Decision

1. **The feed marks a missing activity.** The table `establishment_activity` gets one field, `activity_basis`, which is never empty. It gives the empty activity the companion status that DAT-07 asks of every field that can be empty. It has two values:
   - `register`: the company's own register publishes the activity in this row;
   - `not_published`: the register publishes none.
   - The field stays in the vault (class `NEVER`). The feed contracts are not on main yet, so it belongs to the first version of this one.

2. **Nothing takes the place of the missing activity.** It is not taken from the owner's company workbook, or from the name of the company, its address, its neighbours or a similar company.

3. **No text from a web page enters this version of the feed.** Decision 0076 may go on collecting and reviewing such texts; they stay beside the feed.
   - The reason is privacy. A company whose public card shows no activity, and that still had staff or stood in a class of activity, would show by that alone what the review had accepted for it. No count and no text would have to be published.
   - A web text can enter only by a decision of its own. That record says what a visitor may learn from it, for one company and for a class, and it comes with a third value of the field, a new world and a new `world_seed`.

4. **The refusals stay.** `activity_code` and `activity_text` may both be empty only in a row marked `not_published`. Without that mark the row is refused as today (DAT-21).
   - The mark is refused beside a code or a text, and where the register of that company does publish an activity.
   - Each company has exactly one primary row (DAT-23). A `not_published` row is that primary row and the only row of the company.
   - A refusal names the rule and a count. It shows no company and no text of a register to a reviewer, a worker, a log or the repository (decision 0102 item 6).
   - The feed's own report counts the companies under each of the two values, separately for each register. These counts stay in the vault.

5. **What such a company has.** It stands in every month in which it exists under SYN-72, like any other company, with its key, its name, and the place and dates that its register publishes.
   - It has no ISIC section and therefore no staff, no pay, no homes and no trips. This is no statement about the real company. It is counted under its own reason, apart from a company with a text that the map does not know, and apart from a dormant one.
   - For the companies of the financial centre the coverage decision of S4-T01 stays open as well (document 05 Q19; decision 0240 item 6).

6. **What a visitor sees.** A missing activity alone never takes a company out of the public list, off the map or out of a figure that needs no activity. The rules on place and date stay as they are: a company without a resolved place is in no area, a tower needs a confirmed basis on the published card, and openings and closures follow DAT-164 with its rules for a missing date and a missing snapshot.
   - Its card shows the name and what the register publishes. In place of the activity stands one sentence, "The register publishes no activity for this company." The Arabic sentence is written with the page and goes through the review of Arabic text.
   - Without attached records the card has no employee count, and it says that there is none. It never shows zero.

7. **Which released tables leave it out.**

| Table | Why |
|---|---|
| `outlet_register` and its month marks | It counts by activity class. A company without a class is in no class and in no total (PRV-64) |
| `register_company_list` | It holds only companies with attached records (DAT-140) |
| The pay, occupation and home-area tables, and work trips | The company has no staff |

   - The Public tables `pub_register_company` and `pub_register_snapshot` keep it.
   - A figure from `outlet_register`, and a selection of companies by activity, say in one sentence that companies without a published activity are not in them. They give no number.
   - No count of the companies marked `not_published` enters a release, its coverage or a screen, also not for the whole country. A later wish to show one needs its own record, with a check of what it discloses and a source chain for the number (DAT-94).

8. **When a month is finished.** A month may be called finished when it holds every company of both registers that exists in that month under SYN-72 and no other, each with one of the two values, and every other condition of decisions 0240 and 0244 is met. No web search holds it up.

## What does not change

DAT-22, DAT-24 and their thresholds, the reviewed map, every privacy rule and minimum, the crossing class of the present fields, the rules on place and date (SYN-72, DAT-164), rule 8 of AGENTS.md, the terms of the web search in decision 0076 and the acceptance boxes of S2-T48. No private file is admitted.

## Consequences

- OI-190 is answered when this record is accepted. It closes with the build that brings the field and its tests.
- In the first world every company of the financial centre is `not_published` and has no staff, because its register publishes no activity. The sentences of items 6 and 7 say what is missing.
- The month piece of S4-T02 brings the field. The sentences on the card and beside the figures come with the pages that show them.

## Tests that a build must bring

Only invented companies are used. Each negative case changes only the input that it names, and it asserts the rule and the reason of the refusal.

| Item | Test | It fails when |
|---|---|---|
| 4 | An otherwise valid `register` row with its activity taken away and its mark kept | it passes, or it refuses under another rule than DAT-21 |
| 1 | A row without the mark, one with an unknown value, and one with the value `company_web`, each otherwise valid | one of the three passes |
| 1, 4 | An otherwise valid sole primary row marked `not_published`, with no activity | it is refused |
| 4 | The mark beside a text, beside a code, and for a company whose register publishes an activity | one of the three passes |
| 2, 3 | A company without a published activity, beside an accepted web text for it | the text, a section or a job appears in the feed or in the world |
| 4 | A company with a primary `not_published` row and a second row that is not primary | it passes, or it refuses for a missing primary row |
| 4 | A company with no row | it passes, or it refuses for another reason than the missing primary row |
| 4 | An invented company that each of these refusals meets | its name, its key or its text stands in the error, the report or a log |
| 5 | Companies with a missing, an unmapped and a pending activity, and dormant ones, in four unequal numbers | two of the counts are mixed, or one of the companies has a job |
| 6 | Such companies with and without a resolved place, a confirmed tower and a date | one gets an invented place, an unconfirmed tower counts one, a missing activity alone removes one; a company without a date adds to an opening or a closure on the way by dates, is missing from its `register_without_date` count, or is kept out of a valid opening or closure between two snapshots only because it has no date |
| 6 | The card of such a company, in both languages | the line is missing, or it shows zero staff |
| 7 | An area with companies of both kinds | the company stands in a class or a total of `outlet_register`, or the figure appears without its sentence |
| 7 | A release and its coverage, with a planted count of the marked companies | the build accepts it |
| 8 | A month in which one company of the financial centre that exists in it is missing | the month is called finished |
| 5, 8 | A commerce company with a registration date inside the window, and a company without a date | the first stands in a month before its registration or is missing after it, or the second is missing in any month |

## Open items

- Document 05 Q19, the coverage of the financial centre's jobs (S4-T01).
- The field review of the web search (S2-T48), and whether a reviewed web text may enter the feed or stand on a card: item 3.

## Sources

- Lead 1's order of 2026-12-25, 12:46.
- Document 03 sections 6.1 and 7.3 and "Register file projections"; document 06 PRV-64 and PRV-125; decisions 0033, 0064, 0074, 0076, 0240 and 0244.
