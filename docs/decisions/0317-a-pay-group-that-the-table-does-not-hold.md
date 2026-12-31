# Decision 0317: A pay group that the table does not hold

| | |
|---|---|
| Status | Accepted by the main advisor on 2026-12-31, on the text of `41eccb0cb6cf`, for the fixed ordered construction of a wider group alone: exact groups and original medians kept, nothing interpolated between groups, the spread only, marked ASSUMED, no partial run and no search led by the fit. It takes effect when this change is on the base branch. A missing series without a confirmed parent stays refused; that mapping is not given here. No real use |
| Date | 2026-12-30 |
| Owner | Project proposal |
| Amends if accepted | Decision 0051 item 3, only for a wholly absent spread group; its repetitions in document 05 SYN-28 and TASKS.md S4-T03 |
| Does not amend | Decision 0051 items 1, 2 and 4 to 8; decision 0241; any privacy rule, test, gate, floor, rank, target or tolerance |
| Purpose | State a rule that a later pay build can follow for an absent group |
| Read first | Decision 0051 items 1 to 8; decision 0241 items 2, 7 to 10; document 05 SYN-28 and SYN-91; TASKS.md S4-T03 |

## Context

Decision 0051 item 3 refuses a needed spread group that is absent. It leaves a later fallback to an explicit decision. The direction of 30 December 2026 is to use the nearest wider group and mark that use as assumed. This record proposes the exact rule. It has not been accepted or independently approved.

No real table or declaration was read. Whether the table holds wider groups is **NOT KNOWN** here. All examples below are invented. No program, test or rule in force changes with this proposal.

## Decision proposed

1. **Absent means no rows for either measure.** The key is occupation group, actual employer activity and complete December employer headcount band. A group is absent only when the table has no spread row for that key in basic or net. Rows of measure `mean` do not supply a spread. They do not turn absence into coverage.

   A present row with an empty or suppressed amount is not absence. It still refuses `PAY_SPREAD_UNAVAILABLE`. A group with just one measure is not absence. It still refuses `PAY_SPREAD_UNAVAILABLE` for the missing series. A missing declared percentile, a duplicate, a falling quantile or an unsupported unit still refuses `PAY_SPREAD_INVALID`. A partial series cannot borrow its missing parts. Existing validation and its refusal order stay. No present fault is reclassified as an absent group to reach a parent.

2. **A parent is a series that the table supplies.** The adjacent declaration must name its wider scope and its link to the needed group. The same occupation group with all size bands of that activity is one possible parent. It is not known whether such a series exists in the real table.

   A parent covers the whole child scope. It has the same pay meaning, unit, period, population and declared percentiles as the child needs. Its declared percentile method must match too. It supplies a complete valid series for basic and net. Its amounts are positive and do not fall as the percentile rises. Both endpoints are present. A parent candidate is one declared wider key, not one row per percentile. Many percentile rows for that one key are normal.

   Nobody creates a parent by adding amounts, averaging, pooling percentiles or choosing a neighbour. Another single size band, activity or occupation group of the same width is a sibling. A sibling is never a parent. The pooled keys of the original salary-level cells do not supply a spread parent.

3. **Use this one order, fixed before a run.** Check the exact group first. A complete valid exact group uses its own series. It has no assumed-parent mark. Only a wholly absent exact group enters the order below. The scopes are nested. There are no other steps.

   - **Step 1:** the same occupation group and activity, across all four size bands. This keeps both occupation and activity and drops only the size split.
   - **Step 2:** the same occupation group, across all activities and all four size bands. This keeps occupation when the activity spread is absent.
   - **Step 3:** all occupation groups, all activities and all four size bands of the same covered private population. This drops the last split. It is the widest admitted scope.

   These are logical scopes, not guessed labels in a table. Only the table's own series, named as such in the confirmed declaration, can fill a step. An intermediate size pool or activity subset is outside this list. No subset is chosen because it fits better.

   At a step with no supplied candidate, note that absence inside the build and try the next step. Take the first step with exactly one complete valid basic-and-net pair. Both measures always come from that one parent. Do not combine a basic series at one step with a net series at another.

   A supplied parent with an empty or suppressed amount stops with `PAY_SPREAD_UNAVAILABLE`. A supplied parent with a missing measure stops with the same code. A partial, duplicate or falling series stops with `PAY_SPREAD_INVALID`, as does an unsupported unit. A parent with unconfirmed meaning or mapping cannot be used; decision 0241 item 9 keeps `unconfirmed_mapping`. None of these faults is skipped to reach a higher step. Skipping would hide a fault and choose a different spread after seeing the input.

   Two supplied parent keys at one step are a tie. A tie is a gap and stops with `PAY_SPREAD_UNAVAILABLE`. Do not rank the candidates, pick one by label or go to a higher step. A candidate must be unique before its amounts can make it the chosen parent.

