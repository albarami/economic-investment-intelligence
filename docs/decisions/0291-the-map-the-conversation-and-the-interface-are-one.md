# Decision 0291: The map, the conversation and the interface are one, and eight requirements prove it

| | |
|---|---|
| Status | Proposed, 2026-12-28. It takes effect when it merges after an independent read by a maker other than its writer. It claims no code, test, measurement or passed check. The graphics-card condition of row Q14 and the rows "A second ordering of what was found" and "Dated pictures from above" are amended by [decision 0329](0329-one-table-for-every-use-of-the-graphics-card.md). [Decision 0331](0331-each-trial-has-a-comparison-a-user-and-a-delivery.md) gives each row of "One home for each part and each source" from "Search by meaning in several languages" on a comparison, a user and a delivery |
| Date | 2026-12-28 |
| Owner | Lead 1 |
| Decided by | The owner, 2026-12-28: the direction of items 1 to 4. The homes and the tests below are the lead's proposal |
| Amends | [TASKS.md](../../TASKS.md): one amendment line for each box that items 5 and 6 name, and one line without a box in S8-T14. [Document 14](../14_IMPLEMENTATION_PLAN.md): one section and one line in each of slices S4 to S8. The [decision index](../README.md) by one entry. [Decision 0266](0266-nineteen-requirements-on-any-question.md): requirements Q20 to Q23 join its nineteen |
| Does not amend | Rules 16 to 32 of `AGENTS.md` and `CLAUDE.md`, any privacy, source or release rule, any gate, and the records that item 9 names |
| Purpose | Give the direction a place in the plan that exists, without a second plan |
| Read first | Decisions 0263, 0266, 0271 and 0276; TASKS.md, S6-T37 to S6-T39, S8-T01, S8-T03 and S8-T12 to S8-T19 |

## Context

The plan already has tasks for the map, for typed questions, for the parts of an answer and for the public sources. Each has tests of its own. Few of these tests prove that the parts act as one product, or that every held source is accounted for.

## Decision

1. **One product.** A visitor can begin with a question or with a press on the map. Each answer helps with one decision, shows the places and the evidence behind it, and lets the visitor change it. What a visitor can change by hand, a question can change through a checked action. A press that changes the question also changes the answer.
2. **One state.** The map, the conversation and the interface read and change one state with a revision.
   - It holds keys only: the selection and its kind, the activity, the period, the means of travel, the places compared, the criteria, the release and the last accepted action. It never holds the visitor's sentence.
   - A new turn changes only what it names. Moving the map alone changes no analysis. "Here" can mean a building, a drawn shape or the visible map; when that is not clear, the page asks.
   - The answer, the marks, the legend and the arrangement belong to the same revision. A late answer to an earlier revision changes nothing. After a failure the last valid selection stays. Undo restores the state before, and Reset clears it.
