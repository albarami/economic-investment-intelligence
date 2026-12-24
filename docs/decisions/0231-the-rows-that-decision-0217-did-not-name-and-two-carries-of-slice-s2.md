# Decision 0231: The rows that decision 0217 did not name, and two carries of slice S2 past the gate of slice S3

| | |
|---|---|
| Status | Ordered by lead 1 on 2026-12-24 (his notes of 13:01, 13:06, 13:12, 13:13, 13:32, 13:44, 13:48 and 14:26). It takes effect when this record merges with the advisor's signature after an independent read by a maker other than its writer. It ticks no box and approves neither the gate nor a release |
| Date | 2026-12-24 |
| Owner | Lead 1, who is accountable for every row |
| Amends | For slice S3 only: TASKS.md S3-T11 (one line, and its routing, no-deferral and closure-counting clauses for these rows); document 12 TST-165, TST-168 and TST-280 for the rows and carries of this record only, as decision 0217 did for its own; TASKS.md S2-T04 (one carry line, under [decision 0113](0113-activity-spine-sign-off-in-the-background-lane.md) item 4); for item 4 only, the words on the S3 gate in [decision 0098](0098-s2-sources-follow-their-first-field-reader.md) (its accident row and its items 4 and 6), in TST-280, in the completion accounting of document 14 and in the lane accounting of slice S2, S2-T28 and S2-T29 in TASKS.md; [decision 0064](0064-the-narrowing-rows-decided.md) item 31, the slice of two features; TASKS.md S6-T03, S6-T08, S7-T01, S7-T08, S7-T10, S7-T12, S8-T03 and S10-T03 by one line each; [document 14](../14_IMPLEMENTATION_PLAN.md), **ENHANCEMENT BACKLOG**, by the section **S3-T11 rows placed by decision 0231**; [OPEN_ITEMS.md](../../OPEN_ITEMS.md); the [decision index](../README.md) by one row |
| Does not amend | The NEEDED line of any row; the words or the mark of any box; the gate statement; decision 0217 for the rows that it names; the criteria, the audit and the refetch of the activity spine; the bound, the plan and the refusals of the accident source; rule 39; any code, test, limit or pin; AGENTS.md and CLAUDE.md |
| Purpose | Name every open row of slice S3 that the ledger still held without a place, and place two obligations of slice S2 that were due before this gate |
| Read first | Decision 0217; decision 0113 item 4; document 12 TST-168 |

## Context

TST-168 passes no gate over an open row that no decision record names. Decision 0217 counted 203 rows. A second count on 2026-12-24, on commit `6590e5154494`, found 21 more rows of slice S3 in the ledger that it does not name, beside OI-203, and four that were raised after it (OI-541, OI-542, OI-544 and OI-545). Five older rows (OI-161, OI-320, OI-321, OI-322 and OI-349), three rows of 2026-12-24 that enter the ledger with this record (OI-543, OI-546 and OI-549) and the two items of [decision 0229](0229-the-points-of-the-closing-design-audit-accepted-for-the-first-live-release.md) (OI-547 and OI-548) join them. Two boxes of S2-T04, and the accident data of S2-T29 and S2-T28, were due before this gate and need a record of their own.

The basis is the owner's order of 2026-12-22 (rulings L-7233 and L-7234 item 4): five failures stop the first live release, and the other open work goes on after it.

## Decision

1. **Closed: 14 rows.** For 12 the work was done and only the closing line was missing. OI-161 closes by the second choice that its own entry offers, and OI-320 because decision 0207 replaced what it asked for. Each has its line, with its proof, under its entry in OPEN_ITEMS.md.

   | Row | What is settled |
   |---|---|
   | OI-161 | Two alerts on a development-only package stay open on the code host, with their reason |
   | OI-237 | The rank refusal and the templates, settled in S3-T09 box 5 |
   | OI-238 | The scope outside an area, settled in the same box |
   | OI-239 | Evidence that is still to test, settled in the same box |
   | OI-241 | The place of the brief check is recorded |
   | OI-246 | The two-stage reading of the catalogue is recorded |
   | OI-247 | Each later family has its owner in S6-T04 or S8-T03 |
   | OI-249 | The application archive loads its own catalogue |
   | OI-252 | The hosted proof of pull request 63 is recorded |
   | OI-253 | The dependent joins are done |
   | OI-254 | Too little space is refused by name before a copy |
   | OI-320 | The opening binds no electricity figure any more |
   | OI-322 | Both stores ran every Public query, the reviews that it names are found, and the joined audit was held |
   | OI-386 | The start race of a test child is repaired and proved on a fresh seed |

