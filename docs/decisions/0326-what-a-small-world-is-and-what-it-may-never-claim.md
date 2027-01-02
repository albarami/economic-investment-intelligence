# Decision 0326: What a small world is, and what it may never claim

| | |
|---|---|
| Status | Accepted by the main advisor of the build on 2027-01-01, after a read by a maker other than its writer (Moonshot, APPROVED). It takes effect when this change is on the base branch. It is for the invented hosted fixture only; the full build is unchanged and the box of S4-T21 stays open until both halves are there |
| Date | 2026-12-31 |
| Owner | Lead 3 |
| Scope | The scale factor of the world build and the small invented world of the hosted checks; the first half of the box of S4-T21 |
| Amends | SYN-03, SYN-08 and SYN-66 of document 05; TST-17 of document 12; the entries of S4-T21 and S10-T02 in TASKS.md; each by the sentences of item 9 |
| Does not amend | Decisions 0219, 0240, 0241, 0242 and 0243; any gate, minimum, tolerance, privacy rule or attack size; the full build, which keeps every byte |
| Purpose | Let the hosted checks run the whole world build on invented inputs in minutes, without a figure that anybody could take for a result |
| Read first | SYN-66 and SYN-08 in document 05; TST-17 in document 12; decision 0240 items 1 to 7 |

## Context

- SYN-66 asks for a scale factor with the default 1.0, and for a small seeded world in the hosted checks, at an assumed 0.01. It does not say what shrinks.
- The code holds the factor already: `WorldInputs.scale` is an exact fraction and stands in the input record. No generator reads it. So a request for less than the whole is refused with `WORLD_REDUCED_UNAVAILABLE`, and rightly: it would build a full world under a record that says small.
- Three ways to shrink were compared on paper (see Alternatives). Nothing was built or timed for this record.

## Decision

1. **What shrinks, and when.** The number of jobs in December and the number of residents shrink, before anything is drawn. Everything else follows from them by the ordinary programs. No generated row is ever dropped, sampled or multiplied afterwards.

2. **What stays whole.** Every checked row of the register, every month, every rule, rate, share, distance, unit of money, minimum and tolerance. A company may end without staff, as it may today. Its size band is worked out again from the December jobs that it really has.

3. **What is built again and never scaled.** The months before December, pay, homes, work trips, visitors' presence, flows and vehicle trips come out of the smaller stock through the same programs as in the full build. There is one path, and one place alone applies the factor to a target: the planner that sets the smaller totals. The entry of the build reads the factor too, to check it and to refuse it; it computes nothing with it.

4. **Whole people.** A smaller total is the factor times the full total, rounded to the nearest whole, a half upwards, in exact fractions. A total is split over its parts by whole numbers whose sum is the total, the largest remainders first. At equal remainders the earlier part comes first, in the order that the full build declares for that split (for the kinds of housing, decision 0219 item 5); where it declares none, in the sorted order of the parts' keys, never in the order of rows or files. A total that must exist and rounds to nothing refuses with `SMALL_EMPTY`. A split that a stated minimum or bound does not allow refuses with `SMALL_CAPACITY`. Nothing is drawn again to make it fit.

5. **Cells that become too thin.** The exact share of each cell of a group is worked out first, before any rounding. Every cell whose exact share lies above nothing and below its declared minimum gets none, all of them in one step. What they would have had goes to the other cells of the group in proportion to their own exact shares, and the group is then split once by item 4. When no cell is left, or a stated upper bound would be passed, the build refuses with `SMALL_CAPACITY`. This favours large cells. The build keeps an internal list of the cells that lost their people, each once. It is one more reason why no figure of a small world counts.

6. **At one, nothing changes.** With the factor absent or one, no new step runs, and every file of the build has the same bytes as without this record, the input record included.

7. **The hosted run.** The small world of the hosted checks has the factor 1/100 and invented inputs only. It is an open scenario: its record names the open inputs and holds no commitment of a sealed one. Two builds with the same inputs match byte for byte. It lives in a temporary folder that is removed on every way out.

8. **What a small world may never do.** It is never sealed, frozen, installed, loaded, exported or served. No gate, count, fit result or privacy judgement rests on it. Each of these doors refuses it by its own word, on the signed or checked record and never on a file name. No amount and no direction from a small world leaves the custodian plane. The Proof room may say how the test is made and nothing of what it showed.

9. **The sentences.** They enter with the first piece that builds a small world, word for word.
   - SYN-66, at its end: "At a factor below one the build keeps every register row and month, reduces the December jobs and the residents before anything is drawn, works out the size bands again and builds everything else from the smaller stock ([decision 0326](0326-what-a-small-world-is-and-what-it-may-never-claim.md)). The hosted run uses invented inputs only. No small world is sealed, frozen, installed, exported or served."
   - SYN-03, at its end: "The record holds the factor, one by default. The record of an open run names its own inputs and holds no commitment of a sealed scenario."
   - SYN-08, in place of "The report is shown in the Proof room.": "The report stays inside the custodian plane; the Proof room shows a note on the method alone."
   - TST-17, at its end: "The small world gives no right to install, serve or freeze a release."
   - TASKS.md, S4-T21, in place of "S10-T02 shows the report.": "S10-T02 shows the note on the method alone."

