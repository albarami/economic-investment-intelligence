# Decision 0154: The visible-credit constituent of S2-T21's first box moves to slice S3

| | |
|---|---|
| Status | Accepted, 2026-12-04, option A, by the owner in his own words ("OPTION A", given at about 14:20 and relayed by the observer at 14:22), which satisfies document 14 PLN-32 for a move that touches what the public sees; options B and C are not taken; this record ticks no box; the number 0153 is taken by the record that moves the H2 case of S2-T35 (train S2-69), so this record takes 0154 |
| Date | 2026-12-04 |
| Owner | The owner |
| Amends | [TASKS.md](../../TASKS.md): S2-T21 (one line after the acceptance criteria; the words of both boxes kept), S2-T10 (one exclusion line), S3-T24 (one new box that carries S2-T21's first box word for word for its display constituent, with its tests and plants), S3-T09, S3-T12 and S3-T14 (one render box each), S3-T02 (one release-write box); document 12 TST-165, TST-168 and TST-280, for slice S2 and one identity only, with no line of document 12 edited (item 8); the gate working papers, row C-P4, which are not tracked (item 9) |
| Does not amend | The words of S2-T21's two boxes; document 03 DAT-85 (in the wording train S2-67 carries), DAT-105 and DAT-106; document 04 PUB-12 and PUB-13; decisions 0026, 0085, 0098, 0146, 0151 and 0153; S3-T16's imagery and building-height credits; AGENTS.md and CLAUDE.md; any code, test, plant, bound or tolerance |
| Purpose | Let the slice S2 gate count S2-T21's first box on the constituents slice S2 builds, while the constituent a visitor sees, which only slice S3 can build, moves word for word to the S3 tasks that render it, with its tests and plants, so that the slice S3 gate (the portal launch) cannot pass without it |
| Read first | TASKS.md S2-T21, S3-T02, S3-T09, S3-T12, S3-T14 and S3-T24; `docs/gate/S2-T21-1-CREDIT-TRACE.md`, **Consumer evidence and missing calls** and **Remaining change and limits**; decision 0153 (`0153-s2-t35-case-h2-moved-after-go-live.md`, on train S2-69 and not yet on main) items 1, 6 and 8 to 10; [decision 0151](0151-oi-436-carried-to-s3-t11.md) item 4; [decision 0098](0098-s2-sources-follow-their-first-field-reader.md) item 5; document 12 TST-165, TST-168 and TST-280; document 14 PLN-32 |

## Context and evidence

1. **The box.** S2-T21's first box reads: "every visitor-readable source is used and shown in full whatever its
   reuse terms; each source records the publisher's terms in its own words with the date read and the basis of use
   in document 04; the registry records the stated open licence with `licence_basis: dataset` or portal terms with
   `portal_terms`, `provider_terms` for a provider's interface used under that provider's own terms (PUB-95 and
   PUB-97), and every other source with no open licence covering the use has `owner_decision` on the owner's
   decision for a personal, local project ([decision 0026](0026-public-sources-used-in-full-locally.md)); no source
   needs a separate decision record; `busy_besttime` values stay in the uncommitted public cache, never in a test
   fixture, and the source stays out of the nightly live fetch". Its second box was ticked on gate record entry E11.
2. **Two constituents.** The box binds registry and terms records, which S2-T21's scope (the registry loader, the
   terms handling of the fetch and the registry rows) builds, and a display constituent, "shown in full", which needs
   a renderer a visitor sees. The production credit trace on main records under **Consumer evidence and missing
   calls** that no non-imagery visitor credit renderer and no general released-source credit reader exists, and that
   terms metadata is not evidence that a visitor sees a credit. Its **Remaining change and limits** names the
   remaining change as production integration of released source credits: a fixed released-lineage credit read in
   the product API, registered in the API factory, and an application-owned renderer mounted from the web
   application, with a closed catalogue entry where the assistant selects it, preserving each source's publisher,
   basis, publisher words and terms-read date for each contributing source key.
