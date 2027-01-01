# Decision 0328: Companies whose registered location has no base cell

| | |
|---|---|
| Status | Proposed, 2026-12-31. It takes effect when it is accepted and merged, after a security review by a maker other than its writer. Until the protections that it names are built and in force, every protected build with such a company refuses |
| Date | 2026-12-31 |
| Owner | Lead 2 |
| Scope | [TASKS.md](../../TASKS.md) S4-T19 and the part of [OPEN_ITEMS.md](../../OPEN_ITEMS.md) OI-166 on register companies |
| Amends | When accepted: [decision 0240](0240-the-companies-of-the-invented-world.md) item 4 and its tests, the application of decisions 0022 items 4 and 5 and 0138 to these companies, and the passages below. This record changes no passage by itself |
| Does not amend | Decision 0030 items 2, 10 and 12; Public-only releases; PRV-11; every disclosure threshold, tolerance, attack size and freeze condition |
| Purpose | Say how a protected release treats a register company without a place on the grid, so that no person, job or wage is lost and no company can be found by subtraction |
| Read first | Documents 03 sections 6 and 7, 05 sections 6 to 8 and 12, 06 sections 3 to 10 and 13, 12 TST-188 and TST-222; decisions 0138, 0220, 0240, 0244, 0245 and 0298 |

## Context

A location can be unknown even when the register has a point. Only the stored index or its stored parent can own the point. A company without a cell can still have staff, wages and valid homes in the invented world (decisions 0030 items 2 and 12 and 0240 item 4). SYN-11 requires a cell for every establishment. PRV-11 requires a valid cell for every contributor. The distinction matters. An establishment can exist without becoming a geographic contributor.

PRV-15 and PRV-29 already make a national figure the sum of its published parts. Adding a missing group only at the top would expose it by subtraction. Even two correctly added totals can give it away when all the jobs in one total also appear in the other. A Public key and dates can name the only company left. Neither a blank employee count nor rounding solves that problem (PRV-03, PRV-112 and PRV-113).

## Proposed decision

1. **Keep both cases.** For each applicable month the build must keep every company that exists under SYN-72. It must distinguish an absent point from a valid point without an index owner before the two become the same empty cell in the feed. The two counts and their population must reconcile in the vault. A partial point, inconsistent source evidence, a non-null cell outside the frame or an unexplained blank must refuse. DAT-24 must include all active establishments, including those with blank licence status, at the unchanged minimum of 98% resolved. No coordinates or new company attribute may enter a synthetic record.

2. **Admit by basis.** Resolve identity, group, time and pay before geographic eligibility. Keep every job, the checked spell's worksite basis, the selected residence attachment and the two pay measures in the vault. Retain the link to the selected job for both wages. Never read a missing projected wage as zero. A null registered cell excludes the establishment from the register population and every one of its jobs from workplace counts, wages, sides, occupational breakdowns, supported pairs and destination weights. It does not establish whether a job was deployed. A valid selected home must enter the ordinary residence population. Keep the highest-net attachment even if its employer has no cell. Never count an alternative job in its place. A person with no usable home must remain in coverage and in the audit without a home leaf. The prohibition on invented workplaces governs these firms even under the separately supported work-cell path of decision 0138. A claim for a new independent source would require a further record.

3. **Do not create a residual category.** Add no cell, root, area, remainder, split, `other` category, national adjustment, special suppression unit or subtotal for a missing location. Each permitted leaf must have all its ordinary contributors and pass the same tests on the true monthly population, including employer-group removal, before one treatment under PRV-24 to PRV-46 and PRV-110. A country's or municipality's figure must have exactly the same scope as the sum of the published covering leaves of that family. A published remainder counts once there and never in a snapped area. Never add a municipality row to its own children. Apply PRV-55 to the unreleased bills behind an index. Preserve titles, coverage, exclusions and provenance at the point of use. No direct or indirect count or bill for missing workplaces may be added in an export, receipt, report, coverage figure or denominator.

4. **Withhold the count where the unit is missing.** A Public card key with attached employment in one or more complete months of the window must keep exactly one list row, for the last complete month. Use the authorised last-month registered location for that key, including its Public null state. A company without a cell there must have a null employee count and `NO_REGISTERED_UNIT`. It is not in an area list. For a placed company apply PRV-125, including `CARRIED_FORWARD` when required. A company without attached employment in the window has no Protected row. Public cards and DAT-164 events stay available on their existing terms. No field may distinguish why a cell was missing in a Protected row. Never use a withheld number in a rank, filter, tie-break, size, drive, detail or export. Row presence itself conveys attachment and must enter the attack.

