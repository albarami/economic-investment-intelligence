# 0241: What the world build may read of the owner's calibration set

| | |
|---|---|
| Status | Accepted, 2026-12-25. The owner agreed to the reading at 11:58 and handed the confirmation of the groups to the observer and the advisor of the build at 12:00 ("The owner's answers"). The fifth text was approved by another maker; the sentences on the confirmation were changed after that and have a read of their own. Items 2, 3, 4 and 8 were amended later on the same day by the observer and the advisor of the build ("The later decisions on the check"), before any real input; those sentences have a read of their own too. No real file is opened, named or bound before this record is on main, the pieces that it needs are approved and the signing key is made and kept as item 8 says. Until then every piece is built on invented stand-ins |
| Date | 2026-12-25 |
| Owner | albarami |
| Amends | Proposed decision 0033 items 4, 7 and 9; decision 0051 item 7, only as to where private digests are held; Q11 and Q17 of document 05; the passages under "Amended places" |
| Builds on | Decision 0022 item 2; decision 0036 item 6; decision 0040 items 5 and 6 |
| Does not amend | Any privacy rule, gate, minimum or tolerance; rule 13; the release profile; decision 0037 |
| Purpose | Build the first world without admitting any further private file |

## Context

- Decision 0036 item 6 lets the world build read the first calibration table and the further tables, among them the nationality-group mix. It keeps the declared-format safeguards and leaves the sandbox roles open. Proposed decision 0033 item 7 places the format declaration beside the table.
- The further reader requires declared specifications, and production obtains them exclusively from the single adjacent declaration covered by decision 0036's retained safeguards. The library today also accepts a specification built in code. So today's code does not prove that a specification came from the file beside the tables. Items 2 and 7 require that.
- The earlier design also asked for a separate file with the list of nationality groups. That file is not needed. The mix has a column of kind `category`. If its entries are confirmed (item 3), they are the list.
- No real file was opened for this record. It rests on the code, its tests, the accepted records and the invented stand-ins.

## The owner's answers

- **2026-12-25, 11:58, on the reading.** The question: "Do you agree that the build may read that one description file on these terms? A plain yes or no is enough. Nothing is waiting for it today; it is needed before the first build with your real tables." The answer: "i agree".
  - The terms above the question were these. Only the closed, sandboxed build that lead 1 starts may read the file. No person, agent or outside tool sees it. None of its values is described or shown. No other file or folder is opened.
- **2026-12-25, 12:00, on the step that confirms the nationality groups.** The answer: "no you and the advisor have the authority if its arabic we already created an agent for the arabic work". It is addressed to the observer of the build. It says nothing on who may see the file, so the terms of 11:58 stay as they are.

## The later decisions on the check

The observer (12:38) and the advisor (12:47) of the build decided four points on 2026-12-25. No real file was read for them.

- **The tolerance** of the sums is two percent, in both directions and for every activity (item 3). A wider bound for missing small cells was considered on one condition: no invented table with a slipped total or subtotal may pass with it. In a test with invented numbers some did, in small activities. So two percent alone stays, as the two had agreed for that case.
- **One public rest**, "other nationalities", is allowed on narrow terms (items 3 and 4).
- **The signing key** stays with the closed custodian role. Only its public part leaves (item 8).
- **The form of the declaration** is looked at first by the closed build. The owner is asked for something only when the code of the build says that it is missing (item 2).

No tolerance is changed after a refusal of a real build.

## Decision

1. **One set, no new file.** The calibration set is the first table (`companies.csv` and `workforce.csv`), the one declaration beside it, and the further tables that the declaration names for the closed roles `nationality_mix`, `gender_mix` and `salary_spread`.
   - No additional private file is admitted. The companies must come from the checked register bundle (decision 0102). Other inputs stay as their own accepted records admit them.
   - One setting names the folder of the set: `EII_CALIBRATION_TABLE`, which the code already has. Only the launcher may read it.
   - `EII_NATIONALITY_GROUPS_FILE`, `EII_CALIBRATION_FORMAT` and every reader of them must be removed. The separate calibration command, which reads the set outside the sandbox and prints digests, must be removed too.
