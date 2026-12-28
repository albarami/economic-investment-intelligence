# Decision 0280: A model leads invented conversations in an offline comparison only

| | |
|---|---|
| Status | Proposed, 2026-12-27. It takes effect when it merges after an independent read by a maker other than its writer, the agreement of the main advisor and the observer on the exact text, and notice to the owner. It claims no code, test, measurement or passed check |
| Date | 2026-12-27 |
| Owner | Lead 1 |
| Decided by | Lead 1, 2026-12-27, under the owner's delegation of that day for offline preparation: no present class covers a model that leads a plan, and none is stretched to cover it |
| Amends | [Decision 0014](0014-typed-decision-gateway.md) item 4 (the closed list of classes), after [decision 0279](0279-three-more-classes-measured-offline-only.md); rule 30 of `AGENTS.md` and `CLAUDE.md`, in the same bytes; the row "Typed-decision gateway" of [document 02](../02_ARCHITECTURE.md), its number of classes and the kind of answer. The [decision index](../README.md) by one entry |
| Does not amend | Decision 0014 items 1 to 3 and 5 to 9; rules 16 to 18, 21, 26 to 29, 31 and 32; [decision 0271](0271-the-words-of-a-question-stay-here.md); decision 0279; OI-14, OI-15 and OI-18; any release gate |
| Purpose | Let the lead measure whether a strong model that leads a conversation in typed steps, with our own code checking every step, understands more than our own planner alone |
| Read first | Decision 0014, items 4 to 8; decision 0279 |

## Context

The owner asks for a page that understands a question nobody wrote down before. Two ways are possible. Our own planner reads the question on our own machine, or a strong model leads the conversation and our own code checks and runs each step. Nobody has measured the second way. The three classes of decision 0279 judge one finished thing with one label; none of them leads. This record allows the measurement and nothing after it.

## Decision

1. **One class is added:** `conversation_plan`, with the status `experiment_first`. Where: the evaluation harness. The only effect allowed: a row in a report. Fallback: not measured.
2. **What the model returns in one turn** is one closed object, checked before anything is done with it:
   - **steps:** a short list from the operations and the described data it was given, each step with its data, places, period, filter and links to earlier steps, all by key; a link names an earlier step only;
   - **ask:** one question back, as a key with keyed choices;
   - **stop:** protected, not held, or no such operation, each as a key.

   It returns no number, no query, no sentence, no reason in free words and no key that it was not given. An object that does not fit is refused, counted and never repaired by hand.
3. **What the model gets** is an invented conversation, the descriptions of the data, the closed operations, and the state of each step that ran: found, not published, withheld, wrong grain, wrong period, or refused by the check with its closed reason. An amount in a question is shown as "amount 1". A result is never shown. When a later step depends on a result, the model names a closed condition, our tested code decides it, and only "met", "not met" or "cannot be decided" comes back. The two model arms get each conversation in two forms, as a matched pair. In the form **words** they get what this item says. In the form **keys** they get no word of the conversation: our own code reads each turn and gives only the object of item 2 of decision 0271, with the descriptions, the closed operations and the states of the steps. An amount, a year, an unlisted name and a word that our code did not understand are not in it. Three signs without content are added for this comparison only: a period was named, an amount was named, a word was not understood. They change nothing in decision 0271.
4. **Who does what.** Our own code checks each step, runs it on an invented release, compares, ranks, rounds and counts. The model decides none of this. It never scores itself or another arm.
5. **The three arms:** Claude Fable 5.2, GPT-6.3 Astra, and our own planner without a model, over the same conversations, descriptions, operations, order and check. The result at equal limits and the result at the highest effort are two tables and never one. No weaker model takes the place of a named one; an arm that cannot run is reported as not run. The two forms of one conversation have the same key, the same check, the same limits and the same number of repeats, and are never shown to a model in one call or one session. Our own planner reads the words on our own machine and has one form. Results at equal limits and at the highest effort stay two tables, and each table shows the two forms side by side.
6. **The conversations:** 120, written separately in Arabic and in English, half each, by a maker of neither model. No line comes from a visitor, from the sealed sets or from the calibration set, and none is close to one: families are parted before writing, over both languages, over translations, templates and near doubles. Names of persons, firms and places are invented and visibly so. The key holds every right plan, the state and the worked result, also for plans that are nearly right, so that a wrong plan is not right by chance. Some pairs have the same states and different results, so that an arm that guesses from the states is found out. Another maker checks families, ambiguity, grain of places, references to earlier steps, nested operations and the worked results before any run. No arm sees the key.
7. **Limits before the first call.** Calls, reads, tokens and seconds for one turn, and the total for the whole comparison with every repeat, dry run and failed call in it, are written down before any call and are not raised after a result is seen. Each conversation runs three times for each arm and all three are reported. The total counts both forms. When the total does not reach for a whole table, no part of that table is run.
8. **What is counted,** by language, arm and group: wrong shown as certain, and "not here" for held data, both of which must be nought for an arm to be worth a further step; right at once; right after one question back; needless questions back; whole conversations; the same answers without our check; each correction after a refusal; the use for one conversation that succeeded, failed calls included; and the waiting time of each turn from its own clock. A step that our planner cannot do yet stays in the total and is also listed by itself, for every arm. For each language, arm and table the difference between the two forms is reported by family: right in both, only with words, only with keys, in neither. Conversations in which the object lacked a part that the key needs are counted before any call, stay in the total and are also listed by themselves. A good result with words permits nothing for a visitor.
9. **Order.** The harness is built and read with scripted answers and no model. Our own planner runs first. A model runs only when this record is in force, the harness and the key were read by another maker, the total of item 7 is written, and the governor allows the named route on an allowance we already have. This record names no route as allowed and starts nothing.