3. **Where the run already put it.** Lead ruling L-3627 item 1 keeps the box unticked until S3-T09, S3-T12 and S3-T14
   render the credits and S3-T24 owns the API route, and issues no S2 build of the product API's credit reads or of
   the web application. The full S2 audit of 2026-12-03, row 15 (S2-T21#1), gives the verdict DUPLICATE RISK and the
   next step "Bind displayed components to the existing registry and release evidence at S3". The wording of
   document 03 DAT-85 that train S2-67 carries says the `source_registry` columns "define the schema of the final
   release, which the visible-credit work (S3) writes". The slice S2 gate therefore cannot pass while the whole box
   stays in S2 (LOG, 12:55 box disposition; owner order of 13:36, item D).
4. **The S3 receivers today.** On main, S3-T02, S3-T09, S3-T12, S3-T14 and S3-T24 are queued. On the predicted S3
   train (pull request 152, open), the four boxes of S3-T09's acceptance line and five of S3-T24's seven are ticked.
   S3-T24's criterion names a closed projection of release identity, table, method and version, source kind, publisher, dataset or page,
   licence, retrieval date and hash, with no basis of use or terms; no web source file on that train names `terms_words` or `terms_read_on`. No S3 task
   names the release write of the two terms columns, nor a terms credit. The receiving work is therefore new, and it
   duplicates nothing.
5. **The rule 34 test of PLN-32.** Something before go-live needs this constituent: the portal launch at the slice S3
   gate, which PLN-32 says never loses an item it needs. That is why it moves to slice S3 and not to the enhancement
   backlog. Nothing in slice S2 reads a rendered credit, and a gate row is not a dependent (PLN-32). PLN-32 allows an
   item that touches anything public to move only on the owner's own words.

## Options

- **A (recommended).** Move the display constituent, word for word, to S3-T24 as the box that holds it, with its
  render parts in S3-T09, S3-T12 and S3-T14 and the release write in S3-T02, with the tests and plants of item 5.
  S2 ticks the first box on its other constituents and their own evidence, once those are proved.
- **B.** Keep the whole box in slice S2. The S2 gate then waits for S3-T02, S3-T09, S3-T12, S3-T14 and S3-T24, which
  themselves follow S3-T01, S3-T04, S3-T07 and S3-T22, among others. Nothing is lost, but the S2 gate trails most of slice S3.
- **C.** Build the credit display in slice S2 now. This goes against L-3627 item 1. It falls outside S2-T21's scope,
  and it repeats the S3-T09 and S3-T24 work already built on pull request 152 (audit row 15, DUPLICATE RISK). It is
  not recommended.

## Decision (option A, accepted)

1. **What moves.** Exactly the display constituent of S2-T21's first box: that every visitor-readable source is
   "shown in full whatever its reuse terms", proved by the credit a visitor sees for each released source
   (publisher, basis of use, the publisher's terms in its own words and the date read), read from the released
   lineage. It moves unticked and word for word. Its home is S3-T24 (item 3); its render parts go to S3-T09, S3-T12
   and S3-T14, and the release write of the two terms columns to S3-T02 (item 4). This record ticks nothing.
2. **What stays in slice S2, and its evidence.**
   - **Stays:** "used ... in full whatever its reuse terms", meaning every visitor-readable source is in the selected
     release or is absent with its recorded technical reason; the publisher's terms in its own words, the date read
     and the basis of use in document 04; the four `licence_basis` values; "no source needs a separate decision
     record"; the `busy_besttime` clauses; and part B, the terms handoff.
   - **Evidenced:**
     - the registry loader and terms record, merged in pull requests 60 and 104;
     - the release-boundary terms tests of S2-P10 (PROGRESS.md, S2-P10 release-boundary terms proof);
     - the production credit trace on main, approved by an independent read on 2026-12-03, as a consumer trace;
     - part B on train S2-67 (pull request 245, open): each verified receipt's own `terms_words` and `terms_read_on`
       ride the phase source chain, with the frozen draw bytes unchanged, and two readers of other makers approved it.
   - **Still owed in slice S2:**
     - the merge of pull request 245;
     - the lead's selected-release and real-cache confirmation that the trace reserves (**Remaining change and
       limits**; lead ruling L-3655 item 1);
     - the gate record entry, read clause by clause by two readers of other makers.
   This record claims no S2 clause met.
3. **S3-T24 gains one box.** It is the integrating task: it owns the `GET /api/release` and
   `GET /api/facts/{fact_id}/lineage` projections and the same-origin browser run, and it depends on S3-T02, S3-T09
   and S3-T14 (S3-T14 depends on S3-T12). The box reads, byte for byte:

   In TASKS.md the two links of this box read from the repository root (`docs/decisions/...`); every other byte is as quoted.

   > - Moved from S2-T21 by [decision 0154](0154-s2-t21-visible-credit-moved-to-s3.md) item 3: [ ] S2-T21's first box, word for word: "every visitor-readable source is used and shown in full whatever its reuse terms; each source records the publisher's terms in its own words with the date read and the basis of use in document 04; the registry records the stated open licence with `licence_basis: dataset` or portal terms with `portal_terms`, `provider_terms` for a provider's interface used under that provider's own terms (PUB-95 and PUB-97), and every other source with no open licence covering the use has `owner_decision` on the owner's decision for a personal, local project ([decision 0026](0026-public-sources-used-in-full-locally.md)); no source needs a separate decision record; `busy_besttime` values stay in the uncommitted public cache, never in a test fixture, and the source stays out of the nightly live fetch", here for its display constituent: every source of the verified mounted release that a visitor's view draws on, the structured-address result included, shows the visitor its credit (publisher, `licence_basis`, the publisher's terms in its own words from `terms_words`, and `terms_read_on`). The credit is read through the two closed projections above from that release's own `source_registry` row for each contributing source key. It is never read from the custodian registry, another source's receipt, a family parent standing for its released child key, or `retrieved_on`. A literal `terms to be read` or `pending` shows as that literal, never as a date. No source is hidden, cut short or limited because of its terms. The browser run against the built bundle and the loaded invented cards fixture proves release-to-visible-credit for every source of the fixture, with the S2-T21 lineage tests as inputs. Planted P1 to P8 of decision 0154 item 5 each fail.

4. **The render and release parts.** Each of these tasks gains one box, byte for byte:
   - **S3-T09:** "[ ] the source chain of the evidence drawer shows, for every source of the chain, the credit of
     [decision 0154](0154-s2-t21-visible-credit-moved-to-s3.md) item 3 from the S3-T24 projection,
     through an application-owned component mounted by the application, with a closed catalogue component entry
     where the assistant selects it; planted P2, P7 and P8 at the drawer each fail."
   - **S3-T12:** "[ ] every Public layer's source chain shows the credit of decision 0154 item 3 for each contributing
     released source, among them the seven national GIS layers of the production credit trace, the released child
     files of night-time radiance and of the population grid, and the places copy; planted P1 and P4 on a layer each
     fail."
   - **S3-T14:** "[ ] cards C36 to C38 show the credit of decision 0154 item 3 for each contributing source,
     `busy_besttime` with its `provider_terms` basis among them; planted P1 and P6 on a card each fail."
   - **S3-T02:** "[ ] the `public_only` release's `source_registry` carries `terms_words` and `terms_read_on` for
     every source as document 03 DAT-85 defines them, unchanged from each source's own verified receipt; planted P9
     fails in both stores."
   A box already ticked on pull request 152 keeps its tick. Each of these tasks gains one open box.
5. **The tests and planted violations that move.** No existing S2 test moves; S2's lineage and terms tests stay in
   slice S2 as inputs. Each plant is proved red before the build, green after it and red again with the plant in
   place (S3-T24's first box). The tests that are owed:

| Plant | Fails when | Owning box | From |
|---|---|---|---|
| P1 | A released source a view draws on shows no credit | S3-T24, S3-T12, S3-T14 | "shown in full"; trace, **Remaining change and limits** ("visitor-rendered evidence for every retained source") |
| P2 | `retrieved_on` is sent or shown as the terms-read date | S3-T24, S3-T09 | trace ("Retrieval date must not replace terms-read date"); DAT-85 in train S2-67 ("never derived from `retrieved_utc`") |
| P3 | A credit is taken from another source's receipt | S3-T24 | DAT-85 in train S2-67 ("never substituted from another receipt"); trace ("not an arbitrary receipt") |
| P4 | A family parent is credited in place of its released child key (`places_fsq/copy`; the `ntl_blackmarble` and `worldpop_qat_agesex` children) | S3-T24, S3-T12 | trace, the rows of those three families |
| P5 | The product reads the custodian registry for a credit | S3-T24 | trace ("not ... a product read of the custodian registry"); AGENTS.md rule 11 |
| P6 | A source is hidden, cut short or limited because of its terms or basis (`owner_decision`, `provider_terms`, prohibitive or unread terms) | S3-T24, S3-T14 | box 1 ("whatever its reuse terms"); box 2 ("never switch off ... or limit its release or display") |
| P7 | An unknown credit property enters the projection | S3-T24, S3-T09 | S3-T24's existing unknown-property plant, applied to the added fields |
| P8 | A `terms to be read` or `pending` literal is shown as a date | S3-T24, S3-T09 | DAT-85 in train S2-67, the two literals of `terms_words` and `terms_read_on` |
| P9 | A release `source_registry` row lacks either terms column, or differs from its verified receipt | S3-T02 | DAT-85 in train S2-67 |

6. **How TASKS.md shows it.** S2-T21 gains one line after its acceptance criteria, byte for byte:
   "- Moved constituent ([decision 0154](0154-s2-t21-visible-credit-moved-to-s3.md) item 1): the
   display constituent of the first box, that every visitor-readable source is shown in full whatever its reuse
   terms, with each released source's credit rendered to the visitor from the released lineage, moved unticked and
   word for word to S3-T24, with its render parts in S3-T09, S3-T12 and S3-T14 and the release write in S3-T02. The
   box's words stay here; the gate record ticks it on its other constituents and their own evidence, and never
   records the moved constituent as met."
   The S2 box is then ticked by its gate record entry on the S2 constituents of item 2. Each S3 task carries the
   moved words in the boxes of items 3 and 4.
7. **S2-T10.** S2-T10 gains one line beside its sibling exclusions: "Exclusion under decision 0154 item 7: the display
   constituent of S2-T21's first box is outside this task's blanket dependency and its criteria 3 and 4; it is a
   criterion of S3-T24. No other item leaves this task." Criteria 1 to 4 keep their words.
8. **How the slice S2 gate counts the move.** At slice S2, TST-168 names decision 0098 **Box carry ledger** and its
   item 5 as the only additional carries. Decisions 0146 item 4, 0151 item 4 and 0153 item 8 amended that counting
   for the identities they name. This record amends it for slice S2 and for exactly one identity: the display
   constituent of S2-T21's first box. This is the way decision 0098 item 5 sent the live-read constituent of
   S2-T28#22 to background S3.
   - Only after this record is accepted, merged and confirmed on main is that constituent excluded from TST-165's
     task-completion condition.
   - The gate record lists it by name as moved to S3-T24, never as met.
   - Decision 0098's **Complete box inventory** keeps S2-T21#1 as path.
   - At slice S3 nothing is excluded: the new boxes are ordinary criteria of their tasks under TST-165.
   - No line of documents 12 or 15 is edited.
9. **Checklist row C-P4.** Its "Moved at this gate" sentence gains "the display constituent of S2-T21's first box
   (decision 0154, moved to S3-T24)". No other case of a box is admitted by it. The rest of the row keeps its words,
   including any wording a later record adds.
10. **Open items.** OI-460 and OI-463, the readers' notes on part B (train S2-67), stay with S2-T21's S2 constituents
    and S2-T10; they are not carried. No new open item is entered: the S3-T24 box is the record of the moved work.
11. **Order with the open trains.** The S2 constituents count only after pull request 245 merges. When pull request
    152 is brought onto a main that holds these lines, the move is records-only under decision 0039, and its
    approval holds with the difference attached.

## Value lost

None of the box's words, tests or plants is dropped. The constituent is built later, at the same depth, and the
portal launch at the slice S3 gate cannot pass without it. In the interval no visitor sees any credit; the web
application on main renders an empty page (trace, **Consumer evidence and missing calls**), so nothing a visitor sees
is lost. One limit, stated plainly: a reader who sees S2-T21's first box ticked must read the line of item 6 to know
that the visible credit is not yet built.

## Unchanged

Every check, test, plant, bound, time limit and tolerance (AGENTS.md rules 12, 36 and 37). The six required hosted
checks, another maker's APPROVED and the lead's whole test on the exact merge result (rule 33). Imagery and
building-height credits stay with S3-T16. Decisions 0026, 0085, 0098, 0146, 0151 and 0153. No command is added.

## Files this record's change must touch

- `docs/decisions/0154-s2-t21-visible-credit-moved-to-s3.md` (this record) and the decision index of `docs/README.md`.
- `TASKS.md`: S2-T21 (the line of item 6), S2-T10 (the line of item 7), S3-T24 (item 3), S3-T09, S3-T12, S3-T14 and
  S3-T02 (item 4).
- The gate working papers (row C-P4), which are not tracked.
- Not touched: AGENTS.md, CLAUDE.md, documents 03, 04, 12, 14 and 15, `OPEN_ITEMS.md`, `PROGRESS.md` (the gate record
  appends its own rows), and any code or test.

## What would change this decision

- A slice S2 task, release step or reader that is found to read the rendered credit. The constituent would then
  return to slice S2.
- The lead's selected-release confirmation failing. The S2 box would then stay open on its S2 constituents; this
  record changes nothing about that.

## Other S2 boxes with an S3 or owner dependency (listed for the owner; none is moved by this record)

This table records the state at about 13:55 on 2026-12-04, before the owner's answers of about 14:20 on S2-T24#4, S2-T26#5 (explicit unknowns allowed under decision 0149) and S2-T23#4 (OI-440, a narrowing); those answers are recorded by their own boxes' gate entries, not here.

Of the open path boxes on main, only S2-T21#1 waits on a slice S3 task. Carried boxes with S3 consumers (for example
S2-T29#11 to S3-T12#11 under decision 0098) are already off the path. The boxes with an owner dependency are these:

| Box | State on 2026-12-04, about 13:55 | Exact dependency | Anchor |
|---|---|---|---|
| S2-T24#4, "HS revision, units, coverage and reporter reconciliation recorded" | Open. Twelve paired Comtrade selections proven and classified `consistent_below_cap`, with two approvals as run-folder evidence only; reporter reconciliation open (no bindings or causes); the BACI part waits for the ordinary build-public after train S2-68 merges | Owner part done: decision 0149 accepted option A on 2026-12-03. Still open under 0149 **What stays open whichever option is chosen**: completeness, which needs a provider statement or receipt that `count` has no server cap, plus the keyed tier's reset, quota scope, period and product limits, exhaustion signal and redirect hosts. Open question for the owner: may the box record these as explicit unknowns, or must they be proved? | decision 0149, **Acceptance** and **What stays open whichever option is chosen**; L-3791 item 3; L-3806 item 3 |
| S2-T26#5, "portal imports, Comtrade reporter/mirror and BACI compared by partner/year ..., unknowns explicit" | Open. The comparison does not exist yet (no bindings, causes or obstacles); BACI not yet read; the Comtrade pairs held in the lead's shell, not bound | Same 0149 limits, which this box's own words allow as "unknowns explicit"; then the lead-path comparison and BACI read | decision 0149, as above; L-3791 item 3 |
| S2-T23#4, "free daily/per-call budgets recorded without keys" | Open (box note on main: not met). The publisher read of 10:46 found all three fields absent; one page needs a sign-in | OI-440 is the owner's choice: a narrower recording (a value narrowing) or a signed-in portal read on the owner's account | L-3795 item 6; L-3805 item 5; OI-440 |
| S2-T16#13 and #14, the owner's monthly credit cap and the capped keyed run | Open. The rebuild of the extractor is in progress; the keyed run follows from the lead's shell | The owner's paid plan. The credit hold was retired by the owner's words at 10:42, so no owner decision is outstanding; the run spends included credits only | decision 0064 item 8; L-3795 item 1 |
| S2-T35#1 | Open. The owner chose option (c) for the H2 case at 10:32 | Decision 0153 (on train S2-69) must be effective on main; the rest of the box then needs its own evidence. No owner decision is outstanding | decision 0153 items 1 and 10 |
| S2-T29#19, the browser-capture route | Open; the lead suite runs, then two readers | Conditional only: a source that needs a login becomes a set-up or spend choice the lead lists for the owner, and nothing is read behind a login until the owner holds it. The box's own words provide for that list | TASKS.md S2-T29, that box |

S2-T10#1 to #4 depend on every other box. They gain the exclusion of item 7 if option A is chosen. S2-T23#1 is not
listed: L-3805 item 5 rules that nothing but the Comtrade activation itself waits on OI-440.

## Sources

- TASKS.md: **S2-T21 — The registry loader follows decision 0026**, **S2-T10**, **S3-T02 — Public release load in two
  stores**, **S3-T09 — Stage, Brief, Fact chip and source chain**, **S3-T12 — The living map's Public layers**,
  **S3-T14 — Public context cards of the self-serve sources** and **S3-T24 — Mounted Public release and source-chain
  transport with live parity**.
- `docs/gate/S2-T21-1-CREDIT-TRACE.md`, **Criterion and boundary**, **Consumer evidence and missing calls** and
  **Remaining change and limits**.
- Document 03 DAT-85, DAT-105 and DAT-106, and the DAT-85 and `source_registry` wording of train S2-67 (pull request 245).
- Document 04 PUB-12 and PUB-13; document 12 TST-165, TST-168 and TST-280; document 14 PLN-32.
- Decisions 0026, 0098 (items 5 and 8, **Box carry ledger**, **Complete box inventory**), 0146 item 4, 0149, 0151
  item 4 and 0153 (items 1, 6 and 8 to 10).
- Lead rulings L-3627 item 1, L-3655 item 1, L-3791 item 3, L-3795 items 1 and 6, L-3805 item 5, L-3806 item 3 and
  L-3819 item 3; the owner's order of 2026-12-04 13:36, items B and D; the full S2 audit of 2026-12-03, row 15.
- Pull request 152 (predicted S3 train) for the receivers' current state.