2. **Moved, open: 20 rows.** Owner: lead 1. What each needs stands in its NEEDED line; only its time changes.

   | Row | Where it goes, and why the first release can go before it |
   |---|---|
   | OI-236 | To S8-T03. Slice S3 makes no model call: code fills every slot of the brief from a tool's answer, so a visitor meets no unresolved metric, subject or breakdown. |
   | OI-240 | To S8-T03, before a model may direct the stage. In slice S3 every point the map flies to is set by code or by the visitor. |
   | OI-242 | To S8-T03, before a suppressed fact can fill a slot. The first release is Public only and holds no suppressed value; until then the stricter refusal stands. |
   | OI-243 | To S6-T04, which adds the family `series_forecast`. Slice S3 shows no forecast. |
   | OI-244 | To S8-T03 and its build-time scan. The numeral lexicons are built (S3-T09; decision 0064 item 43); left are clock-face signs and number words of other scripts. No model writes text in slice S3. |
   | OI-245 | To S8-T03. No model names an hour, a day or a month in slice S3, and the clock of the page moves no figure. |
   | OI-248 | To S8-T03; AI-38 and AI-43 join its Requirements line, because no task names them today. The status words of slice S3 are closed templates already. |
   | OI-251 | To the next change of a package manifest, at the latest with OI-127 (decision 0217, table B). OI-127 speaks of PyYAML alone. PyYAML is declared in the product; the other direct imports remain under review. The application archive holds no custodian code. |
   | OI-312 | To the tasks that build each part: S6-T03, S6-T08, S7-T01, S7-T08, S7-T10, S7-T12 and S10-T03, each with its own box in TASKS.md (item 5). None of these parts is on the page of the first release or announced there. |
   | OI-321 | With S3-T27 box 3 (decision 0217, table D): the first release whose map files are proved on the staged page, at the latest the first review after the go-live. Left is the record of the served map and font files: names, hashes, types and release. |
   | OI-349 | To the next change of `web/tests/audit/answer.spec.ts`, at the latest the first review after the go-live. The repair of the wait for the drawer was made on a branch and is not on main. A green repeat does not close it. |
   | OI-541 | To the first release after the go-live that changes a map layer. Five layers begin their answer slowly; all of them answer, and their figures are not in question. For the first live release each has a limit in seconds (decision 0229, table C). |
   | OI-542 | To the next change of the development-server check. A random failure of one test step; no file of the release is concerned. A green repeat does not close it. |
   | OI-543 | To the first review after the go-live. A test run was ended from outside; no test had failed, and the code it ran is not in this release. |
   | OI-544 | To the next change of the start limits or of `ServiceLimits.test_g_uncollected_exit_during_wait`. The start refused as it should. The test may have asked too early, and the cause remains unproved. A green repeat does not close it. |
   | OI-545 | To the first page change after the first live release (decision 0229, table A). The design rule is not met and no record says that it is; the sources of the active layer stand behind "Map evidence". |
   | OI-546 | To the first change of the service after the first live release. No figure and no layer is in question; the operator asks again before acting on the word "down". |
   | OI-547 | To the first page change after the first live release (decision 0229 item 4). |
   | OI-548 | To the place that decision 0229 names for each point. |
   | OI-549 | To the picture run of the staged page of the new release. Only the picture tool is concerned; it is not on main. |

