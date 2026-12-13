# Decision 0179: S3-T11 keeps 120 carried rows and names 54 conditional exceptions

| | |
|---|---|
| Status | Decided jointly by the advisor (Codex) and the observer (Claude) on 2026-12-13, under the owner's delegation of 2026-12-13 ("you discuss it with the advisor and decide"): option A on revision 3 of the advisor's S3-T11 scope proposal, SHA-256 `185cc9c47ce81d36a3cab00f5f3ee1167080da3abe5a121e905a4131b42edb1a`; option B is not taken. Independent read S3L2-D0179RV.r2 returned APPROVED with no finding. Filed by the lead |
| Date | 2026-12-13 |
| Owner | The owner, by delegation to the advisor and the observer; lead 1 records each transfer and is accountable for reconciliation |
| Amends | For slice S3 only, and only for the 54 rows of the exceptions table below to the extent each is individually approved: TASKS.md S3-T11 (one line, and its routing, no-deferral and closure-counting clauses for those rows); [decision 0146](0146-slice-s2-open-items-carried-to-their-first-consumer.md) items 2 and 3; [decision 0175](0175-slice-s2-open-items-outside-decision-0146-carried-to-their-first-consumer.md) items 2 to 6; [decision 0178](0178-oi499-carried-to-s3-t11-by-decision-0146.md) items 3 and 5; document 12 TST-168 and TST-280; document 14 PLN-32. `OPEN_ITEMS.md` (one dated line in the entry of each of the 54); [docs/README.md](../README.md) (one decision-index row) |
| Does not amend | The 120 retained rows and their criteria; REV-41 and REV-42; decision 0155 item 4 (the Comtrade acceptance criterion) and every finding native to slice S3; rule 39 and every NEEDED line; any code, test, check, bound, pin, hosted job or release; AGENTS.md and CLAUDE.md |
| Purpose | Decide which of the 174 carried slice S2 identities that still need work stay in S3-T11 before the slice S3 gate, and on what conditions each of the other 54 may leave it |
| Read first | Decision 0146 items 1 to 5; decision 0175 items 1 to 6; decision 0178 items 1 to 6; TASKS.md S3-T11; document 12 TST-168 and TST-280; document 14 PLN-32 and **ENHANCEMENT BACKLOG**; document 15 REV-42; `OPEN_ITEMS.md` |

## Context and evidence

- Decisions 0146, 0175 and 0178 carried the slice S2 identities still owed to S3-T11 (143 under decision 0146, of which 131 carried and 12 moved; 90 under decision 0175; 1 under decision 0178). Their first reviews found 24 existing closure candidates, 36 disposition candidates and 174 identities that still require work. The 60 candidates are not decided here; each is checked on its own read before any credit.
- The advisor's revision 3 splits the 174: 120 stay in S3-T11 (97 to verify directly, 19 with parallel resolution work, 4 to record as proposals) and 54 are conditional exceptions (22 after live, 19 before first use, 4 historical links, 9 residual investigations). These are obligations, not proven failures.
- Revision 3 corrects revision 2 after read S3L2-D0179RV.r1. That read found 13 proof obligations placed among the exceptions and the unproved space refusal of OI-366. All 14 now stay in S3-T11, and OI-472 explicitly needs verification.
- Read S3L2-D0179RV.r2 checked every row against `OPEN_ITEMS.md` and returned APPROVED with no finding. Each identity is named once, none is dropped, retained plus conditional equals 174, and OI-281, OI-366 and the 12 historical-proof identities are retained.
- The owner asked the advisor and the observer to decide. Both chose option A on the exact revision named in the Status row, with its six clauses and its reversal unchanged.
- The tables below are taken from that revision by a script that first checks its SHA-256. Each row's evidence is its own `OPEN_ITEMS.md` entry and the evidence column of the pinned revision.

## Decision

The six clauses of revision 3 stand word for word:

