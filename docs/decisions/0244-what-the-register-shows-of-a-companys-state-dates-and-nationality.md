# Decision 0244: The words, the licence dates and the nationality that the register shows for a company

| | |
|---|---|
| Status | Proposed. It takes effect when lead 1 has accepted it and it merges after an independent read by a maker other than its writer. It ticks no box |
| Date | 2026-12-25 |
| Owner | Lead 1 |
| Decided by | Lead 1's draft of 2026-12-25 on the two statuses and the two licence dates, with one change and items 4, 6 and 8 proposed by lane 2, under AGENTS.md rule 46 |
| Amends | Document 03 section 6.1 (the rows `registration_status`, `licence_status`, `licence_valid_from`, `licence_valid_to` and `establishment_nationality`) and its open question on closed lists; the S4-T02 amendment lines of TASKS.md; OI-188, OI-190, OI-192 and OI-193; decision 0240 item 7 (how the map of activity texts is drafted); the Decision records table of docs/README.md |
| Purpose | Say how the world's register feed takes over what the register publishes about the state, the licence dates and the nationality of a company, so that nothing is guessed and nothing is copied from one field into another |
| Read first | Decisions 0022, 0023 (item 12), 0033 (item 8), 0064 (item 33), 0074 (items 7 and 8), 0240 and 0241 (item 6); document 03 sections 3.2 and 6.1; TASKS.md S4-T02 |

## Why a record

Decision 0033 item 8 left five fields of the register feed unread and waited for a later record. That record was drafted in November and never reached the pack. The contract of the feed allows three words for each status: `active`, `suspended` and `cancelled`. The registers use words of their own.

## Decision

1. **One reviewed table of words.** A published word of `registration_status`, `licence_status` or `establishment_nationality` reaches the feed only through a reviewed row of one table.
   - A row names the field, the register, the public word with its public source, the value, its state and the date of the review. The permitted states are `mapped` (the row gives a contract value) and `no_value` (reviewed, and the contract has no value for this word) for either status, and `mapped` and `unsettled` for the nationality of an establishment.
   - Words are compared after trimming and after folding case and inner spaces. No other likeness counts.
   - A word without a reviewed row stops the build with the name of the field and one closed code. It is never guessed, and the word itself is shown nowhere: not in an error, a log, a report or a file.
   - The committed table contains only independently sourced public vocabulary, prepared without sight of the register files, their projections or the calibration set. No register value reaches a reviewer, a worker or the repository (decisions 0102 item 6 and 0147 item 6). One maker drafts the table, and a reader of another maker reviews every row. Until that review the table holds its header alone, and the real build refuses at its first word.

2. **The two statuses.** The three contract values stay, and no contract changes. A word reviewed as `no_value` leaves the field empty, and the companies are counted by field and register in the coverage file. The register's own words stay on the company's public card, where they already stand.
   - An empty `licence_status` counts as active in DAT-24, as today. A company whose licence word has no contract value therefore stays in the base of DAT-24. The coverage file names how many such companies the base holds, apart from the companies for which the register shows no licence status.

3. **Lapsed is not closed.** A registration that was not renewed at the date of the capture is no closure. No figure counts it as one, and no closing month is read from it. The bundle holds no cancellation date (document 03, "Register file projections"), so the feed gives none.

4. **The two licence dates** are the register's own licence dates and nothing else: the issue date gives `licence_valid_from`, and the expiry date gives `licence_valid_to`. They are taken as published, also when the expiry lies before the issue or in the past, and they move no other field and no company.
   - The commerce register's declared shape requires both dates. A row without one is refused before the world build. Should a later shape allow an empty one, an empty first date means "not recorded" and an empty second date "open-ended", as section 6.1 says.
   - The financial centre's register publishes no licence date. Both fields are empty for its companies, and that means "not published", never "open-ended". The coverage file says so for that register, with the number of its companies.

5. **Nothing is copied across.** The status and the dates of a registration never stand in for those of a licence, nor the other way round. No generator of staff, pay, homes or movement reads a status or a licence date. The registration date keeps the use that SYN-72 gives it.

6. **The nationality of an establishment** (OI-192) is the word in the field `establishment_nationality` of the bundle and no other column.
   - A `mapped` row gives a value of the validated list of worker groups of decision 0241 item 6, because the feed is checked against that one list (DAT-141). This record adds no value to it.
   - A word that fits no value of the list exactly is `unsettled`: the field stays empty, the company is counted, and the month is not finished. It is never put into the nearest group.
   - The financial centre's register publishes no nationality. The field is empty for its companies, which is the reading "null when the register shows none".
   - It stays an attribute of the company. It says nothing about its workers, and it enters no draw.