2. **The declaration.** It is one file with the fixed name `declared_format.json`, the name the stand-in has today.
   - It holds `min_companies`, `min_employees` and `salary_rounding_unit`, and `further_tables`. An entry of `further_tables` holds `role`, `file`, `columns`, `sha256`, `period` and `population`. No other field is allowed, and none of them is a confirmation of the groups (item 3).
   - In production every entry must state its `sha256`. The build must refuse a table with other bytes with `digest`.
   - An unknown field, a field written twice at any depth, or two roles that name one file must refuse with `declared_format_shape`. An entry without `sha256` must refuse with the new code `missing_sha256`. Today the reader does not see a field written twice, and it turns its own shape refusal into `missing_declared_format`. Both must change.
   - A step of the build must take the declaration once, as one unchanging sequence of bytes. The parsed form and the digest must come from that same sequence.
   - The first sandboxed step (item 7) looks at this form before any table is opened, and answers with one closed code. `missing_declared_format` means that the file with the fixed name is absent, `missing_sha256` that an entry states no digest, and `missing_metadata` that an entry states no `period` or no `population`. Only these three codes permit a question to the owner. For `missing_metadata`, the owner is asked to complete only whichever of `period` and `population` is absent, without sending any value. Nobody else opens the file to look.
3. **Who confirms the groups, and how.** The observer and the advisor of the build confirm them, by the owner's answer of 12:00. They do it through tested code in the second sandboxed step (item 7), before any draw. They see no category, code or value, and neither does anybody else.
   - The code compares each category of the mix with one closed word list in the repository. The list holds public words only and is written without any sight of the set: for each group a code in the form of item 4, with its public name in English and in Arabic. The comparison with the code is exact. A likeness never counts.
   - The list holds no total and no subtotal. It holds at most one rest, the entry `other_nationalities`, which stands for the people of no other category of the mix. This entry is never marked as Qatari and overlaps no other entry, and the mix may hold it at most once for one activity. Every other rest refuses with `unmapped_category`. The entry counts only when the sums below agree. The list names the pairs of groups that overlap, and it marks one group as Qatari.
   - The build must refuse with `unmapped_category`, before any draw and without showing a value, when a category is not in the list, when two categories overlap, or when the mix does not hold the Qatari group. A category that stands twice for one activity refuses with `one_row_per_cell`.
   - The categories of an activity must add up to its whole, which is the employee count of the same activity in the first table. The tolerance is two percent of that whole, in both directions, and it is fixed here before the run (SYN-91). A build that receives no tolerance refuses with `MISSING_TOLERANCE`, and a sum outside it refuses with `FIT_OUT_OF_TOLERANCE`. A sum exactly at the limit passes. The first table may lack small cells, because the declaration states a minimum; that widens nothing.
   - The code takes the `period` and the `population` only as the declaration states them. It guesses neither, and it changes no file of the set.
   - The result is part of the signed input record of item 8, bound to the digests of the declaration, of the mix and of the word list. Outside the sandbox the check shows only that it passed, or one closed code.
   - An Arabic expert of a maker other than the author reads the Arabic names of the word list. This reader never receives a file of the set.
   - The `nationality_mix` table admits only one `activity`, one `category` and one employee-count column of kind `whole`, with at most one `period` column matching the declared period. Any additional dimension, `size` among them, must refuse with `unmapped_category` before any aggregation or draw: today the reader accepts it and the selector drops it and adds the rows, so a total and its parts could both count. A repeated activity and category in that period refuses with `one_row_per_cell`. A missing or different period or population keeps its present code: `missing_metadata`, `mismatched_period` or `mismatched_population`.
4. **The worker codes.** Only when that check passes may the build use the distinct category codes of the mix as its fixed list of worker groups, each code standing for itself. All codes but the one that the word list marks as Qatari then count as non-Qatari. Nothing but the exact comparison of item 3 decides this.
   - The list is taken once, before any draw, and cannot change during the build.
   - The entry `other_nationalities` of item 3 is a worker code like the others and counts as non-Qatari. The mix may not use `other` or `international_visitors` as a category. The production build must also refuse a stand-in code, which begins with `invented_`. Both refuse with `unmapped_category`.
   - A code must have the form that the reader asks for today: small plain letters, digits and underscores, beginning with a letter. A blank, a capital letter, a space or an Arabic letter keeps the present refusal `codes`. The same code under different activities is correct.
   - The selector today only notes a gap in the mix. For a draw that needs the groups, the build must stop with the code of that gap.