3. **The answer first.** On the page the direct answer stands first, then the most useful visual, then one next action. A limit that changes the meaning of a figure stays beside that figure. The source is one press away. No operational identifier stands on the page. This is the order of reading. The order in time of S8-T15, where the map moves before the first sentence is complete, stays.
4. **All held evidence is accounted for.** Every public source and every outside service of the plan has a line: what it helps to decide, where it is used, or the first step that is missing. A line is no permission to collect, to call a service or to spend.
5. **Eight acceptance requirements.** I01 to I08 below are references for acceptance. They are never tasks of their own, and nothing starts because of them. Each is met when the boxes of its homes are ticked by the rules of their tasks.
6. **Boxes.** A home gets a new box only for what its task does not demand yet, for I01 to I08, for Q4, Q9, Q10, Q14, Q15, Q17, Q19, Q20, Q21 and Q23, and for the parts of item 11. A box belongs to its task alone.
7. **S8 owns the integrated assistant, and each proven piece ships by itself.** A piece that has passed its own checks goes out by the ordinary release path. No release waits for this record or for the whole of S8. S3-T41 to S3-T43 keep their place and their text; S8 reuses what they build.
8. **What this record replaces.** An earlier working draft limited questions to fixed wordings. That is no longer the target: an exact match serves names, dates and protection checks, and it is never the limit of what can be asked. The earlier working lists of source priorities are replaced too.
9. **What this record does not touch.**
   - A model calculates nothing and writes no word on the screen.
   - The privacy rules stand. No synthetic or simulated figure becomes a fact about a real building or person.
   - [Decision 0271](0271-the-words-of-a-question-stay-here.md) stands: the words of a question stay here.
   - [Decision 0276](0276-typed-questions-are-withdrawn-until-measured.md) stands: typed questions stay withdrawn until its item 4 is met. Tests of typed questions under this record use invented questions and open nothing to visitors.
   - No recovery copy of the product and no automatic fallback route is built before the end of slice S11. S8-T14 is paused until a later decision of the owner. The template writer of rules 20 and 22 is part of the main path and stays. Tested code that answers without a model (Q3) is also part of the main path and is no fallback route in this sense. Item 4 of decision 0263 is not amended here.
   - No experiment, model, service or training is approved here.
10. **Lists that create no task.** Fifteen wishes from a study of the map's objects were once grouped under the proposed name "S7-T37". They stay one list of gaps, and no such task exists. S3-T40 stays what it is: a proposal of decision 0266, queued and not started by this record. Eight rows of the working source list name a source that already has another key. They stay as aliases, and the same evidence is not collected twice.
11. **The parts of the intelligence have homes too.** The two tables "What a conversation about places needs" and "One home for each part and each source" below say where each part is proven. The library of questions gives examples and tests, and it is never a list of the sentences that may be asked. Each comparison uses the same unseen families, a baseline, a useful gain and limits for time and cost that are fixed before the run, by language. The simplest method that qualifies is kept, and a result that is not better is written down. A comparison opens nothing to visitors.

## The eight requirements

The owner of a requirement keeps its evidence together. The owner of each task stays as TASKS.md has it.

| ID | Requirement | Homes | Owner | Deliverable | Decisive test |
|---|---|---|---|---|---|
| I01 | Every kind of value keeps its meaning from the source to the screen | S4-T01 for the release, S6-T04 for the page; S2-T01 for the registry and S3-T41 for the list of reads | Lead 2 | A line for each source with its aliases, unit, place, period, permitted use, map action and component | A value, a range, a text, a class, a shape, a series, a withheld value, a missing value and a zero come back unchanged, and the page draws and says each as it is |
| I02 | Every Public table of the release contract reaches a question or names its first gap, also when the release leaves it out | S6-T04; S6-T01 and the tasks of slice S7 for the evidence | Lead 2 | A list from table to follow-up question | A table without a line and a step without its test fail |
| I03 | Travel is one journey | S4-T04, S4-T08, S4-T18, S5-T09, S5-T14, S6-T07, S6-T08, S6-T13, S6-T19, S7-T28 | Lead 1 | One route and commuting journey, with released flows, routes and the optional live view kept apart | Another hour changes the map and the answer together |
| I04 | A press and a question do the same | S6-T37, S6-T38, S6-T39, S8-T15, S8-T16, S8-T19; S8-T10 for speech | Lead 3 | The five standing examples of decision 0266, by press and by question, in both languages | Both ways end in the same state; undo, a missed press and the next reference work |
| I05 | Evidence can be combined, and only where it fits | S6-T01, S6-T11, S6-T12, the calculations of slice S7, S8-T01, S8-T03 | Lead 3 | A ratio, a change, a ranking by several criteria and a profile of an area | A misfit of area, period or unit, a double count and a missing denominator are refused |
| I06 | The interface is put together from tested parts and is understood | S6-T04, S6-T33, S6-T34, S6-T35, S8-T03, S8-T15 | Lead 2 | Answers from closed components, facts and templates | A new reader states the answer, its scope and its main limit without opening a source, on a phone, on a large screen and in Arabic |
| I07 | Every group of visitors has a whole journey | S7-T13 for the journeys, S8-T12, S8-T13, S10-T04 | Lead 2 | Two turns or more for each profile, and one journey of five turns that keeps every condition, over the fifteen groups of [decision 0263](0263-the-map-reads-any-question.md) | An independent use of one whole journey for each group on the exact release; the few journeys by hand on the live page are ordinary use, large runs stay on the test copy, and the two are counted apart |
| I08 | The page asks once, and only when it matters, and it says truly why something is missing | S8-T01, S8-T17, S8-T19 | Lead 3 | One short question back that keeps all the rest, and five separate reasons for missing evidence | Clear requests get no question; held evidence is never called absent |