4. **No parent is a gap, not a fit pass.** There are two honest forms:

   - Refuse the build with `PAY_SPREAD_UNAVAILABLE`, as today. No new reference or coverage artifact is published. The stock and its exact targets stay intact. The required covered-job population is unchanged. There is no completed covered-job count or new exact-median claim for that refused build.
   - Leave the jobs of that group without a reference and count them as uncovered. The count of jobs with a reference falls by those jobs. Their exact original-cell medians are then not proved over the original population. A median over the jobs left is a different check. Even if its amount matches, it does not prove the required median.

   The second form conflicts with decision 0051 items 1 and 5. Missing spread is not a new job exclusion. Item 7 also requires reference keys to equal covered keys. The complete stock today has a target for each job, as `reference._prepare` checks. This proposal recommends and permits only the first form. No parent, or a tie, refuses the whole build. No job is dropped and no target is changed.

5. **Mark assumed use only inside the build.** The mark is `ASSUMED`. It stands in the reference's internal checks file and in the internal coverage report. For each used step, each report holds only that mark, the step and the count of jobs given that step's spread. Each job counts once, at its chosen step. These counts do not reduce the count of covered jobs. The exact group has no parent-step count.

   No group name is paired with a value. No amount, target, percentile value or residual goes into these reports. No person key or table group label goes there. These reports stay in the custodian vault. They do not enter a repository, fixture, brief, log, error or release. Outside the sandbox, decision 0241 permits only its safe result. No assumed-coverage word is added to a screen, under decision 0035. The mark is not an evidence status or a claim of fit.

   Today's closed reference checks have only `check_id`, `tolerance_ref` and `passed`. This text adds no field to them. A later implementation must supply closed internal reports with the same privacy checks. It must keep the current artifact checks and key equalities. It may not put these counts into today's release or logs.

6. **Only the spread is borrowed.** Use the parent's percentiles as the table supplies them. Do not recalculate or pool them. Shared basic/net ranks are still assigned within the original needed spread group. Do not pool jobs across child groups for ranks. Keep the canonical job order, seeded permutation, exact interpolation and flat tails.

   The wider group never supplies the child's level. Compatible Public means still lead at their supported grain before repair. The original cell's exact net median is repaired last. It stays exact under the unchanged `rounded_median` check. Net is basic plus allowances plus overtime minus deductions. Part B still proves that identity. The basic floor, source-floor conflicts, ranks, tolerances, F11 to F13, decision 0241 and every privacy rule stay.

   S4-T12 must fix its fit criteria before a run, including how it checks assumed spread use. Decision 0062's pay-spread rule is unchanged. A successful median repair is no spread or mean pass. A parent that fails the final fit does not trigger a new search. No criterion is changed after seeing a result.

7. **Use waits for all prerequisites.** Another maker must read this record independently. The record must be accepted before code uses it. The adjacent declaration must name the supplied wider groups and their scopes in a confirmed form. It must also state the pay meaning and percentile method and who confirmed them, as S4-T03 requires. The invented cases below and the unchanged guards must be green in the later implementation, with planted faults for every refusal.

   Decision 0241 item 2 closes the declaration's fields. Item 9 gives no new form for pay confirmation. This proposal adds no field or file and admits no reader. Do not insert wider-group fields into that closed shape. If the required words cannot be expressed in an admitted form, use stays blocked until a separate accepted decision admits that form. An unconfirmed mapping still refuses under item 9. No real file is opened to resolve this question here.

   Today's `levels.spread_series` has no parent route. `spec.size_classes` knows only the four bands: micro, small, medium and large. An unknown size label refuses `PAY_CELL_MAPPING`. A later build needs an explicit parent representation and tests. Mapping an all-size row to one band is forbidden. Acceptance of this paper alone does not make that code exist.

## Invented examples

Each row is an invented case. Each mentioned series has the declared meaning and both valid measures unless the row says otherwise. Each parent is supplied by the invented table and named by its invented declaration. The table tests the proposed rule, not today's unmodified implementation.

