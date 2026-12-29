# Decision 0308: Release coverage and the first area views in slice five

| | |
|---|---|
| Status | Proposed, 2026-12-29. It has no authority until it is approved, implemented and tested. It ticks no box, passes no gate and promotes no release |
| Date | 2026-12-29 |
| Owner | Lead 1, who is accountable for the plan and for every point here; the owner decides the questions of part C |
| Decided by | Nobody yet. The owner's direction of 2026-12-29 is the reason for it: the plan must guarantee and document which release delivers each piece of work, and verified area results from the synthetic records are published from slice S5 on |
| Amends | When approved: [decision 0071](0071-after-go-live-operations-and-continuous-promotion.md) items 5 and 6; [decision 0072](0072-loopback-activation-and-ready-return.md) item 5; ruling L-1238, A-S3-28b; OI-353 and its row in the carry table of [decision 0146](0146-slice-s2-open-items-carried-to-their-first-consumer.md); [TASKS.md](../../TASKS.md), S3-T28, S5-T08, S6-T01, S6-T02, S6-T07, S6-T08, S6-T13, S11-T09, the slice S5 gate and the new S5-T15 and S5-T16; [document 14](../14_IMPLEMENTATION_PLAN.md), PLN-33 and slices S3, S5, S6 and S11 |
| Does not amend | Any privacy rule, attack, tolerance or test; [decision 0035](0035-what-the-audience-sees-names-no-data-origin-and-the-backend-marks-it.md); [decision 0041](0041-remote-mode-through-the-owners-own-host.md); the promotion checklist of decision 0071 item 3; the freeze, the export register and the exit-7 checks of S11-T01, S11-T06 and S11-T09; AGENTS.md and CLAUDE.md, whose needed wording is only listed in part C |
| Purpose | Tie every piece of planned work to a delivery and to proof, and show the first area pay and commute results in slice S5 without weakening one control |
| Read first | AGENTS.md rules 3, 8, 10 to 12, 24, 25 and 44; decisions 0022, 0035, 0041, 0071, 0072, 0138 and 0146; document 02 ARC-41; document 03 DAT-70, DAT-138, DAT-139 and DAT-153; document 06 PRV-05, PRV-18, PRV-23, PRV-120, PRV-122, PRV-124 and PRV-138; document 13 OPS-62 to OPS-64 |

## Context

**Coverage.** The owner requires that the plan guarantees and documents what each release delivers. The parts exist today, but nothing joins them:

- `TASKS.md` holds every task with its boxes. On `8e3bf26842ea` it has 284 task headings; one ID, S3-T28, heads two of them.
- `docs/gate/S2-LANE-LEDGER.tsv`, `docs/gate/S2-MOVE-LIST.tsv` and the slice S2 box census give each open box of slice S2 a key (`task#box`), a lane and its evidence. They cover slice S2 only.
- The tables of decisions 0146, 0179, 0201, 0217 and 0231 and **ENHANCEMENT BACKLOG** of document 14 say where carried work goes.
- Decisions 0254, 0266 and 0291 give a home to requests and requirements on any question.
- `docs/gate/` and `PROGRESS.md` hold gate evidence. The promotion log of S3-T28 records each promotion with its release id, outside the repository.
- `scripts/check_docs.py` checks links, headers, requirement IDs and forbidden text. `scripts/check_tree.py` checks which files are tracked. Neither asks whether a task has a delivery or a delivery has proof.

So a task can be merged and ticked while no visitor ever meets its result, and no check says so.

**Area results.** Pay and commute results need a release of kind `protected`. Today every such release is refused for staging and live until S11-T09, and their views belong to slice S6. The owner requires that verified area results from the synthetic records are published as they are built, from slice S5 on, that no pay or skills of one person or one company are shown, that invented figures are labelled accurately, and that the frozen install and export steps of slice S11 are no precondition for them. The protections for real records stay whole.

## Decision

### A. Release coverage

