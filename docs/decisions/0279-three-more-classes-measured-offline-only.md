# Decision 0279: Three more typed-decision classes, measured offline only

| | |
|---|---|
| Status | Proposed, 2026-12-27. It takes effect when it merges after an independent read by a maker other than its writer. It claims no code, test, measurement or passed check |
| Date | 2026-12-27 |
| Owner | Lead 1 |
| Decided by | Lead 1, 2026-12-27, on the plan of the comparison: a finished answer is not a brief, so its second read gets a class of its own |
| Amends | [Decision 0014](0014-typed-decision-gateway.md) item 4 (the closed list of classes); rule 30 of `AGENTS.md` and `CLAUDE.md`, in the same bytes; the row "Typed-decision gateway" of [document 02](../02_ARCHITECTURE.md), its number of classes only. The [decision index](../README.md) by one entry |
| Does not amend | Decision 0014 items 1 to 3 and 5 to 9; rules 26 to 29, 31 and 32; [decision 0271](0271-the-words-of-a-question-stay-here.md); OI-14, OI-15 and OI-18; any release gate |
| Purpose | Let the lead measure whether an outside typed-decision model would correct errors of our own reader, without giving it any part in an answer |
| Read first | Decision 0014, items 4 to 8; open item OI-18 |

## Context

The reader of typed questions is under construction. It is to run on our own machine: it finds data by meaning, makes a typed plan and checks it. Four places in it are choices of a closed kind, and an offline comparison is planned for each. One of them, which of a few described data fits a question, is the class `question_route`, which exists as shadow. For the other three no class exists. A closed class is not stretched to cover them.

## Decision

1. **Three classes are added.** Each has the status `experiment_first`.

   | Class | Where | Question, with closed labels | The only effect allowed | Fallback |
   |---|---|---|---|---|
   | `plan_fit` | evaluation harness | does this typed plan, written out in words by our code, answer this team question: yes or no | a row in a report | not measured |
   | `missing_part` | evaluation harness | which part is to be asked for first in this team question: measure, place, period, comparison, nothing | a row in a report | not measured |
   | `answer_second_read` | evaluation harness | is this finished answer about the subject, the place, the period and the unit that this team question asks for: yes or no. It never judges whether a number is correct | raise-only: it adds the case to the human review sample; it never passes, fails or clears an answer | not measured |

2. **Inputs.** Questions are invented by the team. A plan or an answer beside one is text of our own code over public or invented values. The input class is `team_question` for all three, and the gateway refuses every other. No word of a visitor, no question of the sealed sets, no protected figure, no question about a real company and no identifier that looks like a real one is an input.
3. **Nothing in service.** No answer of these classes changes a plan, a question back, an answer, a screen, a gate or a rule. Decision 0014 item 5 stands: a use at run time needs its own record, an approved route (OI-14) and labels made by people (OI-15).
4. **Who runs it.** The lead's own shell alone, under the caps of OI-18: 5 million tokens for one run and 20 million for the build, each run logged. A run of this comparison stops itself at 1 million. Never a worker, a test or CI. Nothing is bought.
5. **How it is judged.** The cases, the labels and the limits are fixed before the first call. When several parts are missing, the one to ask for first follows a fixed order: measure, place, period, comparison; such cases are also counted apart, and an answer that names another truly missing part is reported as "missing too", neither right nor wrong. The result is stated for each class, each language and each sort of case, both raw and as the gateway accepts it. A class is worth a further step only when, in both languages, it corrects more errors of our own reader than it adds and is not more often sure and wrong. Otherwise its status stays, and it is not used.
6. **What the build changes.** The closed list, its effects and the data policy in `gateway/`, each with a test and a planted violation: an input of another class, a label outside the list, and an effect that these classes do not have, are refused. The test that the default provider is `none` and opens no connection, and the refusals of a wrong input class, cover the new classes and the present `question_route`.

## Consequences

- The closed list has eight classes. The first five keep their status and their effect.
- Until this record is in force, only `question_route` can be measured in the comparison.
- The comparison is evidence for a later decision. It holds up neither the reader nor a release.
