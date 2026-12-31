# Decision 0316: A municipality is found by its short name

| | |
|---|---|
| Status | Proposed, 2026-12-30. It takes effect when it merges with its code after an independent read by a maker other than its writer. It ticks no box |
| Date | 2026-12-30 |
| Owner | Lead 1 |
| Amends | The row Outputs of `resolve` in [document 08](../08_BACKEND.md) section 6.2, for the names by which a municipality is met |
| Does not amend | [Decision 0248](0248-lusail-is-found-where-the-city-is.md), [decision 0256](0256-the-search-offers-a-name-once.md), [decision 0262](0262-entries-with-one-name-say-where-they-lie.md), any released table or key, the folding of document 08 section 2.1, the limit of five entries, the fields and match words of the answer, the search for activities |
| Purpose | A visitor who types "Doha" or «الدوحة» finds the municipality |
| Read first | Decisions 0256 and 0262; document 08, `resolve` |

## Context

The boundary source names each municipality with the word for its kind: "Doha Municipality" / «بلدية الدوحه». The search compares whole names, and the row has no second name. On release `b19742f95089` "Doha" and «الدوحة» therefore find nothing, while the full name finds the municipality in both languages.

## Decision

1. **The short name counts.** A place of the kind `municipality` is also met by its published name without the word for its kind: "Municipality" as the last word of the English name, «بلدية» as the first word of the Arabic name, compared after the folding of the search. Nothing else is taken off, and no other kind of place has a short name.
2. **The published name is shown.** The entry keeps its published names, key, point and source. The short name is used for the comparison alone and is never shown as a name of the source. Its match word is `normalised`.
3. **Whole names stay first.** A place or an activity whose whole published name was typed stands before a municipality met by its short name.
4. **A name that is only the word for the kind** gives no short name.

## Consequences

- "Al Wakra" offers the district and then the municipality.
- A spelling that the source does not use, "Al Wakrah" for example, is still not found. That needs a second name with a source.
- If the search later also offers parts of a name, this rule stays: otherwise the districts whose names hold «الدوحة» could fill the five entries.

## Sources

- The names: the boundary source `bnd_hdx` of the source registry, level one.
- The answers of release `b19742f95089` to five typed names, 30 December 2026, 20:36.
- The code before this change: `product/src/eii_product/tools/resolve.py`, `_collect`, `_best` and `_rank`.
