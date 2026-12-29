# 14 — Implementation plan

| | |
|---|---|
| Status | Draft v0.3, amended by decision 0052 on 2026-11-17 (row PLN-31); amended by decision 0055 on 2026-11-18 (mutation work deferred until after go live); amended by decisions 0016, 0017, 0018, 0019 and 0020 on 2026-11-12, and by decisions 0022 and 0023 on 2026-11-13, and by decision 0026 on 2026-11-14; also amended on 2026-11-12 by [decision 0015](decisions/0015-review-rounds-and-the-scope-of-repository-checks.md); amended by decision 0032 on 2026-11-15; amended by decision 0085 on 2026-11-21 (row PLN-32, the slice S2 tender gate bullet and the slow-work rows of the enhancement backlog); amended by decision 0098 on 2026-11-23 (exact S2 source carries and completion accounting); amended by decision 0153 on 2026-12-04 (the H2 case of S2-T35 moved to the enhancement backlog). |
| Date | 2026-11-14 |
| Owner | albarami |
| Purpose | Define the gated build sequence, task boundaries, review method and evidence needed to deliver the EII proof of concept. |
| Read first | [01 Project brief](01_PROJECT_BRIEF.md), [02 Architecture](02_ARCHITECTURE.md), [12 Testing and quality](12_TESTING_AND_QUALITY.md), [15 Reviewer checklist](15_REVIEWER_CHECKLIST.md), [16 Demo runbook](16_DEMO_RUNBOOK.md), [decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md), [decision 0017](decisions/0017-public-data-additions-and-public-splits.md), [decision 0018](decisions/0018-priorities-and-amendments-to-decision-0015.md), [decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md), [decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md), [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) |

## In brief

- Documentation is the first product; coding starts only from an approved task in [TASKS.md](../TASKS.md).
- Version 1 covers every company decision, service and case of the initiative on one living map ([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md)), with the public data additions and the two investment sources of [decision 0017](decisions/0017-public-data-additions-and-public-splits.md), and with the forecasts of published series, the base rates, the site estimate, the scenario tools, the optional 3D view and the six self-serve sources of [decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md).
- [Decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) adds ten additions and a binding data rule, and makes the product one for companies only: seven new tasks (S2-T19, S2-T20, S3-T16, S3-T17, S6-T20, S6-T21, S8-T10, the last one after the final go-live of slice S11), talent available near this site, the three map modes with address search, property prices and bank credit, the decision question bank, and one-line amendments to the existing tasks that the data rule touches (PLN-29); every screen, story scene and question is designed for its three personas, and the oversight seat and every ministry-only view leave version 1 (PLN-30).
- The build advances from slice S0 through slice S11. Each slice ends in something a person can see and a gate a machine or reviewer can check.
- The build order is fixed: slices S1 to S3 lay the map and data foundation, slices S4 to S6 build the flagship location choice in full depth, slice S7 builds the other six journeys and the three services, and slice S8 adds the four cases and the assistant across every module. Slices S9 to S11 keep the company seats, proof and story, and hardening and hand-over. Slice S0 is unchanged.
- A task may be built ahead only inside its own slice, on the pushed head of one base task that is still in review, in a fix round or in CI, when the lead's checks are green on that head and its open findings do not change what the new task builds on; one level only. It is not pushed and gets no pull request before its base is merged and it is rebased onto `main`; then every check is rerun ([decision 0018](decisions/0018-priorities-and-amendments-to-decision-0015.md) item 10). For an approved train under [AGENTS.md](../AGENTS.md) rule 33 and [decision 0032](decisions/0032-approved-tasks-of-one-slice-may-merge-as-a-train.md), dependencies may be in the same train and its joined head takes the required checks before merge.
- Proposed open items go where [decision 0018](decisions/0018-priorities-and-amendments-to-decision-0015.md) item 8 sends them: a plan-review item into the task's build brief; an item from a slice follow-up task's review or a gate re-review to the next slice's follow-up task, in the last slice to the final report; the findings of a rejected gate review into a gate-fix task with its own entry in [TASKS.md](../TASKS.md).
- Every build brief makes the builder break each condition of the code it writes, add a test for any break nothing catches and list the breaks. The break pass is short (section 3).
- Security beyond a task's acceptance criterion is built only in its simplest form; further hardening is never a verdict finding and moves to [17_DEPLOYMENT_HARDENING.md](17_DEPLOYMENT_HARDENING.md) at each plan's one refresh ([decision 0018](decisions/0018-priorities-and-amendments-to-decision-0015.md) items 2 to 4).
- One builder writes each task. An independent reviewer from a different maker returns `APPROVED` or `REJECTED`.
- One task uses one branch and one pull request. Feature work never lands directly on the base branch. The only exception is an approved train of one slice under [AGENTS.md](../AGENTS.md) rule 33 and [decision 0032](decisions/0032-approved-tasks-of-one-slice-may-merge-as-a-train.md).
- The lead coordinates, verifies evidence and decides. Other makers' tools build and perform the first independent review.
- Every claim of completion carries command, result, commit and review evidence.
- No pinned cut order remains: the build order and the slice gates replace it, and a scope change is an owner decision. The public-only answer, privacy, provenance, coverage and Arabic review are never cut.
- Later keeps only L5, L6, L7 and L9; the other Later items are version 1 work in the slices that section 22 names.

## 1. Delivery requirements

| ID | Requirement |
|---|---|
| PLN-01 | Documentation must be completed and independently reviewed before feature construction begins; every build task must cite this pack and its acceptance criteria. |
| PLN-02 | Work must advance from slice S0 through slice S11 in order, and a later slice must not start until the preceding slice gate is recorded as passed. |
| PLN-03 | Every task must have one builder, one independent reviewer from a different maker and one owner decision by the lead. |
| PLN-04 | Every task must use one branch and one pull request; feature work must never be committed directly to the base branch. The only exception is an approved train of one slice under [AGENTS.md](../AGENTS.md) rule 33 and [decision 0032](decisions/0032-approved-tasks-of-one-slice-may-merge-as-a-train.md). |
| PLN-05 | Commits must follow Conventional Commits and remain atomic to the task. |
| PLN-06 | Pushes to GitHub must be strictly sequential: the lead permits one task branch to push, waits for that push to finish, then permits the next. |
| PLN-07 | Each acceptance claim must name its evidence: exact command or recorded check, exit code or result, full commit hash and reviewer verdict. |
| PLN-08 | The reviewer verdict must be exactly `APPROVED` or `REJECTED`; a rejection must give the file, line, defect and exact fix. During the pilot of [decision 0110](decisions/0110-approved-with-small-fixes-pilot.md) only, `APPROVED-WITH-SMALL-FIXES` is also allowed on that record's items 2 to 4. |
| PLN-09 | The lead must coordinate tasks, verify evidence, resolve conflicts and make final scope decisions; tools from other makers must build and give the first review. |
| PLN-10 | Model routing must use a fast, low-cost model for mechanical work and a strong mid-tier model for most planning, building and review; the top model is reserved for architecture, privacy and security rules, hard debugging, phase reviews and final disagreement rulings. Other makers' models perform independent review, and agent counts remain lean. |
| PLN-11 | Every task brief must start with the builder persona and reviewer persona, and the writer and reviewer must always come from different makers. |
| PLN-12 | Every task log must record the personas, maker and model, skills used, branch, pull request, evidence and verdict. |
| PLN-13 | Parallel tasks must have disjoint writable file scopes; the lead must serialize any tasks that would edit the same file. |
| PLN-14 | A task is done only when it is built, verified, independently reviewed, merged and green in CI on the merged commit. |
| PLN-15 | Effort figures in this plan are estimates only and must be re-estimated after the slice S1 spike. |
| PLN-16 | No calendar date is inferred from an effort estimate while OI-02 remains open. |
| PLN-17 | Open items must use the default in the master design so work continues without waiting for the owner, unless a safe default is impossible. |
| PLN-18 | A new assumption must be labelled `ASSUMPTION`, justified, added to the run record and tested or replaced by evidence at the earliest gate. |
| PLN-19 | Scope changes must follow section 20: no pinned cut order applies, a scope change is an owner decision recorded in a decision record, and no change may remove the public-only answer, the privacy engine, coverage and backend origin markers (decision 0035 item 3), or Arabic review ([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md)). |
| PLN-20 | The typed-decision gateway must remain behind the stage; all commands, gates and the story must pass with provider `none`, with the traffic provider switch at its default `simulated` and with the network unavailable. |
| PLN-21 | Later items L5, L6, L7 and L9 must remain ordered and must not begin until slice S11 passes and their entry condition holds; [decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) moved L1, L2, L3, L4, L8 and L10 into version 1. |
| PLN-22 | slice S0 must begin with the environment, repository structure and dependencies before feature-facing work. |
| PLN-23 | The slices must follow the build order of [decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md): the map and data foundation (slices S1 to S3), then the flagship location choice in full depth (slices S4 to S6), then the other journeys and the three services (slice S7), before the four cases and the assistant across every module (slice S8). |
| PLN-24 | Each Later item that [decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) moved into version 1 must be delivered by the slice and tasks that section 22 names for it; that slice's gate replaces the item's former entry condition. |
| PLN-25 | The slice S1 gate must record the number of monthly periods shown first, and the slice S2 gate must record the visitor-readable tender portal, used and shown in full with its terms read and recorded, or its absence for an access or technical reason, never its terms, the apportioning weight for drawn shapes and the page structure of the investment sources, as decisions 0016 and 0017 assign them; the same gate records the release of the places copy used, with its date, and the Public source of each forecast series, as [decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) assigns them. Under [decision 0098](decisions/0098-s2-sources-follow-their-first-field-reader.md) items 2–6, only C41 history/frequency/source confirmation may be recorded pending before S6-T14 (metadata handoff before S6-T10); all other required S2 confirmations and decision 0084 tender states remain unchanged. No additional regression pin moves. |
| PLN-26 | Every task must cite the requirement IDs that cover it. Where a requirement added for decision 0016, decision 0017 or decision 0019 has no ID when the task is written, the task names its document and section, and the lead replaces that reference with the ID before the task becomes active. |
| PLN-27 | Every build brief must make the builder break each condition of the code it writes, add a test for any break that nothing catches and list the breaks, in a short pass that runs only the covering test files after each break and the full suite once at the end; building ahead must stay inside the task's own slice; proposed open items must go where [decision 0018](decisions/0018-priorities-and-amendments-to-decision-0015.md) item 8 sends them, and the findings of a rejected gate review must be fixed in a gate-fix task with its own entry in TASKS.md; a lead review with several internal lenses must be used only for the calculation layer, the privacy engine and the release build; hardening beyond a task's acceptance criterion must go to document 17 and not be built. |
| PLN-28 | The work of [decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) must land where section 6 puts it: the five fetched self-serve sources and their tables in slice S2; the pooled hourly anchor, the weather profiles and the population grid as weights in slice S4; the layers and cards of the Public sources in slice S3; the provider switch, cards C30 to C33 (forecasts, base rates, people present by pay band, the site estimate) and the 3D view in slice S6; and the scenario cards C34 and C35 in slice S7. Every forecast, estimate, base rate and scenario must be the output of tested code with its interval, range or counts, method and source; a scenario must never be called a forecast, and nothing may forecast the success of a venture. The optional live traffic provider is listed in document 04 for its terms and attribution and has no registry row, no table and no cached file. No test, gate or the guided story may need the network, and no test, gate, command or the guided story may need `TOMTOM_API_KEY` or `EARTHDATA_API_KEY`; `./eii build-public` and the opt-in API provider are the stated paths that open the network. Under proposed decision 0066, `CDSE_CLIENT_ID` and `CDSE_CLIENT_SECRET` are tooling-only, environment-only, never disclosed or passed to product, generators, release or sandbox; defaults, tests, gates and the guided story need neither value nor cache. Only the lead-shell `./eii build-public --cdse-backup` form selects the optional unread backup; ordinary build-public never selects it. Provider hosts, request contracts, publisher and quota remain pending verification; no unverified host is admitted. The narrow unread CDSE public-cache exception changes no other provider storage rule. The exact weather and C41 source carries of [decision 0098](decisions/0098-s2-sources-follow-their-first-field-reader.md) are pending before S4-T09 and S6-T14 respectively, retaining full criteria/tests and blocking consumer-start checks; every S3 radiance/grid/busyness input keeps its S3 deadline. |
| PLN-29 | The work of [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) must land where section 6 puts it: the national GIS centre's layers, property sales, bank credit, tenders, district cooling, the ten open-data families of item A10 and building heights in slice S2 (S2-T19, S2-T20); all of Qatar in 3D with a clock, the three map modes and the financial centre's firms by tower in slice S3 (S3-T16, S3-T17); talent available near this site and the best three sites with "how sure" in slice S6 (S6-T20, S6-T21); and asking aloud after the final go-live of slice S11 (S8-T10; proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part D). Its data rule (item 12) must be applied as one-line amendments to the criteria of the existing tasks it touches: openings and closures, legal entities and employer groups, the registered-address type, the attributes the confirmed sources do not hold, the prefilled shares and spend of card C33, the rents of the "how sure" runs, the plots of site fit, and the ledger, which starts empty with no seeded history. Synthetic records are built only for the confirmed sources of that item, and no synthetic data stands in for rents or tenancies, vacancy, card spending, permit or approval status, school capacity or surveys. No test, gate or the guided story may need the network, and no test, gate, command or the guided story may need `ESRI_API_KEY`, `MAPTILE_API_KEY`, the imagery provider, the photorealistic 3D mode or the speech models; the open map stays the default and the mode of the guided story, every test and every gate, and `./eii build-public` is the stated path that fetches the sources of the decision. Only the named later constituents of [decision 0098](decisions/0098-s2-sources-follow-their-first-field-reader.md) item 5 carry to their consumers; all required GIS/height/register-file inputs and unresolved ten-family/calibration bindings remain path. Accident live activation is background S3, ready before S3-T12#11 starts and before its slice gate. |
| PLN-30 | Under [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 15 the product is for companies only. Every screen, story scene, label, catalogue entry and evaluation question that a task builds must be designed for its three personas, in this order: international companies already operating in Qatar or planning to come; local companies in any industry; start-ups and anyone opening a shop. No task may build an oversight seat, an oversight read function, an oversight screen or badge, an employer-against-sector view meant for a ministry, any other ministry-only view or a screen of the question log, and S9-T04 is withdrawn. The question log that the memo, replay and evaluation need stays as an internal record that starts empty and has no screen, and a planted screen that shows it fails. No task, scene or string may name an audience of a demonstration; the presenter controls stay as a feature. Every talent answer, pay benchmarks and the Qatarization planner of journey D5 among them, must follow the cases of item A1, including qualified people per competing job within reach from the two released tables where item A1 and MTH-122 allow (OI-140 is answered). This narrows the build and reduces no check: every privacy and release rule and every company-seat separation test stays. |
| PLN-31 | Under [decision 0055](decisions/0055-mutation-testing-moves-to-after-go-live.md) items 1, 2 and 4, mutation campaigns, kill passes and survivor-fix tasks are deferred until after go live, if the receiving team approves, and no task, train or slice gate waits for campaign closure or survivor disposal; every other merge condition of section 3 and of [AGENTS.md](../AGENTS.md) rule 33 holds unchanged. The lane table (campaign, module, head, mutants done of total, age, owner of the fix) becomes a deferred handoff record, preserving known results and unfinished work without marking an incomplete campaign complete (TST-278 of [12_TESTING_AND_QUALITY.md](12_TESTING_AND_QUALITY.md)). |
| PLN-32 | Under [decision 0085](decisions/0085-the-slice-s2-gate-wording-under-the-slow-work-rule.md), slow work whose result a named task, release step or reader before go-live needs runs in the background, in its own run with a named owner, and is picked up before that dependent starts (and before the gate of the slice that needs it); "go-live" here is the final go-live after the last slice, while the first go-live, the portal launch at the slice S3 gate, never loses an item it needs; slow work that nothing before go-live needs is moved, word for word, with its depth, bound and plants, to **ENHANCEMENT BACKLOG**, 'Slow work moved by decision 0085'. Each move names its row, its open items and its owner role in a decision record. A gate row is not a dependent. No check, test, plant, bound, hosted check, whole test or review is removed or loosened, and no item touching scope, spend, anything public, privacy or security is moved without the owner's own words. |
| PLN-33 | Under proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part A, every task, box, backlog row and component, and every parked, held, owed or after-go-live piece of work, must have one row in the release-coverage register, with a planned delivery number kept apart from the release that really served it, an owner role and a named proof. A merge is refused while one is missing or its destination is blank. A list outside the repository comes in as a screened, numbered copy with its count and hash; the hosted check reads the copy, and only a recorded comparison by a reader from another maker shows that the copy is complete. A slice is not complete while a due visitor feature has no proof from the live address on the live release, or another due row has no named proof. Lost proof opens the row again, and a carried row keeps its earliest target in sight. An open row never holds back an unrelated public improvement. The register, a planned route and a delivery number prove no delivery. Each open question of the map and each layer without a view closes only on its own answer (part E), and a trial that was won closes only with proof of its use (part F). |

## 2. Roles, hand-offs and review

| Role | Accountable for | Must not do |
|---|---|---|
| Builder | Implement one task, write tests, run checks, collect evidence and answer review findings. | Review their own work, widen task scope or push while another push is active. |
| Independent reviewer | Review the final task commit against its criteria and applicable requirements; return a binary verdict. | Edit the branch, accept vague fixes or come from the builder's maker. |
| Owner role: lead | Issue briefs, enforce file ownership, route models, sequence pushes, reproduce evidence, decide conflicts and merge after approval. | Treat agent output as evidence, waive a security gate or commit feature work to the base branch. |

The lead supplies each maker with the same task brief, including the relevant source extracts.
The builder hands over a final commit and evidence bundle.
The reviewer uses [15 Reviewer checklist](15_REVIEWER_CHECKLIST.md).
A `REJECTED` task returns to the same builder with the exact fixes, except where REV-40 names another builder.
In round 1 the reviewer checks the full task; in a later round the reviewer still answers every check but may reject only for the kinds of finding in REV-39.
The lead reproduces the decisive checks before merge.
A lead review with several internal lenses is used only for the calculation layer, the privacy engine and the release build; the difficulty `hard` in [TASKS.md](../TASKS.md) does not decide it.
A reviewer's point that asks for hardening beyond the task's acceptance criterion is not a verdict finding; it goes to [17_DEPLOYMENT_HARDENING.md](17_DEPLOYMENT_HARDENING.md) with its origin.

## 3. Branch, pull request and evidence protocol

**Pipelined trains (decision 0039).** The next pull request may open while the previous hosted run proceeds; its hosted checks, train confirmation and lead ledger may overlap. After the preceding merge, bring its head onto new main. Records-only moves retain approval with their diff attached; code or test moves need new confirmation. Rerun required hosted checks on the moved head while the lead runs the whole test with a fresh seed on the exact squash-merge result. Merge only when checks are green on that exact head, another maker's APPROVED holds for it and the local merged-result test is green. This amends only sequential hosted-run timing: head checks, gates, the hard limit and serialized pushes stay unchanged.


1. The lead marks one queued task active and records its writable file scope.
2. The builder creates a task branch from the current green base branch, or, when the lead builds a task ahead under [decision 0015](decisions/0015-review-rounds-and-the-scope-of-repository-checks.md), works in a worktree on the pushed head of its one base task of the same slice; a task built ahead is rebased onto `main`, and every check is rerun, before it is pushed. For an approved train under [AGENTS.md](../AGENTS.md) rule 33 and [decision 0032](decisions/0032-approved-tasks-of-one-slice-may-merge-as-a-train.md), dependencies may be in the same train and its joined head takes the required checks.
3. The builder works test-first where behaviour changes and commits with a Conventional Commit message. After the first green build the builder breaks each condition of the code it writes, adds a test for any break that nothing catches, and lists the breaks in the return. The break pass is short: after each break only the test files that cover the broken code run, the pass aims at about 15 minutes, and the full suite runs once at the end.
4. The lead confirms no other active task owns any file in that scope.
5. The lead grants the single push slot; only that branch pushes.
6. CI runs tests, documentation checks, secret scanning and identifier-pattern scanning as applicable.
7. The reviewer from another maker reviews the final commit and returns `APPROVED` or `REJECTED`. For a train under [AGENTS.md](../AGENTS.md) rule 33 and [decision 0032](decisions/0032-approved-tasks-of-one-slice-may-merge-as-a-train.md), each task is reviewed on its own local commit; the joined head then receives one confirmation by another maker that it holds exactly the approved commits and the records.
8. For `REJECTED`, the builder applies every exact fix and the reviewer reviews the new commit under REV-08 and REV-39; a rejected third round is followed as REV-40 says, and no task ends blocked. Findings of a rejected slice gate review are fixed in a gate-fix task, with its own entry in [TASKS.md](../TASKS.md), its own branch and pull request and a full independent review. A gate-fix task may join an approved train of its slice only under [AGENTS.md](../AGENTS.md) rule 33 and [decision 0032](decisions/0032-approved-tasks-of-one-slice-may-merge-as-a-train.md).
9. For `APPROVED`, or a commit that counts as APPROVED under REV-40, the lead reproduces the gate evidence and merges. Before the merge the lead reads the proposed open items of the last verdict and fixes any that belongs to a kind that may reject. The proposed open items of an approved pull request are entered by the next pull request's ledger commit, never on the approved head; an item from a plan review goes into that task's build brief, and an item from a follow-up task's review or a gate re-review goes to the next slice's follow-up task, in the last slice to the final report.
10. The merged commit must be green before the next dependent task is pushed or the slice gate review starts; a dependent task of the same slice may be built ahead earlier, as step 2 says. The only exception to the dependent-task push order is an approved train under [AGENTS.md](../AGENTS.md) rule 33 and [decision 0032](decisions/0032-approved-tasks-of-one-slice-may-merge-as-a-train.md), whose dependencies are merged or in that train; gate order is unchanged.

Evidence follows TST-01 and TST-160 to TST-171.
No statement that a feature works is accepted without its recorded result.
Screenshots support visual claims but do not replace executable checks.
Manual evidence names the reviewer role and maker, never a personal name.

## 4. Model routing and maker division

| Work | Default route | Escalation |
|---|---|---|
| Mechanical edits, inventories and generated fixtures | Fast, low-cost model | Escalate when a check exposes ambiguity. |
| Normal planning, implementation and review | Strong mid-tier model | Escalate for repeated failure or material design uncertainty. |
| Architecture, privacy and security rules, and hard debugging | Top model | Keep the agent count lean; do not route broader implementation work here. |
| Phase review and final disagreement rulings | Top model | Reviewer must be from a different maker. |
| Independent task review | Another maker's model | The builder's maker cannot supply the first review. |

The lead coordinates, verifies and decides.
Other makers' tools do the construction and the first review.
The top model is not used when a smaller model can produce the same checked result.
Model selection is recorded in the task log so quality and cost can be compared after slice S1.

## 5. Skills and personas

Every task brief starts with its builder persona and reviewer persona.
The reviewer persona is a strict senior reviewer in the same field.
The lead runs an applicable installed skill and writes its rules into briefs sent to tools that do not have it.

| Kind of work | Skills to use |
|---|---|
| Start of any task | `project-orientation`, `task-standards` |
| A hard decision or design question | `al-muhasibi`, `superpowers:brainstorming` |
| Planning | `superpowers:writing-plans` |
| Building | `superpowers:test-driven-development`, `superpowers:executing-plans` or `superpowers:subagent-driven-development`, `superpowers:using-git-worktrees` |
| A failure or a bug | `superpowers:systematic-debugging` |
| Interface work | `frontend-design-pro`, `dataviz` for every chart, `design-audit` as the gate |
| Assistant and model work | `claude-api`; verify every API statement |
| Facts, data and statistics | `sanad-provenance` |
| Review | `strict-reviewer`, `code-review`, `security-review` for security-relevant changes, `superpowers:requesting-code-review`, `superpowers:receiving-code-review` |
| Before claiming anything is done | `superpowers:verification-before-completion`, `muhasabah-gate` |
| Git and GitHub | `github-flow`, `superpowers:finishing-a-development-branch` |
| Parallel work | `superpowers:dispatching-parallel-agents` |

| Work area | Builder persona | Reviewer persona |
|---|---|---|
| Repository, CI and operations | Senior platform engineer | Principal platform and supply-chain reviewer |
| Data contracts and public pack | Senior data engineer | Principal data quality and provenance reviewer |
| Synthetic world and simulation | Senior simulation engineer | Principal statistical simulation reviewer |
| Privacy and release | Senior disclosure-control engineer | Principal privacy and adversarial reviewer |
| Backend and stores | Senior backend and database engineer | Principal backend security reviewer |
| Economic methods | Senior applied economist and calculation engineer | Principal economic-methods reviewer |
| Front end and visualisation | Senior bilingual product engineer | Principal design, accessibility and data-visualisation reviewer |
| Assistant and catalogues | Senior AI systems engineer | Principal AI safety and evaluation reviewer |
| Story and operations | Senior demonstration producer | Principal operational-readiness reviewer |

## 6. Slice dependency graph

```mermaid
flowchart LR
  S0["slice S0 Foundation"] --> S1["slice S1 Technical spike"]
  S1 --> S2["slice S2 Public pack, frame, spine, places and investment sources"]
  S2 --> S3["slice S3 Living map and Public-only answer"]
  S3 --> S4["slice S4 Synthetic world, months, presence and traffic"]
  S4 --> S5["slice S5 Privacy engine and release"]
  S5 --> S6["slice S6 The flagship location choice"]
  S6 --> S7["slice S7 The other journeys and the three services"]
  S7 --> S8["slice S8 The four cases and the assistant"]
  S8 --> S9["slice S9 Company seats and the question log"]
  S9 --> S10["slice S10 Proof and story"]
  S10 --> S11["slice S11 Hardening and hand-over"]
  S11 --> L[L5, L6, L7 and L9, in order]
```

No slice overlaps another slice's gate.
Tasks inside a slice may run concurrently only where this plan names disjoint scopes.
Integration and gate tasks run after all of their slice dependencies.
Each slice ends with its review follow-up task, which closes every proposed open item of the slice's reviews before the gate (REV-41); it is the last task of the slice in [TASKS.md](../TASKS.md).

The slice numbers of the earlier plan are kept, so that slice references across the pack and in the decision records stay valid. Slices S1 to S5 and S8 to S10 grow; slice S6 becomes the flagship location choice in full depth, and slice S7 the other journeys and the three services; [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 15 then narrows slice S9 to the company seats and the internal question log. The table shows where the work of decisions 0016, 0017, 0019, 0022 and 0023 lands.

| Work | Slice | Tasks |
|---|---|---|
| The 77 added portal datasets, both portal hosts and the Public split rule | slice S2 | S2-T01, S2-T11 |
| The investment sources: the FDI projects dashboard and the agency's pages | slice S2 | S2-T01, S2-T12 |
| The tender source and the apportioning weight for drawn shapes | slice S2 | S2-T13 |
| Real business points and the living map's Public layers | slices S2 and S3 | S2-T06, S3-T12 |
| Drawn areas, radii and walk or drive times by hour | slices S1, S3 and S6 | S1-T03, S3-T04, S3-T13, S6-T07, S6-T19 |
| Synthetic labour and residence records attached to the register companies ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md)), monthly periods, event days and hourly flows | slice S4 | S4-T02, S4-T03, S4-T04, S4-T07, S4-T08 |
| Presence counts, traffic link speeds, monthly periods and the register-company list through the privacy engine | slice S5 | S5-T01, S5-T03, S5-T09, S5-T10 |
| Road assignment with one fixed volume-delay rule | slices S1, S5 and S6 | S1-T11, S5-T09, S6-T08 |
| Presence counts, crowd density, traffic and synthetic density on the map | slice S6 | S6-T03, S6-T08 |
| The six income indicators with monthly trends | slice S6 | S6-T02, S6-T09 |
| Best location, the reverse, similar areas and reachable access | slices S5 and S6 | S5-T14, S6-T11, S6-T12, S6-T13 |
| Journeys D1 and D3 to D7 and the three services | slice S7 | S7-T01 to S7-T05, S7-T07 to S7-T13 |
| The four cases with their sample files, and the assistant across every module | slice S8 | S8-T01 to S8-T06, S8-T08, S8-T09 |
| Each case sample file bound to the seat that loaded it | slice S9 | S9-T02 |
| The six self-serve sources of decision 0019 (night-time lights, population by age and sex, weather history, relative busyness of named venues, a further places source, and the live traffic provider, which has no registry row, table or cached file) | slice S2 | S2-T01, S2-T14, S2-T15, S2-T16 |
| The Public source of each series that card C30 forecasts | slice S2 | S2-T17 |
| Layers and cards of night-time radiance, relative busyness and population by age and sex (cards C36 to C38) | slice S3 | S3-T12, S3-T14 |
| The pooled hourly anchor, the weather profiles and the population grid as weights | slice S4 | S4-T09, S4-T10 |
| Forecasts of published series and of released monthly statistics, and entry and closure base rates (cards C30 and C31) | slice S6 | S6-T14, S6-T15 |
| People present by pay band and the site demand and revenue estimate (cards C32 and C33) | slice S6 | S6-T16, S6-T17 |
| The optional 3D view and the optional live traffic provider switch | slice S6 | S6-T18, S6-T19 |
| The catchment-share scenario and the revenue range of the user's outlet (cards C34 and C35) | slice S7 | S7-T14, S7-T15 |
| The national GIS centre's layers, property sales and bank credit, tenders, district cooling and the ten open-data families ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) items A3, A8 and A10) | slice S2 | S2-T19 |
| The public source of tenders by buying entity and category, fetched and registered by S2-T19 and shown in full, with the portal's terms read and recorded, never as a condition of fetching or showing (item A10; decision 0026) | slice S2 | S2-T13 |
| Building heights for all of Qatar (item A2) | slice S2 | S2-T20 |
| All of Qatar in 3D with a clock, and the switch of the three map modes: the open map, satellite and the owner's capped photorealistic 3D mode (items A2 and A7; the switch and the modes of item A7 move to the look's task S3-T15 if it enters TASKS.md first) | slice S3 | S3-T16 |
| The national GIS centre's layers among the living map's Public layers (item A3) | slice S3 | S3-T12 |
| Address search in the ask bar and the place picker (item A7) | slice S3 | S3-T03 |
| The financial centre's firms by tower (item A6) | slice S3 | S3-T17 |
| Talent available near this site: the talent pool and the competing demand side by side, qualified people per competing job within reach from the two released tables (MTH-122), at 10, 20 and 30 minutes' drive, with aggregate home-to-work flows from each whole home municipality to the site's snapped catchment (PRV-131), under the cases of item A1 | slice S6 | S6-T20 |
| Movement aggregates carry age band, gender and nationality group (item 16) | slices S4 to S6 | S4-T04, S4-T08, S5-T09, S6-T02, S6-T03 |
| No catchment beyond 30 minutes; talent answer cut-offs 10, 20 and 30 (item 17) | slices S3 and S6 | S3-T04, S6-T20 |
| Staffing pay bands, pay benchmarks and the labour-market view under item A1 | slice S7 | S7-T03, S7-T08 |
| The quarterly price series of item A8 on the forecast-series record | slice S2 | S2-T17 |
| Integration of S2-T19 and S2-T20 into the slice S2 gate | slice S2 | S2-T08 |
| The best three sites, a company's own branches and "how sure" (item A5) | slice S6 | S6-T21 |
| The "how sure" line beside the catchment-share scenario and in the `branch_check` playbook (item A5) | slices S7 and S8 | S7-T14, S8-T01 |
| Property prices per square foot, guide price against deal price, and affordability (item A8) | slice S6 | S6-T10 |
| Site fit's plots, shown only as permitted by zoning and looking empty, and zoning as a criterion of site fit and of the ranking (items A3 and 12) | slice S6 | S6-T11, S6-T12 |
| The site answer's order: people working here and people living here first (item 11) | slices S6 and S8 | S6-T02, S8-T01 |
| The decision question bank, without its ministries' group or any N1 question retired by decision 0046, seeding the catalogues and the golden and exceed sets after S6-T04's recount (items A9 and 15; decision 0046 item 1) | slices S6 to S8 | S6-T04, S8-T05 |
| Asking aloud and hearing the answer, a confirmed transcript routed exactly as typed text (item A4) | the voice enhancement, after the final go-live of slice S11 (proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part D) | S8-T10, with the speech part of S8-T01 |
| The data rule's amendments to existing tasks (item 12) | slices S4 to S9 | S4-T02, S4-T03, S4-T08, S5-T02, S5-T03, S5-T10, S6-T11, S6-T12, S6-T14, S6-T15, S6-T17, S7-T10, S9-T03 |
| A product for companies only, designed for its three personas: the oversight seat, its read functions and every ministry-only view leave version 1, the ledger stays as the internal question log with no screen, and scene 7 of the guided story becomes the international entrant's headquarters evidence pack (item 15) | slices S9 and S10 | S9-T01, S9-T03, S9-T04 (withdrawn), S10-T03 |
| Optional free CDSE backup cache; no analytical or display output (proposed decision 0066) | slice S2 | S2-T41 |
| Reviewed product-to-activity-to-occupation crosswalk (decision 0070 item B3) | slice S2 | S2-T47 |
| Older awarded pages, one-time cached enrichment after the slice S2 gate (decision 0070 item E) | slice S2, after its gate | S2-T46 |
| Company web pages: address, website and activity for register and financial-centre companies (decision 0074 item 8) | slice S2 | S2-T48 |
| Public asking-rent context from a property listing source, never calculator prefill (decision 0070 item B2) | slice S6 | S6-T40 |
| Awards and supplier release with its card family (decision 0070 item B1) | slice S7 | S7-T35 |
| Typed reference to an earlier answer item in the chain slot (decision 0070 item C) | slice S8 | S8-T19 |
| Live/staging setup, promotion and rollback with public_only build/load; the first map must not wait for setup (decision 0071 items 5 and 6; L-1219) | slice S3, before its gate | S3-T28 |
| Protected-release two-run freeze, register, exit-7 install/start and promotion operations (decision 0071 items 5 and 6; L-1219) | slice S11, before its gate | S11-T09 |
| Release-coverage register and its check (proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part A) | slice S5; built as soon as the record is approved | S5-T15 |
| Staging and live path for an unfrozen `protected` release (proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part B items 7 to 10) | slice S5, before its gate | S5-T16 |
| First area pay and commute views, planned deliveries `R20` and `R21` (proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part B) | slice S5, before its gate | First parts of S6-T01 and S6-T02, and of S6-T07, S6-T08 and S6-T13 |
| The 47 open questions of the map and the ten layers without a view, each with its own answer (proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part E) | slices S6, S7, S8 and S10, planned deliveries `R20` to `R39`; the pay question and the traffic layer are first shown in slice S5 | The table of part E; 44 new boxes in 24 tasks of slices S6 to S8 |
| The snapshot archive, explicit reviewed snapshot references, re-fetch cadence and dated price inputs ([decision 0045](decisions/0045-eiis-own-capabilities-and-the-snapshot-archive.md)) | slice S2 | S2-T27; amendments to S2-T19 and S2-T08 |
| Three-site sensitivity, staffing geography, the Qatari day and time-dependent reach (capabilities 1, 2, 3 and 6) | slices S3, S5, S6 and S7 | S3-T16, S5-T14, S6-T03, S6-T07, S6-T13, S6-T20, S6-T21, S7-T05 |
| Visitor opportunity through permitted movement splits and separate Public hotel and venue evidence (capability 4) | slices S3, S6 and S7 | S3-T14; amendments to S6-T03 and S7-T08 |
| Break-even breakpoints and reversible re-ranking (capability 5) | slices S7 and S8 | Amendments to S7-T01 and S8-T17 |
| Import origins, local demand, suppliers and tender corridors (capabilities 7 and 10) | slice S7 | S7-T02, S7-T11; amendment to S7-T09 |
| Physical growth beside register and licence change (capability 8) | slice S7 | Amendment to S7-T10 |
| Pay growth separated from workforce composition (capability 9) | slices S6 and S7 | S6-T09, S7-T08 |
| Two registers, 3D heights and parcel readiness (capability 11) | slices S3 and S6 | S3-T12, S3-T16, S3-T17; amendment to S6-T12 |
| Licensed-versus-operating evidence, family-cohort catchments and hotel seasonality (capability 12) | slices S3, S6 and S7 | S3-T12, S6-T14; amendments to S6-T02, S7-T07 and S7-T08 |
| The own-data CSV overlay and "nothing sent" receipt (capability 13) | slice S8 | S8-T18; guided-story amendment to S10-T03 |
| Guide/deal prices, affordability, planned-rail access and price against bank credit (L1, L2, L3 and L7) | slices S2, S6 and S10 | S2-T17, S6-T14; amendments to S2-T19, S6-T10, S6-T37 and S10-T03 |
| Cheaper-location trade-offs, readiness screening and land cost in economics (L4, L5 and L6) | slices S6 and S7 | Amendments to S6-T12, S7-T01 and S7-T05 |
| Golden-scenario lead moments and Explore's privacy snap and land-and-price lens | slices S6, S8 and S10 | Amendments to S6-T37, S10-T03 and the slice S8 and S10 gates |
| Decision 0047 backlog items already delivered by decision 0045 (items 1, 2, 3, 8, 13, 14, 15, 16, 18, 19, 23 and 30, plus the cited parts of items 6, 9, 24 and 28) | slices S2 to S10 | The exact decision 0045 mapping rows cited by decision 0047 item A, with no duplicate amendment |
| Announced-project revisions and independent milestones (item 20) | slice S2 | S2-T30; amendment to S2-T08 |
| Public context and scenario backlog amendments (items 4 to 7, 9, 10, 12, 17, 22, 24 to 26, 28 and 29) | slices S3, S6 and S7 | S3-T12, S6-T03, S6-T12, S7-T01, S7-T02, S7-T08, S7-T09, S7-T10 and S7-T11 |
| Health, school and age-specific service catchments (items 11, 21 and 27) | slice S7 | S7-T24, using S2-T29, S3-T12, S3-T14 and S6-T13 |
| EII's acceptance targets and demonstration order | slices S2, S5, S6, S7, S8, S9 and S10 | TST-268 to TST-276, PRV-137 and PRV-138; the gate sentences of decision 0047 items B and D |
| The eight everyday capabilities of the map screen ([decision 0065](decisions/0065-eight-everyday-capabilities-of-the-map-screen.md)) | slices S7 and S10 | S7-T28 to S7-T34, S10-T08 |
| Seventeen map and evidence requests, three held sources without a use and the search for five sources ([decision 0254](decisions/0254-a-home-in-the-plan-for-seventeen-map-and-evidence-requests.md)) | slices S6 and S7 | S7-T36; amendments to S6-T04, S6-T37, S6-T38, S6-T39, S7-T02, S7-T09, S7-T10, S7-T11, S7-T12 and S7-T28 |