1. **One register.** `docs/gate/RELEASE-COVERAGE.tsv` is the only list that ties work to deliveries. It extends the `task#box` key and the evidence column of the slice S2 lane ledger to every slice. It holds no task text and is no second backlog: `TASKS.md`, `OPEN_ITEMS.md` and document 14 stay the sources of the work, and the register points at them. The slice S2 files stay as the history they are.

2. **Closed columns.** One header row, tab-separated, in this order; an unknown, missing or repeated column is refused.

   | Column | Content |
   |---|---|
   | `id` | Stable identifier, item 3 |
   | `kind` | One of `visitor_feature`, `backend`, `data`, `experiment`, `internal_control`, `slice_gate` |
   | `anchor` | Where the work is defined: a task, an open item, a backlog row, a decision item or a named component |
   | `text_sha` | SHA-256 of the box or row text, without its tick mark; `-` where the anchor is a whole task or a component |
   | `owner` | One role: `owner`, `lead_1`, `lead_2` or `lead_3`. Never a name |
   | `slice` | The slice whose gate asks for it |
   | `planned_first` | The delivery number first planned. It never changes |
   | `planned_now` | The delivery number planned today |
   | `consumer` | For `backend` and `data`: the `id` of the visitor feature that uses it. Else `-` |
   | `action` | For `visitor_feature`: what a person does, in one line that can be repeated |
   | `expected` | What that person then sees, or the result a test must give |
   | `evidence` | Path and heading of the proof, or `-` |
   | `evidence_sha256` | SHA-256 of that proof, or `-` |
   | `first_release` | Full release id on which it was first proven, or `-` |
   | `last_release` | Full release id on which it was last proven, or `-` |
   | `carry` | The decision record that moved it, or `-` |
   | `defect` | The open item that stands against it, or `-` |

3. **Stable identifiers.** A task keeps its ID. A box is `S6-T02#7`: the number is given once and never reused, and `text_sha` finds the box again when others are added before it. The part of a task that is delivered early is `S6-T02/first`; it is a part of that task and not a task. An open item keeps its `OI` ID. A component is `component:` and its key in the code's own closed list. The second heading of S3-T28 gets the identifier `S3-T28/part-c`.

4. **Who owns a row.** The role in `owner` answers for the row and its proof. Lead 1 owns the register, its form and its check. The main advisor prepares the first mapping. Lead 2 supplies the visitor's actions and lead 3 the lineage of the data. The observer looks for gaps. A reader from another maker approves each change of the register with the pull request that carries it.

5. **A planned delivery is not a release.** `planned_first` and `planned_now` hold a planned delivery number, such as `R20`. It names a batch of the plan. Only `first_release` and `last_release` name what served a visitor, by release id. When a planned delivery is skipped or split, both numbers stay visible and no release id is filled in. **This register, a planned route and a delivery number are not proof that anything was delivered.** Neither is a review, a merge, a staged copy or a healthy page.

6. **Evidence for each kind.**

   | Kind | What proves it |
   |---|---|
   | `visitor_feature` | The `action` done on the live address, on the release that is live, with the `expected` result seen: in English and in formal Arabic, on a desktop and on a phone where both apply |
   | `backend` | A named test, and one run through the visitor feature in `consumer` |
   | `data` | Source, permitted geography, period and derivation, and one map, calculation or answer in which `consumer` uses it |
   | `experiment` | The recorded comparison and the decision on it. A rejected trial names what is used instead and why |
   | `internal_control` | The named test with its planted violation, and the kept result |
   | `slice_gate` | The gate record of the slice |

   Live proof stands in one file for each release, `docs/gate/release-evidence/<first 12 characters of the release id>.json`. It is closed and holds the full release id, the id of the release before it, the hash of its line in the promotion log, the role and maker that looked, and one entry for each feature that was looked at: its `id`, language, size, result and picture hash. These files form one chain, and its last link is the live release.

7. **The state is worked out, never typed.** The check derives `planned`, `built`, `proven`, `reopened`, `carried` or `withdrawn` from the columns and the proof. Nobody can write "live" by hand.