5. **Keep people without inventing their trips.** Use one deduplicated worker stock, selecting the residence job of DAT-04 once per person for this simulation. Classify before summing. For a private worker without a registered destination, omit the work departure and return, the destination job and any fixed journey, including from labour accommodation. Keep the person once at home-zone residence weights in the work and associated travel slots of that worker's own private activity schedule. Allow normal non-work behaviour in other slots. This is a modelling assumption, with the limits printed below. It does not put a workplace at home. Do not infer sector `other` or apply its government timetable. The activity totals at home and at work must match exactly before gravity, and each fitted margin must meet the existing 0.1% limit. Reconcile held, placed, fixed and other home stocks without duplication and check the people present in every half hour and hour of every profile. Unaccounted people must stop the handoff. Movement remains aggregate only.

6. **Keep dates distinct.** Registration and any published cancellation constrain every firm's spells, including absent list rows and both null cases. Each date is inclusive at month grain. No dates shown means present throughout. Do not take expiry or lapse for cancellation (decision 0244 items 3 to 5). A place change alone is neither a birth nor a death. A checked dated change within the window must change membership only where the basis changes. Affected contributors must enter or leave at the actual endpoints under PRV-56 and PRV-113 items 11 and 13. Test the same-group same-leaf stayer exception. Hold the whole failed update and its dependants. Keep one layout, key, rules version and treatment throughout. Do not use the Public snapshots outside the window to create a monthly move or spell. Do not carry a filled location into an observed blank.

7. **Attack the combination.** The model must keep every count equation that the release or verified knowledge provides, both wage measures, every applicable home and date link, and all parts required by PRV-113. It must represent jobs and pay that have no work cell. The full and reduced models must have identical feasible target values under PRV-121. No firm block may disappear solely because its work geography is empty. Test the matched differences, unnamed omissions, list and movements together as specified below. Apply all four PRV-40 residual checks to counts and pay sums under decision 0138. Use the existing complementary withholding rules before release. A residual that would expose one employer, a failed protection test on a reconstructible population, an omitted constraint, a failed attack check or an unaccepted solve must stop the build. Never rely on interface restrictions or a treatment difference for safety.

8. **Fail closed.** Until this record is accepted after independent review and the implementing protections are in force, the protected path after linkage must refuse a company lacking a cell in any input month, before geographic selection, including one without staff. Area and list builders must also enforce that admission on direct entry. They must check the complete conformed source identities, period, implemented rules and candidate set for the current build. No prior result or operator switch may substitute. An approved text alone cannot permit publication. A new closed list reason requires the protected release's next major contract and its own conformance suite under DAT-121, with the binding rule of decision 0220 item 5. Use the corresponding product major only. Keep the existing Public-only path intact. Use new rules and audit versions and the full re-audit, never a second treatment of a window. Both candidate sets must pass inside the custodian plane. Only the single preselected protected set may leave on the terms of PRV-05 and PRV-120.

9. **The joint check of differences is a hard stop.** Every total that a reader can subtract from another is tested together with it, homes against workplaces among them. If homes and workplaces each add up and their difference still gives one company, the build must refuse. The example of the next section stays in the tests as a case that must refuse. No setting, operator or later record loosens the stop for a run.

10. **The new reason changes a contract, and the step has a name.** `NO_REGISTERED_UNIT` is a new value in a closed list, so under DAT-121 it is a new major version: `release.v2`, with its own conformance suite. `release.v1` stays as it is. The product reads the new major only when it was built for it (DAT-123).

11. **The size is known before item 5 is built.** Before any program keeps the workers of such companies in their home zone, the companies without a point and those with a point but no cell are counted apart, for all companies and for the active ones, with the month of the register. The counts go into the coverage file of the build and not into a release. If the share is large enough to make home areas look wrong to a person who knows the country, item 5 comes back for a new decision and is not built.

12. **If the stop fires on a real build, the narrower way is brought forward the same day.** That way counts at home only the workers of companies with a place, with a label that says so. It needs its own review. The stop is not loosened meanwhile.

