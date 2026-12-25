# Decision 0240: The companies of the invented world: where they come from, their key, their place and their staff

| | |
|---|---|
| Status | Items 2, 5 and 7 are decided by the observer and the advisor of the build on 2026-12-25, under the owner's recorded delegation. The other items are the lead's answers of the same day to the plan of task S4-T02. The record takes effect when it merges after an independent read by a maker other than its writer. It ticks no box |
| Date | 2026-12-25 |
| Owner | Lead 1 |
| Decided by | Items 2, 5 and 7: the observer and the advisor, under the owner's delegation. The rest: lead 1. Written down here under AGENTS.md rule 46 |
| Amends | Decision 0033 item 1; decision 0074 item 2 (for the first world only) and item 5; document 02 ARC-09; document 03 section 6.1, DAT-02 and DAT-12; document 05 sections 1 and 6, SYN-16, SYN-17, SYN-21, section 12.3 and the questions Q13, Q14 and Q15; the passages listed under Amended passages; TASKS.md S4-T02 (one new box) and a new task S4-T19; OI-166 (register companies only), OI-186, OI-188, OI-189; the Decision records table of docs/README.md |
| Purpose | Settle, before the companies of the register enter the invented world, what the pack leaves open or says in two ways |
| Read first | Decisions 0022, 0030, 0033, 0036, 0040, 0064 (item 33), 0074 and 0104; document 03, "Register file projections" and section 6.1; document 05 section 6 and Q13 to Q20 |

## Context

Decision 0033 set the first defaults of task S4-T02 in November, before the register projection existed. Since then the pack has moved. The checked register bundle holds the companies of both registers with one key each. Decision 0074 decided three open items. Decision 0040 named the source of the nationality shares. The older passages still tell the world build to open the two raw register files, to leave out a company without a number, and to make one legal entity of two rows that show the same number. This record brings them together. It changes documents only. No real file was opened for it, and it states no count.

## Decision items

1. **One source of companies.** The world build takes its companies from the checked register bundle, bound to its pin and to the frame of the run, and opens neither raw register file. The name, the activity text, the registered place and the dates are those of the bundle. The settings `EII_REGISTER_FILE` and `EII_FC_REGISTER_FILE` stay for the register projection that makes the bundle; the world build does not read them.

2. **The key of a company without a usable number.** Only commerce rows with an absent registration, one to ten ASCII letters in its place, or any occurrence of a duplicated registration receive their own `ROW-` identity, made from the register's own row key (decision 0104). Other malformed registrations, repeated identities and cross-source ambiguity refuse. Financial-centre companies retain their five-digit public key. The world uses the `ROW-` identity of the bundle, which is the key on the company's public card, as the key of these companies.
   - This replaces decision 0074 item 5, the owner's decision of 2026-11-20, which asked for the licence number with a visible prefix, and for the number of the owner's company workbook where that gives exactly one. A licence number may be linked later, on the terms that decision 0074 already permits; it is not the key.
   - The reason for the change: the public card of the company already carries the `ROW-` key, and the employee count reaches the card by that key only (DAT-140). The bundle leaves licence numbers out on purpose. A licence key would need a second way into a raw file, and a step that translates one key into the other.
   - The DAT-02 and DAT-12 exception is extended to exact commerce `ROW-[a-p]{20}` identities from the same pinned public card table throughout world-feed validation and attachment. Their case is preserved and any altered spelling refuses. Retain every other identifier, placeholder, uniqueness, linkage and egress check, including DAT-15, PRV-72 and PRV-103. Without this exception the feed turns the key into upper-case letters. The lists that it is compared with are turned the same way, but the changed key then fails the exact comparison inside the release, and no such company passes.
   - Every required row is restored to the world, as decision 0064 item 33 asks. Until the exception stands in the code, counting these rows and setting them aside is interim diagnostic work only, and a finished world without them refuses. No employment shortfall is inferred from the number of rows.
   - The change that joins the world to the register merges only after a build of its own has shown, on an invented key with lower-case letters, that the key goes from the card through the feed to the release unchanged, and a reader of another maker has approved that build.
   - The key is an identity of a row, never a registration number, and no text calls it one. It holds no digit. It appears nowhere where a registration number may not appear (DAT-15).

