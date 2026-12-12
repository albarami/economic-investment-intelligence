# Decision 0178: OI-499, the random answer-page browser timeout, is carried to S3-T11 by decision 0146's rule

| | |
|---|---|
| Status | Lead decision, 2026-12-12, under [decision 0146](0146-slice-s2-open-items-carried-to-their-first-consumer.md) as the owner accepted it, applied as [decision 0175](0175-slice-s2-open-items-outside-decision-0146-carried-to-their-first-consumer.md) applies it. It takes effect only when item 4's reader returns CONFIRMED for both facts of item 2 |
| Date | 2026-12-12 |
| Owner | The lead |
| Amends | TASKS.md S3-T11 (one line: its goal also takes OI-499); TASKS.md S2-T10 acceptance boxes 1 to 4, document 12 TST-168 and TST-280 and document 14 PLN-32, for slice S2 only and only as decision 0146 already amends them: OI-499 counts as an item a decision record names as carried; [OPEN_ITEMS.md](../../OPEN_ITEMS.md) **OI-499** (one dated line); [docs/README.md](../README.md) (one decision-index row) |
| Does not amend | Decisions 0146 and 0175 and their tables; REV-41 and REV-42; rule 39 and OI-499's own NEEDED line; the words or state of any box; any code, test, timeout, retry setting, hosted check or workflow; AGENTS.md and CLAUDE.md |
| Purpose | Decide by the rule already used for every other still-owed slice S2 identity how the slice S2 gate counts OI-499, a random hosted failure entered after decision 0175's table was fixed |
| Read first | Decision 0146 items 1 to 5; decision 0175 items 1 to 5; OPEN_ITEMS.md **OI-499**; TASKS.md S2-T10 and S3-T11; document 12 TST-168 and TST-280 |

## Context and evidence

- OI-499 records one random hosted failure, under rule 39. The first attempt of the hosted run of pull request 353 (head `794869a0`, a documents-only change) failed in job `suite (web-checks)`, in the browser test `tests/audit/answer.spec.ts` "opened scenes show class and status words and the closed page does not". The same jobs, rerun once on the same head, passed. The entry was merged with pull request 357.
- The retained log of the failed attempt shows where the test stopped. It is the twelfth of the test's fourteen page loads, the Arabic open scene with status `observed`, at the test's line `await page.goto(`. The error is `page.goto: net::ERR_ABORTED; maybe frame was detached?`, and the test then ran out its 30 s limit (35.0 s in all). The eleven loads before it and the other 56 tests of the run passed, most in under one second.
- Diagnosis so far: the browser aborted a navigation. A slow scene or an unbounded wait on an element did not cause this failure. The tests load their pages from the Vite development server, which the configuration starts without capturing its output. The retained log therefore cannot show whether the server forced a page reload at that moment. One candidate cause is the server's own dependency step forcing a full page reload. It is not established, and this record does not assert it.
- The entry has no RAISED BY line naming a review of S2-T10 work or a gate re-review. Under decision 0146 item 1, an identity still owed that TST-168 does not move is carried. Decision 0175 fixed its table before OI-499 existed, so no record yet names it.
- The draft gate read S2-EVT10GE.rv1 asks that this failure be given its applicable disposition, and that it not disappear into a general category.

## Decision

1. **What this record carries.** Only OI-499. It is still owed. It is not in decision 0146's table or decision 0175's.
2. **The two facts this rests on.** Each is read at the head of this record's pull request.
   - (F1) The OI-499 entry on main has no RAISED BY line. No line of it names a review of S2-T10 work or a gate re-review. Decision 0146 item 1 therefore carries it and does not let TST-168 move it.
   - (F2) No later slice needs OI-499 closed before its own work. Its subject is one browser test of the answer page that runs in every slice's hosted checks. Its first consumer is the next slice's follow-up task, S3-T11. A failure of that test in any later run is recorded under rule 39 in this same entry.
3. **S3-T11 takes it.** The goal of S3-T11 also covers OI-499, under the criteria of decision 0146 item 3, unchanged. It is closed by a fix or by one REV-42 line, the reviewer checks the closure, and it is not deferred out of that task.
   - Its NEEDED line stands word for word: the cause named and fixed with a planted case, or two weeks without another failure of this test, whichever comes first. A green rerun alone does not close it.
   - The cheap earlier check of the entry, and a run that captures the server's output, are the first work of S3-T11 on it.
4. **The independent check.** One counted reader returns CONFIRMED or REFUTED for F1 and F2, and reads the diagnosis paragraph against the retained log. The reader is of a maker other than Anthropic, the lead's maker. If either fact is REFUTED, items 1 to 3 do not apply and OI-499 stays an open slice S2 item.
5. **How the slice S2 gate counts it.** As decision 0146 item 4 states: OI-499 is excluded from TST-168's open-item closure condition for slice S2 only. The S2 gate record lists it with S3-T11 as its destination and its lane. It is never recorded as closed. Its entry gains one dated line naming this record and S3-T11.
6. **Nothing is weakened.** As decision 0146 item 5 states. The test, its timeout, the hosted job and every check stay as they are. No retry, skip or longer limit is added. The failed attempt and its rerun stay recorded as they were.

## What does not change

- OI-499's entry keeps every line, its owner and its proof. Only the dated carry line is added.
- No code, test, configuration, workflow or check changes. No hosted job is rerun to obtain a green result.
- OI-498, the random package-source failure, is not carried by this record. Its fix is S2 work.

## Sources

- OPEN_ITEMS.md OI-499, as merged by pull request 357.
- The retained log of job `suite (web-checks)`, first attempt of the `ci` run of head `794869a0`, and its passing second attempt.
- `web/tests/audit/answer.spec.ts` and `web/playwright.answer.config.ts` on main.
- Decision 0146 items 1 to 5, decision 0175 items 1 to 5, document 12 TST-168, and CLAUDE.md rules 39 and 46.
- The draft gate read S2-EVT10GE.rv1 and lead ruling L-4970.
