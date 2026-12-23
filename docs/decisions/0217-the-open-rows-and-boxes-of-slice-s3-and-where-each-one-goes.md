# Decision 0217: the open rows and boxes of slice S3 and where each one goes

| | |
|---|---|
| Status | Ordered on 2026-12-23: item 5 of the advisor's decision, which lead 1 accepted, and lead ruling L-7292 item 10. It takes effect when it merges after an independent read by a maker other than its writer. It gives no checkbox credit and does not approve the gate or a release |
| Date | 2026-12-23 |
| Owner | Lead 1, who is accountable for every row; the owner where a row says so |
| Amends | For slice S3 only, and only for the rows and boxes of its tables A to D: TASKS.md S3-T11 (one line, and its routing, no-deferral and closure-counting clauses for these rows); for the boxes of table D, document 12 TST-165 and TST-280 and document 14 PLN-32, so that their words may stay in TASKS.md and need no copy; [decision 0179](0179-s3-t11-keeps-120-carried-rows-and-names-54-conditional-exceptions.md) items 1 to 5 for the rows of tables A and B; [decision 0146](0146-slice-s2-open-items-carried-to-their-first-consumer.md) items 2 and 3 and [decision 0175](0175-slice-s2-open-items-outside-decision-0146-carried-to-their-first-consumer.md) items 2 to 6 and [decision 0178](0178-oi499-carried-to-s3-t11-by-decision-0146.md) items 3 and 5, to the same extent; [document 14](../14_IMPLEMENTATION_PLAN.md), **ENHANCEMENT BACKLOG**, by the section **S3-T11 rows moved by decision 0217**; [OPEN_ITEMS.md](../../OPEN_ITEMS.md) by fourteen closing lines, fourteen lines on a changed time, OI-540 and one section; the times that item 3 names, and no other; the [decision index](../README.md) by one row |
| Does not amend | The NEEDED line of any row, which says what must be done; the words or the mark of any box; the gate statement; REV-41 and REV-42; rule 39; TST-168, which allows a decision record to name such rows; decisions 0182, 0183 and 0216; any code, test, check, bound, pin, hosted job or release; AGENTS.md and CLAUDE.md |
| Purpose | Name every open row and every open box, so that none is lost behind the go-live, and say which ones need their evidence first |
| Read first | TASKS.md, slice S3; document 12 TST-165, TST-168 and TST-280; document 14 PLN-32; decision 0179 |

## Context

On 2026-12-23 a count of the ledger found 202 open rows of S3-T11: 99 of the 234 carried from slice S2, and 103 of the 111 that the reviews of slice S3 raised. This record raises one more, OI-540, so it has 203 rows to place. TASKS.md holds 56 open boxes in slice S3. The owner's order of 2026-12-22 (lead rulings L-7233 and L-7234) lets only five failures stop the go-live: a broken page or layer, a wrong or unsourced number, a breach of privacy or security, a failing required test or hosted check, and no proven way back. L-7234 item 4 lets the other open boxes go on after it. TST-168 passes no gate over an open row that no decision record names. A list outside the repository is therefore not enough.

## Decision

1. **Closed: 14 rows.** For ten of them the work was on main and only the closing line was missing; OI-412 and OI-413 are answered by lead ruling L-7292, PO-S3-TALMOVE-PRECHECK by its receipts, and OI-431 by the check and its approved read. Each has its closing line in its entry, with its proof: OI-508, OI-514, OI-517, OI-524, PO-S3-T22-A8, PO-S3-T22-A20, OI-412, OI-413, PO-S3-TALMOVE-PRECHECK, OI-431, PO-S3-T26-A1-01, PO-S3-ACQ38-SANDBOX-WHOLE-TEST, PO-S3-PLACE-REVIEW-DRAW, PO-S3-DIGEST256-ORACLE.
2. **First the evidence: 3 rows.** Each stays in S3-T11, and the gate waits for it. When the evidence of its line is recorded in PROGRESS.md for the exact release, the row is closed if its NEEDED line is met in full. If something is left, the rest moves like the rows of item 3.

   | Row | Subject | Evidence before the gate |
   |---|---|---|
   | OI-434 | A released value with more than two decimals | The final build of the release ends with exit 0. The producer refuses a value that does not fit its column, and only three customs fields are rounded, by a written rule |
   | OI-164 | Credit of each released figure | The staged page shows the credit of each figure that it shows, in both languages |
   | OI-512 | Six choices of the audience control | A design reader rules on the six choices; the stronger checks are on main since pull request 386. The closing design audit of the staged page can do it |

   OI-387 and OI-443 have their evidence: on the release commit `c39505891e44` the job `sandbox proof` and the browser install step of the web suite are green. A green run closes no random failure, so what is left of both moves in table B.
