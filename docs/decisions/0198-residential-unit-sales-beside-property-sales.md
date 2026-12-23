# Decision 0198: Residential unit sales beside property sales

| | |
|---|---|
| Status | Lead decision, 2026-12-23, accepted by lead ruling L-7250 under the authority that the owner gave the leads. |
| Date | 2026-12-23 |
| Owner | The lead |
| Scope | [S3-T24](../../TASKS.md), the display constituent moved by [decision 0173](0173-s2-t19-display-constituent-moved-to-s3-t24.md) item 1 |
| Supersedes | Nothing. [Document 07](../07_ECONOMIC_METHODS.md) MTH-63 and [document 10](../10_FRONTEND.md) `property_price` already describe one view for both bulletins. |
| Read first | [Document 03](../03_DATA_CONTRACTS.md) section 7.3, [document 04](../04_PUBLIC_DATA_PACK.md) `prop_resi_units` and [document 10](../10_FRONTEND.md) FE-25 |

## Context

The two bulletins can both give a price per square metre. Property sales
describe a district, use and year. Residential unit sales describe a
district, unit type and month. The unit alone cannot identify a series.

## Decision

Option B keeps one Property transactions view. A visitor chooses Property
sales or Residential unit sales and sees only that series.

1. **Separate reads.** Read `pub_property_sale` and `pub_property_resi` independently. Never join or union them, average or rank their prices, subtract one from the other or colour them on a common scale.
2. **Distinct identities.** Each price and count fact identifies the series, district, period and use or unit type. Annual prices have a fixed per-square-metre basis. Monthly facts also identify the row's price basis. Each shape identifies the series, district, period and type, so different rows share no identifier.
3. **Unit from the row.** For residential sales, `price_basis` of `per_m2` means `qar_per_m2` and `per_unit` means `qar`. Withhold rows with any other basis.
4. **Count beside the price.** Withhold a price without a positive whole deal count. Show the count as its own Fact chip beside the price.
5. **Own credit.** Each Fact chip opens its own source chain. Residential facts cite `prop_resi_units/weekly-residential-units-sales-bulletin`, never the family key `prop_resi_units`. Show the publisher, licence basis, terms, date the terms were read and retrieval date.
6. **One series at a time.** Draw, list and allow selection only for the chosen series, type and period. Support click, Enter and Space in both languages.
7. **Gaps stay empty.** A district and month with no kept deal has no price. Neither series supplies a missing price for the other.
8. **No new claim.** Describe the sales only. Make no forecast, market or rent claim and no comparison across series, types or periods.

## Alternatives

One merged layer would mix the two periods and overlap district shapes.
A separate layer would add a second property entry to the closed layer list.
Deferring display until the price cards would leave the weekly bulletin
without a view.

## Acceptance

Lead ruling L-7250 items 1 and 2 accept option B and these eight rules.
This record closes no acceptance box and grants no implementation approval.