3. **Two rows with one number are two companies.** Each row is one establishment and one legal entity, and each is its own employer group. No number that stands on several rows joins them, because the published file does not say which row it belongs to. This replaces the sentence of decision 0033 item 1 that makes one legal entity for each distinct number. A main registration with branches still counts as one legal entity where a register shows it; neither register shows it today (decision 0023 item 12). Companies with several establishments and hidden groups stay in the invented stand-in register of the tests (SYN-22, SYN-23).

4. **A company without a base cell.** Where the register publishes no point, or a point where the grid has no cell, record `address_status=unresolved` and a null cell in either case, count the cases separately before deciding OI-166 and never substitute a location (decision 0030 item 2).
   - A contributor with a null or non-frame cell fails PRV-11. Staff and valid home contributions of such a company are preserved in the vault.
   - The company counts in no figure for an area. An employer lacking a registered cell supplies no invented workplace or trip destination. The treatment of its workers in both movement margins remains open until a rule preserves the existing balance checks.
   - OI-166 stays open, for register companies too, and so does the question whether the employee count of such a company can stand on the list. A protected build involving such a company refuses until the reviewed rule of the new task S4-T19 reconciles SYN-11 and covers unlocated companies under PRV-113 items 12 and 13, TST-188 and TST-222 without dropping count, wage, residence or date constraints.
   - DAT-24 keeps its share of active establishments with a resolved address. Report both location counts separately in the coverage file. Check the resolved addresses apart from them, among the active establishments, those with an empty licence status included. Below the threshold the feed refuses, and nothing is lowered.
   - A public release holds no attached records and is not touched by this item.

5. **The size band of the first world.** Two steps are kept apart.
   - *The draw.* The first world draws the size class of a company from the approved first calibration table, in that table's own cells, the pooled `s50_plus` among them (decision 0051 item 2). The draw is synthetic and is labelled so in the backend, with its method.
   - *The band that a company carries.* It is derived from the company's own complete December headcount of attached records, in the four classes of decision 0036 item 4 (SYN-16). It is never copied from the draw. The bands of the release stay their own.
   - This takes the place of decision 0074 item 2 for the first world only, because no extract of the owner's company workbook is there and the build opens no further private file.
   - The band says nothing about the real company, and no text says otherwise.
   - The band from the workbook stays due as a separate box of S4-T02, on the terms and the permitted extract of decision 0074 items 1 and 2. It comes with a new world and a new `world_seed`, never by a change to a world that is built.

6. **The financial centre.** Its companies are in the register feed with their own numbers (decision 0064 item 33; decision 0074 item 7). Financial-centre companies retain their own public keys without inferred registration or establishment numbers. Reviewed web activity retains separate lineage and requires reviewed mapping (decision 0074 item 8; decision 0076). Staffing also awaits Q19's coverage decision by S4-T01. The separate missing-activity feed decision must satisfy DAT-21 and DAT-23. Until all of these are there the companies have no staff and are counted under a reason of their own.

7. **Who reads the activity texts.** A company reaches an ISIC section only through the reviewed map of activity texts (decision 0033 item 2; DAT-22). One maker drafts the map. A reader of another maker reads every row, and the decision on each row is kept with its reader and its date. This replaces the owner's own reading in OI-188. A doubtful row stays unmapped. Count each doubtful map row once and keep its decision. Count the companies that it touches separately, and give them neither a section nor staff. A text without a reviewed row gives no section, and its company has no staff and is counted. The first real build waits for the map; until then only invented maps are used. How the map is drafted, from public vocabulary alone, is the subject of proposed [decision 0244](0244-what-the-register-shows-of-a-companys-state-dates-and-nationality.md) item 8.

8. **The nationality shares.** Their source is settled: a cited public figure leads under decision 0040 item 6, with source and year. Compatible Public shares lead, with private calibration supplying missing detail and cross-checking compatible shares. This answers the source part of OI-189. Q17's category mapping is answered by decision 0241 items 3 to 5. No share is written in this record.

9. **What stands of decision 0033.**