8. **Lost proof reopens the row.** A row is open again when its proof file is missing, its hash differs, its box text has changed, a later look on a later release failed, or, at a slice gate, `last_release` is not the live release. The earlier proof and its failure stay in the history. The reopened row names its open item in `defect`.

9. **A carried row keeps its first target in sight.** Moving a row changes `planned_now` and names the decision record in `carry`. `planned_first` and `slice` stay. A row is never deleted. Work that is given up is `withdrawn` by a decision record.

10. **What is refused.** The rule is a deterministic script, `scripts/release_coverage.py`, that `scripts/check_docs.py` calls. It therefore runs in the required hosted check and needs no new command.

    - *Every merge* is refused when a task, a box, a backlog row or a component has no row; when a row has no source; when an `id` stands twice; when a stored hash differs; when a proof is named that is not there or names another release; or when `planned_first` or a proven release id was changed or a row removed against the base branch.
    - *A slice cannot be complete* (its `slice_gate` row cannot carry a gate record) while a due visitor feature has no live proof on the live release, or any other due row has no named proof. A row is due when its `slice` is that slice, unless a decision record in `carry` moved it.
    - *Never refused:* a merge that adds a feature before its release, with its row open; and a public improvement that has nothing to do with an open row. The register never holds back a ready release. The checklist of decision 0071 item 3 stays the only gate of a promotion.

11. **Planted violations.** Each of these must fail with its own reason: a task, a box and a component left out; the same `id` twice; two rows for one box; a proof whose file changed; a proof of an older release at the gate; a healthy page with the feature absent, that is a proof file with a health result and no entry for the feature; a release id that no proof file holds; a proof file outside the chain; a box ticked in `TASKS.md` with its row unproven at the gate; a changed `planned_first`; a removed row; a carry without its record. One planted case must pass: an unrelated change while other rows are open.

12. **What the script can prove, and what it cannot.** It can prove that every known task, box, backlog row and listed component has exactly one row, that each named proof exists unchanged, that the proof names the right feature and release, and that nothing was moved in silence. It cannot prove that a picture shows the live page, that an answer is right or useful, that the Arabic is good, or that a complete and consistent set of false entries is false. It reads no address and no log. Two people's steps close that gap: lead 1 compares each proof file with the real promotion log in his own shell, and a reader from another maker repeats a sample of the actions on the live page after each release. Work that is only described in prose, in no list the script reads, is found by a person, not by the script.

13. **Start.** The first mapping gives a row to every task, also of slices S0 to S3. A finished task starts as `built`, not as `proven`, until its proof is named. This reopens no passed gate and unticks no box. The merge rule starts with the pull request that adds the register and its check. The slice rule starts with the slice S5 gate. It also holds for the slice S4 gate if it is on `main` before that gate is recorded; slice S4 does not wait for it and gives up no seat for it.

### B. The first area pay and commute views in slice S5

1. **What comes forward.** Two planned deliveries of slice S5, each made of a first part of tasks that exist. No new view task is made, and what remains of each task stays in slice S6.

   | Delivery | First parts | What a visitor can do |
   |---|---|---|
   | `R20` Area pay | S6-T01, S6-T02 | Choose an area on the map or ask about it, and read the average monthly pay of the people who work there and of the people who live there, side by side |
   | `R21` Commuting by hour | S6-T07, S6-T08, S6-T13 | Choose a start area, an end area and an hour, change the hour, and see the travel time, the traffic on the map and the answer change together, beside the time on an empty road |

2. **The order.** S5-T01 to S5-T07, S5-T09 to S5-T11 and S5-T14 keep their order and their boxes. Then, in this order: every present statement of the slice S5 gate is shown true and recorded for the exact release; both stores hold that release with parity and one complete receipt (S5-T05); S5-T16 stages it; the first parts are checked on the staged copy; lead 1 promotes with the whole checklist; the live look is recorded. The slice S5 gate closes last, because it now also asks for that live look. The first parts of the five slice S6 tasks may therefore merge before the slice S5 gate; the rest of those tasks waits for it as before. No privacy statement of the gate may wait for the live look.