3. **Moved: 186 rows,** in tables A, B and C below. Each leaves the slice S3 gate and stays open, with its entry, its NEEDED line and its evidence unchanged. It comes back at the later use of its line. Where a line names none, that is the first review after the go-live, or the next change to what the row names if that is earlier.
   **Which times change.** For the rows of tables A and B it is the time "before the slice S3 gate", which decisions 0146 and 0175 gave them. In table C it is the time of exactly the 14 rows of table F: their own line named the slice S3 gate, the next whole test or a past release, or they hold failed web checks and named no time. Table F gives the old time, the new time, the later task and the reason why the row is none of the five failures. Nothing else in a row changes: what it needs is still to be done, and no limit, case or check is loosened.
4. **Nothing is excused.** A row returns to S3-T11 at once if one of the five failures shows in it before the gate, if its later use becomes active before the gate, or if a present check fails. A random failure that happens again is recorded and judged in that run; a green re-run closes none.
5. **The boxes: 56,** all in table D. Each keeps its words, its open mark and its place in TASKS.md, and the table names where it is met. The six marked **Before the gate** are looked at on the staged release first. The others leave the closure conditions of the gate, but no word of the gate statement leaves with them.
6. **The two counts are equal.** Rows: 203 open = 14 closed + 3 waiting for evidence + 186 moved. Boxes: 56 open = 6 before the gate + 50 with a later place. This record ticks no box.
7. **The report of the test lab.** The run of 2026-12-23 on the release commit (100 questions, seed 1957, English and Arabic) had 200 of 200 executions without a failure of the typed interface. It ended `incomplete` with exit 1, on 13 open points that table E names one by one. The report is attached to the gate as evidence; it is never called a pass.

## Tables

### A. Carried from slice S2, retained by decision 0179 or left undecided by it (69)

