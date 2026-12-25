# Decision 0239: A published range of guide prices is released as a range

| | |
|---|---|
| Status | Accepted by lead 1 on 2026-12-25 (ruling L-7316), after an independent read by another maker. It takes effect with the next release that is built. The last sentence of item 1 is amended by [decision 0259](0259-the-publisher-writes-the-higher-price-first.md) |
| Date | 2026-12-25 |
| Owner | Lead 1 |
| Amends | Document 03, section 7.3, `pub_land_price`, and DAT-167 |
| Does not amend | The district, use and year key, card C41's comparison with a deal price, or the present map layer's answer for single prices |
| Purpose | Keep the two bounds that the source publishes, and count every omitted use and district |
| Read first | Document 03, DAT-07 and DAT-167; document 04, PUB-107 |

## Context

The national GIS centre publishes guide land prices by district and use. The
reader keeps a single price and silently omits a published range. Lead 1 counted
the held source once on 2026-12-25, over its 161 districts, and supplied these
counts in the task brief. This worker did not read the source or repeat the count.

| Use in the source | One price | A published range | No price |
|---|---|---|---|
| CommercialPrices | 123 | 38 | 0 |
| ResidentialPrices | 117 | 41 | 3 |
| ResidentialPriceFlats | 14 | 4 | 143 |
| ResidentialPriceVillas | 18 | 0 | 143 |
| ResidentialCityCenter | 1 | 0 | 160 |

## Decision

1. **A published range keeps both bounds.** A field containing two plain prices
   separated by one ASCII hyphen gives `guide_price_low` and `guide_price_high`,
   both `decimal(12,2)` in QAR per square foot, and a null `guide_price`. The
   single-price grammar and rounding apply to each bound, including thousands
   separators and decimals. No whitespace is admitted: the reviewed field
   declaration confirms strings, and confirms no exception to the single-price
   whitespace refusal. Malformed text is refused, never guessed or silently
   omitted. A lower bound that is not strictly below the upper bound is refused.
2. **Every row has exactly one form.** A single published price has both bounds
   null; a range has both bounds and a null single price. The writer refuses a
   mixed, partial or empty form. The district, use and year key stays unchanged.
   No midpoint, mean or class is computed from a range.
3. **Omissions have counts and reasons.** Source coverage counts districts with
   no published price separately for every use, including zero counts. It keeps
   the three existing district-join reasons and separately counts frame districts
   absent from the source. These records hold counts and closed reasons, never
   district names; document 03 lists them.
4. **Card C41 stays with single prices.** Its comparison with a deal price does
   not use a range. Both stores retain the new bounds under their declared decimal
   types. The existing layer query returns its present columns, permits a null
   single price, and the layer continues to omit such a row. Showing a range on
   the page is a separate piece of work.
5. **The change takes effect with the next release that is built.** Existing
   releases are not rewritten. The lead still owes a build against the held source,
   a comparison of its counts with the table above, loading into both live stores,
   and mutation testing of the changed functions.

## Consequences

A release can retain the source's published range without turning it into one
price. The source chain and snapshot date apply to each bound. The figures draw
classifies both bounds as prices. This record claims no completed real-source
build, live load, independent approval or slice gate.