3. **Boxes 1 and 2 of S2-T04 go past this gate, as decision 0113 item 4 allows.** The state on 2026-12-24, on commit `6590e5154494`. Box 1: `activity_spine.csv` holds one row, and it is not reviewed. Box 2: no audit is recorded; `activity_spine_refusals.json` holds three refused batches. The allow-list: `category_allowlist.csv` holds its header only. All three are pending, and none is admitted. OI-203 and PO-S2-52 go with them. All stay in the background lane of decision 0113 item 2 and land in S6-T38, the first queued task that puts an activity in front of a visitor; it does not start before all of them pass. The criteria, the audit with zero errors and the one full refetch travel unchanged. `test_pinned_c2_isic_5610` fails closed with `spine_refused` until then and is counted nowhere as passed. In slice S3 an unmapped activity code stays visible as unmapped.
4. **The accident data goes past this gate.** Box 11 of S2-T29 and the live-read part of box 22 of S2-T28 go with their only consumer, S3-T12 box 11, to the first release that holds the dated accident table (decision 0217, table D; ruling L-7277 item 4). Both parts stay open and pending, and neither is recorded as met. They still settle before S3-T12 box 11 starts. For these two only, the words that they settle "before the S3 gate" no longer apply. The first live release holds no accident table and shows no accident layer.
5. **The seven restored features of OI-312 have their tasks:** S6-T03, S6-T08, S7-T01, S7-T08, S7-T10, S7-T12 and S10-T03, each with its own open box. Two features leave the slices that decision 0064 item 31 names: the what-changed card goes to S7-T10, which holds DES-172, and the satellite opening shot to S10-T03, which holds DES-113. None of these parts is on the page of the first release or announced there.
6. **Nothing is excused.** Item 4 of decision 0217 holds for these rows too: a row returns at once if one of the five failures shows in it before the gate. A green repeat closes no random failure.
7. **OI-250 closes with this record.** It concerns the Arabic of the brief catalogue. Two makers read the 39 texts on 2026-12-24, both reads are recorded, and each of the four refused texts has its place by name (PROGRESS.md, **S3-T10: the Arabic texts outside the string file, read under decision 0140 (2026-12-24)**). OI-09 stays open for the texts of later slices.
8. **The count.** With decision 0217: 238 rows, of which 29 are closed, 3 wait for their evidence before the gate and 206 move, open, to a named later use. The 238 are 203 of decision 0217 and 35 of this record: 14 closed (item 1), 20 moved (item 2) and OI-250 (item 7). Closed: 14 + 14 + 1. Waiting: 3. Moved: 186 + 20. OI-09, OI-203, OI-435 and PO-S2-52 are not in this count; items 3, 7 and 11 place them.
9. **Notes without a number.** The notes of S3-T10, S3-T13, S3-T14, S3-T16 and S3-T28 in OPEN_ITEMS.md are closed or placed one by one in its section **Notes of slice S3 without a number, placed by decision 0231 (2026-12-24)**. The comments of the read S3L2-T10B4IMPLRD.rvD1 are placed in PO-S3-T10B4A-COMMENTS.
10. **Thirteen open rows of slice S2** that were never handed to S3-T11 are outside this gate: OI-173, OI-181, OI-198, OI-200, OI-215, OI-217, OI-224, OI-282, OI-375, OI-388, OI-396, OI-398 and S2-P79. The first documents change after the first live release places them. The same change takes the work on documents that the second look over the ledger left for after the go-live: the four comments of the drawing-menu read S3L2-T10DESFXA2RD.rvB2, the duties that stand only inside closed entries, the notes of document 04, and the list of remarks that is kept outside the repository, each of its open points by name. Five older rows that name slice S3 stand outside this gate too, OI-05, OI-06, OI-89, OI-132 and OI-143; item 11 gives each its place.
11. **Older rows that name slice S3** and were never handed to S3-T11 are no condition of this gate. OI-435 closes: its own condition, the refusal records on the base branch, is met. OI-05 and OI-06 run on their recorded default, the working title and neutral record names, until slice S10, their second date. OI-89 goes with the icon part of S3-T09 (decision 0193). Of OI-132 the row of the provider in document 04 is left; it comes with the first documents change after the first live release. OI-143 closes by the second choice of its NEEDED line: S3-T16 keeps the map-mode switch. OI-25, OI-43, OI-48, OI-55, OI-56, OI-57, OI-116 and OI-118 are assumptions that run on their recorded default.

## Alternatives

- **Sign the gate and place the rows later.** Rejected: TST-168 does not allow it.
- **Close the moved rows.** Rejected: their work is not done.

## Change triggers and rollback

A reader of the activity spine before S6-T38 pulls item 3 forward. A release that is to hold the accident table pulls item 4 forward. To roll back, revert this record with its lines in TASKS.md, document 14, OPEN_ITEMS.md and the index in one reviewed pull request; the rows then stand before the gate again.

## Sources

- `OPEN_ITEMS.md`, the entry of each row; PROGRESS.md, the sections that the closing lines name.
- Lead 1's notes of 2026-12-24, 13:01, 13:06, 13:12, 13:13, 13:32, 13:44, 13:48 and 14:26 Qatar time; rulings L-7233, L-7234, L-7277, L-7300 and L-7301.