## 7. Estimated effort

These are planning estimates, not commitments or calendar dates.
ASSUMPTION: one agent-hour means one focused builder hour excluding independent review and queue time.
[Decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) grows version 1 by a large factor, and the owner accepted this. The earlier figures below were made for the smaller scope; they are kept as a record and are not estimates of the slices as now planned.

| Slice | Estimated builder effort | Uncertainty |
|---|---|---|
| slice S0 | 36–52 agent-hours | Medium |
| slice S1 | Earlier figure 32–48 agent-hours, before a spike task was added; set again after slice S1 | High |
| slice S2 | Earlier figure 64–96 agent-hours, before the added sources; set again after slice S1 | High |
| slice S3 | Earlier figure 72–112 agent-hours, before the living map; set again after slice S1 | High |
| slice S4 | Earlier figure 80–128 agent-hours, before monthly periods, event days and flows; set again after slice S1 | High |
| slice S5 | Earlier figure 96–144 agent-hours, before counts, monthly periods and the company lists; set again after slice S1 | High |
| slice S6 | Not estimated: the scope is new under decision 0016; set after slice S1 | High |
| slice S7 | Not estimated: the scope is new under decision 0016; set after slice S1 | High |
| slice S8 | Earlier figure 80–128 agent-hours, before the cases and the other journeys; set again after slice S1 | High while OI-01 is open |
| slice S9 | 56–88 agent-hours | Medium |
| slice S10 | 56–88 agent-hours | Medium |
| slice S11 | 40–64 agent-hours | Medium |

The lead re-estimates every slice after slice S1 from measured task throughput, review load and spike results.
OI-02 remains open, so the estimates must not be converted to a demonstration date.

## 8. slice S0 — Foundation

**Goal.** Establish the environment, structure and dependencies first, then make every later change checkable.

**Visible outcome.** A person can clone the repository, inspect the pinned structure, run `./eii preflight` and `./eii test`, and see green CI.

**Scope.** Repository scaffolding, the `uv` workspace, three Python packages, web skeleton, developer checks, CI, database portability, command shell, boundaries, sandbox proof, pins and repository settings.

**Out of scope.** Product facts, public fetchers, release data, map features and assistant behaviour.

**Dependencies.** Documentation pack approved; no code slice.

**Tasks.**
- S0-T01 — Scaffold the pinned repository structure and tool configuration.
- S0-T02 — Create the `uv` workspace with `eii_core`, `eii_custodian` and `eii_product`.
- S0-T03 — Create the React and TypeScript web application skeleton.
- S0-T04 — Configure lint, format and type checks.
- S0-T05 — Configure Python and web test runners behind `./eii test`.
- S0-T06 — Install pre-commit checks, including secret and identifier teeth and a commit guard that refuses a staged local secret value without printing it.
- S0-T07 — Build CI for tests, documentation, secrets, identifier patterns and the hosted-runner sandbox proof.
- S0-T08 — Add Compose and read-only store preflight probes, including foundation preflight when `EII_RELEASE_DIR` is unset.
- S0-T09 — Create the `./eii` command skeleton, including `db-up` and `db-down`.
- S0-T10 — Add the three-plane import-boundary test.
- S0-T11 — Add local and hosted-runner sandbox sentinel tests for `build-world` and `build-release`, including unprivileged-user-namespace setup and a read-only mounted engine-extension folder populated before sandbox entry.
- S0-T12 — Record version pins and retreat pins.
- S0-T13 — Add official-reference notes for newer libraries.
- S0-T14 — Apply GitHub repository settings under OI-13.

**Parallel work.** After S0-T01, T02 and T03 may run in parallel on `core/`, `custodian/`, `product/` and `web/`; T04 to T07 are serialized on shared configuration; T08, T10, T11 and T13 may then run in disjoint paths. T09 follows T08. T14 runs last and changes no repository file.

**Gate: all statements must be true.**
- CI is green.
- With `EII_RELEASE_DIR` unset, `./eii preflight` exits zero in foundation mode: release, load-receipt, embedded-reader and recorded-replay checks report `WARN not_configured`; every other check retains its normal severity as the preflight table of document 13 defines it (the tiles, glyphs and interface fonts row warns until a freeze bundle exists; [decision 0020](decisions/0020-freeze-bundle-check-and-project-database-port.md)).
- `./eii test` exits zero.
- Boundary and sandbox tests exist and pass.
- The independent reviewer returns `APPROVED`.

**Cut first.** No gate item is cut. Optional developer convenience beyond the pinned commands is omitted first.

## 9. slice S1 — Technical spike

**Goal.** Prove the uncertain joints on the build machine before feature construction.

**Visible outcome.** A person can open the spike page, see Arabic labels over hexagons, a drawn shape and a drive-time area that changes with the hour, and road links whose simulated speeds change through the day, and inspect recorded performance, routing, assignment, tile, store, sandbox and gateway results.

**Scope.** Map and glyph proof, frame-rate proof, routing conversion of isochrones at different hours of day, of a free-drawn polygon and of a radius, a road-assignment proof with one fixed volume-delay rule, range requests, one parity query, sandbox enforcement, typed-decision gateway and exact pin confirmation. The rules configuration fixes `export_parameter_set` = `A` and the presence and flow parameters of PRV-59 before the first world build (PRV-59, PRV-120; open item OI-35), and the gate records the number of monthly periods shown first ([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md), PLN-25). The name `presence_base` is not used.

**Out of scope.** Production screens, complete public pack, visitor text and any run-time gateway use.

**Dependencies.** slice S0.

**Tasks.**
- S1-T01 — Prove Arabic labels, self-hosted glyphs and hexagons under labels.
- S1-T02 — Measure 110,000 hexagons and 50,000 particles at 60 frames per second.
- S1-T03 — Convert in-process walk and drive isochrones at different hours of day, a free-drawn polygon and a radius into exact shapes and into snapped grid cells.
- S1-T04 — Serve tiles with valid range requests.
- S1-T05 — Run one PostgreSQL and DuckDB parity query.
- S1-T06 — Prove sandbox enforcement with no fallback.
- S1-T07 — Build the offline typed-decision gateway contract, providers, records, policy and boundaries.
- S1-T11 — Assign one hourly origin-destination fixture to the routing graph with one fixed volume-delay rule, and animate the hourly link speeds on the map.
- S1-T13 — Make the serve command of the performance spike store native traces, and make its page show the renderer at load and refuse a software or remote renderer, or a capped frame rate, at once (added by a re-plan of 2026-11-13).
- S1-T12 — Record the two native frame-rate traces of the map spikes on the host of the build machine (split from S1-T02 and S1-T11).
- S1-T08 — Requalify `evals/typed_decisions/`, reproduce the admitted measurement within its stated intervals, run every choice case in both fixed option orders, confirm pins and record any accepted alternative.
- S1-T09 — Fix `export_parameter_set` = `A` and the presence and flow parameters of PRV-59 in the rules configuration before the first world build, and record the number of monthly periods shown first.
- S1-T10 — Close every proposed open item of the slice's reviews before the gate (REV-41).

**Parallel work.** T01–T04 own separate spike fixtures; T05 owns store spike files; T06 owns sandbox fixtures; T07 owns `gateway/`; T11 owns the assignment spike fixtures and follows T02 and T03; T12 follows T02 and T11 and owns the native trace files; T08 follows T02 to T07 and T11 and owns run artefacts (T12 waits for the owner at the console and closes with the gate's addendum, by a re-plan of 2026-11-13). Shared dependency pins are confirmed only by T08; a task that installs a package adds its row at the exact and retreat pins its brief names, for T08 to confirm. T09 follows T08 and owns the rules configuration. T10 runs last.

**Gate: all statements must be true.**
- Arabic labels render with self-hosted glyphs.
- Hexagons remain under labels.
- 110,000 hexagons and 50,000 particles render at 60 frames per second.
- An isochrone is turned into grid cells.
- Walk and drive isochrones at different hours of day, a free-drawn polygon and a radius are each kept as an exact shape and turned into whole grid cells, deterministically.
- One hourly origin-destination fixture is assigned to the routing graph with one fixed volume-delay rule, deterministically, and the hourly link speeds animate on the map.
- Tiles are served with range requests.
- PostgreSQL and DuckDB answer one parity query.
- The sandbox works.
- Each item passes its named test.
- A technical alternative is accepted only if it keeps the same user-visible capability, passes the same assertion and is recorded as a decision.
- No fallback is permitted for sandbox enforcement, store parity or any security check.
- `export_parameter_set` (default A) and the presence and flow parameters of PRV-59 are fixed in the rules configuration before any world is built (PRV-59, PRV-120; open item OI-35). The name `presence_base` is not used.
- The number of monthly periods shown first is recorded (PLN-25).

**Cut first.** No security, parity or sandbox assertion is cut. Decorative spike presentation is removed first.

## 10. slice S2 — Public pack, frame, spine, places and investment sources

**Decision 0040 source work and named sub-steps.** [decision 0040](decisions/0040-public-trade-sources-and-held-tables-in-use.md) adds the following; no non-queued task is amended and no completed evidence is relabelled. Each item belongs to this slice's existing integration and review gate.

- **S2-T23 — Comtrade registry and free-plan fetch.** First step: read and record the source's own page: licence words, version, registration or tier, for each source before fetch. Depends: S2-T01, S2-T21. Acceptance: publisher, dataset/page, licence, version, retrieval date, hash, declared schema/counts, typed release contracts and reviewed hosts; header-only keys from the two named environment variables, read only in the lead's shell; free daily/per-call budgets recorded without keys; split year/flow/chapter and split an exact-limit response again, including the Public API limit; secondary used only after primary daily exhaustion; no Deliver/Bulk/Async and multi-day scheduling; planted query-key, truncation, budget-exhaustion and secret-in-error cases fail; all tests/CI use invented recorded responses, no network or key; terms recorded before any committed value; unmet free-plan coverage records gap size and plan price for the owner; invented responses only, no network or key in tests/CI. Scope and full criteria: TASKS.md, S2-T23.
- **S2-T24 — BACI registry and free download.** First step: read and record the source's own page: licence words, version, registration or tier, for each source before fetch. Depends: S2-T01, S2-T21. Acceptance: publisher, dataset/page, licence, version, retrieval date, hash, declared schema/counts, typed release contracts and reviewed hosts; publisher version and Etalab 2.0 lead verified on its own page, not assumed; HS revision, units, coverage and reporter reconciliation recorded; complete file/hash/schema/row-count checks and invented malformed-response fixtures pass; no value committed without confirmed open licence and attribution; registration or paid-tier obstacle recorded for owner; invented responses only, no network or key in tests/CI. Scope and full criteria: TASKS.md, S2-T24.
- **S2-T25 — Gravity and finished Atlas downloads.** First step: read and record the source's own page: licence words, version, registration or tier, for each source before fetch. Depends: S2-T24. Acceptance: publisher, dataset/page, licence, version, retrieval date, hash, declared schema/counts, typed release contracts and reviewed hosts; each source independently records page, licence words, version and access tier; Gravity version/Etalab lead verified; Atlas country-product-year and country-partner-product-year finished downloads only, no rebuild; HS revision, country keys, units and missing coverage recorded without inferred detail; immutable receipts, hashes, schema/row-count checks and invented-response failures pass; registration or paid tier is an owner open item; invented responses only, no network or key in tests/CI. Scope and full criteria: TASKS.md, S2-T25.
- **S2-T26 — Benchmark sources and trade mirror reconciliation.** First step: read and record the source's own page: licence words, version, registration or tier, for each source before fetch. Depends: S2-T23, S2-T24, S2-T25, S2-T03, S2-T19. Acceptance: publisher, dataset/page, licence, version, retrieval date, hash, declared schema/counts, typed release contracts and reviewed hosts; read each source page independently and confirm Qatar coverage, historical versus forecast fields, version, licence and tier; unconfirmed ILOSTAT remains unavailable, never replaced with invented data; portal imports, Comtrade reporter/mirror and BACI compared by partner/year with each published figure separate, gap and known causes recorded, unknowns explicit; currencies, valuation, HS revision, periods and coverage mismatches never silently combined; complete receipts and invented-response tests; registration/paid-tier obstacles and free-plan gaps recorded for owner; invented responses only, no network or key in tests/CI. Scope and full criteria: TASKS.md, S2-T26.
- **S2-T08, trade-source assembly.** Additional dependencies: S2-T23, S2-T24, S2-T25, S2-T26. Acceptance: Include S2-T23 to S2-T26 receipts, their lawful-access gaps and the reconciliation record in source completeness; no successful fetch is inferred from a registry row. Original criteria, review and gate remain; status queued in TASKS.md at this amendment.

**Decision 0045 archive and dated prices.** S2-T27 adds the immutable uncommitted-cache snapshot archive, explicit reviewed snapshot references with no latest-file fallback, closed re-fetch cadence and offline due listing. Depends: S2-T01, S2-T25. Deep because it pins hashes of released inputs; principal data-platform/provenance builder and strict provenance/security reviewer; full criteria and planted guards: TASKS.md, S2-T27. S2-T19 supplies each price's snapshot-dated "as of" and S2-T08 makes release assembly read every public input by reviewed hash; both keep their existing criteria and reviews.

**Decision 0046 source completion.** S2-T28 lifts the resolved skip reasons of eleven existing registry rows and fetches them through the normal seam with receipts and hashes; the accident table's year-partition plan is built and tested offline, and S2-T29 activates it through S2-T25's shared bounded reader. S2-T29 registers the newly assigned public pages as dated Public snapshots, extends the existing S2-T14 WorldPop age-and-sex row without a duplicate reader, and confirms only the direct-URL flags of S2-T19's two named GIS rows. S2-T29 is Deep for its host-scoped intermediate-certificate pins and hash-pinned inputs; its wrong-pin, other-host, disabled-verification, rule-10 and archive guards are in TASKS.md. S2-T08 includes both tasks' receipts, dated snapshots and recorded access failures in source completeness; no registry row is a successful-fetch claim.

**Goal.** Build the real public evidence base, its geography, the reviewed activity spine, the real business points of the map and the investment sources.

**Visible outcome.** A reviewer can inspect source receipts, query the frame and gazetteer, see the largest 200 codes, all food-service and playbook codes reviewed with the rest flagged, verify section 9 conflicts are reconciled, check four showcase areas and identify the flagship building. The reviewer can also inspect the registry rows of the 77 added portal datasets with the host each file came from, the full FDI project records with the credits, caveat and announced-estimate labels of PUB-87 and decision 0026, the structured records of the agency's pages, and the recorded tender-source and apportioning-weight confirmations. [Decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) adds the registry rows and Public tables of the five self-serve sources that it fetches, the recorded release of the places copy used and the recorded Public source of each series that card C30 forecasts.

**Scope.** Fetchers with hashes, licences and dates; a registry covering every Public input required anywhere in the pack; frame; gazetteer; `pub_population_municipality`, `pub_census_national`, `pub_census_zone`, `pub_census_district` and `pub_place_verification`; the pinned activity-spine review coverage; graph and public method tables; verified places and the real business points of the map; flagship selection by recorded data check; completed section 9 reconciliations and closure of OI-03; offline `spine_match` triage. Only `./eii build-public` opens source connections, with four named exceptions outside it: the optional traffic provider (OPS-70), the imagery provider for satellite tiles and address search (OPS-73), and the photorealistic 3D tile provider (OPS-74), each only from the running API process with its key present, the offline control not set, no storage of tiles or geocoding results and the provider hosts kept off the build-public allow-list (TST-248, TST-249, TST-255). Every source a visitor can read is used and shown in full in version 1, whatever its reuse terms. Each source's terms are read and recorded in document 04 in the publisher's own words with the date read. The registry records the stated licence or portal terms; `provider_terms` stays for a provider's interface used under that provider's own terms (PUB-95 and PUB-97); for every other source with no open licence covering the use, `licence_basis: owner_decision` means the owner's decision for a personal, local project ([decision 0026](decisions/0026-public-sources-used-in-full-locally.md)). No source needs to be named separately in a decision record. A source is read as a visitor's browser receives it, at a visitor's pace: no sign-in, paywall, robot check passed or back-end call with a key or token found in its pages. The host allow-list and fetch checks stay. An unfetched source, an unconfirmed file, address or schema, a failed check or access that needs any of those steps still leaves the source absent, with `NO_DATA` and its caveat; terms do not. Terms that need a permission or licence before real use are listed in document 17, DHA-102; they do not switch a source off or limit its display in version 1. The coverage bar uses and names the finest geography available from a visitor-readable source (PUB-82). After the reviewer has checked them against the source, the values listed by MTH-03 are written into the method cards. No value is invented.

[Decision 0017](decisions/0017-public-data-additions-and-public-splits.md) adds to this scope the 77 further portal datasets with their known traps; both portal hosts, `www.data.qa` and `www.data.gov.qa`, on the allow-list, with the host of each file recorded; the Public split rule for official figures by sex or nationality; the reviewed venue crosswalk; and the two investment sources of the national investment promotion agency: its FDI projects dashboard, read on every build into `fdi_projects`, and its sector, opportunity, incentive, set-up and law pages, loaded into structured records. The registry records for them the publisher's terms in its own words with the date read and the basis of use: the owner's decision for a personal, local project where no open licence covers the use ([decision 0026](decisions/0026-public-sources-used-in-full-locally.md)). Their parsers are tested on small synthetic pages of the same shape; nothing fetched is committed, and the data stays in `data/`. The slice also settles what decisions 0016 and 0017 leave to slice S2: the public source of tenders, the apportioning weight for drawn shapes and the page structure of the investment sources (PLN-25).

[Decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) adds to this scope five fetched sources that need contact with no one, each with its registry row (publisher, licence or terms, retrieval date and hash) and its Public table: night-time radiance by month (`ntl_blackmarble`, `pub_night_lights`); population by age and sex on a grid (`worldpop_qat_agesex`, `pub_pop_agesex_grid`); hourly weather history (`weather_openmeteo`, a hashed file of the public cache for the generator and no release table); the relative busyness of named venues (`busy_besttime`, `pub_venue_busyness`); a further places source (`places_fsq`, `pub_place_fsq`); and the optional live traffic provider (`traffic_tomtom_flow`, `traffic_tomtom_range`), which is listed in document 04 for its terms and attribution and has no registry row, no table and no cached file. `./eii build-public` fetches all five of them. The places source is fetched from the public copy on Source Cooperative (host `data.source.coop`, geospatially partitioned GeoParquet, read without an account). Each refresh selects the newest dated release through the copy's root listing and fetches only the files that cover Qatar from that release. Runtime registry evidence records the actual release date and the places are shown with it; every earlier dated snapshot is retained. Where a place of the copy disagrees with OpenStreetMap or Overture, which are current, the newer source wins (decision 0064 item 14). The relative-busyness source records the publisher's terms in its own words with the date read and the basis of use: the owner's decision for a personal, local project, with its values in the uncommitted public cache only, no test fixture and no part in the nightly live fetch. `TOMTOM_API_KEY` and `EARTHDATA_API_KEY` are read from the environment only; no test, gate or command needs either, and every fetcher is tested on hand-made fixtures in the documented response format. The population grid falls under the Public split rule with one stated case: whole cells of the published grid may be summed over an area the user chooses (S3-T14), which is not an apportionment, while no tabulated split is apportioned to a drawn area. The slice also records the Public source of each series that card C30 forecasts, or that a series has none and stays open. Under proposed decision 0066, `CDSE_CLIENT_ID` and `CDSE_CLIENT_SECRET` are tooling-only, environment-only, never disclosed or passed to product, generators, release or sandbox; defaults, tests, gates and the guided story need neither value nor cache. Only the lead-shell `./eii build-public --cdse-backup` form selects the optional unread backup; ordinary build-public never selects it. Provider hosts, request contracts, publisher and quota remain pending verification; no unverified host is admitted. The narrow unread CDSE public-cache exception changes no other provider storage rule.

[Decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) adds to this scope, so that the data is collected before the design of its use: the public layers of the national GIS centre's map service, read with no sign-in (land pricing by district, rail lines with planned stations and protection zones, health centres and their catchments, landmarks, the address locator, zoning, the official address points with the fields of PUB-105 only, the approved land parcels, commercial points, official boundaries, and a few fixed before-and-after views of the imagery history), with the centre's host added to the allow-list by a reviewed registry change; the measures of the Justice Ministry's two sales bulletins, with property type and use read from the Arabic label and the usage field through a reviewed table; the banks' credit by economic activity; public tenders by buying entity and category, with the portal's terms read and recorded; district-cooling capacity; the ten open-data families of item A10 (`trade_ext`, `survey_ext`, `price_ext`, `hotel_ext`, `talent_ext`, `jobseekers`, `utilities_ext`, `coverage_ext`, `fdi_stats` and `completions_ext`); and building heights for all of Qatar in the order of item A2. Every source a visitor can read is used and shown in full in version 1, whatever its reuse terms. Each source's terms are read and recorded in document 04 in the publisher's own words with the date read. The registry records the stated licence or portal terms; `provider_terms` stays for a provider's interface used under that provider's own terms (PUB-95 and PUB-97); for every other source with no open licence covering the use, `licence_basis: owner_decision` means the owner's decision for a personal, local project ([decision 0026](decisions/0026-public-sources-used-in-full-locally.md)). No source needs to be named separately in a decision record. Terms that need a permission or licence before real use are listed in document 17, DHA-102; they do not switch a source off or limit its display in version 1. No synthetic data stands in for rents or tenancies, vacancy, card spending, permit or approval status, school capacity or surveys, and no plot is stored as approved or available (item 12).

**Out of scope.** Synthetic records, privacy-protected statistics, model calls and final interface.

**Dependencies.** slice S1.

**Tasks.**
- S2-T41 — Optional lead-shell CDSE cache, verified free-allowance sizing, receipts/snapshots, credential inventories and offline isolation tests; depends S2-T01, S2-T02, S2-T27; hard; criteria TASKS.md S2-T41; default completeness does not need it.
- S2-T01 — Build allow-listed public fetchers, register every Public input required by the pack and complete source receipts and licence dispositions, with both portal hosts and the two investment-source hosts on the allow-list, and the five fetched sources of decision 0019 registered with the hosts that their fetch tasks fix, with no registry row for the live traffic provider; keep source connections on `./eii build-public` except the three optional API providers of OPS-70, OPS-73 and OPS-74, each only from the running API process under its key, offline and no-storage conditions, with provider hosts outside the build-public allow-list and fixture-only provider tests (TST-248, TST-249, TST-255); record the publisher's terms in its own words with the date read and the basis of use for every source, with `provider_terms` for a provider's interface used under that provider's own terms (PUB-95 and PUB-97), and `licence_basis: owner_decision` on the owner's decision for a personal, local project for every other source where no open licence covers the use.
- S2-T02 — Build the zone, district and grid frame, gazetteer, municipality population and national, zone and district census tables.
- S2-T03 — Build public series and customs inputs, then reconcile the section 9 conflicts and close OI-03.
- S2-T11 — Fetch, parse and register the 77 further portal datasets of decision 0017 with their known traps, under the Public split rule and with the reviewed venue crosswalk.
- S2-T12 — Read the FDI projects dashboard on every build into `fdi_projects` and the agency's sector, opportunity, incentive, set-up and law pages into structured records, tested on synthetic pages of the same shape, and confirm the page structure.
- S2-T04 — Build the pinned-coverage activity spine, flagged remainder, graph tables and human review queue.
- S2-T05 — Apply offline `spine_match` triage while retaining sign-off under [decision 0075](decisions/0075-activity-mappings-signed-by-model-review.md).
- S2-T06 — Build place records with `source_provider`, `licence` and `confidence` and the real business points of the map, build place-verification records, verify four showcase areas and choose the flagship building from the recorded data check.
- S2-T07 — Build `eii_core.calc` public calculations and worked-example regression tests.
- S2-T13 — Confirm the visitor-readable tender portal, used and shown in full with its terms read and recorded, or its absence for an access or technical reason, never its terms, and the apportioning weight for drawn shapes.
- S2-T14 — Fetch, aggregate and register night-time radiance (`ntl_blackmarble`), population by age and sex on a grid (`worldpop_qat_agesex`) and hourly weather history (`weather_openmeteo`), with their Public tables and cache files, tested on hand-made fixtures.
- S2-T15 — Register the places source `places_fsq` and its table `pub_place_fsq`, with a reviewed category mapping and the real-name collision checks extended to it; it is fetched from the public copy on Source Cooperative, only the files that cover Qatar, with the release date recorded and shown; where a place of the copy and a record of `pub_place` are duplicates, the record of `pub_place` is kept and the copy's row is not shown or counted.
- S2-T16 — Read the relative busyness of the named venues of a build-time list from the provider's interface into `pub_venue_busyness` as Public facts of `place_public` subjects (`busy_besttime`, [decision 0031](decisions/0031-venue-busyness-from-a-provider-interface.md)), inside `./eii build-public` only, with its values in the uncommitted public cache.
- S2-T17 — Record for each series of card C30 the Public source table that the pack holds, or that it holds none and the series stays open.
- S2-T28 — Fetch the newly unblocked public registry rows through the normal seam with receipts and hashes (the accident table's partition plan built offline, its activation in S2-T29), preserving the five existing skip reasons owned by S2-T14, S2-T15 and S2-T16 (decision 0046 item 4).
- S2-T29 — Register and fetch the public sources outside every registry as dated Public snapshots, the owner's scrape of the public award reports among them, activate the accident table, extend the existing WorldPop age-and-sex path, confirm only the two named GIS direct-URL flags, and prove host-scoped TLS pin refusals with another-maker security review (decision 0046 items 5 and 6).
- S2-T19 — Fetch and register the national GIS centre's layers, the measures of the two sales bulletins, bank credit by activity, tenders, district cooling and the ten open-data families of decision 0023 item A10, keeping only the fields PUB-105 allows; record the publisher's terms in its own words with the date read and the basis of use for every source; use and show every visitor-readable source in full under decision 0026; a planted registry row with no basis of use (`licence_basis`) is recorded with basis `pending`, stays in use and is refused for commit ([decision 0059](decisions/0059-publisher-terms-are-a-record-not-a-gate.md)); a planted source whose terms are not yet recorded stays in use and is listed as 'terms to be read', with the date checked; planted fixtures with absent or prohibitive terms remain in use with those terms recorded truthfully in the registry.
- S2-T20 — Give every building a height in the order of decision 0023 item A2 and measure the error of each fallback against the recorded heights.
- S2-T30 — Retain announced-project revisions and independently sourced milestones through S2-T12 and S2-T27, keeping announcements and observed investment separate with archived evidence and planted guards (decision 0047 item A20). Depends: S2-T12, S2-T27. Standard; full criteria and personas: TASKS.md, S2-T30.
- S2-T35 — Pin the expected values of sources without an open licence in the custodian data tests that only the lead's shell runs, with nothing committed ([decision 0064](decisions/0064-the-narrowing-rows-decided.md) item 4).
- S2-T36 — Register and read the financial centre's company register and give its company names to the collision inventory that S4-T05 calls ([decision 0064](decisions/0064-the-narrowing-rows-decided.md) item 5).
- S2-T37 — Read the newest dated release of the places copy at each refresh, with its date recorded and shown ([decision 0064](decisions/0064-the-narrowing-rows-decided.md) item 14).
- S2-T38 — Load employed people by municipality as a Public fact on the source's own geography ([decision 0064](decisions/0064-the-narrowing-rows-decided.md) item 15).
- S2-T39 — Read the agency's Arabic pages, add the full-page column once decision record 0029 settles it, and fill the FDI crosswalk by lead review ([decision 0064](decisions/0064-the-narrowing-rows-decided.md) item 32).
- S2-T47 — Build the reviewed product-to-activity-to-occupation crosswalk beside S2-T04's spine and S2-T07's calculation inputs. Depends: S2-T04, S2-T07. Full criteria and planted guards: TASKS.md, S2-T47; decision 0070 item B3. Runs before the slice S2 review follow-up and gate.
- S2-T48 — Search and fetch company web pages for register and financial-centre companies; extract company-level address, website and activity with provenance receipts and another-maker review ([decision 0074](decisions/0074-company-level-fields-of-the-owners-company-workbook.md) item 8). Depends: S2-T01, S2-T27, S2-T36. Full criteria and planted guards: TASKS.md, S2-T48. Decision 0076 governs the lead-shell opt-in command, full-page cache, scoped manifest and exact independent review; offline build evidence is in PROGRESS.md, while live criteria 1, 2, 4 and 7 remain lead-owned.
- S2-T49 — Build the Public tables `pub_register_company` and `pub_register_snapshot` from the commerce and financial-centre register files and their monthly snapshots ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) item 1; OI-162). Depends: S2-T02, S2-T27; S2-T36’s fetched page-name inventory is pending before S4-T05 under decision 0098 item 5 and does not delay the S3 register-file handoff. Full criteria and planted guards: TASKS.md, S2-T49. Runs before the slice S3 tasks that mount `pub_register_company`.
- S2-T08 — Assemble the public pack, record the publisher's terms in its own words with the date read and the basis of use for every source, a missing field recorded as pending ([decision 0059](decisions/0059-publisher-terms-are-a-record-not-a-gate.md)), with no terms-based release exclusion, confirm the coverage bar uses the finest geography available from a visitor-readable source (PUB-82), and complete the twenty-figure source review, the slice S2 confirmations (PLN-25) and OI-03 closure evidence.
- S2-T09 — After the reviewer has checked them against the source, write the values listed by MTH-03 into the method cards. The S2-C2 round-3 implementation reads tracked generation settings from `custodian/publicdata/review/s2_t09_generation_config.json` and packages same-run selected producer outputs through the existing pin writer; settings the pack does not state remain pending under OI-283. This is not the live build or its source review, and S2-T09 box 1 stays unticked.
- S2-T10 — Close every proposed open item of the slice's reviews before the gate (REV-41).