| Row | Owner | What is still needed, in short |
|---|---|---|
| OI-21 | Lead 1 | Answer each named metadata question from its publisher page with citation, or record the permitted not-measured fallback; docs 04/07 |
| OI-80 | The owner | Owner (or advisor under standing authority) confirms placeholder exit 1 and failure wording; then doc 13 line |
| OI-151 | The owner | Owner confirms or replaces the five-municipality frame assumption |
| OI-179 | Lead 1 | Locate or add the release-boundary case: typed coordinates with 8/11-digit runs pass, equal text refuses |
| OI-208 | Lead 1 | Layer-wide negative-half rounding confirmation in docs 04/07 |
| OI-218 | Lead 1 | Reconcile census lineage, area rebuild, source/tag/date proofs and candidate count |
| OI-300 | Lead 1 | Bind both live C4 checks to selected source hashes from retained receipts |
| OI-302 | Lead 1 | Bind LR3 date-forwarding test to the live receipt and the adjacent-midnight case |
| OI-309 | Lead 1 | Inventory all 15 sources: owner, publisher URL/bounds, disposition |
| OI-359 | Lead 1 | Bind the five named source receipts with run/head/seed |
| OI-384 | Lead 1 | Add test: own-run excluded names exist and are unreachable from the ordinary fetch closure |
| OI-391 | Lead 1 | Fix J definition in spine_triage.md and bind counts in decision 0103 |
| OI-397 | Lead 1 | pass the story-answer place ids into required_verification once those answers exist; blocked until then |
| OI-406 | Lead 1 | ALPN helper after verification guard; named absent-cache refusal; post-handshake-auth disposition |
| OI-411 | Lead 1 | Accept decision 0107 and record a status-only re-probe of the citation page (its decision record is still Proposed on main) |
| PO-S2-22 | Lead 1 | Integrated empty-send mutant test that terminates, with attributable records |
| PO-S2-45 | Lead 1 | Provider-none triage on the real cache: exit, queue count, byte equality |
| PO-S2-73 | Lead 1 | Hold the selected port from probe to bind, plus planted-port test |
| PO-S2-80 | Lead 1 | Box 5 of the task: reviewed partner and chapter expansion, publisher-backed reset and quota fields (a publisher page reading), activation_check with no failed check; first selected export is S3-T06 |
| PO-S2-125 | Lead 1 | Restore and rehash three saved bodies and portal metadata bodies |
| PO-S2-126 | Lead 1 | Make terms evidence references repo-relative or URL/date/hash in docs 04/17 |
| PO-S2-127 | Lead 1 | Wrong-reason controls in test_registry_terms_record.py |
| PO-S2-130 | Lead 1 | Partly closed. The record in document 17 that its NEEDED line asks for |
| PO-S2-131 | Lead 1 | Add page-table snapshot to build.files inventory |
| PO-S2-135 | Lead 1 | State whether investment_pages.yaml order is source order (doc 03) |
| PO-S2-140 | Lead 1 | Assert the reviewed pin equals the reviewed digest, with wrong-digest plant |
| PO-S2-146 | Lead 1 | TST-60 full import-guard sentence in doc 12 |
| PO-S2-147 | Lead 1 | Dedicated stored-member truncation regression in test_gis_snapshot.py |
| OI-351 | Lead 1 | Measure process-tree headroom; justify bound; plants for walk edge cases |
| OI-352 | Lead 1 | Same as OI-351 (reparenting, PID reuse, busy table) |
| PO-S2-88 | Lead 1 | Correct four pin-note spaces in pins.toml; keep historical unequipped failures |
| PO-S2-94 | Lead 1 | Typed refusal for non-finite/extreme confidence; docstring agrees |
| PO-S2-98 | Lead 1 | Classify from authenticated candidate and reviewed link, not caller status |
| PO-S2-100 | Lead 1 | Repair every failure path so that the earlier terms are kept, with a planted seeded failure and another maker's confirmation; dated after the go-live in its own line |
| OI-470 | Lead 1 | Assert companion truncation_basis in marker test, with removal plant |
| OI-480 | Lead 1 | Insert repo root, not scripts, before custodian imports |
| FRAMEMEM.b6 R4 child PYTHONPATH | Lead 1 | Frame probe child keeps inherited PYTHONPATH plus required path, with test |
| FRAMEMEM.b6 R5 encoding-error position | Lead 1 | Stage the frame in a helper and drop the inputs before either refusal, with tests; dated after the go-live in its own line |
| OI-399 | Lead 1 | Bind the page-specific later live fetch result |
| OI-442 | Lead 1 | Decision record: production value stays evidence-only (or reviewed release) |
| PO-S2-CI-01 | Lead 1 | Line-by-line first-matrix vs PR124 per-suite comparison from hosted logs |
| PO-S2-P71-03 | Lead 1 | The counts for the public release are made (lead ruling L-7292 item 4); those of the protected kind come with the first protected build |
| PO-S2-33-03 | Lead 1 | Publisher taxonomy citation for the three tokens; update comment/test |
| PO-S2-P97-NO-CELL | Lead 1 | Bind coastal-grid frame decision and real replay to the no-cell fix |
| S2-T49 TST-142 capital wording | Lead 1 | Reviewed pack amendment reconciling TST-142 with typed capital |
| S2-T49 published-tower basis | Lead 1 | Publisher-card evidence for the tower and its projection |
| S2-T49 sole-proprietor trade-name assumption | Lead 1 | Accepted interpretation of L-1288 reconciled with doc 03 clause |
| S2-P47 part A real STAC pins/source shape | Lead 1 | Bind observed filename shape, write/check receipts, reviewed pins |
| S2-P52 first answering host | Lead 1 | Bind final responding host of both GBA fetches from receipts |
| ADDF real replay/review/dispositions and README wording | Lead 1 | Constituent-by-constituent replay and country-disposition evidence |
| DRAWMEM review/replay | Lead 1 | Bind accepted real-assembly memory replay for the corrected revision |
| PLACESMEM review/parity/LC3 scope | Lead 1 | Matched-input comparison and corrected LC3 applicability record |
| FRAMEMEM review/matched-scale/full audit | Lead 1 | Bind pair review, matched-scale comparison and full audit |
| CITERD reference12/GIS-locator live proof | Lead 1 | Bind twelve-reference audit and GIS-locator licence disposition |
| OUTFIX D1/B/C and D2 lineage | Lead 1 | Map D1/B/C/D2 to repair, reissue and live audit |
| AGENCYPROJ activity crosswalk | Lead 1 | Reviewed release-record-key mapping into production; mapped/unmapped tests |
| AGENCYPROJ `title_ar` nullability | Lead 1 | Reviewed nullability decision for unpaired Arabic page; align contract/test |
| FDICONTRACT fifteen-column contract | The owner | Owner acceptance of proposed decision 0133 (decision 0133 is still Proposed on main) |
| AGENCYPARAM vocabulary backlog | Lead 1 | Disposition every listed form; generated positive/near-miss tests |
| AGENCYPARAM negation lookback | Lead 1 | Scoped matcher fix for the recorded case under a reviewed adjacency rule |
| PRIVUSE real reissue/replay/admission review | Lead 1 | Approved real reissue, reviewed output, pin install, admission check |
| T27 long manufacturing live/review proof | Lead 1 | Held-export replay, source-byte/value equivalence, acquisition resume |
| PROPTYPE scales | Lead 1 | Accept decision 0170, independent review, source diagnostics (its decision record is still Proposed on main) |
| PORTALSHAPE compensation-field rename review/live proof | Lead 1 | Bind review and live comp_nat_act result for the renamed field |
| OI-471 | Lead 1 | Paragraph quotation plant; reconcile Gravity/value-unit notes 1-4 |
| OI-485 | Lead 1 | Ordinary keyless build no-request/absence evidence; keyed part per decision 0169 |
| OI-486 | Lead 1 | Same ordinary-build record bound to final F1-F4 |
| OI-491 | Lead 1 | Reconcile narrowing row with table reading; guard with plant |
| OI-492 | Lead 1 | Two-response hidden-state evidence and bound snapshot, or remove route |

### B. Conditional rows of decision 0179 (25)

Their conditions in that record stay as they are.

