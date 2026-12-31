# Decision 0331: Each trial has a comparison, a user and a delivery

| | |
|---|---|
| Status | Proposed, 2026-12-31. It takes effect when it merges after an independent read by a maker other than its writer. It claims no code, run, measurement or passed check |
| Date | 2026-12-31 |
| Owner | Lead 1 |
| Decided by | The owner's direction of 31 December 2026: the plan holds every method and every source that was asked for, each once, with its proof. The wording, the split between tasks and the proposed deliveries are the lead's proposal |
| Amends | [Decision 0291](0291-the-map-the-conversation-and-the-interface-are-one.md): the table "One home for each part and each source", by the columns of the table below. [Decision 0329](0329-one-table-for-every-use-of-the-graphics-card.md) item 2, by the proof of item 3 below. [TASKS.md](../../TASKS.md): one amendment line each in 38 tasks |
| Does not amend | The homes that decision 0291 gives; the conditions of decisions 0005, 0019, 0038 and 0280; any privacy, source, release or rights rule; any gate, review, test, limit or tolerance. It approves no download, training, purchase, service or source |
| Purpose | Let nobody call a method planned that has no comparison, no user or no delivery, and let nobody take a trial for a finished feature |
| Read first | Decision 0291, "One home for each part and each source"; decision 0329 items 2 to 9; decision 0280 items 5 to 8; decision 0038 items 1 to 7; AGENTS.md rules 10, 12, 16 to 18, 25 and 27 to 32 |

## Context

Decision 0291 gives 23 methods and sources one home each. A comparison with the full wording of the requests found that a home alone is not enough. For most of the 23 nothing said what the method is compared with, who uses the result, and by which delivery it is tried. Five checks lacked one piece of proof each, and nothing said how the use of the graphics card is proved.

## Decision

1. **The table of trials below stands beside the table of decision 0291.** The home stays where it is. "Used by" names the task that a visitor meets. "Delivery" names the release by which the trial is carried out, or its missing prerequisite is written down. It is not a promise to ship the method.
2. **One protocol for each trial.**
   - Before any result is seen, the task records the method of today that it is compared with, the smallest gain that would be useful, the split into seen and unseen cases, and the limits of cost, safety, error and time.
   - Afterwards it records the result, the reason, the adoption or the rejection, the method that is kept, the delivery that uses it and the first use that was seen there.
   - A failed trial and one that was not carried out stay visible, each with its reason. The need behind it stays open, and the method of today goes on serving it.
   - A planted result without the record made before it fails, and so does a planted adoption without a comparison.
   - No trial leads to a subscription, and none is adopted on the word of an outside benchmark alone.
3. **Proof that the graphics card was used.** This adds to item 2 of decision 0329. A run that claims the card keeps the device and the software behind it that were chosen, a trace that shows the model's own operation on that device, the same run key and input sums in the trace and in the result, the peak memory, and the CPU reference on the same split. An installed card, a flag that says "available" and a load from another program prove nothing. A planted run on the CPU that claims the card fails. The rule holds for S6-T17, S6-T27, S6-T29, S6-T30, S6-T31 and S7-T31.
4. **The collection of questions.** The 6,469 development examples and the 597 chains of questions are matched by their stable keys and are never added together. Each one that is left out carries its reason, and each missing label is counted. The questions with their expected answers are prepared in one lane, the test program in another, and the hidden labels lie with the evaluator alone.
5. **The comparison of planners is that of decision 0280,** with its 120 conversations, here planned with 360 turns, its three arms and its three repeats. The list that was drawn is named by its sum before the first call. Finding evidence, planning and both together are measured apart. A cost that the provider does not state stays "unknown".
6. **Aims, in English and in Arabic apart.** Intent 95 per cent; the right plan 95; the evidence found at a fixed depth 98; the right visible action on the map 99; whole conversations 90; the first view understood 90. They are aims and never present results. Each report gives its number of cases and its uncertainty. A figure without a source, a breach of privacy and a calculation by a model are counted too, and none may be found. The report also gives needless questions back, false "not held" answers, the share of questions answered, the time, and the cost of one right answer and of one whole conversation, with the failed attempts in it. A stricter mark that stands elsewhere stays.
7. **Results that stay behind the page.** Four entries of the plan end in a check of slice S8. Their results reach a visitor only through a named task: row Q12 of decision 0291 through S8-T03, the timing of each step and the adapted model through S8-T06, and the learned order through S8-T01. Watching for failures after that (S9-T03), and reproducing, running cost, capacity and hand-over of the real release (S11-T02, S11-T05), stay duties of their own.
8. **Deliveries are kept in one place.** Record 0308 proposes one register of deliveries. It is not merged. Until then the numbers in the tables below are planning numbers. When it merges, each row enters that register once, under the numbers that stand there. Its checker then has to name a task, a test and a user that were each taken out of a test copy. The voice is settled there and not here.