5. **The shares.** A compatible cited Public figure leads the Qatari share it publishes, with source and year. The mix supplies only the missing detail within the non-Qatari part and cross-checks the overlapping share.
   - For each compatible activity the build must use the cited Public employee share. It must divide the rest by the proportions that the mix gives the non-Qatari codes in that activity. Every existing cross-check and tolerance stays.
   - Compatible means the same population, period and measure (decision 0040 item 5). Pay is never used as a number of employees, and a national share never stands in for an activity.
   - A required Public target that is missing or incompatible refuses with `missing_calibration`, and so does an activity for which the mix gives no detail of its own. A fault of the mix itself keeps the codes of items 2 to 4. No assumed share, invented subdivision, record join or new attribute is allowed.
   - Today the selector does not support this Public table, and the December stock draws from one national set of assumed weights. A later piece must replace both.
6. **Who needs the list of groups, and who does not.** No consumer reads an environment setting for membership.
   - Every check that requires the worker groups must receive the same validated, unchangeable list, bound to this build, or refuse with `NATIONALITY_LIST_ABSENT`. The check of the employment feed always requires it. A worker code outside the list refuses with `NATIONALITY_NOT_IN_LIST`.
   - A Public-only release, and every check that does not use the worker groups, needs no list and must pass without one.
   - Establishment nationality keeps its own reviewed mapping, which is still open (OI-192) and is not decided here. Until then a filled establishment nationality keeps its present checks and refusals, and an empty one needs no list. Public source categories keep their own words. Movement keeps the additional values of DAT-169, and the permitted pooling keeps its own rules.
   - The build must write the list once into its vault, and the signed input record (item 8) must hold the digest of that list and the identity of the build. Later custodian steps must check both before use and never open the calibration set again. A list that fails this check refuses with `NATIONALITY_LIST_INVALID`.
7. **How the set enters the sandbox.** All mounts are fixed when a sandbox starts, and the names of the further tables are known only from the declaration. So one world build must have two sandboxed steps, in this order:
   1. *Before any private file is opened*, the launcher admits only the production world build, its one setting and a fixed read-only list of roles. Code can check the operation. That only the lead starts it is a rule, as for the other lead-only commands.
   2. The launcher opens the declaration as a path descriptor, which gives no access to the content. On that descriptor it checks the identity, the kind, the links and the aliases. Only then may it bind the declaration.
   3. The first sandboxed step receives the declaration and no other member of the set. It validates the bytes. It returns only the roles, the file names and the digest of the declaration, through one private channel to the launcher. That channel is no argument, environment value, file, log or screen output.
   4. The launcher refuses an unlisted role or name, and a writable mode, before it opens the file concerned. It then opens the first table and each named table once, under the same folder, and makes the checks of step 2 on each descriptor. An absent required member refuses with `WORLD_INPUT_MEMBER`. If `gender_mix` is undeclared or its otherwise valid declared file is genuinely absent, the launcher passes no gender descriptor, employment gender stays null, coverage reports "not drawn" and the `NOT_DRAWN` fit gap stays (decision 0037 item 1). Other access failures, invalid present members, a missing confirmation for a draw and digest disagreements still refuse.
   5. The second sandboxed step builds the world. It receives the verified descriptors, read-only, at one fixed place per role. The launcher hands it the digest from the first step through the same kind of private channel. If the declaration's bytes no longer match, it refuses with `digest`.
   - The launcher must close a descriptor when it refuses it. No folder of the set is mounted. No probe and no release profile gains access.
   - New closed codes before the file is opened: `WORLD_INPUT_OPERATION`, `WORLD_INPUT_SETTING`, `WORLD_INPUT_MEMBER` (role or name) and `WORLD_INPUT_MODE`. New closed codes on the open descriptor: `WORLD_INPUT_KIND`, `WORLD_INPUT_LINK` (a link, or a file with several names) and `WORLD_INPUT_ALIAS` (another place or identity than the admitted one).
   - Until these roles are built and proved, the build keeps its present refusal `WORLD_MOUNT_ROLES_OI185`.