**Parallel work.** T01 precedes all data consumers. T02, T03, T04 and T12 then own disjoint publicdata modules; T11 follows T02 and owns the modules of the added portal datasets. T05 follows T04. T06 follows T02 and T01. T07 follows T03. T13 follows T01 and owns the tender-source and apportioning-weight records. T14 and T15 follow T01 and T02, and T16 follows T01 and T06; the three own disjoint publicdata modules; T17 follows T03 and T11 and owns the forecast-series record. T19 follows T01, T02, T11 and T13 and owns the modules of the sources of decision 0023; T20 follows T01 and T02 and owns the height fetchers and the height step of the asset pipeline. T30 follows T12 and T27 and owns the announced-project revision and independent-milestone records. T08 integrates all outputs, those of T19, T20, T28, T29 and T30 among them, and runs alone. T09 follows T08 and writes only values the reviewer has checked. T10 runs last.

**Completion accounting — decision 0098.** The statements below retain their full original obligations. Apply only [decision 0098](decisions/0098-s2-sources-follow-their-first-field-reader.md) items 2–8 and its **Box carry ledger**: pending, with a consumer and a start check; no original criterion is ticked by the carry. S2-T08 records the exact owning box, source key/table or cache role, actual technical state, selected identity if any, seat/cache and blocking handoff check. Shared path criteria keep their path evidence; unresolved U1–U8/N1–N9 aspects stay path. Accident activation S2-T29#11 and S2-T28#22's live-read constituent settle before S3-T12#11 starts and the S3 gate; #22's bound/offline-plan/refusal proof remains path. New operational carry schemas/validators still require implementation and independent review; current refusals remain. Tenders keep decision 0084. No gate-run stage order, twenty-figure review, regression pin rule, test, bound or normal merge condition changes.

**Gate: all statements must be true.**
- Every stored Public figure has URL, licence, retrieval date and hash.
- The independent reviewer checks twenty random figures against their sources.
- Every section 9 public regression example passes.
- The regression values that the method cards could not pin are produced, checked against the source and written into the cards.
- No file without a stated licence is committed.
- Every added portal dataset and both investment sources have registry rows; the registry records the host each file came from and, for every source, the publisher's terms in its own words with the date read and the basis of use.
- No fetched investment page, record or project is committed, and the parsers pass on synthetic pages of the same shape.
- The visitor-readable tender portal or its absence for an access or technical reason, never its terms, the apportioning weight for drawn shapes and the page structure of the investment sources are recorded (PLN-25). Under decision 0084 item 2, the registered tender source may be recorded `NO_DATA` with exact technical reason `own_run_pending` while its separate acquisition proceeds; no `pub_tender` is built until the verified archive is pinned and picked up. This does not tick PLN-25 or defer its terms reading. The tender confirmation's historical page hash and retrieval time are review evidence; a fresh archive binds its source and current fetch URL to the registry, its host to the reviewed page and terms hosts, and its verified visible-text terms hash to that confirmation after authenticating the raw terms-body snapshot (proposed [decision 0083](decisions/0083-tender-review-binding-for-fresh-fetches.md)). Under [proposed decision 0069](decisions/0069-the-tender-workbook-taken-as-is-and-the-portal-read-incrementally.md) items 1 to 5, tender evidence combines the dated awards workbook and complementary lists; the awarded list alone retains the first page wholly on or before the verified intake's latest parsed award date as its stop page, then reads exactly two continuity pages or to the list end if sooner. Under decision 0084 the portal lists are fetched in the tenders own run, in the background. The gate records the workbook hash and cut-off of the verified intake and one of two states: picked up, with the own run's retrieval date, archive hash, pages read, stop page, actual continuity-page count and last page read, or the closed intake reason for a full awarded-list read; or pending, with the source registered, its terms read and recorded, `NO_DATA`, reason `own_run_pending`, its caveat and no tender shown. A pending record is an absence for a technical reason, never the terms. The pages read, stop page, continuity-page count and last page are then recorded at pick-up, before S7-T09 starts (decision 0084 item 6; [decision 0085](decisions/0085-the-slice-s2-gate-wording-under-the-slow-work-rule.md) item 7); the other five lists remain full reads and ordering refusals, including a margin card newer than the cut-off, remain blocking. The two-page detector assumes newest-first order beyond its margin; the full older-page read after the S2 gate re-checks the whole list under the owner's decision of 2026-11-20 on the join test (decision 0069 item 3). The cut-off describes the newest date the incomplete workbook reaches, not complete historical coverage (item 4).
- The five fetched sources of decision 0019 each have their registry row with publisher, licence or terms and retrieval date; every fetched file has its hash; nothing fetched is committed; the relative-busyness source is registered on the provider's terms (`provider_terms`, [decision 0031](decisions/0031-venue-busyness-from-a-provider-interface.md)) and is left out of the nightly live fetch; the live traffic provider is listed in document 04 for its terms and attribution and has no registry row, table or cached file; and the fetchers pass on hand-made fixtures with no key and no network.
- The release of the places copy used, with its date, is recorded; the Public source of each series that card C30 forecasts, or that it has none, is recorded (PLN-25).
- Every source of decision 0023, the ten open-data families of item A10 among them, has its registry row with its publisher, licence or basis of use, terms read and retrieval date; terms never switch off a visitor-readable source or limit its release or display; a planted registry row with no basis of use (`licence_basis`) is recorded with basis `pending`, stays in use and is refused for commit ([decision 0059](decisions/0059-publisher-terms-are-a-record-not-a-gate.md)); a planted source whose terms are not yet recorded stays in use and is listed as 'terms to be read', with the date checked; planted fixtures with absent or prohibitive terms remain in use with those terms recorded truthfully in the registry; no field that the decision says is never taken is stored; and every building has a height with its source and the measured error of each fallback.
- Eleven of the twelve unblocked public sources fetch through the normal seam with receipts and hashes, and the accident table's year-partition plan and refusals pass offline until S2-T29 activates it through the shared bounded reader.
- The sources of S2-T29 have normal-seam registry rows and dated Public snapshots, with wrong-pin and other-host TLS attempts refused.
- S2-T30's announcement revisions and independently sourced milestones retain their archived inputs and remain separate from observed investment, with missing evidence rather than an invented value.

**Cut first.** No gate item is cut; a scope change is an owner decision under section 20.

**Post-gate acquisition (decision 0070 item E).** S2-T46 fetches the older awarded portal pages once after the
slice S2 gate and keeps cached enrichment joined to the registered workbook by tender id. This is acquisition
beside S2-T19 and S2-T29, using S2-T27's receipts and immutable snapshots. Depends: the approved slice S2 gate,
S2-T19, S2-T27 and S2-T29. It is excluded from S2-T10's blanket dependency and is not a prerequisite of the gate
or S2-T08. S7-T35 consumes its reviewed output. Full criteria and planted guards are in TASKS.md, S2-T46.

## Audience-origin removal sequence — decision 0035

Decision 0035 replaces visible-origin clauses in the slice scopes and existing task criteria with absence tests and explicit backend marker checks; it does not remove source-chain checks or method honesty. The sequence starts at the map base S3-T18 and its standing script S3-T19, then proceeds through S6-T26, S7-T21, S8-T11, S9-T07, S10-T07 and S11-T08. The per-slice task bullets below and TASKS.md give dependencies. Each slice integrates the removal before its existing gate and review follow-up, whose order and other conditions are unchanged. S4-T01, S5-T04 and S9-T01 implement the explicit backend origin and generator metadata in contracts, release manifests, databases and ledgers with planted missing-marker tests. Slices S4 and S5 draw no audience mark and need no removal task. Under proposed decision 0308 the first area views of slice S5 are an audience surface: they run the standing check of S3-T19 themselves, and S6-T26 keeps the rest.

S2-T36 supplies the financial-centre register's company-only acquisition and
complete-name contribution (decision 0064 item 5, supplied task text). It adds no
release table and retains the geocoded file input. The lead's reviewed activation
and live receipt remain required; tests use invented shapes only.

## 11. slice S3 — Living map and Public-only answer

**Decision 0040 source work and named sub-steps.** [decision 0040](decisions/0040-public-trade-sources-and-held-tables-in-use.md) adds the following; no non-queued task is amended and no completed evidence is relabelled. Each item belongs to this slice's existing integration and review gate.

- **S3-T06, public-source fact bindings.** Additional dependencies: S2-T23, S2-T24, S2-T25, S2-T26. Acceptance: Bind new public source tables to typed returned facts and complete source chains; all arithmetic is tested code and no model argument escapes a closed schema. Original criteria, review and gate remain; status queued in TASKS.md at this amendment.


**Goal.** Deliver the living map's Public layers and the first complete answer before any synthetic world or model exists.

**Visible outcome.** A person sees the map of Qatar with real geography, roads, real business points, FDI projects and Public statistics on their official geography; draws an area, sets a radius or picks a walk or drive time and sees the Public layers for that exact shape; and asks the flagship question in English or Arabic and receives a Public-only answer on the Stage and Brief with inspectable source chains.

**Scope.** Dual stores, first tools, calculation facts, catalogue foundations, API stream, Stage, Brief, Fact chip, provenance, evidence drawer, bilingual opening and design audit. The living map's Public layers: real business points, FDI projects under PUB-87 and decision 0026, and Public statistics on their official geography, with any value apportioned to a drawn shape labelled Inferred; and area drawing (a drawn area, a radius, or a walk or drive time from any point) for those layers. FDI projects are shown in full, with no field dropped at loading; every field may appear on cards, lists and the map. Each card, list and map legend carries collapsed credits naming the agency as publisher, the data gatherer as the page names it, the date read and a link to the dashboard, with the page's caveat: the data "includes estimates of publicly announced projects" and "does not capture all investment projects". Capital and jobs are labelled as announced estimates, never added to measured figures or shown beside them without that label. [Decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) adds to the Public layers night-time radiance by area and month, the relative busyness of a named venue as a Public fact of its place, and population by age and sex from whole cells of the published grid summed over an area (cards C36 to C38); each is a Public fact with its source chain, worded as the card states it.

[Decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) adds all of Qatar in 3D, with building heights marked as estimates, and a clock (sunlight with shadows on the buildings in view wherever a height exists, under a measured building cap ([decision 0048](decisions/0048-the-shadow-clock-serves-every-area.md)), the map's light and sky, night lights at dusk, a time scrubber and a before-and-after swipe, which may also show two fixed views of the imagery history of S2-T19); the three map modes with their switch: the open map, the default and the only mode that needs no network; satellite, the imagery provider's tiles passed through the product's own server under `ESRI_API_KEY`; and the owner's photorealistic 3D mode, whose key `MAPTILE_API_KEY` only the product's own server reads and adds to each tile request on a same-origin route, so that the browser never holds it. That mode is the one paid service, capped by the owner at USD 20 in total: every billable tile request is counted project-wide and refused once the count reaches 3,333 (a higher price read when the mode is built lowers that count), no view has a per-view tile budget ([decision 0063](decisions/0063-the-photoreal-spend-meter-and-the-operational-fact-chip.md)), and the mode is never mixed with another basemap in one view. The satellite and photorealistic 3D modes show the attribution their tiles carry, store no tile, run online only and are never called by a test or by continuous integration. The slice also draws the national GIS centre's layers among the living map's Public layers (S3-T12), adds the live address search of the ask bar and the place picker, whose results are never stored, and draws the financial centre's firms counted per tower, with district-level firms as counts, never as building points.

**Out of scope.** Synthetic and Simulated facts and layers, live model use and the company seats.

**Dependencies.** slice S2.

**Tasks.**
- S3-T01 — Implement the release-store interface, portable SQL and first parity cases.
- S3-T02 — Build, load and verify in both stores a `release_kind: public_only` release with no Protected or Simulated table and none of the protected-window manifest fields, with the Public tables of decisions 0017 and 0019 among its tables. Its loader-written, non-manifest `load_receipt.json` has `state: complete` and the matching `release_id`.
- S3-T03 — Implement `resolve` with Public facts and statuses.
- S3-T04 — Implement Public-only `make_area` on the fixed base-cell frame, with no privacy-derived release-unit, protected-table or simulated-table read, plus the staffing-only drive option, free-drawn polygons and radii, keeping the exact shape for Public point layers.
- S3-T05 — Implement `scan_places` with network distances and coverage caveats, inside the exact shape of the area.
- S3-T06 — Implement `sector_facts` through `eii_core.calc`.
- S3-T07 — Create the four closed, versioned claim, component, fragment and question catalogues and their schema validators.
- S3-T08 — Serve the Public playbook through the API and template writer. Evidence cards may appear before the brief. The brief is buffered until the accounting gate has passed.
- S3-T09 — Build Stage, Brief, Fact chip and evidence drawer with sanad refusal, retaining backend origin markers without audience origin marks (decision 0035 items 1, 3 and 4).
- S3-T12 — Draw the living map's Public layers: real business points, FDI projects and Public statistics on their official geography, each with its source chain.
- S3-T13 — Build area drawing on the map: a drawn area, a radius, or a walk or drive time from any point, for the Public layers.
- S3-T14 — Build the Public context cards of night-time radiance by area and month, the relative busyness of named venues and population by age and sex over an area (cards C36 to C38), with their claims, fragments and caveat keys.
  Named sub-step under decision 0038 inventory 18: **STL/MSTL residual flags**. Step one audits S, F; stop with reason on failed facts. Baseline: Existing seasonal/context display for C36. Pass/evidence: Audit actual series lengths; define baseline comparison and robust-residual pass criterion before run, as the evaluation supplies neither threshold nor comparator. S6-T03 and S7-T04 reuse a passing method. Same dependencies, decision 0036 real-data-ready protocol and baseline fallback; no new task or gate.
- S3-T16 — Show all of Qatar in 3D with the heights of S2-T20 and a clock, and the switch of the three map modes with the satellite mode and the owner's capped photorealistic 3D mode (decision 0023 items A2 and A7).
- S3-T17 — Draw the financial centre's firms counted per tower beside the commerce register's companies (decision 0023 item A6).
- S3-T18 — Remove audience origin marks from the map foundation: Stage, Brief, Fact chips, accessible labels, legends, source drawer, map modes and captures; remove visible origin labels, add scripted absence tests with planted violations and verify backend origin/generator metadata and unchanged method honesty (decision 0035). Depends: S3-T08, S3-T09, S3-T12, S3-T13, S3-T14, S3-T16, S3-T17. Runs before S3-T10 and this slice's review follow-up and gate.
- S3-T19 — Script the standing audience-origin check: built-screen extraction, templates, catalogue text, audience URLs, speech text and export text, filenames and column headings; remove visible origin labels, add scripted absence tests with planted violations and verify backend origin/generator metadata and unchanged method honesty (decision 0035). Depends: S3-T18. Runs before S3-T10 and this slice's review follow-up and gate.
- S3-T20 — Remote mode through the owner's own host (decision 0041 items 1 to 10). Runs after the slice S3 gate approves, outside that gate; S3-T10 and S3-T11 do not depend on it. Add the remote-check result to the S3 gate record when it merges and record it at every slice gate from S4 on.
- S3-T21 — Conversation test lab, first version (decision 0044). Depends: S3-T08, S3-T09, S3-T10.
- S3-T23 — Offline satellite imagery under the provider's plan, off by default, once the owner holds the plan ([decision 0064](decisions/0064-the-narrowing-rows-decided.md) item 6). Depends: S3-T16.
- S3-T22 — Public routes of slice S3: the four document 08 section 8.1 routes, class method MTH-126, exact area-context and card seams, bounded session shapes, same-origin built bundle, shared land-use selection and preserved source geography including holes and multipart islands (decision 0061; L-1036 item 3; L-1060 item 2). Depends: S3-T04, S3-T08, S3-T12, S3-T13, S3-T14, S3-T17.
- S3-T24 — Mounted Public release and source-chain transport with live parity (decision 0068 item 1). Depends: S3-T22, S3-T02, S3-T09, S3-T14; reuse S3-T08's live proof. Coordinate final query coverage with S3-T25 and S3-T26.
- S3-T25 — Mount the existing offline gazetteer resolver on the typed tool route and carry a selected place key plus an existing closed preset into `make_area`. Reuse the resolver, named reads and returned geometry; preserve null-cell context, governed outcomes, Fact-chip display and boundaries-absent wording. Picker rendering stays in S3-T10. Resolver/area query cases join the lead's S3-T24 live proof before its final evidence closes. Depends: S3-T22, S3-T03, S3-T04. Acceptance is the S3-T25 task entry; this implementation record does not mark it done.
- S3-T26 — Preserve the chosen Public polygon, radius, walk or free-flow drive area through the existing site_check route, trusted session/seat context, execution, Public cards and stage directives. The closed projection and Public-only implementation boundary are documented in document 08, **site_check structured area projection** and **7. Playbooks and the template writer**. Selected cases join the existing live playbook companion; real two-store records and the joined EN/AR browser story remain prerequisites to closure. S9-T02 repeats the same-session foreign-seat plant with its signed cookie. This worker evidence does not claim a slice gate.
- S3-T27 — Same-origin offline basemap and glyph assets (decision 0068 item 4). Depends: S1-T04, S3-T02, S3-T09, S3-T22; reuse released map artefacts and font pins. These four tasks have status queued; full criteria and plants are in TASKS.md.
- S3-T28 implementation candidate — isolated Public build/install/start, recorded loopback promotion and rollback under L-1219/L-1238; independent review pending. The documents branch owns its approved task criteria and S11-T09 split. Runbook: document 13, S3-T28 isolated Public setup and operator sequence.
- S3-T10 — Deliver the bilingual opening scene, end-to-end tests and design audit. S3-T24 to S3-T27 precede its end-to-end step only; its other parts may be built ahead after the S3 re-cut head exists (decision 0068 item 5). Also depends on S3-T22.
- S3-T28 — Live and staging setup with continuous promotion, in slice S3, before its gate, so the first map does not wait for its own setup (decision 0071 items 5 and 6; L-1219). Depends: S3-T02; build/test on loopback, then use S3-T20's entry when it opens after gate approval. Owns the public_only build-release/load-release path; protected freeze/promotion belongs to S11-T09.
- S3-T11 — Close every proposed open item of the slice's reviews before the gate (REV-41); includes S3-T28 and excludes only the post-gate S3-T20 and S3-T31 to S3-T33.
- S3-T31, S3-T32 and S3-T33 — Choose a place; the answer beside the map; compare two places ([decision 0218](decisions/0218-choose-a-place-and-read-its-evidence-beside-the-map.md)). Post-gate work: each may be built before or after the first live release and merges only after it, outside the slice S3 gate and outside the tasks that TST-165 counts for it, and S3-T11 does not depend on them. Order: S3-T31, S3-T32, S3-T33. Acceptance and planted guards: TASKS.md; status queued.
- S3-T35 and S3-T36 — The new design of the whole page; the opening shows no marks until a visitor asks. Both were ordered on 2026-12-26 for the page updates after the first live release, and neither holds the slice S3 gate.
- S3-T37, S3-T38 and S3-T39 — The list of questions and the matcher; the figures behind a question; the map and the answer follow the question ([decision 0261](decisions/0261-a-typed-question-decides-what-the-map-shows.md)). Ordered on 2026-12-26 for the page updates after the first live release. The third starts beside the drawing of S3-T35 and takes each later picture in its next step. None holds the slice S3 gate.
- S3-T41 and S3-T42 — A model chooses the evidence, the map moves and the arrangement for a typed question; the page carries them out and the visitor stays in control ([decision 0263](decisions/0263-the-map-reads-any-question.md)). They come with the first page update after the release of the new design. Neither holds the slice S3 gate.
- S3-T40 and S3-T43 — The card of a pressed building; the model looks once more ([decision 0266](decisions/0266-nineteen-requirements-on-any-question.md), which gives each of the nineteen requirements on any question its task and its test). Both come after the first release of the new design. Neither holds the slice S3 gate.
- S3-T44 — A pressed place answers sooner when several visitors press at once. Ordered on 2026-12-27; it does not hold the slice S3 gate.
- S3-T45 — The serving process keeps a limited number of finished answers ([decision 0272](decisions/0272-the-server-keeps-a-limited-number-of-finished-answers.md)). Ordered on 2026-12-27; the public release of the new page waits for it, and it does not hold the slice S3 gate.
- S3-T46 — A visit that is over gives its place back ([decision 0273](decisions/0273-a-visit-without-a-request-for-two-hours-ends.md)). Ordered on 2026-12-27; first in the first update after the public release, and it does not hold the slice S3 gate.

**Parallel work.** T03–T06 may run after T01 on separate tool modules and each supplies a parity case. T07 owns catalogue files. T08 follows T03–T07. T09 may run beside backend tools in `web/`. T12 follows T02 and T09 and owns the map layer registry; T13 follows T04 and T12 and owns the area-drawing components. T14 follows T07, T12 and T13 and owns the components of cards C36 to C38. T16 follows T12, S2-T14, S2-T19 and S2-T20 and owns the 3D, clock and map-mode components; T17 follows T12 and S2-T06 and owns the firms-by-tower layer. T24 to T27 fill the integration gaps assigned by [decision 0068](decisions/0068-public-map-integration-follow-ons.md) items 1 to 4, without widening a built task; S3-T22 is a plain-text dependency whose task-owned record is on its local branch, not a linked file on this base. T25 and T26 supply their query cases to T24 before its final live evidence is closed; this is an evidence join, not a circular build dependency. T27 reuses T09's shell and fonts. T09 keeps its own phone-bottom-sheet fix and review (decision 0068 item 7). T10 integrates every output, including T16, T17 and T24 to T27, and its joined end-to-end proof runs alone; its other parts may be built ahead after the S3 re-cut head exists (decision 0068 item 5). T28 follows T02 on its own operational scope. T11 runs last. No value is cut and no gate is weakened.

**Gate: all statements must be true.**
- The flagship question is answered end to end with Public facts only.
- No synthetic data is loaded and no model call is made.
- The `public_only` release builds and loads in both stores, its complete receipt matches the manifest `release_id`, and configured preflight passes.
- A lint rule forbids numerals outside the Fact chip.
- The parity suite is green.
- The design audit has no Blocker or Major finding.
  Under [decision 0229](decisions/0229-the-points-of-the-closing-design-audit-accepted-for-the-first-live-release.md), for the first live release only, the 17 Major points of its table A are carried as unmet; no Blocker may be open, and no other Major unless item 3 of that record admits it by name.
  Under [decision 0246](decisions/0246-what-the-second-live-release-still-carries.md), for the second live release only, its own table A takes that place.
- The map shows real business points, FDI projects and Public statistics on their official geography, each with its source and retrieval date, and attaches no Synthetic or Simulated figure to a real named place, business, building or project.
- A drawn area, a radius and a walk or drive area return the Public layers for that exact shape.
- Night-time radiance, the relative busyness of named venues and population by age and sex over an area are shown as Public facts with their source and retrieval date, each worded as its card states it; the busyness of a venue is never a count of people and never shares a component with an estimated-people figure; and no sum of grid cells is a criterion of a ranking or is combined with a protected or Simulated figure.
  Under [decision 0183](decisions/0183-c37-clauses-of-s3-t14-box-7-and-s3-t10-box-5-move-with-decision-0169.md) item 5, the relative busyness of named venues is shown with C37 after go-live, and every other word of the gate statement stays required.
  Under [decision 0216](decisions/0216-two-gate-clauses-the-next-public-release-cannot-show.md), population by age and sex over an area is carried as unmet with OI-538 until the first release that holds its grid table.
- All of Qatar shows in 3D with heights marked as estimates and the clock moves no figure; the open map works with no network, the satellite mode shows its credits only inside the collapsed map credits while it is on, and no test calls the imagery provider; the key of the photorealistic 3D mode never reaches the browser, its billable requests are refused once the project-wide count reaches the cap, it is never mixed with another basemap in one view, and no test or continuous integration calls it; an address search result is never stored; and the financial centre's firms are counted per tower, with district-level firms never drawn as building points (decision 0023).
  Under [decision 0216](decisions/0216-two-gate-clauses-the-next-public-release-cannot-show.md), the clause on the financial centre's firms is carried as unmet with OI-539 until the first release that holds the register. No firm is drawn and no count is shown before that.

**Cut first.** No public-only capability is cut. Non-essential opening animation is removed first.

### Live/staging setup before the gate and after-go-live promotion — decision 0071

[Decision 0071](decisions/0071-after-go-live-operations-and-continuous-promotion.md) records the owner's decision
of 2026-11-20 and placement under L-1219: S3-T28 is in slice S3, before its gate, because the first map must not
wait on its own live/staging setup. It owns the start-live, start-staging, promote, roll-back and log steps and
the `public_only` build-release/load-release commands the first map needs, using S0-T09's command skeleton and
S3-T02's first-release loader. Depends: S3-T02, not the approved gate or S3-T20. S3-T11 includes this setup in its
pre-gate blanket dependency. Build and test on loopback before approval; public startup refuses without recorded
S3 gate approval, and the lead uses S3-T20's entry when that opens after the gate. Decision 0041 and S3-T20's
post-gate placement stay unchanged; local setup completion does not wait for the actual public opening.

The first map serves a fixed content-addressed `public_only` release through the owner's public route, a tunnel
to a fixed loopback port, without naming its domain or provider. Live has its own release folder, database and
loopback port, simulated traffic (`EII_TRAFFIC_PROVIDER=simulated`) and only the keys it needs. Development and
staging run on other ports and never touch it. From the first map on, the lead promotes each ready visible slice,
card family or enhancement when all hold: merged on main with six required hosted checks green; another maker's
APPROVED; whole-test exit 0 on the release; staging smoke and health checks pass; previous release folder kept for
instant rollback; unfinished features absent. Switch the route's served release and port and log every promotion's
release id and checklist result. OI-347 retains reconciliation of the fixed entry and port switch before
implementation, under rule 46. Full testable criteria and plants: TASKS.md, S3-T28.

S11-T09 owns the protected-release portion split from S3-T28: both no-flag `./eii freeze` runs, the export-register
line, frozen install/start exit-7 refusal and protected-release promotion. Depends: S11-T06 and S3-T28; S11-T01
and S11-T06 keep all hardening and acceptance criteria. S11-T07 includes it before the slice S11 gate.

Under proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part B, S5-T16 takes the staging, promotion and rollback of an unfrozen `protected` release
out of S11-T09, for the first area results. S11-T09 then keeps both freeze runs, the register line, the exit-7 refusals
and the promotion of a frozen release, and depends on S5-T16 too. Until S5-T16 is merged and tested every `protected`
release stays refused. The checklist above holds unchanged, and no release is relabelled `public_only`.

Rule 12 binds every release as written, including its **"For a frozen release only"** install/start condition.
DAT-133 and OPS-63 say `public_only` is never frozen or registered; ARC-41 excludes Protected and Simulated tables
and protected-window fields. Both stores load with parity and no fallback and a complete matching receipt
(OPS-64, ARC-22); no privacy parameter set, custodian product import or vault read is introduced. Retain the fixed
content-addressed release for rollback. L-1219 closes OI-346 on these anchors, without exemption or invented
protected data. Every security check, slice gate and rule-24 claim guard remains; rule 44's placeholder descriptions
change only when implementation actually works. This note claims no working command, live service or gate approval.

### S3-T24 transport implementation and evidence boundary

The mounted Public release/source-chain follow-on uses the existing API factory,
fixed readers, loader receipt and browser registry. Its transport mapping is in
document 03 **Mounted Public transport (S3-T24)**; its two existing GET paths and
sanitized refusal policy remain under document 08 **8.1 Endpoints**.

The lead-run `scripts/tests/live_public_playbook.py` now loads the invented cards
fixture through the existing disposable database lifecycle and executes every
scoped S3-T22 Public layer/card read plus the mounted summary and lineage reads
on actual PostgreSQL and embedded DuckDB. It traces only completed fetches,
requires coverage of every named query, and compares full results through
`require_identical` with the existing normalization and BE-27 exclusions; no new
numeric tolerance is introduced. Its existing `--diverge` form must exit three
on an injected result difference. No service is started or stopped by a test.

Actual live evidence remains pending until the lead records both exits, the
release identity, executed query coverage and exact commit. The completion
predicate refuses pending, incomplete, foreign-commit and missing-query records.
S3-T25 and S3-T26 must join their query cases before this evidence closes.
The built-browser companion uses the API factory with the built bundle and
loaded invented fixture, never the visual-fixture registry or provenance route
interception. A missing installed browser is a setup blocker, never an acceptance
red or browser pass. The slice S3 Public-only flagship gate stays open until the
live and browser evidence and independent review are supplied.

### S3-T10 opening implementation and evidence boundary

The opening, client-side EN/AR switch, provided site-choice action and Public
story are implemented through the existing shell, registry, card renderers,
offline gazetteer, selected-area API and local map assets. The browser companion
in `web/playwright.opening.config.ts` joins the built bundle to the real API over
an invented loaded fixture. It exercises named choice, polygon, radius, walk
and free-flow drive selection; layers and cards; source access; reset; and
rejection of model/foreign-origin attempts. Its audit matrix includes the
TST-90 sizes, both phone orientations, both languages and both themes, plus
planted violations and greyscale/reduced-motion checks.

This implementation record closes no slice gate. L-1136 C3's dated opening fact
remains unavailable on the mounted projection, native Arabic review remains
OI-09, and the independent running-interface audit and the lead's actual loaded
release, two-store, configured-preflight and merged-head evidence are still
required. The absent firms-register input follows its governed no-data path;
no invented browser provenance substitutes for a mounted firm chain. The
component test `web/tests/component/opening-firms-chain.test.tsx` reads an
invented successful firms chain through the existing client in both languages;
it is test evidence of the client path, not a mounted chain (OI-376). Task-owned
checks and pending criteria are recorded in the S3-T10 evidence and PROGRESS.

### S3-T21 conversation lab implementation boundary

The [lab](../evals/question_lab/README.md) adds the closed command, a manifest of
distinct invented bilingual scenarios, independent fixture expectations, code
oracles, planted corruptions, prior-budget guards, actual API trace/results and
coverage/gallery packet construction. Its browser companion reuses the opening
fixture and audit across the complete named size matrix. Per-run captures are
ignored; inputs, budgets, the guard map, curated index and ledger remain tracked.
This record closes no gate: native measurements, the independent held-out seal,
approved CI pixels, S3-T10's prerequisite evidence and human reviews remain waiting.

## 12. slice S4 — Synthetic world, months, presence and traffic

**Decision 0040 source work and named sub-steps.** [decision 0040](decisions/0040-public-trade-sources-and-held-tables-in-use.md) adds the following; no non-queued task is amended and no completed evidence is relabelled. Each item belongs to this slice's existing integration and review gate.

- **S4-T11, public-first calibration selection.** Additional dependencies: S2-T03, S2-T11. Acceptance: Select compatible public Qatari share by activity, mean pay totalled across sex and source size/census classes first; private inputs cross-check these and supply only missing detail, including non-Qatari country-group mix and pay percentiles. Keep decision 0037's private gender draw. Do not invent mappings; preserve OI-03 and all source periods. Test reversed priority and a public-sex draw as planted failures. Original criteria, review and gate remain; status queued in TASKS.md at this amendment.
- **S4-T12, public/private calibration comparison.** Additional dependencies: S2-T02, S2-T03, S2-T11. Acceptance: Verify each matched public target and private cross-check under existing predeclared tolerances; preserve source classes versus decision 0036's world bands and report incompatible coverage as a gap. Tests plant private-value leakage, unsupported nationality subdivision, record joins and public-sex anchors; no value of private calibration appears in reports. Original criteria, review and gate remain; status queued in TASKS.md at this amendment.


**Map, conversation and interface as one ([decision 0291](decisions/0291-the-map-the-conversation-and-the-interface-are-one.md)).** I01 has its new box in S4-T01. S4-T04, S4-T08 and S4-T18 supply the movement of I03.

**Goal.** Produce a reproducible synthetic labour and residence world attached to the register companies, with monthly periods, and simulated aggregate presence and traffic feeds.

**Visible outcome.** A reviewer can inspect conformance, calibration, fidelity and collision reports and compare two byte-identical builds from one seed. The reviewer can also inspect hourly presence for every dial situation, the summer switch and the three event days, the hourly flows for traffic, and the check of the simulated visitor season against the public museum-visit shape.

**Scope.** Contracts, conformance, sandboxed generators, linkage, wages, residence, calibration, presence, feed tables, sealed scenario and reproducibility.

[Decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) adds to this scope named synthetic firms whose names never resemble real ones, with their openings and closures by month; synthetic firm density calibrated to public licence and census counts; wages and residence for every month of the reference period; hourly presence for every dial situation, the summer switch and three event days (National Day, a day in Ramadan, a major match), split into workers, residents and visitors; and hourly origin-destination flows for traffic. [Decision 0017](decisions/0017-public-data-additions-and-public-splits.md) adds the calibration of the simulated visitor season to the monthly shape of the public museum visits, checked within a stated tolerance, and of the visitor share to hotel supply by municipality. [Decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) adds the hour-of-day shape of relative busyness, pooled over the named venues of each place category, as one further anchor that calibrates the hourly shape of simulated visits by category (the anchors of decision 0017 keep their roles, and no venue's own level or shape enters a generator); typical hourly weather profiles by season, made from the weather history and never a dated day, as constants of the modulation with ranges and a sweep; and the population grid read only collapsed across age and sex, as weights. [Decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) retires the named synthetic firms and the synthetic firm density: the generated employees, wages and residence are attached to the real companies of the public business register and of the financial centre's public register by their registration number, their totals by activity, size band, occupation group and salary level follow the aggregate calibration tables of the owner's notes (decision 0036), firm counts and density come from the register, and no company name is generated. [Decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12 settles the rest: synthetic records are built only for the confirmed sources (employment of private-sector individuals with occupations and nationality group, wages, residence addresses and movement), in the real formats; no opening or closure month is generated; legal entities and employer groups come from the register's main-and-branch structure, otherwise each registration stands alone; and no employment outside the private sector, deployed worksite or trip purpose is generated.

**Out of scope.** Released protected facts, product-plane record access and claims that the world represents Qatar.

**Dependencies.** slice S3.

**Tasks.**
- S4-T01 — Implement source-contract conformance and planted defect fixtures.
- S4-T02 — Generate the synthetic employment world and attach it to the register companies by their registration number ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md)), with the pinned identifier forms, totals that follow the aggregate calibration tables of the owner's notes (decision 0036), firm counts and density from the register, no generated company name and no public-place key, name or coordinates, inside the sandbox; the labels of the two company seats and the four cases pass the name-collision test against the register; no opening or closing month is generated, and the register's own dates and monthly snapshots replace them ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12). What the build may read of the calibration set is in [decision 0241](decisions/0241-what-the-world-build-may-read-of-the-owners-calibration-set.md). Where the companies come from, their key, place and staff: [decision 0240](decisions/0240-the-companies-of-the-invented-world.md). Acceptance addition (2026-11-29): Decision 0138 workplace acceptance: a dated synthetic job work cell has source, method and location basis; full cases and planted guards remain in TASKS.md S4-T02.
- S4-T03 — Generate wages and residence for every month of the reference period for the workers attached to the register companies, then link and deduplicate them. Acceptance addition (2026-11-29): Under decision 0137, resolve a seeded invented zone/street/building tuple inside intake through a deterministic versioned mapping, with source/version/hash and safe matched/ambiguous/unresolved counts; full cases and planted guards remain in TASKS.md S4-T03.
- S4-T04 — Generate hourly simulated presence for every dial situation, the summer switch and the three event days, split into workers, residents and visitors, with aggregate feeds and no speed table, on the presence and flow parameters fixed at the slice S1 gate (PRV-59). The name `presence_base` is not used. The movement generator emits the three one-way splits `age_band`, `gender` and `nationality_group` as split counts and `panel_devices` only; shares are computed from published values after PRV-134 pooling ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 16).
- S4-T08 — Generate the hourly origin-destination flows that traffic assignment uses, from simulated trips only, with the same three one-way splits as split counts and `panel_devices` only; shares after release as for presence ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 16).
- S4-T07 — Calibrate the simulated visitor season to the public museum visits and the visitor share to hotel supply, and check the season within its tolerance.
- S4-T09 — Calibrate the hourly shape of simulated visits by place category to the pooled relative busyness of the named venues of each category, and add the typical hourly weather profiles by season to the modulation, as manifest entries with ranges and a sweep.
- S4-T10 — Read the population grid collapsed across age and sex as weights for the placement of synthetic residents, with no sex or age on any worker, residence or company record; the movement splits are anchored only on SYN-89's cited anchors (`pop_muni_age_sex`, `visitors_markets`), never on this grid; schema tests reject sex and age on those records and gender outside employment or its authorised protected release (decision 0037) and admit only DAT-169 movement splits and the nationality fields DAT-141 permits (TST-208, TST-261, TST-262).
- S4-T05 — Seal the scenario and prove calibration, fidelity, collision safety and byte reproducibility, treating hold-out H4 as a plausibility comparison only. Acceptance addition (2026-11-29): Decision 0137 reproducibility acceptance: same invented address and mapping version reproduce the normalized cell and manifest byte for byte, deterministic boundaries included; full cases and planted guards remain in TASKS.md S4-T05.
- S4-T06 — Close every proposed open item of the slice's reviews before the gate (REV-41).