| Case | What the table holds | What the rule gives |
|---|---|---|
| C01: the exact group is there | A whole valid basic-and-net pair at the needed key; also a good parent | Use the exact group. No parent is used and no `ASSUMED` count is added. |
| C02: absent, one parent at step 1 | No row for either measure at the needed key; one valid pair at step 1 | Use step 1 for both measures. Mark `ASSUMED` for its jobs. The full three-person arithmetic is below. |
| C03: first step absent, second there | No exact rows and no step 1 rows for either measure; one valid step 2 pair | Use step 2 for both. Mark `ASSUMED` at step 2. |
| C04: sibling, no parent | No exact rows; a pair for another single size band; no listed parent | Ignore the sibling. The gap refuses `PAY_SPREAD_UNAVAILABLE`. |
| C05: suppressed exact group | An exact row has a suppressed amount; a good step 1 parent is there | Refuse `PAY_SPREAD_UNAVAILABLE`. The group is present and no parent is tried. |
| C06: suppressed first parent | No exact rows; step 1 has a suppressed amount; step 2 has a good pair | Refuse `PAY_SPREAD_UNAVAILABLE` at step 1. Do not skip it. |
| C07: one exact measure absent | A whole basic series at the exact key, no net row, and a good parent | Refuse `PAY_SPREAD_UNAVAILABLE`. Do not take net from the parent. The reverse case has the same result. |
| C08: two parent candidates | No exact rows; two distinct supplied keys both declared for step 1 | A tie is a gap. Refuse `PAY_SPREAD_UNAVAILABLE`. Neither is selected. |
| C09: no parent | No exact rows; no series at any of the three parent steps | Refuse `PAY_SPREAD_UNAVAILABLE`. Publish no partial reference. |
| C10: parent quantiles fall | No exact rows; the first supplied parent has falling net quantiles; a later parent is good | Refuse `PAY_SPREAD_INVALID` at the supplied parent. Do not skip it. |
| C11: parent level is far away | No exact rows; one step 1 pair whose net level is far from the original cell's declared median | Use its spread only. Mark `ASSUMED`. Repair to the original exact net median. The full three-person arithmetic is below. |
| C12: incomplete exact series | One declared percentile is missing from a present exact basic series; a good parent is there | Refuse `PAY_SPREAD_INVALID`. Do not fill the hole from a parent. |
| C13: empty exact amount | One exact amount is empty; a good parent is there | Refuse `PAY_SPREAD_UNAVAILABLE`. Empty is not absent. |
| C14: duplicate exact percentile | The exact key has a repeated percentile for one measure; a good parent is there | Refuse `PAY_SPREAD_INVALID`. No parent is tried. |
| C15: first two steps absent | No exact rows; steps 1 and 2 have no rows for either measure; step 3 has one valid pair | Use step 3 for both measures. Mark `ASSUMED` at step 3. |
| C16: incomplete first parent | No exact rows; step 1 has basic only; step 2 has both measures | Refuse `PAY_SPREAD_UNAVAILABLE`. Do not combine the steps. |

### Worked arithmetic for C02

The three invented people are in one original level cell and one needed spread group. That group is wholly absent. One supplied step 1 parent is valid. The invented rank permutation leaves the people in the order shown. Basic and net share those ranks. There is no admitted Public mean to scale in this small example.

Each amount below is invented, in QAR/month. The example floor has the same amount as the existing floor. It is not a new rule or a new floor. Percentiles, ranks and interpolation weight are dimensionless. Fractions are exact.

At the first rank use the lower endpoint. At the last rank use the upper endpoint. At the middle rank subtract the lower percentile, then divide by the percentile interval. Multiply that weight by the difference of the endpoint amounts and add the lower amount. Do this for basic and net. Apply the existing floor and half-even money rounding to basic. Sort the net candidates. Subtract their central value from the original target to get the shift. Add it to each net candidate. Round half-even at the declared quantum, then pin the central amount to the target. Check the repaired median last.