| Item of 0033 | Now |
|---|---|
| 1, Q13 | One row is one establishment: stands. One legal entity for each distinct number: replaced by item 3. Q13 retains `SYN-E-`, `SYN-L-` and null `group_id` for real companies. The declared branch field is empty and establishment type establishes no branch link. Rows without a number: item 2 |
| 2, Q14 | The source and primary-map defaults named here stand. Item 7 governs the review. A missing activity never permits an omission from a finished snapshot. Q14 retains null address type and activity code where unpublished, category text then type text, and the reviewed primary activity map. DAT-24 remains unproved on the code-free source |
| 3, Q15 | Stands. Only December-eligible establishments selected by the ASSUMED `emp.dormant_share` draw are dormant and have no spell in any month. Other reasons for having no jobs do not establish dormancy. The SYN-24 strip stays |
| 4, Q17 | The source of the shares: decision 0040 item 6. The mapping of the categories: decision 0241 items 3 to 5 |
| 5, Q19 | The companies enter the feed (decision 0064 item 33). Whether their jobs are covered stays open for S4-T01; until then no staff, as item 6 says |
| 6, Q20 | The provisional `unknown` value settles no coverage question. Confirm Q20 with the custodian in S4-T02 before generating the flag and before S5 |
| 7 and 9 | Not touched here; decision 0241 speaks of them |
| 8 | OI-192 and OI-193 remain pending separate decisions. Interim unread fields do not establish source absence |

## What does not change

Except for the world inputs and the attachment key that this record replaces, decision 0022 stands. Decisions 0023 and 0030 stand, and so does every privacy rule, every minimum and tolerance, and rule 3 of AGENTS.md. No private file is admitted. The register projection, its bundle and the public card stay as they are. The company workbook stays closed to the build of the first world.

## Tests that must exist

| Item | Test, on invented data only | It must fail when |
|---|---|---|
| 1 | The reader takes a checked bundle; a changed byte or another frame refuses | a byte or the frame is not compared |
| 1 | Which register files are opened, tested apart from the bytes and the frame; the separately reviewed activity map is admitted | the reader opens a raw register file or a file that is not in the pin |
| 2 | Each invented company is matched to its independently expected name, key, legal entity and staff, letter for letter, through the whole feed | a key is respelled, folded to upper case, shortened or made from a licence number; two valid keys are exchanged |
| 2 | A finished snapshot that lacks such a row refuses; the test finds each invented row by itself, and the interim report gives counts by reason only | the rows are left out of a finished world without a refusal |
| 3 | Two rows with one number give two legal entities and two employer groups, and no record crosses | the two rows share a legal entity or a group |
| 4 | An empty cell stays empty; the two cases are counted apart, with unequal numbers in the test | a neighbouring cell is taken, or the two counts are added up or exchanged |
| 4 | A protected build with a company without a cell refuses | the company enters an area, gets a place, or passes without a reviewed rule |
| 5 | The four classes come from the complete December staff, with a company whose headcount lies in another class than its draw; the coverage file names the draw and its method | the band is copied from the draw, or a text or a screen calls it a published one |
| 6 | A company of the financial centre is in the register rows, has no job, and is counted under its own reason, apart from the others | it gets a job, or disappears without a count |
| 7 | A reviewed, a doubtful, an unreviewed, a similar and a prefix-only text, each with its outcome for the staff; one doubtful row shared by several companies, with both counts | a likeness, a key word or a prefix gives a section or a job, a doubtful row is counted once for each company, or the reader of a row is of the maker that drafted it |

The public-first selection tests of S4-T11 and the list and withholding tests of S5-T10 are retained.

The refusal of item 4 belongs to S4-T19 and to the tasks that build the area tables (S5-T02) and the company list (S5-T10). A test that puts the employee count of a company without a cell on the list stays pending with OI-166. The others belong to S4-T02.

## Consequences

- The world build needs one public input for its companies and no register setting. ARC-09 becomes narrower, not wider.
- The rows without a usable number enter the world and can have staff.
- A `ROW-` key follows the row key that the register publishes. If a later capture gives the same company a number, its key changes; two worlds are then not compared company by company. Whether the published row key stays the same from month to month was not checked.
- No box of S4-T02 is ticked by this record.

## New lines of TASKS.md

