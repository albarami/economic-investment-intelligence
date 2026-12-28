# Decision 0286: A guide land price stands on the outline published with it

| | |
|---|---|
| Status | Proposed, 2026-12-28. It takes effect with the first release built after it merges, after an independent read by a maker other than its writer and other than the builder. It claims no passed check |
| Date | 2026-12-28 |
| Owner | Lead 1 |
| Amends | Document 03, section 7.3, `pub_land_price`; its paragraph on the map layers, by which land prices use `district` geometry; [decision 0238](0238-what-the-release-holds-at-the-pressed-spot.md), the place of the guide price in the answer of a pressed point |
| Does not amend | Any price, bound, use, year or key; the join by number and name; the omissions of [decision 0239](0239-a-published-range-of-guide-prices-is-released-as-a-range.md) and their counts |
| Purpose | Never show a price on ground for which it was not published |
| Read first | Decisions 0238 and 0239; document 03, DAT-167 |

## Context

The national GIS centre publishes its guide land prices of 2026 with an outline for each district. The release dropped that outline and showed each price on the district layer of 2020, joined by number and name. Lead 1 compared the two over the held files on 2026-12-28: of the ground that shows a price, 93.5 per cent lies inside the outline published with that price, 4.2 per cent inside the outline of another district's price, and 2.3 per cent inside none. For one district the two outlines do not touch; they lie about four kilometres apart. Every released value equals the published one.

## Decision

1. `pub_land_price` carries the outline that its source publishes with the price. A price without a readable outline stops the build. No other outline ever stands in for it.
2. A pressed point gets the price whose own outline holds it. The answer names the price's district. Where two different outlines hold the point, no price is shown and the page says that they meet there. Where none holds it, the page says that no published price can be shown for this point; it does not say that none exists.
3. The map draws each price and each range on its own outline. A district without a price row is neither drawn nor named as without a price, because another district's price can lie on its ground. Where the uses of one district stand on several outlines, each outline is drawn for its own uses only.
4. The build records for each row whether its outline has any point in common with the released outline of the same district. No district is named in the code.
5. The recorded sales are published by district name, without an outline. Where item 4 finds no common point, the sales stay under the name of their district, one sentence says that they cannot be assigned to the spot, on both grounds, and the sales layer does not colour that district. The sales of another district never take their place.
6. A release of the earlier form, without these columns, is refused by a program that needs them.

## Consequences

- Prices left out today because their district is not joined by number and name stay left out and counted. Showing them on their own outline is a later change.
- The two layers keep their own dates: the prices and their outlines are of 2026, the districts of 2020. The page does not repair the difference; it stops hiding it.
- Undo: revert the change and build again. No stored state depends on it.