## Q1 to Q23: where each requirement lives

Decision 0266 holds the tests of Q1 to Q19, and its table stays. This table adds Q20 to Q23 and says for each row what no box demands yet. "Corrected" marks a home that differs from the first working list.

| No. | Requirement in one line | Homes | What is missing |
|---|---|---|---|
| Q1 | Any question in the visitor's own words, in English or Arabic | S3-T41, S3-T42, S8-T01 | Nothing in the plan; typed questions wait for decision 0276 item 4 |
| Q2 | No answer is built for one sentence | S3-T42 | Nothing |
| Q3 | Without the model the page still answers | S3-T37, S3-T39, S3-T42 (corrected: the first list named no task for the page join) | Typed text waits for decision 0276 item 4 |
| Q4 | The strongest model is part of the product, and its cost is measured | S3-T41, S3-T43, S8-T02 | Nothing with the new box of S8-T02 on several steps |
| Q5 | One mind finds evidence, works the map and builds the answer | S3-T41, S3-T42 | Nothing |
| Q6 | A question can do what a hand can do on the map | S3-T42, S8-T15 (corrected: not S8-T02) | Nothing for the controls that exist |
| Q7 | The parts of an answer are chosen for this question and this visitor | S3-T42, S3-T35, S6-T33, S8-T15 | Nothing |
| Q8 | A press and a typed question are one conversation | S3-T42, S8-T16 (corrected: not S6-T20, which is the talent near a site) | Nothing with I04 |
| Q9 | A press on a building shows all that is held about it, inside the privacy rules | S3-T40, S3-T17, S6-T01, S6-T02, S6-T37, S6-T40 | Nothing in the plan with the new box of S6-T40. The source is missing: no listing source with written terms is registered, so the page says that no dated offer is held |
| Q10 | Each trade is served in the order in which its expert asks | S3-T41, S3-T42, S8-T17 (corrected: no single task of slice S6 holds it) | Nothing with the new box of S8-T17 on the fifteen groups |
| Q11 | Tested code, one index, search by meaning and a graph lie under the model | S3-T41, S2-T04, S3-T03, S6-T30, S6-T38, S8-T01 | Nothing |
| Q12 | A fast sorter and a second reader are tried offline | S8-T13 (corrected: not S8-T12) | Nothing |
| Q13 | Thousands of questions are run when the system is complete | S8-T12, S8-T13 | Nothing |
| Q14 | The model reaches all that is served and all methods | S3-T41, S6-T27, S6-T29, S6-T30, S6-T32 | Nothing in the plan with the new box of S6-T29. The input is missing: the hourly series of S4-T04, S4-T08 and S4-T17. Its condition for a graphics card stands (amended by [decision 0329](0329-one-table-for-every-use-of-the-graphics-card.md) item 2: a missed CPU limit is no longer needed), and no run is allowed by this record |
| Q15 | Travel and commuting can be asked | S4-T04, S4-T08, S4-T18, S5-T09, S5-T14, S6-T08, S6-T13, S6-T20, S7-T28 | Nothing in the plan with the new box of S5-T14. The input is missing: the speeds by hour of S5-T09 and a calculation towards a place |
| Q16 | Held evidence is announced, and what no source gives is said plainly | S3-T42, S8-T01 | Nothing with I08 |
| Q17 | Only the new design, read by several makers as visitors | S3-T35, S3-T10, decision 0266 item 5 | Nothing with the new box of S3-T35, which keeps the table of the readers to the end of slice S11 |
| Q18 | Five standing examples pass in both languages | S3-T41, S3-T42, S8-T16 | Nothing |
| Q19 | Never the pay or skills of one person or one company; averages of areas can be asked | S6-T02, S6-T20, S3-T40, S3-T41, S3-T42, S4-T15 | Nothing in the plan with the new box of S7-T08. The source is missing: no measured skill, and pay by activity for the whole country only |
| Q20 | The system checks that the answer fits the question before it shows it | S3-T41, S3-T43, S8-T03, S8-T13 (corrected: S8-T02 is the call of the model and holds no such check) | Nothing with the new boxes of S8-T03 on the check and S8-T13 on the count |
| Q21 | The system learns from its mistakes, without a visitor's words | S8-T12, S8-T13 | Nothing with the new box of S8-T13 on repaired misses |
| Q22 | When a question is not clear, the page asks for the one missing thing | S3-T41, S8-T01, S8-T17 (corrected: not S8-T02) | Nothing with I08 for S8; before that S3-T41 returns one closed question and does not count needless ones |
| Q23 | Every built part can be used alone and with others | S3-T41, S3-T42, S8-T01 (corrected: not S8-T02) | Nothing with the new box of S8-T01 on the list of parts |