## The example that must refuse

All numbers are invented. Each triple is jobs, net pay for a month and basic pay for a month, in riyals.

| Total | Jobs | Net | Basic |
|---|---:|---:|---:|
| Workplaces, both areas together | 180 | 720,000 | 540,000 |
| Homes, both areas together | 200 | 880,000 | 660,000 |
| Homes less workplaces | 20 | 160,000 | 120,000 |

The workplaces of the nation less the workplaces of its areas give zero, and so do the homes. Each family is right by itself. The last line is still the whole payroll of the one company without a place, and the public register names it. The build must refuse.

## Amended passages, word for word if adopted

The following is the proposed normative text. Each insertion applies only in the indicated scope. Existing decision records remain as written. No historical verdict or task box changes. The proposed requirement identifier must be checked again on adoption (docs/README.md, Identifiers and change control).

### Decisions 0240, 0022 and 0138

For the application of item 4 of decision 0240, replace the three bullets beginning “A contributor”, “The company counts” and “OI-166 stays open” with these words.

> A contributor with a null or non-frame cell fails PRV-11. A company without a registered cell is retained in the vault with its jobs, pay and home attachments. It is no geographic register or workplace contributor. It supplies no work destination, fixed placement or work-trip origin. A person with a valid home is assessed independently in the residence population under PRV-139.
>
> The company is in no area. A list row required by DAT-140 for a company without a registered cell in the last month must keep a null employee count and the reason `NO_REGISTERED_UNIT`. The audit must keep the company and all constraints of PRV-113 that apply to it.
>
> Until the reviewed rule and its checks are implemented, every protected build involving such a company must refuse. OI-166 stays open for its other subjects.

In the Tests that must exist table of decision 0240, replace the second test for item 4 and the sentence beginning “A test that puts” as follows.

> With either kind of missing cell, with and without staff, a protected build must refuse before activation. Afterwards it must refuse an invented place, an invalid contribution, imbalance, unsafe subtraction, numeric list count for that missing cell or incomplete audit. The refusal belongs to S4-T19, the area admission to S5-T02 and the row and its withholding to S5-T10.

Read “employee count” in decision 0022 items 4 and 5 and in ARC-131 with this qualification.

> Where PRV-125 withholds the count, its withholding and reason must take its place. A company without attached employment has no count. The company-level disclosure exception is not extended to any other value.

Add to the application of decision 0138, Decision, first paragraph.

> A job of a company without a registered cell must supply no geographic workplace, pay-sum pair or work destination under this rule, even if a separate worksite is suggested. Its coverage and valid home attachment must be accounted for. All other requirements for supported work locations stand.

### Document 05

Replace the requirement text of SYN-11.

> Every synthetic person and accommodation site must be located to a grid cell. Each establishment must carry the base cell of its published registered location when one exists. Only an absent point or a point with no base cell under decision 0030 item 2 permits an empty registered cell with `address_status=unresolved` under decision 0240 item 4. No location may be substituted. A company in either case must meet PRV-139. No worksite may be generated for any job. No synthetic record carries a coordinate, a street, a building or a gazetteer reference.

In SYN-16 replace “the cell of the registered location the register publishes” with “the cell of the registered location the register publishes, or the empty cell of SYN-11”. In SYN-18 qualify “they count only as” with “where there is a registered cell,” and replace its last two sentences with these words.

> In the movement simulation a deployed worker with a registered cell has the zone of that cell as the work-trip destination under section 12.3, a stated limit. An employer without a registered cell supplies no workplace and no trip destination. Its workers are treated under section 12.3, and their valid home attachments remain subject to PRV-139.

In §12.3, Workplaces, replace “resident workers in zone i” with “resident workers in zone i eligible for gravity with both ends of a work trip” and “located jobs in zone j” with “the corresponding jobs of those workers in zone j”. Append the following text.

> For movement a worker is counted once in the declared stock month, by the job selected for residence under DAT-04. A worker whose selected employer has no registered cell must be removed before both margins are formed, including any fixed placement. The worker adds no job weight and no work trip in either direction. During that activity's work and associated commuting slots, count the worker once among residents in the home zone, with no work or discretionary departure in those slots. Outside them use the ordinary non-work schedule. A worker without a usable home cannot enter this handoff. No zone or trip may be supplied for a missing endpoint. For each activity, origins and destinations must have equal totals before fitting. Positive fitted margins must each match within 0.1% and zeros must stay zero. Both empty means no trips. Reconcile all people before and after the allocation, including fixed placements, held residents, the seasonal adjustments and visitors. Retain all day types, seasons and events and the sector rule of decision 0298 item 1.

