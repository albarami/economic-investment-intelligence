# Decision 0202: The rank-stability range is a quarter either way, and the company rank's screen moves to S7-T07

| | |
|---|---|
| Status | Ordered by lead 1 in ruling L-7273, 2026-12-23. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-23 |
| Owner | Lead 1 |
| Amends | [Document 07](../07_ECONOMIC_METHODS.md) in four places: card C11 **Inputs**, the worked example of C11, MTH-45, and "Open questions and assumptions". [Decision 0064](0064-the-narrowing-rows-decided.md) item 40, for the rank clause only: its request path and screen. [TASKS.md](../../TASKS.md) S3-T09 and S7-T07 |
| Does not amend | The C11 formula, its bound or its fixture; the tested function, the unmounted action, or any test; the three other restorations of decision 0064 item 40; AGENTS.md and CLAUDE.md |
| Purpose | Record the value of δ and its home, and name the task that shows the company rank to a visitor |
| Read first | Document 07 C11, C16, MTH-45, MTH-64, MTH-69 and MTH-71; document 03 DAT-70 and DAT-71; `OPEN_ITEMS.md` OI-S3-T09B5-DELTA |

## Context

C11 moves every weight by up to δ of its value, with 0 < δ < 1, and reports the best and worst rank over that whole box. MTH-45 allows no rank without that sentence. Document 07 said the value was "fixed at slice S2", but no record held one, and it names no source for any value.

The company rank is a tested function with an unmounted action and an editable weight (`PROGRESS.md`, "S3L2-T09B5BUILD.b1 — S3-T09 part B box 5, editable free-flow drive-time weight (2026-12-22)"). The first public release is `public_only`. Such a release holds no company list to rank, and nothing computes a company's drive time yet.

The worked example of C11, computed with its own formula. Each cell is the best and worst rank.

| δ | A | B | C | What the sentence tells a reader |
|---|---|---|---|---|
| 0.10 | 2 to 2 | 3 to 3 | 1 to 1 | The order of A and B looks fixed, although a move of one seventh ties them |
| 0.25 | 2 to 3 | 2 to 3 | 1 to 1 | The close pair is open and the clear leader is fixed |
| 0.50 | 1 to 3 | 2 to 3 | 1 to 1 | A can be 1st only on an exact tie with C at one corner of the box |

The ranges are the same for every δ above one seventh and below one half.

## Decision

1. **The range.** δ is 0.25 for every version 1 rank of C11 and C16. Every weight moves by up to a quarter of its value, either way.
2. **The reasons.** It is the value of the pack's own worked example, which MTH-64 requires the C11 code to reproduce. In that example it separates the fragile order from the stable one, and the result does not hang on the exact figure. It is an exact decimal.
3. **What it is.** A stated convention of this pack. No literature value is claimed.
4. **Its home.** One constant beside `METHOD_VERSION` in `core/src/eii_core/calc/public_company_rank.py`. The function keeps its explicit `delta` argument with no default. The value is never a request field, a setting, an environment value or a release parameter. Another value needs a new method version.
5. **Who may change it.** Only a further decision record. No build, test, visitor or release changes it.
6. **The screen leaves S3.** The request path and the screen of the rank clause move to **S7-T07**, the first task that shows a visitor a list of register companies. S5-T10, on which S7-T07 depends, builds the released list itself. Until then the action stays unmounted and refuses `RANK_DELTA_UNSET`, and the first public release shows no company rank.
7. **What the receiving build must also do.** It adds the constant of item 4 and reads δ from it. A weight that is not text must be refused; today it raises an error. The weight shown must be the calculation's own; today it is selected a second time. No visitor can reach either point, because no route exists.
8. **The fixture and the constant are now the same number.** A test of the receiving build must therefore show where δ came from, not only its value.

## Not decided here

- **C17** also sets C11's bound beside each position. Its range stays open with C17's other parameters.
- **The receiving build's plan.** S3L2-T09RANKPLAN.p1 (2026-12-23) holds a first draft that nobody has reviewed. S7-T07 plans the build and has the plan read.
