# Decision 0311: Each contract change is compared with the version before, and two older land price changes are named as a debt

| | |
|---|---|
| Status | Proposed. It takes effect when it is accepted and merged, after an independent read by a maker other than its writer. It claims no test, no passed check and no box |
| Date | 2026-12-30 |
| Owner | Lead 1 |
| Scope | How DAT-120, DAT-121 and DAT-122 are held by a check (S4-T01), and what is said of the contract changes already on main |
| Amends | Nothing now. Item 6 says what a later accepted decision would have to hold before one of two exact past changes may keep its contract name |
| Does not amend | DAT-120 to DAT-124 of [document 03](../03_DATA_CONTRACTS.md); [decision 0220](0220-the-origin-marker-in-the-first-version-of-each-contract.md); any field, table, value or released byte; any privacy rule |
| Purpose | Let no contract change pass unseen, and say openly which past ones have no accepted ground for the name they kept |
| Read first | Document 03, DAT-120 to DAT-124; decision 0220 item 5; decisions [0239](0239-a-published-range-of-guide-prices-is-released-as-a-range.md), [0286](0286-a-guide-land-price-stands-on-its-own-outline.md) and [0301](0301-the-source-entry-of-a-release-names-its-publisher-title-and-basis.md) |

## Context

DAT-120 asks that the hosted checks fail on an unclassified contract change. The program that compares two versions, `conformance/contract_compare.py`, is on main and tested on invented cases. Nothing runs it against the version before.

On 2026-12-30 it was run, read only, on the nine merges of main that touched the contracts or the registry of the release tables, each against its first parent [S1]. The run was given no list of consumers, so it says nothing about whether an added table was already read.

| Request | What the program says | What the records say |
|---|---|---|
| 516 | Major: `pub_land_price.guide_price` may now be null. Two nullable columns were added with it | Decision 0239, accepted, orders the change and does not name the version |
| 540 | Major: 27 columns and keys of origin that must be filled. One table was added | Decision 0220 says that no `release.v2` follows. Its item 5 is a rule for the first merge of a file; whether it covers a registry that already stood on main is not settled here |
| 547 | Major: `pub_land_price.geometry` and `outline_meets_district` must be filled | Decision 0286 orders the change. It is still Proposed and does not name the version |
| 519 and 542 | Unclassified: changed texts, four and one | No statement by a person was found |
| 548 | Unclassified: one changed text | Decision 0301 holds the statement by a person, minor, for this exact pair of sums |

The other three merges changed no contract that stood before them.

## Decision

1. **Future changes.** DAT-121 and DAT-122 hold word for word. A major change needs the new major version and its own suite. There is no general exception, also not for a program and a release that are built from one commit. The wage bands, the crossing classes and the fact schema stay under DAT-122.
2. **What is compared.** The check names two commits, the base and the candidate, and compares the contracts and the registry of the release tables between them. For a request the base is the commit of the base branch that it stands on, taken again after each move of the request. On the base branch itself it is the first parent. A base that is missing, or a history too short to hold it, is a failure and never a pass.
3. **Every change is judged.** A minor change does not hide behind a major one, nor an unclassified one behind either. An unknown form fails. For an added table the names of the tables that are already read come from the program at the base; without that evidence the check fails.
4. **A changed text needs one entry of a committed list.** The entry gives the file, the SHA-256 before and after, the kind, the reason, and the person's ruling behind it. Without the person's own classification there is no entry. An entry that says major is held to item 1.
5. **An entry counts once.** It holds for its exact change between its two sums and for no later one. Entries of the past stay unchanged and are checked against their own change; they are not looked for in a later request. An entry that is used again, that has no change, that contradicts another one or that was altered stops the check. The entry of decision 0301 is taken over for its exact pair alone.
6. **The two land price changes are a debt.** They are named in the table below by file and sums. Neither may keep the name `release.v1` on the strength of this record. A later accepted decision may allow it for one of them, for this exact change alone, when all of these stand: an accepted authority that names the version; a test in which the older form, in every other respect whole, is refused for the change in question; a test in which the present form is accepted; and evidence that nobody outside this project takes the contract. Where one of them is missing, the change is paid by a new major version.
7. **What else stays open.** The place of request 540 under decision 0220, and the changed texts of requests 519 and 542, are open points. Nobody guesses their kind.
8. **How it is built.** With the present comparison program. The part that needs the history stands in the present guard suites, whose hosted checkouts receive the whole history. No code for an exception is written before a decision of item 6 is accepted.

### The two changes

Both changed one file, `custodian/src/eii_custodian/conformance/release_registry.json`.

| Request, merge commit | SHA-256 before | SHA-256 after |
|---|---|---|
| 516, `2ffd9a488` | `b4d873690631bc5ee0094be538688dc6f4a6e4e28f5fb3466dfb276c17c25325` | `d9624f8b4716a898f902d3a43c919cf3836091b8713fcddfe329423a26b8818b` |
| 547, `61b2da846` | `a216160ec74833028e76bb8e0c307bd80a821acc624ec7cbf59782e4ef1e122d` | `6e241938652406e6b1ae3836b9838e07b8cdfc0405081b7cca8fdc3128ed965c` |

| Asked by item 6 | 516 | 547 |
|---|---|---|
| Accepted authority that names the version | Missing: decision 0239 is accepted and silent on it | Missing: decision 0286 is Proposed and silent on it |
| The older form is refused for this change | Not found. A release of that age also lacks the outline and is refused for that, which proves the change of 547 and not this one | Stands: the release check of the product refuses a table without either column, and a test removes each of them |
| The present form is accepted | To be named in the later decision | To be named in the later decision |
| No user outside this project | To be shown | To be shown |

## Tests the check needs

- The five cases of S4-T01: a removed, a renamed, a retyped and a re-meant field, and a new closed value.
- A tightened null rule, a changed rule of the reference period, a change of a closed list, and several kinds of change in one request.
- A major change without authority is refused. A later request that changes nothing passes, with the old entries in place.
- A request moved onto a new base, a history that is too short, and the first parent on the base branch.
- Each fault of an entry in item 5.
- An added table without evidence of its consumers is refused; the same input with evidence that nobody reads the table is minor.

## Consequences

- An intended change of a text costs one entry with a person's word. An intended major change costs a new version and its suite.
- The box of S4-T01 stays open until the check is built, read by another maker and green.
- Undo: remove the check and the list. No release and no stored state depends on them.

## Alternatives

- **A general exception while program and release are built from one commit.** It would let any major change keep its name. Not chosen.
- **Report and never refuse.** DAT-120 asks for a refusal.
- **Compare with the last published release and not with the base.** Then a request is judged by changes that others made before it. Not chosen.

## Sources

- [S1] The comparison of 2026-12-30 over main up to `d9e71c456d0d`, by the program of the repository; no contract was changed.
- [S2] The decisions and requirements named above; `product/src/eii_product/store/release_check.py`, the check of `pub_land_price`; `product/tests/test_mounted_release_http.py`, the test that removes each column.
