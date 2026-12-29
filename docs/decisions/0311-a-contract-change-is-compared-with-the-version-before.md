# Decision 0311: Each contract change is compared with the version before, and a major one under the same name needs a named decision

| | |
|---|---|
| Status | Proposed. It takes effect when it is accepted and merged, after an independent read by a maker other than its writer. It claims no test, no passed check and no box |
| Date | 2026-12-30 |
| Owner | Lead 1 |
| Scope | How DAT-120, DAT-121 and DAT-122 are held by a check (S4-T01) |
| Amends | [Document 03](../03_DATA_CONTRACTS.md), DAT-121 and DAT-122: a major change may keep the contract's name when an accepted decision says so, by items 4 and 5 |
| Does not amend | What counts as minor or major; DAT-120; DAT-123; [decision 0220](0220-the-origin-marker-in-the-first-version-of-each-contract.md); any field, table, value or released byte; any privacy rule |
| Purpose | Let no contract change pass unseen, and let none pass as minor that is not |
| Read first | Document 03, DAT-120 to DAT-124; decision 0220 item 5; decisions [0239](0239-a-published-range-of-guide-prices-is-released-as-a-range.md), [0286](0286-a-guide-land-price-stands-on-its-own-outline.md) and [0301](0301-the-source-entry-of-a-release-names-its-publisher-title-and-basis.md) |

## Context

DAT-120 asks that the hosted checks fail on an unclassified contract change. The program that compares two versions, `conformance/contract_compare.py`, is on main and tested on invented cases. Nothing runs it against the version before.

On 2026-12-30 it was run, read only, on nine merges of main that touched the contracts or the registry of the release tables, each against its first parent. Three were major and kept the name `release.v1`:

| Request | Change | What the records say of the version |
|---|---|---|
| 516 | `pub_land_price.guide_price` may be null, with a new null rule and type form | Decision 0239 orders the change and does not name the version |
| 540 | 27 columns and keys of origin that must be filled | Decision 0220 says why no new version follows |
| 547 | `pub_land_price.geometry` and `outline_meets_district` must be filled | Decision 0286 orders the change and says that a release of the earlier form is refused by a program that needs the columns; it does not name the version |

Three more held a changed text, which the program calls unclassified until a person states the kind. The other three changed no contract that stood before them.

## Decision

1. **The version before.** The check compares the contracts and the registry of the release tables at the head of a request with those at its base. On the base branch itself, the version before is the first parent.
2. **What passes alone.** No change, and a change that the program calls minor.
3. **A changed text needs one line.** For a change that the program can not classify because a text changed, one line in a committed list gives the file, the SHA-256 before and after, the kind (minor or major), the reason and the ruling or decision behind it. A line holds for these two sums and for no other form of the file. A line that says major is held to item 4.
4. **A major change under the same name is refused,** unless a line of the same list gives the contract, the record, the field and the kind of change, and names a decision that is accepted. That decision must say in its own words why the name stays and what happens to a release of the earlier form.
5. **When a decision may keep the name.** Only while program and release are built from one commit, no reader outside this project takes the contract, and a release of the earlier form is refused with a reason and never read as if it were of the new form. Otherwise the change is a new major version, as DAT-121 and DAT-122 say.
6. **A line is not a pass for more than it names.** A line without its change, a change with two lines, a line whose sums do not match and a line that names a proposed or a missing decision each stop the check. Lines are added and never changed.
7. **The two land price changes.** The name `release.v1` stays for the changes of decisions 0239 and 0286, on the condition of item 5. Before the check is switched on, a test shows for each of the two that a release of the earlier form is refused. Until then this is an open point and not a finding.
8. **The check refuses.** It is part of the tests that already receive the whole history, so no hosted step is added. A history that is too short to hold the base is a failure and never a pass.

## Consequences

- An intended change costs one line and, when it is major, one accepted decision.
- The box of S4-T01 stays open until the check is built, read by another maker and green, with a planted case for a removed, a renamed, a retyped and a re-meant field and for a new closed value.
- Undo: remove the check and the list. No release and no stored state depends on them.

## Alternatives

- **Hold DAT-121 word for word.** Each of the three changes would need `release.v2`, with its own suite, although no reader outside this project exists. Not chosen for these; item 5 says when it applies.
- **Report and never refuse.** DAT-120 asks for a refusal.
- **Compare with the last published release and not with the base.** Then a request is judged by changes that others made before it. Not chosen.

## Sources

- [S1] The comparison of 2026-12-30 over main up to `d9e71c456d0d`, by the program of the repository; no contract was changed. New tables were counted as read by no consumer.
- [S2] The decisions and requirements named above.