The sentence beside affected presence, flow and traffic views and the congestion check must read as follows, with its Arabic counterpart subject to native review (PRV-92, decision 0298 item 4).

> Workers whose employer has no place on the grid are kept in their home zone during work and commuting time. Their trips to and from work are missing. Home areas can look too busy, and traffic and activity near workplaces can look too low.

### Document 06

Add under PRV-11, without changing its text.

| ID | Requirement |
|---|---|
| PRV-139 | For every complete month the protected build must retain all attachments and both missing-location counts in the vault. A company with no registered base cell must supply no register, workplace, work-pair or work-trip contribution. Its selected resident must enter the usual residence tests at a valid home. Each total must be derived exclusively from the published leaves of its own family. The build must withhold the unplaced company's list count, conserve its workers outside both commute margins and refuse any unaccounted contribution or unsafe residual under items 1 to 9 of the decision on companies whose registered location has no base cell. |

Add to §3, Contributor universe, and apply to PRV-39, PRV-61, PRV-62 and PRV-64.

> A null registered cell excludes the establishment from geographic register membership, its jobs from every work leaf and registered side count, and its jobs from both count and pay-sum pairs. A valid home remains a residence basis for the selected person-month including its applicable side counts. A null place supplies no new category or partition. Employer groups, deduplication, eligibility and all atom tests are unchanged. Count both kinds of unresolved location separately in vault coverage, retaining independent counts for the complete input, the existing companies of each month and the active denominator of DAT-24. Preserve the no-activity and no-staff exclusions of decisions 0240 and 0245. Do not publish a count, bill, share or denominator for either gap or their union.

Add to PRV-15 and PRV-30.

> The words “published areas” apply to the actual family shown. A geographic register figure must also say “Companies with a registered place on the grid.” A workplace figure must say “Jobs with a supported workplace and an employer on the grid.” A residence figure must say “People with a known home here can count even when their employer has no place on the grid.” These qualifications accompany the applicable exclusions and period in the display and its export. No national or municipal amount may be added to restore missing workplaces. A wider figure is built from published covering units only. No equality is implied across bases.

Add to PRV-125 after the first definition of the list. This qualification governs PRV-63, PRV-67, PRV-69 and every reference in PRV-76 and PRV-125 to all employee counts as known.

> Attachment means at least one employment record attached to this Public card key in the complete months of the window after DAT-04 deduplication. For an attached key without a registered base cell in the last complete month, the row must remain and `employee_count` must be null with `suppression_reason_code=NO_REGISTERED_UNIT`. That case is decided before the unit carry test. The last-month register evidence for a key must be available even where the Public dates preclude jobs in that month. Missing required evidence must fail. Where the company has a cell the existing unit carry rule applies. A published number must be the last month's DAT-04 count with a null reason. An unattached key must have no list row. Neither a withheld nor an absent count is a zero. Every numeric employee count is fixed attacker knowledge. A withheld count remains a constrained sum. Row membership, absence, reasons, public keys, public location evidence and public dates are attacker knowledge. The three mandatory backend marker columns of decision 0220 accompany the four list columns.

Add the following row to the first catalogue of §13. Append to PRV-90.

| Code | Status | Label | English sentence |
|---|---|---|---|
| `NO_REGISTERED_UNIT` | `SUPPRESSED` | Employee count withheld | The registered location has no grid cell, so the employee count is withheld. |

> Only a register-company list count may carry `NO_REGISTERED_UNIT`. It never appears as a unit or month status. A pin without a base cell keeps the separate coverage response of PRV-135.

Append to PRV-112 and §10.1.

> A change of observable registration history, date constraint, list membership, numeric count constraint or attachment to the target expressions must distinguish target classes whenever it changes a constraint or target coefficient. Retain the existing tests for class equivalence. No true unknown attachment, unlisted headcount, withheld count, hidden registration status, category, wage, person or treatment draw may be supplied as knowledge. The sealed world is used for the existing validation, aggregate, class enumeration and scoring purposes only.

Append to PRV-113 item 12, governing its four subparagraphs for this case.