10. **What this record leaves open.** Three questions keep their present state and need their own word: how many rounds the sweep of the assumed settings has, whether pieces of slice five may be built for it before slice four closes, and any small world on the calibration set. The sweep does not run on this record. The second half of the box of S4-T21 stays open.

11. **When a box may be ticked.** The box of S4-T21 is one box for both halves, and it is not ticked on the hosted run alone. The first full build stays the full build: nothing of this record stands in for it.

## Tests required

Each case is one fault with every other input valid, and each has a planted fault that turns it red. All inputs are invented.

| The one fault | Exact answer |
|---|---|
| The factor is a float, a boolean, a text, zero, negative or above one | `RECORD_SCALE` |
| The factor is below one at the sealed entry | `WORLD_REDUCED_UNAVAILABLE`, before anything is opened |
| The planner ignores the factor | red: 24,000 invented jobs at 1/100 must give 240, not 24,000 |
| A second program multiplies by the factor again | red: the independent recount of jobs, residents and trips |
| A required total rounds to nothing | `SMALL_EMPTY` |
| A minimum cannot be met | `SMALL_CAPACITY`, no second draw |
| A required total comes to two and a half | 3 |
| One person is left over and the remainders differ | the part with the larger remainder gets the person; the recount gives the total |
| One person is left over and two remainders are equal | the earlier part in the order of item 4, also when the rows or the files come in another order |
| Exact shares of 2, 4 and 4 with a minimum of 3 | 0, 5 and 5, no second draw; the first cell stands once in the internal list |
| A rule, rate, share, distance, unit of money, minimum or tolerance differs in the small build | red: the comparison with the values that the full build declares |
| The December jobs of a company cross the edge of a size band | the band of its new December jobs, not its band in the full build |
| Homes, work trips, visitors' presence, flows or vehicle trips are copied or scaled from a full build | red: the independent recount of that table from the smaller stock |
| The record of an open run leaves out one of its inputs | red: the list of the inputs that were read |
| One register row or one month is missing from the small build | red: the list of rows and months of both builds |
| One person moves to another pay cell after the plan | red: the independent recount |
| The same seed gives another order of rows or files | red: the comparison byte for byte |
| The factor one takes the new path | red: the comparison with a build without the factor |
| A small world, also renamed, copied or without its label, reaches the seal, the freeze, the export, the installer, the loader or the server | a closed refusal at each |
| A gate, a count, a claim, a fit result or a privacy judgement cites a small world | a closed refusal before it is recorded |
| The Proof room is asked for the sweep that ran on a small world | the note on the method alone: no amount, no direction, no count, no fit result and no privacy judgement |
| The build ends well, or with any fault of this table | the temporary folder is gone |
| An invented name, count and sum as sentinels in every input | none of them in an error, a log or an answer |

These must pass: the small world from its inputs to the last check, twice, with the same bytes; a full build of the invented world with the factor one; and an open run whose record names its inputs and no sealed commitment.

Two rules are held by the review and not by a test: the box of S4-T21 stays open until both halves are there (item 11), and no check is shortened and no time limit raised for the small world.

## Consequences

- The hosted checks can run every step of the world build one after the other. Faults between two steps show there and not first in the long build.
- The run costs time in a part of the custodian suite. The builder measures it on the hosted runner before the read. Where it does not fit, the invented country gets smaller; no check is shortened and no time limit is raised.
- The factor 1/100 is an assumption of SYN-66 and stays one.

## Alternatives

- *Take a sample of the finished rows.* Homes, jobs and trips would lose their partners, and the checks between the tables would fail for a reason that the full build does not have.
- *Keep fewer companies.* The register would no longer be whole, against decision 0240, and the size bands would keep the shape of a world that is not there.
- *Shrink every rate or amount.* Pay, distances and shares would be wrong in themselves.

## Not checked

- No small world was built and no run was timed.
- Whether each present program accepts the smaller targets without a change. The first pieces of the build show it.

## Sources

- [Document 05](../05_SYNTHETIC_WORLD_AND_SIMULATION.md), SYN-03, SYN-08, SYN-41 to SYN-43, SYN-63 to SYN-67; [document 12](../12_TESTING_AND_QUALITY.md), TST-17 and TST-27; [TASKS.md](../../TASKS.md), S4-T21 and S10-T02.
- [Decision 0219](0219-the-housing-drift-and-the-word-that-names-it.md) items 1 to 6; [decision 0240](0240-the-companies-of-the-invented-world.md) items 1 to 7; [decision 0241](0241-what-the-world-build-may-read-of-the-owners-calibration-set.md) items 7 to 10.
- `custodian/src/eii_custodian/worldgen/build.py` and `input_record.py`, the factor and its two refusals.