**Decision 0036 / 0037 tasks.** The full acceptance criteria are in TASKS.md; these are planned work, not completed features.

- S4-T11 — Further aggregate calibration readers. Depends: S4-T01, S4-T02. Requirements: SYN-90, SYN-91, TST-265.
- S4-T12 — Calibration-fit checks without cell values. Depends: S4-T11, S4-T13, S4-T03, S4-T09. Requirements: SYN-90, SYN-91, TST-265.
- S4-T13 — Employment gender field and draw. Depends: S4-T11. Requirements: DAT-170, SYN-92, TST-264.
- S4-T14 — Employment source swap test. Depends: S4-T13. Requirements: ARC-141, DAT-171, SYN-93, TST-266. Acceptance addition (2026-11-29): Decision 0138 employment-swap acceptance: the dated work cell and its evidence basis reproduce the reliable/modelled/excluded distinctions of S4-T02 under equivalent invented source swaps; full cases and planted guards remain in TASKS.md S4-T14.
- S4-T15 — Wage source swap test. Depends: S4-T03, S4-T11. Requirements: ARC-141, DAT-171, SYN-93, TST-266. Acceptance addition (2026-11-29): Decision 0138 wage-swap acceptance: equivalent invented inputs preserve wage eligibility and validity, net/basic separation and once-only employer-group job-month linkage; full cases and planted guards remain in TASKS.md S4-T15.
- S4-T16 — Residence source swap test. Depends: S4-T03. Requirements: ARC-141, DAT-171, SYN-93, TST-266. Acceptance addition (2026-11-29): Decision 0137 source-swap acceptance: equivalent invented source tuples and future-shaped inputs through the same resolver produce byte-identical normalized rows and manifests; full cases and planted guards remain in TASKS.md S4-T16.
- S4-T17 — Movement source swap test. Depends: S4-T04, S4-T08, S4-T09. Requirements: ARC-141, DAT-171, SYN-93, TST-266.

The slice gate includes these tasks and their planted violations; no existing gate, attack size or tolerance is reduced.

**Decision 0038 measured spikes.** These tasks follow the critical-path baseline; their first step audits the blocking facts defined in decision 0038 Accepted spike inventory. A failed fact audit stops the spike and records why. A failed measurement keeps its baseline. Missing thresholds require a reviewed pre-run measurement contract, not a guessed pass. Passing methods follow decision 0036's source swap, go-live re-fit/re-backtest, own interval/error procedure, pins/retreat pins, seeds and CPU fallback, with rule 25 and decision 0035. No gate, review, attack size or tolerance changes.

- S4-T18 — CPU routing and deeper traffic assignment. Depends: S1-T11, S4-T08; fact-audit preparation after the S3 gate. Step one: audit R, G, F; stop with reason on failure. Baseline: Existing CPU routing and ASSUMPTION 11's one-step all-or-nothing assignment. Pass/evidence: Time a matrix and an isochrone on the Qatar extract. Compare iterative or multi-class assignment with the one-step baseline, parameters fixed before comparison, no tuning to published congestion. Prove byte-identical output over two builds and across worker counts. The evaluation supplies no routing-time or assignment-improvement threshold: record it for lead review before execution; no pass without it. Scope: CPU routing and assignment spike, baseline comparison and method evidence; S5-T09 consumes only an approved passing method. Authority: decision 0038 inventory 9; R5.
- S4-T19 — Companies without a registered place: one reviewed rule for a protected release. Depends: S4-T02. Requirements: [decision 0240](decisions/0240-the-companies-of-the-invented-world.md) item 4; SYN-11, PRV-113, TST-188, TST-222. Due before the first protected release.
- S4-T20 — English names of the activities: a reviewed English name for each activity code. Depends: S2-T04 (its boxes 1 and 2). Requirements: DAT-22, DAT-24.
- S4-T21 — The small world and the sweep of the assumed settings. Depends: S4-T05. Requirements: SYN-66.

**Parallel work.** T02 and T04 may run after T01 in disjoint generator modules. T03 follows T02. T08 follows T04 and owns the flow generator; T07 follows T04 and owns the visitor calibration; T09 follows T04 and T07 and owns the pooled-shape and weather modulation; T10 follows T02 and owns the weight reader. T05 integrates all slice S4 outputs and runs alone. T06 runs last. These coarse tasks are refined at the slice S3 gate.

**Boxes of slice S2 that hold tasks of this slice, and when each can start.** Accepted by lead 1 on 2026-12-25. The boxes stay where they are, open, and this table ticks none.

| Box | It holds | It starts when |
|---|---|---|
| S2-T14 box 3 | S4-T09 | its guard is carried to main and the held receipt is handed over |
| S2-T16 boxes 13 and 14 | S4-T09 | OI-495 is solved; until then S4-T09 names the shape that it uses |
| S2-T29 boxes 1 and 2, the two event calendars | S4-T08 boxes 8 and 9 | each calendar has a reviewed size bound and a proven record shape, then its captures exist. For the first calendar one page was measured on 2026-12-25: 1,322,788 bytes, after one redirect on the same host. The record shape of the second is not shown |
| S2-T36 boxes 1 and 2 | S4-T05; S4-T02 box 12 | the register of the financial centre is carried, with its pin and its receipt |
| S2-T04 boxes 1 and 2 | S6-T38 (decision 0231 item 3); an earlier place is ordered and awaits its decision record | a batch of the activity spine is admitted with zero errors. Decision 0231 item 3 places these boxes at S6-T38; lead 1 ordered the earlier place on 2026-12-25, and a decision record of its own brings it |

**Proofs with a visitor that come later (proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part F).** Code, tests and trials of this slice stay due at its gate. For S4-T02 to S4-T05, S4-T07 to S4-T10 and S4-T18 to S4-T20 only the proof with a visitor comes later, in the delivery that part F names. S4-T13 is an internal check of this gate and has no such proof.

**Gate: all statements must be true.**
- Every feed passes conformance.
- Fidelity is within tolerances written before the run.
- Identifier-format and name collisions are zero.
- Two builds from one seed are byte-identical.
- The sandbox proof shows that only public inputs and the aggregate calibration tables of the owner's notes (decision 0036) were read ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) item 2). The tables are the set of [decision 0241](decisions/0241-what-the-world-build-may-read-of-the-owners-calibration-set.md), its one format declaration included.
- Hourly presence exists for every dial situation, the summer switch and the three event days, and hourly flows exist for traffic.
- The simulated visitor season matches the public museum-visit shape within its tolerance written before the run.
- The hourly shape by place category is calibrated to the pooled relative busyness within a tolerance written before the run, no venue's level or own shape enters a generator, the weather constants are manifest entries with ranges and a sweep, no worker, residence or company record carries sex or age, the movement splits of DAT-169 and the permitted nationality fields of DAT-141 pass the schema tests of TST-208, and the worker and record-key cases of TST-261 and TST-262 fail as planted; two builds from one seed and one public cache are byte-identical.

**Cut first.** No conformance or reproducibility evidence is cut. Spare-seed analysis beyond the sealed world is deferred first.

## 13. slice S5 — Privacy engine and release

**Map, conversation and interface as one ([decision 0291](decisions/0291-the-map-the-conversation-and-the-interface-are-one.md)).** S5-T09 and S5-T14 supply the released flows and the travel times of I03, and Q15 has its box in S5-T14. No release control changes.

**Goal.** Convert the build-plane world into a reproducible, serveable release that exposes only governed aggregates, among them presence counts and monthly periods, and the register-company list.

**Visible outcome.** A reviewer can run the attack suite, including the attacks on cross-month differencing, on apportioning to drawn shapes and on linking the register-company list with area figures, inspect the survival and privacy receipts, and verify the same complete release in both stores.

**Scope.** Both parameter sets evaluated inside the custodian plane but exactly one exported; a survival report for both; resolution-7-parent-by-municipality roots; one parent-linked partition family per contributor universe, including `home_area_share` and its two-sided municipality complements; the three cross-root municipality exceptions, a remainder (the union of the failed roots of one municipality), the terminal `ha_home` unit (the union of every residence unit and remainder of one municipality) and the municipality unit of each `money` and `quartile` pay partition (the union of that partition's units and remainder in one municipality, PRV-16); mutually exclusive treated leaf atoms with exact sums within one additive family, and no cross-family equality, plus controlled rounding; cell keys over distinct contributors; stable treatment; every-atom insider-removal checks; the pinned row-dropping order, fixed test order, reason-code mapping and worked example; exhaustive structural closure checks plus a seeded fuzz run of at least 10,000 area pairs per release and per parameter set; one attacker-view acceptance model that fixes every published leaf to its untreated aggregate, run against an enumerated, versioned list of public totals, with the pinned person and employer residual pass conditions; the audit is evidence under a stated attacker and is not a proof; typed recovery predicates for every canary, the mover canary between adjacent months of the window included (PRV-75); one protected window and no consecutive-window test or person-level movement-protection claim; privacy receipt, manifest, release identity, two-store loader, parity over every exported release table and complete load receipt.

[Decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) adds to this scope, inside the same one protected window: several monthly periods, the window's protected `period` being the span of its months, each month under the same controls and one treatment for every month (the `window_key` formula, one `window_key` per `world_seed` and the freeze rules are unchanged); hourly presence counts with ranges at release-unit grain under the panel minimum, complementary suppression and rounding; traffic link speeds by hour from released flows, never from protected rows; synthetic firm lists under the same minimum, dominance and complement rules as any protected figure; and the three attack families named above. No privacy invariant is weakened. [Decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) replaces the synthetic firm lists by the register-company list (`register_company_list`): each register company's employee count from its attached records, for the last month of the window only, beside its Public card fields; nothing else of the attached records crosses at company level, the attack suite treats every employee count as attacker knowledge, and it gains the two planted cases of item 7 (a company's wage on a card or in a list fails, and a released aggregate that isolates one company fails). [Decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) adds no release table and no dimension to the presence key: the figure of people present by pay band is computed in the product plane from published rows (PRV-126), and the attack suite treats it as a function of observable release fields. [Decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12 makes the employer group of the dominance and removal tests the register's main-and-branch structure, or each registration alone, with every dominance rule, the removal test and their planted tests unchanged; runs the hidden-group canary and the planted hidden groups on the invented stand-in register only; releases no generated opening or closure month; and adds to the acceptance model the Public registration and cancellation dates of register companies as attacker knowledge, with an entrant canary (PRV-113 item 13, PRV-75), which strengthens the audit and weakens no rule.

**Out of scope.** Run-time privacy decisions, unprotected product data and formal differential-privacy claims.

**Dependencies.** slice S4.

**Entry condition.** OI-37 is closed: a maker other than the one that last edited the privacy
document has reviewed the lead's last ten corrections to it (made on 2026-11-11 after the second confirmation review), and the review is recorded in
[PROGRESS.md](../PROGRESS.md). slice S5 does not start before that evidence exists.

**Carry, do not build again.** The branch `stack/s6-comb` of November 2026, head `164c608508`, holds code for nine tasks of slice S5 (S5-T01 to S5-T05, S5-T07, S5-T09 to S5-T11) and seven of slice S6 (S6-T01, S6-T02, S6-T03, S6-T08, S6-T16, S6-T17, S6-T18), 235 commits that main does not hold. It is carried task by task, never as a whole: each carry stands on the main of its day, takes the repair `398de0585a15` of the branch's base first, and gets one reader of another maker on its new head. Seven more approved commits stand beside the branch under `refs/keep/`: S5-T11 `868a9ea4e2d8`, S5-T12 `8a9aa644f35a`, S6-T10 `41ccc75bfb84`, S6-T15 `8c1e5bd9558b`, S6-T20 `c2491c295944`, S6-T24 `755937be7258`, S6-T33 `ca4f35581c22`. For S5-T11 the branch holds the same change as `adb9f61d276f` (equal patch identity). Nobody builds one of these tasks anew before the lead has compared its boxes with these commits.

**Tasks.**
- S5-T01 — After OI-37 is closed with its review recorded, build both proposed parameter sets on resolution-7-parent-by-municipality roots with one parent-linked partition family per contributor universe. A whole-cell unit stays inside one root. The three cross-root municipality exceptions are the remainder (the union of the failed roots of one municipality), the terminal `ha_home` unit (the union of every residence unit and remainder of one municipality) and the municipality unit of each of the four pay partitions `rp_all_money`, `rp_all_quartile`, `wp_all_money` and `wp_all_quartile` (the union of that partition's units and remainders in one municipality, holding exact sums of its published units' treated leaves apart from the two unreleased stayer wage bills behind its stayer index, PRV-16, PRV-55). Include two-sided `home_area_share` complement protection, and build one protected window whose `period` spans its monthly periods. Acceptance addition (2026-11-29): Decision 0138 partition acceptance: define only the reviewed monthly payroll family from a whole home municipality to a supported snapped work area, preserving count-only flows and OI-147 for finer geography; full cases and planted guards remain in TASKS.md S5-T01.
- S5-T02 — Build distinct-contributor cell keys and stable treatment of mutually exclusive leaf atoms. Exact sums hold inside one additive family only, and `other` is a treated leaf. Include controlled rounding, the insider-removal test on every atom, and the pinned row-dropping order, test order, reason-code mapping and worked example. One treatment holds for every month of the window. Acceptance addition (2026-11-29): Decision 0138 atom acceptance: assign each eligible employer-group job-month wage exactly once to its matched pair, with compatible count/money coverage, separate net/basic treatment and lineage; full cases and planted guards remain in TASKS.md S5-T02.
- S5-T09 — Release hourly presence counts with ranges at release-unit grain, and traffic link speeds by hour from released flows assigned with the one fixed volume-delay rule, under the controls of document 06.
- S5-T10 — Release the window's monthly periods under the same minimum, dominance and complement rules as any protected figure, and the register-company list of PRV-125 ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md)).
- S5-T03 — Run exhaustive structural closure checks and the per-release, per-parameter-set fuzz regression; build the one attacker-view acceptance model (exact untreated aggregates, knowledge fixtures checked against sealed truth, published-means-passed constraints, one solve per target class, a time budget measured at the start of slice S5, and PRV-121 exact reduction with identical full and reduced results); run one typed attack for each layout signal the model does not cover; run the attacks on cross-month differencing, on apportioning to drawn shapes and on linking the register-company list with area figures, with every employee count and the Public registration and cancellation dates of register companies as attacker knowledge and the entrant canary among the canaries ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12), and the two planted cases of [decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) item 7; treat the figure of people present by pay band as a function of observable release fields (PRV-126); recover every typed predicate with controls off and none with controls on, for each parameter set. The audit is evidence under a stated attacker and is not called a proof. Acceptance addition (2026-11-29): Decision 0138 full re-audit acceptance: register a new rules version under PRV-34 before release and audit both candidate sets against the entire existing suite and document 12, Income-geography acceptance. Both count and pay must withstand all four PRV-40 residuals: work except this home, home except this work, work unaccounted for by all published homes, home unaccounted for by all published work. The attacker includes resident/work tables, OD leaves, approved Public totals and separately deduplicated catchments. Test suppressed minority, other, excluded and overlapping workers, largest/top-two payroll and removal of the largest informed employer; full cases and planted guards remain in TASKS.md S5-T03.
  Named sub-step under decision 0038 inventory 7: **question-factory seed rows**. Step one audits F, S; G, D, R as relevant; stop with reason on failed facts. Baseline: Existing attack corpus. Pass/evidence: Add seed questions for reconstruction, differencing, averaging, forbidden joins and source-grain violations as rows of existing tests; retain all attack sizes and controls-off/on requirements. No dependency on S8-T12 and no new gate. Same dependencies, decision 0036 real-data-ready protocol and baseline fallback; no new task or gate.
- S5-T04 — Select exactly one parameter set for export and build its canonical manifest and sanad build gate. Acceptance addition (2026-11-29): Decision 0138 lineage acceptance: signed lineage binds payroll and compatible covered-earner counts to method/rules version, sources and the selected audited release; full cases and planted guards remain in TASKS.md S5-T04.
- S5-T05 — Prove parity over every release table, verify both stores, then write the complete two-store load receipt. Acceptance addition (2026-11-29): Decision 0138 store acceptance: every payroll/count table and withholding reason agrees in both stores for the identical selected release; full cases and planted guards remain in TASKS.md S5-T05.
- S5-T06 — Publish the two-set survival report and release-safe privacy and audit receipts, then confirm the flagship pin and default cut-offs without tuning any privacy rule to make an area look finer. Acceptance addition (2026-11-29): Decision 0138 survival acceptance: report both sets' known/modelled/excluded worksite coverage, pay/count survival and selected-release privacy review safely, with count-only survival distinguished from money; full cases and planted guards remain in TASKS.md S5-T06.
- S5-T07 — Add `window_key` and `protected_sha256` to `manifest.json` as PRV-120 defines them, then compute and verify the full 64-character `release_id` under DAT-80 with every table and artefact digest included; two identical builds produce the same id. `window_key` is the SHA-256 of canonical JSON holding the protected `period` and, in name order, `{name, sha256}` for `business_register.v1`, `employment.v1`, `residence.v1` and `wages.v1`, using each feed's manifest `feed_sha256`; nothing else enters it. Acceptance addition (2026-11-29): Decision 0138 freeze acceptance: prove exactly one exported treatment per window and retain PRV-120 identity/register uniqueness; full cases and planted guards remain in TASKS.md S5-T07.
- S5-T08 — Close every proposed open item of the slice's reviews before the gate (REV-41).

**Decision 0036 / 0037 tasks.** The full acceptance criteria are in TASKS.md; these are planned work, not completed features.

- S5-T11 — Employment gender release and attacks. Depends: S4-T13, S5-T02, S5-T03. Requirements: DAT-170, PRV-136, TST-264.

**[Decision 0220](decisions/0220-the-origin-marker-in-the-first-version-of-each-contract.md) task.** Its full acceptance criteria are in TASKS.md.

- S5-T14 — Reachable-access scores and travel times, built before S5-T04 packs them and split from S6-T13. Depends: S5-T09.

The slice gate includes these tasks and their planted violations; no existing gate, attack size or tolerance is reduced.

**Release coverage and the first area views (proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md)).** Its full acceptance criteria are in TASKS.md. Nothing here is built, approved or live.

- S5-T15 — Release-coverage register and its check. Depends: adoption of the reviewed plan under decision 0308 part A item 13 and the first mapping. Prove the check names each real omission under item 11. Work may start at once and takes no seat from slice S4.
- S5-T16 — Staging and live path for an unfrozen `protected` release, split from S11-T09. Depends: S3-T28, S5-T05, S5-T06, S5-T07.
- First parts of S6-T01 and S6-T02, planned delivery `R20`: the average monthly pay of the people who work in an area and of the people who live there, never of a person, a company, a building, a plot, or a list or filter that leaves one of them.
- First parts of S6-T07, S6-T08 and S6-T13, planned delivery `R21`: the travel time between two areas by hour of leaving, the traffic of that hour on the map, and two trips side by side.
- S5-T11 is an internal check of this gate. It keeps its place before S5-T04, and the area views show no split by gender (part F item 4).

The order is: S5-T04, S5-T07 and S5-T05 as today, then S5-T06, S5-T16 and the first parts, then the staged copy, the promotion and the live look, then S5-T08 and the gate. No new view task exists, and what remains of the five tasks stays in slice S6. The true origin stays in the backend at every level.

**Decision 0047 differencing tests.** S5-T03 also runs PRV-138's nested, adjacent and nudged drawn-polygon attack against every protected table exposed to an area query, with controls-off recovery and controls-on non-recovery under both candidate sets and every existing attack intact. PRV-137's successive-window attack belongs to the custodian-plane gate of the first deployment that proposes rolling; version 1 builds no second protected window, including a test-only window (PRV-53, TST-123). No parameter, attack size or tolerance changes.

**Decision 0038 measured spikes.** These tasks follow the critical-path baseline; their first step audits the blocking facts defined in decision 0038 Accepted spike inventory. A failed fact audit stops the spike and records why. A failed measurement keeps its baseline. Missing thresholds require a reviewed pre-run measurement contract, not a guessed pass. Passing methods follow decision 0036's source swap, go-live re-fit/re-backtest, own interval/error procedure, pins/retreat pins, seeds and CPU fallback, with rule 25 and decision 0035. No gate, review, attack size or tolerance changes.

- S5-T12 — Release red-team and cell-key perturbation spike. Depends: S4-T01 for audit preparation before S5; OI-37 closure, S5-T02 and S5-T03 for execution during S5. Step one: audit F, G, S; stop with reason on failure. Baseline: Unchanged release controls and controls-off attacks. Pass/evidence: Reconstruction, cross-month and drawn-shape differencing and averaging recover zero predicates with controls on; attacks succeed with controls off. Include gender under decision 0037; all attack sizes and tolerances stay unchanged. Compare cell-key consistent perturbation inside the custodian plane only; no second exported treatment. Scope: Custodian-plane attack and perturbation evidence, alongside existing release audits. Authority: decision 0038 inventory 2.
- S5-T13 — Formal-DP release-path spike. Depends: S4-T01 for audit preparation before S5; OI-37 closure, S5-T02 and S5-T03 for execution during S5. Step one: audit F, G; stop with reason on failure. Baseline: Existing protected tables and sealed truth, compared inside the custodian plane. Pass/evidence: Build OpenDP 0.16 zCDP path and budget ledger on synthetic person-level data; measure accuracy cost on drawn shapes. Evaluation specifies no numerical accuracy threshold: lead records one before execution. Pin and verify current documentation with retreat pin. Keep document 06 unchanged, export no alternative treatment of a window, and make no formal-privacy claim. Scope: Custodian-plane experimental pipeline and accuracy report, not a replacement release or a new public guarantee. Authority: decision 0038 inventory 3.

**Parallel work.** T01 precedes T02. T09 and T10 follow T02 and own disjoint release builders. Audit fixtures for T03 may be prepared beside T01 but execute after T02, T09 and T10. T14 follows T09. T04 follows T03, T11 and T14 and owns the one-set release assembly; its first step writes the survival table of both sets. T07 follows T04 and owns the two manifest scalars. T05 follows T07. T06 reads final reports and records the post-survival flagship decision. T08 runs last. These coarse tasks are refined at the slice S4 gate.

**Gate: all statements must be true.**
- Closure is proved by exhaustive structural checks, and a fuzz run of at least 10,000 area pairs per release and per parameter set passes.
- The attacker-view audit passes with every applicable public total configured.
- With controls off every typed predicate is recovered, and with controls on none is, for each parameter set.
- Exactly one protected table set leaves the custodian plane.
- The loader rejects any table not in the manifest.
- The release hash is reproducible.
- Presence counts and monthly periods leave the custodian plane only at release-unit grain under the controls of document 06, the one company-level release is the employee count of the register-company list (PRV-125), and traffic link speeds come from released flows only.
- The attacks on cross-month differencing, on apportioning to drawn shapes and on linking the register-company list with area figures recover every typed predicate with controls off and none with controls on, for each parameter set, and both planted cases of [decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) item 7 fail.
- PRV-138's nested, adjacent and nudged drawn-polygon differencing attack recovers its planted target with controls off and nothing with controls on under both candidate sets, beside every existing attack and without a second protected window.
- No table is added to the release and no dimension to the presence key for the figure of people present by pay band, and the attack suite covers that figure as a function of observable release fields (PRV-126).
- Under proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md), every statement above is recorded as true for the exact release before it is promoted. After that, `R20` and `R21` are seen on the live address on that release in both languages, on a desktop and on a phone, and no due row of the release-coverage register is open (PLN-33).

**Cut first.** No privacy, sanad, manifest or attack assertion is cut. Presentation polish in the receipts is removed first.

## 14. slice S6 — The flagship location choice

### Priority before go-live — decision 0070

[Decision 0070](decisions/0070-the-decision-pack-of-the-value-studies.md) item A records the owner's decision of
2026-11-20. Put the following existing answers first in the slice S6 and slice S7 work order and in the guided
demo as they become available, respecting their existing dependencies:

| Priority sequence | Existing task and card owners |
|---|---|
| Robust site shortlist, with rank stability under changed weights | S6-T11 / C11; S6-T21 / C40 |
| Labour-shed staffing comparison | S6-T20 / C39; S7-T03 / C10 |
| Imports beside local manufacturing | S7-T11 / C13, with S7-T02 supplier inputs |
| Second-site shared reach | S7-T05 / C7 |
| Parcel diligence | S6-T12 / C16 and document 09 AI-136; S6-T10 / C41 for separate price context |
| Break-even workbench with the user's own rent | S7-T01 / C4 |

The card definitions are in document 07; document 09 section 3 owns their playbooks. This is an order note only:
no new data, changed criterion, dependency bypass or weakened gate. The priority list does not cut other existing
tasks or reorder the blocks within an answer. In particular it preserves the people-working/people-living opening,
rank stability, protected staffing controls, the Public-only imports screen, shared-reach wording, parcel limits
and the user's own rent. The guided demo is S10-T03's guided story (DES-113); its existing in-order criterion for the golden conversation (decision 0045 item 2) is unchanged, and whether item A reorders its scenes is raised under AGENTS.md rule 46 rather than decided here.

S6-T40 adds the separate Public asking-rent context of decision 0070 item B2 beside S6-T10/S6-T12 property context.
It uses a property listing source whose actual identity and terms the lead records in the registry at build time.
Facts say "asking rents from listings", with date and listing count per area and property type. Calculators keep
the user's own rent and are never prefilled. Depends: S2-T01, S2-T27, S6-T10, S6-T12 and S6-T04; full criteria and
planted guards: TASKS.md, S6-T40. It runs before the slice S6 review follow-up and gate.

**Decision 0040 source work and named sub-steps.** [decision 0040](decisions/0040-public-trade-sources-and-held-tables-in-use.md) adds the following; no non-queued task is amended and no completed evidence is relabelled. Each item belongs to this slice's existing integration and review gate.

- **S6-T27, public trade forecast families.** Additional dependencies: S2-T23, S2-T24, S2-T25, S2-T19. Acceptance: Audit portal customs/trade/certificates and Comtrade/BACI/finished Atlas histories by source, HS revision, frequency, unit and length before C30 admission. Keep separate series, original backtest baselines, conformal coverage and CPU-serving checks; insufficient history refuses. Original criteria, review and gate remain; status queued in TASKS.md at this amendment.
- **S6-T28, public thin-cell candidates.** Additional dependencies: S2-T23, S2-T24, S2-T11, S2-T19. Acceptance: Evaluate applicable trade and national employee/activity/pay/size cells at source grain against raw rates; record applicability and failure, never fit away protected suppression or alter exact sums. Original criteria, review and gate remain; status queued in TASKS.md at this amendment.


**Map, conversation and interface as one ([decision 0291](decisions/0291-the-map-the-conversation-and-the-interface-are-one.md)).** I01 and I02 have new boxes in S6-T04, I03 in S6-T13, and I04 in S6-T37, S6-T38 and S6-T39.

**First parts in slice S5 (proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md)).** The first parts of S6-T01, S6-T02, S6-T07, S6-T08 and S6-T13 are shown in slice S5. This slice continues the same tasks from there and checks `R20` and `R21` again on its own data.

**Goal.** Answer which location fits, for a drawn, radius or travel-time area at any hour of day, with who is there through the day, the traffic, the businesses and the pay of the people who work and live there, and with the best-location ranking and its reverse, without a model call.

**Visible outcome.** A person draws an area, sets a radius or picks a walk or drive time at an hour of day, and sees estimated people around this location with ranges for each dial situation, the summer switch and the three event days, crowd density, traffic through the day, firm density from the register and worker density from the attached records, the six income indicators with monthly trends, the housing split, coverage, the snap report, the licensed-versus-operating strip, neighbours and district prices, the best-location ranking with visible weights and its reverse, similar areas, reachable access and a governed brief, without a model call. With [decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) the person also sees forecasts of published series and of the released monthly statistics, each with its interval and measured backtest error; entry and closure base rates with their counts and period; the simulated people present by pay band; a site estimate with its low, middle and high cases and its main drivers; the optional 3D view; and, when the owner has switched the provider on, live traffic tiles with the provider's attribution.

**Scope.** `area_evidence` for drawn, radius and travel-time areas, in which protected figures snap with the snap sentence, Public and Simulated layers use the exact shape and an apportioned Public statistic is labelled Inferred; pay cards with the six income indicators and their monthly trends; housing split; coverage; dial with presence counts and ranges; summer switch; event days; crowd density; traffic by hour and drive times that change with the hour; firm density from the register and worker density from the attached records; licensed-versus-operating strip; snap animation; “Why can't I see this?”; neighbours and district prices; the best-location ranking with visible weights, rank stability and a Public-only mode; the reverse; similar areas with three area types; reachable access by hour; template writer, catalogue completion and accounting gate.

[Decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) adds to this scope forecasts of the published series of card C30 and of the released monthly statistics of the custodian-type feeds (pay level, earner count and wage bill, the stayer index at municipality level, and employment by area; under [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12 the establishments of an area by month are register companies by their own dates, a Public count of DAT-164 rather than a released synthetic series, and whether their forecast joins the closed list of card C30 as a Public series is fixed with that list at the slice that builds the card), each chosen by backtest and shown with its empirical interval and measured backtest error, the released ones carrying the Synthetic class and returning `CARRIED_FORWARD` when a month of their window is carried forward; entry and closure base rates (card C31), with the Public-licence survival branch returning `NO_DATA`; the simulated people present by pay band (card C32, PRV-126); the site demand and revenue estimate (card C33) for an area or pin that the user chose; forecasts, base rates and the estimate as visible, removable criteria of the ranking; the optional 3D view of whole release units; and the optional live traffic provider switch, off by default, with its flow tiles and traffic-aware drive-time areas.

[Decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) adds talent available near this site, an answer never called "who can work for you", so that it never reads as a list of people. For a site, within 10, 20 and 30 minutes' drive (item 17), each catchment snapped to release units like every area (PRV-18), it shows two released figures side by side: the talent pool (residents by occupation and pay band within reach) and the competing demand (jobs of the same occupations within reach), and qualified people within reach per competing job within reach from those two released tables when both pass (MTH-122; OI-140 is answered). Home-to-work flows are drawn as a flow map and animated as aggregate flows from each whole home municipality to the site's snapped catchment (PRV-131), never as trails of individuals. Movement aggregates may carry age band, gender and nationality group as one-way splits (item 16). Every talent answer follows the cases of item A1: group statistics only, through the release rules; never a name, an identifier, a residential address, one person's pay or a person-level row; home locations no finer than the district; commute lines only as released totals that pass the minimums; no employer named beside a talent pool or flow; and a Qatari and non-Qatari split only where the cell passes, otherwise withheld with its reason. The decision also adds the best three sites by location-allocation, the effect on a company's own branches and "how sure" from Monte Carlo and Sobol runs, with no verdict and no probability; the property price measures of item A8; plots in site fit, shown only as permitted by zoning and looking empty and never as approved or available, with zoning as a criterion of site fit and of the ranking (items A3 and 12); and the site answer's order, which leads with people working here and people living here side by side. Under its data rule the site estimate takes the share who buy and the spend per purchase from the user with no prefill, and no synthetic opening or closure is generated or shown.

**Out of scope.** The other journeys, live assistant, the company seats, any forecast of the success of the user's venture, any estimate, share or score for a named real business, and any verdict, probability, confidence claim or advice to act.

**Dependencies.** slice S5.

**Carry, do not build again.** The rule at the head of the tasks of slice S5 holds here too, for S6-T01, S6-T02, S6-T03, S6-T08, S6-T16, S6-T17 and S6-T18 on the branch, and for S6-T10, S6-T15, S6-T20, S6-T24 and S6-T33 under `refs/keep/`.

**Tasks.**
- S6-T01 — Implement `area_evidence` for drawn, radius and travel-time areas, and its parity cases.
  Named sub-step under decision 0038 inventory 10: **areal interpolation uncertainty**. Step one audits G, F; stop with reason on failed facts. Baseline: Existing lawful area/population weighting. Pass/evidence: Coarse-to-fine leave-out backtest with tobler/dasymetric real mask; establish the missing error threshold before execution. Rule 10 source-geography exclusions and whole protected cells remain; no national split is apportioned. Same dependencies, decision 0036 real-data-ready protocol and baseline fallback; no new task or gate.
- S6-T07 — Extend areas to every hour of day: drive times change with the hour, protected figures snap with the snap sentence, and Public and Simulated layers use the exact shape.
- S6-T02 — Build worker and resident cards, the housing split (`family_housing`, `labour_accommodation`, `institution`, `unknown`, and `other` when pooling occurred) and the not-measured count separately. The count and the shares beside it come from one additive family. The first three income indicators appear together, and the average is never shown alone. Acceptance addition (2026-11-29): Decision 0138 monthly display acceptance: reuse the existing income cards of S6-T02 and the evidence drawer of S3-T09, with worker/resident means computed only from each family's treated wage bill and its own treated count on matching ALL rows, month, covered population, exclusions and effective geography visible. Test unequal wages, missing periods, unknown sites and unsafe counts; full cases and planted guards remain in TASKS.md S6-T02.
- S6-T03 — Build the Simulated dial with presence counts and ranges for every situation, the summer switch and the three event days and an hour-of-day shape calibrated once and offline to pooled relative busyness by place category (S4-T09), with no level anchored to a Public series, the crowd-density layer, separate Public monthly context cards, snap animation and suppression explanations.
- S6-T08 — Add the living map's traffic by hour, animated through the day, its firm density from the register and its worker density from the attached records ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md)).
- S6-T09 — Complete the six income indicators with their monthly trends and what changed.
- S6-T10 — Build the property-sale method card with the district price layer, and the neighbour evidence, split from S7-T04.
- S6-T14 — Build the forecasts of the published series of card C30, and of the released monthly statistics of the custodian-type feeds, in `eii_core.calc`: a closed list of candidate models, the rolling-origin backtest that chooses among them, the empirical interval and its caption, `NO_DATA` for a series too short and `CARRIED_FORWARD` for a released series with a carried-forward month.
- S6-T15 — Build the entry and closure base rates of card C31 from the Public licence tables, by activity and on the source's own geography; the Public-licence survival branch returns `NO_DATA`.
- S6-T16 — Build the simulated people present by pay band of card C32 for a whole release unit, a day type and an hour, from published rows only (PRV-126).
- S6-T17 — Build the site demand and revenue estimate of card C33 for an area or pin that the user chose, with its low, middle and high cases and its main drivers.
- S6-T11 — Rank candidate areas for an activity with visible criteria, weights and values, weights the user can change, a rank-stability sentence and a Public-only mode; forecasts, base rates and the site estimate may be criteria, each visible and removable.
  Named sub-step under decision 0038 inventory 5: **rank acceptability**. Step one audits F; stop with reason on failed facts. Baseline: Existing visible-weight ranking. Pass/evidence: Match R smaa on a fixed matrix with fixed-seed reproducibility; Pareto and regret views say share of the weight settings you allow, never odds, and retain the rank-stability sentence. Same dependencies, decision 0036 real-data-ready protocol and baseline fallback; no new task or gate.
- S6-T12 — Build the reverse, which activities fit a site, and similar areas with three area types.
  Named sub-step under decision 0038 inventory 13: **Ward stability and Gower neighbours**. Step one audits G, F; stop with reason on failed facts. Baseline: Existing neighbours and no stable three types. Pass/evidence: Ward k=3 requires bootstrap Jaccard at least 0.75, otherwise no stable three types; specify separate Gower comparison before running; no municipality clustering. Same dependencies, decision 0036 real-data-ready protocol and baseline fallback; no new task or gate.
- S6-T13 — Show reachable access, a travel-time catchment score by hour, over the scores of S5-T14.
- S6-T18 — Build the optional 3D view, off by default, that extrudes whole release units by one protected area statistic or by the simulated crowd density.
- S6-T20 — Build talent available near this site: the talent pool and the competing demand side by side, qualified people per competing job within reach (MTH-122) at 10, 20 and 30 minutes' drive, with aggregate home-to-work flows from each whole home municipality to the site's snapped catchment (PRV-131), under the cases of decision 0023 item A1. Acceptance addition (2026-11-29): Decision 0138 flow display acceptance: show covered monthly payroll and covered earners on the reviewed whole-home-municipality to snapped-work-area pairs with coverage, suppression, period and evidence, reusing the income cards of S6-T02 and the evidence drawer of S3-T09; full cases and planted guards remain in TASKS.md S6-T20.
- S6-T21 — Build the best three sites, the effect on a company's own branches and "how sure" (decision 0023 item A5).
  Named sub-step under decision 0038 inventory 19: **exact best k sites**. Step one audits G, R, F; stop with reason on failed facts. Baseline: Existing spopt location-allocation. Pass/evidence: Cross-check p-median and maximal coverage via HiGHS against spopt with deterministic fixtures; preserve editable criteria and no verdict; settle any unspecified comparison criterion before run. Same dependencies, decision 0036 real-data-ready protocol and baseline fallback; no new task or gate.
- S6-T19 — Build the optional live traffic provider switch (`EII_TRAFFIC_PROVIDER`, ARC-135): live flow tiles with the provider's attribution and traffic-aware drive-time areas that enter as areas of the session, off by default and never needed by a test, a gate, a command or the guided story.
- S6-T04 — Complete answer catalogues, template writer and the five-check accounting gate with its "Checked before display" receipt line.
  Named sub-step under decision 0038 inventory 7: **question-factory seed rows**. Step one audits F, S; G, D, R as relevant; stop with reason on failed facts. Baseline: Existing question catalogue and prepared cases. Pass/evidence: Add taxonomy seed rows including decision 0038 item 8 national-table classes, refusals and multi-turn cases; deterministic oracle labels, no training. Later S8 tasks extend them after S8-T05, without a new gate. Same dependencies, decision 0036 real-data-ready protocol and baseline fallback; no new task or gate.
- S6-T26 — Remove audience origin marks from the flagship: pay and presence cards, dial, traffic, drive areas, trends, forecasts, estimates, rankings, talent and their templates; remove visible origin labels, add scripted absence tests with planted violations and verify backend origin/generator metadata and unchanged method honesty (decision 0035). Depends: S3-T19, S6-T04, S6-T18, S6-T19, S6-T20, S6-T21. Runs before S6-T05 and this slice's review follow-up and gate.
- S6-T05 — Prove no-model end-to-end behaviour, complete source chains, local performance and bilingual visual coverage.
- S6-T06 — Close every proposed open item of the slice's reviews before the gate (REV-41).

**Decision 0036 / 0037 tasks.** The full acceptance criteria are in TASKS.md; these are planned work, not completed features.

- S6-T22 — Criterion-based success score (card C42). Depends: S6-T11, S4-T12, S4-T14, S4-T15, S4-T16, S4-T17. Requirements: MTH-124, MTH-48, TST-267.
- S6-T23 — Source-general survival methods (card C31). Depends: S6-T15, S4-T14, S5-T03. Requirements: MTH-123, MTH-48, TST-267.
  Named sub-step under decision 0038 inventory 6: **late-entry survival**. Step one audits D, S, F; stop with reason on failed facts. Baseline: Existing counts/rates and missing-cohort refusal. Pass/evidence: Audit register issue/cancellation dates before Kaplan-Meier/discrete-time hazard; specify reviewed cohort and pass criterion before running because the evaluation gives no numerical threshold. Coordinate S6-T24 and S7-T10 without inventing firm dates. Same dependencies, decision 0036 real-data-ready protocol and baseline fallback; no new task or gate.
- S6-T24 — Source-general entry rates (card C31). Depends: S6-T15, S4-T14, S5-T03. Requirements: MTH-123, MTH-48, TST-267.
- S6-T25 — Generated-series forecast eligibility (card C30). Depends: S6-T14, S4-T14, S4-T15, S4-T16, S4-T17. Requirements: DAT-158, MTH-98, MTH-48, TST-267.

The slice gate includes these tasks and their planted violations; no existing gate, attack size or tolerance is reduced.

**Decision 0038 measured spikes.** These tasks follow the critical-path baseline; their first step audits the blocking facts defined in decision 0038 Accepted spike inventory. A failed fact audit stops the spike and records why. A failed measurement keeps its baseline. Missing thresholds require a reviewed pre-run measurement contract, not a guessed pass. Passing methods follow decision 0036's source swap, go-live re-fit/re-backtest, own interval/error procedure, pins/retreat pins, seeds and CPU fallback, with rule 25 and decision 0035. No gate, review, attack size or tolerance changes.

- S6-T27 — Combined forecasts, conformal intervals and zero-shot challenger. Depends: S6-T14's approved commit, S6-T25; no work ahead of that baseline. Step one: audit S, F; stop with reason on failure. Baseline: Seasonal naive for the statistical combination; the statistical ensemble for the zero-shot challenger; retain drift and simple exponential smoothing. Pass/evidence: AutoETS, AutoTheta, AutoARIMA and equal-weight combination must beat seasonal naive out of sample with coverage at the stated level per family. Chronos-2, TimesFM 2.5 second, must beat the statistical ensemble out of sample with CPU determinism checked; conformal wrap uses the same backtest. State each family coverage level before the run. Audit held imports by tariff line/origin, certificates of origin, pay/employee/activity and establishment/size-class histories, extended by decision 0040's named public trade forecast families sub-step. GPU only after a measured batch-budget miss. Scope: C30 method spike and shared backtest; projections retain their separate meaning; actual forecast serving stays CPU. Authority: decision 0038 inventory 1 and 14; R1.
- S6-T28 — Sparse-cell shrinkage spike. Depends: S6-T10, S6-T15; S7-T04 later reuses the passing C1 method. Step one: audit G, S, F; stop with reason on failure. Baseline: Raw rates with their intervals. Pass/evidence: Empirical-Bayes / BYM2 must lower held-out-cell error against raw rates, with own interval procedure, named target and too-thin-to-rank flag. Include applicable thin cells from held national tables at their own categories/geography; never change protected exact sums or suppression. Scope: C1, C31, C15, C14 and C41 method spike, first delivered for S6 cards. Authority: decision 0038 inventory 4; R10.
- S6-T29 — Spatio-temporal GNN traffic and demand spike. Depends: S6-T08, S6-T17, S4-T17. Step one: audit R, S, F; stop with reason on failure. Baseline: MLP and historical-average baselines. Pass/evidence: Compare held-out traffic/demand errors to both baselines; evaluation supplies no numerical gain threshold, so obtain a reviewed pre-run criterion. Deterministic training, CPU fallback and real-count go-live re-fit are mandatory. GPU only after measured batch-budget miss; byte-identical outputs across workers; no GPU random draw is a figure of record. Scope: C25, C27 and C33 pipeline and comparison; no real traffic feed is contacted. Authority: decision 0038 inventory 11.
- S6-T30 — Arabic-capable neighbour embeddings spike. Depends: S6-T10; S8-T01 later consumes retrieval evidence. Step one: audit F, G; stop with reason on failure. Baseline: Code-based neighbours; typed parser for the later catalogue experiment. Pass/evidence: Measure precision@10 on about 300 hand-labelled pairs, pin model hash and compare Arabic-capable BGE-M3, mE5, Qwen3 or Swan candidates. Evaluation gives no precision cutoff: settle it before the run. Exact in-process search first (evaluation scale about 6,000 rows); pgvector needs its own decision and preflight change. GPU only after measured batch-budget miss. Scope: C6, C16 and C17 neighbour evidence; no model-written fact or company attribute. Authority: decision 0038 inventory 15; R4.
- S6-T31 — Cross-script entity-resolution spike. Depends: S6-T10; reviewed source mappings from S2. Step one: audit G, F; stop with reason on failure. Baseline: Existing reviewed matching; exact comparator frozen before run. Pass/evidence: CAMeL Tools normalisation and Splink plus embedding similarity measured for precision and recall on a hand-built gold set of about 500 Arabic/Latin pairs. Quarantine uncertain pairs, never merge them. Evaluation gives no precision/recall cutoff: settle before execution. Scope: First S6 C15 evidence, then C1, C2, C22, C31 and C5 reuse; source identities stay auditable. Authority: decision 0038 inventory 8.
- S6-T32 — Spatial regression and geographically weighted models spike. Depends: S6-T11, S6-T17, S4-T14, S4-T15, S4-T16. Step one: audit G, S, F; stop with reason on failure. Baseline: Existing C11/C12/C33/C41 card methods; freeze comparator before run. Pass/evidence: Check collinearity and specify held-out error test and acceptance threshold before execution: neither comparator detail nor numerical pass threshold is supplied in the evaluation. Same pipeline on generated outcomes now, real-outcome calibration and re-backtest at go-live. Scope: Spatial method comparison, unchanged release grain and source limits. Authority: decision 0038 inventory 17.

**Decision 0042 front-end spikes.** S6-T33 to S6-T36 run off the critical path on idle seats after decision 0042 merges, with pass/fail written before each run and planted violations for every guard. They do not enter S6-T06's blanket dependency or delay the existing gate; their own checks and independent review remain. Native traces and recruitment never hold up the build. Thresholds are proposals to measure and report, never loosen after a run; missing evidence is not a pass. Full criteria are in TASKS.md.

- S6-T33 — Spike: catalogue enforcement (native dispatcher against A2UI and json-render). Depends: S3-T07. Identical invented valid, malformed, adversarial and withheld fixtures; zero unauthorised components, prose, queries, facts or actions and no partially validated streaming claim. Compare AG-UI with plain events by lines of code and failure modes; retain native alone or name the justified adapter. Decision 0042 items 4 to 6, 8, 9 and 13.
- S6-T34 — Spike: charts and performance (ECharts, Observable Plot, visx). Depends: S1-T12. Same hourly profile, comparison small multiples and forecast range; build gzip/Brotli, parse and memory measurements; owner-native laptop and phone traces checked by script. Proposed linked-update pass under 100 ms at the 95th percentile and playback above 30 frames per second; accessible tables and Western digits through Fact chips. Decision 0042 items 2, 8, 9 and 13.
- S6-T35 — Spike: Arabic and accessibility of the component layer. Depends: S3-T09, the Stage shell. Keyboard, bilingual screen-reader names, single-pointer non-drag alternatives and both themes; identical fact strings, no focus trap or clipped critical label; pinned-minor RTL-plugin evidence before removal. Decision 0042 items 1, 7 to 9 and 13.
- S6-T36 — Spike: offline rehearsal. Depends: S3-T09, S3-T10, S6-T03, S6-T04, S6-T08, S6-T26. Network off before fresh launch; zero external requests recorded, complete Arabic labels, intact chip source chains and clear network-action messages; local tiles, glyphs, fonts, sprites and workers. Rehearse the current build, not unbuilt later scenes. Decision 0042 items 7 to 9 and 13.

**Decision 0042 Explore delivery.** These tasks follow the S5 release; item 9’s exception for the four spikes does not apply to them.

- S6-T37 — The Explore screen and its inspector. Make free inspection and questions a first-class screen beside Guided story, after the S5 release, without requiring a story or journey. Depends: S5-T04, S5-T05, S3-T09, S3-T12, S3-T13, S6-T03, S6-T04, S6-T08, S6-T10, S6-T12, S6-T13, S6-T20, S6-T33; accepted decision 0042 merged. Acceptance and planted guards: TASKS.md, S6-T37; decision 0042 items 4, 10 and 13; decision 0045 adds the privacy snap and land-and-price lens. Delivery: hard; status queued.
- S6-T38 — Search for places, streets, activities and register companies in both languages. Open the Explore inspector from bilingual search over the permitted published entities and activities. Depends: S3-T03, S3-T09, S3-T31, S6-T31, S6-T33, S6-T37. Acceptance and planted guards: TASKS.md, S6-T38; decision 0042 items 4, 10 and 13. Delivery: hard; status queued.
- S6-T39 — Lenses, compare tray, saved views and shareable state. Let users explore named lenses, compare selections and restore a view through the shared dispatcher. Depends: S3-T09, S3-T12, S3-T13, S6-T03, S6-T08, S6-T33, S6-T37. Acceptance and planted guards: TASKS.md, S6-T39; decision 0042 items 4, 10 and 13. Delivery: hard; status queued.

**Decision 0047 backlog and targets.** S6-T03 adds the dated event and visitor operating plan and S6-T12 the Public protected-area blocker, with their full inputs and planted guards in TASKS.md. S6-T05's gate evidence adds TST-269, TST-270 and TST-273 and the days 1-6 and 22-26 demonstration blocks; no new task or relative target is created.


**Parallel work.** T07 follows T01. T02, T03 and T08 may run in separate component folders after T01 stabilises its schema. T09 follows T02. T10 follows T01. T14 (after S2-T07 and S2-T17) and T15 (after S2-T03 and S2-T07) own disjoint calculation modules; T16 follows T01, T03 and S5-T09, and T09 then follows T16; T17 follows T16 and T10; T11 follows T03, T09, T10, T14, T15 and T17; T12 follows T11; T13 follows T07 and T08; T18 follows T03 and T08; T19 follows T07 and T08; T20 follows T01, T07, T08 and S5-T10; T21 follows T11 and T20. T04 owns assistant catalogues and gate code and follows the cards, those of T20 and T21 among them. T05 integrates every output, those of T20 and T21 among them, and runs alone. T06 runs last. These coarse tasks are refined at the slice S5 gate.

**Open questions and layers (proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part E).** Fourteen new boxes stand in S6-T03, S6-T07, S6-T08, S6-T10 to S6-T12, S6-T14, S6-T21 and S6-T40. Plots for sale have no source today. For asking rents, published monthly medians are held but not registered or released. Both rows stay open (part E item 8). The trials S6-T30, S6-T34 and S6-T35 stay due in this slice; if one is won, the proof of its use comes later (part F).

**Gate: all statements must be true.**
- The flagship question is answered end to end with no model call.
- Every number resolves to a fact with a complete source chain.
- Every receipt carries the accounting-gate result.
- The evidence bundle is under 1.5 seconds at the 95th percentile locally.
- Visual tests pass at the eight named sizes in English and Arabic.
- A drawn area, a radius and a walk or drive time at a chosen hour each return the location evidence; protected figures snap with the snap sentence, and Public and Simulated layers use the exact shape.
- Presence shows estimated counts with ranges for every situation, the summer switch and the three event days, worded “estimated people around this location”, never as the footfall of a named building or business.
- Every rank and fit shows its criteria, weights, values and rank-stability sentence; a Public-only mode exists; and no rank is worded as a verdict, a probability, a confidence claim, a forecast or advice to act. A forecast, base-rate or estimate criterion shows its interval, range or counts, method and source in the criteria table, and the site estimate and any criterion with a Simulated or Synthetic input are off in the Public-only mode.
- Every forecast shows its empirical interval, its caption with the two counts as Fact chips and its measured backtest error, a series too short for the backtest returns `NO_DATA` with its reason, shown as "not enough history", and a released series with a carried-forward month in its window is not forecast; every base rate shows its numerator, denominator and period, and the Public-licence survival branch returns `NO_DATA` with `no_denominator`; the site estimate shows its low, middle and high cases, its main drivers (decision 0035 items 2 and 4), and is never an estimate for a named real building or business; and the estimate and the revenue range stay off screen while OI-03 is open.
- The figure of people present by pay band is returned only when every row it draws on is published, is never apportioned to a drawn outline, carries its stated assumption and the backend origin marker of decision 0035 item 3, and is never called spending, spending power, income present or purchasing power.
- The 3D view is off by default, every extruded value is also readable as a Fact chip in the flat view, and no building is extruded by a data value; the optional traffic provider is off by default, and the flagship path, every gate and the guided story pass with it off.
- Talent available near this site shows the talent pool and the competing demand as two released figures side by side on catchments snapped to release units, qualified people per competing job within reach when both inputs pass (MTH-122), and its home-to-work flows are exact sums of published `home_area_share` rows from each whole home municipality to the site's snapped catchment (PRV-131), with no per-person path; no talent answer shows a name, an identifier, a residential address, one person's pay, a home location finer than the district or an employer beside a pool or flow; and a pool cell below the minimum, a flow below the minimum, an employer named beside a pool and a home location finer than the district each fail as planted violations (decision 0023 item A1). No drive-time catchment exceeds 30 minutes (item 17).
- The best three sites carry their "how sure" line and no verdict or probability; site fit shows a plot only as permitted by zoning and looking empty, never as approved or available; the site answer leads with people working here and people living here, each count beside its average; and the site estimate has no prefilled share or spend (decision 0023).
- TST-269, TST-270 and TST-273 meet their absolute thresholds on the input sets and declared laptop they name.
- The days 1-6 block (archive, three land-price and constraint dossiers) precedes the days 22-26 block (clock, staffing, delivery and three-site scenarios); any feed-dependent scene without validated input shows missing evidence.

**Cut first.** No gate item is cut; a scope change is an owner decision under section 20. Decorative transitions are removed first.

## 15. slice S7 — The other journeys and the three services

**Priority and addition (decision 0070).** Item A's **Priority before go-live — decision 0070** note in section 14
also governs this slice and the guided demo, with dependencies and every existing criterion unchanged. Item B1
adds S7-T35, the awards and supplier release with its closed card family, in the answer layer owned by S7-T09 and
S7-T02. It joins `awards_owner_scrape` to newer awarded portal items by tender id and consumes S2-T46's reviewed
older-page cached enrichment. Depends: S2-T19, S2-T27, S2-T29, S2-T46, S7-T02 and S7-T09. Full criteria and planted
guards: TASKS.md, S7-T35. Run it before S7-T13's provenance audit and the slice's review follow-up and gate; an award
value is never turnover or sales and an award never proves a supplier certification.

**Decision 0040 source work and named sub-steps.** [decision 0040](decisions/0040-public-trade-sources-and-held-tables-in-use.md) adds the following; no non-queued task is amended and no completed evidence is relabelled. Each item belongs to this slice's existing integration and review gate.

- **S7-T02, trade origins and concentration.** Additional dependencies: S2-T23, S2-T24. Acceptance: Use Comtrade/BACI with portal imports for product/partner concentration, dependence and change at the published grain. Review denominator, units and HS mappings; no unreviewed fact or source merge. Original criteria, review and gate remain; status queued in TASKS.md at this amendment.
- **S7-T07, held size and population questions.** Additional dependencies: S2-T19. Acceptance: Wire est_size_act, sec_hr_size, pop_muni_age, pop_muni_age_sex, students_muni and confirmed hotel_ext to their source-grain context classes; no public re-banding, protected join or school-capacity inference. Original criteria, review and gate remain; status queued in TASKS.md at this amendment.
- **S7-T08, held labour-table questions.** Additional dependencies: S2-T19, S2-T26. Acceptance: Wire comp_nat_act, wage_occ, wage_act, wage_sector, lf_muni_sex, active_sex_age_act, active_nat_occ_act, talent_ext, jobseekers, students_muni and confirmed ILOSTAT to source-grain context and pay decomposition. Preserve OI-03, source categories, and separation from protected talent. Original criteria, review and gate remain; status queued in TASKS.md at this amendment.
- **S7-T11, exports and mirror evidence.** Additional dependencies: S2-T23, S2-T24, S2-T26. Acceptance: Render Comtrade/BACI exports and partners, product concentration, origin dependence, temporal change and S2-T26 mirror gaps beside portal imports and certificates/vessels, each with its source and period. Never average sources or treat certificates as export values. Original criteria, review and gate remain; status queued in TASKS.md at this amendment.
- **S7-T12, national benchmark context.** Additional dependencies: S2-T26, S2-T19. Acceptance: Wire WDI, UNCTADstat, historical WEO, fdi_stats, trade_wr, survey_ext, price_ext, dcool_capacity and hotels_muni to national context with source years and limitations. Never combine FDI flows with announcements or reuse publisher forecasts as project forecasts. Original criteria, review and gate remain; status queued in TASKS.md at this amendment.
- **S7-T20, Gravity source applicability.** Additional dependencies: S2-T25. Acceptance: Within IPF gravity calibration, assess CEPII Gravity bilateral covariates at their actual grain; no international distance, GDP or trade proxy becomes local travel time or observed sales/footfall. Keep the local baseline and record incompatible inputs. Original criteria, review and gate remain; status queued in TASKS.md at this amendment.
- **S7-T22, RCA and product-country evidence.** Additional dependencies: S2-T23, S2-T24, S2-T25. Acceptance: Use Comtrade/BACI, finished Atlas and compatible Gravity covariates; review exact RCA/relatedness formulas, denominators, HS/country mappings and missingness first, then retain decision 0038 inventory 16's baseline/pass tests. Coordinate S7-T19, with no firm/owner edges. L9 product-space context enters this sub-step. Original criteria, review and gate remain; status queued in TASKS.md at this amendment.


**Map, conversation and interface as one ([decision 0291](decisions/0291-the-map-the-conversation-and-the-interface-are-one.md)).** I03 has its new box in S7-T28, Q19 in S7-T08, I07 in S7-T13 and the spending of households in S7-T04. The journeys of this slice supply I02, I05 and I07.

**Goal.** Give each of the other six company decisions its own answer, and produce the three services as journey outputs, without forecasting success.

**Visible outcome.** A person can open the market entry pack, the customer finder, the partner and supplier finder, staffing and the labour-market view, where to grow and serving the region, each ending with its own answer and source chains, and can inspect break-even inputs with the optional incentive packages, supplier paths, staffing pay, national pay decomposition, churn, momentum and the second-site comparison, and the user's own catchment-share scenario and revenue range.

**Scope.** Public calculation cards C1 to C10 not built in slice S6, request-time scenario calculations including the six-input break-even, the optional target-surplus scenario and the incentive packages as optional inputs, `supplier_lens`, `pay_benchmark`, `compare_areas` and provenance audit. Journeys D1 and D3 to D7 of [decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md), each through its declarative playbook and the template writer: the market entry pack (service S1) with the investment sources; the customer finder; the partner and supplier finder (service S3) with register companies ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md)), real businesses from public listings, tenders where a public source exists and a structured qualification route; staffing and pay with the labour-market view and its marked projections; where to grow (service S2) with openings and closures over time and the comparison of growth and operating options; and serving the region, with travel times to the ports, the airport, the free zones and the land routes, and imports against local production. Official figures split by sex or nationality appear only as Public facts with source and year. [Decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) adds the two scenario tools beside the break-even calculator: the catchment-share scenario (card C34), which shows the share of the user's outlet and the share of the competitors, split by competitor category and by distance band and never per named business, and the revenue range of the user's outlet (card C35), with low, middle and high cases beside the break-even point of card C4 from the user's own C4 inputs; both are the user's scenario with every assumption visible and editable and are never called a forecast, and the revenue range stays off screen while OI-03 is open. The journeys also show the forecasts of card C30 and the base rates of card C31 as separate labelled cards where they inform the answer. [Decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) takes the openings and closures of where to grow from the register's own registration and cancellation dates and its monthly snapshots, beside the Public licence series, never from generated ones (item 12, S7-T10); puts the "how sure" line of S6-T21 beside the result of the catchment-share scenario, never as a probability (item A5, S7-T14); and holds staffing, pay benchmarks and the labour-market view of journey D5 to the cases of item A1, as it holds every talent answer.