> Apply Jobs to every unplaced firm and every firm that changes placement, listed or unlisted, in every complete month. Use the same variables for any overlaps with items 12 and 13. For each firm f and month m, let a be its existence indicator, x(c) its registration binaries on the frame and u its unplaced indicator. Require sum over c of x(c) plus u equal to a. Use the Public dates for a and the applicable Public register evidence to fix the exact cell, restrict the cells to a known unit, or fix u to one for a known unplaced registration while it exists. Outside existence all are zero. Public evidence that supplies only a unit must preserve the unit's cell alternatives. Never introduce a place for u.
>
> Maintain the firm's contribution class, its registration and size terms, nonnegative integer employee jobs J, worksite and pay classes, both joint band indices, and both eligible wage sums at their monthly grain. Conserve all jobs by status, including jobs entering neither geographic pay universe. Keep the released-count equation sum J = n for each numeric row in the last month. For a withheld count n is the same sum as a variable with no released constant. No fabricated size band is fixed by a blank. A withheld count with either reason adds no fixed count. Every released count is fixed exactly as before. For every Public key, list presence requires a positive sum of attached employee jobs over the window and absence requires none under the attachment rule. Enforce independently verified constraints in either case.
>
> Each classified in-frame registration must satisfy the item 12 link to R and its exact-exhaustion rule. No unplaced registration enters R. Fix a size band only when the count or another authorised input fixes it, retaining the exact band relation to the latent count otherwise. For u equal to one every geographic workplace N, W and S part and work-pair part of f must be zero. The work basis remains latent wherever the evidence leaves it open. Jobs with no workplace part must still contribute to the firm's jobs, eligible counts and applicable net and basic wage sums. An attached residence choice at a valid home must enter exactly its matching residence part with the same class, pay and categories as the selected job. A person contributes at most once to residence and at most once per employer group to workplace in a month. Encode the highest-net choice, including the linkage tie rule, before geographic exclusion. Do not condition on a sealed choice. Keep the full company and remainder sums and item 1 target, remaining-population and item 2 band and empty-count constraints on every applicable part. Count an eligible job once in E and its wage once in each V, even when it enters both bases. Keep the listed-firm pay targets in the last month for both measures.

Append to PRV-113 items 11 and 13.

> The Public date limits apply to all listed, withheld and unlisted firms, including unplaced ones. Make jobs and both wage measures zero before registration and after cancellation and bind the corresponding parts of the employer class. A registration-month job must join and a cancellation-month job must leave across each applicable adjacent boundary, subject to the existing same-employer-group same-leaf stayer exception. Record a change of registered location that is supported for the period as a transition at each affected tuple. Preserve all item 11 K and endpoint Q parts, employer-change splits, indicator and band bounds, target conservation and wage identities. Use the existing outside endpoint for an actual geographic entry or exit. Add no outside-to-outside part. Keep nongeographic job continuity and change in the firm's monthly variables even where neither month contributes a geographic part. A carried update adds no current published-leaf equality. Keep both the adjacent identities and the separate comparison from the month shown. No release equality is added for a status-only row. Public snapshots outside the reference period add no employment constraint.

Append to PRV-40 and PRV-69.

> Compare aligned released contributions and all enabled Public relations by population, measure, period shown and grain. Enumerate national, municipal, area, home, workplace, occupation, side, supported pair, catchment and change routes, including insider and colluder knowledge. For an observable difference of nested populations, cancel identical contributions once in the vault and apply the full corresponding atom tests to a positive residual, including removal and both measures' pay-sum tests where applicable. A zero authorised by PRV-40 keeps its meaning. Check each of the four count and pay-sum complements of decision 0138. A positive residual below the PRV-116 minimum from a comparable Public or protected municipality total and mapped published leaves must fail. Never assume that a residence total and a work total count the same people or jobs. For overlap retain their intersection and both unmatched parts in the model without supplying their sealed membership. Audit recoverability jointly with the list, Public totals, movement, all authorised splits, both sets' survival statistics and every displayed derivative. Do not release any new difference. If existing complementary protection still permits an unsafe residual, refuse the build.

Add to the versioned PRV-116 predicate table. Retain all existing predicates, including the separate employers, persons, pairs, coverage, movement, changed cohorts and `listed_firm_pay` tests. Do not reinstate `listed_firm_headcount` on published counts.