1. For S3 only, amend the routing, no-deferral and closure counting clauses of TASKS S3-T11, D0146 items 2 and 3, D0175 items 2 to 6 and D0178 items 3 and 5, TST-168, TST-280 and PLN-32 solely for the named 54 exception rows below and only to the extent individually approved. In both decisions item 2 routes only each approved residual obligation to its specified destination instead of pre-gate S3-T11 closure. All immediate prerequisites stay in S3. All other routing and gate statements are unchanged. The separate D0155 Comtrade acceptance criterion and every S3-native finding stay in scope. No current failure, source gap, incorrect number, privacy or security exposure, required check, review, cost restriction or product criterion can be excused by this decision.
2. Lead 1 records the original identity, full text and NEEDED wording unchanged, earlier dates, evidence, owner, destination, closure check and a dated link in both registers before any counting change. Assign each to the original owner, with lead 1 accountable for reconciliation. Require review of each destination and prerequisite by another maker. Any missing proof of eligibility keeps the item in S3. Each listed item remains open at its destination. Never use REV-42 just to change timing.
3. The 22 after-live rows enter document 14's enhancement backlog for the first post-launch review or the earlier stated trigger. The 19 first-use rows are background tasks due before the named consumer or earlier trigger. If that consumer is already active, keep the item in S3. No data access, new source or spending is approved. Recheck each before activation.
4. The 4 historical links remain in the lead-owned evidence register as open historical reconciliation. File them in the next background records batch. Demonstrate the underlying required approvals and results before transfer. Only historical assembly of the references moves. Do not count missing evidence of an actual check as paperwork.
5. For the nine incidents retain the failed runs, current tests, original bounds, all required diagnostics and all closure conditions. Only the residual historical investigation or observation can run in the background after the listed immediate work passes and another maker verifies no current failure. Lead 1 records monitoring at each relevant run. Reopen the gate assessment immediately on recurrence. No automatic closure at a calendar date.
6. Option B keeps all current obligations unchanged. Reversal of option A requires a recorded amendment restoring the named open rows to the gate, retaining all history.

## How it is applied

- **Nothing moves today.** Every one of the 174 identities stays open and counted in S3-T11 when this record is merged. No closure credit is given by this record.
- **A transfer.** Each of the 54 moves only after its named prerequisites and independent proof by another maker. Before any counting change, lead 1 records in both registers this delegated decision, the identity, its owner and its open destination, with a dated link. The registers are the identity's `OPEN_ITEMS.md` entry and the destination register named in its line.
- **A return.** If a row's consumer becomes active, or a current recheck fails, the row returns to S3-T11 immediately.
- **No removal.** No row is removed or closed by this record. A transferred row stays open at its destination.
- **The dated line.** Each of the 54 entries in `OPEN_ITEMS.md` gains one line: "**CONDITIONAL — <identity>, 2026-12-13.**" It names this record, the row's timing and its proposed destination, and states that the row stays open and counted in S3-T11 until its transfer is recorded.
- **S3-T11.** S3-T11 gains one line after its carry lines, naming this record.

## Conditional exceptions (54)

Each row keeps every condition of its entry and of revision 3. The table carries revision 3's condition text word for word, without its evidence column.