**Out of scope.** Any forecast of the success of a venture; any estimate, share or score for a named real business or competitor; any verdict, probability, confidence claim or advice to act; a lookup of a real firm, owner or individual (showing a register company's public card and its employee count is not a lookup, [decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md)); networks of firms or owners; the live assistant.

**Dependencies.** slice S6.

**Tasks.**
- S7-T01 — Build unit economics, the six-input user scenario, break-even and the optional target-surplus scenario with both pinned regressions, with the agency's incentive packages as optional inputs tagged "your inputs".
- S7-T02 — Build supplier baskets, origin paths, calculated import unit value, concentration and wholesale depth.
- S7-T03 — Build staffing and pay bands with public benchmarks, middle ranges, earner counts and where such workers live.
- S7-T04 — Build the licence-density card, national pay, churn and zone momentum; the property-sale method card and the neighbour evidence moved to S6-T10.
- S7-T05 — Build the second-site comparison, worded as shared reach and overlap, never as lost sales.
- S7-T07 — Build the customer finder (journey D3): a targeted territory and a prospect list of register companies by sector and size band, with their card fields and employee counts ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md)).
- S7-T08 — Build the labour-market view (journey D5): occupations, pay, trends, sector views that are Public and national only, and marked projections, with official Public splits.
- S7-T09 — Build the partner and supplier finder (journey D4) with the supplier and workforce connections of service S3.
- S7-T10 — Build where to grow (journey D6) with the comparison of growth and operating options of service S2.
- S7-T11 — Build serving the region (journey D7): travel times to the ports, the airport, the free zones and the land routes, complementary firms, the import context and imports against local production.
- S7-T24 — Build health, school and age-specific service catchments from independent Public population and facility evidence, S6-T13 access and exact whole-cell sums, with school-seat missing evidence and no clinical verdict (decision 0047 items A11, A21 and A27). Depends: S6-T05, S6-T13, S3-T12, S3-T14, S2-T11, S2-T19, S2-T28, S2-T29. Deep; full criteria and personas: TASKS.md, S7-T24.
- S7-T12 — Assemble the market entry pack (journey D1, service S1) with the investment sources.
- S7-T14 — Build the catchment-share scenario (card C34): the share of the user's outlet and the share of the competitors from public listings, split by competitor category and by distance band (a cell with a single competitor merged into the next wider cell; where a single competitor is still left after those merges, no split is shown, only the share of the user's outlet and the share of the competitors together; with one competitor in all, only the share of the user's outlet is shown and no share is stated for the competitors), by distance and by an attractiveness that the user sets.
- S7-T15 — Build the revenue range of the user's outlet (card C35): low, middle and high cases and the break-even point of card C4 and the user's own assumptions.
- S7-T21 — Remove audience origin marks from journeys and services: journey and service cards, scenarios, staffing views, company lists and their answer templates; remove visible origin labels, add scripted absence tests with planted violations and verify backend origin/generator metadata and unchanged method honesty (decision 0035). Depends: S6-T26, S7-T03, S7-T08, S7-T09, S7-T10, S7-T11, S7-T12, S7-T14, S7-T15, S7-T24. Runs before S7-T13 and this slice's review follow-up and gate.
- S7-T13 — Prove each journey's answer end to end with no model call, pin every method's worked example and complete method and provenance audits. The slice S7 gate fails while any value listed by MTH-03 is unpinned.
- S7-T06 — Close every proposed open item of the slice's reviews before the gate (REV-41).

**Decision 0036 / 0037 tasks.** The full acceptance criteria are in TASKS.md; these are planned work, not completed features.

- S7-T16 — Policy-lever simulation (card C43). Depends: S7-T14, S7-T15, S4-T12. Requirements: MTH-124, MTH-48, TST-267.
- S7-T17 — Shift-share (card C44). Depends: S7-T08, S4-T14, S5-T03. Requirements: MTH-124, MTH-48, TST-267.
  Named sub-step under decision 0038 inventory R11: **Public register snapshot shift-share for C22**. Step one audits D, S, F; stop with reason on failed facts. Baseline: C22's two counts. Pass/evidence: Comparable monthly Public snapshots only, Public and Observed, never generated months; components reconcile with unchanged register caveats. Audit applicable held employee/activity and establishment/size-class series and pay-change decomposition at source categories/geography; no second task or invented history. Same dependencies, decision 0036 real-data-ready protocol and baseline fallback; no new task or gate.
- S7-T19 — Relatedness over confirmed relationships (card C46). Depends: S7-T09, S4-T14. Requirements: MTH-124, MTH-48, TST-267.
- S7-T20 — Fitted catchment method (card C34). Depends: S7-T14, S4-T17. Requirements: MTH-124, MTH-48, TST-267.
  Named sub-step under decision 0038 inventory 12: **IPF gravity calibration**. Step one audits G, R, F; stop with reason on failed facts. Baseline: User-parameter catchment scenario. Pass/evidence: Build IPF-solved doubly constrained gravity and calibration module now; fit generated flows as placeholders, test the real sales/footfall interface with invented real-shaped fixtures, and re-fit at go-live. No invented sales source; define missing pass threshold before run. Same dependencies, decision 0036 real-data-ready protocol and baseline fallback; no new task or gate.

The slice gate includes these tasks and their planted violations; no existing gate, attack size or tolerance is reduced.

**Decision 0038 measured spikes.** These tasks follow the critical-path baseline; their first step audits the blocking facts defined in decision 0038 Accepted spike inventory. A failed fact audit stops the spike and records why. A failed measurement keeps its baseline. Missing thresholds require a reviewed pre-run measurement contract, not a guessed pass. Passing methods follow decision 0036's source swap, go-live re-fit/re-backtest, own interval/error procedure, pins/retreat pins, seeds and CPU fallback, with rule 25 and decision 0035. No gate, review, attack size or tolerance changes.

- S7-T22 — Public pairwise why-paths and activity relatedness spike. Depends: S7-T02, S2-T04; coordinate S7-T19 without duplicating C46. Step one: audit S, F; stop with reason on failure. Baseline: Same as last year for relatedness; bounded fixed SQL paths, compared with decision 0005 Evidence's eight-step PostgreSQL 32 ms result. Pass/evidence: Backtest relatedness against same as last year. Measure a raised fixed pairwise bound between two Public nodes, preserving portable SQL parity; drawn paths stay four steps/fifteen nodes. Include held import/tariff/origin and certificates-of-origin relationships where supported. No firm or owner edges. Set any missing timing/gain threshold before execution. Scope: Assistant why-path and C5/C13/C16 evidence, Leiden activity/product/origin relationships only. Authority: decision 0038 inventory 16; R2.
- S7-T23 — Hot and cold spots on the living map. Depends: S7-T04, S6-T01, S5-T04. Step one: audit G, F; stop with reason on failure. Baseline: No hot/cold map; current released-value map remains fallback when evidence fails. Pass/evidence: Build zone or release-unit hot/cold spots with esda, fixed seed and reported stability. Preserve municipality ban (eight units), suppression and MTH-53; no finer partition. Specify reviewed stability/validation criterion before run; the audit supplies no numeric threshold. Scope: Committed S7 map card, replacing the effort condition of decision 0023 item 13 for this card only. Authority: decision 0038 inventory R8.
- S7-T25 — The cross-country comparison of starting a business, a later card from the benchmarks of S2-T26 ([decision 0064](decisions/0064-the-narrowing-rows-decided.md) item 21).
- S7-T26 — The Qatarization planner of journey D5 under decision 0023 items 1 and 15 ([decision 0064](decisions/0064-the-narrowing-rows-decided.md) item 44).
- S7-T27 — The recovery tracker: its passage from the owner's description first, then its build ([decision 0064](decisions/0064-the-narrowing-rows-decided.md) item 44; OI-144).

**Parallel work.** T01–T05 use separate method and component modules. T14 follows T01 and T05 and T15 follows T01 and T14; both own scenario modules. T07 and T08 may then run in separate journey modules; T09 follows T02, T03 and T08; T11 follows T09; T10 follows T04 and T05; T12 follows T01, T03, T04, T07 and T08. T24 follows its S2, S3 and S6 inputs and owns the service-catchment methods and components. T13 follows every other content task, T24 included, and runs the full audit. T06 runs last. These coarse tasks are refined at the slice S6 gate.

**Open questions and layers (proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part E).** Twenty-seven new boxes stand in S7-T01, S7-T04, S7-T05, S7-T07 to S7-T12, S7-T17, S7-T24 and S7-T35. The shares of operating costs need a complete total of operating costs, which the shares of output do not give; a mix of reported costs is a narrower answer with its own name. Company revenue, job openings, free electricity capacity and commercial health cover have no source today that answers them; the general count of insured people is context only. Their rows stay open. Places in schools by grade are deferred on their own row and hold up no other work (part E items 7 and 8).

**Gate: all statements must be true.**
- Each method reproduces its public worked example.
- No regression value is left unpinned, including every value listed by MTH-03.
- Each card passes the provenance audit.
- Each of journeys D1 and D3 to D7 ends with its own answer end to end with no model call, and the three services are produced as journey outputs.
- Register companies appear only with their card fields and employee counts, ordered by tested code over criteria the user can see and change and never by a company's wages or another unreleased value; a company's wages and other labour and residence details appear only as released aggregates ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md)).
- No answer forecasts the success of a venture or estimates anything for a named real business or competitor; a forecast, estimate or base rate appears only as the output of tested code with its interval, range or counts, method and source; a scenario is the user's and is never called a forecast; and no answer gives a verdict, a probability, a confidence claim or advice to act.
- S7-T24's health, school and age-specific service catchments pass their planted guards, including whole-cell-only polygon aggregation, missing school-seat evidence and no clinical shortage verdict.
- The demonstration evidence orders days 7-11 (hotel and restaurant), days 12-16 (manufacturing, supplier and tender) and days 17-21 (construction, health and training), each with its next fact to investigate and missing evidence where a feed is unvalidated.

**Cut first.** No gate item is cut; a scope change is an owner decision under section 20.

## 16. slice S8 — The four cases and the assistant

**Typed answer reference (decision 0070 item C).** S8-T19 extends document 09 AI-17's typed context with a reference
to an item of an earlier answer in the chain slot. S8-T01, S8-T03 and S8-T06 own the routing, validation and
memo/replay layers and are its dependencies. Carry no earlier prose as context or fact; revalidate the reference
and obtain current facts through the existing closed tools. Full criteria and planted guards: TASKS.md, S8-T19.
Run it before the slice S8 review follow-up and gate, with all existing catalogue, accounting and seat rules.

**Decision 0040 source work and named sub-steps.** [decision 0040](decisions/0040-public-trade-sources-and-held-tables-in-use.md) adds the following; no non-queued task is amended and no completed evidence is relabelled. Each item belongs to this slice's existing integration and review gate.

- **S8-T12, public-source question matrix.** Additional dependencies: S2-T26, S7-T11, S7-T22. Acceptance: Add exports, partners, product concentration, single-origin dependence, change over time, mirror gap, RCA and product-country relatedness, plus held pay, employee, size, census, population, labour, tariff/origin and certificate/vessel classes. Every source/slug gets a permitted fact/refusal or explicit non-question use; freeze oracle-labelled held-out and forbidden-join/grain cases. Original criteria, review and gate remain; status queued in TASKS.md at this amendment.
- **S8-T13, public-source question matrix.** Additional dependencies: S8-T12. Acceptance: Grade the widened source-specific cells deterministically, recording per-cell coverage and gaps with owning tasks; include mirror confusion, unsupported categories, missing history/denominators and forbidden joins. No training or model judge; preserve held-out separation. Original criteria, review and gate remain; status queued in TASKS.md at this amendment.


**Map, conversation and interface as one ([decision 0291](decisions/0291-the-map-the-conversation-and-the-interface-are-one.md)).** This slice owns the integrated assistant, and I04 to I08 come together here. The new boxes stand in S8-T01, S8-T02, S8-T03, S8-T12, S8-T13, S8-T15, S8-T16, S8-T17 and S8-T19. S8-T14 is paused until a later decision of the owner.

**Goal.** Add the four cases as one-click guided stories with their sample files, and governed planning and composition across every module, while keeping facts, calculations, prose and interface code under application control.

**Visible outcome.** A person starts any of the four cases with one click from the gallery, with the synthetic sample file of case C3 or C4 where the case has one, and prepared questions on every module produce validated structured briefs through the template writer and the recorded provider, while template mode remains complete offline.

**Scope.** Deterministic router over the closed playbooks of every journey and case; the four case stories and their gallery; the synthetic sample files of cases C3 and C4, carrying the backend origin marker of decision 0035 item 3 and held inside the session that loaded them; main model loop, fixed tools, structured brief, catalogues grown to cover the journeys, validator, memo, replay, egress, evaluations and admitted offline gateway classes. [Decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) adds the claim and component families of its forecasts, estimates, base rates, scenarios and Public context cards to the router, the catalogues and the validator, and renames the decline class `forecast` to `forecast_not_offered`: it declines a forecast of the success of a venture, a forecast, estimate, share, score, rank or fit for a named real place, building, business, owner or person, and a forecast of a series that is not on the list of card C30, while questions about a listed series (Public or released), a base rate, a site estimate or a scenario are answered by their families. [Decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) adds to the router the site answer's order in `site_check` (item 11) and the best three sites and "how sure" in `branch_check` (item A5); the decision question bank, without its ministries' group, seeds the question catalogue and the golden and exceed sets, and every catalogue entry and evaluation question is written for the three personas (items A9 and 15).

**Out of scope.** Model-written prose, model-written code, visitor text sent to the typed-decision gateway, any gateway gate decision, and real company records, for which the synthetic sample files stand.

**Dependencies.** slice S7.

**Tasks.**
- S8-T01 — Build the deterministic router over the closed, declarative playbooks of every journey.
  Named sub-step under decision 0038 inventory 15; R4: **catalogue retrieval**. Step one audits F; stop with reason on failed facts. Baseline: Typed parser and clarification card. Pass/evidence: Use S6-T30's in-process index only to order closed keys; router misses on golden/exceed sets must drop or keep baseline. No pgvector without its own decision and preflight change. Same dependencies, decision 0036 real-data-ready protocol and baseline fallback; no new task or gate.
- S8-T08 — Load the synthetic sample files of cases C3 and C4 through closed schemas into the session that loaded them.
- S8-T09 — Build the four case stories, each started with one click from a gallery.
- S8-T02 — Build the main provider loop, fixed tool registry and egress controls.
- S8-T03 — Validate structured briefs against the claim, component, fragment and question catalogues, slots and accounting receipts, and enforce the build-time template scan.
- S8-T04 — Run `router_miss_finder`, `brief_second_reader` and shadow `question_route` offline.
- S8-T05 — Build and run golden, must-decline, structured-brief and injection evaluations over every journey and case.
- S8-T06 — Build memo, replay, recorded-provider and complete offline behaviour.
- S8-T10 — Let a person ask aloud in Qatari Arabic or in English and hear the answer, with speech to text and a voice on the workstation (decision 0023 item A4). Moved: it starts after the final go-live of slice S11 (proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part D; **Voice work moved by decision 0308**).
- S8-T11 — Remove audience origin marks from cases and assistant output: case C3 and C4 files and their visible names and headings, gallery, assistant and template answers and replay; remove visible origin labels, add scripted absence tests with planted violations and verify backend origin/generator metadata and unchanged method honesty (decision 0035). Depends: S7-T21, S8-T03, S8-T06, S8-T08, S8-T09. Runs before S8-T07 and this slice's review follow-up and gate. The slice integration checks rerun after the changes.
- S8-T07 — Close every proposed open item of the slice's reviews before the gate (REV-41).

**Decision 0038 measured spikes.** These tasks follow the critical-path baseline; their first step audits the blocking facts defined in decision 0038 Accepted spike inventory. A failed fact audit stops the spike and records why. A failed measurement keeps its baseline. Missing thresholds require a reviewed pre-run measurement contract, not a guessed pass. Passing methods follow decision 0036's source swap, go-live re-fit/re-backtest, own interval/error procedure, pins/retreat pins, seeds and CPU fallback, with rule 25 and decision 0035. No gate, review, attack size or tolerance changes.

- S8-T12 — Question-factory taxonomy and held-out corpus. Depends: S6-T04 and S8-T05, both complete; earlier S5/S6 seed rows do not depend on this task. Step one: audit F, S; G, D, R for relevant cells; stop with reason on failure. Baseline: Existing oracle-labelled questions and S8-T05 harness. Pass/evidence: Build taxonomy grid with per-cell coverage, frozen adversarial/multi-turn families, author-inaccessible held-out set, metamorphic and Hypothesis property tests. Add the five public national-table classes in decision 0038 item 8 and the 200-question Arabic routing test set. Generation tools only generate; deterministic graders, never model judge as gate. No training. Scope: Testing and gap-mining corpus and coverage ledger; no new gate or new data source. Authority: decision 0038 inventory 7.
- S8-T13 — Question-factory deterministic grading and gap loop. Depends: S8-T12, S6-T04 and S8-T05. Step one: audit F, S; G, D, R for relevant cells; stop with reason on failure. Baseline: Existing S8-T05 deterministic harness and frozen held-out set. Pass/evidence: Use Inspect or a pinned equivalent harness for deterministic grading; promptfoo, PyRIT and garak may generate only. Record per-cell coverage, failures and baseline comparison without inventing a new pass threshold. Turn failures into catalogue entries, playbooks, paraphrases or refusals through normal tasks and independent review; authors never see held-out cases. No model training or model-judge gate. Scope: Test harness integration and task feedback loop, including public-table widening. Authority: decision 0038 inventory 7.
- S8-T14 — Second-model refusal fallback at go-live. Depends: S8 gate passed; OI-01 owner go-live authorisation; S8-T05 harness. Step one: audit F; stop with reason on failure. Baseline: Primary model and template-writer fallback; recorded provider during build. Pass/evidence: A second model identifier passes the same 500-brief harness before refusal fallback is enabled. No live model call during build; catalogue, validator, privacy and egress requirements stay unchanged. Failure retains template fallback. Scope: Post-S8-gate go-live step only; not a dependency of the S8 gate or its review follow-up. Authority: decision 0038 inventory R13.
- S8-T15 — Map-first answers and the typed map directives. Answer location, area, company and layer questions on the map first through the shared validated dispatcher. Depends: S5-T05, S3-T09, S6-T33, S6-T37, S6-T39, S8-T01, S8-T03. Acceptance and planted guards: TASKS.md, S8-T15; decision 0042 items 4, 11 and 13. Delivery: hard; status queued.
- S8-T16 — The map as the question's context. Let users ask about the current selection and refine an answer directly through the map and context-aware ask bar. Depends: S3-T09, S3-T13, S6-T33, S6-T37, S6-T38, S6-T39, S8-T01, S8-T03, S8-T15. Acceptance and planted guards: TASKS.md, S8-T16; decision 0042 items 4, 11 and 13. Delivery: hard; status queued.

- S8-T17 — Clarifying question sets per activity family. Closed, reviewed, versioned chips with catalogue reasons and typed enumeration answers; interruptible re-ranking, skip, undo and reset across three existing activities, restaurant first. Depends: S6-T04, S8-T01, S8-T03, S8-T15, S6-T11, S7-T01. Acceptance and planted guards: TASKS.md, S8-T17; decision 0042 items 12 and 13; decision 0045 adds the code-computed breakpoint crossing. Delivery: hard; personas Frontend and AI; status queued.
- S8-T18 — The own-data overlay with a "nothing sent" receipt. A local-only, session-and-seat-bound CSV exception for the existing branch and delivery schemas, with deterministic calculations, Explore/story integration and an ephemeral receipt backed by exact-payload egress and persistence checks. Depends: S8-T01, S8-T02, S8-T03, S8-T08, S8-T15, S6-T37, S6-T39. Deep because it creates a controlled company-data ingress exception; product-security and bilingual-product builders with strict privacy/adversarial and design/accessibility reviewers. Full criteria and planted guards: TASKS.md, S8-T18; decision 0045 item 6 and capability 13 of its mapping.

S8-T14 is a go-live step after this slice's gate and is excluded from the gate's and S8-T07's dependencies; S8-T12/T13 consume the existing S8-T05 harness without replacing its gate. Earlier S5/S6 seed rows have no dependency on S8.

**Parallel work.** T01 owns router and playbooks; T08 owns the sample-file loader and follows T01; T09 owns the case stories and follows T08; T02 owns the provider adapter; T03 owns validation; T04 owns offline gateway tooling. T05 follows T01–T04 and T09. T06 may prepare fixtures earlier but integrates after T03. T10 is not part of this slice's work; it starts after the final go-live of slice S11. T07 runs last. These coarse tasks are refined at the slice S7 gate.

**Open questions (proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part E).** S8-T01, S8-T16 and S8-T18 have one new box each. The site card of S6-T02 and the source panel of S6-T37 are their inputs and do not close them.

**Gate: all statements must be true.**
- The golden set passes five out of five runs on every prepared question.
- The must-decline set passes at 100%.
- 500 distinct structured briefs from the template-writer and recorded-provider fixtures validate against the catalogues before repair or fallback, with every fallback counted and reported; none is presented as newly model-returned.
- The injection suite passes with zero successes.
- All build gates run against the recorded provider with no key or network; OI-01 stays open, and a live run is enabled only by an owner decision at go-live.
- Each of the four cases starts with one click and runs end to end with no model call, and each sample file stays inside the session that loaded it.
- The golden and exceed sets are seeded from the decision question bank without its ministries' group, each question written for the three personas (decision 0023 items A9 and 15).

**Cut first.** No validator, decline or offline path is cut. Live-provider polish is omitted throughout the build; live-model runs are a go-live gate.

## 17. slice S9 — Company seats and the question log

**Goal.** Demonstrate query isolation between the company seats, keep the internal question log with no screen, and show the visible value of PostgreSQL.

**Visible outcome.** Two windows retain separate company seats, company briefs and case sample files remain isolated, the paused fallback is clear and a reviewer opens the release read-only in a standard GIS tool; the internal question log records each question asked, and no screen shows it.

**Scope.** Canonical application DDL, roles, row-level security, the fixed company read functions with their fixed return types, signed seat cookie, presenter token, the ledger as the internal question log, SQLite fallback, GIS role, and the binding of each case sample file to the seat that loaded it. [Decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) narrows this slice. Under item 12 the question log starts empty and holds only questions asked, with no seeded history. Under item 15 it stays only as the internal record that the memo, replay and evaluation need, with no screen, and the oversight seat, its read functions and return type, the oversight screen with its distinct-organisation roll-ups, and every ministry-only view leave version 1. No check is reduced: every company-seat separation test stays.

**Out of scope.** Tenant authentication, identity claims, cloud deployment and run-time gateway data; an oversight seat, a ministry-only view or a screen of the question log ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 15).

**Dependencies.** slice S8.

**Tasks.**
- S9-T01 — Apply canonical application DDL, roles, the fixed company read functions with their fixed return types, and row-level security; the oversight read functions and their return type leave version 1 (decision 0023 item 15).
- S9-T02 — Bind seats with the signed `eii_seat` cookie, protect controls with the presenter token, and bind each case sample file to the seat that loaded it.
- S9-T03 — Write one row of the internal question log for each question asked, starting from an empty log with no seeded history and no screen, and replay the durable SQLite fallback (decision 0023 items 12 and 15).
- S9-T04 — Withdrawn by decision 0023 item 15: the oversight screen and its distinct-organisation roll-ups leave version 1, because the product is for companies only and builds no ministry-only view.
- S9-T07 — Remove audience origin marks from company-seat surfaces: seat badges, seat-specific views and GIS audience projections; remove visible origin labels, add scripted absence tests with planted violations and verify backend origin/generator metadata and unchanged method honesty (decision 0035). Depends: S8-T11, S9-T01, S9-T02, S9-T03. Runs before S9-T05 and this slice's review follow-up and gate.
- S9-T05 — Open the release read-only in a GIS tool and run isolation integration tests.
- S9-T06 — Close every proposed open item of the slice's reviews before the gate (REV-41).

**Parallel work.** T01 precedes all seat-aware work. T02 and T03 then own disjoint API modules. T04 is withdrawn, so T05 follows T03, after the database roles exist. T06 runs last. These coarse tasks are refined at the slice S8 gate.

**Gate: all statements must be true.**
- Connected as Company B, a database-level test cannot read Company A's brief.
- Each question asked writes one row of the internal question log, and the log starts empty with no seeded history ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12).
- The question log has no screen, and a planted screen that shows it fails; no oversight seat, oversight read function or ministry-only view exists ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 15).
- The release opens read-only in a standard GIS tool.
- A case sample file loaded on one seat cannot be reached from another seat.

**Cut first.** No gate item is cut. A scope change is an owner decision under section 20, and it may not be used to claim this unchanged gate passed. [Decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 15 is such a decision: it changed this gate, replacing the statement on oversight roll-ups with the planted-screen check of the question log.

## 18. slice S10 — Proof and story

**Goal.** Turn the completed capabilities into a traceable guided demonstration and proof surface.

**Visible outcome.** A person can run the attack replay and sealed reveal, inspect the Proof room and Trust centre, complete the guided story, whose scene 7 is the international entrant's headquarters evidence pack, start each of the four cases from the presenter console, use presenter controls and export the one-page bilingual traceable pack of any journey or case.

**Scope.** Replay validation; the complement step of the "Try to break it" scene on `POST /api/proof/scene` (PRV-119), which this plan cites and does not restate; the separate typed-phrase decline; catalogue rejection of one invalid prepared repair, playbook fallback and logging from signed fixture identity; the labelled replay of signed build-time unprotected results; sealed reveal; proof surfaces; gateway lineage line; prepared gateway answer; story record and replay; the guided story's scenes, each designed for the three personas, with scene 7 as the international entrant's headquarters evidence pack, a company journey for the first persona, and no scene naming an audience of a demonstration ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 15); presenter controls, which stay as a feature; Arabic sign-off of every sentence template; and the one-page bilingual briefing pack for the brief of any journey or case.

**Out of scope.** Live typed-decision calls, unreviewed Arabic and any untraceable pack figure.

**Dependencies.** slice S9.

**Tasks.**
- S10-T01 — Build signed attack replay, `POST /api/proof/scene` (PRV-119) for the complement step, the separate typed-phrase decline, catalogue rejection of one invalid prepared repair, playbook fallback logged from signed fixture identity, and the labelled unprotected replay, with start-up revalidation.
- S10-T02 — Build the sealed reveal, Proof room, Trust centre, gateway lineage line and prepared answer.
- S10-T03 — Build the guided story, with scene 7 as the international entrant's headquarters evidence pack (decision 0023 item 15), record and replay, and presenter controls, from which each of the four cases starts.
- S10-T04 — Complete decision 0140 independent expert persona sign-off, recorded as model review, of every sentence template and every other prepared string.
- S10-T05 — Build and audit the one-page bilingual briefing pack for the brief of any journey or case.
- S10-T07 — Remove audience origin marks from proof, story and exports: Proof room, Trust centre, replay, guided scenes, presenter text and bilingual briefing-pack exports; remove visible origin labels, add scripted absence tests with planted violations and verify backend origin/generator metadata and unchanged method honesty (decision 0035). Depends: S9-T07, S10-T01, S10-T02, S10-T03, S10-T05. Runs before S10-T06 and this slice's review follow-up and gate. The slice integration checks rerun after the changes. Changed Arabic strings receive decision 0140 persona sign-off as model review again before the gate.
- S10-T06 — Close every proposed open item of the slice's reviews before the gate (REV-41).

**Parallel work.** T01 owns replay fixtures and the scene-only endpoint; T02 owns proof surfaces; T03 owns story state; T04 owns signed string records; T05 follows the stable fact and string catalogues. T06 runs last. These coarse tasks are refined at the slice S9 gate.

**Gate: all statements must be true.**
- Replay revalidation passes at start-up.
- Every prepared Arabic string is signed off by the independent expert persona as model review (decision 0140).
- Every briefing-pack figure is traceable.
- TST-268, TST-271, TST-272, TST-274, TST-275 and TST-276 meet their absolute thresholds on their declared input sets, with TST-275 also using the slice S5, S8 and S9 attack evidence it names and PRV-137 gating any future rolling release.
- The days 27-30 block repeats in Arabic and English, disconnects the network, loads company inputs and attacks provenance and privacy in that order; no audience origin mark appears, and helper or press counts never become facts.

**Cut first.** No proof, Arabic or traceability assertion is cut. Non-essential story transitions are removed first.

## 19. slice S11 — Hardening and hand-over

**Goal.** Freeze a repeatable, honest demonstration and present the owner with a go or no-go decision.

**Visible outcome.** A person can start the system through the supported commands, follow the runbook, inspect limits and rehearsal evidence, and see the recorded owner decision.

**Scope.** Final preflight, one-command application start, the two no-flag `./eii freeze` runs, the recorded human review required before the first run, `freeze.json`, the application archive and checksum produced by the second run, the append-only export register, the two uniqueness rules and the installed-application allow-list checks for frozen releases (PRV-120), runbook, limits, pilot request, rehearsals, independent review and hand-over.

**Out of scope.** New capabilities, later backlog work and unresolved live-model claims.

**Dependencies.** slice S10.