| Predicate type | Target and recovery condition | Demonstration gate |
|---|---|---|
| `withheld_staff` | For a list count withheld for a missing unit, minimise and maximise the DAT-04 employee sum in the last month. Recover on a truth match under the existing headcount interval rule, including an exact withheld zero. | No recovery. A forced zero due to known dates also prevents publication. |
| `unplaced_residual` | For the affected firm, employer group and residual populations, including each unmatched part exposed by a comparison, target the withheld eligible count and net and basic bills by month and changed cohort. Apply the existing headcount and relative bill interval tests with the same outward bounds and post-solve truth match. For an active firm-month with eligible pay also test the coarse mean ranges using the conditioned E and V test of `listed_firm_pay`. | No recovery for any target. The public fact that a company did not exist in a month is no new pay target. The withheld last-month count test still applies. No existing target is removed. |

Append to PRV-76.

> Attack sole and dominant unplaced companies with Public cards and dates, attachment signals, all numeric staff counts, every other released route and verified insider and colluder knowledge. Include both location transitions, a single active month, and withdrawal of a change. Test each list reason and the observable layout separately from the model's omitted failure implications. Keep the usual known-count trials and add a known-count attack on an invented unplaced registration with independently specified and verified staff knowledge. Use the combined known counts for both pay targets and the ordinary knowledge case for the withheld-count attack. No withheld sealed count is given to the acceptance model.

### Documents 03 and 02

In document 03 §7.3 replace the definition of `suppression_reason_code` on `register_company_list` only with these words. Keep the other columns including the three fixed backend markers under decision 0220.

> `suppression_reason_code` (Y, exactly `NO_REGISTERED_UNIT` for a missing last-month registered cell, otherwise `CARRIED_FORWARD` for a carried count under PRV-125, otherwise null when the count is published)

In DAT-130 insert `NO_REGISTERED_UNIT` immediately after `CARRIED_FORWARD` in the closed vocabulary. Add to the placement rule in DAT-130 and the loader requirement DAT-83.

> The only business row allowed to refer to `NO_REGISTERED_UNIT` is a `register_company_list` row with a null employee count and a matching Public card with no registered cell. The suppression catalogue must contain its one definition. Any other placement in a release table, a missing definition and any count and reason inconsistent with DAT-140 must fail.

In DAT-140 replace the first two sentences. Apply the same definition to the Register-company list definition, the LIST crossing class, DAT-71 and the employee-count references of ARC-131 and ARC-134.

> The only company-keyed Protected row is one `register_company_list` row for the last complete month for each key of `pub_register_company` with at least one attached employment record under DAT-04 in the complete months of the window. Only the columns of §7.3 are permitted. If the key has no registered base cell in that last month, keep a null `employee_count` with `NO_REGISTERED_UNIT`. Otherwise if the unit's last-month `outlet_register` atoms are carried forward, keep a null count with `CARRIED_FORWARD`. Otherwise publish exactly the count of employees in that last month from the attached employment records under DAT-04 with a null reason. Missing key evidence, a duplicate, a missing required row, an extra row and every inconsistent state must fail the build.

In DAT-140 replace “The employee counts are attacker knowledge in the attacker-view audit” with “Every released number is fixed attacker knowledge in the attacker-view audit, with list membership, absence, reasons, known counts and dates constrained under PRV-113”.

Append to DAT-33.

> A job without a registered cell must enter no registered side count, including `deployed_elsewhere_count`. It remains in vault coverage. No generated worksite may supply the missing cell.

Append to DAT-136 and DAT-137.

> The full checked month-specific universe must be retained before basis selection under PRV-139. A supported change in registration location affects membership, with PRV-56 tests and carry applied to every affected family and dependency. No change component may be added to a status-only row.

Append to DAT-164.

> A change in location without a change of key membership creates no entry or exit by the snapshot route. A key with no applicable location contributes to no geographic opening or closure on that basis. Do not create a place from dates, infer a cancellation from expiry or use a snapshot outside the period to invent a change in the protected window.

### Documents 07, 08 and 10

Append to C16, Inputs, company fit lists, and to MTH-71.

> A company without a registered cell cannot meet an area or drive criterion. A withheld employee count cannot supply a count, size, weight, rank, fit or tie-break. Use no previous, imputed or confidential value. Do not add a candidate or a search route.

