# Decision 0233: One listed place without a category is left out

| | |
|---|---|
| Status | Ordered by lead 1 on 2026-12-24, on the advisor's yes of the same day for this one entry. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-24 |
| Owner | Lead 1 |
| Amends | [Decision 0223](0223-an-area-leaves-out-the-places-that-the-map-withholds.md) item 1, by one row of another table under the same reason; [document 08](../08_BACKEND.md), its sentence on the places that an area leaves out |
| Does not amend | The display rule PUB-49, the released tables, any contract, playbook or page text, and the reasons that refuse a whole area |
| Purpose | Keep an entry that reads like the name of a person off the map until its source says what the place is |
| Read first | Decision 0223 items 1 and 2 |

## Context

The table `pub_place_fsq` holds the listed places of an open source. For some of them the source states no category. One of these entries reads like the name of a person, and nothing in the source says that it is a shop, an office or any other place. The product shows no lookup of an individual (rule 24 of the agent rules).

Lead 1 counted 4,017 of 40,207 listed places without a category. The names of 718 of them have the same plain form of two or three capitalised words. Most look like shops. Nobody can tell from the data which of them name a person.

## Decision

1. **The entry is left out while it has no category.** The layer withholds a row of `pub_place_fsq` when the key of its source identifier stands in a closed set in the code and its `category_ids` is empty. The reason is the existing `display_context_unproven`. An area leaves out the same row, as it does under decision 0223. If a later release of the source states a category, the entry is shown again without a change of code.
2. **The set holds one key and no name.** The key is the SHA-256 of the source identifier, with its digits written as letters. It keeps the name and the identifier out of the code, the tests and the records. It is not a secret: a person who holds the source file can find the entry with it.
3. **The row stays in the release** and keeps its source chain. No figure of the release changes.

## Consequences

The map shows one listed place less, and its answer counts one withheld row more.

This record does not settle the wider question of the other listed places without a category. A rule for them, or another key in the set, needs a new decision.
