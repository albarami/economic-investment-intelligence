# Decision 0216: Two clauses of the slice S3 gate that the next Public release cannot show are carried

| | |
|---|---|
| Status | Decided by the advisor on 2026-12-23 on lead 1's proposal of the same day; lead 1 accepted the decision as it stands. It takes effect when this record merges after an independent read by a maker other than its writer. It gives no checkbox credit and does not approve the gate or a release |
| Date | 2026-12-23 |
| Owner | Lead 1, who is accountable for both deliveries |
| Scope | Two clauses of the slice S3 gate, for the Public release built from main as pull request 494 left it, and for each later release until the clause's own return condition in item 4 is met |
| Amends | The slice S3 gate in [TASKS.md](../../TASKS.md) and in [document 14](../14_IMPLEMENTATION_PLAN.md) by one sentence each; TASKS.md S3-T14 and S3-T17 by one amendment line each; document 14, **ENHANCEMENT BACKLOG**, by the section **Work moved by decision 0216**; [OPEN_ITEMS.md](../../OPEN_ITEMS.md) by OI-538 and OI-539; the [decision index](../README.md) by one row |
| Does not amend | Every other word of the gate; any acceptance criterion of a task; decisions 0022, 0102, 0131, 0147, 0183 and 0188; [decision 0126](0126-first-live-release-without-the-register-bundle.md), which stays proposed; any code, test, check, bound, pin or hosted job; AGENTS.md and CLAUDE.md |
| Purpose | Say openly which two clauses this release cannot meet and why, keep the work open with an owner, and state what the page must show until it is done |
| Read first | The slice S3 gate; document 14 PLN-32; document 12 TST-168 and TST-280; decision 0183, a precedent for the form only |

## Context and evidence

The code of both clauses is built and proved with invented data. The release does not hold the table that either one reads.

| Clause, word for word | What is proved on the code | Why the release cannot show it |
|---|---|---|
| "population by age and sex over an area" | S3-T14 boxes 4, 5, 6 and 8, PROGRESS.md **S3-T14 acceptance boxes decided on the train S3-6 head (2026-12-14)** | The card sums whole cells of `pub_pop_agesex_grid`. The release producer leaves this table out by its closed and tested list `_DEFERRED`, deferral D29 of lead ruling L-2000 (2026-11-25): with `pub_trade_ext` it was 8.8 of the 10 GB of stored rows, and the build after the producer holds every table in memory |
| "the financial centre's firms are counted per tower, with district-level firms never drawn as building points" (document 14; TASKS.md joins the same words with "and") | S3-T17 boxes 2 to 6, PROGRESS.md **S3-T17 boxes 2 to 5 proved on main ed30ada7 (2026-12-15)** | The layer reads `pub_register_company`. The producer has no phase for the register tables (lead ruling L-6182 item 1), so no register table reaches a release. S3-T17 box 1 is also open and waits for decision 0188, which only the owner can accept |

D29 had no open item, backlog row or decision record until now.

## Decision

1. For the scope above, these two clauses are carried as unmet. Neither is recorded as passed, closed or ticked. No box of S3-T10, S3-T14 or S3-T17 is ticked by this record, and none is loosened.
2. For the slice S3 gate only, PLN-32 and TST-280 exclude the two clauses, with OI-538 and OI-539, from TST-165 and TST-168 as carried criteria. The first live release does not need them, because the page says that it has no such data and shows no figure in their place. Every other word of the gate stays required, and missing evidence never counts as a pass.
3. Until a clause returns, these conditions are checked on the staged release in English and in Arabic, before the gate is approved:
   - the age and sex card of a drawn area says that there is no data. It shows no figure, no zero and no estimate;
   - a published figure for a municipality appears, if at all, only for that municipality. It is never spread over a drawn area (project rule 10);
   - the tower layer says that there is no data. Missing register coverage never becomes a count of zero;
   - a firm known only by its district is never drawn as a point.
4. A clause returns at once with the first release that holds its table, and is then required in full:
   - the population clause: the release path after the producer runs without holding every table in memory, inside the memory bound in force. The table then leaves `_DEFERRED`, the release holds the real grid, and the card for a drawn area is proved on that release in both languages;
   - the tower clause: decision 0188 is settled by the owner, S3-T17 box 1 is met, a reviewed producer phase carries the staged register, and OI-513 is settled. The counts, the district rule and the company list of a tower are then proved on that release.
5. This record approves no memory limit, no read of a register file, no command and no spending. The owner's permission of decision 0188 stays the owner's alone.

## Alternatives

- **Hold the release until both tables are in it.** Rejected: one waits for a rebuilt release path and the other for the owner's decision, and the page is honest without them.
- **Show the municipal figures in the drawn-area card.** Rejected: project rule 10 keeps a published figure on its own geography.
- **Call the clauses met on the proofs with invented data.** Rejected: those proofs say nothing about what this release shows.

## Change triggers and rollback

A wider change to the gate needs a new decision record. To roll back, revert this record and its task, gate, plan, open-item and index additions in one reviewed pull request. Both clauses are then required again.

## Sources

- The signed decision of the advisor of 2026-12-23, 21:46 Qatar time, items 2 and 3, and lead 1's acceptance at 21:49.
- Lead rulings L-2000, L-6182, L-7233 and L-7234.
- `custodian/src/eii_custodian/release/producer.py`, `PHASES` and `_DEFERRED`; `custodian/tests/test_release_producer.py`, `test_the_go_live_deferral_is_closed_to_the_two_largest_tables`; `product/src/eii_product/tools/public_context_tools.py`, the `NO_DATA` branch of a table that the release leaves out; `product/tests/test_layers_fc_firms.py`.