## The trials

| Key | Method or source | Home | Compared with | What decides | Used by | Delivery |
|---|---|---|---|---|---|---|
| METHOD-01 | Search by meaning: BGE-M3, mE5 and others, alone and joined with word search | S6-T30 | The word search, exact names first | Evidence found at a fixed depth on unseen families, wrong places, wrong intents, time, memory, by language; a question without a supported answer is logged | S8-T01 | 33 |
| METHOD-02 | A second ordering with a cross-encoder such as bge-reranker-v2-m3 | S6-T30, by decision 0329 item 5 | The same list without it | More right plans that can be run, at a delay that is accepted; gain and delay are measured apart from the search | S8-T01 | 33 |
| METHOD-03 | Search along the graph (GraphRAG) | S7-T19 | The same inputs and the same planner without the graph, by a direct look-up | Each link has its evidence and its right of use, and each step is checked on the map; no circle counts as a second proof; no figure counts twice; no firm, owner or person is a node | S7-T19 | 28 |
| METHOD-04 | A graph database, Neo4j | S7-T22 | The fixed queries of today, on the same cases and the same bounded paths | Same answers, start time, delay and total cost; only under decision 0005, and a cloud service only with a permission of its own and invented cases | S7-T19 | 28 |
| METHOD-05 | A vector extension of the database (pgvector) | S6-T30 | The exact index in the process | Only after a measured miss of size, with the same vectors and questions: same answers, rebuild, load, memory, work without a network; no credit for a gain of the search | S8-T01 | 33 |
| METHOD-06 | A record of experiments (MLflow) | S6-T27 | The evidence ledger of today | One forecast is made again from its record alone: inputs, code, settings and seed; nothing is uploaded; one record is kept | S6-T27 | 23 |
| METHOD-07 | Timing of each step of an answer (Langfuse, run by ourselves) | S8-T05 | The replay of today | Time and failure of each step on invented examples; a planted forbidden field is refused before it is stored, and so is a private question or a credential | S8-T06 | 33 |
| METHOD-08 | The release grid (H3) | S5-T02 | Nothing: it is in use | A whole released area gives the same cells and the same treatment again, checked in delivery 20 and repeated for delivery 21; no second grid | S6-T02#10, the first pay view | 20 |
| METHOD-09 | A model of the road network (PyTorch Geometric) | S6-T29 | The historical mean and a simple network | Error on unseen roads and hours; a good demand figure does not prove a route | S6-T17 | 24 |
| METHOD-10 | Regression with place | S6-T32 | The present model without place | Error on areas that lie apart, and what pattern the errors still show on the map; repeated with the demand model of S6-T17 | S6-T11 | 24 |
| METHOD-11 | Concentrations on the map | S7-T23 | The present map without them | Stable over borders and periods, against a stated pattern of chance | S7-T23 | 31 |
| METHOD-12 | Boosted trees: XGBoost and CatBoost | S6-T17, and S6-T27 for series | The simple baselines of decision 0329 item 6 | Error in later periods and in unseen areas; a gain only in places already seen is a rejection | S6-T17 | 24 |
| METHOD-13 | Forecasts over time, with pretrained models | S6-T27 | The seasonal baseline and the statistical ensemble | Error by horizon and the share that the interval covers, on unseen periods | S6-T27 | 23 |
| METHOD-14 | The choice among several places (gravity models) | S7-T14 | Travel alone | Fall with distance, competing places and totals; visible criteria are changed, and the ranks and their stability come out the same again; no place is recommended | S7-T14 | 30 |
| METHOD-15 | An order learned from examples | S8-T13 | The fixed order | The right tool for unseen questions, measured apart from METHOD-02 | S8-T01 | 33 |
| METHOD-16 | Adapting a model: LoRA, distillation, contrastive learning, supervised training | S8-T05 | The strongest model without it | Whole unseen conversations, the same for the adapted and the unchanged model. Only after a measured gap, and with a permission of its own | S8-T06 | 33 |
| METHOD-17 | Effects of a measure | S7-T16 | The scenario of today | Whether date, comparison group and course before the measure allow any statement at all, and how far a result depends on these choices; causal claims stay refused | S7-T16 | 30 |
| METHOD-18 | Offers of premises | S6-T40 | The asking rents by area of today | Rights, coverage, age, the exact unit, doubled and withdrawn offers; an asking rent is not a signed rent | S6-T40 | 25 |
| METHOD-19 | Road traffic of the past | S6-T19 | The simulated flows of S4-T08 | Whether a right to past figures exists, checked for delivery 25 and again by delivery 26; neither live traffic nor simulated flows prove that the past is covered; a live reply is never stored | S6-T19 | 25 |
| METHOD-20 | The hotel market | S4-T07, shown in S7-T12 | The published tables as they are | One class, unit, period and season; no national figure on one site; figures of visitors alone prove neither the occupancy nor the room rates | S7-T12 | 30 |
| METHOD-21 | Change between dated pictures | S7-T31 | "No change", and the plain difference | Two dates with the right of use and the same footprint, under decision 0329 item 7; the base map stays apart from the stored analysis | S7-T31 | 32 |
| METHOD-22 | Openings and closures | S6-T15, shown in S7-T10 | The licence counts as published | Licence events, stock and businesses at work stay three things; changes of identity are reconciled, so that a new name or number is neither an opening nor a closure | S7-T10 | 30 |
| METHOD-23 | What households spend | S7-T04, shown in S7-T12 | The published national table | National, by group of goods; wages and spending stay apart; spending by area only with a licence and on the geography that it supports | S7-T12 | 30 |