```text
C02.people: 3
C02.percentiles: 1/10, 9/10
C02.ranks: 0, 1/2, 1
C02.middle_weight: (1/2 - 1/10) / (9/10 - 1/10) = 1/2
C02.quantum: invented 1 QAR/month
C02.basic_endpoints: invented 1000 QAR/month; invented 1005 QAR/month
C02.net_endpoints: invented 1100 QAR/month; invented 1105 QAR/month
C02.basic_interpolated: invented 1000 QAR/month; invented 2005/2 QAR/month; invented 1005 QAR/month
C02.net_interpolated: invented 1100 QAR/month; invented 2205/2 QAR/month; invented 1105 QAR/month
C02.basic_floor: invented 1000 QAR/month
C02.basic_final: invented 1000.00 QAR/month; invented 1002.00 QAR/month; invented 1005.00 QAR/month
C02.net_center: invented 2205/2 QAR/month
C02.net_target: invented 1110 QAR/month
C02.net_shift: invented 1110 QAR/month minus invented 2205/2 QAR/month = invented 15/2 QAR/month
C02.net_shifted: invented 2215/2 QAR/month; invented 1110 QAR/month; invented 2225/2 QAR/month
C02.net_rounded: invented 1108.00 QAR/month; invented 1110.00 QAR/month; invented 1112.00 QAR/month
C02.net_repaired: invented 1108.00 QAR/month; invented 1110 QAR/month; invented 1112.00 QAR/month
C02.net_median: invented 1110 QAR/month
```

### Worked arithmetic for C11

The setup, rank order, basic series and original cell target are the same as C02. Only the invented parent's net endpoints change. The table supplies those endpoints; nobody makes them from C02. Interpolate them by the same weight. Compute the shift from this cell's target, not from a parent target. The shift is negative here. All shifted net amounts remain positive. Round half-even, pin the centre and check the exact median. The parent level does not replace the original target.

Each amount in this block is invented, in QAR/month. Ranks and weights are dimensionless. Both worked cases prove only the arithmetic of interpolation and median repair. Neither claims a spread or mean fit pass. A failure of an unchanged fit check still stops world acceptance.

```text
C11.people: 3
C11.percentiles: 1/10, 9/10
C11.ranks: 0, 1/2, 1
C11.middle_weight: (1/2 - 1/10) / (9/10 - 1/10) = 1/2
C11.quantum: invented 1 QAR/month
C11.basic_endpoints: invented 1000 QAR/month; invented 1005 QAR/month
C11.net_endpoints: invented 5100 QAR/month; invented 5105 QAR/month
C11.basic_interpolated: invented 1000 QAR/month; invented 2005/2 QAR/month; invented 1005 QAR/month
C11.net_interpolated: invented 5100 QAR/month; invented 10205/2 QAR/month; invented 5105 QAR/month
C11.basic_floor: invented 1000 QAR/month
C11.basic_final: invented 1000.00 QAR/month; invented 1002.00 QAR/month; invented 1005.00 QAR/month
C11.net_center: invented 10205/2 QAR/month
C11.net_target: invented 1110 QAR/month
C11.net_shift: invented 1110 QAR/month minus invented 10205/2 QAR/month = invented -7985/2 QAR/month
C11.net_shifted: invented 2215/2 QAR/month; invented 1110 QAR/month; invented 2225/2 QAR/month
C11.net_rounded: invented 1108.00 QAR/month; invented 1110.00 QAR/month; invented 1112.00 QAR/month
C11.net_repaired: invented 1108.00 QAR/month; invented 1110 QAR/month; invented 1112.00 QAR/month
C11.net_median: invented 1110 QAR/month
```

## Amended passages

**PROPOSED TEXT ONLY.** The three source files are unchanged. These passages take effect only after acceptance and the prerequisites of item 7. The old words are quoted exactly from the repository. Each quoted SYN-28 row has one leading space as a quote indent. Remove that space to recover the exact row bytes. This keeps the document check from reading it as a new requirement definition. The unchanged parts are included so that the proposed replacements are complete.

### Decision 0051, item 3

Old words:

```markdown
3. **Declared-quantile construction replaces the log-normal December construction.** Require one unambiguous, non-suppressed series for each needed spread group and each basis, with declared quantiles and both endpoints. Absent or suppressed rows refuse `PAY_SPREAD_UNAVAILABLE`; duplicates, descending quantiles, missing endpoints or unsupported units refuse `PAY_SPREAD_INVALID`. There is no fallback to `wage.within_cell_sigma`, neighbouring cells or pooled percentiles. A later fallback needs an explicit ruling, labelled assumed coverage and pre-run fit criteria (PLAN-A2 Q2).

   Assign evenly spaced ranks within each spread group, permuted by its stream over canonically sorted jobs; a singleton uses the middle rank. Basic and net use shared ranks. Interpolate between declared quantiles in exact rational arithmetic, with flat tails at the endpoints. After item 1's mean scaling, sort net candidates within each original level cell, shift by target minus the exact central median, round to declared monetary precision with half-even ties, then pin the central value for an odd count or both central values for an even count to the target. Repair net medians last and require the unchanged `rounded_median` equality. Refuse non-positive or unrepresentable reference output as `PAY_REFERENCE_DOMAIN`. Refusal does not prove that no alternative construction can fit the targets. These are adopted construction assumptions, not source properties (PLAN-A2 Q2, A1–A2).
```