**Tasks.**
- S11-T01 — Harden preflight, start, stop and both no-flag freeze runs, including the recorded human review required before the first run, the pending and complete `freeze.json` states, application-archive build and offline verification on the second run, and exit code 7 for frozen-bundle install or start refusal.
- S11-T02 — Finalise the runbook, limits page and pilot request.
- S11-T08 — Remove audience origin marks from hand-over surfaces: visible runbook text, rehearsal assets and hand-over exports; remove visible origin labels, add scripted absence tests with planted violations and verify backend origin/generator metadata and unchanged method honesty (decision 0035). Depends: S10-T07, S11-T02. Runs before S11-T03 and this slice's review follow-up and gate.
- S11-T03 — Run three full rehearsals, including database-stopped and offline cases.
- S11-T04 — Complete final evidence, security, design and independent reviews.
- S11-T05 — Record the owner's go or no-go and hand over the frozen bundle.
- S11-T06 — On the first `./eii freeze` run, append the export-register line with `window_key`, `protected_sha256`, `world_seed`, `rules_version_id`, `parameter_set`, `release_id` and `code_version` in that order; enforce one `protected_sha256` per `window_key` and one `window_key` per `world_seed`; then, on the second no-flag run from the containing base-branch commit, build and verify the application archive, write its checksum and mark `freeze.json` complete. For a frozen release, installation and `./eii up` exit 7 unless the descriptor is complete and the installed application's register holds the line (PRV-120).
- S11-T09 — Protected-release freeze and promotion operations split from S3-T28 (decision 0071 items 5 and 6; L-1219): integrate both no-flag freeze runs, export-register line, frozen install/start exit-7 checks and the complete promotion/rollback checklist. Depends: S11-T06, S3-T28; all S11-T01/S11-T06 criteria remain. Full testable criteria and plants: TASKS.md, S11-T09. Under proposed decision 0308 it extends the unfrozen path of S5-T16, on which it then also depends, and does not build it again.
- S11-T07 — Close every proposed open item of the slice's reviews before the gate (REV-41), depending on every other task of slice S11, including S11-T09.

**Parallel work.** T01 and T02 may proceed on disjoint operational and documentation scopes. T06 follows T01 and owns the export register and its continuous-integration check. T09 follows T06 and S3-T28 and integrates protected operations without changing those contracts. T03 follows T01 and T02. T04 reviews the frozen candidate. T05 follows `APPROVED`. T07 runs last. These coarse tasks are refined at the slice S10 gate.

**Gate: all statements must be true.**
- Three rehearsals are complete, including one with PostgreSQL stopped and one offline.
- The freeze carries a recorded human review of the release (role, date, and that the survival report and the signed attack report were read) and passes the export register check.
- Versions are frozen.
- The independent reviewer returns `APPROVED`.
- The owner records go or no-go.
- No voice work is part of this gate or of any earlier one; it starts after the final go-live that follows it (proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part D).

**Cut first.** No gate item is cut. A new feature request is placed in Later rather than entering slice S11.

## 20. Build order, scope changes and the never-cut list

[Decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) replaces the cut order of [decision 0013](decisions/0013-one-deep-journey-before-breadth.md), which this section held, with the build order and the slice gates.
Version 1 is built in this order: the map and data foundation (slices S1 to S3), the flagship location choice in full depth (slices S4 to S6), the other journeys and the three services (slice S7), the four cases and the assistant across every module (slice S8), then the company seats, proof and story, and hardening and hand-over (slices S9 to S11).
Nothing below a slice gate is half-built: every capability that a slice lists is complete at its gate.
If effort or uncertainty calls for less scope, the lead raises it with the owner.
A scope change is an owner decision recorded in a decision record, with its affected tasks, requirements and revised evidence.
It is not a silent skip, partial implementation or waived failing test.

Never cut:

- The Public-only answer.
- The privacy engine and its attack evidence.
- Coverage and backend origin markers (decision 0035 item 3).
- Arabic review.

## 21. Risk register

| Risk | Early signal | Mitigation | Decision owner |
|---|---|---|---|
| New library behaviour differs from remembered APIs. | The slice S0 reference check or slice S1 compile fails. | Read current official documentation, confirm exact and retreat pins in slice S1, record a decision for an alternative. | Lead architecture role |
| Map load misses the frame-rate gate. | The slice S1 native-browser trace is below the target. | Profile layer count and rendering path; preserve the same visible capability and assertion or stop for a decision. | Lead design and architecture role |
| Sandbox cannot enforce its boundary. | Sentinel reads outside the cache or opens a network connection. | Stop the slice; repair enforcement. No fallback is permitted. | Lead security role |
| OI-03 reconciliations block figures. | A lineage remains `open`. | Record the publisher's terms in its own words with the date read and the basis of use and use every visitor-readable source whatever its terms; block the slice S2 gate until OI-03 is reconciled and recorded closed. The restaurant production value is not published and is neither derived nor shown; R1 is closed by that fact in the reconciliation record of task S2-T03. | Lead data role |
| Activity mapping appears automatic. | A release row lacks sign-off under decision 0075. | Reject the row; gateway output only orders review work, and a model signer requires the independent batch audit of decision 0075. | Lead data role |
| Synthetic identifiers or names resemble real ones. | Scanner or collision test reports a hit, a label of a company seat or case collides with a register company's name, or a registration number enters the repository, a log or a model request. | Stop the build, regenerate and retain the failing fixture. | Lead privacy role |
| Privacy closure or attack test fails. | An exhaustive structural check fails, the fuzz regression finds a counterexample or a canary survives controls. | Block slice S5, add the case permanently and repair the engine rather than the test. | Lead privacy role |
| Drawn shapes, monthly periods or the register-company list open a differencing path. | An attack on cross-month differencing, on apportioning to drawn shapes or on linking the register-company list with area figures recovers a predicate with controls on, or a planted case of decision 0022 item 7 passes. | Block slice S5, keep the attack and tighten the release rule, never the attack. | Lead privacy role |
| A Public split by sex or nationality reaches synthetic data. | A schema test finds a sex column, gender outside decision 0037’s employment field and authorised protected dimensions, or a nationality column other than the fields DAT-141 permits, on a worker, residence or company contract or a protected table derived from them, or a Public split joined to a worker, residence or company record, or a tabulated Public split apportioned to a drawn area; whole cells of the published population grid summed over an area are the one exception ([decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) item 22). | Fail the build; Public splits enter only Public tables through their registry entry, and the movement generator's calibration manifest only as SYN-89's cited aggregate anchors summed over the source's own categories (TST-209 passing case); a Public split entering a worker, residence or company generator fails. | Lead privacy role |
| Store results diverge. | Any parity case differs after normalisation. | Block the task; fix SQL, rounding or loading. No fallback is permitted. | Lead backend role |
| A fact lacks a complete source chain. | Release sanad check or Fact chip validation fails. | Refuse the release fact and refuse rendering until lineage is complete. | Lead accuracy role |
| A ranking or fit reads as advice or a forecast. | Review finds a rank without its criteria, weights or rank-stability sentence, or wording that advises action. | Reject the card; show only the output of tested code over visible criteria with its rank-stability sentence (MTH-45). | Lead accuracy role |
| A structured brief escapes the catalogues. | Unknown claim, slot, component or property reaches validation. | Reject once, allow one repair, then use the deterministic template writer. | Lead AI safety role |
| Arabic is not ready. | A prepared string lacks decision 0140 persona sign-off. | Keep the gate closed; OI-09 requires the actual-text review by the independent expert persona, recorded as model review. | Language review role |
| Live model access remains unavailable. | OI-01 stays open or pre-warm fails. | Use template mode and the recorded provider; make no live-quality claim. | Lead AI role |
| Seat isolation is mistaken for authentication. | Copy or review uses identity or tenant language. | Correct the claim and test only signed-cookie query isolation. | Lead security role |
| Parallel agents collide. | Two briefs name the same writable file. | Serialize those tasks before either edits the file. | Lead delivery role |
| Review quality varies across makers. | Verdict lacks evidence or exact fixes. | Reject the verdict and rerun the checklist with a different-maker reviewer. | Lead delivery role |
| An investment source changes its page or its terms. | A parser fails on the fetched page, or the terms read at fetch forbid the use. | On a parser failure, fail the build naming the source and load nothing from it; on changed terms, record the publisher's own words and date read and update document 17, DHA-102, without switching off the source ([decision 0026](decisions/0026-public-sources-used-in-full-locally.md)). | Lead data role |
| A source of decision 0019 changes its page, access or terms, or the traffic provider's rule on storing responses forbids the use made. | A fetcher fails on the fetched page, the terms read at fetch forbid the use, or the provider's terms are read and forbid it. | On a failure, fail the build naming the source and load nothing from it; on changed terms of a visitor-readable source, record the publisher's own words and date read and update document 17, DHA-102, without switching off the source; the provider's responses are stored nowhere ([decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) items 17 and 19). | Lead data role |
| A forecast, estimate or base rate reads as a promise, or is shown without its interval, range or counts, method or source, or is attached to a named business. | Review finds a forecast without its caption counts and backtest error, an estimate without its cases and drivers, a scenario called a forecast, or wording such as a probability or a chance. | Reject the card; show only the sentences of the method card, rendered by application templates with every numeral a Fact chip (rules 21, 23 and 25). | Lead accuracy role |
| The larger scope outruns the plan. | The slice S1 re-estimate or measured throughput shows a slice far beyond its plan. | Re-estimate after slice S1; raise a scope change with the owner as a decision record; never half-build below a gate. | Lead delivery role |

## ENHANCEMENT BACKLOG

[Decision 0070](decisions/0070-the-decision-pack-of-the-value-studies.md), **Enhancement backlog**, records the
owner's decision of 2026-11-20. These are the remaining additions from the value studies. Each is **release:
after go-live**, with its data needs and the AGENTS.md rule numbers it touches below. This creates no new intake,
source, method or export permission. Existing approved tasks, including the two branch/delivery own-data forms,
weather profiles, forecasts and print/export, keep their criteria; the backlog describes additional work only.

Under proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part F items 5 and 6, the planned delivery `R41` holds for the six additions of the table below, the H2 case of S2-T35 (**Work moved by decision 0153**), the landmark citation page (**Work moved by decision 0168**) and OI-206 (**Work carried by decision 0146**). `R41` is a planning reference without a date. A row that holds two pieces of work is split before it gets its number.

| Enhancement | Data needs before implementation | Project rules touched (AGENTS.md) | Release |
|---|---|---|---|
| Real business outcomes | A confirmed, authorised source of actual outcomes, with units, periods, coverage, rights and complete lineage; no invented outcomes or success labels | 3, 5, 7, 8, 11, 12, 16, 19, 24, 25 | release: after go-live |
| General own-records intake beyond the two existing forms | Reviewed schemas and purposes for the additional company-owned records, with identifier rejection, session/seat boundaries, retention and egress contracts; no extension inferred from the branch and delivery forms | 3, 9, 11, 13, 14, 18, 21, 22, 24 | release: after go-live |
| Utility readiness | Dated Public evidence of actual service availability, connection or capacity for the relevant geography, with publisher terms and hashes; existing utility series alone establish no readiness | 3, 5, 7, 8, 16, 19, 24, 25 | release: after go-live |
| Weather | Additional cited Public weather observations and any required spatial/temporal mapping and coverage, separate from already-approved weather profiles; no inferred consumption or business outcome | 3, 5, 7, 16, 19, 24, 25 | release: after go-live |
| Extra forecasts | Eligible, sufficiently long source histories with units, frequency and revisions; tested backtests, intervals, measured errors and method/source lineage for each extra series | 7, 12, 16, 17, 19, 24, 25 | release: after go-live |
| Audit export | An explicit export schema over permitted released facts, method/source chains and review records, with suppression, seat, identifier and secret exclusions; existing print/export is not a general audit dump | 7, 11, 12, 14, 19, 23, 24 | release: after go-live |

### Slow work moved by decision 0085

Under PLN-32 and [decision 0085](decisions/0085-the-slice-s2-gate-wording-under-the-slow-work-rule.md) item 8, the row below is moved here word for word, with its depth, bound and
plants; the value-study table above keeps its words. Nothing is dropped, no earlier gate or task depends on the
row, the trigger is the hand-over go-live of decision 0055, and promotion of anything the run changes follows
[decision 0071](decisions/0071-after-go-live-operations-and-continuous-promotion.md) item 3 in full.

| Moved item | What runs there, unchanged | Open items carried | Owner role | Release |
|---|---|---|---|---|
| S2-T44 criterion 1: "normal and controlled CPU-load phase measurements identify the cause" | The audit's NEEDED text, unchanged in depth, bound and plants: a post-fix phase trace under the same four owned load loops with taskset and the same scene seed, naming the remaining load-sensitive phase (first idle, samples or orbit); a regression under `web/spikes/performance/tests` red for that phase and green after the fix; the three items closed on that evidence only. No time limit, retry, skip, assertion, plant, layer count or committed evidence changes (S2-T44 criterion 5; AGENTS.md rules 12, 36, 37, 39) | OI-319, OI-341, PO-S2-129, each OPEN | Lead delivery role, with S2-T44's builder persona and a reviewer of another maker; handed to the team that takes over after go-live with the record, as decision 0055 item 1 does for its work | release: after go-live |

### S2 work moved by decision 0098

Under [decision 0098](decisions/0098-s2-sources-follow-their-first-field-reader.md) items 3, 7 and 8, each full criterion below remains **pending, with a consumer and a start check**, after final completion of every slice. No task before final go-live was identified reading these results; the receiving seats below own their original plan/build/review and same-depth evidence before use. Each retains the original task's reviewer obligations, tests, plants, bounds and dated reopenings. Existing open items travel by their original identities, not as closed items. No source, credential, spend or external-path permission is added; current default, security, isolation, immutable-archive and source-chain controls still run. The S2-T44 row above and its condition remain authoritative; its full box is repeated here for inventory accounting. The original full text in TASKS.md remains authoritative for all associated evidence paragraphs.

Under proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part F item 4, S2-T41, S2-T48 and 15 of these boxes have an internal recipient only. They are internal checks; none counts as delivered to a visitor, and a later use by a visitor needs its own row.

| Box | Original full criterion, unchanged | Consumer / receiving seat and start check | Open items / evidence |
|---|---|---|---|
| S2-T08#12 | the S2 evidence bundle includes every S2-T30 announcement revision and independently sourced milestone with its archived input, separation from observed investment and exact missing-evidence state; a planted registry-only milestone, overwritten revision or announcement presented as observed investment fails. | after-go-live project-evidence audit seat (with S2-T30#3); after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | Existing S2-T30/S2-T08 source-audit items remain unresolved |
| S2-T27#10 | the snapshot archive is copied to a drive the owner holds, with no network integration, and the copy is checked by hash; this answers the open question below. | after-go-live owner/lead archive-preservation seat; after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | Owner external copy procedure and independent hash check remain pending |
| S2-T30#3 | make every retained row, revision and absence visible to S2-T08's registry completeness and fetch audit with its exact Public status, with a planted registry entry without an archived source and a failed retrieval presented as closure each failing. | after-go-live project-evidence audit seat (with S2-T08#12); after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | Existing S2-T30/S2-T08 source-audit items remain unresolved |
| S2-T32#2 | part D1: answer the Comtrade assembly survivors, with each kill or explanation confirmed by another maker | after-go-live mutation receiving team (decision 0055); after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | Existing survivor/campaign items retain the decision 0055 handoff, module hashes and unfinished follow-up |
| S2-T32#3 | part D2: answer the Gravity, Comtrade fetch, BACI and Atlas survivors on the same terms | after-go-live mutation receiving team (decision 0055); after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | Existing survivor/campaign items retain the decision 0055 handoff, module hashes and unfinished follow-up |
| S2-T32#4 | part C: answer the transport and listing survivors on the same terms | after-go-live mutation receiving team (decision 0055); after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | Existing survivor/campaign items retain the decision 0055 handoff, module hashes and unfinished follow-up |
| S2-T32#5 | part B: answer the checks and kinds survivors on the same terms | after-go-live mutation receiving team (decision 0055); after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | Existing survivor/campaign items retain the decision 0055 handoff, module hashes and unfinished follow-up |
| S2-T32#6 | part R: answer the registry survivors on the same terms | after-go-live mutation receiving team (decision 0055); after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | Existing survivor/campaign items retain the decision 0055 handoff, module hashes and unfinished follow-up |
| S2-T32#7 | part A: answer the fetch/build re-cut survivors on the same terms | after-go-live mutation receiving team (decision 0055); after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | Existing survivor/campaign items retain the decision 0055 handoff, module hashes and unfinished follow-up |
| S2-T32#8 | after go live, record full campaigns on each accepted module hash and each timeout replay alone at normal load, retaining partial campaigns and unresolved survivors in the handoff | after-go-live mutation receiving team (decision 0055); after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | Existing survivor/campaign items retain the decision 0055 handoff, module hashes and unfinished follow-up |
| S2-T32#9 | a confirmed wrong number or refusal is explicitly recorded for the handoff and addressed through its own reviewed fix task, with no claim that deferral fixes it. | after-go-live mutation receiving team (decision 0055); after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | Existing survivor/campaign items retain the decision 0055 handoff, module hashes and unfinished follow-up |
| S2-T41#3 | reviewed, closed OAuth/Process transport runs only in explicit lead-shell mode | after-go-live optional-cache source/security seat; after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | Existing optional-cache task/review items, future-story and allowance evidence remain unresolved |
| S2-T41#4 | Qatar tiles target about 22 km at 10 m, with code-derived edges at most 2500 px and least-cloudy selection, cloud/no-data policy and contributing dates recorded | after-go-live optional-cache source/security seat; after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | Existing optional-cache task/review items, future-story and allowance evidence remain unresolved |
| S2-T41#5 | tested code sizes bulk fetch inside the provider's recorded free allowance | after-go-live optional-cache source/security seat; after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | Existing optional-cache task/review items, future-story and allowance evidence remain unresolved |
| S2-T41#8 | every guard has an offline planted violation, with real red/green exits | after-go-live optional-cache source/security seat; after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | Existing optional-cache task/review items, future-story and allowance evidence remain unresolved |
| S2-T41#9 | default commands, gates and guided story work without the pair or the asset | after-go-live optional-cache source/security seat; after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | Existing optional-cache task/review items, future-story and allowance evidence remain unresolved |
| S2-T41#10 | normal plan/build, two review lenses and train, no running job stopped. (re-opened: train S2-11 records audit; NEEDED: S2-T41#8: Add a planted map-adapter or web read of satellite_cdse_backup or data/public_cache refused by the guard in test_cdse_isolation.py or a web test, record each plant’s own exit 1 rather than a collection error, and tick only after the guards of boxes 3 to 5 and 7 exist.) (re-opened: train S2-11 records audit; NEEDED: S2-T41#9: Test ./eii preflight, plain ./eii build-public and ./eii test with the CDSE pair unset and no satellite_cdse_backup cache, asserting default exits, and keep the gate and guided-story clauses open until the S2 gate has run and the story exists.) (re-opened: train S2-11 records audit; NEEDED: S2-T41#10: Append a PROGRESS row for PR 97 (b4ca3324) with six hosted-check results and the lead’s exact-result ./eii test --seed N exit and counts, record that no running job was stopped, and settle whether a single-task PR meets train or keep the box open until the remaining work merges.) | after-go-live optional-cache source/security seat; after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | Existing optional-cache task/review items, future-story and allowance evidence remain unresolved |
| S2-T44#1 | normal and controlled CPU-load phase measurements identify the cause (moved, unticked and word for word, with the NEEDED text below and with OI-319, OI-341 and PO-S2-129, each still open, to document 14 **ENHANCEMENT BACKLOG**, "Slow work moved by decision 0085", by [decision 0085](decisions/0085-the-slice-s2-gate-wording-under-the-slow-work-rule.md) item 2; release: after go-live; it is not ticked and not closed here) | after-go-live performance-diagnosis seat (conditional decision 0085 item 2); after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | OI-319, OI-341, PO-S2-129 remain OPEN; decision 0085 item 2 condition |
| S2-T48#1 | a command-line web search runs per company by company name and Qatar | after-go-live company-web field-review seat; after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | OI-358 and existing company-web task/review items remain unresolved on their own evidence |
| S2-T48#2 | each fetched page is stored in the public cache with source address, retrieval date and SHA-256 and a provenance receipt | after-go-live company-web field-review seat; after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | OI-358 and existing company-web task/review items remain unresolved on their own evidence |
| S2-T48#3 | extracted fields are company-level only (never a person, job title or salary) | after-go-live company-web field-review seat; after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | OI-358 and existing company-web task/review items remain unresolved on their own evidence |
| S2-T48#4 | a field is kept only when another maker's review accepts it | after-go-live company-web field-review seat; after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | OI-358 and existing company-web task/review items remain unresolved on their own evidence |
| S2-T48#6 | every other guard has its planted test: the search runs on invented search results with no network; a fetched page without its hash or retrieval date is refused; a planted person, job-title and salary field are each refused; a planted field without another maker's review is refused; planted fields of exactly eight and of exactly eleven digits are refused | after-go-live company-web field-review seat; after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | OI-358 and existing company-web task/review items remain unresolved on their own evidence |
| S2-T48#8 | counts are reported in the evidence. | after-go-live company-web field-review seat; after final go-live, confirm original inputs/permissions/review scope and pass the unchanged criterion before using its result | OI-358 and existing company-web task/review items remain unresolved on their own evidence |

### S3-T11 rows moved by decision 0179

Under [decision 0179](decisions/0179-s3-t11-keeps-120-carried-rows-and-names-54-conditional-exceptions.md) items 2 and 3, each row below left the slice S3 gate on 2026-12-23 with its identity, full text and NEEDED wording unchanged in `OPEN_ITEMS.md`, where it stays open. No row is closed, no check, test, plant or bound changes, and no data access, new source or spending is approved. A row returns to S3-T11 at once if its consumer becomes active or a current recheck fails; each is rechecked before activation.