8. **Digests.** The raw digests of the declaration and of every member may stand only in the signed input record of SYN-03, in the vault. This includes the digests inside the gender metadata of the December file.
   - The December reader and the pay step must read them there. Both readers, their metadata contract and their tests change together, every integrity check stays, and the finished December stock is not changed by the pay step.
   - The first table has no declared digest to compare with; its digests are recorded there.
   - No signing key exists yet. The closed custodian role holds it: the key is made and stays inside the custodian plane, and only its public part leaves. The custodian role designs this on invented files, with a privacy read of its own; nobody moves or shows a credential. The first real build waits for that. Two builds are compared inside the custodian plane, and only "equal" or "not equal" is reported.
9. **Gender and pay keep their own confirmations.** Whenever gender is drawn, the same confirmed gender declaration must pass through December and the pay step. Today the pay step does not pass it. A missing confirmation for drawn gender refuses with `GENDER_DECLARATION_REQUIRED`. When a required pay mapping is unconfirmed, the build must stop with the selector's `unconfirmed_mapping` gap code; today the selector only notes that gap. This record gives neither confirmation a form and admits no file for it.
10. **What never leaves.** No code, label, count, setting value or outside path of the real set may enter the repository, a fixture, a brief, a prompt, a log, an error, an argument, a child environment or a text of the release. An error names the setting and a closed code, nothing else. A group code may appear in a released table only as document 06 already allows. No agent, test, gate or hosted check reads the real set, and the lead does not open it in a shell.
11. **Rule 3.** With this record the following words stand in rule 3 of `AGENTS.md` and `CLAUDE.md`, in the same change, directly after the words that name the calibration tables: "and only their single adjacent format declaration, limited to the fields of decision 0241 item 2 for those tables, bound read-only exclusively to the lead-launched sandboxed world build on the same terms, with no value described and no other file, directory or reader admitted". They cover one description file and no more. Every other exception of rule 3, and rule 13, stays as it is.

## Amended places

These passages change with this record. Each gets a short pointer to it, and where the two differ this record counts. A passage in a file that is not on main yet, in the world code, its manifest or the feed contracts, changes with the piece that brings it. No gate in them is dropped. "The set" is the calibration set of item 1. What they say of the register files is not changed here.

| Document | Anchor | What changes |
|---|---|---|
| 01 | BRF-37 | "The calibration table" becomes the set, read only inside the sandboxed world build |
| 02 | Section 1.3, step `./eii build-world`; section 2, row "World generators"; section 3.1, the paragraph on files outside the repository; ARC-09 | The inputs name the set with its declaration, mounted read-only member by member (item 7) |
| 02 | Section 3.4, the closing paragraph on deleting files | Beside synthetic data the vault holds the signed input record and the list of groups (items 6 and 8) |
| 02; 05 | ARC-46; SYN-64 and SYN-65 | "The same inputs" includes every member of the set; digests are compared only inside the custodian plane |
| 02 | ARC-97 | `EII_CALIBRATION_TABLE` is named as a setting of the world build's launcher only; the product never reads it |
| 03 | Section 6.2, `nationality_group` and the text below the table; the open entries on the closed lists and on the name `other` | The worker list comes from the confirmed mix and is not committed in `contracts/`; `other` is checked by item 4 |
| 03 | DAT-169 | Its worker group names are the list of item 6; its additional values stay |
| 05 | "In brief"; section 2, rule zero, SYN-01 and the assumption below the table; assumption 1 | The set is named with its declaration, and the build has the two steps of item 7 |
| 05 | SYN-02; section 3, first paragraph; SYN-06 | The checks of the declaration are checks on an input and not generator parameters; the private list of groups goes; a proportion from the mix is a private input, not a manifest entry |
| 05 | SYN-03; SYN-04 | The record also holds the digests of item 8 and shows fixed places instead of outside paths, as the trace summary does |
| 05 | "Semantic mounts confirmed on the build machine" | The roles of item 7 are added after their proof |
| 05 | Section 17, the paragraph on deleting files; SYN-91 and the closing paragraph of its section | The vault as above; the tolerance of item 3 is named; a group code may leave only under item 10 |
| 05 | Q11; Q17 | Q11 is answered for the set, Q17 by items 3 to 5 |
| 12 | TST-61; the slice S4 row of section 5 | The probe also covers the set, and the proof names the set and its bind list without outside paths. This stands at ARC-11 of document 02 and in the tests below. TST-61 and the row keep their words, because a stored control holds them |
| 14; TASKS.md | Slice S4, the sandbox proof and the open question on Q11; S4-T02, goal; the slice S4 gate | The set is named with its declaration; the open question points here |
| 02 | Section 8, the paragraph on variables of build and evaluation tooling; the open question on how ARC-09 and ARC-10 mount the inputs | The launcher setting is named; the calibration roles belong to the world build only. The question stays open for the register files and for the mount proof |
| 05 | Section 1, the input diagram; section 3.1, the starting table; "Calibration realism and source substitution"; "Public-first calibration" | They follow items 1 to 7; source availability and the mount proof stay open |
| `custodian/src/eii_custodian/worldgen/wages/README.md` | The explicit input contract of the pay reader | It includes the check of the signed record and the confirmed gender declaration whenever gender is drawn |
| Decision 0143 | Context, the calibration tables as protected material | Read as including the adjacent declaration; its text is not edited |
| 17; GLOSSARY.md | "In brief" and DHA-01; "Calibration table" | One table becomes the set |
| `contracts/` | `README.md`, "Status"; `SEMANTICS.md` of the register, employment and mobility contracts | The sentence on the environment setting goes; item 6 stands in its place |
| Employment `README.md`; `calibration_manifest.yaml` | The paragraphs on inputs, the table command, lineage and gender; `emp.input_nationality_groups` | The setting, its key and the command go; digests follow item 8 |
| Decisions 0033 and 0051 | 0033 items 4, 7 and 9 and "What does not change"; 0051 item 7 | Item 4 gives way to items 3 to 6, items 7 and 9 to items 2 and 7; 0051 only as in item 8 |
| OPEN_ITEMS.md | OI-185; OI-189 | Both point here; OI-185 closes only with the sandbox proof |
| `AGENTS.md`, `CLAUDE.md` | Rule 3 | Item 11 |