3. **An average belongs to an area.** A pay figure is read from the released rows of whole release units, or of one whole municipality, and from nothing else (PRV-18, MTH-55, MTH-56). It always stands with the name of the area it covers, the month, the group (covered earners who work there, or who live there), the number of earners, the pay bands and their spread and the covered wage bill, as S6-T02 already asks. A withheld figure shows its reason, never zero.

   No pay and no skills are shown for one person, one company, one building or one plot. Nor for a list of companies, or for a filter, that leaves one of them. The first views take an area and nothing else: no filter by company, activity, nationality, capital or size reaches a pay read. The first views show no occupation or skill figure at all. Those stay in slice S6 under S6-T20 and its rules.

4. **The commute result is a time between areas.** It comes from the released flows and the one traffic rule (PRV-124), never from a protected row. Its subject is the start area; the end area is only the name of the trip's end. It gives an hour of leaving. An hour of arriving is offered only if S5-T14 has built and tested that direction; until then the page says that arrival times are not held. It is never called measured traffic. A pair without a route or a held hour says so. No worker, employer or home stands beside a trip.

5. **Cases that must not undo these rules.** Each is tested on the page and on the server, in both languages, with a planted violation.

   | Case | What must hold |
   |---|---|
   | Reordering | The same steps in another order give the same area, the same figure and the same refusal |
   | Language change | The figure, its area, its month and its refusal stay the same in English and in Arabic |
   | Comparison | Two areas are compared only on the same month, group and measure. No difference or remainder of two areas is offered. Overlapping areas get no figure for the part between them |
   | Follow-up | "And this company?", "and this building?" or "and his pay?" after an area result gets the refusal, and the area's figure is not passed on to it |
   | Tapping a place | A tapped building or company shows its own public facts. The area's figure stands apart, under the area's name |
   | Saved view and shared link | They keep the choice, never the figure. On opening, the server checks the choice again on the live release |
   | Export | It holds only what the page shows, with area, month, group and count. No withheld value, unit key or row stands in it |
   | Direct call | The server refuses what the page refuses. A company number, a building, a plot, a list, an extra field or a hidden table gets a closed reason. A table without a view in this release has no route |
   | Repeated and nudged shapes | The drawn-shape attack of PRV-138 passes on the exact release before promotion |

6. **The true origin stays.** Each figure keeps `synthetic` or `simulated` in the backend at every level, with the generator's name and version (decision 0035 item 3, DAT-174). The release keeps the kind `protected`. It is never relabelled `public_only`, no table is taken out to make it look so, and no world row, vault path or custodian code reaches the product. No page, answer or export calls such a figure official, measured or observed, or gives it an outside publisher. What the page itself says about an invented figure is question 1 of part C.

7. **A way for the unfrozen protected release.** S5-T16 lets staging and live take a `protected` release that was built and loaded by the existing path and has no `freeze.json`. It replaces the blanket refusal by a list of conditions. All must hold, or the release is refused with a closed reason:

   - the manifest, both stores and the receipt agree on every protected-window field (OPS-64);
   - the attack report and the survival report of that release exist, are signed as document 06 asks, and passed;
   - a recorded human review names that release and says that both reports were read, with the fields of OPS-62;
   - every item of the promotion checklist of decision 0071 item 3 is green, bound to that release;
   - every table that has no finished view has no route;
   - **one treatment per window, from the first publication on.** Of all protected releases that were ever live, one `window_key` has one `protected_sha256`, and one `world_seed` has one `window_key`. The check reads the kept promotion log. A changed rule, set, treatment or generator therefore needs a new `world_seed` and a new build before it may go live.

   The last condition is new and stricter. Today that comparison is made only at a freeze, so two treatments of one window could be published before the first freeze and compared.

   A release that is refused today stays refused until S5-T16 is merged, approved and tested. A `protected` release with a `freeze.json` stays refused until S11-T09. The `public_only` path does not change.