7. **A company without a published activity** (OI-190) stays open. It gets no invented text and no substitute. Such a company is left out of an interim month and counted by register, and an interim month is never called finished (decision 0240 items 6 and 9). The financial centre's register publishes no activity for any company. No month that holds its companies can therefore be finished before the separate decision that decision 0240 asks for.

8. **The map of the activity texts is made in the same way.** Decision 0240 item 7 lets a reader of another maker read every row of that map. The map therefore also contains only independently sourced public vocabulary, prepared without sight of the register files, their projections or the calibration set, and each row names its public source. The rest of that item stays: a text without a reviewed row gives no section, and its company has no staff and is counted. The text itself is shown nowhere, as in item 1.

## What does not change

Every check of the feed, DAT-21 to DAT-24 with their thresholds, DAT-141 and DAT-169, the three contract values, the pinned public card and its words. The feed fields `licence_valid_from` and `licence_valid_to` retain their NEVER crossing class. The independently published `licence_issue_date` and `licence_expiry_date` remain on the Public card. The crossing class of every other field stays as it is. No private file is admitted, and no word of a register is written in this record.

## Consequences

- OI-193 is answered by items 1 to 5. The reading of OI-192 is answered by item 6. Both stay open until the reviewed table is there.
- The month of the register feed is built and tested on invented words. The real build needs the table, and nothing in the code has to change for it.
- A table from public vocabulary may miss a word that a register uses. The build then refuses, and says only for which field. More public vocabulary is the only remedy that this record gives; looking the word up in the register for a reviewer is none.
- If the base of DAT-24 rests on many companies whose licence word has no contract value, the coverage file shows it, and a later record may add a value to the contract.

## Tests that a build must bring

| Item | Test | It fails when |
|---|---|---|
| 1 | For each field, on its own: a near-miss of a reviewed word, every state that the field permits and every state that it forbids; `unsettled` for each status; `no_value` for the nationality of the establishment; and an empty registration status, which must stay empty | the near-miss passes or is mapped by likeness, or a state that the field does not permit is accepted |
| 1 | One invented word with different mapped licence values in the two registers | the row of one register is used for the other |
| 1 | A build that is valid but for one invented register word without a reviewed row | the build goes on, the refusal does not name the field and its closed code, or the word appears in an output for a reviewer, a log, an error or a committed table |
| 8 | A second build that is valid but for one invented activity text without a reviewed row | the company is not counted, it gets a section or staff, or the text appears in one of those outputs |
| 2 | At the level of the feed: one group of companies with an empty licence status and one with a `no_value` word, with unequal counts, and the denominator of DAT-24 stated by the test itself | the two counts are mixed, or either group leaves that denominator |
| 3 | A lapsed registration | it is counted as a closure, or a closing month appears |
| 4 | An expiry before the issue, and an expiry in the past | the date is changed, or the company leaves the month |
| 4 | Companies of the financial centre, without licence dates | the coverage calls them open-ended |
| 5 | Registration dates set far from the licence dates | one stands in the field of the other |
| 6 | A mapped, an unsettled and an unpublished nationality, in unequal numbers | the counts are mixed, or an unsettled word gets a group |
| 6 | An otherwise complete invented month with one unsettled nationality | the month is called finished |
| 7 | A company of each register without an activity | it gets a text, or the month is called finished |

## Open items

- The reviewed table itself (OI-192, OI-193) and the reviewed map of activity texts (OI-188) remain due. The sandboxed world build compares the register's words with them and refuses an unknown word without disclosing it to a reviewer, a worker or the repository.
- The separate decision on companies without a published activity (OI-190; decision 0240 item 6), which must satisfy DAT-21 and DAT-23.

## Amended passages

- **Document 03 section 6.1:** the rows `registration_status` and `licence_status` point to items 1 and 2, the two licence dates to item 4 and `establishment_nationality` to item 6.
- **Document 03, the open question on the closed lists:** the mapping of `establishment_nationality` follows item 6.
- **TASKS.md S4-T02:** one amendment line that names this record. No box is added or ticked.
- **OPEN_ITEMS.md:** OI-188, OI-190, OI-192 and OI-193 point here. None of them closes.
- **Decision 0240 item 7:** one pointer to item 8.
- **docs/README.md:** this record in the Decision records table. Decision 0033 is not edited.

## Sources

- Lead 1's draft of 2026-12-25 on the register's two statuses and two licence dates, relayed with the order to have it read.
- Document 03 sections 3.2 and 6.1 and "Register file projections"; decisions 0022, 0023, 0033, 0064, 0074, 0102, 0147, 0240 and 0241.