## Tests required before real use

Only invented stand-ins are used. Each case below is one fault with its own test; every other input stays valid. Each refusal names its test file and outward code. Each leak test names its test file and the observation that must make it fail. Each plant must turn its test red at the intended assertion, and the restored code must turn it green. A plant on the meaning of the data (from `codes` down) carries a new, correct invented digest, so that `digest` cannot answer first.

| Refused | The one fault, each case alone | Test file | Exact answer |
|---|---|---|---|
| Before the source is opened | Another operation, a probe or the release profile asks for the set | `scripts/tests/test_sandbox_policy.py` | `WORLD_INPUT_OPERATION` |
| Before the source is opened | The setting is absent, or it is not the authorised one | the same | `WORLD_INPUT_SETTING` |
| Before the source is opened | A role or a file name that the declaration does not hold; a declared required `salary_spread` file that is absent | the same | `WORLD_INPUT_MEMBER` |
| Before the source is opened | A writable mode | the same | `WORLD_INPUT_MODE` |
| When the declaration is opened | The launcher finds no `declared_format.json` | `scripts/tests/test_sandbox_mounts.py` | `missing_declared_format` |
| On the open descriptor, before content | A folder in place of a file | the same | `WORLD_INPUT_KIND` |
| On the open descriptor, before content | A symbolic link; a file with a second name | the same | `WORLD_INPUT_LINK` |
| On the open descriptor, before content | A file whose real place or identity is not the admitted one | the same | `WORLD_INPUT_ALIAS` |
| On content | The declaration changes between the two steps | the same | `digest` |
| On content | An entry without `sha256` | `custodian/tests/test_calibration_further.py` | `missing_sha256` |
| On content | An entry without `period`; an entry without `population` | the same | `missing_metadata`, each |
| On content | An unknown field; a field written twice, at each depth; two roles with one file | `custodian/tests/test_calibration_further.py` | `declared_format_shape` |
| On content | `extra_group` in one more valid cell, with the old digest | `custodian/tests/test_calibration_review.py` | `digest` |
| On content | A blank code; a capital letter; a space; an Arabic code | the same | `codes` |
| On content | A category that the word list does not hold; a planted total; a planted subtotal; a rest other than `other_nationalities`; two groups that overlap; no Qatari group; two category columns; an additional `size` dimension that holds both an aggregate and a constituent size, with a correct invented digest and otherwise confirmed leaf categories; `other`; `international_visitors`; an `invented_` code in production | `custodian/tests/test_calibration_selection.py` | `unmapped_category` |
| On content | A word list that marks two groups as Qatari, or none; that marks `other_nationalities` as Qatari; that gives it an overlap; that holds a second rest | the same | the list itself refuses with `unmapped_category` |
| On content | `other_nationalities` twice in one activity | the same | `one_row_per_cell` |
| On content | The categories of one activity lie below its whole by more than two percent; above it by more than two percent; above it by more than two percent because small cells are missing in the first table; no tolerance is handed over | the same | `FIT_OUT_OF_TOLERANCE`; `FIT_OUT_OF_TOLERANCE`; `FIT_OUT_OF_TOLERANCE`; `MISSING_TOLERANCE` |
| On content | A slipped total, and a slipped subtotal that takes the sum past two percent, each under a code of the word list so that only the sum can find it: in a large activity and in the smallest one, with and without missing cells | the same | `FIT_OUT_OF_TOLERANCE` |
| On content | The required Public employee share is absent; it is of another population | the same | `missing_calibration` |
| At a consumer | A worker code outside the list; no list for employment; a list of another build | `custodian/tests/conformance/test_nationality_list.py` | `NATIONALITY_NOT_IN_LIST`; `NATIONALITY_LIST_ABSENT`; `NATIONALITY_LIST_INVALID` |
| At a consumer | Pay reads a stock with drawn gender, without its declaration | `custodian/tests/test_worldgen_wages.py` | `GENDER_DECLARATION_REQUIRED` |
| Leak test | The inherited folder setting names an invented directory with sentinel members, and the retired file settings name invented sentinel files; setting lookups, path inspections and opens are observed in each consumer and probe | `custodian/tests/conformance/test_nationality_list.py`; `scripts/tests/test_sandbox_sentinel.py` | red on any private-setting lookup or source inspection outside the authorised launcher, and on any unauthorised open of a member |
| Leak test | A raw digest in a second file of the vault; a name, label, setting, path, count or value on a surface that item 10 forbids | `custodian/tests/test_worldgen_register.py` | red; the scan covers all generated files, the vault too |