Add to BE-113 and the Statuses of `register_companies`.

> A company without a registered cell must be absent from every geographic list. On an authorised card or list response where a count would otherwise be returned, its `NO_REGISTERED_UNIT` withholding must return `SUPPRESSED` with that code. No number may be returned in its place. The carried count continues to use `CARRIED_FORWARD`. This rule adds no way to retrieve a company.

Append to FE-115 and the component entries for `register_company_list` and `company_card`. In the Company card states replace “employee count withheld (`CARRIED_FORWARD`)” with “employee count withheld (`CARRIED_FORWARD` or `NO_REGISTERED_UNIT`)”.

> Keep the Public fields on an otherwise permitted card. Show the withholding and the explanation for the exact reason under PRV-90 with the existing explanation control. Apply the same status in both languages, accessible text and exports. No number or hidden attribute may stand for the withheld count. An absent Protected row must supply no count. Neither a point without a cell nor a company without a point creates an area-list entry.

### Document 12

In TST-207 and the Register companies row of the test matrix, qualify the column list and append this requirement.

> The four business columns and the three mandatory markers of DAT-140 are the entire allowlist. Both withheld states must pass on the right inputs. Plant each wrong source state, misplaced reason, numeric substitution, absent reason, missing or surplus row, bad period, zero rendering, hidden ordering and false map inclusion separately. Test every export, explanation and the two stores. Keep every previous forbidden column, identifier, card and isolation case.

Append to TST-188 and TST-202.

> Test unplaced registration in both forms with and without attached records, including two jobs with one selected home, a published count, a withheld count, a missing list row, a change of placement, a carried unit, a dated unlisted employer and a published stayer index. Show that the true unknown is absent from attacker inputs and every observable constraint is present. Verify the two new PRV-116 targets. A missing constraint or an inexact reduction must fail. Compare the full and reduced statuses, conditional feasibility and both extrema for every target class and every rounded bill on the same fixtures, retaining every existing rational and infeasibility case.

In TST-222 read “every company's employee count and Public card fields, all attacker knowledge” as “every numeric employee count, each withholding and list membership and all Public card fields and dates, all attacker knowledge”. Append to TST-220, TST-221 and TST-222.

> Include the sole and dominant unplaced employer, a verified insider, two colluders, overlapping jobs, both directions of a change of place and an employer with a single active month. Use both wage measures, all released combinations and the existing known-count and known-entrant cases. Link the same cases to nested and nudged shapes, published and withheld remainders, legitimate Public totals and movement. A known-count challenge in the attack harness must not inject a withheld value into the acceptance model. Prove the new recovery attacks run and recover their targets in the naive twin and run with no recovery under either protected candidate. Separately require rejection of unsafe constructed releases including a forced withheld zero and a reconstructible single employer. A missing attack, a missed controls-off target or a controls-on recovery must fail. No previous case, size, limit or time budget changes.

## Reasons and alternatives

- An ordinary home leaf has a valid owner and can be tested. Excluding every attachment would discard reliable homes and misstate a move as resident growth (DAT-04, PRV-08).
- An extra pool without a parent introduces the exact subtraction in the context. Merging into any geographic unit invents a location (PRV-11 to PRV-16, decision 0030 item 2).
- Refusing any staffed case remains a defensible temporary stop. As a permanent rule it discards an entire otherwise safe release and discloses a staff-dependent condition if the failure is observable.
- No previous month was copied when the registered unit is missing. The new withholding gives that reason only. It discloses no failed threshold. A missing point response under PRV-135 answers another question.

## Refusals and tests that must exist

These are proposed closed internal reasons. The builder must register them before use, return no record detail and keep any earlier more specific check. Only the withholding in §13 of document 06 is a new audience reason.