| Moved row | NEEDED, unchanged | Owner | Trigger and closure check | Release |
|---|---|---|---|---|
| OI-343 | a later scoped fix omits the empty address slot, with a planted empty-url failure proving exact single spacing and genuine expected/observed comparisons preserved. This train records the cosmetic defect only; no fix or closure is claimed. | S3-T11; lead 1 accountable | the scoped diagnostic fix with its planted empty-address failure; first post-launch review | release: after go-live |
| OI-380 | Make item 1 identify or incorporate the two-stage extension, and relabel item 8 as unchanged in depth, bound and plants or copy the source text verbatim. Use a reviewed records correction; change no requirement or bound. | S3-T11; lead 1 accountable | a reviewed records correction of decision 0085 items 1 and 8; first post-launch review | release: after go-live |
| OI-381 | Clarify the staged amendment inventory in the background-lane documentation change, distinguishing already-landed gate wording from the deferred command, handoff and pick-up work. OI-370 already owns that implementation; this item adds no new implementation scope. | S3-T11; lead 1 accountable | the staged amendment inventory in the background-lane documentation change; first post-launch review | release: after go-live |
| OI-415 | a source statement of each set's identity (the source's footnote meaning, or a published rename), then a decision record that merges a confirmed set under one key and keeps the others separate with the source's distinction. | S3-T11; lead 1 accountable | a receipted source statement per set, then a decision record per confirmed merge; first post-launch review | release: after go-live |
| PO-S2-23 | the follow-up task of slice S2 looks at the renderer's own thread options. Until then the lead takes a run whose result is a time only while no browser suite is in flight, and replays a timed-out mutant or a time-limit failure seen beside a browser suite after that suite has ended, keeping both results. | S3-T11; lead 1 accountable | the renderer thread-option study; first post-launch review | release: after go-live |
| PO-S2-92 | Consider one shared constant with plants that retain the fixed-read and oversize-chunk contracts. No ceiling or per-source bound is changed by this proposal. | S3-T11; lead 1 accountable | one shared constant with plants that keep both contracts; first post-launch review | release: after go-live |
| OI-390 | not recorded (the entry says so; its CONCERNS line F1 to F3 is the work) | S3-T11; lead 1 accountable | the shared binding fixture and the two docstring corrections; first post-launch review | release: after go-live |
| PO-S2-33-01 | promote it to a public name in `read.py` when that module is next changed. | S3-T11; lead 1 accountable | EARLIER TRIGGER: the next change to `places/read.py` (any open branch that edits it fires this and returns the row); else first post-launch review | release: after go-live |
| AGENCYPARAM signing recovery | an unvowelled signing sentence on an ambiguous form is omitted today with forward_looking. A reviewed reading of each such sentence on the stored page can later release its parameter by a reviewed row. Recovery and other-maker review remain open; no parameter is silently discarded. (the entry's own OPEN recovery line, L-2367 item 3; it has no NEEDED label) | S3-T11; lead 1 accountable | a reviewed reading of each omitted sentence and reviewed recovery rows; first post-launch review | release: after go-live |
| OI-219 | Record the lead’s disposition of the custodian-side routing producer against ARC-88. | S3-T11; lead 1 accountable | the document 02 statement separating build-time candidate areas from API routing, by its own decision record; first post-launch review | release: after go-live |
| PO-S2-102 | Preserve the narrowed diagnostic contract in the record; decide whether a separately scoped change should distinguish causes. Do not claim lost refusal enforcement or silently restore old reason words while drafting the ledger. | S3-T11; lead 1 accountable | the contract wording, and a separately scoped choice on cause discrimination; first post-launch review | release: after go-live |
| OI-372 | a documents-only change, reviewed by a maker other than its writer: - write "decision 0060 items 1, 2, 3 and 4" in decision 0086, and "items 1 to 4 amended" in the index row; - add a pointer from S2-T34 to decision 0086. | S3-T11; lead 1 accountable | the documents-only correction read by another maker; first post-launch review | release: after go-live |
| OI-376 | In a later reviewed change, name test_production_shape_loads_no_checkout_module_outside_the_bound_set in the reason, and delete the remainder parenthetical or state that the set is empty. Do not weaken either test or claim a new approval here. | S3-T11; lead 1 accountable | the wording of the test reason and of decision 0081 item 4; first post-launch review | release: after go-live |
| PO-S2-99 | Record these status semantics and decide whether additional hardening is useful; any change needs isolated plants. Do not turn legitimate alias-file absence into a failing check or leak source values/parser diagnostics into the log. | S3-T11; lead 1 accountable | the recorded status semantics and the choice on hardening; first post-launch review | release: after go-live |
| PO-S2-P39-02 | the lead's disposition — either measure the r16 reuse count or record that it stays unmeasured. | S3-T11; lead 1 accountable | measure the r16 reuse count or keep it recorded as unmeasured; first post-launch review | release: after go-live |

Rows due before a named consumer (background tasks):

| Moved row | NEEDED, unchanged | Owner | Due before (consumer or earlier trigger) and closure check | Condition kept |
|---|---|---|---|---|
| OI-98 | For each series of the closed list of card C30 for which the public data pack holds no source table, the Public source (publisher, dataset or page, licence, retrieval date), or the owner's decision to leave the series out. | S3-T11; lead 1 accountable | before S6-T14 uses any affected C30 series; recheck before activation | Before any affected C30 series is used. Missing series remain unavailable. No source or number exemption. |
| OI-310 | S2-T20 records its measured error beside those of the other height sources; its place in the order is then put to the owner, and a change of the order takes its own decision record (AGENTS.md rule 46). | S3-T11; lead 1 accountable | before any GBA height is drawn; the owner decides any change of the order by its own decision record | Before any GBA height is used. Keep the present height order and credit checks. Owner decides any change. |
| OI-345 | propose and independently review durable failure evidence through the existing bounded, hash-pinned cache and receipt seam, with an invented merge-failure plant proving fetched-page evidence survives refusal. A failed build must remain failed and its pages must not masquerade as a verified release. No implementation, resume behavior or successful recovery is claimed by this train. | S3-T11; lead 1 accountable | before the next `--tenders-only` acquisition; recheck before activation | Before next tender acquisition. Continue to reject failed merges. No failed page enters a release. |
| OI-395 | reconcile the wording of box 2 in the S6 records. | S3-T11; lead 1 accountable | before S6-T13 starts; correct its box 2 wording in the S6 records | Before S6-T13. Retain simulated-times requirement and correct that later task. |
| OI-403 | pass `lineterminator="\n"` to the writer. | S3-T11; lead 1 accountable | before the next `--busyness-confirm` (C37 delivery, OI-495) | Before the next named venue confirmation. C37 remains absent in S3 under D0169. Preserve current keyless and absence tests. |
| OI-404 | validate the digest format before the handoff comparison and exit 2 on a malformed digest. | S3-T11; lead 1 accountable | before the next `--busyness-confirm` (C37 delivery, OI-495) | Before next named venue confirmation. Preserve malformed-input refusal and keyless verification under D0169. |
| PO-S2-143 | give the scanner its own task and another-maker review; anchor the alternative to its witness and preserve every existing refusal, with a deciding cost/regression plant. No scanner change or performance guarantee is made here. | S3-T11; lead 1 accountable | before the company-web field review starts | Before company-web field review. No activation or scanner relaxation. Preserve every refusal. |
| OI-402 | scope the alias check to the path and its ancestors inside the cache; give that `ValueError` the same closed handling, so that a mid-run alias degrades to an unproven fingerprint. | S3-T11; lead 1 accountable | before the next venue bootstrap or an affected resume (C37 delivery, OI-495) | Before next venue bootstrap or affected resume. Require the current keyless path to fail closed with no unverified reuse. |
| OI-379 | The lead records that round outcome. If it settles the criterion, apply the decision own reversal condition and tick only on its proof; otherwise retain the moved/open status. No new measurement round is requested. | S3-T11; lead 1 accountable | before the next S2-T44 measurement decision | Before the next S2-T44 measurement decision. Preserve open status and all reversal criteria. Verify no first-live dependency. |
| OI-474 | a background round after the S2-T26 box 3 entry merges adds `vararg` and `kwarg` to the guard with red-first cases and their `deadline=None` controls, and fixes N1 and N2 in an appended correction, read by a maker other than the builder's. NEEDED BY: 2026-12-05 12:00 Qatar. | S3-T11; lead 1 accountable | before the next change to the fixture guard | Before next change to the fixture guard. Extra varargs coverage and notes only. A demonstrated current bypass keeps this here. |

### S3-T11 rows moved by decision 0201

Under [decision 0201](decisions/0201-three-more-carried-rows-leave-s3-t11-for-after-go-live.md), each row below left the slice S3 gate on 2026-12-23 with its identity, full text and NEEDED wording unchanged in `OPEN_ITEMS.md`, where it stays open. No row is closed. A row returns to S3-T11 at once if its later use becomes active before the slice S3 gate or a present check fails; the assembly of the next release does not return the third row (decision 0201 item 3).

| Moved row | NEEDED, unchanged | Owner | Due before |
|---|---|---|---|
| OI-340 | retain host, cipher and interpreter evidence; when the host offers a forward-secret suite, assess removal in a separately reviewed change with refusal plants. Never broaden cipher lists or disable verification to close this item. | S3-T11; lead 1 accountable | the next tender acquisition |
| PO-S2-32-01 | a closed-set check on `basis` at load, with a planted violation, when the file is next regenerated. | S3-T11; lead 1 accountable | the use of the next regenerated district crosswalk (OI-412) |
| S2-T06 refusal observability / S2-P56 / S2-RDP | verifies real retained refusal reasons, place/building rows and final_audit stored values (the row of docs/gate/S2-R6DISP-round8.md) | S3-T11; lead 1 accountable | The assembly of the next release keeps its whole build log, with its REFUSED lines by stage and reason. The row is then closed from that log by one read. This run does not return the row to S3-T11 |

### Work moved by decision 0153

Under PLN-32 and [decision 0153](decisions/0153-s2-t35-case-h2-moved-after-go-live.md) item 5, on the owner's own words of 2026-12-04, the row below is moved here word for word, with its depth, bound and plants; the tables above keep their words. Nothing is dropped. The case stays in the inventory of `custodian/data_tests/` and keeps failing in the lead's shell as `H2:awaiting_expectation`, never as a pass, skip or xfail. No earlier gate or task depends on the row, the trigger is the hand-over go-live of decision 0055, and promotion of anything the run changes follows [decision 0071](decisions/0071-after-go-live-operations-and-continuous-promotion.md) item 3 in full.

| Moved item | What runs there, unchanged | Open items carried | Owner role | Release |
|---|---|---|---|---|
| The H2 case of S2-T35's first box: "each expected value or numeric finding of a source without an open licence that no committed test pins (the findings of PUB-71 among them; OI-195, OI-276) is checked by a test under `custodian/data_tests/` that reads the uncommitted public cache", for case `H2` of `custodian/data_tests/restricted_cases.py` (source `accident`, recipe `h2_hour_counts`, origin S2-T22 finding F2) | The five elements are confirmed from an authorised receipt or an owner-authorised recipe: the period, the hour predicate, the denominator, the weighting and the binding of the selected partition to the assembled snapshot. They are implemented with invented-input tests and a planted wrong expected value that fails. The case then runs in the lead's shell only (AGENTS.md rule 44), with the expected value kept in the uncommitted cache and no value committed (AGENTS.md rules 13 and 14). Until then it fails as `H2:awaiting_expectation`, never as a pass, skip or xfail. The question of L-3632 item 6 (the hour predicate against the document 05 section 16 note) is answered before the recipe is built. No committed regression test, assertion or bound changes (S2-T35's last box; AGENTS.md rules 12, 36, 37 and 39) | OI-464, OPEN | Lead delivery role for the lead's data tests, with S2-T35's personas and a reviewer from another maker. It is handed over with this record to the team that takes over after go-live, as decision 0055 item 1 does for its work | release: after go-live |

### Work moved by decision 0168

Under [decision 0168](decisions/0168-one-landmark-citation-snapshot-moved-after-go-live.md)
items 3 and 5, this one absent citation snapshot is an after-go-live enhancement
provided every other criterion passes. No box or gate is ticked; S2-T20 and C-20
remain unclaimed, and a height later found to depend on the page is not authorised.

| Moved item | What runs there, unchanged | Open items carried | Owner role | Release |
|---|---|---|---|---|
| Refetch the one registered citation page `landmark_nabk_mast_climber_rental_qatar`, recorded unavailable on HTTP 500, 502 or 504, or the observed class `unreachable`, with NO_DATA | A fresh bounded refetch passes with a verified hash, the licence basis and the normal receipt; then remove the deferral path for this key. No older snapshot receives fresh credit and no height or fact comes from the unavailable page | OI-494, OPEN | Lead delivery role with an independent reviewer of another maker; handed to the team taking over after go-live | release: after go-live |

### Work moved by decision 0169

The named-venue relative-busyness card C37 is delivered with S3-T14 after
go-live. Its S2-T16 keyed acquisition and scheduled refresh remain unticked
and owed, with their reviewed receipts, original cap, source checks, tests
and independent review. The first live state shows no C37 card, BestTime
figure or placeholder number. C36 and C38 keep their existing criteria and
timing. Close OI-495 only after the dated C37 delivery check in decision 0169.

Under [decision 0183](decisions/0183-c37-clauses-of-s3-t14-box-7-and-s3-t10-box-5-move-with-decision-0169.md) item 1, the C37 clause of S3-T14 box 7 (`venue_busyness`) and the C37 clause of S3-T10 box 5 (“relative busyness”) join this delivery word for word, unticked. Both close with OI-495 only on the proof required by decision 0169 item 4 and decision 0183 item 4.

### Work moved by decision 0182

Under PLN-32 and [decision 0182](decisions/0182-s3-t12-box-10-official-boundaries-absent-for-s3.md) items 3 and 4, the S3-T12 delivery lead carries the following obligation from 2026-12-15. Record a dated follow-up at the first post-launch review and the delivery date when verified. No box or gate is ticked.

| Moved item | What runs there, unchanged | Open items carried | Owner role | Release |
|---|---|---|---|---|
| S3-T12 box 10, “and the official district and zone boundaries” | Verify the official district and zone data, source and licence, geography, retrieval date and hash. Prove the path from release through API to map, display and attribution in both languages, passing tests and independent review. | PO-S3-T12-B10, OPEN | The S3-T12 delivery lead, with an independent reviewer of another maker | release: after go-live |

### Work moved by decision 0216

Under PLN-32 and [decision 0216](decisions/0216-two-gate-clauses-the-next-public-release-cannot-show.md), the two gate clauses below stay open here from 2026-12-23. No box or gate is ticked. Each returns with the first release that holds its table.

| Moved item | What runs there, unchanged | Open items carried | Owner role | Release |
|---|---|---|---|---|
| Slice S3 gate, "population by age and sex over an area" | The release path writes and checks its tables without holding all of them in memory, inside the memory bound in force. `pub_pop_agesex_grid` and `pub_trade_ext` then leave the producer's `_DEFERRED` list, and the card for a drawn area is proved on the real grid in both languages. | OI-538 | S3-T14 delivery lead for the card and S3-T02 delivery lead for the release path; lead 1 accountable | The first release that holds the grid table |
| Slice S3 gate, "the financial centre's firms are counted per tower, with district-level firms never drawn as building points" | S3-T17 box 1 with the owner's decision on record 0188, a reviewed producer phase for the staged register, and the count lineage of OI-513. The counts, the district rule and the company list are then proved on that release in both languages. | OI-539, OI-513 | S3-T17 delivery lead; lead 1 accountable; the owner for decision 0188 | The first release that holds the register |

### S3-T11 rows moved by decision 0217

Under PLN-32 and [decision 0217](decisions/0217-the-open-rows-and-boxes-of-slice-s3-and-where-each-one-goes.md) items 3 and 4, the 186 open rows of its tables A, B and C stay open here from 2026-12-23. No row is closed and no box is ticked by the move. Table D of the record names the place of the 56 open boxes of slice S3, whose words stay in TASKS.md. Under proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part F item 5, the row below stays as a reference: each of the 186 rows is an obligation of its own in the release-coverage register, with its own consumer and trigger.

| Moved item | What runs there, unchanged | Open items carried | Owner role | Release |
|---|---|---|---|---|
| S3-T11, the open rows outside the five stops of the go-live | The NEEDED line of each row in `OPEN_ITEMS.md` | The rows of tables A, B and C of decision 0217 | Lead 1; the owner where the table says so | The later use named for each row; else the first review after the go-live |

### S3-T11 rows placed by decision 0231

Under PLN-32 and [decision 0231](decisions/0231-the-rows-that-decision-0217-did-not-name-and-two-carries-of-slice-s2.md) items 2 to 4, the rows below stay open here from 2026-12-24. No row is closed and no box is ticked by the move. Under proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part F item 5, the first row stays as a reference: each of its 20 rows is an obligation of its own, with its own consumer and trigger. The two rows that held two pieces of work are split; the new rows stand last, and no words of the work are dropped.

| Moved item | What runs there, unchanged | Open items carried | Owner role | Release |
|---|---|---|---|---|
| S3-T11, the rows that decision 0217 did not name | The NEEDED line of each row in `OPEN_ITEMS.md` | The 20 rows of item 2 of decision 0231 | Lead 1 | The later use named for each row |
| S2-T04 box 1, whose words stay in TASKS.md | The review of the codes that the box names, and the final rows of the allow-list | none here; OI-203 stands on the row of box 2, where it closes | Lead 1; the named signer of the spine | Before S6-T38 starts |
| S2-T29 box 11, whose words stay in TASKS.md | The `accident` row of S2-T28, with the receipts and the refusals of its source | none | Lead 1 | Before S3-T12 box 11 starts, in the first release that holds the dated accident table |
| S2-T04 box 2, whose words stay in TASKS.md | The sign-off of the activity spine, its audit with zero errors and the one full refetch | OI-203, PO-S2-52 | Lead 1; the named signer of the spine | Before S6-T38 starts |
| The live-read part of S2-T28 box 22, whose words stay in TASKS.md | The lead's bounded live read of the accident source | none | Lead 1 | Before S3-T12 box 11 starts, in the first release that holds the dated accident table |

### Work carried by decision 0146

Under PLN-32, as [decision 0146](decisions/0146-slice-s2-open-items-carried-to-their-first-consumer.md) amends it for slice S2, and under that record's item 2 and **Carry table**, accepted by the owner on 2026-12-01, the open item below, which no slice needs, is carried here word for word from its `OPEN_ITEMS.md` entry; the tables above keep their words. Nothing is dropped. The item is not closed here: it keeps its owner role, its evidence and the proof it asks for, and its `OPEN_ITEMS.md` entry keeps its full text and its dated carry line.

| Carried item | What runs there, unchanged | Open items carried | Owner role | Release |
|---|---|---|---|---|
| OI-206, "The qualification that a keyed run of the spine triage needs": "The lead's decision, before any keyed run of `scripts/spine_triage.py`, whether the present qualification of the gateway covers the rubric, the language and the route that the triage of the activity spine would use, or which requalification is run first." Needed by: "the first keyed run of `scripts/spine_triage.py`; not needed by any gate, which all run with provider `none` (rule 27)." | The item's default, unchanged: "no keyed run of the triage tool; the queue is ordered with provider `none` or with recorded answers. A keyed run follows only after the lead records, with its evidence, a qualification for exactly this rubric, language and route, inside the token allowance of the owner's recorded answer to OI-18 and from the lead's own shell." | OI-206, OPEN | The lead | release: after final go-live |

### Voice work moved by decision 0308

Under PLN-32 and proposed [decision 0308](decisions/0308-release-coverage-and-the-first-area-views-in-slice-five.md) part D, all voice work is one enhancement, the **voice enhancement**. It starts after the final go-live of slice S11: the promotion to the live address that follows the slice S11 gate and the owner's go of S11-T05. No voice job and no preparation for one starts before that. No box is ticked and nothing is dropped. Its first target stays planned delivery `R35`. Its present destination is `R42`, a planning reference without a date, which reserves nothing and approves nothing.

S8-T10 is the task of the enhancement. Its nine acceptance boxes, its box of decision 0044, its scope and its requirements stay word for word in TASKS.md. The words below are moved here from other places, word for word. They are delivered with S8-T10 and are proved there.

| No. | From | Words moved |
|---|---|---|
| 1 | S8-T01, amendment of decision 0023 | "a confirmed voice transcript routes exactly as typed text (AI-128)" |
| 2 | S8-T11, goal and scope | "voice speech", with every box of S8-T11 applied to it |
| 3 | S8-T16, box 4 | "optional S8-T10 speech"; "transcript confirmation, template-only speech and operation with speech models absent remain" |
| 4 | S8-T16, box 6, plants | "unconfirmed voice transcript, non-template speech, required speech model" |
| 5 | Slice S8 gate | "a question asked aloud runs only after its transcript is confirmed, the voice speaks only template-writer text, no audio leaves the machine, and every gate passes with the speech models absent" |
| 6 | S10-T03, amendment of decision 0045 | "with voice", in "the bilingual evidence challenge with voice" |
| 7 | S3-T19, goal and scope | "speech text", proved on real speech text; the standing check and its plants stay in slice S3 |
| 8 | S3-T21, amendment of decision 0044 | "speech parity by S8-T10", the run of the parity contract; the contract and its tests stay in slice S3 |
| 9 | TST-274, slice S10 gate (its row in document 12 keeps its words) | "Qatari-dialect speech follows the approved template path"; "inspect speech routes"; the planted "cloud speech route"; "Qatari-dialect speech cases" |

Typed Qatari Arabic, screen readers, the parity of written Arabic and English, the licence checks and the present checks of origin words are not voice work. They keep their place and their time.

## 22. Later backlog

Later work starts only after slice S11 and stays in this order.

| Item | Later capability | Entry condition |
|---|---|---|
| L5 | Optional Neo4j loader with the same query templates. | slice S11 passes; OI-12 is reopened only if a lawful relationship feed needs paths deeper than four steps. |
| L6 | Tool server over the same governed tools. | L5 passes; its transport threat model and no-new-capability test are approved. |
| L7 | Sovereign-mode local or in-region model trial. | L6 passes; the same evaluation set, approved hosting route and data agreement exist. |
| L9 | Product-space context on the imports card: moved into version 1 by decision 0040 item 7. | S7-T22 with S7-T11; source-confirmation and measured-spike gates, Public method and wording review; no recommendation claims. L5/L6/L7 order unchanged. |

[Decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) moved the other Later items into version 1 (PLN-24). Their former entry conditions no longer apply; the gate of the slice that builds each one replaces them.

| Former item | Capability in version 1 | Slice and tasks |
|---|---|---|
| L1 | Best-location ranking with visible weights, rank stability and a Public-only mode | slice S6: S6-T11 |
| L2 | Reachable access, a travel-time catchment score by hour of day | slices S5 and S6: S5-T14, S6-T13 |
| L3 | Imports against local production, Public only | slice S7: S7-T11 |
| L4 | What changed and wage trends, as monthly periods inside the one protected window; the window rules of [AGENTS.md](../AGENTS.md) rule 12 are unchanged | slices S4 to S6: S4-T03, S5-T10, S6-T09 |
| L8 | The four cases (industrial services, technology prospects, second depot, weak branch) with their sample files | slice S8: S8-T08, S8-T09 |
| L10 | Similar-areas search with three area types | slice S6: S6-T12 |

The defences that a deployment on real records needs beyond monthly periods inside one window (release cadence, rolling windows, query auditing) are listed in [17_DEPLOYMENT_HARDENING.md](17_DEPLOYMENT_HARDENING.md).

## 23. Open items during a run

The lead does not pause the build merely because an owner choice remains open.
For OI-01 to OI-18, the task uses the master design's stated default and records the open item in its evidence.
For OI-35, the default exported parameter set is A unless the owner or a data owner overrules it before the slice S1 gate (PRV-120).
The lead may make a reversible implementation choice that preserves the default, but may not invent an endorsement, licence, threshold or permission.
If new evidence resolves an item, the lead records the source and updates only a task whose file scope includes the affected document or code.
If an item has no safe default, the task is split at that boundary and unrelated work continues.
Only the owner can close an item that the master design reserves to the owner.
[Decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) item 12 settles OI-07: named synthetic firms, then required to be marked Synthetic and never placed at a real address (that audience-mark requirement is withdrawn by decision 0035 items 1 and 6), may appear in prospect, partner and supplier lists. The default "exclude a prospect list" no longer applies, and the lead records the closure in [OPEN_ITEMS.md](../OPEN_ITEMS.md). [Decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) retires the named synthetic firms: prospect, partner and supplier lists show register companies with their card fields and employee counts.
The open points of decisions 0016, 0017 and 0019 are settled at the gates that PLN-25 names; until then a task uses the decisions' stated defaults, so no tender is shown without a confirmed visitor-readable public source, and a series without a recorded Public source table is not forecast. Terms never withhold tenders.

## Open questions and assumptions

- ASSUMPTION: the agent-hour ranges in section 7 are planning placeholders derived from task size, not measured throughput; slice S1 replaces them with evidence.
- ASSUMPTION: one builder owns each task branch even when a maker uses internal subagents; this preserves one accountable writer and one independent reviewer.
- ASSUMPTION: repository settings in S0-T14 are an operational task with no repository file edits; the lead records the command results as evidence under OI-13.
- ASSUMPTION: a slice's coarse tasks from slice S4 onward may be split only at the preceding gate, with new task IDs appended and no acceptance criterion weakened.
- OI-01: use the template writer and recorded provider throughout the build; live model use begins only at go-live by owner decision.
- OI-02: make no date-driven freeze and publish no calendar schedule.
- OI-03: block the conflicting restaurant and wage figures until slice S2 reconciles them and records the item closed as part of its gate; the site estimate and the revenue range of the user's outlet wait for it too.
- OI-04: closed for version 1 ([decision 0017](decisions/0017-public-data-additions-and-public-splits.md) item 10, as history); the census map layers follow PUB-12 like every visitor-readable source under [decision 0026](decisions/0026-public-sources-used-in-full-locally.md), each figure with its source and retrieval date, and are never committed.
- OI-05: use the working title Economic & Investment Intelligence (EII).
- OI-06: use neutral record-type source labels.
- OI-07: settled by [decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md) item 12: named synthetic firms, then marked Synthetic (that audience-mark requirement is withdrawn by decision 0035 items 1 and 6), may be prospects, partners and suppliers; the lead records the closure in OPEN_ITEMS.md. [Decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) retires them: prospects, partners and suppliers are register companies.
- OI-08: narrowed by [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md): under item 12 the ledger starts empty and holds only questions asked, so there is no seeded history to mark; under item 15 it stays only as the internal question log with no screen, and the oversight screen leaves version 1, so no row is shown (S9-T03; S9-T04 is withdrawn). It stays open for one use: the distinct-organisation minimum of a roll-up of the question log made for the evaluation (PRV-66).
- OI-09: decision 0140 chooses independent expert persona formal sign-off as model review; actual-text review remains due, and a native editor is optional after final go-live.
- OI-10: preflight selects the available database path; CI uses a service container.
- OI-11: present privacy thresholds as proposals.
- OI-12: keep Neo4j deferred to L5.
- OI-13: enable repository secret scanning, push protection and branch protection under standing permission.
- OI-14: no run-time typed-decision use until an approved route exists.
- OI-15: the owner or native reviewer labels a fresh qualification set before an external claim.
- OI-16: every activity code is reviewed individually by the owner's delegate by default.
- OI-17: show only the activity-spine lineage line, not a measurement panel.
- OI-18: apply the stated total token cap; no agent may purchase, upgrade or renew.
- OI-35: export parameter set A unless the owner or a data owner overrules it before the slice S1 gate.
- OI-36: state that layout signals are outside the acceptance model and resolve the objection before any real-data pilot.
- OI-37: do not start slice S5 until the different-maker review of the lead's last ten privacy corrections is recorded.
- ASSUMPTION: the slice numbers of the earlier plan are kept so that slice references across the pack and in the decision records stay valid; slices S6 and S7 change content, and no task ID is reused.
- ASSUMPTION: the four cases are built in slice S8, after the journeys they draw on and beside the assistant whose gallery starts them; their sample files stay inside the session that loaded them, and slice S9 binds them to the seat.
- ASSUMPTION: a requirement added for decision 0016 or 0017 that has no ID yet is cited in TASKS.md by its document and section; the lead replaces the reference with the ID before the task becomes active (PLN-26).
- ASSUMPTION: the effort figures of section 7 for slices that decision 0016 grew are kept only as a record; slice S1 measures throughput and the lead sets new figures (PLN-15).
- ASSUMPTION ([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md)): the monthly periods are the months of the synthetic reference period (24 months, SYN-12); the number shown first is fixed at the slice S1 gate (S1-T09).
- ASSUMPTION ([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md)): the three event days are simulated day types (National Day, a day in Ramadan, a major match at a stadium), each with its own hour-by-hour profile, generated in slice S4 (S4-T04).
- OPEN ([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md)): the public source of tenders is confirmed at slice S2 (S2-T13); without one, tenders are not shown. Amended by [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item A10: public tenders by buying entity and category are collected, fetched and registered by S2-T19 and shown in full, with terms read and recorded, never as a condition of fetching or showing; any permission or licence needed for real use is listed in document 17, DHA-102 ([decision 0026](decisions/0026-public-sources-used-in-full-locally.md)).
- OPEN ([decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md)): the apportioning weight for drawn shapes (area, or a visitor-readable public population grid with its terms recorded) is fixed in document 07 and confirmed at slice S2 (S2-T13).
- OPEN ([decision 0017](decisions/0017-public-data-additions-and-public-splits.md)): the page structure of the FDI projects dashboard and of the agency's pages is confirmed at slice S2 (S2-T12), against synthetic test pages of the same shape.
- ASSUMPTION ([decision 0017](decisions/0017-public-data-additions-and-public-splits.md)): the incentive packages are optional scenario inputs of the break-even calculator, tagged "your inputs" with their source page; they never change a Public figure (S7-T01).
- ASSUMPTION ([decision 0018](decisions/0018-priorities-and-amendments-to-decision-0015.md)): at each plan's one refresh, above all S0-T06, S0-T07, S0-T11, S0-T12 and S0-T14, hardening beyond a task's acceptance criterion moves out of the plan into [17_DEPLOYMENT_HARDENING.md](17_DEPLOYMENT_HARDENING.md) with the review, plan or document that raised it, and is not built now.
- ASSUMPTION ([decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md)): the files of the places copy of item 21 that cover Qatar are found through the dataset's own metadata file, which the fetcher's task confirms (S2-T15).
- OI-96: closed by decision 0064 item 14: each refresh selects the newest dated release of the places copy from its root listing without an account; runtime registry evidence records the actual date, every earlier dated snapshot is retained, and where a place of the copy disagrees with OpenStreetMap or Overture, which are current, the newer source wins.
- OPEN ([decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md)): a Public source that links a licence cancellation to its issue; until one exists, the survival base rate of card C31 returns `NO_DATA` with `no_denominator` (OI-97).
- OPEN ([decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md)): the Public source of each series of card C30 for which the public data pack holds no table is recorded at slice S2 (S2-T17); until then that series is listed as open and is not forecast.
- ASSUMPTION ([decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md)): the candidate models, the error measure, the backtest minimum, the interval width and the percentiles of the site estimate are fixed in document 07 and confirmed at the slices that build them (S6-T14, S6-T17); several listed series are short, and their forecasts return `NO_DATA` until the minimum is met.
- ASSUMPTION ([decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md)): the anchors of decision 0017 item 4 keep their roles, and the health-centre series stays the annual cross-check (S4-T07); the pooled relative busyness adds one anchor (S4-T09).
- ASSUMPTION ([decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md)): the traffic provider's rule on storing responses is not verified; nothing is stored, no response is committed, and no gate needs the provider (S6-T19).
- ASSUMPTION ([decision 0018](decisions/0018-priorities-and-amendments-to-decision-0015.md)): the break pass of a build brief is bounded by the owner's note of 2026-11-12: only the test files that cover the broken code run after each break, about 15 minutes in all, then one full run.
- ASSUMPTION ([decision 0018](decisions/0018-priorities-and-amendments-to-decision-0015.md)): the main model key (OI-01) is supplied for go-live and is not used during the build; no model, research or review service is called through any of the API keys in the uncommitted `.env` file that decision 0018 item 12 names, and the assistant stays in template mode (BRF-23). Decision 0014 and OI-18 govern the key of the typed-decision gateway unchanged. `TOMTOM_API_KEY` and `EARTHDATA_API_KEY` lie outside that set and may be used by the build within their free allowances ([decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md) item 16); neither is printed, logged, committed or put into a work tree, a brief or a sandbox. Under proposed decision 0066, `CDSE_CLIENT_ID` and `CDSE_CLIENT_SECRET` are tooling-only, environment-only, never disclosed or passed to product, generators, release or sandbox; defaults, tests, gates and the guided story need neither value nor cache. Only the lead-shell `./eii build-public --cdse-backup` form selects the optional unread backup; ordinary build-public never selects it. Provider hosts, request contracts, publisher and quota remain pending verification; no unverified host is admitted. The narrow unread CDSE public-cache exception changes no other provider storage rule.
- CLOSED by [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item 12 (was OPEN under decision 0022): the synthetic openings and closures by month of S4-T02, S7-T10 and journey D6 do not stay; the register's own dates and its monthly snapshots replace them ([05_SYNTHETIC_WORLD_AND_SIMULATION.md](05_SYNTHETIC_WORLD_AND_SIMULATION.md) Q12).
- OPEN (decision 0022): how the register file and the aggregate calibration tables of the owner's notes (decision 0036) enter the slice S4 sandbox, and how S4-T02 and S4-T03 are refined to the decision at the slice S3 gate ([05_SYNTHETIC_WORLD_AND_SIMULATION.md](05_SYNTHETIC_WORLD_AND_SIMULATION.md) Q11). Decided for the calibration set by [decision 0241](decisions/0241-what-the-world-build-may-read-of-the-owners-calibration-set.md). The register enters as the checked bundle of [decision 0240](decisions/0240-the-companies-of-the-invented-world.md) item 1.
- CLOSED by register-company task re-plan (OI-162, 2026-11-20): slice S2, task S2-T49 builds the Public tables `pub_register_company` and `pub_register_snapshot` from `EII_REGISTER_FILE`, `EII_FC_REGISTER_FILE` and the monthly snapshots beside those files (ARC-131, DAT-164, TST-196), with invented stand-in fixtures only in tests and no register fetcher in the repository ([decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) item 1). Slice S3, task S3-T12 builds the company card and the map's establishment points (`company_points`, FE-103 and FE-115) beside the real business points of S2-T06; S3-T17 covers only the financial centre's firms by tower, its lists and their company cards ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) item A6).
- OPEN (decision 0022): whether the licensed-versus-operating strip of slice S6 stays now that the outlet count comes from the register ([01_PROJECT_BRIEF.md](01_PROJECT_BRIEF.md) BRF-09).
- OPEN ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md)): the look's mode-switch task S3-T15, which item A7 names, is not in TASKS.md; until it enters, S3-T16 carries the map-mode switch and the modes of item A7, satellite and photorealistic 3D.
- OPEN ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md)): whether the road traffic of card C25 is part of the movement source (OI-133); the place-scoped exception of the documentation check for the imagery provider, built by task S1-T14 (OI-132; the owner's attribution note is received, ruling L-151); the age bands against the operator's format when its data arrives (OI-148, not an owner question); the gaps of the decision question bank, settled by the owner's word (OI-135 by decision 0046; OI-136 to OI-139 by [decision 0064](decisions/0064-the-narrowing-rows-decided.md) item 12); whether a commute line from a whole home municipality to the site's snapped catchment meets the district-pair case (OI-147); and who keeps the register snapshot each month beside each register file (items 12 and 13).
- CLOSED by [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md) on 2026-11-14: the attributes of the movement records carry age band, gender and nationality group as movement splits (item 16; OI-134 superseded); qualified people per competing job within reach is computed from the two released tables (item A1; OI-140 answered).
- OPEN ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md)): the recovery tracker and the Qatarization planner that item 15 keeps for companies have no passage in the pack yet; their tasks are S7-T26 (the planner) and S7-T27 (the tracker, its passage first from the owner's description; OI-144) ([decision 0064](decisions/0064-the-narrowing-rows-decided.md) item 44), and the journey of each is recorded when it enters, and the planner, a company tool of journey D5, follows the cases of item A1.
- ASSUMPTION ([decision 0023](decisions/0023-ten-additions-and-the-data-rule.md)): new libraries and models (PySAL `spopt`, SALib, flowmap.gl, Jais-ASR, VoxCPM2, the two height sources) are pinned at the start of the task that uses them, after their current documentation and licence are read (rule 42); a licence stated in the decision is checked again then. PySAL `access` is not used; the talent ratio is MTH-122 in `eii_core.calc`.

## Sources

- Internal design authority and post-review lead rulings, dated 2026-11-11.
- Owner decisions of 2026-11-12, recorded in [decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md), [decision 0017](decisions/0017-public-data-additions-and-public-splits.md) and [decision 0019](decisions/0019-forecasts-estimates-scenarios-and-self-serve-sources.md).
- The owner's decisions of 2026-11-13, recorded in [decision 0022](decisions/0022-real-register-companies-with-a-synthetic-world.md) and [decision 0023](decisions/0023-ten-additions-and-the-data-rule.md), and the lead's ruling L-160 of 2026-11-14, recorded in decision 0023.
- Product and architecture: [01](01_PROJECT_BRIEF.md), [02](02_ARCHITECTURE.md), [03](03_DATA_CONTRACTS.md), [04](04_PUBLIC_DATA_PACK.md) and [05](05_SYNTHETIC_WORLD_AND_SIMULATION.md).
- Rules and build design: [06](06_PRIVACY_AND_DISCLOSURE_CONTROL.md), [07](07_ECONOMIC_METHODS.md), [08](08_BACKEND.md), [09](09_AI_ASSISTANT.md) and [10](10_FRONTEND.md).
- Quality and operation: [11](11_DESIGN_DIRECTION.md), [12](12_TESTING_AND_QUALITY.md), [13](13_DEPLOYMENT_AND_OPERATIONS.md), [15](15_REVIEWER_CHECKLIST.md), [16](16_DEMO_RUNBOOK.md) and [17](17_DEPLOYMENT_HARDENING.md).
- Decision records [0001](decisions/0001-fully-synthetic-records-real-public-data.md) to [0023](decisions/0023-ten-additions-and-the-data-rule.md); [decision 0013](decisions/0013-one-deep-journey-before-breadth.md) is superseded by [decision 0016](decisions/0016-version-1-covers-the-whole-initiative.md). No external source was used directly in this plan.

## Background national GIS snapshot and after-go-live exceptions — decision 0079

S2-T51 — Dated GIS imagery snapshot to level 10 and offline structured-address search — owns
its registry, dedicated low-priority mode, configured external D: sibling root, immutable
resume/receipts, selected-file release seam, typed offline `pub_address_point` search and
planted refusals. Implementation uses existing S2-T01/S2-T19/S2-T27 and released-address/store
seams, queued behind S2/S3 work on free seats, with ordinary task review and different-maker
confirmation. The lead alone starts acquisition after approval. No fixed seat or core is held.
The fetch and first-hour disk/throughput report remain pending; fixture success proves no real
coverage. S2-T51's background acquisition is excluded from S2-T10's blanket dependency and
from every before-go-live task, S2/S3 gate, test, whole test and guided story.

S3-T29 — After-go-live GIS finer zoom and free-text locator — retains only the national
centre's levels 11 and 12 and `QARS_Custom_Locator`, trigger **after go live**, on the owner's
permission quoted in decision 0079 item 6 (OWNER_RULES 9). Later review must settle API-only
permissions, default-off/offline controls, attribution, non-storage and plants before enabling
anything. No adapter or switch is installed now. The keyed imagery provider under decision
0023 item 7, BE-135 and BE-136 is unchanged. Full acceptance criteria are in TASKS.md,
S2-T51 and S3-T29; this placement adds no pre-go-live dependency.

## Public register collection follow-up — decision 0131

[Decision 0131](decisions/0131-the-public-company-register-and-its-remaining-gaps.md)
requires M1 review, then register staging, then the full S2 audit. The first
release built after staging and every later release carries the companies.
S2-T36 and S2-T49 retain their existing work; no release check or review is waived.

- S2-T52: queued, background lane; advisor collection of establishments absent
  from public map points under the owner's 13 November note. The build reads
  only what lands in the private register folder. Full criteria: TASKS.md S2-T52.
- S6-T21: queued; the empty branches field remains pending under OI-142.
- S7-T10: queued; openings and closures by date and monthly re-collection remain
  pending. OI-141 is answered: the advisor seat keeps the monthly snapshots;
  the next is due 2026-12-13.

For all three: the advisor collects under the owner's 13 November note; if
the advisor's seat cannot, the advisor tells the owner and the owner's designated
alternate advisor seat collects; the lead does not collect.

None of these three collection gaps holds the S2 gate. S2-T51's background
imagery acquisition is scheduled for 2026-11-27 in the lead's shell once its
pending different-maker confirmation is in; it has not run. S6-T40's build is
scheduled for 2026-11-28 on seats S2 and S3 cannot use; status stays queued.
These are Qatar scheduled starts, not completed runs (decision 0131 item 5).

## Map, conversation and interface as one — decision 0291

[Decision 0291](decisions/0291-the-map-the-conversation-and-the-interface-are-one.md) sets eight acceptance requirements on tasks that exist.
They are references for acceptance and never tasks. They start nothing, no release waits for them and
they change no build order. The record holds the full homes, the rules behind them and the table of Q1 to Q23.

| ID | Requirement | Homes with a new box | Owner | What proves it |
|---|---|---|---|---|
| I01 | Every kind of value keeps its meaning | S4-T01, S6-T04 | Lead 2 | Nine kinds of value and state come back unchanged and are shown so |
| I02 | Every Public table of the release contract reaches a question or names its gap | S6-T04, S7-T04 | Lead 2 | No table without a line |
| I03 | Travel is one journey | S6-T13, S7-T28 | Lead 1 | Another hour changes the map and the answer together |
| I04 | A press and a question do the same | S6-T37, S6-T38, S6-T39, S8-T16, S8-T19 | Lead 3 | Five standing examples, both ways, both languages |
| I05 | Evidence is combined only where it fits | S8-T01, S8-T03 | Lead 3 | Planted misfits are refused |
| I06 | The interface is understood | S8-T15 | Lead 2 | New readers state the answer, its scope and its limit |
| I07 | Every group of visitors has a whole journey | S7-T13, S8-T12, S8-T13 | Lead 2 | One independent journey for each group on the exact release |
| I08 | One question back when it matters, and the true reason for a gap | S8-T01, S8-T17 | Lead 3 | Needless questions, guesses and wrong reasons are counted and planted |

Five more boxes close gaps of the table of Q1 to Q23: Q4 in S8-T02, Q10 in S8-T17, Q20 and Q21 in S8-T13,
and Q23 in S8-T01. Q9 has its box in S6-T40, Q14 in S6-T29, Q15 in S5-T14, Q17 in S3-T35 and Q19 in S7-T08;
Q9, Q14, Q15 and Q19 wait for a source or an input, and the record names it. The record also gives one home
to each part of the intelligence and to each wished source; the other new boxes stand in S7-T04, S7-T13, S8-T05, S8-T12 and S8-T13.
