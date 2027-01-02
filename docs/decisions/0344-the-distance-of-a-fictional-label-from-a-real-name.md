# Decision 0344: The distance of a fictional label from a real name

| | |
|---|---|
| Status | Accepted by the main advisor on 2027-01-01 at 17:58: the value 3 as an assumption, the sweep 2, 3 and 4, and the four labels. Proposed the same day; approved before that by a reader of another maker than its writer. The entry and the labels are written by this change, pending its own read; no build was started. No `event.*` value is accepted with it |
| Date | 2027-01-01 |
| Owner | Lead 2 |
| Decided by | The main advisor, on 2027-01-01 at 17:58 |
| Would amend | [Document 05](../05_SYNTHETIC_WORLD_AND_SIMULATION.md): the row `name.min_edit_distance` of section 3.1, and open question 15, which names it; the committed list of labels, `custodian/worldgen/employment/labels.json` |
| Does not amend | SYN-20 and its check; the list of name sources; the numeric `event.*` entries, which stay refused; any box of TASKS.md |
| Purpose | Give the world build the one number it needs to check its fictional labels, and labels that can pass the check |
| Read first | Document 05, SYN-20 and open question 15; `worldgen/register/labels.py`; decisions 0022 and 0334 |

## Context

The world build checks its fictional labels against every real name it holds. A label fails when it equals a real name, holds one or is held in one as whole words, or is fewer than `name.min_edit_distance` edits from one. The entry was to be fixed at slice S1 and never was. So two steps of the build stop today: the check of the labels, with `missing_calibration`, and the check of the names in the sealed scenario, which reads the same entry. The movement, for its part, refuses a settings file that holds the entry.

A value alone does not repair this. The committed labels are `company_a`, `company_b`, `C1`, `C2`, `C3` and `C4`. Two letters are close to every short name.

## What was measured

The project's own check over the 23,141 different names, in the check's own simplified spelling, of the open places source inside a box around Qatar (`places_ovt`, file `e329389ea3d1`), on 2027-01-01. It is one of 23 name sources; the public registers were not opened.

| Label | In a real name as a whole word | Names at distance below 2 | below 3 | below 4 |
|---|---|---|---|---|
| `company_a`, `company_b` | none | none | none | none |
| `C1` | none | none | 12 | 76 |
| `C2` | 1 | 2 | 12 | 75 |
| `C3` | none | none | 12 | 77 |
| `C4` | 1 | none | 13 | 75 |

`C2` and `C4` fail at every value, also at 1, because the rule of whole words does not depend on it.

## Decision

1. **The value.** `name.min_edit_distance` is ASSUMED: 3, range 2 to 4, sweep 2, 3 and 4, a whole number of edits.
   - 1 would refuse equal names only. 2 refuses one wrong, missing or additional letter. 3 refuses two as well, and two is what one pair of exchanged letters costs in this way of counting. That is the reason for 3.
   - The upper end has no source. From 5 on, short real words come close to short labels by chance.
   - It is a guard and no quantity of the world. A change of it changes no record, only whether the build starts.
2. **The labels of the four cases become longer.** `C1` to `C4` in the list become `sample case C1` to `sample case C4`. The two seats stay. The keys `c1` to `c4` and `company_a`, `company_b` in the database are keys and no labels; they stay.
   - With these six labels the check passes at 1, 2, 3, 4 and 5 over the names measured above. The words "company seat A" were tried too and meet a real name at every one of these values.
   - Whether they pass over all 23 sources is known only when the build runs. If one fails, the label changes and never the check.
3. **The list holds what a reader sees.** Where the product shows a case or a seat under another wording, that wording goes into the list before it is shown.
4. **The sealed scenario.** Its names are checked with the same number. Nobody who builds may look at them. The reviewer who holds the scenario runs the check and reports pass or fail only. A failing scenario is sealed anew by its writer; its names appear in no message.
5. **The movement accepts the entry.** It leaves the list of keys that the movement refuses as unwritten. The superseded weight of the census of 2015 and every `event.*` key stay in that refusal.
6. **Nothing is switched on.** The change writes one entry and four words. It starts no build.

## What a test must show

| Check | Planted fault that must turn it red |
|---|---|
| The entry stands with the status ASSUMED, the value 3, the range 2 to 4 and the sweep 2, 3, 4, each compared with the written value | The value, an end of the range or one number of the sweep is changed |
| Each of the two readers by itself refuses without the entry, and takes 2, 3 and 4 as given | A default of 3 in one of them; one reader asks the other |
| The entry as a text, a fraction, zero, a truth value or ANCHORED is refused, each with its own refusal | The type is not checked |
| A name two edits from a label fails, one three edits away passes, both as long as the label, so that the length alone decides nothing | "Fewer than" becomes "at most" |
| A swapped pair of letters fails at 3 and passes at 2 | The value 2 is written |
| The committed six labels pass against an invented list of the 200 shortest kinds of names, two to six letters, `cx` among them, at 2, 3 and 4 | `C2` goes back into the list |
| A short label inside a real name fails as whole words at every value, and so does a short real name inside a label | The rule is asked only from a length on; it is asked in one direction only |
| The list holds the wording that is shown, compared with the place that shows it | The shown wording is changed and the list is not (item 3) |
| Both places of the movement that refuse take a settings file with the entry, and each by itself still refuses each `event.*` key and the superseded weight | The whole refusal is taken out of one of them |
| A colliding label and a colliding marker of the scenario are each refused with `WORLD_NAME_COLLISION`, and no message holds the name | The markers are not checked; the name goes into the refusal |

## Alternatives

- **The value 1, labels unchanged.** Refused: `C2` and `C4` fail all the same, and a label one letter from a company would pass.
- **No distance for short labels.** Refused: it takes a guard away where it is needed most.
- **Invented names for the cases.** Possible, and allowed by SYN-20. Plain words that say "sample" are clearer to a reader.

## Consequences

The first full build has one reason less to stop. It still needs the nine computed entries of decision 0313, and the arrivals are among them. Box 7 of S4-T07 also names the event sizes; this record does not write them, so the box stays open.

## Sources

`places_ovt`, the open places data named in document 04, as held in the registry. The check is `publicdata/places_fsq/names.py`.