| Row | Owner | What is still needed, in short |
|---|---|---|
| OI-127 | Lead 1 | Record whether a consumer outside root dev now needs PyYAML; change custodian manifest only if the trigger has fired |
| OI-163 | Lead 1 | Bind retained browser/process evidence of the cause, or record the entry's standalone-run disposition; no retry as proof |
| OI-184 | Lead 1 | Find the ten recorded passing runs, or a reproduced cause and fix |
| OI-194 | Lead 1 | Supply the remaining workbook schema confirmation and receipt evidence in doc 04 |
| OI-205 | Lead 1 | Identify the joined-B5 and post-merge main suite results and bind them |
| OI-227 | Lead 1 | Recover launch/poke/child timeline, or record an evidence-based historical disposition |
| OI-278 | Lead 1 | Per-pin a-h disposition for each tender pin record |
| OI-362 | Lead 1 | Recover process evidence of the hang, or record disposition; no later-success inference |
| OI-369 | Lead 1 | Lead tool refuses missing IN/CORES; timing record names reserved cores |
| OI-378 | Lead 1 | Apply approved working-paper wording and record its date |
| OI-387 | Lead 1 | The cause of the hang, with the logs of the next one. For this release it is settled by the green job `sandbox proof` on the release commit (lead ruling L-7292 item 7) |
| OI-428 | Lead 1 | Audit launcher: distinct outputs, collision/arg/worktree/ancestry refusal before writes |
| PO-S2-81 | Lead 1 | Same launcher fix as OI-428 |
| PO-S2-82 | Lead 1 | train_identity_lines.py aligns by registry-row key, plus row-shuffle test |
| PO-S2-90 | Lead 1 | Record the control: launch status read before relaunch; fixed tree for checks |
| PO-S2-105 | Lead 1 | Secondary-page URL beside retained page hash for each figure. The chain already resolves by the page hash (lead ruling L-7292 item 9) |
| PO-S2-121 | Lead 1 | Wrong-reason controls in test_mutation_explained_parses.py |
| OI-409 | Lead 1 | Detect or disposition receiver-qualified walk/os.path/exists/stat forms |
| OI-443 | Lead 1 | A limit of its own for that step with its negative test, or two weeks without a hang, shown from the hosted runs. For this release it is settled by the green install step on the release commit (lead ruling L-7292 item 7) |
| OI-467 | Lead 1 | Receipt writer stamps zone on start/end; show in next full.meta |
| PO-S2-P39-09 | Lead 1 | Accept the residual, or map UnicodeError to tracked_listing_failed with test |
| PO-S2-T29N16-02 | Lead 1 | Fix --contains usage comment and refusal-list locations in the binder script |
| S2-P53.cit3 unexplained SIGTERM | Lead 1 | Reconcile original termination log with runner reason |
| R1PORT10 retained port questions | Lead 1 | Map 10 port_needed + 5 unsure commits to accepted changes or dispositions |
| OI-499 | Lead 1 | record cause and plant, or two recurrence-free weeks from the carry of 2026-12-12; whether it recurred was not determined |

### C. Raised by the reviews of slice S3, and OI-540 (92)

Lead 1 owns each row.