| Item | Timing | Condition and reason |
|---|---|---|
| OI-343 | After live | Only the spacing of an empty address in an error message. Preserve both comparison fields. |
| OI-380 | After live | Historical decision 0085 wording and heading labelling. Keep its operational bounds unchanged. |
| OI-381 | After live | Historical decision 0084 inventory clarification. No implementation or change to its checks. |
| OI-415 | After live | Museum names already resolve separately. Keep them separate until the publisher proves an identity link. |
| PO-S2-23 | After live | Renderer thread tuning. Retain isolated timing runs and existing replay conditions. |
| PO-S2-92 | After live | Consolidation of two read-size constants. Keep both existing limits and their tests. |
| PO-S2-105 | After live | Extra secondary page URL beside an already resolving page hash. First verify that the chain still resolves. |
| OI-390 | After live | Fixture sharing, test description and extra reason assertion for existing out-of-scope control. Keep current cases. |
| PO-S2-33-01 | After live | Public name for an internal column helper. Close before next change to places/read.py if earlier. |
| PO-S2-T29N16-02 | After live | Usage comment for the request binder. Current behaviour and containment checks must remain. Do before next binder change. |
| FRAMEMEM.b6 R5 encoding-error position | After live | Character offset in a failed encode. Keep the refusal, no successful output changes. |
| AGENCYPARAM signing recovery | After live | Optional recovery of ambiguous sentences only. Keep the visible omission and forward-looking exclusion. Never credit a fact without reviewed evidence. |
| OI-219 | After live | Architecture prose separating offline candidate building from runtime routing. Confirm the actual API follows ARC-88 first. |
| OI-378 | After live | Copy approved wording into working papers. The accepted requirements still govern. |
| PO-S2-90 | After live | Historical record of duplicate-launch prevention. Require current live-status and fixed-tree controls at every launch now. |
| PO-S2-102 | After live | Refusal wording in the contract only. No expansion of admitted inputs or change in behavior. |
| OI-372 | After live | Cross-references and amendment inventory for 0086. Do not move any underlying requirement or actual review. |
| OI-376 | After live | Historical test annotation and wording in 0081. Verify no unbound dependency is active before transfer. |
| PO-S2-99 | After live | Documentation of advisory parser status only. Enforce actual fetch and release checks now. |
| OI-467 | After live | Improve time-zone formatting of historical helper output. Require unambiguous times for every current receipt. |
| PO-S2-P39-02 | After live | Historical performance measurement on r16. Leave explicitly unmeasured and claim no speedup. |
| PO-S2-P39-09 | After live | Malformed local git listing error classification only. It must already refuse to resume in every such case. |
| OI-98 | Before first use | Before any affected C30 series is used. Missing series remain unavailable. No source or number exemption. |
| OI-127 | Before first use | Before first use outside the root dev environment. Check deployment dependencies first. |
| OI-194 | Before first use | Before first world build. Confirm that no missing workbook sheet feeds the public release. |
| OI-310 | Before first use | Before any GBA height is used. Keep the present height order and credit checks. Owner decides any change. |
| OI-345 | Before first use | Before next tender acquisition. Continue to reject failed merges. No failed page enters a release. |
| OI-395 | Before first use | Before S6-T13. Retain simulated-times requirement and correct that later task. |
| OI-403 | Before first use | Before the next named venue confirmation. C37 remains absent in S3 under D0169. Preserve current keyless and absence tests. |
| OI-404 | Before first use | Before next named venue confirmation. Preserve malformed-input refusal and keyless verification under D0169. |
| OI-428 | Before first use | Before the next launcher change or reuse without interim controls. Keep the four-argument, existence and ancestry checks now. |
| PO-S2-81 | Before first use | Before reuse of merge-9 tooling. Forbid reuse until distinct outputs and a collision plant pass. |
| PO-S2-143 | Before first use | Before company-web field review. No activation or scanner relaxation. Preserve every refusal. |
| OI-402 | Before first use | Before next venue bootstrap or affected resume. Require the current keyless path to fail closed with no unverified reuse. |
| OI-278 | Before first use | Only tender-specific deferred pin paperwork, before S7-T09 or earlier tender use. If a shared module or current pin lacks required confirmation retain the entire row now. |
| OI-369 | Before first use | Before next timing experiment. Keep exclusive reserved cores and the current refusal for missing core declarations. |
| OI-379 | Before first use | Before the next S2-T44 measurement decision. Preserve open status and all reversal criteria. Verify no first-live dependency. |
| PO-S2-82 | Before first use | Before next train needing shuffled registry comparisons. Do not use affected comparisons until the tool and shuffle test are ready. |
| PO-S2-121 | Before first use | Before mutation hardening is adopted. Keep all current tests and plants. Only the extra wrong-message assertions may move. |
| OI-409 | Before first use | Before next extension of the fixture sweep. Preserve existing deadlines and controls, verify the current run is unaffected. |
| OI-474 | Before first use | Before next change to the fixture guard. Extra varargs coverage and notes only. A demonstrated current bypass keeps this here. |
| OI-443 | Monitor separately | PR 243 installer hang, 4 Dec. Add the timeout and negative test now. Carry only remaining observation time. Any recurrence must fail visibly and be investigated immediately. |
| OI-499 | Monitor separately | PR 353 browser timeout, 12 Dec. Capture safe per-stage timing for the stalled navigation before any move. Keep all scenes and the original budget. Preserve the first failure. Continue investigation and the recurrence clock to 26 Dec. Any recurrence reopens the gate assessment. |
| OI-387 | Monitor separately | PRs 129 and 309. Add bounded sanitised install diagnostics and tests now. Only vanished historical runner logs may remain unresolved. Never weaken sandbox checks. |
| S2-P53.cit3 unexplained SIGTERM | Monitor separately | Retain both exit 143 results. Verify identical changed blobs and complete seeded coverage first. Only the unknown original signal sender may remain under investigation. |
| OI-163 | Monitor separately | Investigate the old performance spike readiness loss. Confirm current isolated coverage and no recurrence, keep the original unknown cause. |
| OI-184 | Monitor separately | Recover the historical ten-run sequence separately. Never equate a different command with the original. Require current suite green. |
| OI-205 | Monitor separately | Prefer immediate closure via joined B5 and post-merge evidence. Only residual historical attribution may continue if the reviewer confirms present coverage. |
| OI-227 | Monitor separately | Two mechanisms corrected. Only the missing historic interrupt timeline can move. Preserve original attribution uncertainty and passing coverage. |
| OI-362 | Monitor separately | Historical build hang attribution only. Confirm present watchdog and monitored build completion. Never infer a cause from later success. |
| OI-377 | Historical link | Round-four historical mapping and attribution. Preserve original IDs and all evidence. |
| OI-382 | Historical link | Reconstruct the intermediate pick history. Preserve all original verdicts and verify the final approved result first. |
| PO-S2-138 | Historical link | Archive pointer for the earlier forced-difference script. Current join proofs remain required. |
| R1PORT10 retained port questions | Historical link | Historical port inventory only. Any undecided change actually needed in S3 remains in S3. |

