# Decision 0141: C14 example counts are published rows and kept deals

| | |
|---|---|
| Status | Proposed by the lead on 2026-11-30 for slice S2 task S2-T09; for review by two makers other than the builder, on the same revision |
| Date | 2026-11-30 |
| Owner | The owner |
| Amends | Document 07, **C14 Sale price per square metre**: the worked example table and MTH-51; document 04, PUB-60: its count sentence for the same example |
| Purpose | State what the two pinned counts of the C14 example count, and pin the result of a year whose kept deals are zero. |
| Read first | Document 07, **C14 Sale price per square metre** (its whole-deal paragraph, formula, MTH-50 and MTH-51); document 03, `pub_property_sale`; document 12, TST-198; [decision 0094](0094-s2-t09-closes-with-c6-and-c7-pins-at-later-slices.md) |

## Decision

1. **Problem.** MTH-51 pins "6 deals in 2024 and 13 deals in 2025" for the
   crosswalk name "Lusail 69". Those are the bulletin's rows for that name and
   year. The C14 section admits whole-property deals only (all three share
   fields null, or each share field equal to its whole-deal value), with a
   positive price and a positive area. An independent replay of the selected
   `prop_sales` receipt, sha256
   `9f4867dc61cc14bd2b0f4393c1ed62632a120be1eee617582c8314a9f8c570b1`, with
   the reviewed district crosswalk and the reviewed Arabic property types, gives
   these counts:

   | Year | Published rows | `partial_share_deal` | `share_fields_inconsistent` | Kept deals |
   |---|---|---|---|---|
   | 2024 | 6 | 0 | 6 | 0 |
   | 2025 | 13 | 1 | 10 | 2 |

   The two kept deals of 2025 carry one reviewed property type. The producer's
   pin artifact for this revision gives the same counts and the same 2025 median,
   string for string.
2. **Rule.** MTH-51 names both counts: the published rows (6 and 13, the public
   data pack's counts) and the kept deals (0 and 2). The deal count shown and
   pinned beside a median is the kept count, as MTH-50 already defines it.
3. **A verified zero-kept year.** For 2024 the crosswalk name resolves to one
   district, the release table covers the year, and every published row is a
   counted exclusion. The result is `NO_DATA` with a null median and a deal
   count of 0 (MTH-50). That is the pinned 2024 result, not a missing input. A
   year absent from the whole release table, a crosswalk name that does not
   resolve to exactly one district, or a resolved district with no published
   row for the year, is still a missing input and refuses. The pin collector
   refuses the first two. The release table cannot tell the third from a
   zero-kept year, so the reviewer's independent replay of the source receipt
   refuses it, and the record is not checked against the source until that
   replay passes (TST-198).
4. **The 2025 median.** It is the median of the two kept deals' price per
   square metre (the mean of the two values), stored as decimal(12,2) as
   document 03 defines `pub_property_sale.median_price_per_m2`. It is written
   in the method-pin block of the C14 section by the reviewed S2-T09 record.
   Until it is written there, that part of the example is not a passing
   regression and the slice S7 gate fails for it (TST-198).
5. **Nothing is loosened.** No other district stands in for the named one, the
   whole-deal rule and the positive price and area rule are unchanged, no
   minimum deal count is added, and no figure is invented. The invented pair
   (10 and 20, median 15, two deals) stays the arithmetic test of the median
   rule.

## Consequences

- Document 07: the C14 worked example table shows the published rows, the kept
  deals and the result of each year; MTH-51 is restated as items 2 to 4 above.
- Document 04: PUB-60's sentence on the same example names the published rows
  and the kept deals.
- The S2-T09 pin collector returns the card's `NO_DATA` for a verified
  zero-kept year and keeps every missing-input refusal; tests plant a resolved
  district with no kept row (passes as `NO_DATA`), an unresolved name, a year
  absent from the table and a missing snapshot (each refuses).
- No test, tolerance or gate is weakened.

## Sources

- Document 07, **C14 Sale price per square metre**, MTH-50 and MTH-51.
- Document 03, `pub_property_sale`.
- Document 12, TST-198.
- `prop_sales`, Ministry of Justice weekly real-estate sales bulletin, Qatar
  Open Data Portal, CC BY; selected receipt sha256 as in item 1.