- **S4-T02, one new box:** the band of a company comes from the reviewed extract of the owner's company workbook (decision 0074 items 1 and 2), in a new world with a new `world_seed`; needs the extract from the owner; no condition of the first world.
- **S4-T19, a new task: companies without a registered place.** Its box: one reviewed rule says how a protected release treats a register company with a null cell, reconciles SYN-11 and covers unlocated companies under PRV-113 items 12 and 13, TST-188 and TST-222, the company list and both movement margins, without dropping a count, wage, residence or date constraint; until then every protected build with such a company refuses, and a planted one shows it. Depends on S4-T02. Due before the first protected release. Its rule is a decision record of its own with a security review.

## Open items after this record

- OI-166, for register companies and for every other record: the reviewed rule for a company without a cell, and its workers in the movement margins (S4-T19).
- OI-188: the reviewed map itself is still to be made.
- OI-189 until the check of the groups is built (decision 0241 item 3); Q19 for the coverage of the financial centre's jobs (S4-T01); the separate decision on companies without a published activity, which must satisfy DAT-21 and DAT-23; Q20 before the flag is generated; DAT-24 on the code-free source; OI-192 (establishment nationality) and OI-193 (statuses and licence dates).

## Amended passages

| Place | What it says after this record |
|---|---|
| Document 02, ARC-09 and the step `./eii build-world` | The companies come from the checked register bundle, read-only; the two register settings leave this row |
| Document 03, DAT-02 and DAT-12, and the section on register file projections | The exception of item 2, which holds for the S2 projection alone today |
| Document 03, section 6.1 | The same source; the cell is empty and `address_status` is `unresolved` in the two cases of item 4 |
| Document 05, sections 1 and 6; SYN-16; SYN-21 | The same source and key; the draw and the band of item 5 |
| Document 05, Q13, Q14, Q15 | Q13 and Q15 answered as item 9 says; Q14 for its source questions, while DAT-24 stays unproved on the code-free source |
| Document 05, SYN-17 | Retain a legacy code only where published |
| Document 05, SYN-18 and section 12.3 (work trips) | The rule of item 4 for an employer without a registered cell |
| TASKS.md, S4-T02 | The goal names the bundle in place of the two settings; the new box. S4-T19 is added |
| Passages that speak of the two raw register files as inputs of the world build: decision 0022 item 1; document 02 (ARC-09, the settings and mounts, the open mount question); document 04 (the register's rows); document 05 (sections 1 and 2, the limitations and the assumptions); documents 12, 13 and 14 (the gate evidence and the settings) | For world generation alone, the checked bundle and its pin and frame replace the two raw register inputs in these passages. Separate reader permissions, sandbox proof and all other inputs remain governed by their existing decisions |
| Passages that attach records by `registration_number`: decision 0022 item 2; document 02 (its opening passage, the planes and the crossing list, assumption 14); document 03 (sections 1 and 6.1, DAT-12, DAT-15, DAT-72, DAT-140, the company list and the open questions on attachment); document 04; document 05 (its opening passage, section 1, SYN-73, Q11); document 06 (the crossing table, the list and the attacker's model, Position and scope, PRV-101, PRV-103 and the open question on linkage); document 08; document 12 (the identifier, list and link tests); document 14, slice S4; GLOSSARY.md; TASKS.md S4-T02 | `registration_number` in these attachment and list passages names the exact public card key slot and may hold the commerce row identity of item 2. Never describe a row identity as a registration number. Apply every existing identifier, tokenisation and disclosure restriction to either key |
| OPEN_ITEMS.md | OI-166, OI-186, OI-188 and OI-189 point here; none of them closes |
| Decisions 0033 and 0074 | Not edited; the index of decisions names this record beside them |

## Sources

- The plan of task S4-T02 (job S4L2-T02CARRYPLAN.p1), sections 2, 6 and 9, and the lead's answers to it of 2026-12-25.
- The decision of the observer and the advisor of 2026-12-25, 11:48, on items 2, 5 and 7, its signed addition of 11:53, and lead 1's note of 11:56 that accepts both.
- Decision 0074, items 1, 2, 5 and 6.
- Document 03, "Register file projections"; decisions 0104 and 0147 for the key and the name of a company in the bundle.
- The reader of the bundle and its tests in the change of task S4-T02 that waits for review by the lead; it was read and not changed.
