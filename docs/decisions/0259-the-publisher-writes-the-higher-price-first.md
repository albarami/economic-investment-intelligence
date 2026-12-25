# Decision 0259: The publisher writes the higher price first

| | |
|---|---|
| Status | Proposed by lead 1, 2026-12-26. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-26 |
| Owner | Lead 1 |
| Amends | [Decision 0239](0239-a-published-range-of-guide-prices-is-released-as-a-range.md) item 1, its last sentence; document 03, **Guide land prices** |
| Does not amend | Decision 0239 items 2 to 5, the grammar and rounding of a price, the refusal of a malformed text, the rule of the writer that a lower bound stands strictly below its upper bound |
| Purpose | Read the published ranges in the order in which the source writes them |
| Read first | Decision 0239; document 03, **Guide land prices** |

## Context

Decision 0239 releases a published range of guide prices with both bounds, and refuses a lower bound that is not strictly below the upper bound. The reader took the first price of the text as the lower one.

The first offline replay with this code, on 2026-12-26, stopped at the stage `gis_property_singles` with `guide_price_range_order`. No table was made and nothing was published. Lead 1 then counted the held source: of its 161 districts and five uses, 83 fields hold a range, 38 commercial, 41 residential and 4 for flats, which are the counts of decision 0239. All 83 write the higher price first, in the form `900-701`. None writes the lower price first, and none holds two equal prices. The build against the held source, which decision 0239 item 5 still owed, would have shown this before the merge.

## Decision

1. **Either order is read.** After each of the two prices is parsed and rounded as before, the smaller is `guide_price_low` and the larger `guide_price_high`. Both are prices that the source publishes. Nothing is computed, and no price is changed.
2. **Two equal prices are refused** with `guide_price_range_order`, also when they become equal by the rounding. Such a text is neither a range nor one price, and the source holds none today.
3. **Everything else stays.** A malformed text stops the build with its field and pattern.

## Consequences

The next replay releases 83 ranges, less those of districts that the join leaves out, which are counted as before. The replay itself is repeated under decision 0257 item 1, on merged code.