8. **What stays in slice S11.** Both freeze runs, `freeze.json`, the export register, the application archive of the freeze, the exit-7 checks at install and start, and the promotion of a frozen release stay in S11-T01, S11-T06 and S11-T09 with every box. They are no precondition for the views of this part. S11-T09 builds on S5-T16 and does not build it again. If a release of slice S5 is later frozen, its first line in the export register must hold the same `protected_sha256` that was live for that window.

9. **Real records.** This part is for synthetic records only. No real custodian record comes nearer by it. A real record would need its own decision, and every control named here would hold for it in full.

10. **Exact amendments.** Each takes effect only with approval.

    **Decision 0071 item 5.** Present text: "S11-T09, split from S3-T28, owns protected-release operational integration: the two no-flag `./eii freeze` runs, the export-register line, frozen install/start refusal with exit 7 and protected-release promotion. It depends on S11-T06 and S3-T28." New text: "S5-T16 owns staging, promotion and rollback of a `protected` release that is not frozen, under decision 0308 part B item 7. It depends on S3-T28, S5-T05, S5-T06 and S5-T07. S11-T09 owns the two no-flag `./eii freeze` runs, the export-register line, frozen install/start refusal with exit 7 and the promotion of a frozen release. It depends on S11-T06, S3-T28 and S5-T16." The rest of item 5 stands.

    **Decision 0071 item 6.** Present text: "For a frozen protected release, rule 12's canonical `window_key`, immutable unique export register, both no-flag freeze runs and install/start exit-7 refusal remain exactly as written, implemented and tested through S11-T01, S11-T06 and S11-T09." This sentence stands. Added after it: "A `protected` release that is not frozen may be staged and promoted under decision 0308 part B item 7. It is not in the export register, and the frozen-only exit-7 check is not asked of it. Of all protected releases that were ever live, one `window_key` has one `protected_sha256` and one `world_seed` has one `window_key`."

    **Decision 0072 item 5.** Present text: "Staging/live operations support `public_only` only. Protected kind refuses `protected_release_requires_s11_t09`, under A-S3-28b; OI-353 stays owner-open." New text: "Staging/live operations support `public_only`, and an unfrozen `protected` release that meets decision 0308 part B item 7. A frozen `protected` release refuses `protected_release_requires_s11_t09` until S11-T09." The rest of item 5 stands.

    **Ruling L-1238, A-S3-28b.** Present text: "fail closed: a release whose kind is not public_only is refused for staging and live promotion with its own reason until S11-T09 is built; nothing protected is promoted earlier. No value is cut: S11-T09 delivers it." New text: "Fail closed: a release whose kind is not `public_only` is refused for staging and live promotion with its own reason, unless it is an unfrozen `protected` release that meets every condition of decision 0308 part B item 7. Until S5-T16 is merged, every `protected` release is refused. A frozen one is refused until S11-T09."

    **OI-353, carried by decision 0146.** Its question: "Must a `protected` release be frozen and registered before it is promoted to live, and if so, do promotions of protected-bearing slices wait for S11-T09 or does the freeze work move earlier?" Answer: no, for the synthetic area results of this record; they wait for S5-T16 and not for S11-T09, and the freeze work does not move. Its row in the carry table of decision 0146 reads "OI-353 | CARRIED | S11-T09 | background S11". New row: "OI-353 | CARRIED | S5-T16 | before the first promotion of a `protected` release in slice S5". The item closes with S5-T16, by a dated line in `OPEN_ITEMS.md`; no line is written there now.

### C. Conflicts with rules that exist

"Fits" means that the draft needs no change of the rule. "Amend" means that the text must change with the task named, after review. "Owner" means that only the owner can settle it.

