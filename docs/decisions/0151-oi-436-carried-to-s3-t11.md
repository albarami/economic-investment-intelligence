# Decision 0151: OI-436 is carried to S3-T11

| | |
|---|---|
| Status | Proposed, 2026-12-03 |
| Date | 2026-12-03 |
| Owner | The lead |
| Amends | For slice S2 only, the counting of OI-436 under document 12 TST-168 and TST-280 and document 14 PLN-32, as decision 0146 item 4 counts its carried identities; TASKS.md S3-T11 (its goal also takes OI-436). No line of documents 12 or 14 or of TASKS.md is edited by this record. |
| Purpose | Carry OI-436 with its owner, evidence and unchanged closing check, without recording an open failure as closed. |
| Read first | OPEN_ITEMS.md OI-436; [decision 0146](0146-slice-s2-open-items-carried-to-their-first-consumer.md) item 4; document 12 TST-168 and TST-280; document 14 PLN-32; TASKS.md S3-T11 |

## Context

OI-436 records a 65-minute hang in the `python-custodian-1` leg at `Install bubblewrap and AppArmor profiles`; its passing rerun closes nothing. The cheap earlier check is the 15-minute timeout on the install steps in `ci.yml` and `sandbox.yml`, held by the workflow timeout rule and its negative tests.

On 3 December 2026, the `web-unit` leg hung about 150 minutes (05:28 to 07:58 UTC) at the same step and was cancelled. That pull request's head predates the step timeout: its `ci.yml` has no `timeout-minutes` on that step, while main has 15. This second hang is not a visible timed-out failure and closes nothing. The two-week alternative now counts from 3 December, so it is met on 17 December 2026 at the earliest.

TST-168 refuses the slice S2 gate while an item of the slice is open, except items a decision record names as moved or carried under PLN-32 (TST-280). The S2 gate is due before 17 December. Nothing in slice S3 needs this item's result: the step timeout already bounds any hang.

## Options

- **A.** Carry OI-436 to S3-T11, closed there by its unchanged closing check before the slice S3 gate, under that task's acceptance criteria unchanged.
- **B.** Keep OI-436 on the S2 gate, which then waits until 17 December 2026 at the earliest.

## Decision

Option A is proposed:

1. **What is carried.** OI-436 only; its evidence and unresolved status remain recorded.
2. **Where it goes.** S3-T11, owner role the lead, before the slice S3 gate. Its goal also takes OI-436, and its acceptance criteria apply unchanged: the item is closed there or the slice S3 gate waits, and this record never treats it as passed.
3. **Closing check unchanged.** The lead observes a timed-out install step fail visibly, or two weeks pass without another hang, counted from 3 December 2026, whichever comes first. A passing rerun or a local plant does not satisfy this check.
4. **How the S2 gate counts it.** Only after this record is accepted and merged, with the merged decision confirmed on main, OI-436 is excluded from the slice S2 open-item closure condition under TST-168 and TST-280 as amended for slice S2 here. The gate lists OI-436 by name as carried to S3-T11, never as closed. Its entry gains a dated line naming this record and its destination.
5. **Nothing is weakened.** The 15-minute timeouts on the bubblewrap install steps of `ci.yml` and `sandbox.yml`, their negative tests, the six required checks and every review stay unchanged. No retry or softened failure is added.

## Consequences

- OI-436 keeps the lead as owner and its unchanged closing check; it is not closed by a carry.
- Acceptance is for the advisor and the observer under the owner's delegation of 2026-12-02, after a different-maker read; this record remains proposed until accepted. Until acceptance and merge are confirmed on main, OI-436 stays open on slice S2.
- No slice S3 gate is claimed passed; an unmet closing check stays open with its evidence, and TST-168 applies to it at the slice S3 gate.

## Sources

- OPEN_ITEMS.md, **OI-436 — Watch the hosted bubblewrap install hang**, for the first observation, owner and unchanged closing check.
- [Decision 0146](0146-slice-s2-open-items-carried-to-their-first-consumer.md), item 4, for the named-carry counting model.
- Document 12, TST-168 and TST-280; document 14, PLN-32; TASKS.md, **S3-T11 — Review follow-up for slice S3**, for the gate and destination.
- Lead-supplied second observation: 3 December 2026, `web-unit` leg, `Install bubblewrap and AppArmor profiles`, about 150 minutes (05:28 to 07:58 UTC), cancelled. This is evidence of another hang, not a timed-out failure.
