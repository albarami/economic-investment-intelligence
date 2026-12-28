# Decision 0266: Nineteen requirements on any question, each with its task and its test

| | |
|---|---|
| Status | Proposed, 2026-12-26. It takes effect when it merges after an independent read by a maker other than its writer. It claims no code, test, measurement or passed check |
| Date | 2026-12-26 |
| Owner | Lead 1 |
| Decided by | The owner, 2026-12-26: what was asked for in the conversations of that day stands in the plan, so that nobody has to remember it |
| Amends | [Decision 0263](0263-the-map-reads-any-question.md) item 12: the second look of the model at the results leaves S8 and becomes task S3-T43, with what item 17 of that record lets it see. [Decision 0254](0254-a-home-in-the-plan-for-seventeen-map-and-evidence-requests.md) item 2: the published building number and the zoning at the pressed place go from S6-T37 to S3-T40 for the pressed building. [TASKS.md](../../TASKS.md): the new tasks S3-T40 and S3-T43 and one amendment line in S3-T41, S3-T42, S5-T14, S6-T02, S6-T30, S6-T37, S8-T13 and S8-T15. [Document 14](../14_IMPLEMENTATION_PLAN.md) and the [decision index](../README.md) by one entry each |
| Does not amend | Rules 16 to 32 of `AGENTS.md` and `CLAUDE.md`, any privacy, source or release rule, any gate |
| Purpose | One table from each requirement to the task that builds it and to the test that proves it |
| Read first | Decisions 0261, 0263 and 0044; TASKS.md, S3-T37 to S3-T43, S8-T01, S8-T02, S8-T12 and S8-T13 |

## Context

Decision 0263 lets a model read any question, move the map and arrange the answer. The requirements behind it were given in nineteen points. Most of them have a task already. Some had no test, and two had no task. An earlier list gave three of them to tasks that do something else; the table corrects this.

## Decision

1. **The table below is the home of the nineteen.** A requirement is met when each box named in its row is ticked by the rules of its task. A row is changed only by a decision record.
2. **What stays true for all of them.** The model computes nothing and writes no figure and no word on the screen. Every figure comes from tested code with its source. Keys stay in the environment. No private input is sent. A limit for each visitor and for the service protects against machines. A maker other than the builder reads every piece.
3. **The second look (S3-T43).** After the first reads have answered, the model may look once more. What it sees and what it may do stand in decision 0263 item 17 and nowhere else: the released figures of the completed reads for a place that was named, each with its key, unit, period and source; for a place that was pressed nothing that is finer than its district and municipality; and never a raw position, a private input or the pay or skills of one person or one company. Code computes every figure and shows it.
4. **Every new read opens itself to questions.** A task of any slice that serves a new read or method adds its line to the closed file of S3-T41 in the same pull request, with the words that people use for it in both languages; the test of S3-T41 fails without it. This is how the hours of the day, travel, the workforce, forecasts, links between activities and trained models reach a question, each on the day it is served.
5. **The read of every page update.** Each update of the page is read by two makers who did not build it. Before anything else they read every sentence as one of the visitors for whom it was made, and their table says for each screen what the visitor learns, what comes next and what is weak. Only the new design is used; after its first public service nothing leads back to the earlier look ([decision 0265](0265-what-the-release-of-the-new-design-carries.md) item 10).

## The nineteen