| Rule | What the new path touches | Result |
|---|---|---|
| Rule 3 | Synthetic records of the confirmed sources only; no real record | Fits |
| Rule 8 | An `area` accepts Synthetic and Simulated slots. A register company accepts only Public slots and its employee count | Fits for pay and travel. **Owner**, question 4, for the employee count |
| Rule 10 | The first views carry no split by gender, age or nationality group, and join nothing | Fits |
| Rule 11 | Only a verified release crosses to the product | Fits |
| Rule 12 | A window is never exported under two treatments, but the comparison is tied to a freeze | **Amend**, stricter: item B7, last condition. **Owner**, question 2, because it is a rule of AGENTS.md |
| Rules 24 and 25, decision 0035 | See **The label of an invented figure** below | **Owner**, question 1 |
| Rule 44 | It says that protected `./eii build-release` is a placeholder, and that staging and live take a Public release. The coverage check needs no command | **Amend** with S5-T04 and S5-T16, only when the commands work. **Owner**, question 2 |
| Decision 0041 item 8 | Anyone with the address can open the product. Rate limits and the audit of drawn areas are not built (document 17, DHA-40 to DHA-43, DHA-133, DHA-148) | **Owner**, question 3 |
| Decision 0283, proposed | One main copy serves; a failed release is repaired and visitors are not sent to an older one | Fits; S5-T16 keeps the older release and follows that record while it holds |
| Document 02, ARC-41 | Two release kinds; a `public_only` release holds no Protected or Simulated table | Fits; the kind is not touched |
| Document 03, `GET /api/release` | The kind `protected` is in the contract; the running code accepts `public_only` alone | Fits; the code follows in S5-T05 and S5-T16 |
| Document 03, DAT-70 | A `protected` release holds all listed tables, also those without a view yet | Fits; item B7 keeps them without a route |
| Document 03, DAT-153 | The stored travel times end at 15 minutes | Fits only for near areas. A longer trip is worked out by the tested route function over the released speeds |
| Document 08, `travel_times` | Its destinations are a closed list of ports, the airport, free zones and land routes, not areas | **Amend** with the first part of S6-T07: a released area as the end of a trip, with its own refusals and parity case |
| Document 06, PRV-23 and PRV-120 | The freeze fixes the partitions and the one treatment | **Amend** with S5-T16, stricter: the first publication fixes them too |
| Document 06, PRV-05, PRV-18, PRV-122, PRV-124, PRV-138 | One exported set, whole units, released values only, the drawn-shape attack | Fits; no value, attack size or tolerance moves |
| Document 13, OPS-62 | The recorded human review is asked for at a freeze | **Amend** with S5-T16, stricter: also before the first live look |
| Document 13, OPS-63 | The export register takes frozen `protected` releases only | Fits; no line is written for an unfrozen release |
| Document 13, the no-login text | It says that the address shows the `public_only` release | **Amend** with S5-T16, after question 3 |
| Decision 0035 item 7 and document 14 | Slices S4 and S5 draw no audience surface, so they have no origin check | **Amend**: the first parts run the standing origin check themselves; S6-T26 keeps the rest |
| PLN-19 and section 20 of document 14 | Moving scope between slices is an owner decision | Fits: the owner's direction asks for it |

**The label of an invented figure.** Three texts meet here.

- *Decision 0035* says that nothing the audience sees names data as synthetic, simulated, generated, sample or demo as an origin label; that the owner tells the audience himself which data is generated; that the backend marks the origin; and that no invented figure gets an outside publisher or is called official, measured or observed.
- *Rule 24* repeats the last part, and says that the visible source chain names the actual method and the producing pipeline with its version. *Rule 25* removes the visible origin label from estimates and keeps the origin in the backend.
- *The owner's direction of 2026-12-29* asks that invented figures are labelled accurately. It does not say whether the label is for the visitor or for the backend.

The smallest wording that breaks none of them stands in the source panel of each such figure: "Calculated by this product, method and version as named here. No ministry and no publisher supplied this figure." Beside it the backend marker stays as it is. This wording is true and uses no origin word. It does not say in plain words that the figure is invented, and on an open page nobody stands beside the visitor to tell him. Whether that is accurate enough is the owner's choice. This record does not make it.

**Wording that AGENTS.md and CLAUDE.md would need.** Both files stay byte-identical and are not changed here.