| Row | Subject | Later use |
|---|---|---|
| PO-S3-T06A-1 | Comtrade production read | First review after the go-live |
| PO-S3-T06A-2 | Reconciliation part (gate: S2-T26 box 5 and box 1). Owns plan guards 14 and 15 | First review after the go-live |
| PO-S3-T06A-3 | Benchmarks part (gate: S2-T26 box 1 and box 3). Owns plan guard 16, the national_benchmarks topic and its document 08 rows | First review after the go-live |
| PO-S3-T06A-4 | BACI, Gravity and Atlas parts | First review after the go-live |
| PO-S3-T16-BOX7-01 | The owner's native building-cap trace and the stage wiring | First review after the go-live |
| PO-S3-T16-BOX7-02 | Correction — the cause is unconfirmed (2026-12-14) | First review after the go-live |
| PO-S3-T14-B7 | S3-T14 box 7 cannot be ticked as written on the train S3-6 head | With S3-T14 box 7 (decision 0183) |
| OI-510 | The Arabic case of the context-family headline test timed out once at 5000 ms | First review after the go-live, or the next change to what it names |
| OI-509 | Arabic count agreement in Fact chips on the S3-T14 context card | Before the Arabic card is shown (decision 0216) |
| PO-S3-T12-B10 | S3-T12 box 10 cannot be ticked as written | With S3-T12 box 10 (decision 0182) |
| PO-S3-T09B5-03 | Existing malformed-section accounting path | First review after the go-live |
| PO-S3-T09B5-b5 | Refusal-code sweep boundary (2026-11-27) | First review after the go-live |
| PO-S3-T09B5-b6-check-execution | Broad web checks remain unqualified | First review after the go-live |
| PO-S3-T09B5-b7-browser-load | b6 browser failures remain unexplained | First review after the go-live |
| PO-S3-T20-1 | S3-T20 dependency evidence: the plan builds the task locally before the slice S3 gate "under proposed decision 0111" | First review after the go-live |
| PO-S3-T20-2 | Lead-only evidence owed for S3-T20 and claimed nowhere in the build: the first-exposure record of document 13 | First review after the go-live |
| PO-S3-T20-3 | First-exposure order: operations.runbook | First review after the go-live |
| PO-S3-T20-4 | Values that are judgements and not measurements, for the lead to confirm: the entry's client read timeout of 10 seconds | First review after the go-live |
| PO-S3-T20-5 | Accepted limits of the entry: a line ending of a bare line feed is accepted by the standard parser | First review after the go-live |
| PO-S3-T20-6 | Forced differences in existing tests, each owed confirmation by another maker: scripts/tests/test_s3_t28_runbook.py | First review after the go-live |
| PO-S3-T20-7 | Serving policy choices for the lead to confirm: the hosting-off sources are off in live and in staging alike | First review after the go-live |
| PO-S3-T20-8 | Boot: the Windows side is an ASSUMPTION (one owner-installed log-on task that starts the Linux side's script) | First review after the go-live |
| PO-S3-T20-9 | Home of the one child launch of ./eii remote-check | First review after the go-live |
| PO-S3-T20-10 | Code-practice finding reported by the builder: operations.entry.handler is the existing handler factory | First review after the go-live |
| PO-S3-T20-11 | Remote-check reader limits for the lead to confirm | First review after the go-live |
| PO-S3-T20-12 | Random failure in a test this task did not touch: the first full npm run test:checks of the S3-T20 build exited 1 | First review after the go-live |
| PO-S3-T20-13 | The fixed selection of ./eii remote-check: web/tests/remote-check/selection.json is tracked with both labels null | First review after the go-live |
| PO-S3-T20-14 | Random failure in a test this task did not touch, seen in the round-1 review (rule 39): the review's npm run test | First review after the go-live |
| OI-513 | S3-T09 box 2: mount the FC response and reconcile its count lineage | With the tower clause of the gate (decision 0216) |
| PO-S3-T26-C3 | S3-T26 A5 round 3: confirmation CF1 findings R2-F1 and R2-F2 | First review after the go-live |
| PO-S3-T26-C4 | S3-T26 A5 round 4: the wider context ring and proposed decision 0087 | First review after the go-live |
| PO-S3-T26-A5-01 | Train 7 web checks and a component timeout (2026-12-15) | First review after the go-live |
| PO-S3-15-UMASK | test_hooks_install depends on the process umask | First review after the go-live |
| PO-S3-16-T28-TIMEOUT | The S3-T28 driver-denial subprocess test exceeds its 30-second limit | First review after the go-live, or the next change to the S3-T28 tests; with OI-518 |
| OI-515 | S3-T16: the photorealistic meter panel still shows "To record" for the pricing-page address | Before the photorealistic mode is shown to the owner with a key |
| OI-516 | Random failure: the hosted secret-scanner download timed out before any test ran | First review after the go-live, or the next change to what it names |
| OI-518 | S3-T28 bound: the 20 s round-brief target was exceeded under whole-test load | Before the next change to the S3-T28 tests |
| OI-520 | Random failure: the full Vitest run timed out on worker responses under heavy load in the build | First review after the go-live, or the next change to what it names |
| OI-521 | The answer-browser runner's nested uv call fails inside the Codex build sandbox | First review after the go-live, or the next change to what it names |
| OI-522 | Random failure: the hosted pull of the pinned PostGIS image was refused by the registry's pull limit | First review after the go-live, or the next change to what it names |
| OI-523 | The lead's whole-test preparation reported success without the pinned PMTiles tool | First review after the go-live, or the next change to the lead's whole-test preparation |
| OI-525 | S3-T03 picker round: an interrupted first test:checks run and an unrun question-lab spec | First review after the go-live, or the next change to what it names |
| PO-S3-SRCGEOM-TIMEOUT | Random failure: the four source-geometry browser cases timed out waiting for data-ready in a full test | First review after the go-live, or the next change to what it names |
| PO-S3-ACCREFUSE-REASON | The accident partition refusal test accepts any of four reasons | First review after the go-live, or the next change to what it names |
| PO-S3-ACQ38-PHASE-OWNER | The phase-owner refusal is told apart by the tuple's type | After go-live |
| PO-S3-ACQ38-INVENTORY-SHAPE | The parity comparator checks the inventory keys, not their contents | Before the comparator is used again |
| PO-S3-ACQ38-RETAINED-RULE44 | The ACQ38 retained-receipt assembly command waits for its decision record | Before any use of `scripts/acq38_retained.py`; decision 0204 gives it none |
| PO-S3-T10B4A-COMMENTS | The after-go-live comments of the part A read S3L2-T10B4IMPLRD.rvD1 | After go-live, except where an entry names the box 4 re-audit |
| PO-S3-R1PUBTXTP-COMMENTS | The after-go-live comments of the R1 published-text reads | After go-live |
| PO-S3-T28N6FIX-COMMENTS | The after-go-live comments of the OI-386 fix read | After go-live |
| PO-S3-T28N6FIX-01 | The paused child has no caller-owned cleanup if an unexpected exception occurs during select, the pipe read or the /proc read | First review after the go-live |
| PO-S3-T28N6FIX-02 | The runner record and the return cite an endpoint of 253 for the runner, which ends at 252 | First review after the go-live |
| PO-S3-T27B1-RECEIPT-COMMANDS | Three browser-proof receipts describe their command in words | After go-live, at the next browser-proof run sheet |
| PO-S3-T27B1-FINAL-TREE-STEP | The run sheet's final-tree step cannot pass literally | After go-live, at the next browser-proof run sheet |
| PO-S3-T27B1-STALE-HUNK-HEADERS | Carried plant diffs keep old hunk line numbers | After go-live, at the next change of the plant ledger |
| PO-S3-T27B1-CHECKER-ONLY-GUARDS | Sixteen group M guards are proved in checker form only | After go-live |
| PO-S3-T27B1-RESTORE-TREE-CHECK | The per-restore tree check of the run template is not content-based | After go-live, at the next browser-proof run sheet |
| PO-S3-T27B1-LEDGER-LINE-CONVENTION | The plant ledger names a proof line, the failing frame another | After go-live, at the next change of the plant ledger |
| PO-S3-T27B1-LIVECHECK-LENGTH | The map spec's liveCheck is long | After go-live |
| PO-S3-T27B1-REPLAY-PORT | The parent replay driver's fixed port can be held by a concurrent whole test | After go-live |
| PO-S3-T27B1-REPLAY-RECORDS | Records defects of the box 1 parent replay jobs | After go-live |
| PO-S3-T27B1-REVERSAL-COUNT | The lint correction's return counts five answer reversals where its anchors log has six | After go-live |
| PO-S3-T27B1-SUMS-TRAILER | The lint correction's checksum list ends in its writer's exit line | After go-live, at the next build brief |
| PO-S3-T27B1-MIME-LEDGER | The two MIME plants share one ledger assertion | After go-live |
| PO-S3-T27B1-DRIVER-REPORTING | The browser-proof driver's post-command port result and crash record | After go-live, before the driver's next use |
| PO-S3-T27B1-RECEIPT-DERIVATION | The receipt tables rely on supplied classifications | After go-live |
| PO-S3-T27B1-PORT-RESERVATION | One browser port shared by concurrent launchers | After go-live |
| PO-S3-T27B1-SKILLS-RECORDS | The browser-proof returns omit the document-to-code result | After go-live |
| PO-S3-T27DELTA-READ-FORM | The delta read's summary ranges and self-check broke the read form | After go-live |
| PO-S3-RP45FIX2-F5 | Duplicated accident structural guards | After go-live |
| PO-S3-RP45FIX2-F6 | RP45 protected-path evidence correction | After go-live |
| PO-S3-RP45FIX2RD-01 | Preserve explicitly empty fixture inputs | After go-live |
| PO-S3-RP45FIX2RD-02 | Share reconciliation test setup | After go-live |
| PO-S3-G1FIX-C1 | Post-go-live code practice | After go-live |
| PO-S3-G1FIX-C2 | Post-go-live evidence corrections | After go-live |
| PO-S3-G1FIXRD-LENGTH | Post-go-live code practice | After go-live |
| PO-S3-G1FIXRD-REUSE | Post-go-live code practice | After go-live |
| PO-S3-G1FIXRD-EXITS | Post-go-live evidence correction | After go-live |
| PO-S3-G1FIXRD-ROW-SHAPE | Post-go-live evidence correction | After go-live |
| PO-S3-T28TIMINGRD-HELPER | Share the lineage-filter setup of the fetch-count tests | After go-live |
| PO-S3-GRIDFIXRD-DRAW-SKIP | Exercise the indexed grid_cell draw path in the draw-contract test | After go-live |
| PO-S3-GRIDGRAPH-CLONE-ENV | Builder clones without the engine extensions and tool folders | After go-live |
| OI-526 | The reviewed wording of the usd_current unit label (2026-12-23) | Before any display of an Atlas value |
| OI-527 | Shared or table-specific text metrics for the Atlas dictionaries (2026-12-23) | Before the dictionary text Facts are bound |
| OI-528 | The dictionary row's source version and its selected chain (2026-12-23) | Before the dictionary text Facts are bound |
| OI-529 | Any country mapping from Atlas to BACI (2026-12-23) | Only when a consumer needs it |
| OI-530 | Any product concordance from HS92 to HS17 (2026-12-23) | Only when a consumer needs it |
| OI-531 | The refusals of any later Atlas crosswalk (2026-12-23) | With the first crosswalk, if one is ever specified |
| OI-532 | The evidence-status word test accepts a missing word | The change that delivers the icon set (decision 0193) |
| OI-533 | The outline icon set stays open to later glyphs | The first glyph after pause, play and lock |
| OI-537 | The suite python-product-2 uses most of its time limit | First review after the go-live; its time is read in each whole test until then |
| OI-540 | The opening audit has a tight time limit on the hosted machine | The small build after the page change that is in work now, before the next train that adds a case to that audit |

### D. The open boxes of slice S3 (56)

| Task | Box, counted in the order of the task | Where it is met |
|---|---|---|
| S3-T03 | 4 | With the first keyed run of the live address search, after the owner opens it |
| S3-T06 | 1, 2, 3, 4, 6 | S3-T06, the sub-step on public-source fact bindings: Comtrade and the World Development Indicators |
| S3-T09 | 2 | S3-T09: the four source dates first, then a new plan for the companies of the financial centre |
| S3-T09 | 6 | The delivery of the icon set (decision 0193), after the first live release |
| S3-T10 | 4 | **Before the gate:** the closing design audit of the staged page |
| S3-T10 | 5 | The other checks run on the staged page. The box follows the first release with C37 (decision 0183) and with the population grid (decision 0216) |
| S3-T10 | 6 | **Before the gate:** the first screen of the staged page, in both languages, in the form that decision 0207 items 2 and 3 give it: the lit map, the question, its actions and the Guided story, with a retrieval date for each drawn mark in place of the single dated chip. If this form is not met, the box stays open for the first review after the go-live |
| S3-T11 | 1, 2, 3, 4 | **Before the gate:** when item 2 is settled. For the rows of item 3 this record amends the words on deferral |
| S3-T11 | 5 | S3-T11 and S3-T06: the Comtrade source (decision 0155) |
| S3-T12 | 10 | The first review after the go-live (decision 0182) |
| S3-T12 | 11 | S3-T12: the first release that holds the dated accident table |
| S3-T14 | 3, 7, 10 | The first release with C37 (decisions 0169 and 0183) |
| S3-T16 | 7, 20, 21 | The frame-rate trace on the owner's showing machine (OI-121) |
| S3-T16 | 17 | The first showing of the photorealistic mode with a key (OI-515) |
| S3-T16 | 19 | S3-T16: the first view of the imagery history |
| S3-T17 | 1 | The owner's decision on record 0188 (decision 0216) |
| S3-T18 | 3, 4 | The first generated records, from slice S4 on; the manifest part with S5-T04, the application part with S9-T01 |
| S3-T19 | 1 | The first review after the go-live: the checker reads the mounted page itself |
| S3-T19 | 3, 4 | With S3-T18 boxes 3 and 4 |
| S3-T20 | 1, 4, 5, 6, 7, 8, 9, 10, 11, 12 | After the gate, by its own text (decision 0041) |
| S3-T21 | 4 | A decision record on the hand-run workflow for the pictures, then the gallery |
| S3-T21 | 5 | Ratified time budgets and two named devices |
| S3-T23 | 1, 2, 3, 4, 5, 6, 7 | When OI-305 records that the owner holds the plan |
| S3-T24 | 8, 9 | The decision records on the credits of sources without a view, then each source with its first view |
| S3-T27 | 3 | The first release whose map files are proved on the staged page; at the latest the first review after the go-live |
| S3-T29 | 1, 2 | After the go-live, by its own trigger |

### E. The open points of the lab's report (13)

| Point, as the report names it | Number | Where it is met |
|---|---|---|
| `browser:full_question_matrix_waiting`, `packet:captures_missing`, `pixel:approved_CI_baselines_required`, `review:owner_gallery` | 4 | With S3-T21 box 4: the gallery |
| `budget:native_phone_undeclared`, `budget:native_stage_undeclared`, `budget:ratification_waiting`, `native:stage_and_phone` | 4 | With S3-T21 box 5: the time budgets and the two named devices |
| `review:native_arabic` | 1 | With S3-T21 box 4: the Arabic pictures of the gallery |
| `review:independent_maker` | 1 | **Before the gate:** the confirming read of the gate table by another maker, with the report attached |
| `prerequisite:dated_opening_chip` | 1 | **Before the gate:** with S3-T10 box 6. Decision 0207 item 2 replaced the single dated chip of the opening, so this point of the lab is out of date; it is corrected with the next change to the lab |
| `prerequisite:firms_chain` | 1 | Decision 0216 and OI-539: the first release that holds the register |
| `seal:separate_identity_not_provisioned` | 1 | S8-T12: the held-out set that its authors cannot read |

### F. Moved rows whose own time was this gate, the next whole test or a past release, or that hold failed web checks (14)

The hosted checks named here are those of the release commit `c39505891e44`: all 22 are green (PROGRESS.md, the section of this record). For a random failure that is not a cause and closes nothing (project rule 39).

Lead ruling L-7293 items 1 to 4 orders this table. The remainder of S3-T11 stands in document 14, section **S3-T11 rows moved by decision 0217**. If one of these rows fails on the release commit, or on the staged release before the switch, it stops the release again at once.

| Row | Its own time | New time | Later task | Why it is none of the five failures |
|---|---|---|---|---|
| OI-510 | The slice S3 gate, or the next change to that test file | First review after the go-live, or the next change to what it names | S3-T11 remainder: time-outs of the web tests | The case is in the suite `web-unit`, green on the release commit. The one time-out was a local run while the lint ran beside it |
| OI-516 | The slice S3 gate | First review after the go-live, or the next change to what it names | S3-T11 remainder: hosted downloads | A download that fails stops the hosted job in red before any test. It cannot make a check green that did not run |
| OI-520 | The slice S3 gate | First review after the go-live, or the next change to what it names | S3-T11 remainder: time-outs of the web tests | Seen only in the sandbox of a build, at a load of 12 to 36. The suite `web-unit` is green on the release commit |
| OI-521 | The slice S3 gate | First review after the go-live, or the next change to what it names | S3-T21 box 4 | A fault of the build sandbox. The same command passed in the lead's shell, and `web-checks` is green on the release commit |
| OI-522 | The slice S3 gate | First review after the go-live, or the next change to what it names | S3-T11 remainder: hosted downloads | As OI-516: a refused pull stops the hosted job in red before any test |
| OI-523 | The next joined whole test | First review after the go-live, or the next change to the lead's whole-test preparation | S3-T11 remainder: the lead's whole-test preparation | A missing tool ends the whole test with exit 94 before any suite. It cannot give a false pass. The preparation now also checks the digest of `pmtiles` and stops with exit 4; the row stays open, because it asks for every pinned tool and a review of its own |
| OI-525 | The slice S3 gate | First review after the go-live, or the next change to what it names | S3-T21 box 4 | What is left is the browser part of the test lab, which has no approved pictures. Table E gives the same point its place |
| PO-S3-SRCGEOM-TIMEOUT | The slice S3 gate | First review after the go-live, or the next change to what it names | S3-T11 remainder: time-outs of the web tests | The four cases are in `web-checks`, green on the release commit. The limit of 5,000 ms is unchanged |
| PO-S3-ACCREFUSE-REASON | The slice S3 gate | First review after the go-live, or the next change to what it names | S3-T12 box 11 | A test that is too tolerant about the reason of a refusal; the refusal itself works, and `test_refusal_details` compares whole refusals. The accident layer is closed in this release |
| PO-S3-T09B5-b6-check-execution | None; it holds failed web checks | First review after the go-live | S3-T11 remainder: time-outs of the web tests | The failures are from runs on earlier branch heads. The three cases are in `web-checks`, green on the release commit. Their cause under load is still not known, and the green run does not close the row |
| PO-S3-T09B5-b7-browser-load | None; it holds failed web checks | First review after the go-live | S3-T11 remainder: time-outs of the web tests | The same three cases |
| PO-S3-T26-A5-01 | None; it holds failed web checks | First review after the go-live | S3-T11 remainder: time-outs of the web tests | The imports and the selector that failed were on the branch head `b618300ddaac`, which is not in the history of main; main never held that selector, and its two imports name their files. No merged change is named, because none was needed. The time-out of the component test is not explained and stays |
| PO-S3-16-T28-TIMEOUT | The slice S3 gate, or the next change to that test file | First review after the go-live, or the next change to the S3-T28 tests; with OI-518 | OI-518, with the next change to the S3-T28 tests | The cause is measured and the fix is on main with `timeout=30` unchanged (`51f172e8b920`; read S3L2-T28BOUNDRD.rv5, APPROVED). Still not met: the child within 20 s in three runs. At a load of about 18 three profiles gave 21.44, 22.54 and 23.58 s, and three runs of the check 21.6 to 22.8 s; at low load it took 17.2 to 17.9 s. The suites that hold the test are green on the release commit |
| PO-S3-ACQ38-RETAINED-RULE44 | The first Public release, which is past | Before any use of `scripts/acq38_retained.py`; decision 0204 gives it none | A decision record of its own for `scripts/acq38_retained.py` | Neither release was made by that script. Decision 0204 gives it no authority and leaves the row open |

## Alternatives

- **Close every row before the go-live.** Rejected: the owner's order lets only five failures stop it, and item 2 holds the rows that touch one.
- **Keep the list outside the repository only.** Rejected: TST-168 asks for a decision record.
- **Close the rows under REV-42.** Rejected: decision 0179 forbids using REV-42 only to change timing, and the needs are real.

## Reversal

A later decision record that names a row or a box returns it to the slice S3 gate, with its history kept.

## Sources

- Lead rulings L-7233, L-7234, L-7292 and L-7293; the signed decision of the advisor of 2026-12-23, 21:46 Qatar time, items 1 and 5, and lead 1's acceptance at 21:49.
- Decisions 0041, 0146, 0155, 0169, 0175, 0178, 0179, 0182, 0183, 0193, 0201, 0207 and 0216.
- `OPEN_ITEMS.md`, the entry of each row; TASKS.md, slice S3; PROGRESS.md, the sections that the closing lines name.