| No. | Requirement | Task | The test that proves it |
|---|---|---|---|
| Q1 | Any question in the visitor's own words, English or Arabic; written questions are examples and never the limit | S3-T41, S3-T42 | S3-T41, comparison box and its amendment: at least 200 unseen questions, at least 100 of them Arabic, every group, counted as right, partly right, wrong and nothing |
| Q2 | No answer is built for one sentence; each part opens by measure, kind, place, period and comparison | S3-T42 | amendment: no part of an answer asks for a question key |
| Q3 | Without the model the page still answers from subject, trade, place and period; a trade or a place alone gives an answer | S3-T37, S3-T39, S3-T42 | S3-T37: its own questions in both languages; S3-T42: a trade alone and a place alone; reader switched off, slow or refused |
| Q4 | The strongest model is part of the product, plans several steps, looks again, follows up; the cost is measured and holds nothing back | S3-T41 (steps, follow-up, cost), S3-T43 (second look), S8-T02 (tools that it calls by itself) | amendment of S3-T41: the strongest models of two makers on the same unseen questions, with the result and the cost of each answer; the boxes of S3-T43 |
| Q5 | One mind with three powers: it finds the evidence, works the map and builds the answer | S3-T41, S3-T42 | the four closed files and their tests; the five standing examples |
| Q6 | What a visitor can do on the map by hand, a question can do; the visitor can undo and take over | S3-T42; S8-T15 for the frames of a municipality and a street | S3-T42: moves against controls, both ways; the controls of the hand come as a button; one Back |
| Q7 | The answer is put together for this question and this visitor from freely designed parts | S3-T42; the design under S3-T35 | amendment: two trades at one place get two arrangements |
| Q8 | A press on the map and a typed question are one conversation | S3-T42; S8-T16 for drawn shapes and companies. S6-T20 is the talent near a site and not this | amendment: press, ask, ask again; the place is kept |
| Q9 | A press on a building shows all that is held about it, inside the privacy rules | S3-T40; S3-T17 (companies of a tower), S6-T01 and S6-T02 (people, work and pay of the area around it), S6-T40 (asking rents) | the boxes of S3-T40: its last box, each of the 29 facts of the building table at its honest place, or named with its reason and its task |
| Q10 | The order in which an expert of each trade asks | S3-T41, S3-T42 | amendment of S3-T41: the fifteen rows of decision 0263 stand in a closed file; for each of them the first read and the next questions follow the row, and a planted reversed order fails |
| Q11 | Under the model: tested code for every calculation; one index of measures, places, activities, periods, methods and sources with everyday words; search by meaning; a graph of links | S3-T41 (the file and its words), S2-T04 (graph), S6-T30 (search by meaning), S6-T38 (search on the page), S8-T01 (use of both) | amendment of S6-T30: each measured against the plain search on the same unseen questions |
| Q12 | A fast sorter of questions and a second reader in large test runs are tried | S8-T13, through the gateway classes `question_route` and `brief_second_reader`, offline and with invented questions only (rules 26 to 32) | amendment of S8-T13: one table against code, search by meaning and a small model; never a figure and never a visitor's words |
| Q13 | Thousands of questions when the system is complete: it neither breaks nor answers wrongly | S8-T12, S8-T13, on a test copy, never on the public page | amendment of S8-T13: five outcomes counted apart; spelling faults, follow-ups, many visitors at once |
| Q14 | The model reaches all that is served and all methods | item 4; S6-T27, S6-T29, S6-T30 and S6-T32 for the methods | S3-T41: a read without its line fails. The graphics card has a record of its own |
| Q15 | Travel and commuting can be asked | S4-T04, S4-T08, S4-T18, S5-T09, S5-T14, S6-T08, S6-T13, S6-T20, S7-T28 | their boxes with item 4, in this order: S4-T08 to S5-T09 and S6-T08 for traffic, S5-T14 to S6-T13 and S6-T20 for travel time; amendment of S5-T14 on the way towards a place |
| Q16 | Held and not served yet is announced for a later update and never called missing; what no source gives is said plainly with the nearest evidence | S3-T42 | its box on held subjects and its amendment |
| Q17 | Only the new design; read by several makers as a visitor first | item 5; S3-T10 for the first release of the design, then each update | the table of the two readers |
| Q18 | Five standing examples pass in both languages before the model is switched on | S3-T41, S3-T42 | the next table |
| Q19 | Never the pay or the skills of one person, nor the average pay or skills of one company. Averages of pay, skills and the like for a zone, a district, a city or an area are shown and can be asked. The parts are built so that a later exchange of the wage source changes no part of the page | S6-T02 (pay), S6-T20 (skills, as occupation groups), S3-T40 (card of a building), S3-T41 and S3-T42 (the question), S4-T15 (exchange of the source) | the present rules PRV-63, PRV-125 and PRV-132 with their tests, and the amendments of S3-T41 and S6-T02. Two gaps are named on the page and in the inventory: S6-T20 gives occupation groups within a reach and no measured skill; public pay by activity is national only, and the area and sector figure of S7-T08 stays unavailable until document 06 passes that dimension and a release contains it |

## The five standing examples

| Example | What passes |
|---|---|
| To go to Lusail | the map goes there by the published name; the answer shows what is held for it; with several published names they stand as places to choose from |
| Where to open a café in Al Wakra | the map frames the place; cafés listed there, licences of the trade in the municipality, residents and prices of land stand apart with their periods; no verdict and no best spot; the page says which check is missing |
| An area at night and in the morning | the same area in both lights; how many people are there by hour is announced for a later update until it is released, and the light is never called a measure of people |
| The same area beside The Pearl | both side by side with the same measures and periods; a difference is stated only when code returned it |
| What stands around a building | the building, its plot and use, what is listed near it with distances and the nearest stations and centres; nothing about one person |

## Consequences

- No box is ticked by this record, and no gate of slice S3 waits for S3-T40 or S3-T43.
- The reach towards a place, for a shift or a delivery that must arrive by an hour, is a known gap: today's calculation goes outward only.
- Q19 loosens nothing. Each average of an area is a released figure under document 06: with its count, for the smallest released area, and withheld where that document withholds it. Until a release holds such a figure, the page says that it comes with a later update. A typed address in a question on pay is turned here into its published area, and the answer is the average of that area or of a named larger one, never of the home (decision 0263 item 19).
- S8-T12 and S8-T13 start when the whole system runs; nothing of them starts now.

## Sources

- The list of the nineteen requirements, 26 December 2026, held by the lead.
- The table of the facts of a pressed building, 26 December 2026, held by the lead; decisions 0218, 0238, 0254, 0261 and 0263.
- TASKS.md at the commit under this record.