Proposed new words:

```markdown
3. **Declared-quantile construction replaces the log-normal December construction.** Require one unambiguous, non-suppressed series for each needed spread group and each basis, with declared quantiles and both endpoints. A wholly absent group may use one supplied, declared wider group only under decision 0317 items 1 to 7, after its prerequisites pass. Both measures must come from the same parent, in its fixed order, with internal `ASSUMED` coverage. If there is no valid unique parent, the build refuses `PAY_SPREAD_UNAVAILABLE`. A present group with an absent measure, or an empty or suppressed amount, still refuses `PAY_SPREAD_UNAVAILABLE`; duplicates, descending quantiles, missing endpoints or unsupported units refuse `PAY_SPREAD_INVALID`. There is no fallback to `wage.within_cell_sigma`, neighbouring cells or pooled percentiles. No other fallback is allowed. Pre-run fit criteria remain required (PLAN-A2 Q2; decision 0317).

   Assign evenly spaced ranks within each spread group, permuted by its stream over canonically sorted jobs; a singleton uses the middle rank. Basic and net use shared ranks. Interpolate between declared quantiles in exact rational arithmetic, with flat tails at the endpoints. After item 1's mean scaling, sort net candidates within each original level cell, shift by target minus the exact central median, round to declared monetary precision with half-even ties, then pin the central value for an odd count or both central values for an even count to the target. Repair net medians last and require the unchanged `rounded_median` equality. Refuse non-positive or unrepresentable reference output as `PAY_REFERENCE_DOMAIN`. Refusal does not prove that no alternative construction can fit the targets. These are adopted construction assumptions, not source properties (PLAN-A2 Q2, A1–A2).
```

### Document 05, SYN-28

Old words:

```markdown
 | SYN-28 | December pay reference under [decision 0051](decisions/0051-the-december-pay-reference.md) items 1–4: exact original-cell private net medians remain the level, repaired last with unchanged `rounded_median`; compatible Public means lead distinct mean targets at their own grain before repair and are remeasured afterwards, incompatible means remaining a gap. Replace the log-normal basic/cell-mean construction with shared-rank interpolation between declared basic and net quantiles in exact rational arithmetic, with flat tails, using decision 0036 salary spreads by occupation group, actual activity and complete December employer headcount band. Basic is floored at `wage.minimum`; retain a below-floor basic 10th percentile as a conflict for S4-T12. Named refusals have no sigma, neighbouring-cell or pooled-percentile fallback. Keep the occupation-mean ordering against `wage.mean_by_occupation`, evaluated by S4-T12 under decision 0051 item 6; no median overwrite to impose that order. | exact median and planted guards in S4-T03 Part A2; spread/mean fit and unchanged F11 to F13 in S4-T12 |
```

Proposed new words:

```markdown
 | SYN-28 | December pay reference under [decision 0051](decisions/0051-the-december-pay-reference.md) items 1–4: exact original-cell private net medians remain the level, repaired last with unchanged `rounded_median`; compatible Public means lead distinct mean targets at their own grain before repair and are remeasured afterwards, incompatible means remaining a gap. Replace the log-normal basic/cell-mean construction with shared-rank interpolation between declared basic and net quantiles in exact rational arithmetic, with flat tails, using decision 0036 salary spreads by occupation group, actual activity and complete December employer headcount band. Basic is floored at `wage.minimum`; retain a below-floor basic 10th percentile as a conflict for S4-T12. Named refusals have no sigma, neighbouring-cell or pooled-percentile fallback. For a wholly absent spread group only, decision 0317 items 1 to 7 permits one supplied, declared wider parent in its fixed order after its prerequisites pass, with both measures from that parent and internal `ASSUMED` coverage; the build refuses if there is no valid unique parent, and a present incomplete, empty, suppressed or invalid group keeps its refusal. Keep the occupation-mean ordering against `wage.mean_by_occupation`, evaluated by S4-T12 under decision 0051 item 6; no median overwrite to impose that order. | exact median and planted guards in S4-T03 Part A2; spread/mean fit and unchanged F11 to F13 in S4-T12 |
```