- Rule 12, after its sentence on freezing: "The two uniqueness rules also hold from the first publication: of all protected releases that were ever live, one `window_key` has one `protected_sha256` and one `world_seed` has one `window_key`."
- Rule 44, when S5-T04 and S5-T16 work: the protected `./eii build-release` leaves the list of placeholders; "Live/staging `load-release` also takes an unfrozen `protected` release under decision 0308 part B item 7." `./eii build-world` changes with its own task, and non-Public `./eii freeze` stays a placeholder until slice S11.
- Rules 24 and 25: only if the owner answers question 1 with a visible label.

**Questions for the owner.**

1. Should the page tell every visitor in plain words that these pay and travel figures are invented, or is the line in the source panel enough?
2. May rules 12 and 44 of the agent rules get the wording above, rule 12 with the approval of this record and rule 44 when the commands work?
3. May the area pay and commute views stand on the public address as the map does today, without a login and without a limit on the number of questions?
4. Shall the invented number of employees of a real company stay off the page in these first views? Until an answer it stays off, although decision 0022 item 4 allows it.

## Consequences

- Visitors get the first area results one slice earlier. Slice S5 grows by two tasks and by five first parts, and its gate waits for a live look.
- Every pull request that adds a task, a box or a component also adds its row.
- Once a treatment of a window has been live, it cannot be corrected in place. A correction needs a new `world_seed`, and all its figures change.
- Until the questions are answered the build may go on. No protected release is promoted before questions 1 to 3 are answered.

## What stays open

- The first mapping is a draft of the main advisor, still being written on 2026-12-29. Its delivery numbers `R16` to `R40` come from there. Lead 1 has not accepted it. As read, it has a row for each task, a row for each box and 53 rows for parked slice S2 work. It has none for a component, and OI-353 is not among its parked rows. It writes a box as `S6-T02/1`; the register keeps the older form `S6-T02#1`.
- That mapping lets a visitor of `R21` choose an hour of arriving. This record promises an hour of leaving, until S5-T14 has built the other direction.
- Which closed lists of the code count as components is fixed in the plan of S5-T15.
- Whether two named areas are always far enough inside the road network to give a time has not been measured.

## What would change this decision

A further record is needed to add a column or a kind, to let the slice rule hold back an unrelated release, to widen the first views beyond an area, or to change a condition of part B item 7.

## Sources

- The owner's direction of 2026-12-29 on release coverage and on area results, kept in the private record of this work.
- Decisions [0022](0022-real-register-companies-with-a-synthetic-world.md), [0035](0035-what-the-audience-sees-names-no-data-origin-and-the-backend-marks-it.md), [0041](0041-remote-mode-through-the-owners-own-host.md), [0071](0071-after-go-live-operations-and-continuous-promotion.md), [0072](0072-loopback-activation-and-ready-return.md), [0138](0138-protected-payroll-between-home-and-work.md), [0146](0146-slice-s2-open-items-carried-to-their-first-consumer.md), [0220](0220-the-origin-marker-in-the-first-version-of-each-contract.md), [0266](0266-nineteen-requirements-on-any-question.md), [0283](0283-one-main-copy-and-a-closed-answer.md) and [0291](0291-the-map-the-conversation-and-the-interface-are-one.md).
- Ruling L-1238, A-S3-28b; [OPEN_ITEMS.md](../../OPEN_ITEMS.md), OI-353.
- Documents [02](../02_ARCHITECTURE.md), [03](../03_DATA_CONTRACTS.md), [06](../06_PRIVACY_AND_DISCLOSURE_CONTROL.md), [08](../08_BACKEND.md), [13](../13_DEPLOYMENT_AND_OPERATIONS.md) and [17](../17_DEPLOYMENT_HARDENING.md), at the requirement IDs named above.
- `scripts/operations/evidence.py`, `scripts/operations/install.py` and `product/src/eii_product/api/release.py` on `8e3bf26842ea`: the present refusal of every kind other than `public_only`.