## Rules 26 to 32, one by one

| Rule | What it says here |
|---|---|
| 26 | The harness and its records stay under `evals/` and `scripts/`. Nothing under `core/`, `custodian/` or `product/` imports the harness, the gateway or a setting of either. The harness may import our planner; never the other way round |
| 27 | The default provider stays `none`. Without a model the harness runs on scripted answers, opens no connection, and no gate, command, story or freeze needs more. The two model arms are jobs that the lead starts through the approved launchers; they are no provider of the gateway and no setting of the product |
| 28 | An answer is evidence of the comparison only. It is never a fact, a number, a privacy decision, a gate, a refusal, a recommendation, an approval of Arabic or an authority. Steps are run on an invented release inside the harness alone. No step of a model ever becomes an argument of a tool in service |
| 29 | Every input is an invented team conversation or our own closed description. No typed text of a visitor, real custodian data, real identifier, credential, question about a real company or text of another project. The harness refuses an input without the mark of an invented case |
| 30 | The closed list gets this one class. No other class is widened or renamed for it. The gateway refuses the class for every provider, because its answer is no single label; only the harness of this record takes it |
| 31 | A result may order human review, add a mark to a report, or lead to a new deterministic rule or test after a person has confirmed it. It never changes a plan, an answer or a screen by itself |
| 32 | Records lie under `evals/typed_decisions/runs/`: case keys, objects, states, counts, times and use, without a text of the model beside the object. There is no table for them and no call at run time |

## What stays forbidden for a visitor

Everything that is forbidden today. No word of a question leaves the machine (decision 0271). No model leads, reads, ranks or words an answer in service. No screen, switch, key or route is added. A good result permits no use: a model in service needs a record of its own, an approved route (OI-14), labels made by people (OI-15), a shape of the question that may leave, an independent read on privacy, and the owner's word. The form keys is no approval of a sender either: decisions 0263 and 0271 keep their conditions.

## Consequences

- The closed list has nine classes. The first eight keep their status and effect.
- Until this record is in force only scripted answers and our own planner run in the harness.
- What the build changes: the closed list in `gateway/` with the refusal of this class for every provider, and the harness under `evals/`, each with tests and a planted violation: a number, a free sentence, a key that was not given, a link to a later step, an input without the mark, a result shown to a model, and a call beyond the total are each refused.
- The comparison holds up neither the reader of typed questions nor a release.

## Not decided here

- The numbers of item 7, and who writes and checks the conversations. Lead 1 fixes both before the first run.
- Whether any model is ever used in service.