Each of the 23 now has a home for all it asks. A home is a place in the plan and no proof: Q9, Q14, Q15 and Q19 wait for a source or an input that is not held, and the page says so until it is.

## What a conversation about places needs

| Part | Homes | What must be shown |
|---|---|---|
| Language | S8-T01, S8-T02, S8-T10, S8-T17 | A new question, typed or spoken where that is allowed, keeps every condition through its follow-ups in both languages |
| Meaning | S6-T30, S8-T01 | Another wording finds the same thing, an exact name stays exact, and a trade that only sounds alike is refused |
| Finding evidence | S6-T04, S8-T01, S8-T03 | A passage comes with its version and scope, and it never supplies a number or a command |
| The graph | S2-T04, S7-T19, S7-T22 | Verified Public links only, never of a firm, an owner or a person; a registered address, a place that is in use and mere nearness are three things |
| The decision behind a question | S7-T12, S7-T13, S8-T17 | A profile leads to evidence, to what must come first and to the next question; the visitor corrects a wrong guess and is never made to choose a profile |
| Planning in steps | S8-T01, S8-T02, S8-T03 | Allowed steps only, each result checked, one question back when it is needed, and a safe stop |
| Calculation and check | S6-T11, S7-T13, S8-T03 | Every comparison, choice and rank comes again from the same inputs and code |
| Place and travel | S4-T18, S5-T14, S6-T13, S7-T28 | The right direction, at the hour asked for, on an area that is served |
| Map and interface | S6-T33, S6-T34, S6-T35, S8-T15, S8-T16, S8-T19 | Choosing two buildings updates the comparison; changing one condition keeps the others |

## One home for each part and each source

The task named here records the choice, and others use its evidence. Each of these is an option to be proven. None is bought, installed, trained or called by this record.

