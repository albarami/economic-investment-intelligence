# Decision 0153: The H2 case of S2-T35 moves after go-live

| | |
|---|---|
| Status | Accepted, 2026-12-04, by the owner's choice of option (c) at 10:32 Qatar time; it counts at the slice S2 gate only once merged and confirmed on main |
| Date | 2026-12-04 |
| Owner | The owner |
| Decided by | The owner's choice of 2026-12-04 10:32, quoted below, of option (c) in the question of lead ruling L-3632 item 5; written row by row under lead ruling L-3792 item 3; independent readers from other makers judge the wording |
| Amends | [document 14](../14_IMPLEMENTATION_PLAN.md): the status row and **ENHANCEMENT BACKLOG** (a new sub-heading and its one row); [TASKS.md](../../TASKS.md): S2-T35 (the first box gains one sentence marking the H2 case as moved, with the box's words kept) and S2-T10 (one exclusion line); [OPEN_ITEMS.md](../../OPEN_ITEMS.md): new item OI-464; [custodian/data_tests/README.md](../../custodian/data_tests/README.md): one sentence after the H2 paragraph and the note on the H2 entry of the outstanding set; document 12 TST-168 and TST-280 and document 14 PLN-32, for slice S2 only and for exactly two identities, the H2 constituent of S2-T35's first box and OI-464: each counts as an item a decision record names as moved, although this record moves one case of a box rather than a whole criterion and decision 0098 does not name it (item 8; no line of document 12 is edited, and document 14 gains only the status row, the sub-heading with its introductory paragraph, and the backlog row); the gate working papers, rows C-P4 and C-P5, which are not tracked (C-P4's evidence gains one clause and its moved-items sentence is replaced; C-P5 gains two sentences; items 6 and 7) |
| Does not amend | [document 05](../05_SYNTHETIC_WORLD_AND_SIMULATION.md) section 16 "Validation scorecard" (the row of hold-out H2, its tolerance and its note), SYN-61 and SYN-62; the words of document 12 TST-165 to TST-169 and TST-280 and of document 14 PLN-32 (item 8 amends only how TST-168 and TST-280 count the two identities it names, for slice S2); document 15 REV-33 and REV-41; decisions 0055, 0085, 0098, 0113, 0146 and 0151; AGENTS.md and CLAUDE.md; any code or test |
| Purpose | Record the owner's deferral of the H2 case of S2-T35's first box from the slice S2 gate to after go-live, word for word, the way decision 0085 item 2 moved S2-T44 criterion 1, with its open item kept open and the case still failing |
| Read first | TASKS.md S2-T35; [decision 0085](0085-the-slice-s2-gate-wording-under-the-slow-work-rule.md) items 2, 4, 5, 6 and 8; document 14 PLN-32; `custodian/data_tests/README.md`; document 05 section 16 |

## Context and evidence

1. **The box.** S2-T35's first box reads: "each expected value or numeric finding of a source without an open
   licence that no committed test pins (the findings of PUB-71 among them; OI-195, OI-276) is checked by a test
   under `custodian/data_tests/` that reads the uncommitted public cache". Its card C12 part moved to S6-T13 on
   2026-11-21 (lead ruling L-1320). Its three GIS cases are ready on their confirmed recipe (merge train S2-58,
   pull request 229).
2. **The case.** The inventory `custodian/data_tests/restricted_cases.py` holds one more case, `H2`. Its source
   is the Public row `accident`, its recipe `h2_hour_counts`, and its origin is finding F2 of S2-T22 (PROGRESS.md,
   S2-T22, "What became of each finding"): the sentence on hypothesis H2 in document 05 section 16 printed a share
   counted from the records of that source, and the sentence was fixed. The case fails in the lead's shell as
   `H2:awaiting_expectation`, never as a pass, skip or xfail.
3. **Why it cannot be built.** The case needs five elements: the period, the hour predicate, the denominator, the
   weighting and the binding of the selected partition to the assembled snapshot. The data tests README says they
   "are likewise not recoverable from the supplied committed records". Lead ruling L-3632 items 2 to 4 found the
   same in the lead-only evidence. The bounded trace of 2026-12-03 established only that the research query was
   made. The search for any other authorised receipt is exhausted. No element was inferred.
4. **The question put to the owner** (L-3632 item 5). The owner had three options: (a) supply or authorise an original calculation and assembly receipt;
   (b) authorise a new, documented recipe as a fresh method under a decision record; (c) withdraw or defer H2 from
   the S2 gate with its own record.
5. **The owner's answer.** At 10:32 on 2026-12-04 the owner chose: "Move H2 after go-live (Recommended)".
   The choice was put to the owner with these words: "H2 leaves the S2 gate with its own record and moves word for
   word to the after-go-live list, the way T44 was moved. Nothing is deleted; S2 stops waiting on it."

**The rule 34 test of PLN-32: does anything before go-live use this case's result?** No. S2-T35 has no dependent
task; S2-T10's blanket dependency is a gate dependency, worded in item 9. The hold-out H2 of document 05 section 16
is a different check. The scorecard computes it at slice S4 (SYN-61) from the zone field of the accident records,
by its own tested function, and it does not read this lead-shell case, whose recipe counts the hour field.
PLN-32 allows an item that touches anything public to move only on the owner's own words. This case reads a Public
source without an open licence, and the owner's words of 10:32 are those words.

## Decision

1. **What moves.** The H2 case of S2-T35's first box moves, unticked and word for word, to document 14
   **ENHANCEMENT BACKLOG**, under a new sub-heading "Work moved by decision 0153" (item 5). It moves with the five
   elements it is owed, its bound and its plants. Release: after go-live. The rest of the first box stays in
   S2-T35. The C12 part stays with S6-T13. This record ticks nothing. Whether the rest of the box is ticked is
   decided by the gate record on that part's own evidence.
2. **What stays as it is.**
   - The case stays in the inventory with status `awaiting_expectation`. It keeps failing the lead's run as
     `H2:awaiting_expectation`, never as a pass, skip or xfail.
   - The outstanding set stays `C12-MTH-46:awaiting_routine` and `H2:awaiting_expectation`.
   - `test_restricted_outstanding_set.py` stays as it is. `h2_hour_counts` keeps its invented-input tests and
     asserts no recovered recipe.
   - The lead's command still exits one while the set is not empty.
   - No code, test, plant, bound or tolerance changes.
3. **The open item.** OI-464 is entered **OPEN**, in the words that L-3632 item 5 drafted for the owner. It
   records option (c) as taken. It closes only on evidence: the confirmed recipe and partition binding are
   implemented, and the case is ready and passes against its held expectation in the lead's shell. Option (a)
   or (b) remains the owner's route to that evidence. A move closes nothing.
4. **The design question travels with the case, unanswered** (L-3632 item 6). In document 05 section 16, the
   H2 row of the table names the accident records "zone field only", and the note under the table says the
   accident hour field "is never used". The README still lists an "hour predicate" among the missing elements. This record leaves both texts as they are
   and settles nothing about them.
5. **The backlog row.** Document 14 gains, under the sub-heading of item 1, exactly the row of the table that
   follows this item, byte for byte. Promotion of anything that run changes follows decision 0071 item 3 in full.
   The trigger is the hand-over go-live of decision 0055. No earlier gate or task depends on the row.

| Moved item | What runs there, unchanged | Open items carried | Owner role | Release |
|---|---|---|---|---|
| The H2 case of S2-T35's first box: "each expected value or numeric finding of a source without an open licence that no committed test pins (the findings of PUB-71 among them; OI-195, OI-276) is checked by a test under `custodian/data_tests/` that reads the uncommitted public cache", for case `H2` of `custodian/data_tests/restricted_cases.py` (source `accident`, recipe `h2_hour_counts`, origin S2-T22 finding F2) | The five elements are confirmed from an authorised receipt or an owner-authorised recipe: the period, the hour predicate, the denominator, the weighting and the binding of the selected partition to the assembled snapshot. They are implemented with invented-input tests and a planted wrong expected value that fails. The case then runs in the lead's shell only (AGENTS.md rule 44), with the expected value kept in the uncommitted cache and no value committed (AGENTS.md rules 13 and 14). Until then it fails as `H2:awaiting_expectation`, never as a pass, skip or xfail. The question of L-3632 item 6 (the hour predicate against the document 05 section 16 note) is answered before the recipe is built. No committed regression test, assertion or bound changes (S2-T35's last box; AGENTS.md rules 12, 36, 37 and 39) | OI-464, OPEN | Lead delivery role for the lead's data tests, with S2-T35's personas and a reviewer from another maker. It is handed over with this record to the team that takes over after go-live, as decision 0055 item 1 does for its work | release: after go-live |

6. **Checklist row C-P4** (gate checklist, section 4 "Preconditions of any slice gate"). Two changes to the
   evidence words of decision 0085 item 4, for slice S2 only:
   - After "moved word for word to the after-go-live list by decision 0085 with its open items and its row in
     document 14 **ENHANCEMENT BACKLOG**" this clause is added: ", or, for one named case of a box, moved word
     for word by decision 0153: the H2 case of S2-T35's first box, with OI-464 and its row, the rest of that
     box ticked or carried on its own evidence". No other case of a box is admitted by it.
   - The sentence "Moved at this gate: S2-T44 criterion 1 only." becomes: "Moved at this gate: S2-T44
     criterion 1 (decision 0085 item 2) and the H2 case of S2-T35's first box (decision 0153)."
   The check and the rest of the row keep their words, including any wording a later record added.
7. **Checklist row C-P5** (same section). Two sentences are added after the decision 0085 item 5 words: "Carried
   open by decision 0153, with its entry line: OI-464 (moved with the H2 case of S2-T35's first box). No other
   item is carried by decision 0153." The rest of the row keeps its words.
8. **How the slice S2 gate counts the move.** At slice S2, TST-168 names decision 0098 **Box carry ledger** and
   its item 5 as "the only additional carries", and TST-280 speaks of a criterion moved word for word; neither
   names one case of a box. For slice S2 only, as decision 0146 item 4 amended the counting of TST-168 and TST-280
   for its named carries and decision 0151 item 4 for OI-436, this record amends that counting for exactly two
   identities: the H2 constituent of S2-T35's first box and OI-464. Only once this record is merged and confirmed
   on main is the H2 constituent excluded from the task-completion condition of TST-165 and OI-464 from the
   open-item closure condition of TST-168, as TST-280 excludes a moved criterion and the open items its record
   names. Every other constituent of S2-T35's first box, and every other item, check and condition of TST-165 to
   TST-169 and TST-280, stays as written. No line of document 12 or document 15 is edited: REV-33 and REV-41
   already read "except as TST-168 states". The gate record lists the moved case, OI-464, the backlog row and the
   owner role, and never records them as closed.
9. **S2-T10.** S2-T10 gains one line beside the decision 0085 exclusion, in the same form as its sibling lines:
   "Exclusion under decision 0153 item 9: the H2 case of S2-T35's first box and OI-464 are outside this task's blanket dependency and its criteria 3 and 4. No other item leaves this task." Criteria 1 to 4 keep their words.
10. **The gate count.** S2-T35 #1 leaves the open S2 gate boxes only when this record is effective on main. Until
    then the count of the main branch stays at 26 (lead ruling L-3792 item 3).

## Comparison with decision 0085 item 2

| Point | Decision 0085 item 2 (S2-T44 criterion 1) | This record (the H2 case of S2-T35 box 1) |
|---|---|---|
| What moves | A whole criterion | One case of a box; the rest of the box stays, as when the C12 part moved to S6-T13 |
| Why | Slow measurement work that nothing before go-live needs | Five elements that no authorised record holds; the move rests on the owner's own words, which PLN-32 requires for an item touching anything public |
| Rule 34 test | No dependent before go-live | No dependent before go-live; the document 05 hold-out H2 is a different check and does not read this case |
| Condition | Applied only if the running measurement round did not settle the criterion | Unconditional, by the owner's choice |
| Open items | OI-319, OI-341 and PO-S2-129, existing, kept OPEN | OI-464, new, entered OPEN |
| State while moved | No standing failing test | The case stays in the inventory and keeps failing as `H2:awaiting_expectation` in the lead's shell |
| Where it goes | ENHANCEMENT BACKLOG, "Slow work moved by decision 0085" | ENHANCEMENT BACKLOG, "Work moved by decision 0153" |
| Gate rows | C-P4 and C-P5 named; TST-168, TST-280, REV-33 and REV-41 reworded | C-P4's evidence gains one clause naming the single moved case and its moved-items sentence is replaced; C-P5 gains two sentences; the counting of TST-168 and TST-280 is amended for slice S2 and these two identities only (item 8), as decisions 0146 and 0151 did, with no line of documents 12 or 15 edited |
| S2-T10 | Exclusion line | Exclusion line |
| Owner role and release | Lead delivery role; after go-live | Lead delivery role for the lead's data tests; after go-live |
| Ticked or closed | Nothing | Nothing |

## Value lost

The case is moved, not dropped, and runs later at the same depth, with the same bound and the same plants.
Stated plainly for the interval: until that run, no lead-shell test pins the research finding behind the
document 05 section 16 note on the accident hour field. The note's rule that the hour field is never used for H2 stands as
written, and so do the hold-out H2 and its tolerance. No figure is released on this case. The release conditions
of the accident row (OI-275 and OI-309) are unchanged.

## Unchanged

Every check, test, plant, bound, time limit and tolerance (AGENTS.md rules 12, 36 and 37). The six required
hosted checks, another maker's APPROVED and the lead's whole test on the exact merge result (rule 33). Rule 39.
Document 05 section 16, SYN-61 and SYN-62. The words of TST-165 to TST-169, TST-280, REV-33, REV-41 and PLN-32;
only the slice S2 counting of the two identities of item 8 changes. Decisions 0055, 0085, 0098, 0113, 0146 and 0151. No command is added by this record.

## Files this record's change must touch

- `docs/decisions/0153-s2-t35-case-h2-moved-after-go-live.md` (this record) and the decision index of `docs/README.md`.
- `docs/14_IMPLEMENTATION_PLAN.md`: the status row and **ENHANCEMENT BACKLOG** (the sub-heading and the row of item 5).
- `TASKS.md`: S2-T35 (one sentence after the first box's C12 sentence; the box's words kept) and S2-T10 (the exclusion line of item 9).
- `OPEN_ITEMS.md`: new item OI-464. No earlier line is rewritten.
- `custodian/data_tests/README.md`: one sentence after the H2 paragraph, and the note on the H2 entry of the outstanding set. The entry itself and the set are unchanged.
- The gate working papers (rows C-P4 and C-P5), which are not tracked.
- Not touched: AGENTS.md, CLAUDE.md, document 05, documents 12 and 15, `PROGRESS.md` (the gate record appends its own rows), and any code or test.

## What would change this decision

- An authorised original calculation and assembly receipt (option (a)), or an owner-authorised new recipe under its
  own record (option (b)), arriving before go-live. The case would then be built under that record and could return
  to the gate of the slice that takes it.
- A task, release step or reader before go-live that is found to read this case's result. The case would then
  return to the background, to be picked up before that dependent starts.

## Sources

- TASKS.md, **S2-T35 — Values without an open licence, pinned in the lead's data tests**, and **S2-T10 — Review follow-up for slice S2**.
- `custodian/data_tests/README.md`, the H2 paragraph and the outstanding-set list; `custodian/data_tests/restricted_cases.py`, case `H2`; `custodian/tests/test_restricted_outstanding_set.py`.
- PROGRESS.md, S2-T22, "What became of each finding", finding F2.
- Document 05 section 16, **Validation scorecard**, the row of hold-out H2 and its note.
- Decision 0085, items 2, 4, 5, 6 and 8, and its **Files this record's change must touch**; document 14 PLN-32 and **ENHANCEMENT BACKLOG**.
- Decision 0146 item 4 and decision 0151 item 4, for the slice S2 counting model; document 12 TST-165, TST-168 and TST-280.
- Lead rulings L-3632 (items 2 to 6) and L-3792 (item 3); the owner's choice of 2026-12-04 10:32, as relayed by the observer.