### TASKS.md, S4-T03, decision 0051 amendment line

Old words:

```markdown
- Amendment ([decision 0051](docs/decisions/0051-the-december-pay-reference.md) items 1–8): [ ] Part A2 constructs December basic/net references from declared salary spreads, retaining exact original-cell net medians repaired last and compatible Public means at their own grain; basic meets `wage.minimum`, below-floor source quantiles remain conflicts, and no sigma or neighbouring/pooled-percentile fallback is allowed; reviewed activity/job coverage and named population refusals preserve the December stock; [ ] plant every guard, including non-positive shifted net, removed exact-cell members, missing CSV keys and unknown nested metadata; [ ] S4-T12 judges spread and mean fit with pre-run criteria and unchanged F11–F13 targets/tolerances, never a Part A2 fit pass; Part B and decision 0050 remain unchanged by decision 0051.
```

Proposed new words:

```markdown
- Amendment ([decision 0051](docs/decisions/0051-the-december-pay-reference.md) items 1–8): [ ] Part A2 constructs December basic/net references from declared salary spreads, retaining exact original-cell net medians repaired last and compatible Public means at their own grain; basic meets `wage.minimum`, below-floor source quantiles remain conflicts, and no sigma or neighbouring/pooled-percentile fallback is allowed; for a wholly absent spread group only, decision 0317 items 1 to 7 permits one supplied, declared wider parent in its fixed order after its prerequisites pass, with both measures from that parent and internal `ASSUMED` coverage; the build refuses if there is no valid unique parent, and a present incomplete, empty, suppressed or invalid group keeps its refusal; reviewed activity/job coverage and named population refusals preserve the December stock; [ ] plant every guard, including non-positive shifted net, removed exact-cell members, missing CSV keys and unknown nested metadata; [ ] S4-T12 judges spread and mean fit with pre-run criteria and unchanged F11–F13 targets/tolerances, never a Part A2 fit pass; Part B and decision 0050 remain unchanged by decision 0051.
```

The separate S4-T03 open-row clause still requires a declared percentile method, pay meaning, missing-group rule and their confirmations before the first pay step. No box is ticked by this proposal.

## Consequences and open points

- This proposal permits no partial build for an unresolved spread group. A parent can keep the original population intact only if every later check passes.
- The wider-group order is a construction assumption. It is fixed here before any run. A different order needs another decision; a poor fit never selects a new order.
- Real parent availability and an admitted form for its declaration remain unproved. No real input, current code change, passed fit, acceptance or independent approval is claimed.
- A later implementation keeps the old guards and adds the exact-group, parent, tie, no-parent, reporting and declaration cases above. It tests both measures, input reordering, unchanged stock bytes, exact medians and every privacy boundary. Each fault has its own specific refusal. It must also test that a final fit failure does not start a new parent search.
- This paper and its index row can be removed to return to the prior text. No running application or release changes.

## Sources

- [Decision 0051](0051-the-december-pay-reference.md), items 1 to 8: present spread refusals, exact original-cell medians, coverage, ranks and fit ownership.
- [Decision 0241](0241-what-the-world-build-may-read-of-the-owners-calibration-set.md), items 2, 7 to 10: closed declaration, sandbox, confirmations and private reporting limits.
- [Decision 0035](0035-what-the-audience-sees-names-no-data-origin-and-the-backend-marks-it.md), items 1 to 4: no origin word on the screen and explicit backend lineage.
- [Decision 0062](0062-the-tolerances-of-the-calibration-fit.md), pay-spread rule; [document 05](../05_SYNTHETIC_WORLD_AND_SIMULATION.md), SYN-28, SYN-91 and F11 to F13; [TASKS.md](../../TASKS.md), S4-T03.
- [Pay arithmetic](../../custodian/src/eii_custodian/worldgen/wages/levels.py), `spread_series`, `interpolate`, `money` and `repair_median`; [reference builder](../../custodian/src/eii_custodian/worldgen/wages/reference.py), `_prepare` and `_candidate`; [calibration values](../../custodian/src/eii_custodian/worldgen/calibration/values.py), `rounded_median`. These define the current behavior used for the arithmetic proof.
- The direction of 30 December 2026, as supplied with this proposal's task brief. No external source or real calibration value was used.