| Part or source | Task that decides | What it is measured against, and what stays |
|---|---|---|
| Search by meaning in several languages | S6-T30 | Word search, search by meaning and both together, by language, on the same unseen families. Finding a similar place and finding what a question means are measured apart |
| A second ordering of what was found | S8-T01 (amended by [decision 0329](0329-one-table-for-every-use-of-the-graphics-card.md) item 5: S6-T30 measures it, S8-T01 alone uses it) | The same list with and without it: relevant evidence at the top, wrong places, answers held back, time and memory |
| Search along the graph | S7-T19 | Search alone against search with verified Public paths. A link without evidence, a circle taken for a second proof and a figure counted twice fail |
| A graph database | S7-T22 | Fixed queries first. OI-12 opens again only for a permitted feed that needs more than four steps; [decision 0005](0005-economic-graph-as-tables-neo4j-deferred.md) stands |
| A vector extension of the database | S6-T30 | The exact index in the process first; an extension only after a measured miss and with a decision of its own |
| A record of experiments | S6-T27 | The present evidence ledger against a local tracker; one record is kept, and nothing is uploaded |
| Timing of each step of an answer | S8-T05 | Invented examples only, checked again in S9-T03; no visitor text, place, identifier or second log of questions; a planted forbidden field is refused before it is stored |
| The release grid | S5-T02 | It exists. No new grid, no finer figure and no spreading of a published total |
| A model of the road network | S6-T29 | One transport experiment against the present baselines; simulated and observed traffic stay apart |
| Regression with place | S6-T32 | The present model without place is the baseline; validation on areas that lie apart |
| Concentrations on the map | S7-T23 | The present map without them is the baseline; stable over borders and periods. A cluster alone shows no unmet demand |
| Trees learned from examples | S6-T17 for demand, S6-T27 for series | Simple baselines on a target that can be measured. No rent is derived from a listing without a reviewed target and method |
| Forecasts over time | S6-T27 | The seasonal baseline, splits in time, the error on unseen periods and the share that the interval covers, by area and horizon |
| The choice among several places | S7-T14 | Travel alone is the baseline, with the travel times of S5-T14; distance, competing places and totals are checked, and it stays a scenario |
| An order learned from examples | S8-T13 | The fixed order is the baseline. The ranking of places for a business stays open code with visible criteria |
| Adapting a model by training | S8-T05 | Only after a measured gap, on checked and permitted material, and with a permission of its own, which this record does not give |
| Effects of a measure | S7-T16 | A study of what could be shown at all. Causal claims stay refused |
| Offers of premises | S6-T40 | Q9 |
| Road traffic of the past | S6-T19 | A right of its own is needed for past figures; nothing of a live reply is stored; the simulation of S4-T08 stays apart |
| The hotel market | S4-T07, shown in S7-T12 | By class, unit and period on the published geography; no national figure on one site, no plain mean of rates, and an empty refresh never replaces a full table |
| Dated pictures from above | S7-T31 | Date, credit, resolution and right of use first; a picture alone shows neither building work nor use. No change is measured before a later decision (amended by [decision 0329](0329-one-table-for-every-use-of-the-graphics-card.md) item 7, which names what must exist first) |
| Openings and closures | S6-T15, shown in S7-T10 | Licence events, stock and businesses at work are three things; the survival of one business is never derived |
| What households spend | S7-T04, shown in S7-T12 | National, by group of goods; two tables that are never joined |

## Consequences

- No box is ticked, no task is added, no task starts, no release waits and no hold is loosened by this record.
- The new boxes stand in S3-T35, S4-T01, S5-T14, S6-T04, S6-T13, S6-T29, S6-T37, S6-T38, S6-T39, S6-T40, S7-T04, S7-T08, S7-T13, S7-T28, S8-T01, S8-T02, S8-T03, S8-T05, S8-T12, S8-T13, S8-T15, S8-T16, S8-T17 and S8-T19. S8-T14 gets a line that says it is paused, without a box. The other homes keep their text: what the requirement needs from them is demanded there already.
- The combination of a trade with an exclusion by travel time needs S5-T14 and S6-T13. A straight line never stands in for it.
- Undo: revert the one change. No data and no code depend on it.

## Sources

- The owner's direction of 28 December 2026 and the list of requirements Q1 to Q23, both held by the lead.
- Decisions 0263, 0266, 0271 and 0276, and TASKS.md at the commit under this record.