## Retained in S3-T11 (120)

Each row stays in S3-T11 under the criteria of decision 0146 item 3. Its first check or proposed action is the one in revision 3, which also checks the original NEEDED statement before any change. Where recording a proposal is enough, document 17 DHA-07 applies. The four new proposal numbers it reserves in document 17 are checked as free against S3-T20 and all pending work before use, and each proposal is independently approved.

| Item | Action | Group |
|---|---|---|
| OI-21 | Resolve in parallel | PK-PUBSRC |
| OI-80 | Resolve in parallel | PK-DECIDE |
| OI-151 | Verify for S3 | PK-DECIDE |
| OI-164 | Verify for S3 | PK-LIVE |
| OI-178 | Verify for S3 | PK-RELEV |
| OI-179 | Verify for S3 | PK-AGENCY |
| OI-180 | Verify for S3 | PK-RECDISP |
| OI-196 | Verify for S3 | PK-FSQ |
| OI-197 | Verify for S3 | PK-FSQ |
| OI-202 | Verify for S3 | PK-FSQ |
| OI-208 | Verify for S3 | PK-DOC |
| OI-218 | Verify for S3 | PK-PLACES |
| OI-225 | Verify for S3 | PK-RECDISP |
| OI-233 | Verify for S3 | PK-PLACES |
| OI-277 | Resolve in parallel | PK-RELEV |
| OI-300 | Verify for S3 | PK-RELEV |
| OI-302 | Verify for S3 | PK-PLACES |
| OI-309 | Resolve in parallel | PK-PUBSRC |
| OI-340 | Verify for S3 | PK-TENDERS |
| OI-359 | Verify for S3 | PK-RELEV |
| OI-384 | Verify for S3 | PK-FETCH |
| OI-391 | Resolve in parallel | PK-DOC |
| OI-397 | Verify for S3 | PK-PLACES |
| OI-406 | Verify for S3 | PK-TENDERS |
| OI-411 | Verify for S3 | PK-LEADLIVE |
| OI-412 | Verify for S3 | PK-FRAME |
| OI-413 | Verify for S3 | PK-LEADLIVE |
| OI-431 | Verify for S3 | PK-LEADTOOL |
| OI-434 | Verify for S3 | PK-LEADLIVE |
| PO-S2-22 | Resolve in parallel | PK-WEBSPIKE |
| PO-S2-45 | Verify for S3 | PK-LEADLIVE |
| PO-S2-73 | Resolve in parallel | PK-WEBSPIKE |
| PO-S2-80 | Verify for S3 | PK-COMTRADE |
| PO-S2-101 | Verify for S3 | PK-SERIES |
| PO-S2-103 | Verify for S3 | PK-TESTC |
| PO-S2-125 | Verify for S3 | PK-PUBSRC |
| PO-S2-126 | Verify for S3 | PK-PUBSRC |
| PO-S2-127 | Record proposal | PK-TESTC |
| PO-S2-131 | Record proposal | PK-AGENCY |
| PO-S2-132 | Verify for S3 | PK-LEADLIVE |
| PO-S2-135 | Resolve in parallel | PK-DOC |
| PO-S2-140 | Record proposal | PK-TESTC |
| PO-S2-142 | Resolve in parallel | PK-TESTC |
| PO-S2-144 | Verify for S3 | PK-TESTC |
| PO-S2-145 | Verify for S3 | PK-TESTC |
| PO-S2-146 | Verify for S3 | PK-DOC |
| PO-S2-147 | Record proposal | PK-TESTC |
| OI-351 | Verify for S3 | PK-SANDBOX |
| OI-352 | Verify for S3 | PK-SANDBOX |
| PO-S2-88 | Resolve in parallel | PK-WEBSPIKE |
| PO-S2-94 | Verify for S3 | PK-PLACESCODE |
| PO-S2-98 | Verify for S3 | PK-AGENCY |
| PO-S2-100 | Resolve in parallel | PK-FETCH |
| OI-470 | Verify for S3 | PK-COMTRADE |
| OI-480 | Resolve in parallel | PK-PLACESCODE |
| OI-484 | Verify for S3 | PK-TESTC |
| PO-S2-P39-04 | Resolve in parallel | PK-FETCH |
| PO-S2-P39-05 | Resolve in parallel | PK-FETCH |
| DRAWCLS contract/classification and fieldless diagnostic | Verify for S3 | PK-ASMIO |
| FRAMEMEM.b6 R4 child PYTHONPATH | Verify for S3 | PK-LEADTOOL |
| FRAMEMEM.rv5b F2 fdopen-failure descriptor | Resolve in parallel | PK-ASMIO |
| OI-399 | Verify for S3 | PK-LEADLIVE |
| OI-442 | Verify for S3 | PK-DOC |
| PO-S2-P39-03 | Verify for S3 | PK-FETCH |
| PO-S2-CI-03 | Verify for S3 | PK-CI |
| PO-S2-R8D-01 | Verify for S3 | PK-HISTLEDGER |
| PO-S2-P71-03 | Verify for S3 | PK-LEADLIVE |
| PO-S2-33-03 | Verify for S3 | PK-PLACESCODE |
| PO-S2-P97-NO-CELL | Verify for S3 | PK-FRAME |
| S2-T06 refusal observability / S2-P56 / S2-RDP | Verify for S3 | PK-RELEV |
| S2-T49 TST-142 capital wording | Verify for S3 | PK-REGISTER |
| S2-T49 published-tower basis | Verify for S3 | PK-REGISTER |
| S2-T49 sole-proprietor trade-name assumption | Verify for S3 | PK-REGISTER |
| S2-T50 C22/C30/C31 bulk months | Verify for S3 | PK-SERIES |
| S2-P47 part A real STAC pins/source shape | Verify for S3 | PK-RELEV |
| S2-P52 first answering host | Verify for S3 | PK-RELEV |
| ADDF real replay/review/dispositions and README wording | Verify for S3 | PK-RELEV |
| DRAWMEM review/replay | Resolve in parallel | PK-RELEV |
| PLACESMEM review/parity/LC3 scope | Resolve in parallel | PK-RELEV |
| FRAMEMEM review/matched-scale/full audit | Resolve in parallel | PK-RELEV |
| CITERD reference12/GIS-locator live proof | Verify for S3 | PK-RELEV |
| OUTFIX D1/B/C and D2 lineage | Verify for S3 | PK-RELEV |
| AGENCYPROJ activity crosswalk | Verify for S3 | PK-AGENCY |
| AGENCYPROJ `title_ar` nullability | Verify for S3 | PK-AGENCY |
| FDICONTRACT fifteen-column contract | Verify for S3 | PK-DECIDE |
| RCPTDRIFT equal-bytes receipt-amendment policy | Verify for S3 | PK-RECEIPT |
| AGENCYPARAM token boundaries | Verify for S3 | PK-AGENCY |
| AGENCYPARAM vocabulary backlog | Verify for S3 | PK-AGENCY |
| AGENCYPARAM negation lookback | Verify for S3 | PK-AGENCY |
| FRAMEMEM.b6 R3 row backstop | Resolve in parallel | PK-ASMIO |
| FRAMEMEM.rv5b F1 mode/umask matrix | Verify for S3 | PK-ASMIO |
| PRIVUSE real reissue/replay/admission review | Verify for S3 | PK-RECEIPT |
| T27 long manufacturing live/review proof | Verify for S3 | PK-RELEV |
| PROPTYPE scales | Verify for S3 | PK-RELEV |
| T24CENSUSPIN second historical-guard review | Verify for S3 | PK-HISTLEDGER |
| T29CAPPIN final merged-head/intake receipt | Verify for S3 | PK-WDI |
| PORTALSHAPE compensation-field rename review/live proof | Verify for S3 | PK-RELEV |
| OI-471 | Verify for S3 | PK-COMTRADE |
| OI-472 | Verify for S3 | PK-HISTLEDGER |
| OI-481 | Verify for S3 | PK-WDI |
| OI-485 | Verify for S3 | PK-BESTTIME |
| OI-486 | Verify for S3 | PK-BESTTIME |
| OI-490 | Verify for S3 | PK-COMTRADE |
| OI-491 | Verify for S3 | PK-COMTRADE |
| OI-492 | Verify for S3 | PK-RELEV |
| T19 individual-licence guard coverage | Verify for S3 | PK-TESTC |
| OI-281 | Verify for S3 | PK-CI |
| OI-232 | Verify for S3 | PK-HISTLEDGER |
| OI-401 | Verify for S3 | PK-HISTLEDGER |
| PO-S2-38 | Verify for S3 | PK-HISTLEDGER |
| PO-S2-89 | Verify for S3 | PK-HISTLEDGER |
| PO-S2-110 | Verify for S3 | PK-HISTLEDGER |
| PO-S2-128 | Verify for S3 | PK-HISTLEDGER |
| PO-S2-P69-01 | Verify for S3 | PK-HISTLEDGER |
| PO-S2-CI-01 | Verify for S3 | PK-HISTLEDGER |
| PO-S2-REGM1-04 | Verify for S3 | PK-HISTLEDGER |
| PO-S2-REGM1-b4-01 | Verify for S3 | PK-HISTLEDGER |
| GLFILL full-suite/split review | Verify for S3 | PK-HISTLEDGER |
| S2-46fx1 forced-oracle difference confirmation | Verify for S3 | PK-HISTLEDGER |
| OI-366 | Verify for S3 | PK-TENDERS |