| Hand-off | Build must refuse | Planted case and owner |
|---|---|---|
| Validated source | `unplaced_source` for absent provenance or irreconcilable counts | Exchange two absent points and one no-cell point. Keep the equal-count case and DAT-24. S4-T02. |
| Protected admission | `unplaced_rule_required` for an affected company before implementation or missing or mismatched admission | An earlier unstaffed row with neither a job nor a list row, then each missing cause with staff. Repeat on direct entry. S4-T19, S5-T01, S5-T02 and S5-T10. |
| Link and assignment | `unplaced_route` for a false geographic contribution, `unplaced_balance` for a lost or duplicated contributor or amount | Give a job its home as a work cell. Separately lose its basic wage. S4-T03, S5-T01 and S5-T02. |
| Time and list | `unplaced_time` for a false transition or carry, `unplaced_list` for a wrong row, attachment or count state | Treat a location gain as an opening. Substitute a valid numeric state for a required null. S5-T10. |
| Movement | `unplaced_movement` for a forbidden leg, weight or unaccounted worker | Hold a worker and also generate a return leg. Test against an independently handed population. S4-T04, S4-T08 and S5-T09. |
| Audit | `unplaced_model` for missing constraints, bad knowledge, invalid solve, reduction or budget, `unplaced_disclosure` for any unsafe exposure or failed recovery gate | Leave out one date bound. Separately expose a matched home minus workplace difference. S5-T03 and its independent PRV-74 reviewer. |
| Assembly | `unplaced_export` for a missing or mismatched admission chain, version, treatment or evidence | Mix candidate identities without changing the window. Refuse before export. S5-T04 and S5-T07. |

The detailed one-fault trials, dependencies and first failing assertions in the accompanying build schedule are proposed test designs. No failure or approval has been observed by this paper exercise.

## Consequences

- S4-T19 is the decision, interim refusal and tests. Its S4-T02 dependency stands. The generator must still build the world on the terms of SYN-72 and decision 0240. This record supplies no approval to read a real input.
- Before activation, update the corresponding task criteria for S5-T01, S5-T02, S5-T10 and S5-T03 with this sentence. “Each path that consumes a company with no registered cell must meet PRV-139 and the tests assigned to it in the decision on companies whose registered location has no base cell.” Preserve existing duties, including 0138 and 0220. Compare the earlier work under document 14 §13 before carrying any implementation.
- Apply DAT-120 to DAT-123. Keep the previous version unchanged and verify every receiving reader before switching. The four feeds and the definition of their window key do not gain a field. If a generator changes, use the version and rebuild rules of decision 0220 and PRV-120. Never freeze the same window twice under different treatments.
- Keep PRV-112's canonical audit, PRV-79's signed aggregate attack report, the lineage and permitted survival reports only. No extra missing-location statistics may leave the vault. Keep previous verified release and application bytes. Test the two stores and a return to that pair before promotion. Refuse on a version, evidence or readiness mismatch. Never change a previous register line, expose the other set or reuse a frozen window to undo a change (rule 12 of the rules for coding agents, ARC-22, TST-193 and TST-194).
- Publication may fail even when every individual table passes. The list still reveals attachment. A dated cancellation may force a withheld zero. Displayed differences, movement assumptions and untested outside knowledge remain limits under document 06 §17.

## What remains open

The acceptance of this record, with the four choices that it holds: people count at a known home (items 2 and 5), the last count is withheld with its own reason and the contract changes (items 4 and 10), these workers stay in the home zone in their work and commute hours (item 5, after the counts of item 11), and a checked, dated change of place within the window changes membership only where the basis changes (item 6). Then the two counts of item 11 and the building of the protections in their tasks. The remainder of OI-166, missing activity under decision 0245, finer home geography under OI-147, source acquisition and any change to the parameter sets are outside this record. A new source or timing rule must have its own authority. Reversing this rule must require a new reviewed decision.

## Sources

- Decisions 0030 items 2, 10 and 12, 0138 Decision, 0220 items 1 to 5 and 7, 0240 items 2 to 4 and its test table, 0244 items 2 to 5, 0245 items 5 to 8 and 0298 status and items 1 to 5.
- Document 03 DAT-04, DAT-24, DAT-33, DAT-71, DAT-83, DAT-120 to DAT-123, DAT-130, DAT-136 to DAT-140 and DAT-164. Document 05 SYN-11, SYN-16, SYN-18, SYN-72 and §12.3.
- Document 06 PRV-05, PRV-08, PRV-11 to PRV-46, PRV-53 to PRV-60, PRV-69 to PRV-79, PRV-90 to PRV-92, PRV-110 to PRV-116, PRV-120, PRV-121, PRV-125, PRV-135 and PRV-136. Document 12 TST-188, TST-202, TST-207 and TST-220 to TST-222.
- The example and the planted cases are invented. No observation of a real company, job or movement informs the choice.
