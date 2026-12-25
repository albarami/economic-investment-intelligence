# Decision 0250: Prices of land per square metre first

| | |
|---|---|
| Status | Accepted by lead 1 on 2026-12-25 (ruling L-7316), after an independent read by another maker; its code merged with this ruling |
| Date | 2026-12-25 |
| Owner | Lead 2 |
| Amends | Document 03, DAT-167; document 07, C41 and MTH-116; document 08, the layer route and BE-134; document 10, Land guide prices and FE-152 |
| Does not amend | Stored units, recorded sales, comparisons on the published basis, the range rule of decision 0239 or the class method of MTH-126 |
| Purpose | Let a reader use square metres and still check the published price |
| Read first | Document 03, DAT-167; document 07, MTH-116 and MTH-126; decision 0239 |

## Context

The national GIS centre gives the district guide price per square foot. A reader
working in square metres cannot read it as a price per square metre. Recorded
sales on the map are already priced per square metre or for a whole unit. A
guide price is neither a recorded sale nor a rent.

## Decision

1. **Lead with riyals per square metre.** Read the stored basis of each single
   guide price. A foot is exactly 0.3048 metres, so a square foot is 0.09290304
   square metres. For `per_ft2`, `price_per_square_metre` in `eii_core.calc`
   divides the published price by 0.09290304 and rounds the result once to the
   nearest whole riyal, half up. For `per_m2`, show the published figure alone
   without conversion or rounding. Withhold an unknown basis as `price_basis_unknown`.
2. **Keep the published figure beside it.** The main fact `guide_price_class`
   carries `calculated` only for a conversion. The smaller `guide_price_published`
   fact then gives the original riyals per square foot. A unit alone does not
   distinguish fact ids. Both facts open the same source chain, with the published
   amount, factor and method. The table keeps both units and the key shows only
   prices per square metre.
3. **Keep classes independent of display rounding.** Order the published figures
   in like units without rounding and name the main fact at each class break.
   For example, invented prices of 100 and 100.01 riyals per square foot both
   display as 1,076 per square metre but remain distinct for classification.
   A range still has no single price, midpoint or class.
4. **Leave storage and recorded sales alone.** Store every price in its original
   unit. Keep recorded sale prices and counts as published and name their basis
   on the card. The later `price_measures` card will use the same function and
   order for its per-square-foot medians, not for a whole unit.

## Consequences

The map and its server must agree on the two fact slots. Reverting both together
restores the earlier display without rewriting a release. A different source
basis would need a specified conversion before it could be shown. Showing
ranges or changing how recorded deals are compared remains separate work.