## What does not change

- No row is closed, removed or credited. Each entry keeps its full text, its NEEDED wording, its earlier dates, its evidence and its owner.
- No current failure, source gap, incorrect number, privacy or security exposure, required check, review, cost restriction or product criterion is excused.
- REV-42 is never used just to change timing. No data access, new source or spending is approved.
- Decision 0155's Comtrade criterion and every finding native to slice S3 stay in scope.
- No code, test, configuration, workflow, check or release changes.

## Sources

- The owner's words of 2026-12-13, relayed to the observer: "you discuss it with the advisor and decide".
- The advisor's and the observer's joint notes of 2026-12-13, choosing option A on the revision named in the Status row.
- Revision 3 of the advisor's S3-T11 scope proposal (SHA-256 in the Status row); its retained-rows table is an analysis of the lead's S3-T11 disposition table, SHA-256 `62c7243800d96288d3ef711336b1787dbaa5ba09d7759bd15c25b4e9b50ba671`.
- Reads S3L2-D0179RV.r1, whose findings revision 3 corrects, and S3L2-D0179RV.r2, APPROVED.
- Decisions 0146, 0155, 0175 and 0178; TASKS.md S3-T11; document 12 TST-168 and TST-280; document 14 PLN-32; document 15 REV-42; `OPEN_ITEMS.md`.