These must pass: a sum exactly at two percent on each side; a mix with `other_nationalities` once in an activity whose sum agrees (both in `custodian/tests/test_calibration_selection.py`); a Public-only release without a list (`custodian/tests/conformance/test_public_only_tables.py`); one code under several activities; a verified member that can be read, cannot be written (`EROFS`) and shows no neighbour file; no descriptor left open after a refusal; an undeclared gender mix, and a validly declared but absent gender file, each yielding null employment gender, "not drawn" coverage and the `NOT_DRAWN` fit gap (`custodian/tests/test_calibration_further.py`). A malformed present gender file still refuses. In `custodian/tests/test_calibration_further.py`, a present gender file with invalid UTF-8 and a matching invented digest must refuse with `readable`.

## Consequences

- The two percent are a choice, taken before any real input and derived from no data. An honest table can refuse where small cells are missing in a small activity, and one refusal stops the build. The answer is then a new decision on the rule, and never a limit moved until the table passes.
- A slipped subtotal so small that the sum stays within two percent is inside the tolerance. Only the word list can find it.
- Before real use the complete declared shape, the required metadata, the compatible mappings and the digests must be verified. The owner may have to add `sha256`, `period` and `population` to the declaration, and give it its fixed name. Without them the first real build refuses, and its code identifies the missing file, digest or metadata (item 2). Nobody opened the file to see what it holds.
- The Arabic and English names in the word list are public words. They are no value of the set and come from no file of it. The page's words for the groups go through the review of Arabic text.
- A separate list could catch a wrong code in a mix that carries the right digest. Here the digest, the form of the codes, the closed word list and the sum of each activity take its place. One limit stays: a code of the word list that stands for something else in the owner's table can pass when the sums and the overlapping share remain within tolerance. A category outside the form of the codes refuses with `codes`. A category in that form that the word list does not hold refuses with `unmapped_category`. What to do then is a decision of its own.
- The sandbox roles, the table reader and the full run may be built and proved on stand-ins now. The first real build waits for those pieces, for the check of item 3 with its word list, and for the signing of item 8.
