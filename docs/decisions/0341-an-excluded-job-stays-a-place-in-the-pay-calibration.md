# Decision 0341: An excluded job stays a place in the pay calibration and nothing outside it

| | |
|---|---|
| Status | Proposed, 2027-01-01. On 2027-01-01 the main advisor and the observer allowed this preparation alone: the text and a separate candidate, tested on invented inputs. It takes effect when they have accepted this text and a maker other than its writer has approved the exact code under the number rules |
| Date | 2027-01-01 |
| Owner | Project proposal |
| Amends if accepted | Decision 0051 item 5, only its last sentence, and its open question A4; the repetition in `custodian/src/eii_custodian/worldgen/wages/README.md` |
| Does not amend | Decision 0051 items 1 to 4 and 6 to 8; SYN-14; decisions 0240, 0241, 0245 and 0317; the meaning of any source; the December stock; who is covered; any privacy rule, test, gate, target or tolerance |
| Purpose | Say how the December pay is calibrated when a job of an original salary cell carries no pay |
| Read first | Decision 0051 items 1, 5 and 7; decision 0317 items 4 and 7; document 05, SYN-14 and SYN-28 |

## Context

The salary targets of December speak of every private-sector job of a cell. The coverage rules take some of these jobs out of the wage record (SYN-14). Decision 0051 item 5 refuses such a build with `PAY_CALIBRATION_POPULATION`. It does not allow a target to be worked out again over the jobs that are left, and it leaves the question open as A4.

A real world will have excluded jobs. So without a rule every real build stops here. Three answers were looked at:

- **Work the target out again over the covered jobs.** Refused: the table gives one median for all jobs of the cell, and nobody knows that of the covered ones.
- **Ask for a table of the covered jobs alone.** None is held.
- **Keep every job in the calculation and give pay to the covered ones only.** This is the proposal.

No real table, job or company was read for this text. All cases are invented.

## Decision proposed

1. **The calculation runs over every December job, as today.** The cells, their counts, the spread groups, the ranks, the repair and the exact medians of decision 0051 stay as they are. An excluded job is one place in its cell. The program that does this is not changed.
2. **The exact targets are proved over all jobs of each cell,** before anything goes out. A cell that misses its target refuses `PAY_MEDIAN`.
3. **Only the covered jobs leave the calculation.** The reference has one row for each covered job and no other. Each amount is the one that the calculation gave to that job. Nothing of an excluded job is given to another job, and no target is worked out again.
4. **Nothing else of an excluded job is kept.** Its amount stands in no file, log, printed form, error or count. Its row in the coverage file says `not_measured`, as decision 0051 item 7 asks. A cell with no covered job gives no row. The cover rule, the companies and the admitted means are read once, at the door, into plain values; what is judged, hashed and calculated is that one reading. An error leaves as its code alone, without the error behind it: a code is one of a closed list, and any other text leaves as `PAY_INPUT`. A stop of the program stays a stop, as a new one that says nothing. An error that the caller is handling is not taken along.
5. **A reader needs the seed of the build.** The files hold covered jobs only, so they alone cannot prove the targets. The reader draws the whole calculation again and compares every byte. The change of one amount is found.
6. **A published mean stays a mean of covered jobs.** It speaks of `covered_private`. If one excluded job stands in the group of an admitted mean, the build refuses `PAY_CALIBRATION_POPULATION`. This is asked of the very groups and means that the calculation is about to use, directly before it uses them. What a mean over such a group would be is not decided here. The inputs are checked first: when a declaration is wrong as well, the word of the declaration comes out.
7. **An open answer still refuses.** A job whose eligibility is not settled refuses `COVERAGE_JOB_UNRESOLVED`, a company `COVERAGE_EMPLOYER_UNRESOLVED`, and a list that was not reviewed `COVERAGE_POLICY_MISSING`. This text answers for no job.
8. **No statement on the fit is made from covered jobs alone.** The checks of the spread, the means and the attached records answer `FIT_EXACT_MISMATCH` when one job is `not_measured` and the declarations that each check needs are there. That also holds when a reference wrongly has a row for an excluded job. A declaration that is missing keeps the answer it has today, a refusal or a gap, which is asked first.

## What this does to covered pay

- In the invented cases each covered job has the same amount, to the last digit, as in the same build with no job left out.
- The median of the covered jobs of a mixed cell can lie away from the target. That is right: the target speaks of all jobs of the cell. A reader must not take the one for the other.
- The size of this effect in a real world is **NOT KNOWN**. It must be recorded before the first use, inside the custodian plane, without a value of a table.

## Consequences

- The candidate is `custodian/src/eii_custodian/worldgen/wages/reference_places.py`. No program calls it. Its one foreseen caller is the reviewed program that builds the inputs; the files of the stock and the other inputs are checked by the calculation as today, and their bytes are not held against a program that changes them while they are read. The run of the world still uses `reference.build_reference`, which still refuses. Taking it into use is one change of `run_steps`, made after acceptance, with its own read.
- `reference.py` is not changed, because the calibration fit pins its bytes.
- **Open, and needed before a real world with excluded jobs can pass its checks:** item 8 leaves the pay checks of S4-T12 without an answer for such a world. They would have to be judged inside the calculation, over all jobs, and give out a pass or a failure only. This text does not decide that.
- **Open:** admitted published means for a group with an excluded job (item 6).

## Sources

- [Decision 0051](0051-the-december-pay-reference.md), items 1, 2, 5, 6 and 7 and the open question A4.
- [Decision 0317](0317-a-pay-group-that-the-table-does-not-hold.md), items 4 and 7.
- [Document 05](../05_SYNTHETIC_WORLD_AND_SIMULATION.md), SYN-14 and SYN-28.
