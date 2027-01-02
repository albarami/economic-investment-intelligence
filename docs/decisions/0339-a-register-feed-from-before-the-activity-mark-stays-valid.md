# Decision 0339: A register feed from before the activity mark stays valid

| | |
|---|---|
| Status | Proposed, 2027-01-01. It takes effect when the advisors of the build have accepted it and a maker other than its writer has read it with its code |
| Date | 2027-01-01 |
| Owner | Lead 1 |
| Decided by | Open. The main advisor asked on 2027-01-01 for the compatible form to be prepared; the class of the change under DAT-120 and DAT-121 is not decided here |
| Amends | [Decision 0245](0245-companies-whose-register-publishes-no-activity.md) item 1, only its words "which is never empty" and "it belongs to the first version of this one"; document 03, DAT-08, DAT-21 and the row `activity_basis` of section 6.1 |
| Does not amend | The two values of the mark and what they say; decision 0245 items 2 to 8; the refusal of a row with neither code nor text that is not marked `not_published`; DAT-120 and DAT-121; any tick |
| Purpose | Add the mark to a contract that is already in use, without refusing a feed that was valid before |
| Read first | Decision 0245; document 03, section 13 |

## Context

Decision 0245 says of the register feed: "The feed contracts are not on main yet, so it belongs to the first version of this one." When the mark was built, that was no longer so. The contract had come to main on 2026-12-25, and document 03, section 13, counts the version rules from the merge of a contract's own file into main.

The first form of the mark refused every row without it. It also refused a file without the column, because a file is accepted only with the exact field names. So a feed that was valid before would have been refused. The contract check of DAT-120 found this on the joined head.

## Decision

1. **A feed from before the mark stays valid.** It has no column `activity_basis`, or it leaves the column empty in every row. Its rows keep the older rule: a code or a text, or a refusal under DAT-21. Nothing is read into the empty mark, and no step writes a mark into such a feed.
2. **One former header is accepted,** for the table `establishment_activity` alone: the field names without the last one. Any other missing, added or turned column is refused as before.
3. **A feed marks all of its activity rows, or none.** A feed with some marks is refused as a whole under DAT-21 with `ACTIVITY_BASIS_MISSING`. So a mark that is lost from a new feed is still found. A feed that has lost every mark cannot be told from an older one: its rows with an activity pass by the older rule, and its companies without one are refused under DAT-21. Item 4 is what finds such a loss where the feed is made.
4. **The world build still marks every row.** Its own check refuses a month in which one mark is missing or disagrees with the register.
5. **A company without a published activity** keeps the form of decision 0245: a row marked `not_published`, alone and primary, with neither code nor text. Before the mark, such a row was refused, so no feed that was valid before holds one.

## Consequences

- The readers of this table on main are the two forms of the feed check, the set-aside step, the linkage step, which checks the file and its header, parses the activity rows and discards them, and the writer of the world build. None of them reads an old row in a new way. The product does not read the table.
- The explanation of the contract has changed, so `scripts/contract_changes.json` needs one entry with a ruling by a person for the exact texts. The main advisor of the build gave it on 1 January 2027 as MAIN-0339: minor. This record gives no such ruling itself.

## Sources

- [Decision 0245](0245-companies-whose-register-publishes-no-activity.md), items 1 and 4.
- [Document 03](../03_DATA_CONTRACTS.md), section 6.1 and section 13 (DAT-120, DAT-121).