## Five checks that lacked a piece of proof

| Need | Tasks | What is added |
|---|---|---|
| Free premises | S6-T40, S6-T37 | A person picks a unit, changes the date and then picks another building: the inspector, the next question and undo agree. An offer that ran out never makes a building empty |
| Use of the graphics card | S6-T17, S6-T27, S6-T29, S6-T30, S6-T31, S7-T31 | Item 3 |
| A time of arrival | S5-T14, S6-T13, S7-T28 | One latest time of arrival runs through all three. Changed on the map, it changes the shown time, direction, area and comparison, and the question for the latest departure follows it; undo brings all back. A way out, or an hour without data, never answers a question about the way in |
| Readers of the page | S3-T35, S7-T13, S10-T04 | One record for each release: the changed page, what a reader understood first, the limit that mattered, the next step taken, the fault and its second test, up to the Arabic sign-off. A translated label alone proves nothing. It goes on through slice S11 |
| Skills and pay | S4-T03, S4-T15, S6-T02, S6-T20, S7-T08 | When a source changes, its definitions and its coverage stay with it. A national value called local, a vacancy taken for a skill that people have, and any pay of one company are each refused, in the first view and in the later one alike |

## Consequences

- No task is added, no box is ticked and no gate waits for a trial.
- Each of the 38 amended tasks gets one line in TASKS.md that names this record. S4-T07, S6-T11, S6-T15 and S7-T04 stand in the tables and change nothing.
- The line for S5-T02, and seven more, carry no box; they only say where the box stands.
- Undo: revert the one change. No data and no code depend on it.

## Alternatives

- **Write the comparisons into decision 0291.** It is the record of the homes. A second table with its own reader is easier to check and to undo.
- **Wait for the register of record 0308.** The comparisons are needed before the first trial, and the register can take them over as they stand.

## For the reviewer

1. The delivery numbers come from the lead's planning list. The repository does not define them yet; item 8 says so.
2. The aims of item 6 are proposals. No source shows that they can be reached.
3. The wording "360 turns" and the order "finding, planning, both" in item 5 are new. All else about that comparison stands in decision 0280, and where the two differ decision 0280 holds.
4. The names of libraries and models are candidates. None was read up, fetched or tried for this record.

5. METHOD-20, METHOD-22 and METHOD-23 name the task of decision 0291 that owns the method first, and then the task that shows it, which is the one the list asked for.

## Not checked

- No run was made. Whether each right of use exists for METHOD-18, METHOD-19 and METHOD-21 is not known.

## Sources

Decisions 0005, 0038, 0266, 0280, 0291 and 0329 and TASKS.md at the commit under this record; the proposed record 0308; the owner's directions of 29 and 31 December 2026, held by the lead. No external source is used.
