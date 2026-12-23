# Decision 0203: The planted red carries S3-T24 box 1 where no earlier red is on record

| | |
|---|---|
| Status | Ordered by lead 1 in ruling L-7275 item 5, 2026-12-23. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-23 |
| Owner | Lead 1 |
| Amends | [TASKS.md](../../TASKS.md) S3-T24, its first acceptance box, for the words "before implementation" only |
| Does not amend | The words "green after implementation", "red again with its planted violation" and "no setup failure counts as an acceptance red"; the same box of S3-T25, S3-T26, S3-T27 or any other task; any guard, test, assertion, tolerance or hosted check; rules 36 and 37 of AGENTS.md and CLAUDE.md |
| Purpose | Say what proves a guard of S3-T24 when nobody recorded its failure before the code was written |
| Read first | The box in TASKS.md; `PROGRESS.md`, "S3-T24 test-first evidence and corrections", "S3-T24 planted implementation violations" and "S3-T24 box 1 controls G-4h to G-4k: a missing chain link (2026-12-23)" |

## Context

The box reads: "prove every guard red for its intended behavior before implementation, green after implementation and red again with its planted violation; no setup failure counts as an acceptance red".

The first build of S3-T24 ran its tests before the code existed and wrote down counts: 14 failed and 11 passed in the mounted release file, for example. For many guards no record names the guard itself. That moment cannot be repeated on the present head, because the code is there now.

An older version can be tested in a copy, and this was done for seven rows on 2026-12-22 at the parent `3e34ec32158f`. Three were red there. Four, G-4h to G-4k, were already green: that version also served no fact in those cases, so those tests passed before the work began. A red that did not exist then cannot be found now.

## Decision

1. **What stays required for every guard of the box.** Its named test passes on the present head. With the guard taken out, or the violation planted, the test fails at its own assertion for that reason. The file is then restored byte for byte, and the test passes again.
2. **Where an earlier red is on record,** the record names it.
3. **Where none is on record,** the record says so in plain words: "no red before implementation is on record". Where the older version was tested and was green, the record says that too. The planted red of item 1 then carries the box.
4. **Nothing is made up.** A red planted today is dated today and is never described as a red from before the code. A count without a named guard is cited only for what its own words say.
5. **Several checks for one case.** Where more than one check refuses the same input, each taken out alone leaves the test green and all taken out together turn it red (ruling L-2359). That is the proof of the row.
6. **Nothing is removed.** No guard and no test goes, and none is weakened to make a row pass. A guard whose test cannot be made to fail stays an open row of the box.
7. **The tick.** The box is ticked only when each of its guard rows stands under item 2 or item 3 and a different maker has read them.

## Alternatives

- **Rebuild every old version and look for its red.** Rejected: it would show how an old version behaved, and the present guard is what protects the visitor. Four of the seven rows tried had no such red at all.
- **Tick the box on the present green tests.** Rejected: a test that never failed proves nothing.
- **Leave the box open for good.** Rejected: no work could ever close it.

## Reversal

A later decision record.

## Sources

- Ruling L-7275 item 5, with the agreement of the two other seats of 2026-12-23.
- The return of S3L2-T24B1NEG.b1 (2026-12-22): the seven runs on the parent. The return of S3L2-T24CTL.b1 (2026-12-23): the four controls.
